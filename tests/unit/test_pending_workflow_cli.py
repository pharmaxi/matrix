"""Synthetic explicit-file consumer tests; never fake actual-user execution."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

import pending_workflow as workflow
from scripts import pending_workflow_cli as cli


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def setup(tmp_path):
    source = {"ref": "source:SYNTHETIC", "kind": "source", "version_sha256": workflow.digest("synthetic-source"),
              "parent_refs": [], "locator": "C:/NEVER_READ/source.pdf",
              "metadata": {"local_file": "C:/NEVER_READ/source.pdf", "human_approval_declared": False}}
    issue = {"id": "SYNTHETIC-U01", "title": "Synthetic user task, not executed", "category": "actual_user_acceptance",
             "priority": "high", "next_action": "Actual user must execute", "scope_refs": [source["ref"]],
             "evidence_dates": ["2026-10-05"]}
    register = workflow.create_register("SYNTHETIC-CLI", [source], [issue], "2026-10-08T15:00:00+08:00")
    register_path = write(tmp_path / "register.json", register)
    return register, register_path, tmp_path / "ledger.json"


def submission(register, ledger):
    item = register["items"][0]
    return {"event_id": "SYNTHETIC-EVENT-1", "expected_ledger_sha256": ledger["ledger_sha256"],
            "issue_id": item["id"], "issue_sha256": item["issue_sha256"], "basis_sha256": item["basis_sha256"],
            "action": "feedback", "actor": {"kind": "ai_assisted", "record_id": "SYNTHETIC-A", "role": "synthetic-test"},
            "recorded_at": "2026-10-08T15:00:00+08:00", "note": "Synthetic observation; no actual user execution", "evidence": []}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_init_actual_cli_entry_and_show_do_not_read_scope_paths(tmp_path):
    register, rp, lp = setup(tmp_path)
    script = Path(__file__).resolve().parents[2] / "scripts/pending_workflow_cli.py"
    result = subprocess.run([sys.executable, str(script), "init", "--register", str(rp), "--ledger", str(lp),
                             "--out", str(tmp_path / "initial")], capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert result.returncode == 0, result.stderr
    actual = read(lp)
    assert actual["events"] == [] and actual["run_id"] == register["run_id"]
    before = lp.read_bytes(), rp.read_bytes()
    cli.show(rp, lp, tmp_path / "snapshot", expected_ledger_sha256=actual["ledger_sha256"])
    assert (lp.read_bytes(), rp.read_bytes()) == before
    summary = read(tmp_path / "snapshot/summary.json")
    assert summary["items"][0]["state"] == "not_executed" and summary["identity_authenticated"] is False


def test_init_refuses_existing_history_and_outputs(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    before = lp.read_bytes()
    with pytest.raises(ValueError, match="cannot be reset"):
        cli.initialize(rp, lp, tmp_path / "again")
    assert lp.read_bytes() == before and not (tmp_path / "again").exists()
    with pytest.raises(FileExistsError):
        cli.show(rp, lp, tmp_path / "initial")
    assert lp.read_bytes() == before


def test_append_atomically_preserves_before_snapshot_and_expected_head(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    old = lp.read_bytes()
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    result = cli.append(rp, lp, sp, tmp_path / "appended", ledger["ledger_sha256"])
    assert result["state"] == "feedback_appended_pending_external_review"
    updated = read(lp)
    assert len(updated["events"]) == 1
    assert (tmp_path / "appended/ledger-before.json").read_bytes() == old
    assert (tmp_path / "appended/ledger-snapshot.json").read_bytes() == lp.read_bytes()
    assert read(tmp_path / "appended/summary.json")["items"][0]["state"] == "not_executed"
    assert not (tmp_path / "ledger.json.pending.lock").exists()
    assert not list(tmp_path.glob(".pending-append-*"))


def test_wrong_head_and_duplicate_event_rejected_without_reset(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    before = lp.read_bytes()
    with pytest.raises(ValueError, match="externally retained"):
        cli.append(rp, lp, sp, tmp_path / "wrong-head", "0"*64)
    assert lp.read_bytes() == before and not (tmp_path / "wrong-head").exists()
    cli.append(rp, lp, sp, tmp_path / "appended", ledger["ledger_sha256"])
    updated = read(lp)
    repeated = submission(register, updated)
    write(sp, repeated)
    before = lp.read_bytes()
    with pytest.raises(ValueError, match="duplicate event_id"):
        cli.append(rp, lp, sp, tmp_path / "duplicate", updated["ledger_sha256"])
    assert lp.read_bytes() == before and not (tmp_path / "duplicate").exists()


def test_lock_conflict_rejected_and_other_lock_preserved(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    lock = tmp_path / "ledger.json.pending.lock"
    lock.write_bytes(b"synthetic external cooperative lock")
    before = lp.read_bytes()
    with pytest.raises(FileExistsError):
        cli.append(rp, lp, sp, tmp_path / "locked", ledger["ledger_sha256"])
    assert lp.read_bytes() == before and lock.read_bytes() == b"synthetic external cooperative lock"


def test_changed_dependency_rejects_old_submission_and_keeps_history(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    context = deepcopy(register["context"])
    context[0]["version_sha256"] = workflow.digest("synthetic-v2")
    refreshed = workflow.refresh_register(register, context, created_at="2026-10-08T16:00:00+08:00")
    write(rp, refreshed)
    before = lp.read_bytes()
    with pytest.raises(ValueError, match="basis changed"):
        cli.append(rp, lp, sp, tmp_path / "stale", ledger["ledger_sha256"])
    assert lp.read_bytes() == before and not (tmp_path / "stale").exists()


def test_atomic_replace_failure_preserves_ledger_and_diagnostic_exports(tmp_path, monkeypatch):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    before = lp.read_bytes()
    def fail(*args, **kwargs):
        raise OSError("Synthetic atomic publication failure")
    monkeypatch.setattr(cli.os, "replace", fail)
    with pytest.raises(OSError, match="publication failure"):
        cli.append(rp, lp, sp, tmp_path / "failed", ledger["ledger_sha256"])
    assert lp.read_bytes() == before
    assert (tmp_path / "failed/prepared-export.json").exists()
    assert not (tmp_path / "failed/operation.json").exists()
    assert not (tmp_path / "ledger.json.pending.lock").exists()
    assert not list(tmp_path.glob(".pending-append-*"))


def test_noncooperative_ledger_change_detected_before_replace(tmp_path, monkeypatch):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    ledger = read(lp)
    sp = write(tmp_path / "submission.json", submission(register, ledger))
    original = cli._export
    new_raw = b"SYNTHETIC external changed bytes; do not overwrite"
    def concurrent(*args, **kwargs):
        result = original(*args, **kwargs)
        lp.write_bytes(new_raw)
        return result
    monkeypatch.setattr(cli, "_export", concurrent)
    with pytest.raises(ValueError, match="ledger changed"):
        cli.append(rp, lp, sp, tmp_path / "concurrent", ledger["ledger_sha256"])
    assert lp.read_bytes() == new_raw


def test_prepare_feedback_leaves_identity_date_observation_empty_and_does_not_append(tmp_path):
    register, rp, lp = setup(tmp_path)
    cli.initialize(rp, lp, tmp_path / "initial")
    before = lp.read_bytes()
    cli.feedback_template(rp, lp, register["items"][0]["id"], tmp_path / "template")
    entry = read(tmp_path / "template/feedback_submission_to_complete.json")
    assert entry["actor"]["record_id"] == "" and entry["recorded_at"] == "" and entry["note"] == ""
    assert entry["event_id"] == "" and lp.read_bytes() == before
    sp = tmp_path / "template/feedback_submission_to_complete.json"
    with pytest.raises(ValueError):
        cli.append(rp, lp, sp, tmp_path / "cannot-auto-submit", read(lp)["ledger_sha256"])
    assert lp.read_bytes() == before


def test_duplicate_json_keys_and_catalog_as_ledger_refused(tmp_path):
    register, rp, lp = setup(tmp_path)
    rp.write_text('{"kind":"fake","kind":"duplicate"}',encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON"):
        cli.initialize(rp, lp, tmp_path / "invalid")
    _, rp, lp = setup(tmp_path)
    write(lp, {"kind": "synthetic-catalog-not-a-ledger", "files": []})
    original = lp.read_bytes()
    with pytest.raises(ValueError, match="ledger"):
        cli.show(rp, lp, tmp_path / "catalog")
    assert lp.read_bytes() == original
