"""Offline source-document capture/export boundaries; all PDFs are synthetic."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess

import pytest

import runtime_source_documents as documents


PDF = b"%PDF-1.7\nsynthetic test data\n%%EOF\n"


@pytest.fixture
def cached_pdf(tmp_path):
    root = tmp_path / "cache"
    path = root / "drug name" / "original report.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(PDF)
    raw = {"pmda": {"products": [{"pdf_path": str(path),
            "pdf_url": "https://www.info.pmda.go.jp/synthetic.pdf"}]}}
    return root, path, raw


def test_captured_source_pdf_exports_exact_bytes_and_pointer(cached_pdf):
    root, path, raw = cached_pdf
    bindings = documents.capture_documents(raw, root)
    assert bindings["status"] == "captured"
    assert bindings["professional_review_status"] == "pending"
    assert bindings["medical_approval"] is False and bindings["human_approval"] is False
    binding = bindings["documents"][0]
    assert binding == {"source_key": "pmda", "json_pointer": "/raw_data/pmda/products/0/pdf_path",
                       "relative_path": "drug name/original report.pdf", "bytes": len(PDF),
                       "sha256": hashlib.sha256(PDF).hexdigest(),
                       "source_url": "https://www.info.pmda.go.jp/synthetic.pdf", "source_url_key": "pdf_url",
                       "zip_member": "source_documents/0001_original_report.pdf"}
    members = documents.export_document_members(bindings, root)
    assert members[binding["zip_member"]] == path.read_bytes() == PDF
    assert json.loads(members["runtime_source_documents.json"]) == bindings
    assert str(root) not in members["runtime_source_documents.json"].decode()


def test_if_path_url_and_json_pointer_escaping(cached_pdf):
    root, path, _ = cached_pdf
    raw = {"pmda_drugfuture": {"record/~": {"if_pdf_path": str(path),
            "if_pdf_url": "https://example.test/if.pdf"}}}
    binding = documents.capture_documents(raw, root)["documents"][0]
    assert binding["json_pointer"] == "/raw_data/pmda_drugfuture/record~1~0/if_pdf_path"
    assert binding["source_url"] == "https://example.test/if.pdf"
    assert binding["source_url_key"] == "if_pdf_url"


def test_distinct_bindings_keep_distinct_zip_names(cached_pdf):
    root, path, raw = cached_pdf
    raw["pmda"]["products"].append({"if_pdf_path": str(path)})
    bindings = documents.capture_documents(raw, root)
    members = documents.export_document_members(bindings, root)
    assert len(bindings["documents"]) == 2
    assert members["source_documents/0001_original_report.pdf"] == PDF
    assert members["source_documents/0002_original_report.pdf"] == PDF


def test_empty_and_legacy_tasks_explicitly_report_no_acquisition(tmp_path):
    empty = documents.capture_documents({"pmda": {"pdf_path": ""}}, tmp_path / "not-created")
    assert empty["status"] == "not_acquired"
    assert empty["not_acquired"] == [{"source_key": "pmda", "json_pointer": "/raw_data/pmda/pdf_path",
                                      "reason": "source_pdf_not_acquired"}]
    members = documents.export_document_members(empty, tmp_path / "not-created")
    assert list(members) == ["runtime_source_documents.json"]
    old = documents.export_document_members(None, tmp_path / "not-created")
    assert json.loads(old["runtime_source_documents.json"])["status"] == "not_available"


def test_inputs_unknown_sources_and_library_paths_are_never_read(monkeypatch, tmp_path):
    monkeypatch.setattr(documents, "_read_pdf", lambda *a: pytest.fail("must not read declared input/library path"))
    raw = {"input": {"local_file": "secret", "pdf_path": "secret.pdf"},
           "reference_library": {"pdf_path": "secret.pdf"},
           "unknown": {"pdf_path": "secret.pdf"},
           "pmda": {"input": {"pdf_path": "secret.pdf"}, "local_file": {"pdf_path": "secret.pdf"},
                    "query_context": {"pdf_path": "secret.pdf"}}}
    binding = documents.capture_documents(raw, tmp_path)
    assert binding["status"] == "not_acquired"
    assert binding["documents"] == []


@pytest.mark.parametrize("changed", ["../outside.pdf", "sub/../outside.pdf", "/outside.pdf"])
def test_capture_rejects_traversal_and_outside_cache(cached_pdf, changed):
    root, _, raw = cached_pdf
    raw["pmda"]["products"][0]["pdf_path"] = changed
    with pytest.raises(ValueError):
        documents.capture_documents(raw, root)


@pytest.mark.parametrize("changed", ["../outside.pdf", "sub/../outside.pdf", "/outside.pdf", "./a.pdf",
                                    "a//b.pdf", "C:/outside.pdf", "a\\b.pdf", "a:stream.pdf"])
def test_export_rejects_noncanonical_relative_paths(cached_pdf, changed):
    root, _, raw = cached_pdf
    bindings = documents.capture_documents(raw, root)
    bindings["documents"][0]["relative_path"] = changed
    with pytest.raises(ValueError):
        documents.export_document_members(bindings, root)


@pytest.mark.parametrize("body", [b"not a PDF", b"", b"%PDF-1.7\n" + b"x" * 100])
def test_capture_rejects_nonpdf_empty_and_oversized(cached_pdf, body):
    root, path, raw = cached_pdf
    path.write_bytes(body)
    with pytest.raises(ValueError):
        documents.capture_documents(raw, root, max_document_bytes=50)


def test_capture_rejects_nonpdf_extension_and_directory(cached_pdf):
    root, path, raw = cached_pdf
    other = path.with_suffix(".txt")
    other.write_bytes(PDF)
    raw["pmda"]["products"][0]["pdf_path"] = str(other)
    with pytest.raises(ValueError, match="only PDF"):
        documents.capture_documents(raw, root)
    directory = root / "directory.pdf"
    directory.mkdir()
    raw["pmda"]["products"][0]["pdf_path"] = str(directory)
    with pytest.raises(ValueError, match="regular file"):
        documents.capture_documents(raw, root)


@pytest.mark.parametrize("change", ["same_size_body", "size", "deleted"])
def test_export_rejects_pdf_content_size_and_missing_file_drift(cached_pdf, change):
    root, path, raw = cached_pdf
    bindings = documents.capture_documents(raw, root)
    if change == "same_size_body":
        path.write_bytes(PDF.replace(b"synthetic", b"different"))
    elif change == "size":
        path.write_bytes(PDF + b"different")
    else:
        path.unlink()
    with pytest.raises(ValueError):
        documents.export_document_members(bindings, root)


@pytest.mark.parametrize(("key", "value"), [("zip_member", "secret.pdf"), ("bytes", True),
                                          ("sha256", "0" * 64), ("source_key", "input"),
                                          ("json_pointer", "/input/local_file")])
def test_export_rejects_invalid_bound_metadata(cached_pdf, key, value):
    root, _, raw = cached_pdf
    bindings = documents.capture_documents(raw, root)
    bindings["documents"][0][key] = value
    with pytest.raises(ValueError):
        documents.export_document_members(bindings, root)


def test_export_rejects_approval_and_status_promotion(cached_pdf):
    root, _, raw = cached_pdf
    binding = documents.capture_documents(raw, root)
    for key, value in (("medical_approval", True), ("human_approval", True),
                       ("professional_review_status", "approved"), ("status", "not_acquired")):
        changed = deepcopy(binding)
        changed[key] = value
        with pytest.raises(ValueError):
            documents.export_document_members(changed, root)


def test_export_rejects_credentials_and_unknown_url_key(cached_pdf):
    root, _, raw = cached_pdf
    binding = documents.capture_documents(raw, root)
    for key, value in (("source_url", "https://secret@example.test/private.pdf"),
                       ("source_url_key", "local_file")):
        changed = deepcopy(binding)
        changed["documents"][0][key] = value
        with pytest.raises(ValueError, match="source URL"):
            documents.export_document_members(changed, root)


def test_capture_and_export_enforce_aggregate_size(cached_pdf):
    root, path, raw = cached_pdf
    raw["pmda"]["products"].append({"pdf_path": str(path)})
    with pytest.raises(ValueError, match="oversized"):
        documents.capture_documents(raw, root, max_total_bytes=len(PDF) * 2 - 1)
    bindings = documents.capture_documents(raw, root)
    with pytest.raises(ValueError, match="oversized"):
        documents.export_document_members(bindings, root, max_total_bytes=len(PDF) * 2 - 1)


@pytest.mark.parametrize("location", ["file", "directory", "cache_root"])
def test_capture_rejects_symlink_at_every_boundary(cached_pdf, tmp_path, location):
    root, path, raw = cached_pdf
    if location == "file":
        link = root / "linked.pdf"
        target, is_dir = path, False
    elif location == "directory":
        link = root / "linked"
        target, is_dir = path.parent, True
    else:
        link = tmp_path / "linked-cache"
        target, is_dir = root, True
    try:
        link.symlink_to(target, target_is_directory=is_dir)
    except OSError:
        pytest.skip("OS account cannot create symlinks")
    if location == "file":
        raw["pmda"]["products"][0]["pdf_path"] = str(link)
    elif location == "directory":
        raw["pmda"]["products"][0]["pdf_path"] = str(link / path.name)
    else:
        root = link
        raw["pmda"]["products"][0]["pdf_path"] = str(link / "drug name" / path.name)
    with pytest.raises(ValueError, match="symlink/junction/reparse"):
        documents.capture_documents(raw, root)


@pytest.mark.skipif(os.name != "nt", reason="Windows junction test")
def test_windows_junction_is_rejected_and_only_link_is_removed(cached_pdf):
    root, path, raw = cached_pdf
    link = root / "junction"
    result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(path.parent)], capture_output=True)
    if result.returncode:
        pytest.skip("OS account cannot create directory junction")
    try:
        raw["pmda"]["products"][0]["pdf_path"] = str(link / path.name)
        with pytest.raises(ValueError, match="symlink/junction/reparse"):
            documents.capture_documents(raw, root)
    finally:
        link.rmdir()  # Remove this exact junction, never recurse into its target.
    assert path.read_bytes() == PDF


def test_export_rechecks_links_replacing_a_bound_pdf(cached_pdf):
    root, path, raw = cached_pdf
    binding = documents.capture_documents(raw, root)
    other = root / "other.pdf"
    other.write_bytes(PDF)
    path.unlink()
    try:
        path.symlink_to(other)
    except OSError:
        pytest.skip("OS account cannot create symlinks")
    with pytest.raises(ValueError, match="symlink/junction/reparse"):
        documents.export_document_members(binding, root)
