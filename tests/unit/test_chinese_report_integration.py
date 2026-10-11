"""Offline contract tests; no live model or regulator calls."""
from copy import deepcopy
from unittest.mock import AsyncMock
from types import SimpleNamespace

import pytest
import llm_integration as llm


@pytest.fixture(autouse=True)
def no_live_calls(monkeypatch):
    monkeypatch.setattr(llm.config, "ENABLE_LLM", False)
    monkeypatch.setattr(llm, "_get_llm_cache", lambda: None)


@pytest.mark.asyncio
async def test_disabled_retains_full_english_and_marks_unverified():
    original = "The dose is 10 mg. " * 800 + "Do not use in severe renal impairment."
    raw = {"fda": {"status": "success", "clinical_pharmacology": original}}
    before = deepcopy(raw)
    report = await llm.generate_report("example", raw, {})
    assert "Do not use in severe renal impairment." in report
    assert "translator_not_configured" in report
    assert "专业语义复核" in report
    assert raw == before


@pytest.mark.asyncio
async def test_translation_is_applied_to_report_and_original_retained(monkeypatch):
    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    monkeypatch.setattr(llm.config, "ENABLE_TRANSLATION", True)
    monkeypatch.setattr(llm, "_provider_has_key", lambda: True)
    async def translate(request):
        return {"segments": [{"id": s["id"], "translation": "给药剂量为10 mg。"} for s in request["segments"]]}
    monkeypatch.setattr(llm, "_translate_evidence_batch", translate)
    core = AsyncMock(return_value="正文")
    monkeypatch.setattr(llm, "_generate_report_core", core)
    raw = {"FDA (openFDA)": {"clinical_pharmacology": "The dose is 10 mg."}}
    report = await llm.generate_report("example", raw, {})
    translated = core.call_args.args[1]
    assert translated["FDA (openFDA)"]["clinical_pharmacology"] == "给药剂量为10 mg。"
    assert "The dose is 10 mg." in report
    assert "给药剂量为10 mg。" in report
    assert "待完成" in report
    assert raw["FDA (openFDA)"]["clinical_pharmacology"] == "The dose is 10 mg."


@pytest.mark.asyncio
async def test_rate_limited_dual_does_not_call_provider(monkeypatch):
    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    translator = AsyncMock(side_effect=AssertionError("network forbidden"))
    monkeypatch.setattr(llm, "_translate_evidence_batch", translator)
    result = await llm.generate_dual_report("example", {"PMDA": {"note": "腎機能障害患者では検討されていない。"}}, {}, allow_llm=False)
    translator.assert_not_called()
    assert result["llm_report"] is None
    assert result["translation_audit"]["status"] == "unverified"
    # The readable ordinary report summarizes its audit; the complete original
    # remains available in the same result's audit and candidate package.
    assert "runtime_candidate_bilingual.md" in result["template_report"]
    assert any(field["original"]=="腎機能障害患者では検討されていない。" for field in result["translation_audit"]["fields"])
    assert any(unit["original_text"]=="腎機能障害患者では検討されていない。" for unit in result["runtime_candidate_ledger"]["units"])


def test_cache_changes_with_parsed_evidence_and_provider(monkeypatch):
    key1 = llm._llm_cache_key("sample", {}, {"pk": "10"})
    assert key1 != llm._llm_cache_key("sample", {}, {"pk": "20"})
    assert key1 != llm._llm_cache_key("sample", {}, {"pk": "10"}, True)
    monkeypatch.setattr(llm, "LLM_PROVIDER", "different_provider")
    assert key1 != llm._llm_cache_key("sample", {}, {"pk": "10"})


@pytest.mark.parametrize("raw_key,canonical", [
    ("fda", "fda_drugs"), ("FDA (openFDA)", "fda_drugs"),
    ("fda_guid", "fda_guidance"), ("FDA PSG", "fda_guidance"),
    ("CDE 临床试验", "cde_pub"), ("cde_trials", "cde_pub"),
])
def test_web_and_cli_source_aliases(raw_key, canonical):
    source = {"status": "success", "note": "test"}
    assert llm._get_source_data({raw_key: source}, canonical) is source


def test_missing_warning_is_not_absence_of_warning():
    prompt = llm._build_prompt("sample", {}, {})
    assert "未获取黑框警告字段" in prompt
    assert "（无黑框警告）" not in prompt


def test_selected_provider_key_is_required(monkeypatch):
    monkeypatch.setattr(llm, "LLM_PROVIDER", "anthropic")
    monkeypatch.setattr(llm.config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(llm.config, "OPENAI_API_KEY", "unrelated-key")
    assert not llm._provider_has_key()
    monkeypatch.setattr(llm, "LLM_PROVIDER", "deepseek")
    monkeypatch.setattr(llm.config, "OPENAI_API_KEY", "")
    monkeypatch.setattr(llm.config, "OPENAI_API_KEY_THIRD", "configured-test-key")
    assert llm._provider_has_key()


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["length", "content_filter", None])
async def test_truncated_model_response_is_not_success(monkeypatch, reason):
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(
            finish_reason=reason, message=SimpleNamespace(content="不完整的报告"))])
    )))
    monkeypatch.setattr(llm, "_get_openai_compatible_client", lambda: client)
    with pytest.raises(ValueError, match="未完整结束"):
        await llm._call_openai_compatible("test")


@pytest.mark.asyncio
async def test_complete_claude_collects_all_text_blocks(monkeypatch):
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text="第一段"),
                                        SimpleNamespace(type="text", text="第二段")]
    )))
    monkeypatch.setattr(llm, "_get_anthropic_client", lambda: client)
    assert await llm._call_claude("test") == "第一段\n第二段"


def test_provenance_does_not_invent_confidence_or_fetch_date():
    report = llm._build_data_source_chapter({"FDA (openFDA)": {"status": "success"}}, {})
    assert "未记录" in report
    assert "所有跨源数据字段均保持一致" not in report
    assert "高置信度" not in report
