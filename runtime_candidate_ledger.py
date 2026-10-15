"""Preserve this run's payload fields for review, without creating medical claims.

No network, model, source-file access, database write or review promotion.  A
snapshot hash binds JSON supplied to this call; it is not an acquired file hash.
The existing translation module remains the only language/mechanical checker.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
import zipfile

import translation_quality as tq

SCHEMA = "matrix-runtime-candidate-ledger/v1"


def read_generated_report_member(report_path: Path, allowed_output_root: Path, report_format: str,
                                 *, expected_sha256: str | None = None,
                                 max_bytes: int = 100 * 1024 * 1024) -> tuple[str, bytes]:
    """Read one explicitly generated output; never paths declared in raw JSON."""
    extension = {"docx": "docx", "markdown": "md", "zip": "zip", "pdf": "pdf"}.get(report_format)
    _require(extension is not None, "unknown generated report format")
    output = Path(report_path).resolve()
    _require(output.is_relative_to(Path(allowed_output_root).resolve()) and output.is_file()
             and output.suffix.lower() == "." + extension, "generated report outside allowed output/type")
    _require(output.stat().st_size <= max_bytes, "generated report exceeds download size limit")
    body = output.read_bytes()
    _require(bool(body) and len(body) <= max_bytes, "empty/oversized generated report")
    if expected_sha256 is not None:
        _require(hashlib.sha256(body).hexdigest() == expected_sha256, "generated report SHA drift")
    return "report." + extension, body


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError("runtime_candidate_ledger: " + detail)


def _fields(raw: dict, parsed: dict) -> dict:
    """Use the existing language rules, retaining Chinese and metadata as well."""
    result = {}

    def walk(node, root, path=(), hint="", metadata=False, ancestors=()):
        if isinstance(node, dict):
            hint_value = node.get("source_language", node.get("language", node.get("lang", hint)))
            local_hint = hint_value if isinstance(hint_value, str) else hint
            for key in sorted(node):
                walk(node[key], root, path + (key,), local_hint,
                     metadata or tq._metadata_key(key), ancestors + (node,))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, root, path + (index,), hint, metadata, ancestors)
        elif isinstance(node, str):
            pointer = tq._pointer((root,) + path)
            reason = tq._skip_reason(node, metadata)
            language = None if reason else tq._language(node, hint, str(path[0]) if path else root)
            result[pointer] = {"original": node, "source": str(path[0]) if path else root,
                               "root": root, "path_parts": path, "language": language,
                               "skip_reason": None if language else reason or "no_foreign_prose_detected",
                               "ancestors": ancestors}

    # Reference-library bibliography is intentionally excluded by the original
    # translation entry point. Keep its complete snapshot separately below.
    walk({k: v for k, v in raw.items() if k != "reference_library"}, "raw_data")
    walk(parsed, "parsed_data")
    return result


def _url(ancestors: tuple) -> tuple[str | None, str | None]:
    for owner in reversed(ancestors):
        for key in ("url", "source_url", "label_url", "epar_url", "psg_url", "review_url", "detail_url"):
            value = owner.get(key)
            if not isinstance(value, str) or any(ord(c) <= 32 for c in value):
                continue
            try:
                parsed = urlsplit(value)
                if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and not parsed.password:
                    return value, key
            except ValueError:
                pass
    return None, None


def _validate_audit(audit: dict, originals: dict) -> dict:
    _require(isinstance(audit, dict) and audit.get("schema_version") == "1.0", "missing/unsupported translation audit")
    _require(audit.get("professional_review_status") in {"pending", "not_assessed"}, "audit cannot grant professional approval")
    _require(isinstance(audit.get("fields"), list) and isinstance(audit.get("segments"), list)
             and isinstance(audit.get("skipped_fields"), list), "audit fields/segments/skipped_fields must be arrays")
    indexed, segments, skipped = {}, {}, {}
    for segment in audit["segments"]:
        _require(isinstance(segment, dict) and isinstance(segment.get("id"), str), "invalid audit segment")
        _require(segment["id"] not in segments, "duplicate audit segment")
        segments[segment["id"]] = segment
    for record in audit["skipped_fields"]:
        _require(isinstance(record, dict) and isinstance(record.get("path"), str), "invalid audit skipped field")
        pointer = record["path"]
        _require(pointer not in skipped and pointer in originals, "duplicate/unknown skipped pointer")
        expected = originals[pointer]
        _require(expected["language"] is None and record.get("reason") == expected["skip_reason"]
                 and record.get("source") == expected["source"], "skipped field classification mismatch")
        skipped[pointer] = record
    used_segments = set()
    checked_segments = 0
    checked_fields = 0
    checked_characters = 0
    for field in audit["fields"]:
        _require(isinstance(field, dict) and isinstance(field.get("path"), str), "invalid audit field")
        pointer = field["path"]
        _require(pointer not in indexed and pointer in originals and pointer not in skipped, "duplicate/unknown audit pointer")
        expected = originals[pointer]
        _require(expected["language"] is not None and field.get("original") == expected["original"]
                 and field.get("source") == expected["source"] and field.get("source_language") == expected["language"],
                 "audit original/source/language mismatch")
        ids = field.get("segment_ids")
        _require(isinstance(ids, list) and ids and len(ids) == len(set(ids))
                 and all(isinstance(sid, str) and sid in segments and sid not in used_segments for sid in ids),
                 "missing/duplicate audit segment references")
        parts = [segments[sid] for sid in ids]
        for index, part in enumerate(parts):
            _require(part.get("path") == pointer and part.get("index") == index
                     and part.get("source") == expected["source"] and part.get("source_language") == expected["language"]
                     and isinstance(part.get("original"), str), "audit segment context mismatch")
            _require(part.get("status") in {"machine_checked", "unverified"} and isinstance(part.get("issues"), list),
                     "invalid audit segment status")
            _require(part.get("translation") is None or isinstance(part.get("translation"), str), "invalid candidate translation")
            if part["status"] == "machine_checked":
                _require(not part["issues"] and not tq._validate_translation(part["original"], part.get("translation"), expected["language"]),
                         "audit claims machine success for invalid/incomplete translation")
                checked_segments += 1
                checked_characters += len(part["original"])
        _require("".join(part["original"] for part in parts) == expected["original"], "audit omitted/reordered original text")
        all_checked = all(part["status"] == "machine_checked" for part in parts)
        _require(field.get("status") == ("machine_checked" if all_checked else "unverified"), "audit field status mismatch")
        _require(all(part.get("applied_to_payload") is all_checked for part in parts), "audit application status mismatch")
        if all_checked:
            import re
            complete = "".join(re.match(r"\s*", part["original"]).group() + part["translation"].strip()
                               + re.search(r"\s*$", part["original"]).group() for part in parts)
            _require(field.get("translation") == complete and not field.get("issues"), "audit complete translation mismatch")
            checked_fields += 1
        else:
            _require(field.get("translation") is None and field.get("original_retained") is True,
                     "unverified field must retain original without applied translation")
            _require(field.get("issues") == sorted({issue for part in parts for issue in part["issues"]}),
                     "audit field issues mismatch")
        used_segments.update(ids)
        indexed[pointer] = field
    _require(set(indexed) | set(skipped) == set(originals) and used_segments == set(segments),
             "audit omitted fields or has unbound segments")
    coverage = audit.get("coverage")
    _require(isinstance(coverage, dict), "audit missing coverage")
    counts = {"candidate_fields": len(indexed), "machine_checked_fields": checked_fields,
              "unverified_fields": len(indexed) - checked_fields, "segments": len(segments),
              "machine_checked_segments": checked_segments, "unverified_segments": len(segments) - checked_segments,
              "source_characters": sum(len(s["original"]) for s in segments.values()),
              "machine_checked_source_characters": checked_characters, "skipped_string_fields": len(skipped),
              "machine_checked_segment_percent": round(100 * checked_segments / len(segments), 2) if segments else None,
              "applied_field_percent": round(100 * checked_fields / len(indexed), 2) if indexed else None}
    _require(all(coverage.get(key) == value for key, value in counts.items()), "audit coverage counts mismatch")
    state = "not_required" if not indexed else "machine_checked_pending_review" if checked_fields == len(indexed) else "unverified"
    _require(audit.get("status") == state and audit.get("professional_review_required") is bool(indexed), "audit summary mismatch")
    expected_issues = [{"segment_id": s["id"], "path": s["path"], "code": code}
                       for s in audit["segments"] for code in s["issues"]]
    _require(audit.get("issues") == expected_issues, "audit issue ledger mismatch")
    return indexed


def build_runtime_candidate_ledger(drug_name: str, raw_data: dict, parsed_data: dict, translation_audit: dict) -> dict:
    """Build an unapproved review starting point; never a reviewed dossier."""
    _require(isinstance(drug_name, str) and bool(drug_name.strip()), "missing drug name")
    _require(isinstance(raw_data, dict) and isinstance(parsed_data, dict), "raw/parsed inputs must be objects")
    # Canonical JSON is also the boundary against NaN, non-JSON objects and keys.
    for value in (raw_data, parsed_data, translation_audit):
        _json(value)
    originals = _fields(raw_data, parsed_data)
    audit_fields = _validate_audit(translation_audit, originals)
    audit_segments = {s["id"]: s for s in translation_audit["segments"]}
    sources = {}
    for key in sorted(raw_data):
        payload = raw_data[key]
        if key == "reference_library":
            continue
        sources[key] = {"source_key": key, "payload_snapshot_sha256": _sha(_json(payload)),
                        "declared_status": payload.get("status") if isinstance(payload, dict) else None,
                        "coverage": deepcopy(payload.get("coverage")) if isinstance(payload, dict) else None,
                        "identity_status": "unconfirmed", "file_sha256": None,
                        "source_file_read": False, "professional_review": "pending", "human_approved": False}
    units = []
    for pointer, original in originals.items():
        text = original["original"]
        audit_field = audit_fields.get(pointer)
        applied = audit_field is not None and audit_field["status"] == "machine_checked"
        source = sources.get(original["source"]) if original["root"] == "raw_data" else None
        url, url_key = _url(original["ancestors"])
        role = "metadata_or_unselected_text" if original["skip_reason"] in {"metadata", "empty", "url_or_identifier", "file_path", "code_or_identifier"} else "payload_text_candidate"
        if source and source["declared_status"] in {"error", "not_found", "not_searched", "blocked"}:
            role = "retrieval_observation_not_supporting_text"
        units.append({"id": "runtime_" + _sha(pointer + "\0" + text)[:24], "json_pointer": pointer,
                      "payload_root": original["root"], "source_key": original["source"], "role": role,
                      "source_association": "same_raw_source_payload" if source else "unconfirmed_parsed_payload_origin",
                      "source_payload_sha256": source["payload_snapshot_sha256"] if source else None,
                      "declared_url": url, "declared_url_key": url_key, "url_relation": "caller_payload_ancestor_not_verified" if url else "unknown",
                      "original_text": text, "original_sha256": _sha(text), "original_language": original["language"] or "not_determined",
                      "scope": "complete_supplied_payload_field_not_original_document", "document_state": "runtime_payload_field",
                      "translation": {"status": "machine_checked" if applied else "not_provided",
                                      "text": audit_field["translation"] if applied else None,
                                      "sha256": _sha(audit_field["translation"]) if applied else None,
                                      "scope": "complete_supplied_payload_field" if applied else None,
                                      "review_status": "pending", "human_approved": False},
                      "translation_attempts": [deepcopy(audit_segments[sid]) for sid in audit_field["segment_ids"]] if audit_field else [],
                      "translation_selection": "selected_by_existing_audit" if audit_field else original["skip_reason"],
                      "issues": deepcopy(audit_field.get("issues", [])) if audit_field else [],
                      "status": "candidate", "support_review": "not_checked", "applicability": "unknown",
                      "original_review": "pending", "human_approved": False})
    return {"schema_version": SCHEMA, "kind": "runtime_candidate_ledger", "drug": drug_name,
            "status": "candidate_pending_review", "medical_approval": False, "human_approved": False,
            "input_snapshots": {"raw_data_sha256": _sha(_json(raw_data)), "parsed_data_sha256": _sha(_json(parsed_data)),
                                "translation_audit_sha256": _sha(_json(translation_audit))},
            "sources": list(sources.values()), "units": units,
            "local_reference_snapshot": deepcopy(raw_data.get("reference_library")),
            "coverage": {"complete_supplied_string_fields": len(units), "foreign_fields_selected_by_audit": len(audit_fields),
                         "machine_checked_candidate_translations": sum(u["translation"]["status"] == "machine_checked" for u in units),
                         "clinical_claims_created": 0, "original_document_completeness": "not_assessed"},
            "limitations": ["这是本次JSON文字字段的待审整理起点，不是已审阅证据台账、原文件全文或十四章医学报告。",
                            "来源payload快照SHA绑定本次输入，不代表HTTP原响应、原件文件或原文真实性核验。",
                            "解析字段与原始来源关系未经自动核实；URL仅转存已有祖先字段，不证明选段出自该网页。",
                            "翻译状态只沿用原分段机器检查；未配置/失败/部分译文保留原文与完整候选尝试。",
                            "本包不产生章节、医学陈述、专业支持、项目适用性、人类批准或线上查全认定。"]}


def format_runtime_candidate_markdown(ledger: dict) -> str:
    def quote(value):
        return "\n".join("> " + line for line in str(value).split("\n"))
    lines = ["# 本次检索文字与候选中译待审台账", "", "药名：" + ledger["drug"], ""]
    lines += ["- " + limitation for limitation in ledger["limitations"]]
    for unit in ledger["units"]:
        lines += ["", "## " + unit["id"], "", "JSON定位：" + unit["json_pointer"],
                  "记录类别：" + unit["role"], "范围：本次完整JSON字段，非原文件全文。",
                  "原文SHA256：" + unit["original_sha256"], "", "原文：", quote(unit["original_text"]), "",
                  "完整候选中译（专业审阅待完成）：",
                  quote(unit["translation"]["text"] if unit["translation"]["text"] is not None else "【本字段无完整机器检查通过译文；原文及全部候选尝试保留】")]
        for attempt in unit["translation_attempts"]:
            if attempt.get("status") != "machine_checked" and attempt.get("translation") is not None:
                lines += ["", "未通过机器检查的候选尝试：", quote(attempt["translation"]),
                          "问题：" + ", ".join(attempt.get("issues", []))]
    return "\n".join(lines) + "\n"


def runtime_candidate_members(drug_name: str, raw_data: dict, parsed_data: dict, audit: dict, ledger: dict,
                              *, generated_report: tuple[str, bytes] | None = None,
                              source_documents: dict[str, bytes] | None = None) -> dict[str, bytes]:
    """Fixed ZIP members from already supplied objects; no input paths are read."""
    expected = build_runtime_candidate_ledger(drug_name, raw_data, parsed_data, audit)
    _require(ledger == expected, "candidate ledger/input/audit snapshot drift")
    data = {"raw_data.json": raw_data, "parsed_data.json": parsed_data, "translation_audit.json": audit,
            "runtime_candidate_ledger.json": ledger}
    members = {name: (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8") for name, value in data.items()}
    members["runtime_candidate_bilingual.md"] = format_runtime_candidate_markdown(ledger).encode("utf-8")
    if generated_report is not None:
        _require(isinstance(generated_report, tuple) and len(generated_report) == 2,
                 "generated report must be an explicit fixed-name/bytes pair")
        name, body = generated_report
        _require(name in {"report.docx", "report.md", "report.zip", "report.pdf"}
                 and isinstance(body, bytes) and bool(body), "unknown/empty generated report member")
        members[name] = body
    if source_documents is not None:
        _require(isinstance(source_documents, dict), "source documents require explicit byte members")
        for name, body in source_documents.items():
            _require(isinstance(name, str) and isinstance(body, bytes) and bool(body), "invalid source member")
            _require(name == "runtime_source_documents.json" or
                     (((name.startswith("source_documents/") and name.endswith(".pdf")) or
                       (name.startswith("source_extractions/") and name.endswith(".json") and name.count("/") == 1))
                      and ".." not in name and "\\" not in name and ":" not in name), "unsafe source member")
            _require(name not in members, "source member collides with report/audit")
            members[name] = body
    manifest = {"kind": "runtime_candidate_package_manifest", "drug": drug_name,
                "medical_approval": False, "human_approved": False,
                "generated_report_included": generated_report is not None,
                "members": [{"path": name, "sha256": hashlib.sha256(value).hexdigest()} for name, value in members.items()]}
    members["runtime_candidate_manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return members


def export_runtime_candidate_package(output_dir: Path, drug_name: str, raw_data: dict, parsed_data: dict, audit: dict, ledger: dict,
                                     *, generated_report: tuple[str, bytes] | None = None) -> dict:
    members = runtime_candidate_members(drug_name, raw_data, parsed_data, audit, ledger, generated_report=generated_report)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    for name, body in members.items():
        (output_dir / name).write_bytes(body)
    zip_path = output_dir / "runtime_candidates.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return {"zip_path": str(zip_path), "ledger_path": str(output_dir / "runtime_candidate_ledger.json")}
