"""Registered original links reuse the library; no GitHub credentials/network."""
import copy
import hashlib
import json
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from reference_library.catalog import ReferenceLibrary, preflight
from reference_library.fulltext import build_index
from reference_library.github_links import checked_asset_path, github_context, github_fields
from routes.reference_library import router
from tests.unit.test_candidate_library_api import candidate_api  # noqa: F401 -- existing real candidate fixture

REF = "fdf77b1ab970ec309f646df0c603f857eb863675"


@pytest.fixture
def library_api(tmp_path, monkeypatch):
    root = tmp_path / "original"
    (root / "files").mkdir(parents=True)
    payload = b"SYNTHETIC original"
    digest = hashlib.sha256(payload).hexdigest()
    asset = "files/" + digest + ".pdf"
    (root / asset).write_bytes(payload)
    row = dict(file_id="ICH046-F007", source_id="ICH046", asset_path=asset,
               bytes=len(payload), sha256=digest, format="pdf", title="SYNTHETIC M10",
               source_title="SYNTHETIC", original_filename="M10 original.pdf", file_version="SYNTHETIC",
               file_status="现行性待核", keywords=["ISR"], topics=[], topic_ids=[], language="英文",
               publishing_jurisdiction="SYNTHETIC", kind="test", is_default=True,
               source_url="https://example.test/original", role="test", acquisition_state="synthetic")
    catalog = dict(schema_version=1, catalog_version="SYNTHETIC", files=[row],
                   sources=[dict(id="ICH046")], topics=[], unclosed_items=[])
    (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(root))
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REPOSITORY", "pharmaxi/matrix")
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REF", REF)
    monkeypatch.setenv("MATRIX_REFERENCE_INDEX", str(tmp_path / "index.sqlite"))
    monkeypatch.setattr("reference_library.fulltext.extract_pdf_pages", lambda p: [(1, "SYNTHETIC ISR 5%")])
    lib = ReferenceLibrary(root)
    build_index(lib, tmp_path / "index.sqlite")
    app = FastAPI()
    app.include_router(router)
    return TestClient(app), lib, row


@pytest.mark.parametrize("path", ["../private", "/files/x", "files/../x", "files/a/../../x",
    "files//x", "files/./x", "files/x/", "files\\x", "F:/files/x", "https://host/files/x",
    "files/%2e%2e/x", "files/x?token=secret", "files/x#frag", "files/x\n", "files/\x7fx", "files"])
def test_asset_links_reject_path_and_url_ambiguities(path):
    with pytest.raises(ValueError):
        checked_asset_path(path)
    assert github_fields({"asset_path": path}, github_context({
        "MATRIX_REFERENCE_GITHUB_REPOSITORY": "pharmaxi/matrix", "MATRIX_REFERENCE_GITHUB_REF": REF
    }))["github_original_href"] is None


@pytest.mark.parametrize("repository,ref", [("https://user:secret@github.com/pharmaxi/matrix", REF),
    ("pharmaxi/matrix?token=secret", REF), ("pharmaxi/matrix/other", REF), ("../matrix", REF),
    ("pharmaxi/matrix", "main"), ("pharmaxi/matrix", "agent/work"), ("pharmaxi/matrix", "a" * 39),
    ("", REF), ("pharmaxi/matrix", "")])
def test_operator_configuration_requires_token_free_repository_and_immutable_ref(repository, ref):
    env = {"MATRIX_REFERENCE_GITHUB_REPOSITORY": repository, "MATRIX_REFERENCE_GITHUB_REF": ref}
    context = github_context(env)
    assert context["status"] == "configuration_invalid"
    assert "repository" not in context and "ref" not in context
    assert "secret" not in json.dumps(context)
    assert github_fields({"asset_path": "files/x.pdf"}, context)["github_original_href"] is None


