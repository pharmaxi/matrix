"""Explicit local pending-register consumer. No scope-path reads or approvals."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pending_workflow as workflow


def _need(condition, message):
    if not condition:
        raise ValueError("pending_workflow_cli: " + message)


def _path(value):
    path = Path(os.path.abspath(value))
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        _need(not stat.S_ISLNK(info.st_mode) and not
              (getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)),
              "symlink/reparse paths are not accepted: " + str(part))
    return path


def _pairs(rows):
    result = {}
    for key, value in rows:
        _need(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def _read(path):
    path = _path(path)
    _need(path.is_file() and path.stat().st_size <= workflow.MAX_BYTES, "missing/oversized JSON file")
    raw = path.read_bytes()
    _need(len(raw) <= workflow.MAX_BYTES, "JSON file grew beyond size limit")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                       parse_constant=lambda value: (_ for _ in ()).throw(ValueError("nonfinite JSON number")))
    workflow.digest(value)
    return value, raw


def _encode(value):
    result = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8") + b"\n"
    _need(len(result) <= workflow.MAX_BYTES, "export exceeds size limit")
    return result


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _write_new(path, raw):
    _path(path.parent)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _new_output(path, inputs):
    output = _path(path)
    _need(output.parent.is_dir(), "output parent must already exist")
    for source in inputs:
        _need(not _path(source).is_relative_to(output), "output overlaps an explicit input")
    output.mkdir(mode=0o700, exist_ok=False)
    return output


def _export(output, register, ledger, register_raw, ledger_raw, operation, before_raw=None):
    summary = workflow.summarize(register, ledger)
    payloads = {"register.json": register_raw, "ledger-snapshot.json": ledger_raw,
                "summary.json": _encode(summary), "summary.md": workflow.markdown(register, ledger).encode("utf-8")}
    if before_raw is not None:
        payloads["ledger-before.json"] = before_raw
    for name, raw in payloads.items():
        _write_new(output / name, raw)
    manifest = {"kind": "pending_workflow_local_export", "operation": operation,
                "run_id": register["run_id"], "register_sha256": register["register_sha256"],
                "ledger_sha256": ledger["ledger_sha256"],
                "files_sha256": {name: _sha(raw) for name, raw in payloads.items()},
                "identity_authenticated": False, "medical_closure_authorized": False}
    _write_new(output / "prepared-export.json", _encode(manifest))
    return manifest


def _receipt(output, manifest, ledger_path, state):
    receipt = {**manifest, "state": state, "ledger_path": str(ledger_path),
               "notice": "调用方身份/证据/结果未认证；机械交接不等医学、监管或真实使用用途批准。"}
    _write_new(output / "operation.json", _encode(receipt))
    return {"state": state, "run_id": receipt["run_id"], "ledger_sha256": receipt["ledger_sha256"],
            "export": str(output), "medical_closure_authorized": False, "identity_authenticated": False}


def initialize(register_path, ledger_path, output_path):
    register_path, ledger_path = _path(register_path), _path(ledger_path)
    _need(register_path != ledger_path, "register and ledger must differ")
    register, register_raw = _read(register_path)
    workflow.validate_register(register)
    _need(ledger_path.parent.is_dir() and not ledger_path.exists(), "init requires a new ledger; existing history cannot be reset")
    ledger = workflow.blank_ledger(register)
    raw = _encode(ledger)
    output = _new_output(output_path, [register_path, ledger_path])
    manifest = _export(output, register, ledger, register_raw, raw, "init")
    handle, temp_name = tempfile.mkstemp(prefix=".pending-init-", suffix=".json", dir=ledger_path.parent)
    temporary = Path(temp_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        _need(register_path.read_bytes() == register_raw, "register changed during initialization")
        # Hard-link publication is atomic/no-clobber; no overwrite fallback.
        os.link(temporary, ledger_path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return _receipt(output, manifest, ledger_path, "initialized_pending_external_review")


def show(register_path, ledger_path, output_path, *, expected_ledger_sha256=None):
    register_path, ledger_path = _path(register_path), _path(ledger_path)
    register, register_raw = _read(register_path)
    ledger, ledger_raw = _read(ledger_path)
    workflow.validate_ledger(ledger, register, expected_ledger_sha256=expected_ledger_sha256)
    output = _new_output(output_path, [register_path, ledger_path])
    manifest = _export(output, register, ledger, register_raw, ledger_raw, "show_snapshot")
    return _receipt(output, manifest, ledger_path, "snapshot_only_no_ledger_mutation")


def feedback_template(register_path, ledger_path, issue_id, output_path):
    register_path, ledger_path = _path(register_path), _path(ledger_path)
    register, register_raw = _read(register_path)
    ledger, ledger_raw = _read(ledger_path)
    items = workflow.validate_ledger(ledger, register)
    _need(issue_id in items, "unknown issue id")
    item = items[issue_id]
    submission = {"event_id": "", "expected_ledger_sha256": ledger["ledger_sha256"], "issue_id": issue_id,
                  "issue_sha256": item["issue_sha256"], "basis_sha256": item["basis_sha256"],
                  "action": "feedback", "actor": {"kind": "human_declared", "record_id": "", "role": ""},
                  "recorded_at": "", "note": "", "evidence": []}
    output = _new_output(output_path, [register_path, ledger_path])
    _write_new(output / "feedback_submission_to_complete.json", _encode(submission))
    _write_new(output / "README.txt", (
        "仅准备待填写反馈，未新增事件或执行结果。\n"
        "请由实际记录者填写唯一event_id、真实record_id/role、带时区实际时间及完整观察note。\n"
        "未执行的真实使用任务不得填通过，AI不能代填姓名/日期/批准。\n"
        "evidence_added/fix_proposed/复测需要在新register版本预先显式绑定证据ref与SHA。\n"
        "retest_pass/retest_fail至少需artifact/task及metadata.record_kind=retest_record或actual_use_observation。\n"
        "更新register必须保留问题ID/历史，并重新读取issue/basis；旧反馈绑定不得套用。\n"
        "完成后用append命令，另传调用方掌握的expected ledger head；这是声明式反馈，不是签名。\n"
    ).encode("utf-8"))
    _write_new(output / "operation.json", _encode({"state": "template_only_not_submitted", "run_id": register["run_id"],
          "register_file_sha256": _sha(register_raw), "ledger_file_sha256": _sha(ledger_raw),
          "ledger_sha256": ledger["ledger_sha256"], "issue_id": issue_id,
          "identity_authenticated": False, "medical_closure_authorized": False}))
    return {"state": "template_only_not_submitted", "export": str(output), "issue_id": issue_id}


def append(register_path, ledger_path, submission_path, output_path, expected_ledger_sha256):
    register_path, ledger_path, submission_path = map(_path, (register_path, ledger_path, submission_path))
    _need(len({register_path, ledger_path, submission_path}) == 3, "explicit register/ledger/submission paths must differ")
    register, register_raw = _read(register_path)
    submission, submission_raw = _read(submission_path)
    workflow.validate_register(register)
    lock_path = ledger_path.with_name(ledger_path.name + ".pending.lock")
    _path(lock_path)
    lock = os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    temporary = None
    try:
        with os.fdopen(lock, "wb") as stream:
            stream.write(b"pending-workflow cooperative writer lock; do not remove while process is active\n")
            stream.flush()
            os.fsync(stream.fileno())
        ledger, ledger_raw = _read(ledger_path)
        workflow.validate_ledger(ledger, register, expected_ledger_sha256=expected_ledger_sha256)
        _need(isinstance(submission, dict) and submission.get("expected_ledger_sha256") == expected_ledger_sha256,
              "submission head differs from externally retained current head")
        updated = workflow.append_feedback(register, ledger, submission)
        raw = _encode(updated)
        output = _new_output(output_path, [register_path, ledger_path, submission_path])
        manifest = _export(output, register, updated, register_raw, raw, "append_feedback", before_raw=ledger_raw)
        handle, temp_name = tempfile.mkstemp(prefix=".pending-append-", suffix=".json", dir=ledger_path.parent)
        temporary = Path(temp_name)
        with os.fdopen(handle, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        _need(register_path.read_bytes() == register_raw and submission_path.read_bytes() == submission_raw,
              "explicit register/submission changed during append")
        _need(ledger_path.read_bytes() == ledger_raw, "ledger changed during append; no overwrite")
        os.replace(temporary, ledger_path)
        temporary = None
        return _receipt(output, manifest, ledger_path, "feedback_appended_pending_external_review")
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
        lock_path.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "show", "prepare-feedback", "append"):
        command = commands.add_parser(name)
        command.add_argument("--register", required=True, type=Path)
        command.add_argument("--ledger", required=True, type=Path)
        command.add_argument("--out", required=True, type=Path)
        if name in ("show", "append"):
            command.add_argument("--expected-ledger-sha256", required=name == "append")
        if name == "prepare-feedback":
            command.add_argument("--issue-id", required=True)
        if name == "append":
            command.add_argument("--submission", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            result = initialize(args.register, args.ledger, args.out)
        elif args.command == "show":
            result = show(args.register, args.ledger, args.out, expected_ledger_sha256=args.expected_ledger_sha256)
        elif args.command == "prepare-feedback":
            result = feedback_template(args.register, args.ledger, args.issue_id, args.out)
        else:
            result = append(args.register, args.ledger, args.submission, args.out, args.expected_ledger_sha256)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, UnicodeError) as exc:
        print(json.dumps({"state": "failed_check_actual_ledger_head_before_retry", "error_type": type(exc).__name__,
                          "error": str(exc), "medical_closure_authorized": False, "identity_authenticated": False,
                          "recovery": "Preserve any partial export/lock evidence; inspect the actual ledger head. No automatic reset or rollback."},
                         ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
