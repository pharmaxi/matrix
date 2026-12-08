"""Offline adapter/legacy-report regressions; no real PDF, network or model."""
import copy
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from pdf_report_policy import assess_pdf_report_policy
from sources import fda_guidance, ich_m13a, llm_strict_report, pdf_parser as old_parser
from runtime_source_documents import capture_documents, export_document_members


SENTINEL = "SYNTHETIC_END_OF_FULL_NATIVE_TEXT_72911"
UNSAFE = "全文和全部表格完整；可按模型结论用药。"


@pytest.fixture(autouse=True)
def operator_cache(monkeypatch, tmp_path):
    # Exercise legacy download locations outside the capture root; only a
    # guarded, content-addressed copy is eligible for normal worker export.
    monkeypatch.setattr(ich_m13a.app_config, "CACHE_DIR", tmp_path / "operator-cache")


def extraction(*, partial=False, text=None, observed=1, errors=None):
    text = ("SYNTHETIC fasting and fed. Cmax AUC. " * 100 + SENTINEL) if text is None else text
    return {"schema_version": "matrix-pdf-extraction/v1", "text": text, "tables": [],
            "metadata": {"pages": observed, "method": "pdfplumber"}, "errors": errors or [],
            "partial": partial, "success": not partial,
            "coverage": {"schema_version": "matrix-pdf-extraction-coverage/v1", "pages_total": observed,
                         "pages_observed": observed, "native_content_complete": not partial,
                         "text_complete": bool(text), "tables_complete": not partial, "images_reviewed": False},
            "pages": [{"page": 1, "text": text, "coverage": {"text_status": "extracted"}}] if observed else [],
            "attempts": [{"method": "SYNTHETIC", "result": {"text": text, "raw_tables": [[None, "0"]]}}]}


def pdf(tmp_path):
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(b"%PDF-1.4\nSYNTHETIC not parsed\n" * 100)
    return path


