"""Offline translation-contract tests: no credentials, network or paid models."""

import asyncio
import copy
import json

import pytest

from translation_quality import (
    format_translation_audit_markdown,
    split_text,
    translate_payloads,
)


def run(raw, parsed=None, translator=None, **kwargs):
    return asyncio.run(translate_payloads(raw, parsed or {}, translator, **kwargs))


def fake_translator(translations):
    async def translate(request):
        assert request["target_language"] == "zh-CN"
        return {"segments": [{"id": item["id"], "translation": translations[item["text"]]}
                             for item in request["segments"]]}
    return translate


@pytest.mark.parametrize("source,translation", [
    ("<p>The dose must be &lt;= 10 mg.</p>", "剂量必须≤ 10 mg。"),
    ("<table><tr><td>The dose is < 10 mg.</td></tr></table>", "剂量为< 10 mg。"),
    ("<p>AUC<sub>0</sub> is > 10 ng/mL.</p>", "AUC<sub>0</sub>为> 10 ng/mL。"),
])
def test_html_delimiters_are_not_clinical_comparison_symbols(source, translation):
    out, _, audit = run({"text": source}, translator=fake_translator({source: translation}))
    assert out["text"] == translation
    assert "comparison_symbol_mismatch" not in [i["code"] for i in audit["issues"]]
    assert audit["segments"][0]["original"] == source
    assert audit["professional_review_status"] == "pending"


@pytest.mark.parametrize("translation", ["剂量必须< 10 mg。", "剂量必须≥ 10 mg。", "剂量必须为10 mg。"])
def test_visible_comparator_changes_remain_blocked_after_html_normalization(translation):
    source = "<p>The dose must be &lt;= 10 mg.</p>"
    out, _, audit = run({"text": source}, translator=fake_translator({source: translation}))
    assert out["text"] == source
    assert "comparison_symbol_mismatch" in [i["code"] for i in audit["issues"]]


def test_nested_english_japanese_translation_source_paths_and_input_immutability():
    raw = {"FDA": {"status": "success", "url": "https://example.test/label/10.pdf",
                   "dose": "The dose is 10 mg.", "id": "NDA-020702"},
           "PMDA": {"sections": [{"text": "食後に10 mgを投与する。"}]}}
    parsed = {"fda_label": {"route": "Oral", "already_chinese": "口服给药。"}}
    before_raw, before_parsed = copy.deepcopy(raw), copy.deepcopy(parsed)
    out_raw, out_parsed, audit = run(raw, parsed, fake_translator({
        "The dose is 10 mg.": "剂量为10 mg。", "食後に10 mgを投与する。": "餐后给予10 mg。",
        "Oral": "口服",
    }))
    assert raw == before_raw and parsed == before_parsed
    assert out_raw["FDA"]["dose"] == "剂量为10 mg。"
    assert out_raw["PMDA"]["sections"][0]["text"] == "餐后给予10 mg。"
    assert out_parsed["fda_label"]["route"] == "口服"
    assert out_raw["FDA"]["status"] == "success"
    assert out_raw["FDA"]["url"] == raw["FDA"]["url"]
    assert audit["coverage"]["candidate_fields"] == 3
    assert audit["status"] == "machine_checked_pending_review"
    assert audit["professional_review_required"] is True
    assert audit["professional_review_status"] == "pending"
    assert {s["source_language"] for s in audit["segments"]} == {"ja", "en_or_other_latin"}
    assert any(s["path"] == "/raw_data/PMDA/sections/0/text" for s in audit["segments"])
    json.dumps(audit, ensure_ascii=False)  # audit can be archived without a custom encoder


