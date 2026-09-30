"""WP2-A: append-only, offline candidate snapshots; never mutate the active library.

A plan hash binds the base tree, bundle bytes and candidate catalog. `stage`
requires that hash and a fresh, disjoint destination. Publication is an exclusive
hard link of a fully written catalog, last; unsupported filesystems fail closed.
This is file/contract validation, NOT medical, regulatory or human approval.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import stat
import sys
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from .catalog import ReferenceLibrary

FORMAT = {"pdf": "pdf", "doc": "doc", "docx": "docx", "xlsx": "xlsx", "html-text": "txt"}
PENDING = "候选入库，待专业复核"
MAX_ASSET = 100 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
BUNDLE_KEYS = {"schema_version", "update_id", "base_catalog_sha256", "catalog_version", "sources", "files", "version_links"}
FILE_REQUIRED = set("file_id source_id title source_title original_filename original_relative_path asset_path sha256 bytes format file_version file_status keywords topics topic_ids language publishing_jurisdiction kind is_default role acquisition_state source_url download_url publisher project_applicability_verified".split())
FILE_OPTIONAL = set("title_basis pdf_pages file_date registered_source_version jurisdiction_basis source_tier chinese_status china_adoption china_evidence inventory_checked_on source_check_recorded_on source_check_scope version_identification_checked_on same_content_records date_discrepancy source_label_discrepancy".split())
SOURCE_KEYS = set("id title zh_title region type version status use url publisher topics keywords fulltext_status chinese_status china_adoption china_evidence checked".split())
DATE_KEYS = {"published_on", "revised_on", "effective_on", "retrieved_at", "basis"}


class UpdateError(ValueError):
    """A closed failure: no repair, silent downgrade or modification of the base."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise UpdateError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def _json(raw: bytes) -> dict:
    require(len(raw) <= MAX_JSON, "JSON exceeds size limit")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(UpdateError("non-finite JSON")))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise UpdateError("invalid UTF-8 JSON") from exc
    require(isinstance(value, dict), "JSON object required")
    return value


def _plain(value, label: str) -> str:
    require(isinstance(value, str) and bool(value.strip()), "missing text: " + label)
    require(not any(ord(c) < 32 for c in value), "control character: " + label)
    return value


def _hash(value, label: str) -> str:
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None, "invalid SHA256: " + label)
    return value


def _relative(value: str) -> Path:
    value = _plain(value, "relative path").replace("\\", "/")
    p = PurePosixPath(value)
    require(not p.is_absolute() and ":" not in value and ".." not in p.parts and p.parts,
            "unsafe relative path")
    require(all(not x.endswith((".", " ")) and re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", x) is None
                for x in p.parts), "nonportable path")
    return Path(*p.parts)


def _no_links(path: Path) -> Path:
    p = Path(os.path.abspath(path))
    for part in [*reversed(p.parents), p]:
        require(not part.is_symlink(), "symlink path refused")
        if hasattr(part, "is_junction"):
            require(not part.is_junction(), "junction path refused")
    return p


def _file(path: Path, limit: int | None = None) -> bytes:
    p = _no_links(path)
    before = p.stat()
    require(stat.S_ISREG(before.st_mode), "regular file required")
    require(limit is None or before.st_size <= limit, "file exceeds size limit")
    # Inputs must reside in a protected workspace; this is not a hostile-OS sandbox.
    data = p.read_bytes()
    after = p.stat()
    require((before.st_ino, before.st_size, before.st_mtime_ns) ==
            (after.st_ino, after.st_size, after.st_mtime_ns), "file changed while reading")
    return data


def tree_hashes(root: Path) -> dict[str, str]:
    root = _no_links(root)
    require(root.is_dir(), "library directory missing")
    result = {}
    for current, dirs, names in os.walk(root, followlinks=False):
        for name in dirs:
            _no_links(Path(current) / name)
        for name in sorted(names):
            p = Path(current) / name
            result[p.relative_to(root).as_posix()] = digest(_file(p))
    return dict(sorted(result.items()))