def assert_artifact(result, original, source):
    artifact = result["extraction_artifact"]
    body = Path(artifact["path"]).read_bytes()
    assert artifact["schema_version"] == "matrix-pdf-extraction-artifact/v1"
    assert artifact["bytes"] == len(body)
    assert artifact["sha256"] == hashlib.sha256(body).hexdigest()
    assert artifact["source_pdf_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    envelope = json.loads(body)
    assert envelope["schema_version"] == "matrix-pdf-extraction-file/v1"
    assert envelope["source_pdf_sha256"] == artifact["source_pdf_sha256"]
    assert envelope["result"] == original
    assert "pdf_parse_pages" not in result and "pdf_parse_attempts" not in result
    assert Path(result["pdf_path"]).is_relative_to(ich_m13a.app_config.CACHE_DIR)
    assert Path(result["pdf_path"]).read_bytes() == source.read_bytes()


@pytest.mark.asyncio
@pytest.mark.parametrize("cached", [True, False])
@pytest.mark.parametrize("partial", [True, False])
async def test_ich_consumes_actual_text_not_dict_key_count(monkeypatch, tmp_path, cached, partial):
    source = pdf(tmp_path)
    downloaded = source.read_bytes()
    if not cached:
        source.unlink()
    parsed = extraction(partial=partial)
    original = copy.deepcopy(parsed)
    read = Mock(return_value=parsed)
    network = AsyncMock(return_value=downloaded)
    persist = Mock(side_effect=lambda *args: args[-1])
    monkeypatch.setattr(ich_m13a, "CACHE_FILE", source)
    monkeypatch.setattr(ich_m13a.pdf_parser, "parse_pdf_bytes", read)
    monkeypatch.setattr(ich_m13a, "retry_http_request", network)
    monkeypatch.setattr("sources.force_persist.force_persist", persist)
    result = await ich_m13a.check_low_risk("SYNTHETIC")
    assert result["extracted_length"] == len(parsed["text"]) > 3000
    assert result["pdf_text"] == parsed["text"] and result["pdf_text"].endswith(SENTINEL)
    assert result["status"] == ("partial" if partial else "success")
    assert result["pdf_parse_status"] == ("partial" if partial else "parsed")
    assert result["is_low_risk"] is None and result["bcs_class"] == "unknown"
    assert result["professional_review_state"] == "pending" and result["medical_approval"] is False
    assert parsed == original and source.read_bytes() == downloaded
    assert_artifact(result, original, source)
    assert assess_pdf_report_policy({"ich": result})["restricted"]
    assert read.call_count == persist.call_count == 1
    if cached:
        network.assert_not_awaited()
    else:
        network.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("partial", [False, True])
async def test_psg_consumes_text_preserves_trace_and_partial(monkeypatch, tmp_path, partial):
    source = pdf(tmp_path)
    parsed = extraction(partial=partial)
    original = copy.deepcopy(parsed)
    network = AsyncMock(return_value={"psg_pdf_paths": [str(source)]})
    monkeypatch.setattr(fda_guidance, "_download_psg_with_fallback", network)
    monkeypatch.setattr(fda_guidance.pdf_parser, "parse_pdf_file", Mock(return_value=parsed))
    result = await fda_guidance._fetch_and_parse_psg_pdf("SYNTHETIC", "https://www.fda.gov/synthetic.pdf")
    assert result["psg_parsed"] is True and result["be_study_type"] == "空腹 + 餐后"
    assert result["extracted_length"] == len(parsed["text"]) and result["pdf_text"].endswith(SENTINEL)
    assert result["status"] == ("partial" if partial else "success")
    assert result["pdf_parse_status"] == ("partial" if partial else "parsed")
    assert result["pdf_parse_coverage"] == parsed["coverage"]
    assert result["professional_review_state"] == "pending" and result["medical_approval"] is False
    assert_artifact(result, original, source)
    assert parsed == original and assess_pdf_report_policy({"psg": result})["restricted"]
    network.assert_awaited_once()


@pytest.mark.parametrize("module", [ich_m13a, fda_guidance])
@pytest.mark.parametrize(("text", "observed", "status"), [("", 1, "partial"), ("", 0, "parse_failed")])
def test_empty_native_extraction_does_not_claim_fulltext(module, tmp_path, text, observed, status):
    source = pdf(tmp_path)
    parsed = extraction(text=text, observed=observed, partial=True,
                        errors=[{"page": 1, "strategy": "SYNTHETIC", "error": "retained failure"}])
    result = module._pdf_extraction_contract(parsed, source)
    assert result["pdf_parse_status"] == status and result["partial"]
    assert result["pdf_parsed"] is False and result["pdf_text"] == ""
    assert result["pdf_parse_errors"] == parsed["errors"]
    assert_artifact(result, parsed, source)


@pytest.mark.parametrize("module", [ich_m13a, fda_guidance])
def test_legacy_string_compatibility_is_explicit_unverified_candidate(module, tmp_path):
    source = pdf(tmp_path)
    result = module._pdf_extraction_contract("SYNTHETIC old plain string " + SENTINEL, source)
    assert result["pdf_text"].endswith(SENTINEL) and result["pdf_parse_status"] == "partial"
    assert result["pdf_parse_coverage"] == {} and result["professional_review_state"] == "pending"
    envelope = json.loads(Path(result["extraction_artifact"]["path"]).read_bytes())
    assert envelope["result"]["metadata"]["method"] == "legacy_string"
    assert envelope["result"]["errors"][0]["type"] == "LegacyUnverifiedExtraction"


@pytest.mark.parametrize("module", [ich_m13a, fda_guidance])
def test_failed_success_flag_cannot_be_upgraded_by_native_coverage(module, tmp_path):
    source = pdf(tmp_path)
    parsed = extraction()
    parsed["success"] = False
    result = module._pdf_extraction_contract(parsed, source)
    assert result["partial"] and result["pdf_parse_status"] == "partial"
    assert_artifact(result, parsed, source)


@pytest.mark.parametrize("module", [ich_m13a, fda_guidance])
def test_unavailable_artifact_cannot_claim_preserved_trace(module, tmp_path, monkeypatch):
    source = pdf(tmp_path)
    before = source.read_bytes()
    original_open = Path.open

    def fail_artifact(self, *args, **kwargs):
        if self.name.startswith("pdf-extraction-") and args and args[0] == "xb":
            raise PermissionError("SYNTHETIC sidecar failure")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_artifact)
    result = module._pdf_extraction_contract(extraction(), source)
    assert result["extraction_artifact_error"] == {"status": "trace_unavailable", "error_type": "PermissionError"}
    assert "extraction_artifact" not in result
    assert result["partial"] and result["pdf_parse_status"] == "partial"
    assert result["pdf_text"].endswith(SENTINEL) and source.read_bytes() == before


@pytest.mark.parametrize("module,key", [(ich_m13a, "ich_m13a"), (fda_guidance, "fda_guidance")])
def test_original_outside_cache_is_copied_and_full_extraction_is_exported(module, key, tmp_path):
    source = pdf(tmp_path)
    before = source.read_bytes()
    parsed = extraction(partial=True)
    result = module._pdf_extraction_contract(parsed, source)
    root = Path(ich_m13a.app_config.CACHE_DIR)
    assert not source.is_relative_to(root) and Path(result["pdf_path"]).is_relative_to(root)
    assert source.read_bytes() == before
    binding = capture_documents({key: result}, root)
    members = export_document_members(binding, root)
    pdf_members = [body for name, body in members.items() if name.startswith("source_documents/")]
    extraction_members = [body for name, body in members.items() if name.startswith("source_extractions/")]
    assert pdf_members == [before] and len(extraction_members) == 1
    assert json.loads(extraction_members[0])["result"] == parsed
    assert binding["extractions"][0]["source_pdf_sha256"] == hashlib.sha256(before).hexdigest()


