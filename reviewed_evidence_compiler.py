"""Mechanical dossier -> existing evidence_bundle compiler, with no medical work.

All reviews are unauthenticated caller declarations. Hash/shape checks bind the
declared text; they do not establish medical support, translation quality, current
applicability or human approval. This module never reads a path or calls a model.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import unicodedata


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _object_sha256(value: object) -> str:
    return text_sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"), allow_nan=False))


def segment_context_sha256(dossier: dict, segment: dict) -> str:
    """Fingerprint supplied provenance only; never create or authenticate a review."""
    source = next(x for x in dossier["sources"] if x["id"] == segment["source_id"])
    return _object_sha256({"drug": dossier["drug"], "target_identity": dossier["identity"],
                           "source": source, "segment": {key: segment.get(key) for key in
                               ("id", "source_id", "locator", "language", "selected_scope", "identity",
                                "access_level", "document_state", "source_role")}})


def statement_basis_sha256(dossier: dict, claim: dict) -> str:
    """Bind every cited pair and its source context plus displayed claim conditions."""
    segments = {x["id"]: x for x in dossier["segments"]}
    basis = []
    for entry in claim["report_statement"]["basis"]:
        segment = segments[entry["segment_id"]]
        basis.append({"selection": entry, "source_id": segment["source_id"],
                      "context_sha256": segment_context_sha256(dossier, segment),
                      "original_sha256": segment["original_sha256"],
                      "translation_sha256": segment["translation"].get("sha256")})
    return _object_sha256({"statement_sha256": claim["report_statement"]["sha256"], "basis": basis,
                           "claim_context": {key: claim.get(key) for key in
                               ("id", "section", "segment_ids", "status", "critical", "support_review",
                                "applicability", "conditions", "numeric_units", "document_state", "conflicts")}})


def _review_bindings(record: dict, bindings: dict, where: str) -> None:
    for key, value in bindings.items():
        if record["state"] == "caller_declared_reviewed":
            _require(record.get(key) == value, where + "审阅绑定过期或缺失:" + key)
        else:
            _require(record.get(key) in (None, value), where + "待审记录绑定过期:" + key)


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError("reviewed_evidence_dossier: " + message)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _hash(text: object, digest: object, where: str) -> None:
    _require(_text(text), where + "缺少完整文字")
    _require(digest == text_sha256(text), where + "文字sha256不一致")


def _review(record: object, digest: str | None, where: str, *, synthetic: bool = False) -> bool:
    _require(isinstance(record, dict), where + "缺少显式审阅记录")
    state = record.get("state")
    _require(state in ("caller_declared_reviewed", "pending", "not_performed"),
             where + "审阅state无效；机器检查不能声明人工批准")
    _require(not record.get("human_approved"), where + "不得以human_approved布尔标记放行")
    if state == "caller_declared_reviewed":
        _require(record.get("actor_type") in ("professional", "synthetic_fixture"),
                 where + "机器/未知角色不能成为专业审阅声明")
        _require(record.get("actor_type") != "synthetic_fixture" or synthetic,
                 where + "synthetic_fixture审阅仅可用于SYNTHETIC测试药名，不能作为真实药品支持声明")
        _require(_text(record.get("record_id")), where + "缺少调用方record_id")
        _require(digest is not None and record.get("reviewed_text_sha256") == digest,
                 where + "审阅记录未绑定本次文字hash")
        return True
    _require(record.get("reviewed_text_sha256") in (None, digest), where + "待审记录绑定了其他文字")
    return False


def _indexed(values: object, label: str) -> dict:
    _require(isinstance(values, list), label + "必须为对象数组")
    result = {}
    for item in values:
        _require(isinstance(item, dict) and _text(item.get("id")), label + "缺少id")
        _require(item["id"] not in result, label + "重复id:" + item["id"])
        result[item["id"]] = item
    return result


def _salt_identity(owner: dict) -> object:
    identity = owner.get("identity", {})
    _require(isinstance(identity, dict), "identity必须为对象")
    def known(value):
        if value is None:
            return None
        _require(isinstance(value, str), "identity盐型必须为字符串或明确空值")
        label = unicodedata.normalize("NFKC", value).strip().casefold()
        if label in ("", "unknown", "unconfirmed", "not_checked", "not_provided", "none", "n/a", "未知", "未确认", "待核"):
            return None
        # Compare only explicitly declared, exact salt labels. Do not infer a
        # salt from a drug name, formula, hydrate, clathrate or mixed salt.
        # Raw identity remains part of the review fingerprint and output.
        if label in ("sodium", "sodium salt", "钠盐", "钠", "鈉鹽", "鈉"):
            return "sodium"
        if label in ("potassium", "potassium salt", "钾盐", "钾", "鉀鹽", "鉀"):
            return "potassium"
        return value
    salt, salt_form = known(identity.get("salt")), known(identity.get("salt_form"))
    _require(salt is None or salt_form is None or salt == salt_form,
             "identity.salt与salt_form冲突；clathrate等form应独立登记")
    return salt if salt is not None else salt_form


def _identity_unknown(owner: dict) -> bool:
    identity = owner.get("identity", {})
    if not identity or identity.get("identity_status") in ("unknown", "unconfirmed", "not_checked", "未确认", "未知") or _salt_identity(owner) is None:
        return True
    for key in ("ingredient", "active_ingredient", "active_moiety", "compound", "inn"):
        if key in identity and (identity[key] is None or isinstance(identity[key], str) and
                                identity[key].strip().casefold() in ("", "unknown", "unconfirmed", "not_checked", "not_provided", "未知", "未确认", "待核")):
            return True
    return False


def _compound_conflict(target: dict, owner: dict) -> bool:
    identity = owner.get("identity", {})
    for key in ("ingredient", "active_ingredient", "active_moiety", "compound", "inn"):
        if key in target and key in identity and target[key] is not None and identity[key] is not None:
            left, right = target[key], identity[key]
            if isinstance(left, str) and isinstance(right, str):
                left, right = left.strip().casefold(), right.strip().casefold()
            if left != right:
                return True
    return False


def compile_reviewed_dossier(drug_name: str, dossier: dict) -> dict:
    """Copy pre-existing statements to the original assembler's input contract.

    Candidate/unknown/untranslated records remain gaps. A claimed supported or
    inferred statement with inconsistent declarations is rejected, not repaired.
    This validates only the declarations, and preserves the entire original ledger.
    """
    _require(isinstance(dossier, dict), "输入必须为对象")
    json.dumps(dossier, ensure_ascii=False, allow_nan=False)
    allowed = {"schema_version", "kind", "title", "drug", "as_of", "identity", "coverage",
               "sources", "segments", "claims", "local_context", "machine_checks", "notes"}
    _require(not (set(dossier) - allowed), "未知顶层字段:" + ",".join(sorted(set(dossier) - allowed)))
    _require(type(dossier.get("schema_version")) is int and dossier["schema_version"] == 1,
             "schema_version必须为1")
    _require(dossier.get("kind") == "reviewed_evidence_dossier", "kind必须为reviewed_evidence_dossier；raw payload不能换名晋级")
    _require(dossier.get("drug") == drug_name, "drug必须与本次药名一致，盐型不自动合并")
    for key in ("title", "drug", "as_of"):
        _require(_text(dossier.get(key)), "缺少非空字段:" + key)
    for key in ("identity", "coverage"):
        _require(isinstance(dossier.get(key), dict), "缺少对象:" + key)
    target_salt = _salt_identity(dossier)
    sources = _indexed(dossier.get("sources"), "sources")
    segments = _indexed(dossier.get("segments"), "segments")
    claims = _indexed(dossier.get("claims"), "claims")

    def check_review(record, digest, where):
        return _review(record, digest, where, synthetic=drug_name == "SYNTHETIC")

    checked_segments = {}
    different_salt_segments = set()
    unknown_identity_segments = set()
    compound_conflict_segments = set()
    segment_contexts = {}
    limited_document_states = {"metadata_only", "abstract_only", "extracted_text_snippet"}
    used_sources = set()
    for sid, segment in segments.items():
        source_id = segment.get("source_id")
        _require(source_id in sources, "孤立segment/未知来源:" + sid)
        used_sources.add(source_id)
        _require(_text(segment.get("locator")), "segment缺少原文定位:" + sid)
        _require(_text(segment.get("language")), "segment缺少原文language:" + sid)
        _require(segment.get("selected_scope") in ("selected_passage", "full_document"),
                 "segment必须声明完整选段/全文范围:" + sid)
        _hash(segment.get("original_text"), segment.get("original_sha256"), sid + "/original")
        original_reviewed = check_review(segment.get("original_review"), segment["original_sha256"], sid + "/original")
        source = sources[source_id]
        if source.get("source_role") == "different_salt_comparator" or segment.get("source_role") == "different_salt_comparator":
            different_salt_segments.add(sid)
        if _identity_unknown(dossier) or _identity_unknown(source) or ("identity" in segment and _identity_unknown(segment)):
            unknown_identity_segments.add(sid)
        if _compound_conflict(dossier["identity"], source) or _compound_conflict(dossier["identity"], segment):
            compound_conflict_segments.add(sid)
        for owner in (sources[source_id], segment):
            salt = _salt_identity(owner)
            if target_salt is not None and salt is not None and salt != target_salt:
                _require(sources[source_id].get("source_role") == "different_salt_comparator",
                         "来源/选段盐型与目标冲突，未明确不同盐型对照角色:" + sid)
                different_salt_segments.add(sid)
        _require(not (segment["selected_scope"] == "full_document" and
                     (source.get("access_level") in ("abstract", "metadata") or
                      source.get("document_state") in limited_document_states or
                      segment.get("document_state") in limited_document_states or
                      segment.get("access_level") in ("abstract", "metadata"))),
                 "full_document范围与来源/选段摘要、元数据或片段层级冲突:" + sid)
        context_digest = segment_context_sha256(dossier, segment)
        segment_contexts[sid] = context_digest
        _review_bindings(segment["original_review"], {"reviewed_original_sha256": segment["original_sha256"],
                                                     "reviewed_context_sha256": context_digest}, sid + "/original")
        translation = segment.get("translation")
        _require(isinstance(translation, dict), "segment缺少translation状态对象:" + sid)
        _require(translation.get("status") in ("provided", "not_provided"), "translation.status无效:" + sid)
        translated = translation["status"] == "provided"
        if translated:
            _require(translation.get("scope") == "complete_selected_segment",
                     "译文必须声明完整所选段，不以摘要替代:" + sid)
            _hash(translation.get("text"), translation.get("sha256"), sid + "/translation")
            translated_reviewed = check_review(translation.get("review"), translation["sha256"], sid + "/translation")
            _review_bindings(translation["review"], {"reviewed_original_sha256": segment["original_sha256"],
                                                    "reviewed_translation_sha256": translation["sha256"],
                                                    "reviewed_context_sha256": context_digest}, sid + "/translation")
        else:
            _require(translation.get("text") is None and translation.get("sha256") is None,
                     "未中译状态不能隐藏已有译文:" + sid)
            translated_reviewed = check_review(translation.get("review"), None, sid + "/translation")
        checked_segments[sid] = (original_reviewed, translated, translated_reviewed)

    _require(used_sources == set(sources), "孤立来源无选段绑定:" + ",".join(sorted(set(sources) - used_sources)))
    evidence = []
    provenance = {}
    used_segments = set()
    gap_reasons = {}
    for cid, claim in claims.items():
        _require(not cid.startswith("ASSEMBLY:"), "claim_id使用组装保留前缀:" + cid)
        refs = claim.get("segment_ids")
        _require(isinstance(refs, list) and bool(refs) and all(_text(x) for x in refs) and len(set(refs)) == len(refs),
                 "claim缺少唯一segment_ids:" + cid)
        _require(all(x in segments for x in refs), "孤立claim/未知segment:" + cid)
        used_segments.update(refs)
        section = claim.get("section")
        _require(type(section) is int and 1 <= section <= 14, "claim必须显式section(1..14):" + cid)
        _require(type(claim.get("critical")) is bool, "claim缺少critical:" + cid)
        state = claim.get("status")
        _require(state in ("source_supported", "inference", "candidate", "evidence_gap", "unknown"), "claim状态无效:" + cid)
        _require(state not in ("source_supported", "inference") or not claim.get("conflicts"),
                 "未关闭冲突不得声明支持/推断:" + cid)
        _require(claim.get("support_review") in ("content_checked", "not_checked"), "support_review无效:" + cid)
        _require(claim.get("applicability") in ("direct", "indirect", "unknown"), "applicability无效:" + cid)
        different_salt = [sid for sid in refs if sid in different_salt_segments]
        _require(not different_salt or (state != "source_supported" and claim["applicability"] != "direct"),
                 "不同盐型对照不得成为目标同盐source_supported/direct:" + cid)
        unknown_identity = [sid for sid in refs if sid in unknown_identity_segments]
        compound_conflict = [sid for sid in refs if sid in compound_conflict_segments]
        _require(not (unknown_identity or compound_conflict) or (state != "source_supported" and claim["applicability"] != "direct"),
                 "目标/来源身份未明或成分冲突不得声明source_supported/direct:" + cid)
        statement = claim.get("report_statement")
        _require(isinstance(statement, dict), "缺少显式report_statement:" + cid)
        _hash(statement.get("text"), statement.get("sha256"), cid + "/statement")
        statement_reviewed = check_review(statement.get("review"), statement["sha256"], cid + "/statement")
        review_records = claim.get("review_records")
        _require(isinstance(review_records, dict), "claim缺少支持/适用性记录:" + cid)
        support_reviewed = check_review(review_records.get("support"), statement["sha256"], cid + "/support")
        applicability_reviewed = check_review(review_records.get("applicability"), statement["sha256"], cid + "/applicability")
        _require((claim["support_review"] == "content_checked") == support_reviewed,
                 "支持性状态与审阅记录矛盾:" + cid)
        _require(claim["applicability"] == "unknown" or applicability_reviewed or state in ("candidate", "evidence_gap", "unknown"),
                 "适用性状态与审阅记录矛盾:" + cid)
        basis = statement.get("basis")
        _require(isinstance(basis, list) and len(basis) == len(refs), "陈述必须显式引用每一段原文/译文:" + cid)
        basis_ids = [x.get("segment_id") if isinstance(x, dict) else None for x in basis]
        _require(len(set(basis_ids)) == len(basis_ids) and set(basis_ids) == set(refs), "陈述basis与segment_ids不一致:" + cid)
        entries = []
        unreviewed = []
        original_unreviewed = []
        untranslated = []
        acquisition_by_source = {}
        acquisition_signatures = set()
        selected_limits = []
        for item in basis:
            seg_id = item["segment_id"]
            segment = segments[seg_id]
            original_reviewed, translated, translated_reviewed = checked_segments[seg_id]
            kind = item.get("text_kind")
            _require(kind in ("original", "translation"), "basis.text_kind必须显式original/translation:" + cid)
            if kind == "translation":
                _require(translated, "引用了不存在的译文:" + cid + "/" + seg_id)
                digest = segment["translation"]["sha256"]
                selected_reviewed = translated_reviewed
            else:
                digest = segment["original_sha256"]
                selected_reviewed = original_reviewed
            _require(item.get("text_sha256") == digest, "basis引用文字hash错误:" + cid + "/" + seg_id)
            if not selected_reviewed:
                unreviewed.append(seg_id)
            if not original_reviewed:
                original_unreviewed.append(seg_id)
            if not segment["language"].lower().startswith("zh") and (kind != "translation" or not translated):
                untranslated.append(seg_id)
            entries.append({"segment_id": seg_id, "source_id": segment["source_id"], "locator": segment["locator"],
                            "source_context_sha256": segment_contexts[seg_id],
                            "original_sha256": segment["original_sha256"],
                            "translation_sha256": segment["translation"].get("sha256"),
                            "selected_text_kind": kind, "selected_text_sha256": digest,
                            "selected_review_record": deepcopy(segment["translation"]["review"] if kind == "translation" else segment["original_review"])})
            source = sources[segment["source_id"]]
            document_limits = []
            for owner in (source, segment):
                document_state = owner.get("document_state")
                if document_state in limited_document_states:
                    document_limits.append(document_state)
                if owner.get("access_level") in ("metadata", "abstract"):
                    document_limits.append("metadata_only" if owner["access_level"] == "metadata" else "abstract_only")
            if claim.get("document_state") in limited_document_states:
                document_limits.append(claim["document_state"])
            effective_limit = next((x for x in ("metadata_only", "abstract_only", "extracted_text_snippet") if x in document_limits), None)
            selected_limits.append(effective_limit)
            selection = {"segment_id": seg_id, "locator": segment["locator"], "selected_scope": segment["selected_scope"],
                         "access_level": segment.get("access_level"), "document_state": segment.get("document_state"),
                         "effective_document_state": effective_limit}
            acquisition_by_source.setdefault(segment["source_id"], {
                "access_level": source.get("access_level"), "document_state": source.get("document_state"),
                "selected_segments": []})["selected_segments"].append(selection)
            acquisition_signatures.add(_object_sha256({"source_access_level": source.get("access_level"),
                "source_document_state": source.get("document_state"), "segment_access_level": segment.get("access_level"),
                "segment_document_state": segment.get("document_state"), "selected_scope": segment["selected_scope"],
                "effective_document_state": effective_limit}))
        basis_digest = statement_basis_sha256(dossier, claim)
        for name, record in (("statement", statement["review"]), ("support", review_records["support"]),
                             ("applicability", review_records["applicability"])):
            _review_bindings(record, {"reviewed_basis_sha256": basis_digest}, cid + "/" + name)
        reasons = []
        if state in ("candidate", "unknown", "evidence_gap"):
            reasons.append("输入状态:" + state)
        if untranslated:
            reasons.append("中文正文引用的外文选段尚未完整中译:" + ",".join(untranslated))
        if unreviewed or original_unreviewed or not statement_reviewed:
            reasons.append("所引文字/正文审阅未关闭")
        if claim["applicability"] != "unknown" and not applicability_reviewed:
            reasons.append("调用方候选适用性预评估尚待审阅")
        if different_salt:
            reasons.append("明确不同盐型对照；不作为目标同盐制剂直接支持:" + ",".join(different_salt))
        if unknown_identity:
            reasons.append("目标/来源盐型或产品身份未明，不能作为目标直接支持:" + ",".join(unknown_identity))
        if compound_conflict:
            reasons.append("来源与目标成分身份冲突，保留候选比较缺口:" + ",".join(compound_conflict))
        if state in ("source_supported", "inference"):
            _require(not claim.get("conflicts"), "未关闭冲突不得声明支持/推断:" + cid)
            _require(support_reviewed and statement_reviewed and not unreviewed and not original_unreviewed and not untranslated,
                     "支持/推断声明与文字、译审或支持记录矛盾:" + cid)
            if state == "source_supported":
                _require(claim["applicability"] == "direct", "source_supported适用性非direct:" + cid)
        source_ids = list(dict.fromkeys(segments[x]["source_id"] for x in refs))
        locators = {source_id: "\n".join(segments[x]["locator"] for x in refs if segments[x]["source_id"] == source_id)
                    for source_id in source_ids}
        compiled = {"id": cid, "section": section, "text": statement["text"],
                    "status": state if state in ("source_supported", "inference") else "evidence_gap",
                    "source_ids": source_ids, "locators": locators, "critical": claim["critical"],
                    "support_review": claim["support_review"], "applicability": claim["applicability"],
                    "original_text": "\n\n".join(segments[x]["original_text"] for x in refs),
                    "dossier_provenance": entries, "report_statement_sha256": statement["sha256"],
                    "dossier_acquisition": {"scope": "homogeneous" if len(acquisition_signatures) == 1 else "mixed",
                                            "by_source": acquisition_by_source},
                    "reviewed_basis_sha256": basis_digest,
                    "caller_review_records": deepcopy(review_records), "statement_review_record": deepcopy(statement["review"])}
        for key in ("conditions", "numeric_units", "document_state", "conflicts", "notes"):
            if key in claim:
                compiled[key] = deepcopy(claim[key])
        if len(acquisition_signatures) == 1 and selected_limits[0] is not None:
            # A global state is truthful only for homogeneous declarations.
            # Mixed states stay attached to their source/segment; the bridge
            # checks supported/inferred projections through the original gate.
            compiled["document_state"] = selected_limits[0]
        if reasons:
            compiled["dossier_gap_reasons"] = reasons
            gap_reasons[cid] = reasons
        evidence.append(compiled)
        provenance[cid] = entries
    _require(used_segments == set(segments), "孤立选段未归入任何claim:" + ",".join(sorted(set(segments) - used_segments)))
    bundle = {key: deepcopy(dossier[key]) for key in ("title", "drug", "as_of", "identity", "coverage", "sources")}
    bundle.update(schema_version=1, evidence=evidence)
    if "local_context" in dossier:
        bundle["local_context"] = deepcopy(dossier["local_context"])
    review = {"state": "caller_declarations_not_authenticated", "automatic_translation": False,
              "scope": "完整所选段；不由选段推定原文件全文", "medical_approval": False,
              "statements": {cid: deepcopy(claim["report_statement"]["review"]) for cid, claim in claims.items()}}
    return {"evidence_bundle": bundle, "evidence_translation_review": review,
            "dossier": deepcopy(dossier), "audit": {"schema_version": 1, "kind": "mechanical_dossier_compilation",
                "caller_declarations_authenticated": False, "medical_approval": False,
                "automatic_translation": False, "statement_provenance": provenance, "gap_reasons": gap_reasons,
                "statement_acquisition": {item["id"]: deepcopy(item["dossier_acquisition"]) for item in evidence},
                "limitations": ["哈希仅绑定已提供文字，不证明原文支持、医学语义、中译准确性、现行性或项目适用性。",
                                "所有审阅记录均为调用方未认证声明；程序不产生、认证或代签人类批准。"]}}
