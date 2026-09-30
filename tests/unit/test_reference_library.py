import copy
import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from reference_library.catalog import ReferenceLibrary, get_library, preflight, format_report_references
from reference_library.fulltext import build_index, search_pages
from routes.reference_library import router
from scripts.import_reference_library import checked_relative


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    root = tmp_path / "refs"
    (root / "files").mkdir(parents=True)
    payload = b"sample content"
    digest = hashlib.sha256(payload).hexdigest()
    (root / "files" / (digest + ".pdf")).write_bytes(payload)
    row = {"file_id": "ICH046-F007", "source_id": "ICH046", "title": "ICH M10 主文",
           "source_title": "M10 生物分析", "file_version": "2022", "file_status": "地区采用待核",
           "keywords": ["ISR", "生物分析"], "topics": ["生物分析"], "topic_ids": ["07"],
           "asset_path": "files/" + digest + ".pdf", "sha256": digest, "bytes": len(payload),
           "language": "英文", "publishing_jurisdiction": "欧盟", "kind": "正文", "format": "pdf",
           "is_default": True, "original_filename": "M10.pdf", "source_url": "https://example.test/M10"}
    second = {**row, "file_id": "TEST-F001", "source_id": "TEST", "title": "SMQ 入门",
              "language": "中文", "publishing_jurisdiction": "国际", "is_default": False,
              "keywords": ["SMQ"], "format": "doc"}
    data = {"schema_version": 1, "catalog_version": "test", "files": [row, second],
            "sources": [{"id": "ICH046"}, {"id": "TEST"}], "topics": [],
            "unclosed_items": [{"title": "官方中文", "closed": False}]}
    (root / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(root))
    return ReferenceLibrary(root)


def test_metadata_ranking_pagination_and_filters(tiny):
    assert tiny.search("ICH046 F007")["items"][0]["file_id"] == "ICH046-F007"
    assert tiny.search("SMQ", language="中文")["total_hits"] == 1
    assert tiny.search("SMQ", jurisdiction="欧盟")["total_hits"] == 0
    first = tiny.search(limit=1)
    second = tiny.search(limit=1, offset=1)
    assert first["has_more"] and not second["has_more"]
    assert first["items"][0]["file_id"] != second["items"][0]["file_id"]
    assert "asset_path" not in first["items"][0]


def test_product_misses_do_not_become_guideline_matches_or_approval(tiny):
    context = preflight("unfindable-drug", "舌下片", "0.5mg")
    assert context["coverage"]["total_hits"] == 0
    assert context["keyword_matches"] == []
    assert context["general_references"][0]["file_id"] == "ICH046-F007"
    assert context["product_identity_verified"] is False
    assert context["document_state"] == "metadata_only"
    assert context["query_context"]["unsupported_filters"]
    assert "BCS" in format_report_references(context)
    assert preflight("")["status"] == "not_queried"


def test_missing_configured_catalog_is_error_not_fallback_or_not_found(tmp_path, monkeypatch):
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", str(tmp_path / "absent"))
    assert preflight("drug")["status"] == "error"


def test_file_access_hash_check_and_traversal(tiny, tmp_path):
    assert tiny.file_path("ICH046-F007", verify=True).is_file()
    tiny.file_path("ICH046-F007").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        tiny.file_path("ICH046-F007", verify=True)
    tiny.by_id["ICH046-F007"]["asset_path"] = "../secret.txt"
    with pytest.raises(ValueError):
        tiny.file_path("ICH046-F007")
    for unsafe in ("../secret", "F:/secret", "/secret", "files/../../secret"):
        with pytest.raises(ValueError):
            checked_relative(tmp_path, unsafe)


def test_fulltext_page_locations_partial_extraction_and_stale_index(tiny, tmp_path, monkeypatch):
    monkeypatch.setattr("reference_library.fulltext.extract_pdf_pages", lambda p: [
        (1, "ISR is discussed here. Dose 1.0 mg."), (2, "")])
    db = tmp_path / "index.sqlite"
    assert search_pages(tiny, db, "ISR")["status"] == "not_indexed"
    coverage = build_index(tiny, db)
    assert coverage == {"documents": 2, "pdfs": 1, "pdf_pages": 2, "pdf_pages_with_text": 1,
                        "web_snapshots": 0, "text_units": 2, "units_with_text": 1,
                        "unsupported_formats": 1, "errors": 0}
    hit = search_pages(tiny, db, "ISR")["items"][0]
    assert hit["pdf_page"] == 1 and hit["download_href"].endswith("#page=1")
    monkeypatch.chdir(tmp_path)
    assert search_pages(tiny, Path("index.sqlite"), "ISR")["status"] == "success"
    assert search_pages(tiny, db, "1.0 mg")["total_hits"] == 1
    assert search_pages(tiny, db, "10 mg")["total_hits"] == 0
    assert search_pages(tiny, db, "' OR 1=1 --")["total_hits"] == 0
    data = tiny.data
    data["catalog_version"] = "new"
    tiny.catalog_path.write_text(json.dumps(data), encoding="utf-8")
    assert search_pages(tiny, db, "ISR")["status"] == "success"
    tiny.files[0]["sha256"] = "0" * 64
    assert search_pages(tiny, db, "ISR")["status"] == "stale_index"