def _url(value) -> None:
    value = _plain(value, "source URL")
    try:
        parts = urlsplit(value)
        require(parts.scheme in ("http", "https") and bool(parts.hostname)
                and not parts.username and not parts.password, "invalid source URL")
    except ValueError as exc:
        raise UpdateError("invalid source URL") from exc
    require(re.search(r"(?i)(?:[?&])(?:token|api_key|access_token|signature|sig)=", value) is None,
            "credential-like query in source URL")


def _dates(value: dict) -> None:
    require(isinstance(value, dict) and set(value) == DATE_KEYS, "date fields must be explicit")
    require(isinstance(value["basis"], dict), "date basis object required")
    expected = set()
    for key in ("published_on", "revised_on", "effective_on"):
        if value[key] is not None:
            require(isinstance(value[key], str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value[key]) is not None,
                    "invalid date: " + key)
            try:
                date.fromisoformat(value[key])
            except ValueError as exc:
                raise UpdateError("invalid date: " + key) from exc
            expected.add(key)
    try:
        d = datetime.fromisoformat(value["retrieved_at"].replace("Z", "+00:00"))
        require(d.tzinfo is not None, "retrieval timestamp needs timezone")
    except (ValueError, AttributeError, TypeError) as exc:
        raise UpdateError("invalid retrieval timestamp") from exc
    expected.add("retrieved_at")
    require(set(value["basis"]) == expected, "each recorded date needs its own basis; unknown stays null")
    for key in expected:
        _plain(value["basis"][key], "date basis")


def _keyed(rows, key: str) -> dict:
    require(isinstance(rows, list), "list required: " + key)
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get(key), str), "invalid record: " + key)
        require(row[key] not in result, "duplicate ID: " + row[key])
        result[row[key]] = row
    return result


def _record(row, topics, sources) -> None:
    require(isinstance(row, dict) and FILE_REQUIRED <= set(row) <= FILE_REQUIRED | FILE_OPTIONAL,
            "missing or unsupported file fields")
    fid = _plain(row["file_id"], "file_id")
    require(re.fullmatch(r"[A-Z0-9]+-F\d{3}", fid) is not None, "invalid file ID")
    require(row["source_id"] in sources, "unknown source ID")
    require(fid.rsplit("-F", 1)[0] == row["source_id"], "file/source ID mismatch")
    require(row["is_default"] is False and row["project_applicability_verified"] is False,
            "new record cannot be default or project-approved")
    require(row["file_status"] == PENDING, "new record must remain pending review")
    require(row["acquisition_state"] in {"已取得文件，全文完整性未核验", "仅摘要", "网页快照"},
            "new acquisition state cannot assert complete full text")
    for k in FILE_REQUIRED - {"bytes", "keywords", "topics", "topic_ids", "is_default", "project_applicability_verified"}:
        _plain(row[k], k)
    for k in ("keywords", "topics", "topic_ids"):
        require(isinstance(row[k], list) and all(isinstance(x, str) and x.strip() for x in row[k]), "invalid list: " + k)
    require(bool(row["topic_ids"]) and len(set(row["topic_ids"])) == len(row["topic_ids"])
            and all(t in topics for t in row["topic_ids"]), "unknown or duplicate topic")
    require(row["topics"] == [topics[t]["name"] for t in row["topic_ids"]], "topic labels differ from registered topics")
    require(row["format"] in FORMAT, "unsupported incoming format")
    require(type(row["bytes"]) is int and 0 < row["bytes"] <= MAX_ASSET, "invalid byte count")
    _hash(row["sha256"], "file")
    require(row["asset_path"] == "files/" + row["sha256"] + "." + FORMAT[row["format"]], "asset path/hash/format mismatch")
    original = _relative(row["original_relative_path"])
    require(_relative(row["original_filename"]).name == row["original_filename"]
            and original.name == row["original_filename"], "original filename/path mismatch")
    for key in FILE_OPTIONAL & set(row):
        if key == "pdf_pages":
            require(row[key] is None or (type(row[key]) is int and row[key] > 0), "invalid PDF page count")
        else:
            require(isinstance(row[key], str), "optional metadata must be text: " + key)
    for key in ("source_url", "download_url"):
        _url(row[key])
    # These fields are not set to the ingestion date by this program.
    for key in ("inventory_checked_on", "source_check_recorded_on", "version_identification_checked_on"):
        require(not row.get(key), "new external/legacy verification must not be auto-asserted: " + key)


