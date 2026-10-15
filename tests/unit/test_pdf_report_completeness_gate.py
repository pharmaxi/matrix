"""Synthetic offline report gates; no medical/human/PDF semantic approval."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

import llm_integration as llm
from pdf_report_policy import assess_pdf_report_policy, render_pdf_restricted_report


UNSAFE = "全文和全部表格完整。已证实疗效安全性，可按本模型临床建议用药。"
ROOT = Path(__file__).resolve().parents[2]
REAL_PHASE_DISPATCH = llm._call_llm


def failed_raw():
    return {"pmda": {"status": "partial", "products": [{
        "name": "SYNTHETIC IF", "pdf_path": "C:/DO_NOT_READ/original.pdf",
        "pdf_url": "https://www.pmda.go.jp/example.pdf", "pdf_download_status": "acquired",
        "pdf_parse_status": "parse_failed", "pdf_parsed": False,
        "professional_review_state": "pending", "error": "native worker failed",
        "if_text": "Original retained. END_ORIGINAL_DO_NOT_OMIT."}]}}


def native_coverage():
    return {"schema_version": "matrix-pdf-extraction-coverage/v1", "pages_total": 1, "pages_observed": 1,
            "text_complete": True, "tables_complete": True, "images_reviewed": True,
            "native_content_complete": True, "document_content_complete": False,
            "semantic_review": "not_performed", "ocr_performed": False}


@pytest.fixture(autouse=True)
def offline_models(monkeypatch):
    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    monkeypatch.setattr(llm.config, "ENABLE_TRANSLATION", True)
    monkeypatch.setattr(llm, "_provider_has_key", lambda: True)
    monkeypatch.setattr(llm, "_with_reference_preflight", lambda _, raw: {**raw, "reference_library":
        raw.get("reference_library", {"status": "not_found", "keyword_matches": [], "general_references": []})})
    for name in ("_call_claude", "_call_minimax", "_call_openai_compatible", "_call_llm", "_translate_evidence_batch"):
        monkeypatch.setattr(llm, name, AsyncMock(return_value=UNSAFE), raising=False)
    monkeypatch.setattr(llm, "_get_llm_cache", Mock(side_effect=AssertionError("PDF gate must precede cache")))


@pytest.mark.parametrize("entry", ["single", "dual"])
@pytest.mark.parametrize("combination", [False, True])
@pytest.mark.parametrize("enabled,key", [(True, True), (False, True), (True, False)])
@pytest.mark.asyncio
async def test_model_disabled_key_cache_single_and_combination_cannot_bypass(monkeypatch, entry, combination, enabled, key):
    raw = failed_raw(); before = deepcopy(raw)
    parsed = {"pmda": {"products": [{"pdf_parse_status": "parsed", "pdf_parsed": True,
              "pdf_parse_coverage": native_coverage(), "clinical_recommendation": UNSAFE}]}}
    monkeypatch.setattr(llm.config, "ENABLE_LLM", enabled)
    monkeypatch.setattr(llm, "_provider_has_key", lambda: key)
    call = llm._generate_report_core if entry == "single" else llm._generate_dual_report_core
    result = await call("SYNTHETIC A/B" if combination else "SYNTHETIC", raw, parsed, combination)
    report = result if isinstance(result, str) else result["template_report"]
    assert "PDF资料原件与候选清单（受限模式）" in report
    assert "逐页核对文本、全部表格及脚注" in report and "pending" in report
    assert "parse_failed" in report and UNSAFE not in report
    assert raw == before and raw["pmda"]["products"][0]["professional_review_state"] == "pending"
    for name in ("_call_claude", "_call_minimax", "_call_openai_compatible", "_call_llm", "_translate_evidence_batch"):
        getattr(llm, name).assert_not_awaited()
    llm._get_llm_cache.assert_not_called()
    if isinstance(result, dict):
        assert result["llm_report"] is None and result["llm_status"] == "pdf_restricted"
        assert result["pdf_report_policy"]["medical_approval"] is False


@pytest.mark.parametrize("mutation", [
    {}, {"pdf_parse_status": "partial"}, {"pdf_parse_coverage": {}},
    {"pdf_parse_status": {"untrusted": "parsed"}},
    {"pdf_parse_coverage": {**native_coverage(), "pages_observed": 0}},
    {"pdf_parse_coverage": {**native_coverage(), "tables_complete": False}},
    {"pdf_parse_coverage": {**native_coverage(), "images_reviewed": False}},
    {"pdf_parse_coverage": {**native_coverage(), "image_unreviewed_pages": [1]}},
    {"pdf_parse_coverage": {**native_coverage(), "failed_strategies": ["table.default"]}},
    {"pdf_parse_coverage": {**native_coverage(), "pages": [{"page": 1, "text_status": "extracted",
        "table_status": "failed", "image_status": "none_detected"}]}},
    {"pdf_parse_coverage": {**native_coverage(), "pages": [{"page": [], "coverage": []}]}},
    {"pdf_parse_coverage": {**native_coverage(), "document_content_complete": True, "semantic_review": "approved"}},
])
def test_missing_partial_image_error_and_untrusted_review_are_candidate_only(mutation):
    record = {"pdf_path": "DO_NOT_READ.pdf", "pdf_parse_status": "parsed", "pdf_parsed": True,
              "professional_review_state": "pending", **mutation}
    policy = assess_pdf_report_policy({"PMDA": {"products": [record]}})
    assert policy["restricted"] is True and policy["medical_approval"] is False
    assert policy["documents"][0]["review_status"] == "pending"
    assert policy["llm_report_allowed"] is False
    assert "受控来源绑定" in render_pdf_restricted_report("SYNTHETIC", policy)


@pytest.mark.parametrize("raw", [
    {}, {"fda": {"status": "success", "indications": "A selected label fragment."}},
    {"reference_library": {"items": [{"type": "pdf", "pdf_path": "guidelines/M10.pdf", "asset_path": "M10.pdf"}],
        "status": "success", "github_url": "https://github.com/pharmaxi/matrix/blob/abc/M10.pdf"}},
    {"pmda": {"products": [{"name": "unselected catalog-only product", "pdf_path": "", "pdf_parsed": False,
                            "if_pdf_url": "https://www.pmda.go.jp/only-a-link.pdf"}]}},
])
def test_no_consumed_pdf_and_library_metadata_are_not_blocked(raw):
    policy = assess_pdf_report_policy(raw)
    assert policy["restricted"] is False and policy["documents"] == []


@pytest.mark.parametrize("record", [
    {"file_type": "pdf", "text": "Extracted text without coverage."},
    {"path": "C:/DO_NOT_READ/legacy.pdf", "text": "Legacy extracted paragraph."},
    {"source_url": "https://example.org/legacy.PDF?download=1", "full_text": "Legacy extraction."},
    native_coverage(),
])
def test_legacy_and_direct_coverage_objects_cannot_hide_consumed_pdf(record):
    assert assess_pdf_report_policy({"legacy": record})["restricted"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["single", "dual"])
@pytest.mark.parametrize("allow_llm", [False, True])
async def test_public_entries_keep_originals_no_model_translation_and_candidate_ledger(entry, allow_llm):
    raw = failed_raw(); before = deepcopy(raw)
    call = llm.generate_report if entry == "single" else llm.generate_dual_report
    result = await call("SYNTHETIC", raw, {}, allow_llm=allow_llm)
    report = result if isinstance(result, str) else result["template_report"]
    assert "受限模式" in report and UNSAFE not in report
    assert raw == before
    llm._translate_evidence_batch.assert_not_awaited()
    if entry == "single":
        assert "Original retained. END_ORIGINAL_DO_NOT_OMIT." in report
    else:
        assert result["llm_status"] == "pdf_restricted" and result["llm_report"] is None
        assert result["pdf_report_policy"]["enforced"] is True
        assert result["translation_audit"]["professional_review_status"] == "pending"
        assert "Original retained. END_ORIGINAL_DO_NOT_OMIT." in json.dumps(result["translation_audit"], ensure_ascii=False)
        assert result["runtime_candidate_ledger"]["medical_approval"] is False


@pytest.mark.parametrize("builder", ["_build_template_report", "_build_combination_template_report"])
def test_direct_templates_cannot_inject_unrelated_clinical_recommendations(builder):
    report = getattr(llm, builder)("SYNTHETIC", failed_raw(), {"fda_label": {"indications": UNSAFE}})
    assert "受限模式" in report and UNSAFE not in report
    assert "80.00%" not in report and "## 7. 安全性信息" not in report


@pytest.mark.asyncio
@pytest.mark.parametrize("call,phase", [(llm._generate_phase1_report, 1), (llm._generate_phase2_report, 2)])
async def test_private_two_phase_entry_cannot_bypass(call, phase):
    result = await call("SYNTHETIC", failed_raw(), {})
    assert result["phase"] == phase and result["llm_status"] == "pdf_restricted"
    assert result["quality_score"] == 0 and UNSAFE not in result["report_content"]
    llm._call_llm.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", [1, 2])
async def test_public_two_phase_entry_cannot_bypass(phase):
    result = await llm.generate_two_phase_report("SYNTHETIC", failed_raw(), {}, phase)
    assert result["pdf_report_policy"]["restricted"] is True
    llm._call_llm.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("source_kind", ["pdf", "json"])
async def test_legacy_source_directory_without_pdf_coverage_never_calls_model(tmp_path, monkeypatch, source_kind):
    sources = tmp_path / "sources" / "pmda" / "task"; sources.mkdir(parents=True)
    path = sources / ("original." + source_kind)
    path.write_bytes(b"%PDF-1.7\nnot parsed" if source_kind == "pdf" else json.dumps(failed_raw()).encode())
    generator = llm.LLMReportGenerator()
    monkeypatch.setattr(generator, "_call_llm", AsyncMock(return_value=UNSAFE))
    result = await generator.generate_report(sources, tmp_path / "candidate.md")
    assert result["status"] == "success" and result["report_mode"] == "pdf_candidate_inventory"
    assert result["quality_check"]["content_review_status"] == "pending"
    assert result["completeness_score"] == 0
    assert "受限模式" in Path(result["report_path"]).read_text(encoding="utf-8")
    assert UNSAFE not in Path(result["report_path"]).read_text(encoding="utf-8")
    generator._call_llm.assert_not_awaited()


@pytest.mark.asyncio
async def test_cached_plain_report_cannot_leak_after_pdf_status_changes(monkeypatch):
    cache = Mock(); cache.get.return_value = (UNSAFE, True)
    monkeypatch.setattr(llm, "_get_llm_cache", Mock(return_value=cache))
    clean = {"fda": {"status": "success", "generic_name": "SYNTHETIC"}}
    assert await llm._generate_report_core("SYNTHETIC", clean, {}) == UNSAFE
    assert cache.get.call_count == 1
    failed = {**clean, **failed_raw()}
    assert UNSAFE not in await llm._generate_report_core("SYNTHETIC", failed, {})
    assert cache.get.call_count == 1
    assert llm._llm_cache_key("SYNTHETIC", clean, {}) != llm._llm_cache_key("SYNTHETIC", failed, {})


@pytest.mark.asyncio
async def test_actual_word_contains_restricted_inventory_not_model_or_template_clinical_advice(tmp_path, monkeypatch):
    import report_generator
    from docx import Document
    result = await llm._generate_dual_report_core("SYNTHETIC", failed_raw(), {"fda_label": {"indications": UNSAFE}})
    monkeypatch.setattr(report_generator.config, "OUTPUT_DIR", tmp_path)
    output, _ = report_generator.save_report("SYNTHETIC", result["template_report"], failed_raw(), {}, {})
    word = Document(output)
    text = "\n".join(paragraph.text for paragraph in word.paragraphs) + "\n" + "\n".join(
        cell.text for table in word.tables for row in table.rows for cell in row.cells)
    assert "受限模式" in text and "parse_failed" in text and "pending" in text
    assert UNSAFE not in text and "80.00%" not in text


@pytest.mark.asyncio
async def test_independent_controlled_source_bindings_use_unchanged_gate_not_raw_pdf_state(monkeypatch):
    fixture = ROOT / ".agents/skills/drug-research-report/tests/fixtures/evidence_bundle.json"
    bundle = json.loads(fixture.read_text(encoding="utf-8"))
    result = await llm.generate_dual_report("SYNTHETIC", failed_raw(), {}, evidence_bundle=bundle, allow_llm=False)
    assert result["llm_status"] == "controlled_evidence"
    assert result["controlled_evidence_bridge"]["report"] is not None
    assert result["pdf_report_policy"]["enforced"] is False
    assert "## 14 参考文献与附件" in result["template_report"]
    assert result["report_bridge"]["medical_approval"] is False
    broken = deepcopy(bundle); broken["evidence"][0]["support_review"] = "not_checked"
    with pytest.raises(ValueError, match="支持性未核对"):
        await llm.generate_dual_report("SYNTHETIC", failed_raw(), {}, evidence_bundle=broken, allow_llm=False)


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", [1, 2])
async def test_no_pdf_two_phase_reuses_configured_provider(monkeypatch, phase):
    monkeypatch.setattr(llm, "_call_llm", REAL_PHASE_DISPATCH)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "openai")
    provider = AsyncMock(return_value="# 合成候选正文\n\n仅测试调度，不作为医学证据。")
    monkeypatch.setattr(llm, "_call_openai_compatible", provider)
    result = await llm.generate_two_phase_report("SYNTHETIC", {}, {}, phase)
    assert result["llm_status"] == "success" and "合成候选正文" in result["report_content"]
    assert result["quality_score_kind"] == "mechanical_structure_only"
    assert provider.await_count == phase
    llm._call_claude.assert_not_awaited(); llm._call_minimax.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", [1, 2])
@pytest.mark.parametrize("mode", ["disabled", "no_api_key", "failed", "empty"])
async def test_no_pdf_two_phase_disabled_missing_key_or_failure_is_explicit_fallback(monkeypatch, phase, mode):
    monkeypatch.setattr(llm, "_call_llm", REAL_PHASE_DISPATCH)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "openai")
    monkeypatch.setattr(llm.config, "ENABLE_LLM", mode != "disabled")
    monkeypatch.setattr(llm, "_provider_has_key", lambda: mode != "no_api_key")
    provider = AsyncMock(side_effect=RuntimeError("synthetic failure")) if mode == "failed" else AsyncMock(return_value="")
    monkeypatch.setattr(llm, "_call_openai_compatible", provider)
    result = await llm.generate_two_phase_report("SYNTHETIC", {}, {}, phase)
    assert result["llm_status"] == ("failed" if mode in {"failed", "empty"} else mode)
    assert result["quality_score"] == 0 and "降级模式提示" in result["report_content"]
    assert UNSAFE not in result["report_content"]
    assert provider.await_count == (0 if mode in {"disabled", "no_api_key"} else 1)


@pytest.mark.asyncio
async def test_second_phase_provider_failure_keeps_explicit_failed_template(monkeypatch):
    monkeypatch.setattr(llm, "_call_llm", REAL_PHASE_DISPATCH)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "openai")
    provider = AsyncMock(side_effect=["# 第一阶段合成候选", RuntimeError("synthetic second failure")])
    monkeypatch.setattr(llm, "_call_openai_compatible", provider)
    result = await llm.generate_two_phase_report("SYNTHETIC", {}, {}, 2)
    assert provider.await_count == 2 and result["llm_status"] == "failed"
    assert result["quality_score"] == 0 and result["improvement"] == 0
    assert "降级模式提示" in result["report_content"]