def test_lossless_stable_long_text_segmentation_and_bounded_batches():
    source = ("The medicine is absorbed rapidly.\n" * 121) + "Final sentence."
    chunks = split_text(source, 128)
    assert "".join(chunks) == source
    assert all(0 < len(chunk) <= 128 for chunk in chunks)
    assert split_text(source, 128) == chunks
    calls = []

    async def translator(request):
        calls.append(request)
        return {"segments": [{"id": item["id"], "translation": "药物迅速吸收。" * 6}
                             for item in reversed(request["segments"])]}

    first_raw, _, first = run({"label": {"text": source}}, translator=translator,
                             max_segment_chars=128, max_batch_chars=256)
    _, _, second = run({"label": {"text": source}}, translator=translator,
                       max_segment_chars=128, max_batch_chars=256)
    assert len(calls) > 2
    assert all(sum(len(s["text"]) for s in call["segments"]) <= 256 for call in calls)
    assert "".join(s["original"] for s in first["segments"]) == source
    assert [s["id"] for s in first["segments"]] == [s["id"] for s in second["segments"]]
    assert first["coverage"]["unverified_segments"] == 0
    assert first_raw["label"]["text"] != source
    assert first["coverage"]["source_characters"] == len(source)


def test_missing_segment_retains_entire_original_leaf_and_successful_candidate():
    source = "Take the medicine with food. " * 8

    async def translator(request):
        return {"segments": [{"id": s["id"], "translation": "请随餐服用本药物。"}
                             for s in request["segments"][1:]]}

    result, _, audit = run({"text": source}, translator=translator,
                           max_segment_chars=64, max_batch_chars=1000)
    assert result["text"] == source
    assert any(i["code"] == "missing_segment" for i in audit["issues"])
    assert audit["coverage"]["machine_checked_segments"] > 0
    assert audit["coverage"]["machine_checked_fields"] == 0
    assert all(s["applied_to_payload"] is False for s in audit["segments"])
    assert audit["fields"][0]["original_retained"] is True


@pytest.mark.parametrize("translation,issue", [
    ("剂量为20 mg。", "numeric_mismatch"),
    ("剂量为10 g。", "unit_mismatch"),
    ("剂量为10 毫克。", "unit_mismatch"),
    ("The dose is 10 mg.", "source_language_remaining"),
    (" ", "empty_or_non_string_translation"),
    (None, "empty_or_non_string_translation"),
    ("剂量the dose is 10 mg every day", "possible_untranslated_latin_text"),
])
def test_invalid_translation_is_rejected_and_original_is_preserved(translation, issue):
    source = "The dose is 10 mg."
    raw, _, audit = run({"text": source}, translator=fake_translator({source: translation}))
    assert raw["text"] == source
    assert audit["status"] == "unverified"
    assert issue in audit["segments"][0]["issues"]


def test_japanese_residual_and_comparison_symbol_changes_are_rejected():
    source = "投与量は≤10 mgとする。"
    raw, _, audit = run({"PMDA": {"text": source}}, translator=fake_translator({source: "投与量は≥10 mg。"}))
    assert raw["PMDA"]["text"] == source
    assert {"japanese_remaining", "comparison_symbol_mismatch"}.issubset(audit["segments"][0]["issues"])


@pytest.mark.parametrize("source,translation", [
    ("Dissolve 10 mg in 20 mL.", "将20 mg溶于10 mL。"),
    ("Exposure was 10 ng·h/mL and 20 ng·h/L.", "暴露量分别为10 ng·h/L和20 ng·h/mL。"),
])
def test_swapped_number_unit_pairs_fail_even_when_global_counts_match(source, translation):
    raw, _, audit = run({"text": source}, translator=fake_translator({source: translation}))
    issues = audit["segments"][0]["issues"]
    assert raw["text"] == source
    assert "numeric_mismatch" not in issues
    assert "unit_mismatch" not in issues
    assert "number_unit_pair_mismatch" in issues