def prepare(base: Path, bundle_path: Path) -> tuple[dict, dict]:
    """Read and validate. No files are created; returned plan is deterministic."""
    base, bundle_path = _no_links(base), _no_links(bundle_path)
    old_raw, bundle_raw = _file(base / "catalog.json", MAX_JSON), _file(bundle_path, MAX_JSON)
    old, bundle = _json(old_raw), _json(bundle_raw)
    require(set(bundle) == BUNDLE_KEYS and type(bundle["schema_version"]) is int and bundle["schema_version"] == 1,
            "unsupported bundle contract")
    require(bundle["base_catalog_sha256"] == digest(old_raw), "base catalog conflict; re-plan against current version")
    uid = _plain(bundle["update_id"], "update_id")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", uid) is not None, "invalid update ID")
    _plain(bundle["catalog_version"], "catalog_version")
    require(bundle["catalog_version"] != old.get("catalog_version"), "new catalog version required")
    lib = ReferenceLibrary(base)
    sources, files = _keyed(old["sources"], "id"), _keyed(old["files"], "file_id")
    topics = _keyed(old["topics"], "key")
    for row in lib.files:
        lib.file_path(row["file_id"], verify=True)
    baseline_tree = tree_hashes(base)
    previous = old.get("incremental_updates", [])
    require(isinstance(previous, list) and all(isinstance(x, dict) for x in previous), "invalid update history")
    require(all(x.get("update_id") != uid for x in previous), "update ID already present; do not reapply to the candidate")
    candidate = copy.deepcopy(old)
    added_sources, added_files, reused, imports, dated = [], [], [], {}, []
    for sid, source in _keyed(bundle["sources"], "id").items():
        if sid in sources:
            require(source == sources[sid], "existing source is immutable: " + sid)
            continue
        require(set(source) <= SOURCE_KEYS and {"id", "title", "topics", "url", "status"} <= set(source), "invalid new source")
        require(re.fullmatch(r"[A-Z0-9]+", sid) is not None and source["status"] == PENDING, "new source must remain pending")
        _plain(source["title"], "source title"); _url(source["url"])
        require(not source.get("checked"), "new source cannot assert legacy verification")
        require(isinstance(source["topics"], list) and bool(source["topics"])
                and all(x in topics for x in source["topics"]), "unknown source topic")
        sources[sid] = source; candidate["sources"].append(copy.deepcopy(source)); added_sources.append(sid)
    require(isinstance(bundle["files"], list) and isinstance(bundle["version_links"], list), "files and version_links must be lists")
    seen = set()
    for entry in bundle["files"]:
        require(isinstance(entry, dict) and set(entry) == {"record", "input_path", "dates"}, "invalid file entry")
        row = entry["record"]
        require(isinstance(row, dict) and isinstance(row.get("file_id"), str), "invalid file entry ID")
        fid = row["file_id"]
        require(fid not in seen, "duplicate incoming ID: " + fid); seen.add(fid)
        _dates(entry["dates"])
        if fid in files:
            require(row == files[fid], "existing file ID cannot change bytes or metadata: " + fid)
            require(entry["input_path"] is None, "existing record must not import replacement bytes")
            reused.append(fid)
            continue
        _record(row, topics, sources)
        require(all(f["format"] == row["format"] for f in files.values() if f["sha256"] == row["sha256"]),
                "same content has conflicting format")
        asset = row["asset_path"]
        if entry["input_path"] is None:
            require(asset in baseline_tree, "new content needs input_path")
            data = _file(base / asset, MAX_ASSET)
        else:
            p = bundle_path.parent / _relative(entry["input_path"])
            require(p != bundle_path, "bundle is not a document asset")
            data = _file(p, MAX_ASSET)
            imports[asset] = (p, row["sha256"])
        require(len(data) == row["bytes"] and digest(data) == row["sha256"], "incoming asset checksum mismatch: " + fid)
        if asset in baseline_tree:
            require(baseline_tree[asset] == row["sha256"], "existing asset checksum conflict")
        candidate["files"].append(copy.deepcopy(row)); files[fid] = row; added_files.append(fid)
        dated.append({"file_id": fid, **copy.deepcopy(entry["dates"])})
    require(bool(added_files), "no new file records; no candidate written")
    require(all(any(f["source_id"] == s for f in candidate["files"]) for s in added_sources), "orphan new source")
    links, link_keys = [], set()
    for link in bundle["version_links"]:
        require(isinstance(link, dict) and set(link) == {"old_file_id", "new_file_id", "kind", "basis"}, "invalid version link")
        require(link["old_file_id"] in lib.by_id and link["new_file_id"] in added_files, "version link must join an existing and a new record")
        require(link["kind"] in {"revision_candidate", "translation_candidate", "supplement_candidate"}, "unsupported version relation; no automatic supersession")
        _plain(link["basis"], "version relation basis")
        key = (link["old_file_id"], link["new_file_id"], link["kind"])
        require(key not in link_keys, "duplicate version relation"); link_keys.add(key)
        links.append({**copy.deepcopy(link), "review_state": "pending"})
    event = {"update_id": uid, "bundle_sha256": digest(bundle_raw), "base_catalog_sha256": digest(old_raw),
             "date_metadata": dated, "version_links": links, "review_state": "pending"}
    candidate["incremental_updates"] = copy.deepcopy(previous) + [event]
    candidate["catalog_version"] = bundle["catalog_version"]
    result_raw = encode(candidate)
    # Never change existing records, gap/failure logs, dates or unknown metadata.
    require(candidate["files"][:len(old["files"])] == old["files"] and
            candidate["sources"][:len(old["sources"])] == old["sources"], "old records changed")
    for key in set(old) - {"files", "sources", "catalog_version", "incremental_updates"}:
        require(candidate[key] == old[key], "protected metadata changed: " + key)
    require(_file(base / "catalog.json") == old_raw and tree_hashes(base) == baseline_tree,
            "base changed during planning")
    plan = {"contract": "matrix-incremental-candidate-v1", "state": "planned", "update_id": uid,
            "base_catalog_sha256": digest(old_raw), "base_tree_sha256": digest(encode(baseline_tree)),
            "bundle_sha256": digest(bundle_raw), "candidate_catalog_sha256": digest(result_raw),
            "before_files": len(old["files"]), "after_files": len(candidate["files"]),
            "added_file_ids": added_files, "reused_file_ids": reused, "added_source_ids": added_sources,
            "unique_assets_before": len({r["asset_path"] for r in old["files"]}),
            "unique_assets_after": len({r["asset_path"] for r in candidate["files"]}),
            "old_records_preserved": True, "review_state": "pending", "runtime_switched": False,
            "index_action": "rebuild in isolated environment; not performed", "navigation_action": "regenerate from candidate; not performed"}
    plan["plan_sha256"] = digest(encode(plan))
    return plan, {"base": base, "bundle": bundle_path, "old_raw": old_raw, "bundle_raw": bundle_raw,
                  "tree": baseline_tree, "imports": imports, "candidate": candidate, "raw": result_raw}


