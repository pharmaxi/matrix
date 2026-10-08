"""Offline candidate preservation and hostile/stale audit controls."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import zipfile

import pytest

from runtime_candidate_ledger import (build_runtime_candidate_ledger, export_runtime_candidate_package,
                                      runtime_candidate_members, read_generated_report_member)
from translation_quality import translate_payloads


def prepare(raw=None, parsed=None, translator=None, **kwargs):
    raw = raw if raw is not None else {
        "pubmed": {"status": "success", "coverage": {"retrieved": 1, "total_hits": 7, "search_complete": False},
                   "articles": [{"pmid": "SYN-1", "url": "https://example.test/one", "abstract": "The dose was 10 mg. No response was measured."}]},
        "Chinese": {"status": "success", "text": "未获得研究者批准；不得直接用于项目。"},
        "reference_library": {"status": "error", "unclosed_items": [{"text": "原件待核"}]}}
    parsed = parsed if parsed is not None else {"derived": {"text": "This is a parsed field."}}
    # Match the unique report entry's explicit bibliography exclusion.
    _, _, audit = asyncio.run(translate_payloads({k: v for k, v in raw.items() if k != "reference_library"},
                                               parsed, translator, **kwargs))
    return raw, parsed, audit


def build(raw, parsed, audit):
    return build_runtime_candidate_ledger("SYNTHETIC", raw, parsed, audit)


def test_all_fields_chinese_metadata_failed_retrieval_and_unknown_origin_remain_unapproved():
    raw, parsed, audit = prepare()
    raw_before, audit_before = deepcopy(raw), deepcopy(audit)
    ledger = build(raw, parsed, audit)
    assert ledger["kind"] == "runtime_candidate_ledger"
    assert ledger["coverage"]["clinical_claims_created"] == 0
    assert ledger["local_reference_snapshot"] == raw["reference_library"]
    paths = {u["json_pointer"]: u for u in ledger["units"]}
    assert paths["/raw_data/Chinese/text"]["original_text"] == raw["Chinese"]["text"]
    assert paths["/raw_data/pubmed/articles/0/pmid"]["role"] == "metadata_or_unselected_text"
    abstract = paths["/raw_data/pubmed/articles/0/abstract"]
    assert abstract["declared_url"] == "https://example.test/one"
    assert abstract["translation"]["status"] == "not_provided"
    assert abstract["translation_attempts"][0]["issues"] == ["translator_not_configured"]
    derived = paths["/parsed_data/derived/text"]
    assert derived["source_association"] == "unconfirmed_parsed_payload_origin"
    assert derived["source_payload_sha256"] is None and derived["declared_url"] is None
    assert all(u["status"] == "candidate" and not u["human_approved"] and u["support_review"] == "not_checked" for u in ledger["units"])
    assert ledger["sources"][0]["file_sha256"] is None
    assert raw == raw_before and audit == audit_before


def test_long_multi_segment_text_complete_accepted_candidate_and_failed_attempts():
    original = ("The dose was 10 mg. No response was measured. " * 200) + "END-tail"
    async def translate(request):
        return {"segments": [{"id": s["id"], "translation": s["text"].replace("The dose was", "剂量为").replace("No response was measured", "未测定反应").replace("END-tail", "尾段")} for s in request["segments"]]}
    raw, parsed, audit = prepare({"FDA": {"text": original}}, {}, translate, max_segment_chars=200, max_batch_chars=1000)
    ledger = build(raw, parsed, audit)
    unit = ledger["units"][0]
    assert unit["original_text"] == original and len(unit["translation_attempts"]) > 30
    assert unit["translation"]["status"] == "machine_checked"
    assert unit["translation"]["text"].endswith("尾段")
    assert "10 mg" in unit["translation"]["text"] and not unit["translation"]["human_approved"]


@pytest.mark.parametrize("mutate", [
    lambda raw, parsed, a: raw["pubmed"]["articles"][0].update(abstract="changed"),
    lambda raw, parsed, a: a["fields"].pop(),
    lambda raw, parsed, a: a["skipped_fields"].pop(),
    lambda raw, parsed, a: a["segments"][0].update(original="truncated"),
    lambda raw, parsed, a: a["segments"][0].update(path="/other/source"),
    lambda raw, parsed, a: a["fields"][0].update(source="false-source"),
    lambda raw, parsed, a: a["coverage"].update(candidate_fields=0),
    lambda raw, parsed, a: a.update(professional_review_status="approved"),
    lambda raw, parsed, a: a["segments"].append(deepcopy(a["segments"][0])),
    lambda raw, parsed, a: a["segments"][0].update(applied_to_payload=True),
    lambda raw, parsed, a: a.update(issues=[]),
])
def test_stale_misaligned_truncated_or_forged_audit_rejected(mutate):
    raw, parsed, audit = prepare()
    mutate(raw, parsed, audit)
    with pytest.raises(ValueError, match="runtime_candidate_ledger"):
        build(raw, parsed, audit)


def test_machine_success_cannot_bypass_numeric_or_comparator_checks():
    async def translate(request):
        return {"segments": [{"id": s["id"], "translation": "剂量必须≤10 mg。"} for s in request["segments"]]}
    raw, parsed, audit = prepare({"FDA": {"text": "The dose must be <=10 mg."}}, {}, translate)
    assert audit["status"] == "machine_checked_pending_review"
    audit["fields"][0]["translation"] = "剂量必须<100 mg。"
    audit["segments"][0]["translation"] = "剂量必须<100 mg。"
    with pytest.raises(ValueError, match="invalid/incomplete translation"):
        build(raw, parsed, audit)


def test_rejected_candidate_is_preserved_without_applied_translation():
    async def translate(request):
        return {"segments": [{"id": s["id"], "translation": "剂量为100 mg。"} for s in request["segments"]]}
    raw, parsed, audit = prepare({"FDA": {"text": "The dose was 10 mg."}}, {}, translate)
    unit = build(raw, parsed, audit)["units"][0]
    assert unit["translation"]["text"] is None
    assert unit["translation_attempts"][0]["translation"] == "剂量为100 mg。"
    assert "numeric_mismatch" in unit["issues"]


def test_empty_inputs_keep_zero_denominator_and_no_claims():
    raw, parsed, audit = prepare({}, {})
    ledger = build(raw, parsed, audit)
    assert ledger["units"] == [] and ledger["sources"] == []
    assert ledger["coverage"]["complete_supplied_string_fields"] == 0


def test_json_object_order_is_not_drift_and_cached_abstract_never_becomes_full_document():
    raw, parsed, audit = prepare({"PubMed": {"status": "success", "from_cache": True,
        "access_level": "fulltext", "declared_sha256": "0" * 64,
        "coverage": {"total_hits": 100, "retrieved": 1, "truncated": True},
        "abstract": "A synthetic abstract only."}, "Chinese": {"text": "中文原句"}}, {})
    ledger = build(raw, parsed, audit)
    reordered = json.loads(json.dumps(raw, sort_keys=True))
    assert build(reordered, parsed, audit) == ledger
    runtime_candidate_members("SYNTHETIC", reordered, parsed, audit, ledger)
    source = next(s for s in ledger["sources"] if s["source_key"] == "PubMed")
    assert source["coverage"]["truncated"] is True and source["file_sha256"] is None
    assert source["source_file_read"] is False
    assert all(u["document_state"] == "runtime_payload_field" and
               u["scope"] == "complete_supplied_payload_field_not_original_document" for u in ledger["units"])


def test_json_pointer_escaping_and_source_association_do_not_guess_aliases():
    raw, parsed, audit = prepare({"a/b": {"t~ext": "中文原文", "url": "file:///private/secret.pdf"}},
                                {"a_b": {"text": "中文派生字段"}})
    ledger = build(raw, parsed, audit)
    paths = {u["json_pointer"]: u for u in ledger["units"]}
    assert paths["/raw_data/a~1b/t~0ext"]["original_text"] == "中文原文"
    assert paths["/raw_data/a~1b/t~0ext"]["declared_url"] is None
    assert paths["/parsed_data/a_b/text"]["source_association"] == "unconfirmed_parsed_payload_origin"


def test_export_fixed_objects_only_and_existing_output_refused(tmp_path, monkeypatch):
    raw, parsed, audit = prepare({"FDA": {"text": "中文字段", "local_file": str(tmp_path / "NEVER_READ-secret.pdf")}}, {})
    ledger = build(raw, parsed, audit)
    real_read = Path.read_bytes
    def guarded(path):
        assert path.name != "NEVER_READ-secret.pdf"
        return real_read(path)
    monkeypatch.setattr(Path, "read_bytes", guarded)
    out = tmp_path / "new-run"
    result = export_runtime_candidate_package(out, "SYNTHETIC", raw, parsed, audit, ledger)
    with zipfile.ZipFile(result["zip_path"]) as archive:
        assert set(archive.namelist()) == {"raw_data.json", "parsed_data.json", "translation_audit.json",
                                          "runtime_candidate_ledger.json", "runtime_candidate_bilingual.md", "runtime_candidate_manifest.json"}
        assert json.loads(archive.read("raw_data.json")) == raw
        assert "中文字段" in archive.read("runtime_candidate_bilingual.md").decode("utf-8")
    with pytest.raises(FileExistsError):
        export_runtime_candidate_package(out, "SYNTHETIC", raw, parsed, audit, ledger)
    ledger["units"][0]["original_text"] = "tampered"
    with pytest.raises(ValueError, match="snapshot drift"):
        runtime_candidate_members("SYNTHETIC", raw, parsed, audit, ledger)


def test_only_explicit_generated_report_bytes_are_packed_and_outputs_are_bound(tmp_path):
    import hashlib
    raw, parsed, audit = prepare({}, {})
    ledger = build(raw, parsed, audit)
    output = tmp_path / "output"; output.mkdir()
    report = output / "own.md"; report.write_bytes(b"same generated report")
    pair = read_generated_report_member(report, output, "markdown", expected_sha256=hashlib.sha256(report.read_bytes()).hexdigest())
    members = runtime_candidate_members("SYNTHETIC", raw, parsed, audit, ledger, generated_report=pair)
    assert members["report.md"] == report.read_bytes()
    assert json.loads(members["runtime_candidate_manifest.json"])["generated_report_included"] is True
    for pair in [("../private.docx", b"never"), ("evidence_bundle.json", b"never"), ("report.md", "not-bytes")]:
        with pytest.raises(ValueError, match="generated report"):
            runtime_candidate_members("SYNTHETIC", raw, parsed, audit, ledger, generated_report=pair)
    with pytest.raises(ValueError, match="SHA drift"):
        read_generated_report_member(report, output, "markdown", expected_sha256="0" * 64)
    outside = tmp_path / "private.md"; outside.write_bytes(b"never include")
    with pytest.raises(ValueError, match="outside allowed"):
        read_generated_report_member(outside, output, "markdown")
    with pytest.raises(ValueError, match="output/type"):
        read_generated_report_member(report, output, "docx")