def test_quote_exact_registered_path_and_keep_verification_separate():
    assert github_context({})["status"] == "not_configured"
    row = {"asset_path": "files/目录/original file.pdf", "sha256": "a" * 64}
    before = copy.deepcopy(row)
    context = github_context({"MATRIX_REFERENCE_GITHUB_REPOSITORY": "pharmaxi/matrix",
                              "MATRIX_REFERENCE_GITHUB_REF": REF.upper()})
    fields = github_fields(row, context)
    assert fields["github_original_href"] == ("https://github.com/pharmaxi/matrix/blob/" + REF
        + "/reference_data/files/%E7%9B%AE%E5%BD%95/original%20file.pdf")
    assert not urlsplit(fields["github_original_href"]).query
    assert fields["github_file_verification"] == "not_checked"
    assert context["remote_file_verification"] == "not_checked"
    assert row == before


def test_metadata_and_original_fulltext_engine_have_same_registered_link(library_api):
    client, lib, row = library_api
    before = lib.catalog_path.read_bytes()
    stats = client.get("/api/library").json()
    assert stats["github_originals"]["ref"] == REF
    metadata = client.get("/api/library/search", params={"q": "M10"}).json()["items"][0]
    text = client.get("/api/library/fulltext", params={"q": "ISR"}).json()["items"][0]
    expected = "https://github.com/pharmaxi/matrix/blob/" + REF + "/reference_data/" + row["asset_path"]
    for item in (metadata, text):
        assert item["github_original_href"] == expected
        assert item["github_file_verification"] == "not_checked"
        assert item["local_file_available"] is True and item["local_file_integrity"] == "not_checked"
        assert "asset_path" not in item and item["file_status"] == "现行性待核"
    assert text["download_href"].endswith("#page=1")
    assert client.get("/api/library/files/ICH046-F007").content == b"SYNTHETIC original"
    assert preflight("table-external-drug")["coverage"]["total_hits"] == 0
    assert preflight("table-external-drug")["general_references"][0]["github_original_href"] == expected
    assert lib.catalog_path.read_bytes() == before


def test_local_missing_or_mismatch_does_not_claim_remote_verified(library_api):
    client, lib, row = library_api
    original = lib.file_path(row["file_id"])
    original.write_bytes(b"tampered")
    item = client.get("/api/library/search", params={"q": "M10"}).json()["items"][0]
    assert item["local_file_available"] and item["local_file_integrity"] == "not_checked"
    assert client.get("/api/library/files/ICH046-F007").status_code == 409
    original.unlink()
    item = client.get("/api/library/search", params={"q": "M10"}).json()["items"][0]
    assert not item["local_file_available"] and item["local_file_integrity"] == "unavailable"
    assert item["github_original_href"] and item["github_file_verification"] == "not_checked"
    assert client.get("/api/library/files/ICH046-F007").status_code == 404


def test_http_callers_cannot_set_repository_ref_or_asset(library_api):
    client, _, row = library_api
    data = client.get("/api/library/search", params={"q": "M10", "repository": "other/repo",
            "ref": "main", "asset_path": "../private"}).json()
    assert data["items"][0]["github_original_href"].endswith(REF + "/reference_data/" + row["asset_path"])


def test_original_candidate_engine_keeps_pending_states_and_registered_link(candidate_api, monkeypatch):
    client, _, _, _, _ = candidate_api
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REPOSITORY", "pharmaxi/matrix")
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REF", REF)
    item = client.get("/api/library/candidates/search", params={"q": "储备溶液"}).json()["items"][0]
    assert item["github_original_href"].startswith("https://github.com/pharmaxi/matrix/blob/" + REF)
    assert item["translation_status"] == "pending" and item["human_approved"] is False
    assert item["github_file_verification"] == "not_checked"


def test_real_catalog_uses_registered_paths_for_all_400_records(monkeypatch):
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REPOSITORY", "pharmaxi/matrix")
    monkeypatch.setenv("MATRIX_REFERENCE_GITHUB_REF", REF)
    lib = ReferenceLibrary()
    assert len(lib.files) == 400 and len({row["sha256"] for row in lib.files}) == 399
    for row in lib.files:
        record = lib.public_record(row)
        assert record["github_original_href"].endswith("/reference_data/" + row["asset_path"])
        assert record["github_file_verification"] == "not_checked"
    for query in ("M10", "M13A", "E6"):
        assert lib.search(query)["total_hits"] > 0