def _write_new(path: Path, data: bytes) -> None:
    _no_links(path.parent); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data); handle.flush(); os.fsync(handle.fileno())


def _copy_verified(source: Path, target: Path, expected: str) -> None:
    data = _file(source)
    require(digest(data) == expected, "source changed before copy")
    _write_new(target, data)
    require(digest(_file(target)) == expected, "copied asset checksum mismatch")


def verify_candidate(destination: Path, plan: dict) -> dict:
    """Recheck technical receipt and every output byte; not a digital signature."""
    destination = _no_links(destination)
    receipt_path = "update_receipts/" + plan["update_id"] + ".json"
    receipt = _json(_file(destination / receipt_path, MAX_JSON))
    require(receipt.get("plan") == plan, "candidate belongs to a different plan")
    require(receipt.get("status") == "candidate_ready_pending_review", "candidate not ready")
    require(digest(_file(destination / "catalog.json")) == plan["candidate_catalog_sha256"], "candidate catalog changed")
    actual = tree_hashes(destination); actual.pop(receipt_path, None)
    require(actual == receipt["files"], "candidate tree changed or incomplete")
    library = ReferenceLibrary(destination)
    for row in library.files:
        library.file_path(row["file_id"], verify=True)
    return receipt


def stage(base: Path, bundle_path: Path, destination: Path, expected_plan_sha256: str) -> dict:
    """Create an isolated candidate. No active catalog replace or runtime switch."""
    plan, ctx = prepare(base, bundle_path)
    require(plan["plan_sha256"] == _hash(expected_plan_sha256, "plan"), "plan conflict; re-read preview")
    destination = _no_links(destination)
    for input_root in (ctx["base"], ctx["bundle"].parent):
        require(not destination.is_relative_to(input_root) and not input_root.is_relative_to(destination),
                "destination overlaps input library or inbox")
    require(destination.parent.is_dir(), "destination parent must already exist")
    if destination.exists():
        verify_candidate(destination, plan)
        return {**plan, "state": "already_staged", "runtime_switched": False}
    # mkdir is an exclusive reservation; concurrent writers cannot share it.
    destination.mkdir(mode=0o700, exist_ok=False)
    expected_files = {}
    # Failure leaves a diagnostic partial directory WITHOUT catalog.json.
    # Never automatically remove a directory that another actor might have touched.
    for relative, sha in ctx["tree"].items():
        if relative == "catalog.json" or relative.startswith("browse/") or relative.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm")):
            continue
        _copy_verified(ctx["base"] / relative, destination / relative, sha)
        expected_files[relative] = sha
    for row in ctx["candidate"]["files"]:
        relative, sha = row["asset_path"], row["sha256"]
        if relative not in expected_files:
            source, _ = ctx["imports"][relative]
            _copy_verified(source, destination / relative, sha); expected_files[relative] = sha
    ready = "update_receipts/" + plan["update_id"] + ".catalog.json"
    receipt_path = "update_receipts/" + plan["update_id"] + ".json"
    _write_new(destination / ready, ctx["raw"])
    expected_files[ready] = digest(ctx["raw"])
    require(tree_hashes(destination) == dict(sorted(expected_files.items())), "staged output changed before publication")
    # Recheck bundle and incoming bytes, not just the base's top-level catalog.
    require(_file(ctx["bundle"]) == ctx["bundle_raw"] and tree_hashes(ctx["base"]) == ctx["tree"],
            "input changed during staging; base left untouched")
    for path, sha in ctx["imports"].values():
        require(digest(_file(path)) == sha, "incoming asset changed during staging")
    receipt = {"status": "candidate_ready_pending_review", "plan": plan,
               "created_at": datetime.now(timezone.utc).isoformat(),
               "files": {**expected_files, "catalog.json": digest(ctx["raw"])},
               "rollback": "Original base was never changed; do not switch runtime to a failed candidate.",
               "clinical_approval": False}
    _write_new(destination / receipt_path, encode(receipt))
    # Atomic, no-clobber publication on supported local filesystems, last action.
    # No fallback to overwrite if the filesystem rejects hard links.
    os.link(destination / ready, destination / "catalog.json")
    return {**plan, "state": "staged_pending_review", "runtime_switched": False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "stage"))
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            require(args.destination is None and args.expected_plan_sha256 is None, "plan takes no write options")
            result = prepare(args.base, args.bundle)[0]
        else:
            require(args.destination is not None and args.expected_plan_sha256 is not None, "stage requires destination and plan SHA256")
            result = stage(args.base, args.bundle, args.destination, args.expected_plan_sha256)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except (UpdateError, OSError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"state": "failed", "error_type": type(exc).__name__, "error": str(exc),
                          "runtime_switched": False}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
