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


def assemble_application_evidence(drug_name: str, evidence_bundle: dict | None,
                                  evidence_translation_review: dict | None = None) -> dict:
    """Strict opt-in; invalid declarations fail rather than silently falling back."""
    status = bridge_status(evidence_bundle is not None)
    if evidence_bundle is None:
        if evidence_translation_review is not None:
            raise ValueError("无受控证据包不能绑定其翻译审阅记录")
        return {"status": status, "report": None, "markdown": None,
                "evidence_bundle": None, "evidence_translation_review": None}
    if not isinstance(evidence_bundle, dict):
        raise ValueError("evidence_bundle必须为显式受控证据对象")
    if evidence_bundle.get("drug") != drug_name:
        raise ValueError("受控证据包drug必须与本次药名相同；产品身份与盐型不自动合并")
    if evidence_translation_review is not None and not isinstance(evidence_translation_review, dict):
        raise ValueError("evidence_translation_review必须为本次正文审阅记录对象")
    # Preserve JSON values exactly; never coerce opaque paths/dates/objects to strings.
    json.dumps(evidence_bundle, ensure_ascii=False, allow_nan=False)
    json.dumps(evidence_translation_review, ensure_ascii=False, allow_nan=False)
    assembly = _assembly_module()
    report = assembly.assemble(evidence_bundle)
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
    return {"status": status, "report": report, "markdown": assembly.toolkit.render_markdown(report),
            "evidence_bundle": deepcopy(evidence_bundle),
            "evidence_translation_review": deepcopy(evidence_translation_review)}


def attach_application_reference_library(bridge: dict, snapshot: dict) -> None:
    """Keep the actual application preflight separate from controlled evidence."""
    if bridge["report"] is None:
        return
    if not isinstance(snapshot, dict):
        raise ValueError("本次应用资料库预查快照必须为对象")
    json.dumps(snapshot, ensure_ascii=False, allow_nan=False)
    report = bridge["report"]
    report["assembly"]["application_reference_library"] = deepcopy(snapshot)
    # Candidate bodies remain intact in JSON; all status/coverage/unclosed records are visible.
    limits = {key: value for key, value in snapshot.items()
              if key not in ("items", "keyword_matches", "general_references")}
    cid = "ASSEMBLY:application-reference-library"
    report["claims"].append({"id": cid,
        "text": "本次应用资料库预查（候选非支持，不覆盖受控local_context或五地线上状态）：" +
                json.dumps(limits, ensure_ascii=False, sort_keys=True),
        "status": "evidence_gap", "source_ids": [], "locators": {},
        "support_review": "not_checked", "applicability": "unknown", "critical": False})
    report["sections"][1]["claim_ids"].append(cid)
    report["assembly"]["generated_gap_claim_ids"].append(cid)
    bridge["markdown"] = _assembly_module().toolkit.render_markdown(report)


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