def test_api_search_file_download_and_validation(tiny):
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get("/api/library").json()["files"] == 2
    assert client.get("/api/library/search", params={"q": "SMQ"}).json()["total_hits"] == 1
    assert client.get("/api/library/search", params={"limit": 500}).status_code == 422
    assert client.get("/api/library/files/ICH046-F007").content == b"sample content"
    assert client.get("/api/library/files/UNKNOWN").status_code == 404
    assert client.get("/api/library/fulltext", params={"q": " "}).status_code == 422
    tiny.file_path("ICH046-F007").write_bytes(b"wrong")
    assert client.get("/api/library/files/ICH046-F007").status_code == 409
    assert client.get("/library").status_code == 200


def test_real_import_ids_regions_and_primary_guidance():
    library = ReferenceLibrary()
    assert b"\r\n" not in library.catalog_path.read_bytes()
    assert len(library.files) == 400
    assert len(library.sources) == 192
    assert len({f["sha256"] for f in library.files}) == 399
    assert library.by_id["ICH046-F007"]["is_default"]
    assert not library.by_id["ICH046-F002"]["is_default"]
    assert library.by_id["ICH046-F008"]["publishing_jurisdiction"] == "美国"
    tw = [f for f in library.files if "TFDA" in f["title"]]
    assert tw and all(f["publishing_jurisdiction"] == "台湾地区" for f in tw)
    for f in library.files:
        hits = library.search(f["file_id"])["items"]
        assert hits[0]["file_id"] == f["file_id"]


def test_shared_report_wrapper_keeps_originals_and_translation_contract(tiny, monkeypatch):
    import asyncio
    import llm_integration as integration
    raw = {"test": {"status": "not_found"}}
    before = copy.deepcopy(raw)
    monkeypatch.setattr(integration, "_build_template_report", lambda *a: "中文模板")
    result = asyncio.run(integration.generate_dual_report("unfindable-drug", raw, {}, allow_llm=False))
    assert raw == before
    assert result["translation_audit"]["coverage"]["candidate_fields"] == 0
    assert result["reference_library"]["document_state"] == "metadata_only"
    assert "本地资料库前置检索" in result["template_report"]
    assert "ICH046-F007" in result["template_report"]
    assert result["llm_status"] == "disabled"



def test_word_sidecar_locations_partial_status_and_cache_invalidation(tiny, tmp_path, monkeypatch):
    monkeypatch.setattr('reference_library.fulltext.extract_pdf_pages', lambda p: [(1, 'PDF text')])
    target = tiny.root / 'extracted'
    target.mkdir()
    payload = {'schema_version': 1, 'file_id': 'TEST-F001',
               'source_sha256': tiny.by_id['TEST-F001']['sha256'],
               'ocr_used': False, 'project_applicability_verified': False,
               'status': 'text_partial_image_formula_unextracted', 'method': 'non-OCR',
               'units': [{'location': 'Word表1/行2/单元格3', 'text': 'ISR 15.0%'}]}
    sidecar = target / 'TEST-F001.json'
    sidecar.write_text(json.dumps(payload))
    database = tmp_path / 'word.sqlite'
    assert build_index(tiny, database)['unsupported_formats'] == 0
    hit = search_pages(tiny, database, 'ISR')['items'][0]
    assert hit['pdf_page'] is None and '#page=' not in hit['download_href']
    assert hit['location'] == 'Word表1/行2/单元格3'
    assert hit['extraction_status'] == 'text_partial_image_formula_unextracted'
    assert hit['project_applicability_verified'] is False
    payload['units'][0]['text'] = 'ISR 20.0%'
    sidecar.write_text(json.dumps(payload))
    assert search_pages(tiny, database, 'ISR')['status'] == 'stale_index'
    payload['source_sha256'] = '0' * 64
    sidecar.write_text(json.dumps(payload))
    assert build_index(tiny, database)['errors'] == 1
    assert search_pages(tiny, database, 'ISR')['total_hits'] == 0
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT status,error FROM documents WHERE file_id='TEST-F001'").fetchone() == ('parse_failed', 'ValueError')