@pytest.mark.parametrize("module", [ich_m13a, fda_guidance])
def test_drifted_controlled_copy_is_not_overwritten_or_returned_as_acquired(module, tmp_path):
    source = pdf(tmp_path)
    original = source.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    directory = Path(ich_m13a.app_config.CACHE_DIR) / "pdf-source-contracts"
    directory.mkdir(parents=True)
    corrupt = directory / (digest + ".pdf")
    corrupt.write_bytes(b"%PDF-1.4\nSYNTHETIC corrupt existing copy")
    result = module._pdf_extraction_contract(extraction(), source)
    assert result["pdf_path"] == "" and result["partial"]
    assert result["extraction_artifact_error"]["status"] == "trace_unavailable"
    assert corrupt.read_bytes() == b"%PDF-1.4\nSYNTHETIC corrupt existing copy"
    assert source.read_bytes() == original
    binding = capture_documents({"fda_guidance": result}, Path(ich_m13a.app_config.CACHE_DIR))
    assert binding["status"] == "not_acquired" and binding["documents"] == []


@pytest.mark.asyncio
async def test_psg_download_failure_is_explicit_pdf_failure(monkeypatch):
    monkeypatch.setattr(fda_guidance, "_download_psg_with_fallback", AsyncMock(return_value={"psg_pdf_paths": []}))
    result = await fda_guidance._fetch_and_parse_psg_pdf("SYNTHETIC", "https://www.fda.gov/synthetic.pdf")
    assert result["pdf_download_status"] == "not_acquired" and result["pdf_parse_status"] == "not_attempted"
    assert result["status"] == "error" and assess_pdf_report_policy(result)["restricted"]


def source_dirs(tmp_path):
    for name in ("fda_drugs", "ema", "cde_trials", "cde_reflisted", "pmda", "pubmed"):
        (tmp_path / name).mkdir()
    return tmp_path


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["actual_discovered_pdf", "persisted_failed_pdf_json"])
async def test_strict_pdf_path_stops_old_parser_prompt_and_free_model(monkeypatch, tmp_path, kind):
    base = source_dirs(tmp_path)
    if kind == "actual_discovered_pdf":
        (base / "ema/SYNTHETIC_ema.pdf").write_bytes(b"%PDF-1.4\nSYNTHETIC NOT PARSED")
    else:
        (base / "pmda/SYNTHETIC_pmda.json").write_text(json.dumps({"products": [
            {"name": "SYNTHETIC", "pdf_parse_status": "parse_failed", "pdf_path": "DO_NOT_READ.pdf"}]}), encoding="utf-8")
    parser = Mock(side_effect=AssertionError("legacy PDF parser must not run"))
    prompt = Mock(side_effect=AssertionError("medical prompt must not be built"))
    model = AsyncMock(return_value=UNSAFE)
    monkeypatch.setattr(old_parser, "batch_parse_documents", parser)
    monkeypatch.setattr(llm_strict_report, "build_llm_prompt_strict", prompt)
    monkeypatch.setattr(llm_strict_report, "call_llm_api", model)
    result = await llm_strict_report.generate_llm_report_strict("SYNTHETIC", "task_synthetic", base)
    assert result["status"] == "success" and result["report_mode"] == "pdf_candidate_inventory"
    assert result["llm_status"] == "pdf_restricted" and result["review_status"] == "pending"
    assert result["medical_approval"] is False and result["parsed_documents"] == 0
    assert result["prompt_path"] == "" and result["prompt_length"] == 0
    text = Path(result["report_path"]).read_text(encoding="utf-8")
    assert "受限模式" in text and UNSAFE not in text
    saved = json.loads(Path(result["raw_response_path"]).read_text(encoding="utf-8"))
    assert saved["metadata"]["models_called"] == 0 and saved["pdf_report_policy"]["restricted"]
    parser.assert_not_called(); prompt.assert_not_called(); model.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("has_html", [False, True])
async def test_strict_no_pdf_txt_and_html_positive_paths_are_unchanged(monkeypatch, tmp_path, has_html):
    base = source_dirs(tmp_path)
    (base / "ema/SYNTHETIC_ema_parsed.txt").write_text("SYNTHETIC_TXT_POSITIVE_89231", encoding="utf-8")
    (base / "ema/SYNTHETIC_ema.json").write_text(json.dumps({"status": "success", "products": []}), encoding="utf-8")
    if has_html:
        (base / "ema/SYNTHETIC_ema.html").write_text("<p>SYNTHETIC HTML</p>", encoding="utf-8")
    parser = Mock(return_value={"SYNTHETIC_ema.html": "SYNTHETIC HTML"})
    model = AsyncMock(return_value="# SYNTHETIC no PDF model candidate")
    monkeypatch.setattr(old_parser, "batch_parse_documents", parser)
    monkeypatch.setattr(llm_strict_report, "call_llm_api", model)
    result = await llm_strict_report.generate_llm_report_strict("SYNTHETIC", "task_synthetic", base)
    assert result["status"] == "success" and "pdf_report_policy" not in result
    assert "SYNTHETIC_TXT_POSITIVE_89231" in model.call_args.args[0]
    assert "SYNTHETIC no PDF model candidate" in Path(result["report_path"]).read_text(encoding="utf-8")
    model.assert_awaited_once()
    assert parser.call_count == int(has_html)
