"""Bound original extraction JSON without per-cell payload duplication."""
from copy import deepcopy
import asyncio
import hashlib
import json
from unittest.mock import AsyncMock

import pytest

import runtime_source_documents as documents
from sources.pmda import _pdf_payload_trace
from sources import pmda
from runtime_candidate_ledger import build_runtime_candidate_ledger, runtime_candidate_members
from translation_quality import translate_payloads


PDF = b"%PDF-1.7\nSYNTHETIC SOURCE\n%%EOF\n"


@pytest.fixture
def extracted(tmp_path):
    root = tmp_path / "cache"; root.mkdir()
    pdf = root / "source.pdf"; pdf.write_bytes(PDF)
    result = {"text": "Complete joined original text, 10 mg was not evaluated.",
              "metadata": {"pages": 1, "method": "pdfplumber"}, "tables": [[['original cell', '10 mg']]],
              "errors": [], "partial": True, "success": False,
              "coverage": {"pages_total": 1, "pages_observed": 1, "image_unreviewed_pages": 1,
                           "text_complete": True, "tables_complete": True, "images_reviewed": False},
              "pages": [{"page": 1, "text": "Original page text", "tables": [[['original cell', '10 mg']]],
                         "raw_tables": [[['unaltered cell']]], "raw_table_attempts": [{"strategy": "lines"}],
                         "errors": [], "partial": True,
                         "coverage": {"text_status": "extracted", "table_status": "extracted",
                                      "image_status": "unreviewed", "image_count": 1}}],
              "attempts": [{"method": "pdfplumber", "partial": True, "pages": ["full original attempt"]}]}
    path = root / "worker-result.json"
    body = json.dumps({"schema_version": "matrix-pdf-worker/v1", "result": result}, ensure_ascii=False).encode()
    path.write_bytes(body)
    artifact = {"schema_version": documents.EXTRACTION_SCHEMA, "path": str(path), "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(), "source_pdf_sha256": hashlib.sha256(PDF).hexdigest(),
                "media_type": "application/json"}
    raw = {"pmda": {"products": [{"pdf_path": str(pdf), "pdf_url": "https://example.test/source.pdf",
                                  "extraction_artifact": artifact}]}}
    return root, pdf, path, body, result, artifact, raw


def test_complete_worker_json_is_captured_once_and_exports_exact_original_bytes(extracted):
    root, pdf, path, body, _, artifact, raw = extracted
    original = deepcopy(raw)
    captured = documents.capture_documents(raw, root)
    assert raw == original
    assert len(captured["documents"]) == len(captured["extractions"]) == 1
    extraction = captured["extractions"][0]
    assert extraction["kind"] == "pdf_extraction_artifact"
    assert extraction["source_pdf_sha256"] == hashlib.sha256(PDF).hexdigest()
    assert extraction["json_pointer"] == "/raw_data/pmda/products/0/extraction_artifact"
    assert extraction["zip_member"] == "source_extractions/0001_worker-result.json"
    assert extraction["translation_scope"].startswith("externalized")
    members = documents.export_document_members(captured, root)
    assert members[extraction["zip_member"]] == body == path.read_bytes()
    assert members[captured["documents"][0]["zip_member"]] == PDF == pdf.read_bytes()
    assert json.loads(members["runtime_source_documents.json"])["extractions"] == captured["extractions"]
    assert str(root) not in members["runtime_source_documents.json"].decode()
    assert captured["medical_approval"] is False


@pytest.mark.parametrize(("key", "value"), [("schema_version", "untrusted"), ("media_type", "text/plain"),
    ("sha256", "0"*64), ("bytes", True), ("source_pdf_sha256", "0"*64),
    ("path", "../untrusted.json"), ("path", "source.pdf")])
def test_capture_rejects_unbound_changed_or_wrong_type_artifact(extracted, key, value):
    root, _, _, _, _, artifact, raw = extracted
    artifact[key] = value
    with pytest.raises(ValueError):
        documents.capture_documents(raw, root)


@pytest.mark.parametrize("body", [b"not json", b'{"schema_version":"matrix-pdf-worker/v1","error":{}}',
                                  b'{"schema_version":"other","result":{}}', b'{"value":NaN}'])
