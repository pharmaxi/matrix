#!/usr/bin/env python3
"""Mechanically assemble an existing evidence bundle into a REPORT-SPEC draft.

No retrieval, translation, model call, medical synthesis or applicability decision.
The host supplies evidence text, review states and explicit section numbers.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

_spec = importlib.util.spec_from_file_location(
    "assembly_toolkit", Path(__file__).with_name("toolkit.py"))
toolkit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(toolkit)

# REPORT-SPEC is authoritative; a regression checks these numbered titles against it.
SECTION_TITLES = (
    "执行摘要与立项判断", "调研范围与方法", "药物与制剂身份", "全球监管与原研资料",
    "药理与生物药剂学", "人体PK/ADME", "食物、给药方式、DDI与特殊人群",
    "BE/临床药理开发证据", "生物分析可行性", "临床实施与安全性", "开发建议与情景分析",
    "项目管理、证据缺口与风险优先级", "分类文献综述与证据冲突", "参考文献与附件",
)
RESERVED = "ASSEMBLY:"
LIMITED_DOCUMENT_STATES = {"metadata_only", "abstract_only", "extracted_text_snippet"}
STATUS_LABELS = {
    "not_searched": "未检索", "not_queried": "未查询", "not_requested": "未请求",
    "searched_hits": "已检索有结果", "searched_no_hits": "本次检索无命中",
    "success": "本次步骤已完成", "partial": "部分取得", "access_failed": "访问失败",
    "error": "执行失败", "blocked": "访问受阻", "not_found": "本次未检出",
    "stale_index": "索引已过期", "not_indexed": "未建立索引",
    "fulltext": "全文", "webpage": "网页", "metadata": "元数据", "abstract": "摘要",
    "metadata_only": "仅元数据", "abstract_only": "仅摘要",
    "extracted_text_snippet": "已提取文字片段", "extracted_text": "已提取文字",
}


def metadata_value(value: object, *, limit: int = 180) -> str:
    """Readable display only; long/structured values remain complete in JSON."""
    if value is None:
        return "未提供"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, list) and len(value) <= 3 and all(isinstance(item, str) for item in value):
        joined = "、".join(" ".join(item.split()) for item in value)
        if joined and len(joined) <= limit:
            return joined + "（" + str(len(value)) + "项）"
    if isinstance(value, (list, dict)):
        return str(len(value)) + ("项" if isinstance(value, list) else "个字段") + "（完整明细见附件）"
    result = " ".join(str(value).split())
    if not result:
        return "未提供"
    if len(result) > limit:
        return "已登记" + str(len(result)) + "字符（完整内容见附件）"
    return STATUS_LABELS.get(result, result) + ("（" + result + "）" if result in STATUS_LABELS else "")


def metadata_summary(record: dict, label: str, attachment: str, *, compact: bool = False) -> str:
    """Summarize operational metadata without changing any declared state."""
    parts = [label]
    state_key = "status" if "status" in record else "state"
    parts.append("状态：" + metadata_value(record.get(state_key)))
    if "status" in record and "state" in record:
        parts.append("检索状态：" + metadata_value(record["state"]))
    for key, title in (("document_state", "取得范围"), ("scope", "查询范围"),
                       ("catalog_version", "目录版本"), ("version", "版本"),
                       ("checked_at", "核查时间"), ("searched_at", "检索时间"), ("query", "检索式"),
                       ("snapshot_reused", "沿用已有快照"), ("new_query_performed", "本次新查询")):
        if key in record:
            parts.append(title + "：" + metadata_value(record[key]))
    context = record.get("query_context")
    if isinstance(context, dict):
        for key, title in (("drug_name", "输入药名"), ("query", "检索式"),
                           ("executed_filters", "实际筛选"), ("unsupported_filters", "未实施筛选")):
            if key in context:
                parts.append(title + "：" + metadata_value(context[key]))
    metrics = (("total_hits", "总命中"), ("retrieved", "已取记录"), ("total_candidates", "发现候选"),
               ("files", "文件数"), ("indexed", "已索引"), ("failed", "失败数"), ("skipped", "跳过数"),
               ("pages", "页数"), ("offset", "偏移"), ("limit", "本次上限"))
    coverage = record.get("coverage")
    locations = [("", record)] + ([("覆盖记录", coverage)] if isinstance(coverage, dict) else [])
    for prefix, values in locations:
        labels = [title + "：" + metadata_value(values[key]) for key, title in metrics if key in values]
        labels += [title + "：" + metadata_value(values[key]) for key, title in
                   (("truncated", "是否截断"), ("has_more", "是否还有结果"), ("search_complete", "查询是否完成")) if key in values]
        if labels:
            parts.append((prefix + "：" if prefix else "") + "，".join(labels))
    if not compact:
        for key, title in (("total_hits", "总命中"), ("retrieved", "已取记录")):
            if not any(key in values for _, values in locations):
                parts.append(title + "：未提供（不按0计）")
    for key, title in (("error_type", "错误类型"), ("error", "错误"), ("error_message", "错误说明"),
                       ("error_detail", "错误详情"), ("errors", "错误记录"), ("failure_reason", "失败原因"),
                       ("note", "说明"), ("limitations", "限制"), ("limitation", "限制"),
                       ("unsupported_filters", "未实施筛选")):
        if key in record:
            parts.append(title + "：" + metadata_value(record[key]))
    if "unclosed_items" in record:
        items = record["unclosed_items"]
        if isinstance(items, list):
            opened = sum(isinstance(item, dict) and item.get("closed") is False for item in items)
            closed = sum(isinstance(item, dict) and item.get("closed") is True for item in items)
            parts.append("事项台账：" + str(len(items)) + "项；未关闭：" + str(opened) + "项；已关闭：" +
                         str(closed) + "项；关闭状态未明：" + str(len(items) - opened - closed) +
                         "项（全部标题、原因和明细见完整附件）")
        else:
            parts.append("事项台账：格式未确认；原记录完整保留于附件")
    elif not compact:
        parts.append("未关闭事项：未登记（不按0计）")
    subtasks = record.get("subtasks")
    if isinstance(subtasks, dict):
        branches = []
        for key, value in subtasks.items():
            branch = str(key) + "=" + metadata_value(value.get("state", value.get("status"))) if isinstance(value, dict) else str(key) + "=" + metadata_value(value)
            if isinstance(value, dict):
                for field, title in (("error", "错误"), ("error_type", "错误类型"), ("error_message", "错误说明"),
                                     ("failure_reason", "失败原因"), ("note", "说明"), ("limitations", "限制")):
                    if field in value:
                        branch += "，" + title + "：" + metadata_value(value[field])
            branches.append(branch)
        parts.append("分支状态：" + "；".join(branches))
    elif subtasks is not None:
        parts.append("分支记录：" + metadata_value(subtasks))
    if not compact:
        parts.append("完整查询、所有状态/错误/限制、未关闭事项及路径/哈希等原始明细见" + attachment + "；摘要不替代全文、医学支持或查全核验")
    return "；".join(parts) + "。"


def coverage_summary(coverage: dict) -> str:
    labels = {"FDA": "美国FDA", "EMA": "欧盟EMA", "PMDA": "日本PMDA", "NMPA_CDE": "中国NMPA/CDE",
              "HealthCanada": "加拿大Health Canada", "PubMed": "PubMed"}
    return ("检索覆盖摘要（不构成医学支持，不能据此判定检索穷尽）。未列示的计数或事项状态均未提供，不按0计；"
            "完整查询、所有状态/错误/限制及未关闭事项明细见report.json的coverage记录：\n") + "\n".join(
        metadata_summary(value, labels.get(key, str(key)), "report.json的coverage完整记录", compact=True)
        if isinstance(value, dict) else str(key) + "：" + metadata_value(value) + "；完整记录见report.json。"
        for key, value in coverage.items())


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def assemble(bundle: dict) -> dict:
    """Copy declared evidence, route by section, then reuse toolkit.validate.

    candidate -> evidence_gap is the only state mapping. Contradictory supported
    evidence is rejected, never repaired by guessing or silently upgrading fields.
    """
    require(isinstance(bundle, dict), "证据包必须为对象")
    unknown = set(bundle) - {"schema_version", "title", "drug", "as_of", "identity", "coverage",
                             "sources", "evidence", "local_context"}
    require(not unknown, "证据包未知字段（不静默丢弃）:" + ",".join(sorted(unknown)))
    require(type(bundle.get("schema_version")) is int and bundle["schema_version"] == 1,
            "证据包schema_version必须为1")
    for field in ("title", "drug", "as_of"):
        require(text(bundle.get(field)), "证据包缺少非空字段:" + field)
    for field in ("identity", "coverage"):
        require(isinstance(bundle.get(field), dict), "证据包缺少对象:" + field)
    if "drug" in bundle["identity"]:
        require(bundle["identity"]["drug"] == bundle["drug"],
                "identity.drug与顶层drug冲突；别名、INN、盐型请分别明确记录，不自动合并")
    for field in ("sources", "evidence"):
        require(isinstance(bundle.get(field), list) and
                all(isinstance(x, dict) for x in bundle[field]), "证据包缺少对象数组:" + field)
    for key in toolkit.REQUIRED:
        require(isinstance(bundle["coverage"].get(key), dict), "来源状态缺失/无效:" + key)

    report = {k: deepcopy(bundle[k]) for k in ("title", "drug", "as_of", "identity", "coverage", "sources")}
    report.update(kind="draft", claims=[], sections=[{"title": title, "claim_ids": []}
                                                    for title in SECTION_TITLES])
    audit = {"schema_version": 1, "section_assignment": {}, "input_status": {},
             "generated_gap_claim_ids": []}
    report["assembly"] = audit
    sources = {}
    for source in report["sources"]:
        sid = source.get("id")
        require(text(sid) and sid not in sources, "source_id缺失或重复:" + str(sid))
        sources[sid] = source
        require(not (source.get("access_level") == "fulltext" and
                     source.get("document_state") in LIMITED_DOCUMENT_STATES),
                "目录/摘要/片段不得声明为fulltext:" + sid)

    seen = set()
    for evidence in bundle["evidence"]:
        cid = evidence.get("id")
        require(text(cid) and cid not in seen, "claim_id缺失或重复:" + str(cid))
        require(not cid.startswith(RESERVED), "claim_id使用组装层保留前缀:" + cid)
        seen.add(cid)
        section = evidence.get("section")
        require(type(section) is int and 1 <= section <= len(SECTION_TITLES),
                "证据必须显式指定section(1..14):" + cid)
        for field in ("text", "status", "support_review", "applicability"):
            require(text(evidence.get(field)), "证据缺少非空字段:" + cid + "/" + field)
        require(evidence["status"] in ("source_supported", "inference", "evidence_gap", "candidate"),
                "证据状态无效:" + cid)
        require(evidence["support_review"] in ("content_checked", "not_checked"), "支持性状态无效:" + cid)
        require(evidence["applicability"] in ("direct", "indirect", "unknown"), "适用性状态无效:" + cid)
        require(type(evidence.get("critical")) is bool, "证据缺少布尔critical:" + cid)
        refs = evidence.get("source_ids")
        require(isinstance(refs, list) and bool(refs) and all(text(sid) for sid in refs),
                "证据缺来源列表:" + cid)
        require(len(set(refs)) == len(refs), "证据重复引用来源:" + cid)
        locators = evidence.get("locators")
        require(isinstance(locators, dict), "证据缺定位对象:" + cid)
        for sid in refs:
            require(sid in sources, "未知来源:" + cid + "/" + sid)
            require(text(locators.get(sid)), "缺原文定位:" + cid + "/" + sid)
            require(not (sources[sid].get("access_level") == "fulltext" and
                         evidence.get("document_state") in LIMITED_DOCUMENT_STATES),
                    "目录/摘要/片段不得声明为fulltext:" + cid + "/" + sid)
            require(not (evidence["status"] == "source_supported" and
                         (sources[sid].get("access_level") == "metadata" or
                          sources[sid].get("document_state") == "metadata_only" or
                          evidence.get("document_state") == "metadata_only")),
                    "目录元数据不能成为直接支持主张:" + cid)
            require(not (evidence["status"] == "source_supported" and evidence["critical"] and
                         "abstract_only" in (sources[sid].get("document_state"), evidence.get("document_state"))),
                    "关键直接主张不能仅有摘要/元数据:" + cid)
            require(not (evidence["status"] == "source_supported" and evidence["critical"] and
                         "extracted_text_snippet" in (sources[sid].get("document_state"), evidence.get("document_state"))),
                    "关键直接主张不能仅有摘要/元数据/片段:" + cid)
        claim = deepcopy(evidence)
        del claim["section"]
        if claim["status"] == "candidate":
            claim["status"] = "evidence_gap"
        report["claims"].append(claim)
        report["sections"][section - 1]["claim_ids"].append(cid)
        audit["section_assignment"][cid] = section
        audit["input_status"][cid] = evidence["status"]

    def gap(suffix: str, section: int, value: str) -> None:
        cid = RESERVED + suffix
        report["claims"].append({"id": cid, "text": value, "status": "evidence_gap",
                                 "source_ids": [], "locators": {}, "support_review": "not_checked",
                                 "applicability": "unknown", "critical": False})
        report["sections"][section - 1]["claim_ids"].append(cid)
        audit["generated_gap_claim_ids"].append(cid)

    # Operational gap annotations only. No missing medical fields are filled in.
    for number, section in enumerate(report["sections"], 1):
        if not section["claim_ids"]:
            gap("empty:" + str(number), number, "本节未提供证据条目，待补充；不代表不存在相关研究。")
    gap("coverage", 2, coverage_summary(report["coverage"]))
    if "local_context" in bundle:
        local = bundle["local_context"]
        require(isinstance(local, dict), "local_context必须为matrix_context对象")
        for field in ("reference_library", "fulltext"):
            require(isinstance(local.get(field), dict) and text(local[field].get("status")),
                    "local_context缺状态对象:" + field)
            # The complete candidate/status ledger stays in the assembly JSON.
            label = "本地资料库候选" if field == "reference_library" else "本地已提取文字检索"
            gap("local:" + field, 2, metadata_summary(local[field], label, "local_context.json及report.json的assembly.local_context"))
        audit["local_context"] = deepcopy(local)
    errors, _ = toolkit.validate(report)
    require(not errors, "\n".join(errors))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Existing evidence bundle; never raw LLM prose or catalog hits")
    parser.add_argument("--out", required=True, help="New report.json path; never overwrite")
    args = parser.parse_args(argv)
    try:
        output = Path(args.out)
        if output.exists() or output.is_symlink():
            raise FileExistsError("输出已存在；请使用新运行路径")
        report = assemble(toolkit.load(args.input))
        payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            handle.write(payload)
        print("结构化草稿已组装；证据状态未提升，仍须专业复核。")
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print("未完成：" + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
