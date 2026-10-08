"""Synthetic pending handoff tests; no source/medical/human approval."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

import pending_workflow as p

STAMP = "2026-10-08T14:00:00+08:00"


def scope(ref, parents=(), **metadata):
    return {"ref": ref, "kind": ref.split(":")[0], "version_sha256": p.digest(metadata or {"synthetic": ref}),
            "parent_refs": list(parents), "locator": "SYNTHETIC/" + ref, "metadata": metadata}


def issue(iid="G1", category="medical_support", ref="source:S1"):
    return {"id": iid, "title": "Synthetic unresolved question", "category": category,
            "priority": "high", "next_action": "Read the bound source and obtain applicable external review.",
            "scope_refs": [ref], "evidence_dates": ["2026-10-05"]}


def register(category="medical_support"):
    context = [scope("source:S1"), scope("source:S2"),
               scope("segment:SEG1", ["source:S1"]), scope("claim:C1", ["segment:SEG1"]),
               scope("report_location:R1", ["claim:C1"]), scope("artifact:E1", ["claim:C1"]),
               scope("artifact:E2", ["claim:C1"], record_kind="retest_record"),
               scope("artifact:E-S2", ["source:S2"], record_kind="retest_record")]
    return p.create_register("SYNTHETIC-RUN", context,
                             [issue(category=category), issue("G2", ref="source:S2")], STAMP)


def submit(reg, ledger, action="feedback", iid="G1", actor="SYNTHETIC-A", event_id=None):
    row = next(r for r in reg["items"] if r["id"] == iid)
    ref = "artifact:E-S2" if iid == "G2" else ("artifact:E2" if action in ("retest_pass", "retest_fail", "request_closure") else "artifact:E1")
    evidence = next(r for r in reg["context"] if r["ref"] == ref)
    return {"event_id": event_id or "EVENT-" + str(len(ledger["events"]) + 1),
            "expected_ledger_sha256": ledger["ledger_sha256"], "issue_id": iid,
            "issue_sha256": row["issue_sha256"], "basis_sha256": row["basis_sha256"],
            "action": action, "actor": {"kind": "ai_assisted", "record_id": actor, "role": "synthetic-review"},
            "recorded_at": STAMP, "note": "Synthetic declaration only, no actual reviewer.",
            "evidence": [{"ref": ref, "sha256": evidence["version_sha256"], "locator": "SYNTHETIC/record"}]}


def append(reg, ledger, action, **kwargs):
    return p.append_feedback(reg, ledger, submit(reg, ledger, action, **kwargs))


def state(reg, ledger, iid="G1"):
    return next(r for r in p.summarize(reg, ledger)["items"] if r["id"] == iid)["state"]


def reseal(ledger):
    ledger["ledger_sha256"] = p.digest({k: v for k, v in ledger.items() if k != "ledger_sha256"})
    return ledger


def test_fresh_register_preserves_dates_and_four_axes_without_approval():
    reg = register()
    ledger = p.blank_ledger(reg)
    assert state(reg, ledger) == "open"
    assert reg["items"][0]["evidence_dates"] == ["2026-10-05"]
    assert reg["created_at"] == STAMP and reg["items"][0]["revision"] == 1
    assert reg["identity_authenticated"] is False and reg["medical_closure_authorized"] is False
    assert set(reg["approval_axes"]) == {"source_and_original", "medical_support", "current_applicability", "human_approval"}
    row = p.summarize(reg, ledger)["items"][0]
    assert row["responsible_role"] and row["closure_evidence_required"] and row["impact"]
    assert row["affected_report_locations"][0]["ref"] == "report_location:R1"
    assert row["role_is_not_a_named_or_authenticated_approver"] is True


@pytest.mark.parametrize("category", sorted(p.CATEGORIES - {"technical"}))
def test_all_non_technical_categories_can_only_reach_closure_candidate(category):
    reg = register(category)
    ledger = p.blank_ledger(reg)
    ledger = append(reg, ledger, "fix_proposed")
    ledger = append(reg, ledger, "retest_pass", actor="SYNTHETIC-B")
    ledger = append(reg, ledger, "request_closure", actor="SYNTHETIC-B")
    summary = p.summarize(reg, ledger)
    assert state(reg, ledger) == "closure_candidate"
    assert summary["medical_closure_authorized"] is False
    assert summary["identity_authenticated"] is False


def test_actual_user_tasks_start_not_executed_and_ai_feedback_is_not_execution():
    reg = register("actual_user_acceptance")
    ledger = p.blank_ledger(reg)
    assert state(reg, ledger) == "not_executed"
    ledger = append(reg, ledger, "feedback")
    assert state(reg, ledger) == "not_executed"


def test_technical_resolution_requires_current_distinct_declared_retest():
    reg = register("technical")
    ledger = p.blank_ledger(reg)
    ledger = append(reg, ledger, "fix_proposed")
    ledger = append(reg, ledger, "retest_pass")
    ledger = append(reg, ledger, "request_closure")
    assert state(reg, ledger) == "retest_required"
    ledger = append(reg, ledger, "retest_pass", actor="SYNTHETIC-B")
    ledger = append(reg, ledger, "request_closure", actor="SYNTHETIC-B")
    assert state(reg, ledger) == "technical_resolved_declared"
    assert p.summarize(reg, ledger)["medical_closure_authorized"] is False
    ledger = append(reg, ledger, "retest_fail", actor="SYNTHETIC-C")
    assert state(reg, ledger) == "retest_required"


@pytest.mark.parametrize("ref", ["source:S1", "segment:SEG1", "claim:C1", "report_location:R1", "artifact:E1"])
def test_relevant_source_text_claim_report_or_evidence_drift_invalidates_only_linked_issue(ref):
    reg = register()
    ledger = append(reg, p.blank_ledger(reg), "retest_pass")
    ledger = append(reg, ledger, "retest_pass", iid="G2")
    context = deepcopy(reg["context"])
    next(r for r in context if r["ref"] == ref)["version_sha256"] = p.digest("Synthetic changed version")
    refreshed = p.refresh_register(reg, context, created_at=STAMP)
    assert state(refreshed, ledger) == "stale_retest_required"
    assert state(refreshed, ledger, "G2") == "ready_for_human_review"
    assert len(ledger["events"]) == 2
    with pytest.raises(ValueError, match="basis changed"):
        p.append_feedback(refreshed, ledger, submit(reg, ledger))
    ledger = append(refreshed, ledger, "feedback")
    assert state(refreshed, ledger) == "stale_retest_required"


def test_unrelated_source_change_does_not_invalidate_current_event():
    reg = register()
    ledger = append(reg, p.blank_ledger(reg), "retest_pass")
    context = deepcopy(reg["context"])
    next(r for r in context if r["ref"] == "source:S2")["version_sha256"] = p.digest("v2")
    refreshed = p.refresh_register(reg, context, created_at=STAMP)
    assert state(refreshed, ledger) == "ready_for_human_review"


def test_relevant_metadata_changes_cannot_reuse_an_unchanged_declared_version_sha():
    reg = register()
    ledger = append(reg, p.blank_ledger(reg), "retest_pass")
    context = deepcopy(reg["context"])
    context[0]["metadata"]["current_state_declared"] = "Different source context"
    refreshed = p.refresh_register(reg, context, created_at=STAMP)
    assert state(refreshed, ledger) == "stale_retest_required"


def test_issue_content_revision_drift_stales_history_and_cannot_drop_or_downgrade():
    reg = register()
    ledger = append(reg, p.blank_ledger(reg), "retest_pass")
    raw = [issue(), issue("G2", ref="source:S2")]
    raw[0]["title"] = "Synthetic clarified question"
    refreshed = p.refresh_register(reg, reg["context"], raw, created_at=STAMP)
    assert refreshed["items"][0]["revision"] == 2
    assert refreshed["items"][1]["revision"] == 1
    assert state(refreshed, ledger) == "stale_retest_required"
    with pytest.raises(ValueError, match="drop inherited"):
        p.refresh_register(reg, reg["context"], [raw[1]], created_at=STAMP)
    raw[0]["category"] = "technical"
    with pytest.raises(ValueError, match="category"):
        p.refresh_register(reg, reg["context"], raw, created_at=STAMP)


def test_concurrent_head_cross_run_duplicate_event_and_truncation_fail():
    reg = register()
    ledger = p.blank_ledger(reg)
    old_submission = submit(reg, ledger)
    ledger = append(reg, ledger, "feedback")
    with pytest.raises(ValueError, match="concurrent"):
        p.append_feedback(reg, ledger, old_submission)
    duplicate = submit(reg, ledger, event_id="EVENT-1")
    with pytest.raises(ValueError, match="duplicate event_id"):
        p.append_feedback(reg, ledger, duplicate)
    truncated = deepcopy(ledger)
    truncated["events"] = []
    with pytest.raises(ValueError, match="digest"):
        p.validate_ledger(truncated, reg)
    reseal(truncated)
    with pytest.raises(ValueError, match="externally retained"):
        p.validate_ledger(truncated, reg, expected_ledger_sha256=ledger["ledger_sha256"])
    cross = p.create_register("OTHER-RUN", reg["context"], [issue()], STAMP)
    with pytest.raises(ValueError, match="run/schema"):
        p.validate_ledger(ledger, cross)


@pytest.mark.parametrize("mutation", ["unresolved", "cycle", "duplicate", "extra_flag", "bad_dates", "bool_revision"])
def test_scope_and_issue_contract_negative_controls(mutation):
    reg = register()
    context = deepcopy(reg["context"])
    items = [issue()]
    if mutation == "unresolved":
        context[0]["parent_refs"] = ["source:MISSING"]
    elif mutation == "cycle":
        context[0]["parent_refs"] = ["segment:SEG1"]
    elif mutation == "duplicate":
        context.append(deepcopy(context[0]))
    elif mutation == "extra_flag":
        items[0]["human_approved"] = True
    elif mutation == "bad_dates":
        items[0]["evidence_dates"] = ["2026-10-08T00:00:00Z"]
    else:
        items[0]["revision"] = True
    with pytest.raises(ValueError):
        p.create_register("SYNTHETIC-RUN", context, items, STAMP)


@pytest.mark.parametrize("mutation", ["approve", "bad_sha", "outside_scope", "no_evidence", "extra_bool", "timezone_missing", "unknown_issue"])
def test_feedback_negative_controls(mutation):
    reg = register()
    ledger = p.blank_ledger(reg)
    entry = submit(reg, ledger, "retest_pass")
    if mutation == "approve":
        entry["action"] = "closed"
    elif mutation == "bad_sha":
        entry["evidence"][0]["sha256"] = "0"*64
    elif mutation == "outside_scope":
        entry["evidence"] = [{"ref": "source:S2", "sha256": reg["context"][1]["version_sha256"], "locator": "synthetic"}]
    elif mutation == "no_evidence":
        entry["evidence"] = []
    elif mutation == "extra_bool":
        entry["human_approved"] = True
    elif mutation == "timezone_missing":
        entry["recorded_at"] = "2026-10-08T14:00:00"
    else:
        entry["issue_id"] = "UNKNOWN"
    with pytest.raises(ValueError):
        p.append_feedback(reg, ledger, entry)


def test_register_and_history_return_copies_and_escape_html_in_markdown():
    reg = register()
    original = deepcopy(reg)
    ledger = p.blank_ledger(reg)
    original_ledger = deepcopy(ledger)
    new = append(reg, ledger, "feedback")
    assert reg == original and ledger == original_ledger and len(new["events"]) == 1
    raw = issue()
    raw["next_action"] = "Read <script>alert(1)</script> | source"
    changed = p.create_register("SYNTHETIC", reg["context"], [raw], STAMP)
    output = p.markdown(changed, p.blank_ledger(changed))
    assert "<script>" not in output and "&lt;script&gt;" in output and "\\|" in output


def test_existing_dossier_compiler_binds_source_translation_conditions_and_no_path_reads(monkeypatch):
    from reviewed_evidence_compiler import compile_reviewed_dossier
    dossier = json.loads((Path(__file__).parent / "fixtures/reviewed_evidence_dossier.json").read_text(encoding="utf-8"))
    compile_reviewed_dossier(dossier["drug"], dossier)
    def no_read(*args, **kwargs):
        raise AssertionError("Tracker must not read any input local_file or source path")
    monkeypatch.setattr(Path, "read_bytes", no_read)
    monkeypatch.setattr(Path, "read_text", no_read)
    context = p.make_dossier_context(dossier)
    assert {c["kind"] for c in context} == {"source", "segment", "claim", "report_location"}
    assert next(c for c in context if c["ref"] == "claim:C1")["parent_refs"] == ["segment:SEG1"]
    changed = deepcopy(dossier)
    changed["sources"][0]["version"] = "synthetic-v2"
    with pytest.raises(ValueError, match="绑定过期"):
        p.make_dossier_context(changed)


def test_payload_event_context_and_item_bounds(monkeypatch):
    reg = register()
    ledger = append(reg, p.blank_ledger(reg), "feedback")
    monkeypatch.setattr(p, "MAX_EVENTS", 1)
    with pytest.raises(ValueError, match="event history"):
        append(reg, ledger, "feedback")
    monkeypatch.setattr(p, "MAX_ITEMS", 1)
    with pytest.raises(ValueError, match="issue list"):
        register()
    monkeypatch.setattr(p, "MAX_CONTEXT", 1)
    with pytest.raises(ValueError, match="context list"):
        register()
    monkeypatch.setattr(p, "MAX_BYTES", 30)
    with pytest.raises(ValueError, match="size limit"):
        p.digest({"text": "x"*100})


def test_graph_link_and_bound_ref_resource_limits(monkeypatch):
    reg = register()
    monkeypatch.setattr(p, "MAX_LINKS", 1)
    with pytest.raises(ValueError, match="context links"):
        register()
    monkeypatch.setattr(p, "MAX_LINKS", 20000)
    monkeypatch.setattr(p, "MAX_BOUND_REFS", 1)
    with pytest.raises(ValueError, match="bound issue refs"):
        register()


def test_malformed_ids_and_dossier_rejected_as_contract_errors():
    reg = register()
    ledger = p.blank_ledger(reg)
    entry = submit(reg, ledger)
    entry["issue_id"] = []
    with pytest.raises(ValueError, match="issue_id"):
        p.append_feedback(reg, ledger, entry)
    with pytest.raises(ValueError, match="must be an object"):
        p.make_dossier_context([])


def test_source_hash_alone_is_not_a_retest_record():
    reg = register()
    ledger = p.blank_ledger(reg)
    entry = submit(reg, ledger, "retest_pass")
    source = reg["context"][0]
    entry["evidence"] = [{"ref": source["ref"], "sha256": source["version_sha256"], "locator": "Synthetic source"}]
    with pytest.raises(ValueError, match="retest requires"):
        p.append_feedback(reg, ledger, entry)


def test_date_scope_cannot_override_the_actual_scope_ref():
    reg = register()
    context = deepcopy(reg["context"])
    context[0]["metadata"]["date_scope"] = {"scope_ref": "source:WRONG", "processing_on": "2026-10-08"}
    refreshed = p.refresh_register(reg, context, created_at=STAMP)
    summary = p.summarize(refreshed, p.blank_ledger(refreshed))
    date_scope = summary["items"][0]["date_scopes"][0]
    assert date_scope["scope_ref"] == "source:S1" and date_scope["processing_on"] == "2026-10-08"


def test_blank_guidance_metadata_cannot_erase_category_defaults():
    reg = register()
    context = deepcopy(reg["context"])
    context[0]["metadata"].update(responsible_role="  ", impact="", closure_evidence=[" ", ""])
    refreshed = p.refresh_register(reg, context, created_at=STAMP)
    row = p.summarize(refreshed, p.blank_ledger(refreshed))["items"][0]
    role, impact, closure = p.SUMMARY_GUIDANCE["medical_support"]
    assert row["responsible_role"] == role and row["impact"] == impact
    assert row["closure_evidence_required"] == closure and all(v.strip() for v in row["closure_evidence_required"])