def test_capture_rejects_invalid_or_error_envelope_even_with_consistent_file_hash(extracted, body):
    root, _, path, _, _, artifact, raw = extracted
    path.write_bytes(body); artifact.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    with pytest.raises(ValueError):
        documents.capture_documents(raw, root)


def test_capture_requires_adjacent_source_pdf_and_ignores_unknown_or_input_paths(extracted, monkeypatch):
    root, _, _, _, _, artifact, raw = extracted
    del raw["pmda"]["products"][0]["pdf_path"]
    with pytest.raises(ValueError, match="adjacent"):
        documents.capture_documents(raw, root)
    monkeypatch.setattr(documents, "_read_cached", lambda *a: pytest.fail("must not inspect input extraction"))
    captured = documents.capture_documents({"unknown": {"extraction_artifact": artifact},
        "pmda": {"input": {"extraction_artifact": artifact}},
        "reference_library": {"extraction_artifact": artifact}}, root)
    assert captured["documents"] == [] and not captured.get("extractions")


def test_download_uses_stored_binding_and_rejects_artifact_or_parent_drift(extracted):
    root, pdf, path, body, _, _, raw = extracted
    captured = documents.capture_documents(raw, root)
    path.write_bytes(body + b" ")
    with pytest.raises(ValueError, match="SHA/size drift"):
        documents.export_document_members(captured, root)
    path.write_bytes(body)
    pdf.write_bytes(PDF + b"changed")
    with pytest.raises(ValueError, match="SHA/size drift"):
        documents.export_document_members(captured, root)


@pytest.mark.parametrize(("key", "value"), [("zip_member", "source_documents/fake.pdf"),
    ("source_pdf_sha256", "0"*64), ("source_pdf_relative_path", "other.pdf"),
    ("json_pointer", "/raw_data/pmda/other/extraction_artifact"), ("media_type", "application/pdf"),
    ("relative_path", "../outside.json"), ("bytes", False)])
def test_download_rejects_changed_artifact_binding(extracted, key, value):
    root, _, _, _, _, _, raw = extracted
    captured = documents.capture_documents(raw, root)
    captured["extractions"][0][key] = value
    with pytest.raises(ValueError):
        documents.export_document_members(captured, root)


def test_extraction_and_pdf_share_aggregate_size_limit(extracted):
    root, _, _, body, _, _, raw = extracted
    with pytest.raises(ValueError, match="oversized"):
        documents.capture_documents(raw, root, max_total_bytes=len(body) + len(PDF) - 1)
    captured = documents.capture_documents(raw, root)
    with pytest.raises(ValueError, match="oversized"):
        documents.export_document_members(captured, root, max_total_bytes=len(body) + len(PDF) - 1)


def test_pmda_externalizes_repeated_cells_but_keeps_text_and_coverage_inventory(extracted):
    _, _, _, _, result, artifact, _ = extracted
    result["extraction_artifact"] = artifact
    before = deepcopy(result)
    projected = _pdf_payload_trace(result)
    assert result == before
    assert projected["pdf_parse_coverage"] == {**result["coverage"], "detected_table_fragments": 1}
    assert projected["pdf_parse_pages"][0]["coverage"] == result["pages"][0]["coverage"]
    assert "text" not in projected["pdf_parse_pages"][0]
    assert "tables" not in projected["pdf_parse_pages"][0]
    assert projected["if_pdf_tables"]["count"] == 1
    assert projected["if_pdf_tables"]["status"] == "externalized_not_payload_translated"
    assert projected["if_pdf_tables"]["page_table_inventory"][0]["count"] == 1
    assert projected["pdf_parse_attempts"][0]["json_pointer"] == "/result/attempts/0"
    assert "pages" not in projected["pdf_parse_attempts"][0]
    assert "not included" in projected["extraction_payload_scope"]["translation_scope"]
    assert projected["extraction_artifact"] == artifact


def test_pmda_legacy_without_artifact_does_not_drop_tables_pages_or_attempts(extracted):
    _, _, _, _, result, _, _ = extracted
    projected = _pdf_payload_trace(result)
    assert projected["if_pdf_tables"] == result["tables"]
    assert projected["pdf_parse_pages"] == result["pages"]
    assert projected["pdf_parse_attempts"] == result["attempts"]
    assert "extraction_artifact" not in projected


