"""Opt-in application handoff to the existing evidence assembly and renderer.

Only a declared evidence bundle is accepted. Raw API payloads, model prose and
catalog hits are never converted into supported claims. No network/model calls.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import zipfile


DOSSIER_PROOF_FIELDS = {"dossier_provenance", "caller_review_records", "statement_review_record",
                        "reviewed_basis_sha256", "report_statement_sha256", "dossier_gap_reasons", "dossier_acquisition"}
ID_REASON_PREFIXES = (
    "中文正文引用的外文选段尚未完整中译:",
    "明确不同盐型对照；不作为目标同盐制剂直接支持:",
    "目标/来源盐型或产品身份未明，不能作为目标直接支持:",
    "来源与目标成分身份冲突，保留候选比较缺口:",
)


def gap_reason_types(reasons: list[str]) -> tuple[str, ...]:
    """Omit IDs only for the compiler's four known prefixes; keep unknown text."""
    return tuple(next((prefix[:-1] for prefix in ID_REASON_PREFIXES if reason.startswith(prefix)), reason)
                 for reason in reasons)


@lru_cache(maxsize=1)
def _assembly_module():
    path = Path(__file__).parent / ".agents/skills/drug-research-report/scripts/assemble_report.py"
    spec = importlib.util.spec_from_file_location("matrix_application_assembly", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bridge_status(bundle_provided: bool) -> dict:
    return {
        "state": "assembled_draft" if bundle_provided else "not_provided",
        "medical_approval": False,
        "message": ("已有受控证据已按显式章节机械交接，仍为待独立复核草稿。" if bundle_provided else
                    "未提供受控证据包；证据到十四章中文报告尚未贯通，现有选段摘要不能替代。"),
        "limitations": ["原文支持、医学语义、现行性、项目适用性与人工批准不由程序验证。",
                        "raw_data/parsed_data的翻译审计不证明受控证据正文或原文件已完整中译。"],
    }


def format_existing_evidence_bilingual(evidence_bundle: dict, review_record: dict | None) -> str:
    """Display declared pairs verbatim; never infer a translation or review pass."""
    def quote(value):
        return "\n".join("> " + line for line in str(value).split("\n"))
    lines = ["## 受控证据正文原文与现有文字对照", "",
             "仅转存输入的original_text与text；未提供原句时保留缺口，现有文字不自动认定为已核对中译。",
             "应用原始数据的机器翻译审计不覆盖此节。正文中译审阅记录：",
             quote(json.dumps(review_record, ensure_ascii=False, indent=2)), ""]
    for item in evidence_bundle["evidence"]:
        lines.extend(["### 证据 " + item["id"], "",
                      "来源与定位：", quote(json.dumps(item["locators"], ensure_ascii=False)),
                      "原文（显式original_text）：", quote(item.get("original_text", "【未提供所选原句，需补充】")),
                      "现有正文（显式text，未自动审签）：", quote(item["text"]), ""])
    return "\n".join(lines)


def _check_mixed_acquisition_with_original_gate(bundle: dict, assembly) -> None:
    """Use the original gate for each declared source/selection, never a new validator.

    The restricted views are only acquisition compatibility probes and are never
    rendered or used as medical statements. Candidates keep their per-source
    scopes without assigning another source's metadata limit to a full PDF.
    """
    sources = {source["id"]: source for source in bundle["sources"]}
    for evidence in bundle["evidence"]:
        acquisition = evidence.get("dossier_acquisition", {})
        if acquisition.get("scope") != "mixed" or evidence["status"] not in ("source_supported", "inference"):
            continue
        for sid, source_scope in acquisition["by_source"].items():
            for selection in source_scope["selected_segments"]:
                projected = deepcopy(evidence)
                projected["source_ids"] = [sid]
                projected["locators"] = {sid: selection["locator"]}
                if selection["effective_document_state"] is not None:
                    projected["document_state"] = selection["effective_document_state"]
                probe = {key: deepcopy(bundle[key]) for key in ("schema_version", "title", "drug", "as_of", "identity", "coverage")}
                probe.update(sources=[deepcopy(sources[sid])], evidence=[projected])
                try:
                    assembly.assemble(probe)
                except (ValueError, TypeError) as exc:
                    raise ValueError("逐来源/选段原获取层级gate拒绝:" + evidence["id"] + "/" + sid + "/" + selection["segment_id"] + ":" + str(exc)) from exc


def assemble_application_evidence(drug_name: str, evidence_bundle: dict | None,
                                  evidence_translation_review: dict | None = None,
                                  *, reviewed_evidence_dossier: dict | None = None) -> dict:
    """Strict opt-in; invalid declarations fail rather than silently falling back."""
    compilation = None
    if reviewed_evidence_dossier is not None:
        if evidence_bundle is not None or evidence_translation_review is not None:
            raise ValueError("reviewed_evidence_dossier与evidence_bundle/独立译审记录互斥，不能混合两个正文来源")
        from reviewed_evidence_compiler import compile_reviewed_dossier
        compilation = compile_reviewed_dossier(drug_name, reviewed_evidence_dossier)
        evidence_bundle = compilation["evidence_bundle"]
        evidence_translation_review = compilation["evidence_translation_review"]
    status = bridge_status(evidence_bundle is not None)
    if evidence_bundle is None:
        if evidence_translation_review is not None:
            raise ValueError("无受控证据包不能绑定其翻译审阅记录")
        return {"status": status, "report": None, "markdown": None,
                "evidence_bundle": None, "evidence_translation_review": None}
    if not isinstance(evidence_bundle, dict):
        raise ValueError("evidence_bundle必须为显式受控证据对象")
    declared_evidence = evidence_bundle.get("evidence")
    if compilation is None and isinstance(declared_evidence, list) and any(
            isinstance(item, dict) and DOSSIER_PROOF_FIELDS.intersection(item) for item in declared_evidence):
        raise ValueError("带dossier编译proof的证据必须提供原reviewed_evidence_dossier重新校验，不能经旧bundle入口绕过绑定检查")
    if evidence_bundle.get("drug") != drug_name:
        raise ValueError("受控证据包drug必须与本次药名相同；产品身份与盐型不自动合并")
    if evidence_translation_review is not None and not isinstance(evidence_translation_review, dict):
        raise ValueError("evidence_translation_review必须为本次正文审阅记录对象")
    # Preserve JSON values exactly; never coerce opaque paths/dates/objects to strings.
    json.dumps(evidence_bundle, ensure_ascii=False, allow_nan=False)
    json.dumps(evidence_translation_review, ensure_ascii=False, allow_nan=False)
    assembly = _assembly_module()
    if compilation is not None:
        _check_mixed_acquisition_with_original_gate(evidence_bundle, assembly)
    report = assembly.assemble(evidence_bundle)
    if compilation is not None:
        report["assembly"]["dossier_compilation"] = deepcopy(compilation["audit"])
        notices = {"declarations": "整理证据编译仅绑定调用方已提供文字、来源和章节；审阅记录是未认证声明，机器检查不构成医学语义或人类批准。"}
        # Only known segment-ID suffixes become types for display. Special types
        # and all other complete reasons stay in the combination, while the full
        # per-claim reasons remain unchanged in both compilation JSON records.
        groups = {}
        for cid, reasons in compilation["audit"]["gap_reasons"].items():
            groups.setdefault(gap_reason_types(reasons), []).append(cid)
        for number, (reasons, claim_ids) in enumerate(groups.items(), 1):
            notices["gap-group:" + str(number)] = (
                "待关闭事项第" + str(number) + "组：" + str(len(claim_ids)) + "条陈述；" + "；".join(reasons) + "。")
        if groups:
            notices["gap-details"] = ("逐条陈述ID、完整原始原因及具体选段对应关系见report.json的"
                "assembly.dossier_compilation.gap_reasons及dossier_compilation_audit.json；各陈述候选/缺口状态不变。")
        mixed = {item["id"]: item["dossier_acquisition"] for item in evidence_bundle["evidence"]
                 if item["dossier_acquisition"]["scope"] == "mixed"}
        if mixed:
            report["assembly"]["dossier_acquisition"] = deepcopy(mixed)
            summary = "; ".join(cid + ": " + ", ".join(sid + "=" + str(scope["access_level"]) +
                "(" + str(len(scope["selected_segments"])) + "选段)" for sid, scope in record["by_source"].items())
                for cid, record in mixed.items())
            notices["acquisition"] = "混合获取范围逐来源/所选段保留，不以全文源覆盖摘要、元数据或片段来源：" + summary + "。完整范围见报告JSON及编译审计附件。"
        for suffix, notice in notices.items():
            cid = "ASSEMBLY:dossier:" + suffix
            report["claims"].append({"id": cid, "text": notice, "status": "evidence_gap", "source_ids": [],
                                     "locators": {}, "support_review": "not_checked", "applicability": "unknown", "critical": False})
            report["sections"][1]["claim_ids"].append(cid)
            report["assembly"]["generated_gap_claim_ids"].append(cid)
    translation_scope = {
        "state": "provided_record_not_verified" if evidence_translation_review is not None else "not_provided",
        "automatic_bundle_translation": False,
        "review_record": deepcopy(evidence_translation_review),
        "limitation": ("仅转存调用方提供的本次受控正文审阅记录，程序未验证其真实性或医学语义。"
                       if evidence_translation_review is not None else
                       "未提供本次受控证据正文的中译及专业语义审阅记录，需逐条核对；不以应用原始数据翻译审计代替。"),
    }
    report["assembly"]["application_translation_scope"] = translation_scope
    cid = "ASSEMBLY:application-translation"
    report["claims"].append({"id": cid, "text": translation_scope["limitation"],
                           "status": "evidence_gap", "source_ids": [], "locators": {},
                           "support_review": "not_checked", "applicability": "unknown", "critical": False})
    report["sections"][1]["claim_ids"].append(cid)
    report["assembly"]["generated_gap_claim_ids"].append(cid)
    if "local_context" not in evidence_bundle:
        cid = "ASSEMBLY:application-local-context"
        report["claims"].append({"id": cid,
            "text": "未提供受控证据包local_context，本地候选包交接仍有缺口；应用目录预查独立归档，不自动补造或替代受控包。",
            "status": "evidence_gap", "source_ids": [], "locators": {},
            "support_review": "not_checked", "applicability": "unknown", "critical": False})
        report["sections"][1]["claim_ids"].append(cid)
        report["assembly"]["generated_gap_claim_ids"].append(cid)
    errors, warnings = assembly.toolkit.validate(report)
    if errors:
        raise ValueError("\n".join(errors))
    status["warnings"] = warnings
    status["evidence_translation_scope"] = translation_scope
    status["input_kind"] = "reviewed_evidence_dossier" if compilation is not None else "evidence_bundle"
    if compilation is not None:
        status["dossier_compilation"] = deepcopy(compilation["audit"])
    return {"status": status, "report": report, "markdown": assembly.toolkit.render_markdown(report),
            "evidence_bundle": deepcopy(evidence_bundle),
            "evidence_translation_review": deepcopy(evidence_translation_review),
            "reviewed_evidence_dossier": deepcopy(reviewed_evidence_dossier),
            "dossier_compilation_audit": deepcopy(compilation["audit"]) if compilation is not None else None}


def format_dossier_bilingual(dossier: dict) -> str:
    """Preserve every complete selected segment, independent of report summaries."""
    def quote(value):
        return "\n".join("> " + line for line in str(value).split("\n"))
    lines = ["## 整理证据完整所选段原文与中译", "",
             "选段范围不代表原文件全文；审阅记录为调用方未认证声明。"]
    for segment in dossier["segments"]:
        translation = segment["translation"]
        lines.extend(["", "### 选段 " + segment["id"], "", "来源：" + segment["source_id"],
                      "定位：" + segment["locator"], "范围：" + segment["selected_scope"],
                      "原文SHA256：" + segment["original_sha256"], "完整选段原文：", quote(segment["original_text"]),
                      "译文SHA256：" + str(translation.get("sha256")), "完整选段中译：",
                      quote(translation["text"] if translation["status"] == "provided" else "【未提供中译，缺口保留】"),
                      "原文/译文审阅声明：", quote(json.dumps({"original": segment["original_review"],
                                                               "translation": translation["review"]}, ensure_ascii=False, indent=2))])
    return "\n".join(lines)


def attach_application_reference_library(bridge: dict, snapshot: dict) -> None:
    """Keep the actual application preflight separate from controlled evidence."""
    if bridge["report"] is None:
        return
    if not isinstance(snapshot, dict):
        raise ValueError("本次应用资料库预查快照必须为对象")
    json.dumps(snapshot, ensure_ascii=False, allow_nan=False)
    report = bridge["report"]
    report["assembly"]["application_reference_library"] = deepcopy(snapshot)
    # Reuse the original assembler's readable operational summary; the snapshot
    # and every status/error/unclosed record remain complete in the JSON annex.
    assembly = _assembly_module()
    cid = "ASSEMBLY:application-reference-library"
    report["claims"].append({"id": cid,
        "text": assembly.metadata_summary(snapshot,
            "本次应用资料库预查（候选非支持，不覆盖受控local_context或五地线上状态）",
            "application_reference_library.json及report.json的assembly.application_reference_library"),
        "status": "evidence_gap", "source_ids": [], "locators": {},
        "support_review": "not_checked", "applicability": "unknown", "critical": False})
    report["sections"][1]["claim_ids"].append(cid)
    report["assembly"]["generated_gap_claim_ids"].append(cid)
    bridge["markdown"] = assembly.toolkit.render_markdown(report)


def export_application_evidence(bridge: dict, output_dir: Path, *, raw_data: dict | None,
                                parsed_data: dict | None, translation_audit: dict,
                                reference_library_snapshot: dict | None = None) -> dict:
    """Export through original toolkit; package only this call's verified values.

    Never open paths/URLs found inside evidence or collect arbitrary local files.
    A new directory is mandatory, so partial or previous task products cannot mix.
    """
    if bridge.get("status", {}).get("state") != "assembled_draft" or not bridge.get("report"):
        raise ValueError("未完成受控证据组装；不能导出为贯通报告")
    assembly = _assembly_module()
    errors, _ = assembly.toolkit.validate(bridge["report"])
    if errors:
        raise ValueError("\n".join(errors))
    from translation_quality import format_translation_audit_markdown
    bilingual = (format_translation_audit_markdown(translation_audit) + "\n\n" +
                 format_existing_evidence_bilingual(bridge["evidence_bundle"], bridge.get("evidence_translation_review")))
    if bridge.get("reviewed_evidence_dossier") is not None:
        bilingual += "\n\n" + format_dossier_bilingual(bridge["reviewed_evidence_dossier"])
    if reference_library_snapshot is None:
        reference_library_snapshot = bridge["report"]["assembly"].get("application_reference_library")
    elif reference_library_snapshot != bridge["report"]["assembly"].get("application_reference_library"):
        raise ValueError("应用资料库快照与本次报告交接不一致")
    payloads = {
        "evidence_bundle.json": bridge["evidence_bundle"],
        "report.json": bridge["report"],
        "raw_data.json": raw_data,
        "parsed_data.json": parsed_data,
        "translation_audit.json": translation_audit,
        "evidence_translation_review.json": bridge.get("evidence_translation_review"),
        "report_bridge.json": bridge["status"],
        "sources.json": bridge["report"]["sources"],
        "local_context.json": bridge["report"].get("assembly", {}).get("local_context"),
        "application_reference_library.json": reference_library_snapshot,
    }
    if bridge.get("reviewed_evidence_dossier") is not None:
        payloads["reviewed_evidence_dossier.json"] = bridge["reviewed_evidence_dossier"]
        payloads["dossier_compilation_audit.json"] = bridge["dossier_compilation_audit"]
    serialized = {name: json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+"\n"
                  for name, value in payloads.items()}
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    result = assembly.toolkit.render(bridge["report"], output_dir / "report.docx")
    for name, payload in serialized.items():
        with (output_dir / name).open("x", encoding="utf-8") as handle:
            handle.write(payload)
    with (output_dir / "bilingual.md").open("x", encoding="utf-8") as handle:
        handle.write(bilingual)
    readme = ("# 本次受控证据报告交接包\n\n"
              "report.docx / report.md 由原assemble/validate/render生成；报告仍为草稿。\n\n"
              "evidence_bundle.json及report.json保留原始来源、定位、研究条件、支持与适用状态，"
              "候选不晋级；local_context.json原样保留全部候选与未关闭项。\n\n"
              "application_reference_library.json单独保留本次应用目录预查（若已提供），"
              "不覆盖控制包local_context、不补造专业主张或线上coverage。\n\n"
              "raw_data.json / parsed_data.json为本次原始应用输入；translation_audit.json / bilingual.md"
              "只覆盖其已提取文本，不能替代正文英日中译或原文件全文审阅。"
              "原始输入未提供时对应JSON保存null，不假填应用数据。"
              "正文翻译记录与范围见evidence_translation_review.json及report_bridge.json。\n\n"
              "包内仅包含本次生成文件，不从输入路径收集原件；未获取的PDF/图片/公式仍为缺口。\n")
    if bridge.get("reviewed_evidence_dossier") is not None:
        readme += ("\nreviewed_evidence_dossier.json保留完整来源/所选段/译文/既有陈述和声明记录；"
                   "dossier_compilation_audit.json仅为来源、文字hash与报告位置的机械审计，不证明医学支持。\n")
    with (output_dir / "README.md").open("x", encoding="utf-8") as handle:
        handle.write(readme)
    # Explicit generated-file allowlist: no directory recursion and no input local_path reads.
    names = ["report.docx", "report.md", *serialized, "bilingual.md", "README.md"]
    zip_path = output_dir / "report_bundle.zip"
    with zipfile.ZipFile(zip_path, "x", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(output_dir / name, name)
    return {**result, "output_dir": str(output_dir), "docx_path": str(output_dir / "report.docx"),
            "markdown_path": str(output_dir / "report.md"), "zip_path": str(zip_path),
            "bridge_status": deepcopy(bridge["status"])}