def test_missing_duplicate_unexpected_and_malformed_ids():
    source = "Absorption"

    async def duplicate(request):
        item = {"id": request["segments"][0]["id"], "translation": "吸收"}
        return {"segments": [item, item]}

    async def unknown(request):
        return {"segments": [{"id": request["segments"][0]["id"], "translation": "吸收"},
                             {"id": "invented", "translation": "吸收"}]}

    async def malformed(request):
        return {"segments": [{"id": [], "translation": "吸收"}]}

    for translator, code in [(duplicate, "duplicate_segment_id"), (unknown, "unexpected_segment_id"),
                             (malformed, "invalid_response_item")]:
        raw, _, audit = run({"text": source}, translator=translator)
        assert raw["text"] == source
        assert code in audit["segments"][0]["issues"]


@pytest.mark.parametrize("response", ["not JSON", [], {}, {"segments": "wrong type"}])
def test_response_contract_does_not_accept_freeform_summaries(response):
    async def translator(request):
        return response
    raw, _, audit = run({"text": "Absorption"}, translator=translator)
    assert raw["text"] == "Absorption"
    assert audit["segments"][0]["issues"] == ["invalid_response_schema"]


def test_provider_error_no_configuration_and_timeout_are_audited_without_secrets():
    async def failure(request):
        raise RuntimeError("secret-token-should-not-appear")

    async def slow(request):
        await asyncio.sleep(0.1)

    for translator, code in [(failure, "translator_error:RuntimeError"),
                             (None, "translator_not_configured"),
                             (slow, "translator_error:TimeoutError")]:
        raw, _, audit = run({"text": "Absorption"}, translator=translator, timeout_seconds=0.01)
        assert raw["text"] == "Absorption"
        assert audit["segments"][0]["issues"] == [code]
        assert "secret-token" not in json.dumps(audit)


def test_all_originals_and_rejected_candidates_are_in_markdown_without_truncation():
    source = "The dose is 10 mg. " * 100

    async def translator(request):
        return {"segments": [{"id": s["id"], "translation": "剂量为20 mg。"}
                             for s in request["segments"]]}

    _, _, audit = run({"FDA": {"body": source}}, translator=translator,
                     max_segment_chars=64, max_batch_chars=128)
    markdown = format_translation_audit_markdown(audit)
    assert markdown == format_translation_audit_markdown(audit)
    for segment in audit["segments"]:
        assert segment["id"] in markdown
        assert segment["original"] in markdown
        assert segment["translation"] in markdown
        assert segment["path"] in markdown
    assert "未核验" in markdown
    assert "专业语义复核：待完成" in markdown


def test_chinese_identifiers_metadata_and_units_are_preserved_and_skips_explained():
    raw = {"source": "FDA", "status": "success", "url": "https://example.test/5.pdf",
           "id": "NDA 1234", "doi": "10.1000/example", "path": "D:/data/source.pdf",
           "language": "en", "body": "本品口服给药，Cmax 为20 ng/mL。", "empty": "", "pk": "20 ng/mL"}

    async def must_not_call(request):
        raise AssertionError("translator should not be called")

    result, _, audit = run(raw, translator=must_not_call)
    assert result == raw
    assert audit["status"] == "not_required"
    assert len(audit["skipped_fields"]) == len(raw)
    assert audit["coverage"]["machine_checked_segment_percent"] is None


def test_han_only_pmda_text_is_explicitly_language_ambiguous():
    _, _, audit = run({"PMDA": {"heading": "用法用量"}})
    assert audit["segments"][0]["source_language"] == "ja_or_zh"
    assert audit["segments"][0]["status"] == "unverified"


def test_hard_cut_and_path_escaping_are_lossless():
    text = "LongUnbrokenWord" * 100
    assert "".join(split_text(text, 32)) == text
    _, _, audit = run({"source/key~": {"text": text}}, max_segment_chars=32, max_batch_chars=64)
    assert audit["segments"][0]["path"] == "/raw_data/source~1key~0/text"


def test_invalid_limits_are_rejected_before_any_work():
    with pytest.raises(ValueError):
        run({}, max_segment_chars=12)
    with pytest.raises(ValueError):
        run({}, max_segment_chars=100, max_batch_chars=99)
    with pytest.raises(ValueError):
        run({}, timeout_seconds=0)