def test_pmda_actual_acquisition_boundary_forwards_bound_compact_extraction(extracted, monkeypatch):
    _, pdf, _, _, result, artifact, _ = extracted
    pdf.write_bytes(PDF + b"% SYNTHETIC padding\n" * 100)
    artifact["source_pdf_sha256"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
    result["extraction_artifact"] = artifact
    monkeypatch.setattr(pmda.pdf_parser, "ensure_pdf", AsyncMock(return_value={"path": str(pdf), "size": pdf.stat().st_size}))
    monkeypatch.setattr(pmda, "parse_pdf_file_isolated", lambda *a, **k: result)
    actual = asyncio.run(pmda._fetch_and_parse_if_pdf("SYNTHETIC", "https://www.pmda.go.jp/synthetic",
                                                   "https://www.info.pmda.go.jp/synthetic.pdf"))
    assert actual["if_text"] == result["text"]
    assert actual["extraction_artifact"] == artifact
    assert actual["pdf_parse_status"] == "partial"
    assert actual["pdf_parse_pages"][0]["json_pointer"] == "/result/pages/0"
    assert "text" not in actual["pdf_parse_pages"][0]
    assert actual["if_pdf_tables"]["count"] == 1
    assert actual["professional_review_state"] == "pending"


def test_nonisolated_file_parser_artifact_is_bound_without_claiming_worker_isolation(extracted):
    root, _, path, _, result, artifact, raw = extracted
    sha = hashlib.sha256(PDF).hexdigest()
    wrapper = {"schema_version": "matrix-pdf-extraction-file/v1", "source_pdf_sha256": sha, "result": result}
    body = json.dumps(wrapper).encode()
    path.write_bytes(body); artifact.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    binding = documents.capture_documents(raw, root)
    entry = binding["extractions"][0]
    assert entry["extraction_envelope_schema"] == "matrix-pdf-extraction-file/v1"
    assert documents.export_document_members(binding, root)[entry["zip_member"]] == body
    wrapper["source_pdf_sha256"] = "0" * 64
    changed = json.dumps(wrapper).encode()
    path.write_bytes(changed); artifact.update(bytes=len(changed), sha256=hashlib.sha256(changed).hexdigest())
    with pytest.raises(ValueError, match="parent PDF SHA"):
        documents.capture_documents(raw, root)


def _candidate_payload(raw):
    _, _, audit = asyncio.run(translate_payloads(raw, {}, translator=None))
    return audit, build_runtime_candidate_ledger("SYNTHETIC", raw, {}, audit)


def test_original_candidate_export_includes_exact_bound_extraction_and_manifest(extracted):
    root, _, _, body, _, _, raw = extracted
    binding = documents.capture_documents(raw, root)
    source_members = documents.export_document_members(binding, root)
    audit, ledger = _candidate_payload(raw)
    package = runtime_candidate_members("SYNTHETIC", raw, {}, audit, ledger, source_documents=source_members)
    name = binding["extractions"][0]["zip_member"]
    assert package[name] == body
    manifest = json.loads(package["runtime_candidate_manifest.json"])
    assert next(m for m in manifest["members"] if m["path"] == name)["sha256"] == hashlib.sha256(body).hexdigest()
    assert not manifest["medical_approval"] and not manifest["human_approved"]


@pytest.mark.parametrize("name", ["source_extractions/a/b.json", "source_extractions/../secret.json",
    "source_extractions/file.pdf", "source_extractions/file.json/", "source_extractions\\file.json",
    "source_extractions/C:secret.json", "/source_extractions/file.json", "other/file.json"])
def test_original_candidate_export_rejects_unsafe_extraction_member_names(name):
    raw = {"synthetic": {"text": "Synthetic no-network text."}}
    audit, ledger = _candidate_payload(raw)
    with pytest.raises(ValueError, match="unsafe source member"):
        runtime_candidate_members("SYNTHETIC", raw, {}, audit, ledger,
                                  source_documents={name: b'{"SYNTHETIC":true}'})
