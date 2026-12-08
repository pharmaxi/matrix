"""Synthetic declarations only; no human, medical, source or Office approval."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

import evidence_report_bridge as bridge
import llm_integration as llm
from reviewed_evidence_compiler import (compile_reviewed_dossier, text_sha256,
                                       segment_context_sha256, statement_basis_sha256)


ROOT = Path(__file__).resolve().parents[2]


def synthetic_review(text, *, reviewed=True):
    return ({"state": "caller_declared_reviewed", "actor_type": "synthetic_fixture",
             "record_id": "SYNTHETIC-NO-HUMAN-REVIEW", "reviewed_text_sha256": text_sha256(text),
             "note": "Typed declaration for mechanical tests only. No real reviewer or medical evidence."}
            if reviewed else {"state": "pending", "note": "Synthetic pending record; no professional approval."})


def bind_synthetic_review_records(dossier):
    """Explicit test-only declarations, never used to create real review records."""
    assert dossier["drug"] == "SYNTHETIC"
    for segment in dossier["segments"]:
        context = segment_context_sha256(dossier, segment)
        if segment["original_review"]["state"] == "caller_declared_reviewed":
            segment["original_review"].update(reviewed_original_sha256=segment["original_sha256"],
                                               reviewed_context_sha256=context)
        translation = segment["translation"]
        if translation["review"]["state"] == "caller_declared_reviewed":
            translation["review"].update(reviewed_original_sha256=segment["original_sha256"],
                                          reviewed_translation_sha256=translation["sha256"], reviewed_context_sha256=context)
    for claim in dossier["claims"]:
        digest = statement_basis_sha256(dossier, claim)
        for record in (claim["report_statement"]["review"], *claim["review_records"].values()):
            if record["state"] == "caller_declared_reviewed":
                record["reviewed_basis_sha256"] = digest
    return dossier


def synthetic_dossier():
    original = "Synthetic fixture only. 10 mg. This endpoint was not measured. END-ORIGINAL"
    translation = "仅合成测试。10 mg。未测定该指标。完整所选段末尾。"
    statement = "合成陈述，10 mg，未测定该指标；不能作为临床证据。"
    source = {"id": "S1", "title": "Synthetic fixture, not a clinical source", "url": "https://example.test/synthetic",
              "accessed_at": "2026-10-01", "access_level": "fulltext", "language": "en",
              "identity": {"salt_form": "synthetic-sodium"}, "local_file": "C:/NEVER_READ/private.pdf"}
    segment = {"id": "SEG1", "source_id": "S1", "locator": "Synthetic physical PDF page 3 / section 2",
               "language": "en", "selected_scope": "selected_passage", "original_text": original,
               "original_sha256": text_sha256(original), "original_review": synthetic_review(original),
               "translation": {"status": "provided", "text": translation, "sha256": text_sha256(translation),
                               "scope": "complete_selected_segment", "review": synthetic_review(translation)}}
    claim = {"id": "C1", "section": 6, "segment_ids": ["SEG1"], "status": "source_supported", "critical": True,
             "support_review": "content_checked", "applicability": "direct",
             "conditions": {"dose": "10 mg", "population": "synthetic only", "n": None, "food": "unknown"},
             "numeric_units": [{"original_value": "10", "original_unit": "mg", "translation_value": "10", "translation_unit": "mg"}],
             "review_records": {"support": synthetic_review(statement), "applicability": synthetic_review(statement)},
             "report_statement": {"text": statement, "sha256": text_sha256(statement), "review": synthetic_review(statement),
                                  "basis": [{"segment_id": "SEG1", "text_kind": "translation", "text_sha256": text_sha256(translation)}]}}
    candidate_original = "Synthetic unreviewed foreign candidate. END-CANDIDATE"
    candidate = deepcopy(segment)
    candidate.update(id="SEG2", locator="Synthetic page 4 / negative observation", original_text=candidate_original,
                     original_sha256=text_sha256(candidate_original), original_review=synthetic_review(candidate_original, reviewed=False),
                     translation={"status": "not_provided", "text": None, "sha256": None,
                                  "review": {"state": "not_performed"}})
    candidate_claim = deepcopy(claim)
    candidate_claim.update(id="C2", section=13, segment_ids=["SEG2"], status="candidate", critical=False,
                           support_review="not_checked", applicability="unknown",
                           review_records={"support": {"state": "not_performed"}, "applicability": {"state": "not_performed"}},
                           report_statement={"text": "合成未译候选，不作支持。", "sha256": text_sha256("合成未译候选，不作支持。"),
                                             "review": {"state": "pending"}, "basis": [{"segment_id": "SEG2", "text_kind": "original", "text_sha256": text_sha256(candidate_original)}]})
    coverage = {name: {"state": "not_searched"} for name in ("FDA", "EMA", "PMDA", "NMPA_CDE", "HealthCanada", "PubMed")}
    return bind_synthetic_review_records({"schema_version": 1, "kind": "reviewed_evidence_dossier", "title": "Synthetic S3 mechanical test only",
            "drug": "SYNTHETIC", "as_of": "2026-10-01", "identity": {"drug": "SYNTHETIC", "salt_form": "synthetic-sodium", "identity_status": "confirmed"},
            "coverage": coverage, "sources": [source], "segments": [segment, candidate], "claims": [claim, candidate_claim],
            "local_context": {"reference_library": {"status": "error", "unclosed_items": [{"closed": False}]},
                              "fulltext": {"status": "stale_index", "items": [{"text": "NEVER-PROMOTE"}]}},
            "machine_checks": {"state": "synthetic_only", "human_approval": False}})


def mixed_acquisition_dossier(*, status="candidate", source_access="metadata", segment_state=None):
    """Actual-shape analogue: full PDF selections plus a separate method source."""
    dossier = synthetic_dossier()
    source = deepcopy(dossier["sources"][0])
    source.update(id="METHOD", access_level=source_access, title="Synthetic method trace; not clinical evidence", language="zh")
    dossier["sources"].append(source)
    original = "仅合成方法日志，不能作为临床证据。"
    segment = {"id": "METHOD-SEG", "source_id": "METHOD", "locator": "Synthetic method log / declared scope",
               "language": "zh", "selected_scope": "selected_passage", "original_text": original,
               "original_sha256": text_sha256(original), "original_review": synthetic_review(original),
               "translation": {"status": "not_provided", "text": None, "sha256": None, "review": {"state": "not_performed"}}}
    if segment_state is not None:
        segment["document_state"] = segment_state
    dossier["segments"].append(segment)
    claim = dossier["claims"][0]
    claim["segment_ids"].append(segment["id"])
    claim["report_statement"]["basis"].append({"segment_id": segment["id"], "text_kind": "original", "text_sha256": segment["original_sha256"]})
    claim["status"] = status
    if status == "candidate":
        claim.update(support_review="not_checked", applicability="unknown")
        claim["report_statement"]["review"] = {"state": "pending"}
        claim["review_records"] = {"support": {"state": "pending"}, "applicability": {"state": "pending"}}
    elif status == "inference":
        claim["applicability"] = "indirect"
    return bind_synthetic_review_records(dossier)


@pytest.fixture
def dossier():
    return synthetic_dossier()


def test_compiler_preserves_statement_full_segments_hashes_conditions_and_gaps(dossier):
    before = deepcopy(dossier)
    result = compile_reviewed_dossier("SYNTHETIC", dossier)
    assert dossier == before
    assert result["dossier"] == before
    assert result["evidence_bundle"]["evidence"][0]["text"] == dossier["claims"][0]["report_statement"]["text"]
    assert result["evidence_bundle"]["evidence"][0]["numeric_units"] == dossier["claims"][0]["numeric_units"]
    assert result["evidence_bundle"]["evidence"][0]["conditions"]["n"] is None
    assert result["evidence_bundle"]["evidence"][1]["status"] == "evidence_gap"
    assert result["audit"]["medical_approval"] is False
    assert result["audit"]["caller_declarations_authenticated"] is False
    entry = result["audit"]["statement_provenance"]["C1"][0]
    assert entry["selected_text_sha256"] == dossier["segments"][0]["translation"]["sha256"]
    assert entry["original_sha256"] == dossier["segments"][0]["original_sha256"]
    assert entry["segment_id"] == "SEG1" and entry["source_id"] == "S1"
    assert "未完整中译" in "".join(result["audit"]["gap_reasons"]["C2"])


@pytest.mark.parametrize("mutate,match", [
    (lambda d: d.update(kind="raw_payload"), "不能换名晋级"),
    (lambda d: d.update(drug="OTHER-SALT"), "drug必须"),
    (lambda d: d.update(raw_data={}), "未知顶层"),
    (lambda d: d["segments"][0].update(original_text="changed"), "sha256不一致"),
    (lambda d: d["segments"][0]["translation"].update(text="changed"), "sha256不一致"),
    (lambda d: d["segments"][0]["translation"].update(scope="summary"), "摘要替代"),
    (lambda d: d["segments"][0]["translation"]["review"].update(state="pending"), "译审或支持记录矛盾"),
    (lambda d: d["segments"][0]["translation"]["review"].update(actor_type="machine"), "机器/未知角色"),
    (lambda d: d["segments"][0]["translation"]["review"].update(human_approved=True), "布尔标记"),
    (lambda d: d["segments"][0]["translation"]["review"].update(reviewed_text_sha256="wrong"), "未绑定"),
    (lambda d: d["claims"][0]["report_statement"]["review"].update(state="pending"), "记录矛盾"),
    (lambda d: d["claims"][0]["report_statement"]["basis"][0].update(text_sha256="wrong"), "引用文字hash"),
    (lambda d: d["claims"][0]["report_statement"]["basis"][0].update(segment_id="SEG2"), "basis与segment_ids"),
    (lambda d: d["claims"][0].update(segment_ids=["ORPHAN"]), "孤立claim"),
    (lambda d: d["claims"][0].pop("section"), "显式section"),
    (lambda d: d["segments"][0].update(source_id="ORPHAN"), "孤立segment"),
    (lambda d: d["claims"].pop(), "孤立选段"),
    (lambda d: d["sources"].append({"id": "ORPHAN"}), "孤立来源"),
    (lambda d: d["sources"][0]["identity"].update(salt_form="synthetic-potassium"), "盐型与目标冲突"),
    (lambda d: d["claims"][0].update(support_review="not_checked"), "支持性状态与审阅记录矛盾"),
    (lambda d: d["claims"][0]["review_records"]["applicability"].update(state="pending"), "适用性状态"),
    (lambda d: d["claims"][0].update(conflicts=[{"state": "unresolved"}]), "未关闭冲突"),
])
def test_invalid_or_contradictory_dossier_is_rejected(dossier, mutate, match):
    mutate(dossier)
    with pytest.raises(ValueError, match=match):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)


def test_unknown_candidate_untranslated_does_not_promote_even_with_machine_flags(dossier):
    dossier["claims"][1]["status"] = "unknown"
    dossier["claims"][1]["machine_checks"] = {"quote_match": True, "translation_pass": True, "verified": True}
    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    claim = next(c for c in result["report"]["claims"] if c["id"] == "C2")
    assert claim["status"] == "evidence_gap" and claim["support_review"] == "not_checked"
    assert "待关闭" in result["markdown"] and "尚未完整中译" in result["markdown"]


def test_explicit_different_salt_candidate_preserves_comparison_but_cannot_directly_support(dossier):
    dossier["sources"][0].update(identity={"salt": "synthetic-potassium"}, source_role="different_salt_comparator")
    dossier["identity"] = {"salt": "synthetic-sodium", "form": "clathrate"}
    for claim in dossier["claims"]:
        claim.update(status="candidate", support_review="not_checked", applicability="indirect",
                     review_records={"support": {"state": "pending"}, "applicability": {"state": "pending"}})
    bind_synthetic_review_records(dossier)
    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    assert "不同盐型对照" in result["markdown"] and "不作为目标同盐" in result["markdown"]
    assert "候选适用性预评估尚待审阅" in result["markdown"]
    assert result["report"]["sources"][0]["identity"]["salt"] == "synthetic-potassium"
    dossier["claims"][0].update(applicability="direct")
    with pytest.raises(ValueError, match="不得成为目标同盐"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)


def test_separately_declared_clathrate_form_does_not_change_sodium_salt(dossier):
    dossier["identity"] = {"salt": "sodium", "form": "clathrate"}
    dossier["sources"][0]["identity"] = {"salt": "sodium", "form": "tablets"}
    bind_synthetic_review_records(dossier)
    assert compile_reviewed_dossier("SYNTHETIC", dossier)["evidence_bundle"]["identity"]["form"] == "clathrate"


@pytest.mark.parametrize("label", ["钠盐", "鈉鹽", " SODIUM ", "ｓｏｄｉｕｍ", "sodium salt"])
def test_declared_salt_alias_comparison_preserves_raw_identity_and_binding(dossier, label):
    dossier["identity"] = {"salt": "sodium", "identity_status": "confirmed"}
    dossier["sources"][0]["identity"] = {"salt": label, "salt_form": "钠"}
    bind_synthetic_review_records(dossier)
    before = deepcopy(dossier)
    result = compile_reviewed_dossier("SYNTHETIC", dossier)
    assert dossier == before
    assert result["evidence_bundle"]["sources"][0]["identity"]["salt"] == label
    dossier["sources"][0]["identity"]["salt"] = "sodium"
    with pytest.raises(ValueError, match="审阅|绑定|context"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


@pytest.mark.parametrize("label", ["potassium", "钾盐", "鉀鹽", "warfarin sodium", "sodium hydrate", "sodium potassium", "NaCl"])
def test_salt_aliases_never_infer_identity_or_hide_real_difference(dossier, label):
    dossier["identity"] = {"salt": "sodium"}
    dossier["sources"][0]["identity"] = {"salt": label}
    bind_synthetic_review_records(dossier)
    with pytest.raises(ValueError, match="盐型与目标冲突"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


def test_alias_does_not_resolve_unconfirmed_identity(dossier):
    dossier["identity"] = {"salt": "sodium"}
    dossier["sources"][0]["identity"] = {"salt_form": "钠盐", "identity_status": "unconfirmed"}
    bind_synthetic_review_records(dossier)
    with pytest.raises(ValueError, match="不得声明|不得成为"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


def test_synthetic_review_declarations_cannot_support_a_real_drug(dossier):
    dossier["drug"] = "华法林钠"
    dossier["identity"]["drug"] = "华法林钠"
    with pytest.raises(ValueError, match="不能作为真实药品支持声明"):
        compile_reviewed_dossier("华法林钠", dossier)


@pytest.mark.parametrize("case", ["comparator_unknown_salt", "unknown_target", "missing_source_identity", "compound_conflict", "compound_unknown"])
def test_identity_and_comparator_gates_are_independent_of_review_fingerprints(dossier, case):
    if case == "comparator_unknown_salt":
        dossier["sources"][0].update(source_role="different_salt_comparator", identity={})
    elif case == "unknown_target":
        dossier["identity"] = {"salt": "unknown"}
        dossier["sources"][0]["identity"] = {"salt": "unknown"}
    elif case == "missing_source_identity":
        dossier["sources"][0]["identity"] = {}
    elif case == "compound_conflict":
        dossier["identity"]["compound"] = "Synthetic A"
        dossier["sources"][0]["identity"]["compound"] = "Synthetic B"
    else:
        dossier["identity"]["compound"] = "unknown"
        dossier["sources"][0]["identity"]["compound"] = "unknown"
    bind_synthetic_review_records(dossier)
    with pytest.raises(ValueError, match="不得声明|不得成为"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    for claim in dossier["claims"]:
        claim.update(status="candidate", support_review="not_checked", applicability="unknown",
                     review_records={"support": {"state": "pending"}, "applicability": {"state": "pending"}})
        claim["report_statement"]["review"] = {"state": "pending"}
    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    assert all(c["status"] == "evidence_gap" for c in result["report"]["claims"])
    assert "不能作为目标直接支持" in result["markdown"] or "身份冲突" in result["markdown"]


def test_null_salt_cannot_hide_conflicting_salt_form(dossier):
    dossier["sources"][0]["identity"] = {"salt": None, "salt_form": "synthetic-potassium"}
    with pytest.raises(ValueError, match="盐型与目标冲突"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    dossier["sources"][0]["identity"] = {"salt": "synthetic-sodium", "salt_form": "synthetic-potassium"}
    with pytest.raises(ValueError, match="salt与salt_form冲突"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)


@pytest.mark.parametrize("limited", ["abstract_only", "metadata_only", "extracted_text_snippet"])
def test_segment_acquisition_limit_reaches_original_gate_even_in_webpage_wrapper(dossier, limited):
    dossier["sources"][0]["access_level"] = "webpage"
    dossier["segments"][0]["document_state"] = limited
    bind_synthetic_review_records(dossier)
    with pytest.raises(ValueError, match="摘要/元数据|目录元数据"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    for claim in dossier["claims"]:
        claim.update(status="candidate", support_review="not_checked", applicability="unknown",
                     review_records={"support": {"state": "pending"}, "applicability": {"state": "pending"}})
        claim["report_statement"]["review"] = {"state": "pending"}
    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    assert next(c for c in result["report"]["claims"] if c["id"] == "C1")["document_state"] == limited


def test_full_document_cannot_be_declared_over_abstract_acquisition(dossier):
    dossier["sources"][0]["access_level"] = "abstract"
    dossier["segments"][0]["selected_scope"] = "full_document"
    with pytest.raises(ValueError, match="full_document范围"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


def test_supported_translation_requires_declared_original_review(dossier):
    dossier["segments"][0]["original_review"] = {"state": "pending"}
    with pytest.raises(ValueError, match="译审或支持记录矛盾"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


def test_changed_original_with_current_original_review_cannot_reuse_old_translation_review(dossier):
    segment = dossier["segments"][0]
    segment["original_text"] = "Synthetic revised source. 100 mg. This endpoint was measured. END-REVISED"
    segment["original_sha256"] = text_sha256(segment["original_text"])
    segment["original_review"].update(reviewed_text_sha256=segment["original_sha256"],
                                      reviewed_original_sha256=segment["original_sha256"],
                                      reviewed_context_sha256=segment_context_sha256(dossier, segment))
    with pytest.raises(ValueError, match="translation.*绑定过期"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


def test_changed_translation_with_current_translation_review_cannot_reuse_statement_reviews(dossier):
    segment = dossier["segments"][0]
    translation = segment["translation"]
    translation["text"] = "仅合成改译。100 mg。已测定该指标。"
    translation["sha256"] = text_sha256(translation["text"])
    translation["review"].update(reviewed_text_sha256=translation["sha256"], reviewed_translation_sha256=translation["sha256"])
    dossier["claims"][0]["report_statement"]["basis"][0]["text_sha256"] = translation["sha256"]
    with pytest.raises(ValueError, match="statement.*reviewed_basis_sha256"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


@pytest.mark.parametrize("change", ["locator", "version", "identity", "conditions"])
def test_source_context_and_displayed_conditions_invalidate_old_review_bindings(dossier, change):
    if change == "locator":
        dossier["segments"][0]["locator"] = "Synthetic revised page 99"
    elif change == "version":
        dossier["sources"][0]["version"] = "synthetic-revised-v2"
    elif change == "identity":
        dossier["identity"]["form"] = "synthetic revised form"
    else:
        dossier["claims"][0]["conditions"]["dose"] = "100 mg"
    with pytest.raises(ValueError, match="审阅绑定过期"):
        compile_reviewed_dossier("SYNTHETIC", dossier)


@pytest.mark.parametrize("keep_field", sorted(bridge.DOSSIER_PROOF_FIELDS))
def test_compiled_dossier_proof_cannot_bypass_gates_through_legacy_bundle(dossier, keep_field):
    compiled = compile_reviewed_dossier("SYNTHETIC", dossier)["evidence_bundle"]
    for evidence in compiled["evidence"]:
        for field in bridge.DOSSIER_PROOF_FIELDS - {keep_field}:
            evidence.pop(field, None)
    compiled["drug"] = "华法林钠"
    compiled["identity"]["drug"] = "华法林钠"
    with pytest.raises(ValueError, match="不能经旧bundle入口绕过"):
        bridge.assemble_application_evidence("华法林钠", compiled)


def test_mixed_candidate_keeps_fulltext_and_method_metadata_separate_without_false_global_state():
    dossier = mixed_acquisition_dossier()
    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    claim = next(c for c in result["report"]["claims"] if c["id"] == "C1")
    assert claim["status"] == "evidence_gap" and "document_state" not in claim
    acquisition = claim["dossier_acquisition"]
    assert acquisition["scope"] == "mixed"
    assert acquisition["by_source"]["S1"]["access_level"] == "fulltext"
    assert acquisition["by_source"]["S1"]["selected_segments"][0]["effective_document_state"] is None
    assert acquisition["by_source"]["METHOD"]["access_level"] == "metadata"
    assert acquisition["by_source"]["METHOD"]["selected_segments"][0]["effective_document_state"] == "metadata_only"
    assert result["dossier_compilation_audit"]["statement_acquisition"]["C1"] == acquisition
    assert "METHOD=metadata" in result["markdown"] and "不以全文源覆盖" in result["markdown"]


def test_pending_notices_group_known_types_without_hiding_special_gaps_or_original_ids(dossier, tmp_path):
    pending = deepcopy(dossier["claims"][0])
    pending.update(status="candidate", support_review="not_checked", applicability="unknown",
                   review_records={"support": {"state": "pending"}, "applicability": {"state": "pending"}})
    pending["report_statement"]["review"] = {"state": "pending"}
    dossier["claims"] = [dict(deepcopy(pending), id="P" + str(i)) for i in range(55)] + [dossier["claims"][1]]
    untranslated_segment = deepcopy(dossier["segments"][1])
    untranslated_segment["id"] = "SEG-UNTRANSLATED-OTHER"
    untranslated_claim = deepcopy(dossier["claims"][-1])
    untranslated_claim.update(id="U2", segment_ids=[untranslated_segment["id"]])
    untranslated_claim["report_statement"]["basis"][0]["segment_id"] = untranslated_segment["id"]
    dossier["segments"].append(untranslated_segment)
    dossier["claims"].append(untranslated_claim)

    comparator_source = deepcopy(dossier["sources"][0])
    comparator_source.update(id="SK", identity={"salt_form": "synthetic-potassium"}, source_role="different_salt_comparator")
    comparator_segment = deepcopy(dossier["segments"][0])
    comparator_segment.update(id="SEG-K", source_id="SK")
    comparator = deepcopy(pending)
    comparator.update(id="K1", segment_ids=["SEG-K"], applicability="indirect")
    comparator["report_statement"]["basis"][0]["segment_id"] = "SEG-K"
    dossier["sources"].append(comparator_source)
    dossier["segments"].append(comparator_segment)
    dossier["claims"].append(comparator)
    comparator_other_segment = deepcopy(comparator_segment)
    comparator_other_segment["id"] = "SEG-K-OTHER"
    comparator_other = deepcopy(comparator)
    comparator_other.update(id="K2", segment_ids=[comparator_other_segment["id"]])
    comparator_other["report_statement"]["basis"][0]["segment_id"] = comparator_other_segment["id"]
    dossier["segments"].append(comparator_other_segment)
    dossier["claims"].append(comparator_other)

    mixed = mixed_acquisition_dossier()
    dossier["sources"].append(next(source for source in mixed["sources"] if source["id"] == "METHOD"))
    dossier["segments"].append(next(segment for segment in mixed["segments"] if segment["id"] == "METHOD-SEG"))
    mixed_claim = deepcopy(mixed["claims"][0])
    mixed_claim["id"] = "M1"
    dossier["claims"].append(mixed_claim)
    bind_synthetic_review_records(dossier)
    before = deepcopy(dossier)

    result = bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)
    report = result["report"]
    groups = [claim for claim in report["claims"] if claim["id"].startswith("ASSEMBLY:dossier:gap-group:")]
    assert len(groups) == 3
    assert any("56条陈述" in group["text"] for group in groups)
    assert any("尚未完整中译" in group["text"] for group in groups)
    assert any("不同盐型对照" in group["text"] and "不作为目标同盐" in group["text"] for group in groups)
    assert sum("2条陈述" in group["text"] for group in groups) == 2
    assert all("SEG-UNTRANSLATED-OTHER" not in group["text"] and "SEG-K-OTHER" not in group["text"] for group in groups)
    details = [claim for claim in report["claims"] if claim["id"] == "ASSEMBLY:dossier:gap-details"]
    assert len(details) == 1
    assert "dossier_compilation_audit.json" in details[0]["text"] and "assembly.dossier_compilation.gap_reasons" in details[0]["text"]
    assert all("dossier_compilation_audit.json" not in group["text"] for group in groups)
    audit = result["dossier_compilation_audit"]
    assert report["assembly"]["dossier_compilation"]["gap_reasons"] == audit["gap_reasons"]
    assert set(audit["gap_reasons"]) == {claim["id"] for claim in dossier["claims"]}
    assert len(audit["gap_reasons"]) == 60
    assert "SEG-UNTRANSLATED-OTHER" in "；".join(audit["gap_reasons"]["U2"])
    assert "SEG-K-OTHER" in "；".join(audit["gap_reasons"]["K2"])
    assert report["assembly"]["dossier_acquisition"]["M1"]["scope"] == "mixed"
    assert "METHOD=metadata" in result["markdown"]
    assert all(next(claim for claim in report["claims"] if claim["id"] == original["id"])["status"] == "evidence_gap"
               for original in dossier["claims"])
    assert dossier == before
    output = bridge.export_application_evidence(result, tmp_path / "grouped-notices", raw_data=None, parsed_data=None,
        translation_audit={"status": "not_performed"})
    import zipfile
    with zipfile.ZipFile(output["zip_path"]) as archive:
        assert json.loads(archive.read("reviewed_evidence_dossier.json")) == before
        assert json.loads(archive.read("dossier_compilation_audit.json"))["gap_reasons"] == audit["gap_reasons"]
        assert json.loads(archive.read("report.json"))["assembly"]["dossier_compilation"]["gap_reasons"] == audit["gap_reasons"]


def test_only_four_known_id_suffixes_are_normalized_and_unknown_reasons_keep_exact_text():
    types = []
    for prefix in bridge.ID_REASON_PREFIXES:
        first = ["输入状态:candidate", "所引文字/正文审阅未关闭", prefix + "SEG-A"]
        second = ["输入状态:candidate", "所引文字/正文审阅未关闭", prefix + "SEG-B,SEG-C"]
        assert bridge.gap_reason_types(first) == bridge.gap_reason_types(second)
        assert bridge.gap_reason_types(first)[0] == "输入状态:candidate"
        assert bridge.gap_reason_types(first)[-1] == prefix[:-1]
        types.append(bridge.gap_reason_types(first))
    assert len(set(types)) == 4
    assert bridge.gap_reason_types(["其他未关闭原因:SEG-A"]) == ("其他未关闭原因:SEG-A",)
    assert bridge.gap_reason_types(["其他未关闭原因:SEG-A"]) != bridge.gap_reason_types(["其他未关闭原因:SEG-B"])
    assert bridge.gap_reason_types(["输入状态:unknown"]) != bridge.gap_reason_types(["输入状态:candidate"])


@pytest.mark.parametrize("source_access,segment_state", [("metadata", None), ("webpage", "abstract_only"), ("webpage", "extracted_text_snippet")])
def test_mixed_critical_supported_claim_cannot_hide_a_limited_selection_behind_another_fulltext(source_access, segment_state):
    dossier = mixed_acquisition_dossier(status="source_supported", source_access=source_access, segment_state=segment_state)
    with pytest.raises(ValueError, match="逐来源/选段原获取层级gate拒绝"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)


@pytest.mark.parametrize("status", ["source_supported", "inference"])
def test_mixed_supported_or_inferred_scope_still_runs_original_fulltext_contradiction_gate(status):
    dossier = mixed_acquisition_dossier(status=status, source_access="fulltext", segment_state="abstract_only")
    with pytest.raises(ValueError, match="不得声明为fulltext"):
        bridge.assemble_application_evidence("SYNTHETIC", None, reviewed_evidence_dossier=dossier)


@pytest.mark.parametrize("with_review", [False, True])
def test_dossier_and_old_bundle_or_independent_review_are_mutually_exclusive(dossier, with_review):
    with pytest.raises(ValueError, match="互斥"):
        bridge.assemble_application_evidence("SYNTHETIC", None if with_review else {},
                                             {} if with_review else None, reviewed_evidence_dossier=dossier)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["single", "dual"])
async def test_unified_entries_never_send_dossier_or_raw_to_a_model(dossier, monkeypatch, mode):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(llm, "_with_reference_preflight", lambda _, raw: {**raw, "reference_library": {"status": "not_found"}})
    monkeypatch.setattr(llm, "_translate_evidence_batch", AsyncMock(side_effect=AssertionError("model forbidden")))
    monkeypatch.setattr(llm, "_generate_report_core", AsyncMock(side_effect=AssertionError("model forbidden")))
    monkeypatch.setattr(llm, "_generate_dual_report_core", AsyncMock(side_effect=AssertionError("model forbidden")))
    monkeypatch.setattr(llm.config, "ENABLE_LLM", True)
    call = llm.generate_report if mode == "single" else llm.generate_dual_report
    result = await call("SYNTHETIC", {"FDA": {"note": "Original non-Chinese raw"}}, {},
                        reviewed_evidence_dossier=dossier, allow_llm=True)
    markdown = result if mode == "single" else result["template_report"]
    assert "## 14 参考文献与附件" in markdown and "不能作为临床证据" in markdown
    assert "调用方" in markdown and "未认证" in markdown
    llm._translate_evidence_batch.assert_not_awaited()
    if mode == "dual":
        assert result["report_bridge"]["input_kind"] == "reviewed_evidence_dossier"
        assert result["controlled_evidence_bridge"]["reviewed_evidence_dossier"] == dossier


@pytest.mark.asyncio
async def test_original_export_and_zip_keep_complete_segment_translation_audit_and_order(dossier, tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "_with_reference_preflight", lambda _, raw: {**raw, "reference_library": {"status": "error"}})
    result = await llm.generate_dual_report("SYNTHETIC", {}, {}, reviewed_evidence_dossier=dossier, allow_llm=False)
    output = bridge.export_application_evidence(result["controlled_evidence_bridge"], tmp_path / "dossier-run",
        raw_data=None, parsed_data=None, translation_audit=result["translation_audit"])
    import zipfile
    from docx import Document
    with zipfile.ZipFile(output["zip_path"]) as archive:
        assert json.loads(archive.read("reviewed_evidence_dossier.json")) == dossier
        assert json.loads(archive.read("dossier_compilation_audit.json"))["medical_approval"] is False
        bilingual = archive.read("bilingual.md").decode("utf-8")
        for segment in dossier["segments"]:
            assert segment["original_text"] in bilingual and segment["original_sha256"] in bilingual
        assert dossier["segments"][0]["translation"]["text"] in bilingual
        assert "【未提供中译，缺口保留】" in bilingual
        report = json.loads(archive.read("report.json"))
        assert len(report["sections"]) == 14
        assert [x["id"] for x in report["sources"]] == ["S1"]
        assert report["assembly"]["dossier_compilation"]["statement_provenance"]["C1"][0]["segment_id"] == "SEG1"
        assert all("private.pdf" not in name for name in archive.namelist())
        assert json.loads(archive.read("raw_data.json")) is None
    text = "\n".join(p.text for p in Document(output["docx_path"]).paragraphs)
    assert "10 mg" in text and "例数：null" in text and "未测定该指标" in text
    assert "未认证" in text and "尚未完整中译" in text


@pytest.mark.parametrize("mixed", [False, True])
def test_actual_server_dossier_post_worker_original_export_and_signed_zip(dossier, tmp_path, mixed):
    """Real ASGI app/route/worker/exporter; no listener, model or external query."""
    import os
    import subprocess
    import sys
    if mixed:
        dossier = mixed_acquisition_dossier()
    fixture_path = tmp_path / "synthetic_dossier.json"
    fixture_path.write_text(json.dumps(dossier, ensure_ascii=False), encoding="utf-8")
    script = r'''
import asyncio, io, json, sys, zipfile
from pathlib import Path
from unittest.mock import AsyncMock
root=Path(sys.argv[1]); out=Path(sys.argv[2]); dossier=json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
sys.path.insert(0,str(root))
import server, routes.reports as reports, llm_integration as llm, main
main.run_query_pipeline=AsyncMock(side_effect=AssertionError('network forbidden'))
llm._translate_evidence_batch=AsyncMock(side_effect=AssertionError('model forbidden'))
llm.config.ENABLE_LLM=True
llm._with_reference_preflight=lambda _,raw:{**raw,'reference_library':{'status':'error','unclosed_items':[{'id':'SYNTHETIC','closed':False}]}}
reports.BASE_DIR=out; reports.REPORTS_DIR=out/'tmp'/'reports'; reports.REPORTS_DIR.mkdir(parents=True)
from httpx import AsyncClient,ASGITransport
async def run():
  async with AsyncClient(transport=ASGITransport(app=server.app),base_url='http://testserver') as client:
    async def submit(payload):
      token=await client.get('/api/csrf-token'); assert token.status_code==200,token.text
      return await client.post('/api/reports/generate',json=payload,headers={'X-CSRF-Token':token.json()['csrf_token']})
    base={'drug_name':'SYNTHETIC','format':'zip','include_llm_report':True,'reviewed_evidence_dossier':dossier}
    response=await submit({**base,'reviewed_evidence_dossier':[]}); assert response.status_code==400,response.text
    await asyncio.sleep(1.1)
    response=await submit({**base,'evidence_bundle':{}}); assert response.status_code==400,response.text
    await asyncio.sleep(1.1)
    bad=json.loads(json.dumps(dossier)); bad['segments'][0]['original_text']='changed'
    response=await submit({**base,'reviewed_evidence_dossier':bad}); assert response.status_code==400,response.text
    await asyncio.sleep(1.1)
    response=await submit({**base,'format':'pdf'}); assert response.status_code==400,response.text
    await asyncio.sleep(1.1)
    response=await submit(base); assert response.status_code==200,response.text
    task_id=response.json()['task_id']
    await asyncio.sleep(1.1)
    for _ in range(100):
      response=await client.get('/api/reports/status/'+task_id); assert response.status_code==200,response.text
      status=response.json()
      if status['status'] in ('completed','failed'):break
      await asyncio.sleep(.25)
    assert status['status']=='completed',status
    assert status['report_bridge']['input_kind']=='reviewed_evidence_dossier'
    assert status['report_bridge']['medical_approval'] is False
    response=await client.get(status['evidence_download_url']); assert response.status_code==200,response.text
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
      assert json.loads(archive.read('reviewed_evidence_dossier.json'))==dossier
      audit=json.loads(archive.read('dossier_compilation_audit.json')); assert not audit['caller_declarations_authenticated']
      report=json.loads(archive.read('report.json')); assert len(report['sections'])==14
      if len(dossier['sources'])==2:
        claim=next(c for c in report['claims'] if c['id']=='C1')
        assert claim['status']=='evidence_gap' and 'document_state' not in claim
        assert claim['dossier_acquisition']['by_source']['S1']['access_level']=='fulltext'
        assert claim['dossier_acquisition']['by_source']['METHOD']['access_level']=='metadata'
      assert report['assembly']['dossier_compilation']['statement_provenance']['C1'][0]['segment_id']=='SEG1'
      assert json.loads(archive.read('raw_data.json')) is None
      assert 'END-ORIGINAL' in archive.read('bilingual.md').decode('utf-8')
      assert '完整所选段末尾' in archive.read('bilingual.md').decode('utf-8')
      assert '未测定该指标' in archive.read('report.md').decode('utf-8')
      assert '尚未完整中译' in archive.read('report.md').decode('utf-8')
      from docx import Document
      doc=Document(io.BytesIO(archive.read('report.docx')))
      assert '例数：null' in '\n'.join(p.text for p in doc.paragraphs)
    assert main.run_query_pipeline.await_count==0 and llm._translate_evidence_batch.await_count==0
    await asyncio.sleep(1.1)
    response=await client.get(status['download_url']); assert response.status_code==410,response.text
  print('ASGI_DOSSIER_HANDOFF_OK')
asyncio.run(run())
'''
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", ALERT_ENABLED="false", ENABLE_LLM="false",
               REPORT_HMAC_SECRET="synthetic-only-test-hmac", AUTH_ENABLED="false")
    for key in ("OPENAI_API_KEY", "OPENAI_API_KEY_THIRD", "ANTHROPIC_API_KEY", "MINIMAX_API_KEY"):
        env[key] = ""
    result = subprocess.run([sys.executable, "-c", script, str(ROOT), str(tmp_path / "output"), str(fixture_path)],
                            cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=45)
    assert result.returncode == 0, result.stdout[-5000:] + result.stderr[-5000:]
    assert "ASGI_DOSSIER_HANDOFF_OK" in result.stdout
