"""WP2-B: metadata change review and append-only proposals, never approval.

Reuses WP2-A prepare/verify; base, inbox and sealed candidate remain read-only.
HTML is an offline form, not a shared application or authenticated signature.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import incremental as inc

require = inc.require
ACTIONS = {"propose_include": "建议纳入（非批准）", "request_changes": "要求补充或更正",
           "defer": "暂缓判断", "propose_exclude": "建议不纳入"}
ROLES = {"curator", "clinical", "statistics", "bioanalysis", "quality"}
KINDS = {"human_declared", "ai_assisted"}
NOTICE = "仅显示登记字段差异；未比较指南正文，也未确认实质修订、现行性或项目适用性。意见记录不是身份认证、签名或正式放行。"
STATE = "proposals_only_pending_authorized_review"
MAX_EVENTS = 5000
FIELDS = {"title": "题名", "original_filename": "原文件名", "file_id": "文件编号",
          "file_version": "版次登记", "file_status": "登记状态", "role": "文件角色",
          "language": "语言", "publishing_jurisdiction": "发布地区", "source_url": "原始来源",
          "download_url": "原获取地址", "acquisition_state": "获取状态", "sha256": "原件校验值",
          "topics": "业务主题", "original_relative_path": "原分类路径", "kind": "类型",
          "published_on": "发布日期", "revised_on": "修订日期", "effective_on": "生效日期",
          "retrieved_at": "获取时间", "basis": "输入方提供的日期依据（未独立核实）"}


def signed(value: dict, field: str) -> dict:
    require(field not in value, "hash field already present")
    return {**value, field: inc.digest(inc.encode(value))}


def _text(value: Any, name: str, maximum=6000) -> str:
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum, "missing or oversized text: " + name)
    require(not any(ord(c) < 32 and c not in "\n\t" for c in value), "control character: " + name)
    return value


def _stamp(value: Any) -> None:
    _text(value, "timestamp", 64)
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise inc.UpdateError("invalid timestamp") from exc
    require(result.tzinfo is not None, "timestamp needs timezone")


def _subject(kind: str, key: str, title: str, data: dict, file_ids: list[str]) -> dict:
    return signed({"subject_id": kind + ":" + key, "kind": kind, "title": title,
                   "file_ids": sorted(file_ids), "data": data}, "subject_sha256")


def snapshot(base: Path, bundle: Path, candidate: Path) -> dict:
    """Rebuild comparison from actual inputs, not user-supplied review flags."""
    plan, ctx = inc.prepare(base, bundle)
    receipt = inc.verify_candidate(candidate, plan)
    require(inc._file(candidate / "catalog.json", inc.MAX_JSON) == ctx["raw"], "candidate differs from recomputed plan")
    old = inc._json(ctx["old_raw"])
    new = ctx["candidate"]
    files = {f["file_id"]: f for f in new["files"]}
    sources = {s["id"]: s for s in new["sources"]}
    event = new["incremental_updates"][-1]
    date_map = {d["file_id"]: d for d in event["date_metadata"]}
    subjects = []
    for fid in plan["added_file_ids"]:
        row = files[fid]
        subjects.append(_subject("file", fid, row["title"],
                         {"record": row, "source": sources[row["source_id"]], "dates": date_map[fid],
                          "content_reused": row["asset_path"] in ctx["tree"], "change": "added_record"}, [fid]))
    for sid in plan["added_source_ids"]:
        related = [fid for fid in plan["added_file_ids"] if files[fid]["source_id"] == sid]
        subjects.append(_subject("source", sid, sources[sid]["title"], {"record": sources[sid]}, related))
    for link in event["version_links"]:
        a, b = files[link["old_file_id"]], files[link["new_file_id"]]
        changes = [{"field": k, "old_present": k in a, "new_present": k in b,
                    "old": a.get(k), "new": b.get(k)} for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k) or (k in a) != (k in b)]
        key = inc.digest(inc.encode(link))
        subjects.append(_subject("relation", key, a["file_id"] + " → " + b["file_id"],
                         {"relation": link, "old_record": a, "new_record": b,
                          "metadata_changes": changes, "body_comparison": "not_performed"}, [a["file_id"], b["file_id"]]))
    receipt_raw = inc._file(candidate / "update_receipts" / (plan["update_id"] + ".json"), inc.MAX_JSON)
    # Baseline logs are not assumed to be closed by a new document.
    limits = {k: copy.deepcopy(old.get(k, [])) for k in ("unclosed_items", "retrieval_attempts", "chinese_audit")}
    # A previous candidate can be the next baseline, but its external opinion
    # ledger does not travel with the catalog. Preserve that gap explicitly;
    # never interpret absence of the ledger as absence of blocking opinions.
    limits["prior_update_reviews"] = [
        {"update_id": prior.get("update_id"), "registered_review_state": prior.get("review_state", "unknown"),
         "file_ids": [d.get("file_id") for d in prior.get("date_metadata", [])],
         "review_record_state": "not_obtained", "state": "unknown_pending_verification",
         "next_action": "取得并核对该批次的既有复核记录及未关闭意见；不得据本批次零阻塞认定整库问题已关闭"}
        for prior in old.get("incremental_updates", [])]
    result = {"schema_version": 1, "kind": "reference_update_review", "notice": NOTICE,
              "binding": {"plan_sha256": plan["plan_sha256"], "base_tree_sha256": plan["base_tree_sha256"],
                          "base_catalog_sha256": plan["base_catalog_sha256"], "bundle_sha256": plan["bundle_sha256"],
                          "candidate_catalog_sha256": plan["candidate_catalog_sha256"],
                          "candidate_receipt_sha256": inc.digest(receipt_raw)},
              "update_id": plan["update_id"], "counts": {"before_files": plan["before_files"], "after_files": plan["after_files"],
                  "added_files": len(plan["added_file_ids"]), "added_sources": len(plan["added_source_ids"]),
                  "relations": len(event["version_links"]), "removed_files": 0, "old_records_changed": 0},
              "subjects": subjects, "inherited_limits": limits,
              "clinical_approval": False, "runtime_switched": False, "identity_verified": False,
              "workflow_state": STATE}
    require(receipt["plan"] == plan, "receipt plan mismatch")
    require(inc.tree_hashes(base) == ctx["tree"], "base changed during review preparation")
    require(len(inc.encode(result)) <= inc.MAX_JSON, "review snapshot exceeds size limit")
    return signed(result, "package_sha256")


def blank_ledger(package: dict) -> dict:
    return signed({"schema_version": 1, "kind": "review_proposal_ledger", "package_sha256": package["package_sha256"],
                   "events": [], "workflow_state": STATE, "clinical_approval": False,
                   "identity_verified": False, "runtime_switched": False}, "ledger_sha256")


def _proposal(item: dict, subjects: dict) -> None:
    require(isinstance(item, dict) and set(item) == {"subject_id", "subject_sha256", "decision", "rationale", "evidence", "supersedes"}, "unsupported proposal fields")
    sid = item["subject_id"]
    require(isinstance(sid, str) and sid in subjects, "unknown review subject")
    require(item["subject_sha256"] == subjects[sid]["subject_sha256"], "subject version mismatch")
    require(isinstance(item["decision"], str) and item["decision"] in ACTIONS, "decision is a proposal, never approval")
    _text(item["rationale"], "rationale")
    require(isinstance(item["evidence"], list) and len(item["evidence"]) <= 20, "invalid evidence list")
    if item["decision"] == "propose_include":
        require(bool(item["evidence"]), "include proposal needs original locator; not proof of support")
    for e in item["evidence"]:
        require(isinstance(e, dict) and set(e) == {"file_id", "locator", "note"}, "unsupported evidence fields")
        require(e["file_id"] in subjects[sid]["file_ids"], "evidence file does not belong to subject")
        _text(e["locator"], "original locator", 1000); _text(e["note"], "evidence note", 2000)
    require(item["supersedes"] is None or isinstance(item["supersedes"], str), "invalid supersedes")


def validate_ledger(ledger: dict, package: dict) -> dict:
    require(isinstance(ledger, dict) and set(ledger) == set(blank_ledger(package)), "unsupported ledger contract")
    require(ledger["schema_version"] == 1 and type(ledger["schema_version"]) is int, "invalid ledger version")
    for k in ("kind", "package_sha256", "workflow_state", "clinical_approval", "identity_verified", "runtime_switched"):
        require(ledger[k] == blank_ledger(package)[k] and type(ledger[k]) is type(blank_ledger(package)[k]), "ledger cannot change binding or approval: " + k)
    body = {k: v for k, v in ledger.items() if k != "ledger_sha256"}
    require(inc.digest(inc.encode(body)) == ledger["ledger_sha256"], "ledger digest mismatch")
    require(isinstance(ledger["events"], list) and len(ledger["events"]) <= MAX_EVENTS, "invalid event list")
    subjects = {s["subject_id"]: s for s in package["subjects"]}
    active, all_events, last = {}, {}, None
    for i, event in enumerate(ledger["events"]):
        require(isinstance(event, dict) and set(event) == {"sequence", "previous_event_sha256", "reviewer", "recorded_at", "proposal", "event_sha256"}, "unsupported event fields")
        require(type(event["sequence"]) is int and event["sequence"] == i + 1 and event["previous_event_sha256"] == last, "broken event order")
        raw = {k: v for k, v in event.items() if k != "event_sha256"}
        require(inc.digest(inc.encode(raw)) == event["event_sha256"], "event digest mismatch")
        reviewer = event["reviewer"]
        require(isinstance(reviewer, dict) and set(reviewer) == {"name", "role", "kind"}, "unsupported reviewer identity fields")
        _text(reviewer["name"], "reviewer name", 150)
        require(reviewer["role"] in ROLES and reviewer["kind"] in KINDS, "unknown reviewer role or kind")
        _stamp(event["recorded_at"]); item = event["proposal"]; _proposal(item, subjects)
        key = (reviewer["name"], reviewer["role"], reviewer["kind"], item["subject_id"])
        expected = active.get(key)
        require(item["supersedes"] == expected, "supersedes must reference this declared reviewer's latest opinion only")
        active[key] = event["event_sha256"]; last = event["event_sha256"]; all_events[last] = event
    return {"active": [all_events[x] for x in active.values()]}


def summarize(ledger: dict, package: dict) -> dict:
    current = validate_ledger(ledger, package)["active"]
    decisions = {s["subject_id"]: [] for s in package["subjects"]}
    for e in current:
        decisions[e["proposal"]["subject_id"]].append(e["proposal"]["decision"])
    # Never select the most favorable vote or silently supersede other reviewers.
    inherited = package["inherited_limits"].get("prior_update_reviews", [])
    return {"review_scope": "current_update_only",
            "unreviewed_subjects": [k for k, v in decisions.items() if not v],
            "blocking_subjects": [k for k, v in decisions.items() if any(x != "propose_include" for x in v)],
            "conflicting_subjects": [k for k, v in decisions.items() if len(set(v)) > 1],
            "current_update_proposal_coverage_complete": all(decisions.values()),
            "inherited_unverified_update_ids": [r["update_id"] for r in inherited],
            "inherited_review_history_complete": not inherited,
            "proposal_coverage_complete": all(decisions.values()) and not inherited, "active_opinions": len(current),
            "total_history_events": len(ledger["events"]), "workflow_state": STATE,
            "clinical_approval": False, "identity_verified": False, "runtime_switched": False}


def append_proposals(package: dict, decisions: dict, prior: dict | None = None) -> dict:
    prior = blank_ledger(package) if prior is None else prior
    validate_ledger(prior, package)
    require(isinstance(decisions, dict) and set(decisions) == {"schema_version", "package_sha256", "expected_ledger_sha256", "reviewer", "recorded_at", "items"}, "unsupported decision submission")
    require(type(decisions["schema_version"]) is int and decisions["schema_version"] == 1, "invalid submission version")
    require(decisions["package_sha256"] == package["package_sha256"], "review package changed; re-review")
    require(decisions["expected_ledger_sha256"] == prior["ledger_sha256"], "review history conflict; reload current record")
    require(isinstance(decisions["items"], list) and 0 < len(decisions["items"]) <= len(package["subjects"]), "empty or oversized submission")
    result = {k: copy.deepcopy(v) for k, v in prior.items() if k != "ledger_sha256"}
    seen = set()
    for item in decisions["items"]:
        require(isinstance(item, dict) and isinstance(item.get("subject_id"), str), "invalid proposal")
        require(item["subject_id"] not in seen, "duplicate subject in submission"); seen.add(item["subject_id"])
        result["events"].append(signed({"sequence": len(result["events"]) + 1,
             "previous_event_sha256": result["events"][-1]["event_sha256"] if result["events"] else None,
             "reviewer": decisions["reviewer"], "recorded_at": decisions["recorded_at"],
             "proposal": item}, "event_sha256"))
    result = signed(result, "ledger_sha256"); validate_ledger(result, package)
    return result


def _md(value: Any) -> str:
    if value is None:
        return "未登记 / 未知"
    if isinstance(value, (dict, list, bool)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    value = html.escape(str(value), quote=False).replace("\n", " ⏎ ").replace("\r", "")
    return re.sub(r"([\\`*_{}\[\]()#+.!|])", r"\\\1", value)


def markdown(package: dict, ledger: dict) -> str:
    summary = summarize(ledger, package)
    lines = ["# 文献库更新差异与复核意见", "", "> " + NOTICE, "",
             "批次：" + _md(package["update_id"]), "", "**本文件不是正式放行记录。**", "",
             "登记数量：" + _md(package["counts"]), "", "复核包SHA256：`" + package["package_sha256"] + "`", "",
             "## 复核进度（不是批准率）", "", _md(summary), ""]
    for s in package["subjects"]:
        lines += ["## " + _md(s["subject_id"] + " · " + s["title"]), "", "| 字段 | 登记内容 |", "|---|---|"]
        for k, v in s["data"].items():
            if isinstance(v, dict):
                for field, value in sorted(v.items()):
                    lines.append("| " + _md(k + " / " + FIELDS.get(field, field)) + " | " + _md(value) + " |")
            else:
                lines.append("| " + _md(k) + " | " + _md(v) + " |")
        lines += ["", "关联文件：" + _md(s["file_ids"]), ""]
    lines += ["## 既有未关闭事项与获取失败（不自动关闭）", ""]
    for k, rows in package["inherited_limits"].items():
        lines += ["### " + k, "", _md(rows), ""]
    lines += ["## 意见历史（身份自述、未经认证）", ""]
    for e in ledger["events"]:
        lines += ["### 记录 " + str(e["sequence"]), "", _md(e), ""]
    return "\n".join(lines) + "\n"


def _review_template(path: Path | None = None) -> str:
    # Canonical text newlines match generation and later template verification,
    # including Windows checkouts with CRLF. The raw file hash remains bound by
    # the release toolchain; this does not accept altered exported HTML bytes.
    path = Path(__file__).parent / "web/update_review.html" if path is None else path
    return path.read_text(encoding="utf-8")


def render_html(package: dict, ledger: dict) -> str:
    template = _review_template()
    data = {"package": package, "ledger": ledger, "summary": summarize(ledger, package), "actions": ACTIONS, "labels": FIELDS}
    encoded = json.dumps(data, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    require(template.count("__REVIEW_DATA__") == 1, "invalid review template")
    return template.replace("__REVIEW_DATA__", encoded)


def export_review(base: Path, bundle: Path, candidate: Path, output: Path,
                  decisions: Path | None = None, prior: Path | None = None) -> dict:
    package = snapshot(base, bundle, candidate)
    input_files = {p: inc._file(p, inc.MAX_JSON) for p in (decisions, prior) if p is not None}
    ledger = blank_ledger(package) if prior is None else inc._json(input_files[prior])
    validate_ledger(ledger, package)
    if decisions is not None:
        ledger = append_proposals(package, inc._json(input_files[decisions]), ledger)
    payload = {"review.json": inc.encode(package), "review-record.json": inc.encode(ledger),
               "review.md": markdown(package, ledger).encode("utf-8"), "review.html": render_html(package, ledger).encode("utf-8")}
    output = inc._no_links(output)
    for root in (base, bundle.parent, candidate):
        root = inc._no_links(root)
        require(not output.is_relative_to(root) and not root.is_relative_to(output), "review output overlaps immutable input")
    for path in input_files:
        require(not inc._no_links(path).is_relative_to(output), "review output contains input records")
    require(output.parent.is_dir(), "output parent missing")
    require(snapshot(base, bundle, candidate) == package, "inputs changed before review export")
    output.mkdir(mode=0o700, exist_ok=False)
    for name, data in payload.items():
        inc._write_new(output / name, data)
    require(all(inc._file(path) == data for path, data in input_files.items()), "review input changed during export")
    require(snapshot(base, bundle, candidate) == package, "inputs changed during review export")
    hashes = {k: inc.digest(v) for k, v in payload.items()}
    require(inc.tree_hashes(output) == dict(sorted(hashes.items())), "review output changed during export")
    manifest = {"kind": "reference_update_review_export", "package_sha256": package["package_sha256"],
                "ledger_sha256": ledger["ledger_sha256"], "files": hashes, "workflow_state": STATE,
                "clinical_approval": False, "identity_verified": False, "runtime_switched": False}
    # Last, no-overwrite completion marker. No active-library mutation or cleanup.
    inc._write_new(output / ".manifest-ready.json", inc.encode(manifest))
    os.link(output / ".manifest-ready.json", output / "manifest.json")
    return {**summarize(ledger, package), "package_sha256": package["package_sha256"], "ledger_sha256": ledger["ledger_sha256"],
            "output_state": "exported_proposals_only"}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("build", "record"))
    for name in ("base", "bundle", "candidate", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--decisions", type=Path); p.add_argument("--prior", type=Path)
    args = p.parse_args(argv)
    try:
        require((args.command == "record") == (args.decisions is not None), "record needs decisions; build must not receive decisions")
        result = export_review(args.base, args.bundle, args.candidate, args.output, args.decisions, args.prior)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"state": "failed", "error_type": type(exc).__name__, "error": str(exc),
                          "clinical_approval": False, "runtime_switched": False}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
