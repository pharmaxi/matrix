"""Bounded run-level issue handoff, never a second library or approval provider.

All identities, evidence records and results are caller declarations. This pure
module reads no paths, writes no files, calls no network/model, and cannot close
medical/regulatory/actual-user approval. Hashes bind snapshots, not their truth.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime
import hashlib
import json
import re

VERSION = "matrix-pending-workflow/v1"
MAX_BYTES = 10 * 1024 * 1024
MAX_CONTEXT = 2500
MAX_ITEMS = 1000
MAX_EVENTS = 5000
MAX_LINKS = 20000
MAX_BOUND_REFS = 25000
CATEGORIES = {"source_acquisition", "translation", "medical_support",
              "regulatory_applicability", "actual_user_acceptance", "technical"}
KINDS = {"source", "segment", "claim", "report_location", "artifact", "task"}
ACTIONS = {"feedback", "evidence_added", "fix_proposed", "retest_pass",
           "retest_fail", "request_closure"}
AXES = {"source_and_original": "not_authorized_by_this_tracker",
        "medical_support": "pending_external_review",
        "current_applicability": "pending_external_review",
        "human_approval": "not_authenticated"}
SUMMARY_GUIDANCE = {
    "source_acquisition": ("资料维护人员及相应医学/监管复核角色", "原件或版本缺口限制相关来源在报告及项目中的使用。", [
        "取得可核验完整原件，绑定来源、实际版本、产品/批准号与合法获取记录。",
        "按该问题另行核当前官方状态及地区/项目适用性，保留未解决限制。"]),
    "translation": ("医学/监管译审角色及来源资料维护人员", "候选译文或图像残片的疑义可能影响条件、术语与原句解释。", [
        "逐处回原图/原文和相邻条件核对完整范围，记录未知、否定、数字/单位及正式术语依据。",
        "保留修改前后绑定，实际专业人员复核受影响全部表现位置；候选中译不代官方中文原件。"]),
    "medical_support": ("临床医学、药代/生物分析/统计及质量复核角色", "源内疑点或研究身份未定时，不能据此形成确定药物、BE或方法建议。", [
        "取得并核对直接原始研究、完整条件、补充资料及必要的公开更正/澄清。",
        "实际专业复核者记录支持边界、冲突处理和全部关联报告位置；不利观察不得删除。"]),
    "regulatory_applicability": ("相应地区监管及项目医学/质量复核角色", "通用资料和历史版本不能直接成为目标项目当前要求。", [
        "回查官方发布/生效/地区采用和过渡条件，绑定具体产品及项目时点/方案事实。",
        "实际适用性复核记录需说明允许用途与剩余限制；不得以文件存在或哈希自动放行。"]),
    "actual_user_acceptance": ("用户指定的另一位实际使用者；问题由实际复核角色复测", "尚无独立实际使用观察，不能判断员工/Office允许用途已验收。", [
        "在指定冻结副本真实执行，记录实际观察、输入、环境/版本、证据、真实执行人及实际日期。",
        "缺前提记阻塞；发现问题保留原观察、修正版本和真实复测证据，不由AI代填通过或签署。"]),
    "technical": ("技术维护人员及独立技术复核角色", "技术问题影响已声明功能或交接；技术解决不关闭医学/监管/人类用途要求。", [
        "保留修正版本及当前绑定的独立复测记录，正反例与受影响位置均有依据。",
        "仅声明技术解决范围；来源、医学支持、当前适用性和人工批准分别保留。"]),
}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")


def _need(condition, message):
    if not condition:
        raise ValueError("pending_workflow: " + message)


def _encoded(value):
    try:
        result = json.dumps(value, ensure_ascii=False, sort_keys=True,
                            separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError("pending_workflow: invalid JSON value") from exc
    _need(len(result) <= MAX_BYTES, "payload exceeds size limit")
    return result


def digest(value):
    """Canonical JSON digest; not authentication or medical verification."""
    return hashlib.sha256(_encoded(value)).hexdigest()


def _text(value, name, maximum=6000):
    _need(isinstance(value, str) and 0 < len(value.strip()) <= maximum, "invalid " + name)
    _need(not any(ord(c) < 32 and c not in "\n\t" for c in value), "control character in " + name)


def _id(value, name):
    _need(isinstance(value, str) and _ID.fullmatch(value) is not None, "invalid " + name)


def _sha(value, name):
    _need(isinstance(value, str) and _SHA.fullmatch(value) is not None, "invalid " + name)


def _time(value):
    _text(value, "recorded_at", 64)
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("pending_workflow: invalid recorded_at") from exc
    _need(stamp.tzinfo is not None, "recorded_at requires timezone")


def _fields(value, expected, label):
    _need(isinstance(value, dict) and set(value) == set(expected), "unsupported " + label + " fields")


def _contexts(values):
    _need(isinstance(values, list) and 0 < len(values) <= MAX_CONTEXT, "invalid context list")
    result = {}
    for value in values:
        _fields(value, ("ref", "kind", "version_sha256", "parent_refs", "locator", "metadata"), "context")
        _id(value["ref"], "context ref")
        _need(value["ref"] not in result, "duplicate context ref")
        _need(isinstance(value["kind"], str) and value["kind"] in KINDS, "unknown context kind")
        _sha(value["version_sha256"], "context version_sha256")
        _text(value["locator"], "context locator", 2000)
        parents = value["parent_refs"]
        _need(isinstance(parents, list) and len(parents) <= MAX_CONTEXT and
              all(isinstance(p, str) for p in parents) and len(set(parents)) == len(parents), "invalid parent_refs")
        _need(isinstance(value["metadata"], dict) and len(_encoded(value["metadata"])) <= 16000, "invalid context metadata")
        result[value["ref"]] = deepcopy(value)
    links = 0
    for value in result.values():
        _need(set(value["parent_refs"]) <= set(result), "unresolved parent ref")
        links += len(value["parent_refs"])
    _need(links <= MAX_LINKS, "context links exceed size limit")
    # Iterative topological walk avoids recursion/deep input exhaustion.
    done = set()
    remaining = set(result)
    while remaining:
        ready = {r for r in remaining if set(result[r]["parent_refs"]) <= done}
        _need(bool(ready), "cyclic context refs")
        done.update(ready)
        remaining.difference_update(ready)
    return result


def _related(refs, context, children):
    """Explicit scopes + descendants, then their ancestors; no inferred semantics."""
    descendants = set(refs)
    todo = list(refs)
    while todo:
        ref = todo.pop()
        more = children[ref] - descendants
        descendants.update(more)
        todo.extend(more)
    bound = set(descendants)
    todo = list(bound)
    while todo:
        ref = todo.pop()
        more = set(context[ref]["parent_refs"]) - bound
        bound.update(more)
        todo.extend(more)
    return sorted(bound), sorted(descendants)


def _item(value, context, children):
    required = {"id", "title", "category", "priority", "next_action", "scope_refs"}
    _need(isinstance(value, dict) and required <= set(value) <= required | {"revision", "evidence_dates"}, "unsupported issue fields")
    _id(value["id"], "issue id")
    _text(value["title"], "issue title")
    _text(value["next_action"], "next_action")
    _need(isinstance(value["category"], str) and value["category"] in CATEGORIES, "unknown issue category")
    _need(value["priority"] in ("low", "medium", "high", "critical"), "unknown priority")
    refs = value["scope_refs"]
    _need(isinstance(refs, list) and 0 < len(refs) <= MAX_CONTEXT and
          all(isinstance(r, str) for r in refs) and len(refs) == len(set(refs)), "invalid scope_refs")
    _need(set(refs) <= set(context), "unresolved issue scope ref; preserve explicit missing-source tombstone")
    body = {**deepcopy(value), "revision": value.get("revision", 1), "evidence_dates": deepcopy(value.get("evidence_dates", []))}
    _need(type(body["revision"]) is int and 0 < body["revision"] <= 1000000, "invalid issue revision")
    dates = body["evidence_dates"]
    _need(isinstance(dates, list) and len(dates) <= 100, "invalid evidence_dates")
    for stamp in dates:
        _need(isinstance(stamp, str), "invalid evidence date")
        try:
            _need(date.fromisoformat(stamp).isoformat() == stamp, "noncanonical evidence date")
        except ValueError as exc:
            raise ValueError("pending_workflow: invalid evidence date") from exc
    _need(len(set(dates)) == len(dates), "duplicate evidence date")
    bound, affected = _related(refs, context, children)
    return {**body, "issue_sha256": digest(body),
            "basis_sha256": digest({"issue": body, "bound_context": [context[r] for r in bound]}),
            "bound_refs": bound, "affected_refs": affected}


def create_register(run_id, context, items, created_at):
    """Build an explicit snapshot. Input statuses/bools cannot grant closure."""
    _id(run_id, "run_id")
    _time(created_at)
    graph = _contexts(context)
    _need(isinstance(items, list) and 0 < len(items) <= MAX_ITEMS, "invalid issue list")
    children = {r: set() for r in graph}
    for ref, row in graph.items():
        for parent in row["parent_refs"]:
            children[parent].add(ref)
    computed = []
    bound_count = 0
    for value in items:
        row = _item(value, graph, children)
        bound_count += len(row["bound_refs"])
        _need(bound_count <= MAX_BOUND_REFS, "bound issue refs exceed size limit")
        computed.append(row)
    _need(len({v["id"] for v in computed}) == len(computed), "duplicate issue id")
    body = {"schema_version": VERSION, "kind": "run_pending_register", "run_id": run_id,
            "created_at": created_at, "context": deepcopy(context), "items": computed,
            "approval_axes": deepcopy(AXES), "identity_authenticated": False,
            "formal_library_changed": False, "medical_closure_authorized": False}
    return {**body, "register_sha256": digest(body)}


def validate_register(register):
    _fields(register, ("schema_version", "kind", "run_id", "created_at", "context", "items", "approval_axes",
                       "identity_authenticated", "formal_library_changed", "medical_closure_authorized", "register_sha256"), "register")
    _need(isinstance(register["items"], list), "invalid computed issue list")
    raw = []
    for item in register["items"]:
        _fields(item, ("id", "title", "category", "priority", "next_action", "scope_refs", "revision", "evidence_dates", "issue_sha256",
                       "basis_sha256", "bound_refs", "affected_refs"), "computed issue")
        raw.append({k: deepcopy(item[k]) for k in ("id", "title", "category", "priority", "next_action", "scope_refs", "revision", "evidence_dates")})
    expected = create_register(register["run_id"], register["context"], raw, register["created_at"])
    _need(register == expected and all(type(register[k]) is bool for k in
          ("identity_authenticated", "formal_library_changed", "medical_closure_authorized")), "register drift or approval alteration")
    return {item["id"]: item for item in register["items"]}


def refresh_register(register, context, items=None, *, created_at):
    """Retain every issue ID; changed contexts make old event bindings stale."""
    old = validate_register(register)
    if items is None:
        items = [{k: deepcopy(v[k]) for k in ("id", "title", "category", "priority", "next_action", "scope_refs", "revision", "evidence_dates")}
                 for v in register["items"]]
    else:
        items = deepcopy(items)
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] in old:
                previous = old[item["id"]]
                _need(item.get("category") == previous["category"], "refresh cannot downgrade/change an issue category")
                compared = {k: item.get(k, previous[k] if k == "evidence_dates" else None)
                            for k in ("id", "title", "category", "priority", "next_action", "scope_refs", "evidence_dates")}
                prior = {k: previous[k] for k in compared}
                revision = previous["revision"] + (compared != prior)
                _need(item.get("revision", revision) == revision, "issue revision must advance exactly once for content changes")
                item["revision"] = revision
                item.setdefault("evidence_dates", deepcopy(previous["evidence_dates"]))
    result = create_register(register["run_id"], context, items, created_at)
    _need(set(old) <= {v["id"] for v in result["items"]}, "refresh cannot drop inherited issues")
    return result


def blank_ledger(register):
    validate_register(register)
    body = {"schema_version": VERSION, "kind": "run_pending_feedback", "run_id": register["run_id"],
            "events": [], "identity_authenticated": False, "medical_closure_authorized": False}
    return {**body, "ledger_sha256": digest(body)}


def _event(value):
    _fields(value, ("event_id", "sequence", "previous_event_sha256", "issue_id", "issue_sha256", "basis_sha256",
                    "action", "actor", "recorded_at", "note", "evidence", "event_sha256"), "event")
    _id(value["event_id"], "event_id")
    _id(value["issue_id"], "event issue_id")
    _sha(value["issue_sha256"], "event issue_sha256")
    _sha(value["basis_sha256"], "event basis_sha256")
    _need(isinstance(value["action"], str) and value["action"] in ACTIONS, "unsupported action; approval/closed is not accepted")
    _time(value["recorded_at"])
    _text(value["note"], "event note")
    actor = value["actor"]
    _fields(actor, ("kind", "record_id", "role"), "actor")
    _need(isinstance(actor["kind"], str) and actor["kind"] in ("ai_assisted", "automated", "human_declared"), "unknown actor kind")
    _id(actor["record_id"], "actor record_id")
    _text(actor["role"], "actor role", 100)
    evidence = value["evidence"]
    _need(isinstance(evidence, list) and len(evidence) <= 20, "invalid event evidence")
    seen = set()
    for row in evidence:
        _fields(row, ("ref", "sha256", "locator"), "event evidence")
        _id(row["ref"], "evidence ref")
        _sha(row["sha256"], "evidence sha256")
        _text(row["locator"], "evidence locator", 2000)
        _need(row["ref"] not in seen, "duplicate evidence ref")
        seen.add(row["ref"])
    if value["action"] in ("evidence_added", "fix_proposed", "retest_pass", "retest_fail", "request_closure"):
        _need(bool(evidence), "action requires explicit evidence record")
    _need(digest({k: v for k, v in value.items() if k != "event_sha256"}) == value["event_sha256"], "event digest mismatch")


def _evidence_current(event, item, graph):
    for row in event["evidence"]:
        if (row["ref"] not in item["bound_refs"] or row["ref"] not in graph or
                row["sha256"] != graph[row["ref"]]["version_sha256"]):
            return False
    if event["action"] in ("retest_pass", "retest_fail"):
        return any(graph[row["ref"]]["kind"] in ("artifact", "task") and
                   graph[row["ref"]]["metadata"].get("record_kind") in ("retest_record", "actual_use_observation")
                   for row in event["evidence"])
    return True


def validate_ledger(ledger, register, *, expected_ledger_sha256=None):
    items = validate_register(register)
    _fields(ledger, ("schema_version", "kind", "run_id", "events", "identity_authenticated",
                     "medical_closure_authorized", "ledger_sha256"), "ledger")
    _need(ledger["schema_version"] == VERSION and ledger["kind"] == "run_pending_feedback" and
          ledger["run_id"] == register["run_id"], "ledger run/schema mismatch")
    _need(ledger["identity_authenticated"] is False and ledger["medical_closure_authorized"] is False,
          "ledger cannot authenticate actors or authorize medical closure")
    _need(digest({k: v for k, v in ledger.items() if k != "ledger_sha256"}) == ledger["ledger_sha256"], "ledger digest mismatch")
    if expected_ledger_sha256 is not None:
        _sha(expected_ledger_sha256, "externally retained ledger head")
        _need(ledger["ledger_sha256"] == expected_ledger_sha256, "history differs from externally retained ledger head")
    _need(isinstance(ledger["events"], list) and len(ledger["events"]) <= MAX_EVENTS, "invalid event history")
    previous, seen = None, set()
    graph = {c["ref"]: c for c in register["context"]}
    for index, event in enumerate(ledger["events"], 1):
        _event(event)
        _need(event["event_id"] not in seen, "duplicate event_id")
        seen.add(event["event_id"])
        _need(type(event["sequence"]) is int and event["sequence"] == index and event["previous_event_sha256"] == previous,
              "broken append-only event chain")
        _need(event["issue_id"] in items, "history contains unknown issue; retain inherited issue")
        item = items[event["issue_id"]]
        if event["issue_sha256"] == item["issue_sha256"] and event["basis_sha256"] == item["basis_sha256"]:
            _need(_evidence_current(event, item, graph), "current event lacks bound evidence/explicit retest record")
        previous = event["event_sha256"]
    return items


def append_feedback(register, ledger, submission):
    """Append a bound observation. Caller identities/evidence remain unauthenticated."""
    items = validate_ledger(ledger, register)
    _fields(submission, ("event_id", "expected_ledger_sha256", "issue_id", "issue_sha256", "basis_sha256",
                         "action", "actor", "recorded_at", "note", "evidence"), "submission")
    _need(submission["expected_ledger_sha256"] == ledger["ledger_sha256"], "concurrent feedback conflict; reload current ledger")
    _id(submission["issue_id"], "submission issue_id")
    _need(submission["issue_id"] in items, "unknown issue id")
    item = items[submission["issue_id"]]
    _need(submission["issue_sha256"] == item["issue_sha256"] and submission["basis_sha256"] == item["basis_sha256"],
          "issue/dependency basis changed; re-read and retest")
    graph = {c["ref"]: c for c in register["context"]}
    for record in submission["evidence"] if isinstance(submission["evidence"], list) else []:
        _need(isinstance(record, dict) and record.get("ref") in graph, "evidence ref is not in explicit context")
        _need(record.get("sha256") == graph[record["ref"]]["version_sha256"], "evidence version differs from current context")
        _need(record["ref"] in item["bound_refs"], "evidence not bound to issue scope")
    event = {k: deepcopy(v) for k, v in submission.items() if k != "expected_ledger_sha256"}
    event.update(sequence=len(ledger["events"]) + 1,
                 previous_event_sha256=ledger["events"][-1]["event_sha256"] if ledger["events"] else None)
    event["event_sha256"] = digest(event)
    _event(event)
    _need(_evidence_current(event, item, graph), "retest requires a bound retest_record or actual_use_observation artifact/task")
    result = {k: deepcopy(v) for k, v in ledger.items() if k != "ledger_sha256"}
    result["events"].append(event)
    result["ledger_sha256"] = digest(result)
    validate_ledger(result, register)
    return result


def summarize(register, ledger):
    """Derive unresolved/stale/retest/candidate states; never scientific approval."""
    items = validate_ledger(ledger, register)
    graph = {c["ref"]: c for c in register["context"]}
    rows = []
    for iid, item in items.items():
        history = [e for e in ledger["events"] if e["issue_id"] == iid]
        current = [e for e in history if e["issue_sha256"] == item["issue_sha256"] and
                   e["basis_sha256"] == item["basis_sha256"] and _evidence_current(e, item, graph)]
        state = "not_executed" if item["category"] == "actual_user_acceptance" else "open"
        stale = len(history) - len(current)
        if stale:
            state = "stale_retest_required"
        last_fix = None
        last_pass = None
        for event in current:
            action = event["action"]
            if action == "evidence_added":
                state = "evidence_added_pending_review"
                last_pass = None
            elif action == "fix_proposed":
                state, last_fix, last_pass = "awaiting_retest", event, None
            elif action == "retest_fail":
                state, last_pass = "retest_required", None
            elif action == "retest_pass":
                # Distinct declared record IDs are NOT identity authentication.
                independent = last_fix is None or (event["actor"]["record_id"] != last_fix["actor"]["record_id"] and
                               bool({r["ref"] for r in event["evidence"]} - {r["ref"] for r in last_fix["evidence"]}))
                if independent:
                    state, last_pass = "ready_for_human_review", event
                else:
                    state, last_pass = "retest_required", None
            elif action == "request_closure":
                if last_pass:
                    state = "technical_resolved_declared" if item["category"] == "technical" else "closure_candidate"
                else:
                    state = "retest_required"
        # Do not let an unbound historic pass appear current after a refresh.
        if history and not current:
            state = "stale_retest_required"
        role, impact, closure = SUMMARY_GUIDANCE[item["category"]]
        declarations, progress, authority, date_scopes = [], [], [], []
        locators = []
        for ref in item["scope_refs"]:
            node = graph[ref]
            metadata = node["metadata"]
            locators.append({"ref": ref, "kind": node["kind"], "locator": node["locator"],
                             "version_sha256": node["version_sha256"]})
            if "original_status_claim" in metadata:
                declarations.append({"scope_ref": ref, "value": deepcopy(metadata["original_status_claim"]), "authenticated": False})
            for key in ("current_mechanical_progress", "mechanical_progress"):
                if key in metadata:
                    progress.append({"scope_ref": ref, "value": deepcopy(metadata[key]), "medical_approval": False})
            if isinstance(metadata.get("responsible_role"), str) and metadata["responsible_role"].strip():
                role = metadata["responsible_role"].strip()
            if isinstance(metadata.get("impact"), str) and metadata["impact"].strip():
                impact = metadata["impact"].strip()
            if isinstance(metadata.get("closure_evidence"), list):
                declared = metadata["closure_evidence"]
                if declared and all(isinstance(x, str) and x.strip() for x in declared):
                    closure = [x.strip() for x in declared]
            if isinstance(metadata.get("required_authority_or_review"), list):
                authority.extend(deepcopy(metadata["required_authority_or_review"]))
            if isinstance(metadata.get("date_scope"), dict):
                date_scopes.append({**deepcopy(metadata["date_scope"]), "scope_ref": ref})
        report_locations = [{"ref": ref, "locator": graph[ref]["locator"], "metadata": deepcopy(graph[ref]["metadata"])}
                            for ref in item["affected_refs"] if graph[ref]["kind"] == "report_location"]
        rows.append({"id": iid, "title": item["title"], "category": item["category"],
                     "priority": item["priority"], "revision": item["revision"], "evidence_dates": deepcopy(item["evidence_dates"]),
                     "state": state, "next_action": item["next_action"],
                     "responsible_role": role, "role_is_not_a_named_or_authenticated_approver": True,
                     "impact": impact, "closure_evidence_required": list(closure),
                     "original_status_declarations": declarations, "current_mechanical_progress": progress,
                     "required_authority_or_review": authority, "date_scopes": date_scopes,
                     "scope_locators": locators, "affected_report_locations": report_locations,
                     "issue_sha256": item["issue_sha256"], "basis_sha256": item["basis_sha256"],
                     "affected_refs": item["affected_refs"], "history_events": len(history),
                     "current_bound_events": len(current), "stale_history_events": stale,
                     "approval_axes": deepcopy(AXES), "medical_closure_authorized": False,
                     "identity_authenticated": False})
    return {"kind": "run_pending_summary", "run_id": register["run_id"],
            "register_sha256": register["register_sha256"], "ledger_sha256": ledger["ledger_sha256"],
            "items": rows, "counts_by_state": {s: sum(r["state"] == s for r in rows) for s in sorted({r["state"] for r in rows})},
            "notice": "范围/依赖/事件校验仅作机械交接；身份和证据为调用方声明，医学/监管/真实使用用途批准未由本模块取得。",
            "medical_closure_authorized": False, "identity_authenticated": False}


def make_dossier_context(dossier):
    """Reuse the sole compiler, derive scope/version links without copying texts."""
    _need(isinstance(dossier, dict), "dossier must be an object")
    from reviewed_evidence_compiler import compile_reviewed_dossier, segment_context_sha256, statement_basis_sha256
    compile_reviewed_dossier(dossier.get("drug"), dossier)
    context = []
    for source in dossier["sources"]:
        context.append({"ref": "source:" + source["id"], "kind": "source", "version_sha256": digest(source),
                        "parent_refs": [], "locator": "dossier.sources/" + source["id"],
                        "metadata": {k: deepcopy(source[k]) for k in ("id", "title", "url", "sha256", "access_level", "identity", "version") if k in source}})
    for segment in dossier["segments"]:
        version = {"context_sha256": segment_context_sha256(dossier, segment),
                   "original_sha256": segment["original_sha256"], "translation_sha256": segment["translation"].get("sha256")}
        context.append({"ref": "segment:" + segment["id"], "kind": "segment", "version_sha256": digest(version),
                        "parent_refs": ["source:" + segment["source_id"]], "locator": "dossier.segments/" + segment["id"],
                        "metadata": {"id": segment["id"], **version, "source_locator": deepcopy(segment["locator"])}})
    for claim in dossier["claims"]:
        context.append({"ref": "claim:" + claim["id"], "kind": "claim", "version_sha256": statement_basis_sha256(dossier, claim),
                        "parent_refs": ["segment:" + sid for sid in claim["segment_ids"]], "locator": "dossier.claims/" + claim["id"],
                        "metadata": {"id": claim["id"], "section": claim["section"], "status": claim["status"],
                                     "support_review": claim["support_review"], "applicability": claim["applicability"]}})
        context.append({"ref": "report:" + claim["id"], "kind": "report_location", "version_sha256": digest({"section": claim["section"], "statement": claim["report_statement"]["sha256"]}),
                        "parent_refs": ["claim:" + claim["id"]], "locator": "report.section/" + str(claim["section"]) + "/claim/" + claim["id"],
                        "metadata": {"section": claim["section"], "claim_id": claim["id"]}})
    _contexts(context)
    return context


def markdown(register, ledger):
    summary = summarize(register, ledger)
    def plain(value):
        text = str(value).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ⏎ ")
        return re.sub(r"([`*_{}\[\]()#+.!])", r"\\\1", text)
    lines = ["# 本次运行待关闭事项", "", summary["notice"], "", "运行：" + plain(summary["run_id"]),
             "", "条目是明确范围的跟踪记录，不等去重后的医学问题总数或专业完成率。责任角色不是已指定真实审批者。",
             "", "|稳定ID|优先级|问题/任务|机械交接状态|责任角色|", "|---|---|---|---|---|"]
    for row in summary["items"]:
        lines.append("|" + "|".join(plain(row[k]) for k in ("id", "priority", "title", "state", "responsible_role")) + "|")
    for row in summary["items"]:
        lines += ["", "## " + plain(row["id"] + " · " + row["title"]), "",
                  "状态：" + plain(row["state"]) + "；优先级：" + plain(row["priority"]) + "；事项revision：" + str(row["revision"]),
                  "", "责任角色（未指定真实审批者）：" + plain(row["responsible_role"]),
                  "", "影响：" + plain(row["impact"]), "", "下一动作：" + plain(row["next_action"])]
        if row["original_status_declarations"]:
            values = []
            for declaration in row["original_status_declarations"]:
                value = declaration["value"]
                if isinstance(value, dict):
                    value = {k: value[k] for k in ("state", "closed", "kind", "title") if k in value}
                values.append(value)
            lines += ["", "原始状态声明（未认证）：" + plain(json.dumps(values, ensure_ascii=False))]
        if row["current_mechanical_progress"]:
            lines += ["", "当前机械进展（不等专业批准）：" + plain(json.dumps(row["current_mechanical_progress"], ensure_ascii=False))]
        lines += ["", "关闭所需证据（本模块不自动专业关闭）：", "", *["- " + plain(v) for v in row["closure_evidence_required"]]]
        if row["required_authority_or_review"]:
            lines += ["", "还需的原件/适用性及真实审阅：", "", *["- " + plain(v) for v in row["required_authority_or_review"]]]
        locations = [r["locator"] for r in row["affected_report_locations"]]
        lines += ["", "显式关联报告位置：" + (plain("；".join(locations)) if locations else "本范围未建立报告关系，不能推定其他位置不受影响。"),
                  "", "来源/任务定位：" + plain("；".join(r["locator"] for r in row["scope_locators"])),
                  "", "原证据/观察日期：" + plain(row["evidence_dates"]) + "；处理时间另见register.created_at；真实执行日期不得由此推定。"]
    return "\n".join(lines) + "\n"
