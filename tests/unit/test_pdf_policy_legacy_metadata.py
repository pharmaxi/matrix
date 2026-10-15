"""Independent legacy-method and metadata-projection regression."""
import copy
import json
from unittest.mock import AsyncMock

import pytest

from pdf_report_policy import assess_pdf_report_policy, render_pdf_restricted_report


@pytest.mark.parametrize("method", ["pypdf", "regex_binary", "PDFPLUMBER", "pymupdf", "fitz", "mineru"])
def test_legacy_engine_without_path_or_coverage_is_restricted(method):
    result = {"metadata": {"method": method, "pages": 1}, "text": "SYNTHETIC source",
              "partial": False, "errors": [], "tables": []}
    policy = assess_pdf_report_policy({"old_json": result})
    assert policy["restricted"] and len(policy["documents"]) == 1


def test_failed_legacy_none_engine_remains_pdf():
    policy = assess_pdf_report_policy({"old": {"doc_type": "if", "metadata": {"method": "none", "pages": 0},
                                                "text": "", "tables": [], "errors": ["failure"]}})
    assert policy["restricted"]


@pytest.mark.parametrize("method", ["pypdf", "regex_binary"])
@pytest.mark.asyncio
async def test_actual_report_core_does_not_call_provider_for_legacy_engine(monkeypatch, method):
    import llm_integration as llm
    model = AsyncMock(return_value="全文和全部表格完整；建议直接申报。")
    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    monkeypatch.setattr(llm, "_provider_has_key", lambda: True)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(llm, "_call_openai_compatible", model)
    raw = {"old_json": {"metadata": {"method": method, "pages": 1}, "text": "SYNTHETIC", "tables": []}}
    result = await llm._generate_report_core("SYNTHETIC", raw, {})
    assert "受限模式" in result
    assert "全文和全部表格完整" not in result
    model.assert_not_awaited()


def test_technical_views_not_duplicate_documents_or_leak_page_text():
    sentinel = "SYNTHETIC_PRIVATE_FULL_PAGE_AND_TRACEBACK"
    coverage = {"schema_version": "matrix-pdf-extraction-coverage/v1", "pages_total": 1, "pages_observed": 1,
                "pages": [{"page": 1, "text": sentinel, "coverage": {"text_status": "extracted", "text": sentinel}}],
                "failed_strategies": [{"method": "pdfplumber", "page": 1, "strategy": "table_settings",
                                      "type": "ValueError", "error": sentinel}], "raw_text": sentinel}
    nested = {"metadata": {"method": "pdfplumber", "pages": 1}, "text": sentinel, "coverage": coverage}
    raw = {"pmda": {"products": [{"name": "A", "pdf_path": "a.pdf", "pdf_parse_status": "partial",
                                 "pdf_parse_coverage": coverage, "pdf_parse_pages": [{"page": 1, "text": sentinel}],
                                 "pdf_parse_attempts": [{"method": "pdfplumber", "result": nested}]}]}}
    original = copy.deepcopy(raw)
    policy = assess_pdf_report_policy(raw)
    assert len(policy["documents"]) == 1
    assert sentinel not in json.dumps(policy)
    assert sentinel not in render_pdf_restricted_report("SYNTHETIC", policy)
    assert raw == original


def test_independent_products_still_kept_even_with_equal_paths():
    raw = {"pmda": {"products": [{"name": "A", "pdf_path": "same.pdf", "pdf_parse_status": "parse_failed"},
                                  {"name": "B", "pdf_path": "same.pdf", "pdf_parse_status": "partial"}]}}
    policy = assess_pdf_report_policy(raw)
    assert len(policy["documents"]) == 2
    assert {doc["identity_candidate"] for doc in policy["documents"]} == {"A", "B"}


def test_controlled_extraction_attachment_is_not_a_second_pdf():
    raw = {"pmda": {"pdf_path": "a.pdf", "pdf_parse_status": "partial", "pdf_extraction_artifact": {
        "schema_version": "matrix-pdf-extraction-artifact/v1", "path": "result.json", "sha256": "a" * 64}}}
    policy = assess_pdf_report_policy(raw)
    assert len(policy["documents"]) == 1
    assert policy["documents"][0]["input_location"] == "raw_data.pmda"


def test_catalog_and_generic_non_pdf_metadata_not_promoted_to_pdf():
    raw = {"reference_library": {"files": [{"pdf_path": "catalog.pdf", "text": "catalog title"}]},
           "other": {"metadata": {"method": "none", "pages": 1}, "text": "ordinary text"}}
    assert not assess_pdf_report_policy(raw)["restricted"]


def test_actual_default_missing_pdf_path_is_typed_and_restricted(tmp_path):
    from parser.pdf_parser import parse_pdf_file
    result = parse_pdf_file(tmp_path / "definitely_missing.pdf")
    assert result["schema_version"] == "matrix-pdf-extraction/v1"
    assert result["success"] is False and result["partial"] is True
    assert result["coverage"]["pages_observed"] == 0
    assert assess_pdf_report_policy({"legacy": result})["restricted"]


@pytest.mark.parametrize("kind", ["PDF", "application/pdf", "application/pdf; charset=binary"])
def test_declared_legacy_pdf_type_case_and_mime(kind):
    assert assess_pdf_report_policy({"file": {"type": kind, "text": "SYNTHETIC source"}})["restricted"]

