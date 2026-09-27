"""
报告生成器 v2.3
将 LLM 输出的 Markdown 报告转换为 Word 文档
同时生成 sources.zip（所有原始资料）

v2.3 变更：
  - 报告输出到 output/{drug}_{timestamp}/ 目录（不再直接输出到 output/）
  - 新增 _create_sources_zip()，打包所有原始资料
  - _add_sources_page() 指向 ZIP 内文件路径，不再依赖外链
"""

import re
import json
import logging
import hashlib
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

import config

logger = logging.getLogger(__name__)

SOURCE_KEY_REVERSE = {
    "ema": "05_EMA",
    "fda_drugs": "02_FDA_openFDA",
    "fda_guidance": "03_FDA_PSG",
    "cde": "04_CDE临床试验",
    "pmda": "06_PMDA",
    "pubmed": "07_PubMed",
    "ich_m13a": "08_ICH_M13A",
    "dailymed": "09_DailyMed",
}


def save_report(
    drug_name: str,
    markdown_content: str,
    raw_data: dict,
    parsed_data: dict,
    excel_path: str = None,
) -> tuple[Path, Path]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_drug = drug_name.replace(" ", "_").replace("/", "-")
    output_subdir = config.OUTPUT_DIR / f"{safe_drug}_{timestamp}"

    try:
        output_subdir.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        logger.error(f"[save_report] 无权限创建输出目录: {output_subdir}")
        raise PermissionError(f"无权限创建输出目录: {output_subdir}，请检查目录权限")
    except OSError as e:
        logger.error(f"[save_report] 创建输出目录失败: {output_subdir} - {e}")
        raise OSError(f"创建输出目录失败: {output_subdir}，原因: {e}")

    docx_path = output_subdir / "report.docx"

    try:
        doc = Document()
    except Exception as e:
        logger.error(f"[save_report] 创建Word文档对象失败: {e}")
        raise RuntimeError(f"创建Word文档对象失败: {e}")

    _set_document_styles(doc)

    title = doc.add_heading("仿制药生物等效性情报报告", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(
        f"药品：{drug_name}  |  生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}  |  PharmaIntel v{config.VERSION}"
    )
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(128, 128, 128)

    doc.add_paragraph()

    def _calculate_quality_score(raw_data):
        if not raw_data:
            return 0, {}

        _KEY_ALIASES = {
            "FDA(openFDA)": "fda_drugs", "FDA(PSG)": "fda_guidance", "FDA(Review)": "fda_review",
            "EMA": "ema", "PMDA": "pmda", "CDE参比制剂目录": "cde_reflisted",
            "CDE临床试验": "cde", "PubMed": "pubmed", "ICH M13A": "ich_m13a",
            "DailyMed": "dailymed", "NMPA": "nmpa", "CDE一致性评价": "cde_yzxpj",
        }
        normalized = {}
        for k, v in raw_data.items():
            nk = _KEY_ALIASES.get(k, k)
            normalized[nk] = v

        valid_sources = sum(1 for v in normalized.values() if isinstance(v, dict) and v.get('status') == 'success')
        total_sources = len(normalized)
        completeness = min(100, (valid_sources / max(total_sources, 1)) * 100) if total_sources > 0 else 0
        score_completeness = completeness * 0.25

        core = ['fda_drugs', 'ema', 'cde', 'cde_reflisted', 'pubmed']
        valid_core = sum(1 for s in core if s in normalized and isinstance(normalized[s], dict) and normalized[s].get('status') == 'success')
        accuracy = (valid_core / len(core)) * 100
        score_accuracy = accuracy * 0.20

        avg_fields = sum(len(v) for v in normalized.values() if isinstance(v, dict)) / max(total_sources, 1)
        consistency = min(100, (avg_fields / 10) * 100)
        score_consistency = consistency * 0.15

        score_timeliness = 10

        pk_completeness = 0
        fda_data = normalized.get("fda_drugs", {})
        if isinstance(fda_data, dict):
            pk_parsed = fda_data.get("pk_parsed", {})
            if isinstance(pk_parsed, dict):
                pk_params_found = sum(1 for p in ["Cmax", "AUC", "tmax", "t1/2"] if pk_parsed.get(p))
                pk_completeness = (pk_params_found / 4) * 100
        score_pk = pk_completeness * 0.15

        be_design_score = 0
        fda_guid = normalized.get("fda_guidance", {})
        ich_data = normalized.get("ich_m13a", {})
        if isinstance(fda_guid, dict) and fda_guid.get("status") == "success":
            be_design_score += 50
        if isinstance(ich_data, dict) and ich_data.get("status") == "success":
            be_design_score += 50
        score_be = be_design_score * 0.15

        content_penalty = 0
        markdown_preview = str(raw_data)[:5000]
        placeholder_count = markdown_preview.count("⚠️ 请查阅完整") + markdown_preview.count("⚠️ 暂无数值")
        if placeholder_count > 3:
            content_penalty = min(10, placeholder_count * 2)

        total_score = int(score_completeness + score_accuracy + score_consistency + score_timeliness + score_pk + score_be - content_penalty)
        total_score = max(0, min(100, total_score))

        return total_score, {
            "completeness": int(completeness),
            "accuracy": int(accuracy),
            "consistency": int(consistency),
            "timeliness": 100,
            "pk_completeness": int(pk_completeness),
            "be_design_score": be_design_score,
            "valid_sources": valid_sources,
            "total_sources": total_sources,
            "valid_core": valid_core,
        }

    quality_score, quality_details = _calculate_quality_score(raw_data)

    core_sources = ['fda_drugs', 'ema', 'cde', 'pubmed']
    valid_core = sum(1 for s in core_sources if s in raw_data and isinstance(raw_data[s], dict) and raw_data[s].get('status') == 'success')
    if valid_core < 4:
        missing = [s for s in core_sources if s not in raw_data or (isinstance(raw_data[s], dict) and raw_data[s].get('status') != 'success')]
        logger.warning(f"[QualityGate] ⚠️ 核心数据源不足: 仅 {valid_core}/4 有效 (缺失: {missing})")

    quality_para = doc.add_paragraph()
    quality_run = quality_para.add_run(f"质量评分: {quality_score}/100 {'✅' if quality_score >= 60 else '⚠️'}")
    quality_run.font.size = Pt(11)
    quality_run.font.bold = True
    if quality_score >= 80:
        quality_run.font.color.rgb = RGBColor(0, 128, 0)
    elif quality_score >= 60:
        quality_run.font.color.rgb = RGBColor(200, 150, 0)
    else:
        quality_run.font.color.rgb = RGBColor(200, 0, 0)

    if quality_score < 60:
        detail_para = doc.add_paragraph()
        detail_para.add_run(f"低质量原因: 核心有效源仅{valid_core}/4, 总有效源{quality_details['valid_sources']}/{quality_details['total_sources']}")
        detail_para.runs[0].font.size = Pt(9)
        detail_para.runs[0].font.color.rgb = RGBColor(150, 0, 0)

    doc.add_paragraph()

    _add_sources_page(doc, raw_data, output_subdir)

    doc.add_paragraph("─" * 50)

    _markdown_to_doc(doc, markdown_content)

    doc.add_heading("数据溯源", level=1)
    doc.add_paragraph("以下表格记录了本次查询中各数据源的获取状态和校验信息：")

    provenance_table = doc.add_table(rows=1, cols=5)
    provenance_table.style = 'Table Grid'
    hdr_cells = provenance_table.rows[0].cells
    headers = ["数据源", "状态", "校验和(MD5)", "获取时间", "备注"]
    for i, header in enumerate(headers):
        hdr_cells[i].text = header
        hdr_cells[i].paragraphs[0].runs[0].font.bold = True

    source_names = {
        "fda_drugs": "FDA openFDA",
        "FDA(openFDA)": "FDA openFDA",
        "fda_guidance": "FDA PSG (BE指南)",
        "FDA(PSG)": "FDA PSG (BE指南)",
        "fda_review": "FDA Review",
        "FDA(Review)": "FDA Review",
        "ema": "EMA欧洲药品",
        "EMA": "EMA欧洲药品",
        "pmda": "PMDA日本药品",
        "PMDA": "PMDA日本药品",
        "nmpa": "NMPA中国药监局",
        "NMPA": "NMPA中国药监局",
        "cde": "CDE临床试验",
        "CDE临床试验": "CDE临床试验",
        "cde_yzxpj": "CDE一致性评价",
        "CDE一致性评价": "CDE一致性评价",
        "cde_reflisted": "CDE参比制剂",
        "CDE参比制剂目录": "CDE参比制剂",
        "pubmed": "PubMed文献",
        "PubMed": "PubMed文献",
        "dailymed": "DailyMed说明书",
        "DailyMed": "DailyMed说明书",
        "ich_m13a": "ICH M13A指南",
        "ICH M13A": "ICH M13A指南",
    }

    for source_id, data in raw_data.items():
        row = provenance_table.add_row().cells
        name = source_names.get(source_id, source_id)
        status = data.get("status", "unknown") if isinstance(data, dict) else "error"

        checksum_short = ""
        if isinstance(data, dict):
            try:
                data_str = json.dumps(data, sort_keys=True, ensure_ascii=False)[:200]
                checksum_short = hashlib.md5(data_str.encode()).hexdigest()[:8]
            except (TypeError, ValueError):
                logger.debug("[ReportGenerator] checksum计算跳过")
                checksum_short = "N/A"

        fetch_time = datetime.now().strftime("%Y-%m-%d %H:%M")

        note = ""
        if status == "success":
            note = "✅ 正常"
        elif status == "not_found":
            note = "⚠️ 未找到"
        else:
            note = f"❌ {data.get('error', '')[:30] if isinstance(data, dict) else ''}"

        row[0].text = name
        row[1].text = status
        row[2].text = checksum_short
        row[3].text = fetch_time
        row[4].text = note

    _add_raw_data_appendix(doc, raw_data, parsed_data)

    try:
        doc.save(str(docx_path))
    except PermissionError:
        logger.error(f"[save_report] 无权限写入Word文件: {docx_path}")
        raise PermissionError(f"无权限写入Word文件: {docx_path}，请检查文件是否被占用或目录权限")
    except OSError as e:
        logger.error(f"[save_report] 保存Word文件失败（可能磁盘空间不足）: {docx_path} - {e}")
        raise OSError(f"保存Word文件失败: {docx_path}，原因: {e}（可能磁盘空间不足）")

    zip_path = output_subdir / "sources.zip"
    try:
        _create_sources_zip(drug_name, raw_data, zip_path, excel_path)
    except PermissionError:
        logger.error(f"[save_report] 无权限写入ZIP文件: {zip_path}")
        raise PermissionError(f"无权限写入ZIP文件: {zip_path}，请检查文件是否被占用或目录权限")
    except OSError as e:
        logger.error(f"[save_report] 创建ZIP文件失败（可能磁盘空间不足）: {zip_path} - {e}")
        raise OSError(f"创建ZIP文件失败: {zip_path}，原因: {e}（可能磁盘空间不足）")
    except Exception as e:
        logger.error(f"[save_report] 创建ZIP文件失败: {zip_path} - {e}")
        raise RuntimeError(f"创建ZIP文件失败: {zip_path}，原因: {e}")

    _write_readme(drug_name, raw_data, output_subdir)

    return docx_path, zip_path


def save_dual_report(
    drug_name: str,
    template_markdown: str,
    llm_markdown: str,
    raw_data: dict,
    parsed_data: dict,
    excel_path: str = None,
) -> dict:
    """
    同时保存两份报告（模板报告 + LLM 报告）到同一输出目录。

    Args:
        drug_name: 药品名称
        template_markdown: 基于规则模板的 Markdown 报告
        llm_markdown: 基于 LLM 的 Markdown 报告（可为空字符串）
        raw_data: 原始数据字典
        parsed_data: 解析后的结构化数据
        excel_path: CDE Excel 文件路径（可选）

    Returns:
        dict: {
            "output_dir": Path,
            "template_docx": Path,   # report_template.docx
            "llm_docx": Path | None, # report_llm.docx（LLM 报告不可用时为 None）
            "zip_path": Path,
        }
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_drug = drug_name.replace(" ", "_").replace("/", "-")
    output_subdir = config.OUTPUT_DIR / f"{safe_drug}_{timestamp}"

    try:
        output_subdir.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        logger.error(f"[save_dual_report] 无权限创建输出目录: {output_subdir}")
        raise
    except OSError as e:
        logger.error(f"[save_dual_report] 创建输出目录失败: {output_subdir} - {e}")
        raise

    def _build_single_docx(md_content: str, title_suffix: str, filename: str) -> Path:
        docx_path = output_subdir / filename
        doc = Document()
        _set_document_styles(doc)

        title = doc.add_heading(f"仿制药生物等效性情报报告{title_suffix}", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run(
            f"药品：{drug_name}  |  生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}  |  PharmaIntel v{config.VERSION}"
        )
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(128, 128, 128)
        doc.add_paragraph()

        _add_sources_page(doc, raw_data, output_subdir)
        doc.add_paragraph("─" * 50)
        _markdown_to_doc(doc, md_content)

        doc.add_heading("数据溯源", level=1)
        doc.add_paragraph("以下表格记录了本次查询中各数据源的获取状态和校验信息：")

        source_names = {
            "fda_drugs": "FDA openFDA", "FDA(openFDA)": "FDA openFDA",
            "fda_guidance": "FDA PSG", "FDA(PSG)": "FDA PSG",
            "fda_review": "FDA Review", "FDA(Review)": "FDA Review",
            "ema": "EMA", "EMA": "EMA",
            "pmda": "PMDA", "PMDA": "PMDA",
            "nmpa": "NMPA", "NMPA": "NMPA",
            "cde": "CDE临床试验", "CDE临床试验": "CDE临床试验",
            "cde_yzxpj": "CDE一致性评价", "CDE一致性评价": "CDE一致性评价",
            "cde_reflisted": "CDE参比制剂", "CDE参比制剂目录": "CDE参比制剂",
            "pubmed": "PubMed", "PubMed": "PubMed",
            "dailymed": "DailyMed", "DailyMed": "DailyMed",
            "ich_m13a": "ICH M13A", "ICH M13A": "ICH M13A",
        }

        provenance_table = doc.add_table(rows=1, cols=5)
        provenance_table.style = 'Table Grid'
        hdr_cells = provenance_table.rows[0].cells
        for i, header in enumerate(["数据源", "状态", "校验和(MD5)", "获取时间", "备注"]):
            hdr_cells[i].text = header
            hdr_cells[i].paragraphs[0].runs[0].font.bold = True

        for source_id, data in raw_data.items():
            row = provenance_table.add_row().cells
            name = source_names.get(source_id, source_id)
            status = data.get("status", "unknown") if isinstance(data, dict) else "error"
            checksum_short = ""
            if isinstance(data, dict):
                try:
                    data_str = json.dumps(data, sort_keys=True, ensure_ascii=False)[:200]
                    checksum_short = hashlib.md5(data_str.encode()).hexdigest()[:8]
                except (TypeError, ValueError):
                    checksum_short = "N/A"
            note = "✅ 正常" if status == "success" else ("⚠️ 未找到" if status == "not_found" else f"❌ {str(data.get('error', ''))[:30] if isinstance(data, dict) else ''}")
            row[0].text = name
            row[1].text = status
            row[2].text = checksum_short
            row[3].text = datetime.now().strftime("%Y-%m-%d %H:%M")
            row[4].text = note

        _add_raw_data_appendix(doc, raw_data, parsed_data)

        try:
            doc.save(str(docx_path))
        except (PermissionError, OSError) as e:
            logger.error(f"[save_dual_report] 保存Word文件失败: {docx_path} - {e}")
            raise

        return docx_path

    template_docx = _build_single_docx(template_markdown, "（规则模板）", "report_template.docx")
    logger.info(f"[save_dual_report] 模板报告已保存: {template_docx}")

    llm_docx = None
    if llm_markdown:
        llm_docx = _build_single_docx(llm_markdown, "（LLM分析）", "report_llm.docx")
        logger.info(f"[save_dual_report] LLM报告已保存: {llm_docx}")

    zip_path = output_subdir / "sources.zip"
    try:
        _create_sources_zip(drug_name, raw_data, zip_path, excel_path)
    except Exception as e:
        logger.error(f"[save_dual_report] 创建ZIP文件失败: {zip_path} - {e}")
        raise

    _write_readme(drug_name, raw_data, output_subdir)

    return {
        "output_dir": output_subdir,
        "template_docx": template_docx,
        "llm_docx": llm_docx,
        "zip_path": zip_path,
    }


# ════════════════════════════════════════════════════════════
# sources.zip 生成
# ════════════════════════════════════════════════════════════

def _create_sources_zip(drug_name: str, raw_data: dict, zip_path: Path, excel_path: str = None) -> None:
    """
    打包所有原始资料为 sources.zip。

    ZIP 内容：
      fda_drugs.json
      fda_guidance.json
      fda_psg.pdf              （如有）
      ema.json
      ema_smpc.pdf             （如有）
      pmda.json
      pmda_if.pdf               （如有）
      ich_m13a.json
      ich_m13a.pdf
      pubmed.json
      cde_trials.json
      cde_trials.xlsx          （如有，CDE Excel报告）
      dailymed.json
      sources.json              ← URL ↔ 本地路径对照表
    
    Args:
        drug_name: 药品名称
        raw_data: 原始数据字典
        zip_path: ZIP文件输出路径
        excel_path: CDE Excel文件路径（可选）
    """
    # cache/ 目录路径（存原始文件的根目录）
    cache_drug_dir = Path(config.CACHE_DIR) / drug_name

    # sources.json 记录
    sources_manifest: list[dict] = [
        {
            "source": "__meta__",
            "note": f"PharmaIntel v{config.VERSION} 原始资料包 — 药品：{drug_name}",
            "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        }
    ]

    json_files = [
        ("fda_drugs", "fda_drugs.json"),
        ("fda_guidance", "fda_guidance.json"),
        ("fda_review", "fda_review.json"),
        ("ema", "ema.json"),
        ("pmda", "pmda.json"),
        ("pubmed", "pubmed.json"),
        ("ich_m13a", "ich_m13a.json"),
        ("cde", "cde_trials.json"),
        ("cde_reflisted", "cde_reflisted.json"),
        ("cde_yzxpj", "cde_yzxpj.json"),
        ("dailymed", "dailymed.json"),
    ]

    pdf_files = [
        ("fda_psg", "fda_psg.pdf"),
        ("ema", None),   # filename 不固定，从 raw_data 里取
        ("pmda", None),  # 同上
        ("ich_m13a", "ich_m13a.pdf"),
    ]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for source_key, filename in json_files:
            json_data = raw_data.get(source_key) or raw_data.get(SOURCE_KEY_REVERSE.get(source_key, ""), {})
            if not isinstance(json_data, dict):
                continue
            json_bytes = json.dumps(
                json_data, ensure_ascii=False, indent=2
            ).encode("utf-8")
            zf.writestr(filename, json_bytes)

            url = _extract_first_url(json_data)
            sources_manifest.append({
                "source": source_key,
                "local_path": filename,
                "original_url": url,
                "type": "json",
                "in_zip": True,
            })

        ema_data = raw_data.get("ema") or raw_data.get("05_EMA", {})
        if isinstance(ema_data, dict):
            for product in ema_data.get("products", []):
                pdf_path_str = product.get("smpc_pdf_path") or product.get("pdf_path", "")
                if pdf_path_str and Path(pdf_path_str).exists():
                    pdf_path = Path(pdf_path_str)
                    zf.write(pdf_path, f"ema_smpc__{pdf_path.name}")
                    sources_manifest.append({
                        "source": "EMA SmPC",
                        "local_path": f"ema_smpc__{pdf_path.name}",
                        "original_url": product.get("smpc_pdf_url") or product.get("pdf_url", ""),
                        "parsed": product.get("smpc_pdf_parsed") or product.get("pdf_parsed", False),
                        "type": "pdf",
                        "in_zip": True,
                    })

        # PMDA IF PDF
        pmda_data = raw_data.get("pmda", {})
        if isinstance(pmda_data, dict):
            for product in pmda_data.get("products", []):
                pdf_path_str = product.get("pdf_path", "")
                if pdf_path_str and Path(pdf_path_str).exists():
                    pdf_path = Path(pdf_path_str)
                    zf.write(pdf_path, f"pmda_if__{pdf_path.name}")
                    sources_manifest.append({
                        "source": "PMDA IF",
                        "local_path": f"pmda_if__{pdf_path.name}",
                        "original_url": product.get("pdf_url", ""),
                        "parsed": product.get("pdf_parsed", False),
                        "type": "pdf",
                        "in_zip": True,
                    })

        # FDA PSG PDF
        fdag_data = raw_data.get("fda_guidance", {})
        if isinstance(fdag_data, dict):
            pdf_path_str = fdag_data.get("psg_pdf_path", "")
            if pdf_path_str and Path(pdf_path_str).exists():
                pdf_path = Path(pdf_path_str)
                zf.write(pdf_path, f"fda_psg__{pdf_path.name}")
                sources_manifest.append({
                    "source": "FDA PSG",
                    "local_path": f"fda_psg__{pdf_path.name}",
                    "original_url": fdag_data.get("psg_url", ""),
                    "parsed": fdag_data.get("psg_parsed", False),
                    "type": "pdf",
                    "in_zip": True,
                })

        # ICH M13A PDF
        ich_data = raw_data.get("ich_m13a", {})
        if isinstance(ich_data, dict):
            pdf_path_str = ich_data.get("pdf_path", "")
            if pdf_path_str and Path(pdf_path_str).exists():
                pdf_path = Path(pdf_path_str)
                zf.write(pdf_path, f"ich_m13a__{pdf_path.name}")
                sources_manifest.append({
                    "source": "ICH M13A",
                    "local_path": f"ich_m13a__{pdf_path.name}",
                    "original_url": ich_data.get("source_url", ""),
                    "type": "pdf",
                    "in_zip": True,
                })

        # ── 打包 CDE Excel 文件 ───────────────────────────
        if excel_path and Path(excel_path).exists():
            excel_file = Path(excel_path)
            # 使用标准文件名 cde_trials.xlsx
            zf.write(excel_file, "cde_trials.xlsx")
            sources_manifest.append({
                "source": "CDE Excel",
                "local_path": "cde_trials.xlsx",
                "original_path": str(excel_file),
                "type": "excel",
                "in_zip": True,
                "note": "CDE临床试验Excel报告",
            })

        # 写入 sources.json（URL ↔ 本地路径对照表）
        sources_json_bytes = json.dumps(
            sources_manifest, ensure_ascii=False, indent=2
        ).encode("utf-8")
        zf.writestr("sources.json", sources_json_bytes)


def _extract_first_url(data: dict) -> str:
    """从 raw_data dict 中提取第一个 URL 字段。"""
    if not isinstance(data, dict):
        return ""
    # 按优先级检查各 URL 字段
    for key in [
        "epar_url",  # 新增：EMA EPAR页面URL
        "source_url", "search_url", "psg_url", "label_url",
        "review_url", "url", "detail_url", "openfda_url",
    ]:
        val = data.get(key, "")
        if isinstance(val, str) and val.startswith("http"):
            return val
    
    # products列表里找epar_url（EMA特有）
    for product in data.get("products", []):
        epar_url = product.get("epar_url", "")
        if isinstance(epar_url, str) and epar_url.startswith("http"):
            return epar_url
    
    # articles 列表里找
    for article in data.get("articles", []):
        url = article.get("url", "")
        if isinstance(url, str) and url.startswith("http"):
            return url
    return ""


def _write_readme(drug_name: str, raw_data: dict, output_dir: Path) -> None:
    """在输出目录写入 README.txt 说明文件。"""
    # 检查是否有CDE Excel文件
    has_cde_excel = False
    cde_data = raw_data.get("cde", {})
    if isinstance(cde_data, dict) and cde_data.get("excel_path"):
        has_cde_excel = True

    readme_lines = [
        f"PharmaIntel v{config.VERSION} 原始资料包",
        f"药品：{drug_name}",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "文件说明：",
        "  report.docx    — Word 报告（人阅读版）",
        "  sources.zip    — 所有原始资料压缩包（含本说明）",
        "  README.txt     — 本文件",
        "",
        "sources.zip 内含以下文件（请用 ZIP 工具解压）：",
        "  fda_drugs.json     — FDA openFDA API 原始响应",
        "  fda_guidance.json  — FDA PSG 响应",
        "  ema.json            — EMA EPAR 响应",
        "  pmda.json           — PMDA 搜索结果",
        "  pubmed.json         — PubMed 文献响应",
        "  ich_m13a.json       — ICH M13A 响应",
        "  cde_trials.json     — CDE 临床试验数据（JSON格式）",
    ]
    
    if has_cde_excel:
        readme_lines.append("  cde_trials.xlsx    — CDE 临床试验报告（Excel格式）")
    
    readme_lines.extend([
        "  dailymed.json       — DailyMed 响应",
        "  *.pdf               — 各数据源 PDF（如有）",
        "  sources.json        — URL ↔ 本地路径对照表",
        "",
        "核对方法：",
        "  1. 打开 report.docx",
        "  2. 对照 Word 报告中的数据点",
        "  3. 在 sources.json 中找到对应原始文件",
        "  4. 解压 sources.zip，查阅原始 PDF/JSON/Excel 核实",
        "",
    ])

    readme_path = output_dir / "README.txt"
    readme_path.write_text("\n".join(readme_lines), encoding="utf-8")


# ════════════════════════════════════════════════════════════
# 来源信息页（v2.3 更新）
# ════════════════════════════════════════════════════════════

def _add_sources_page(doc: Document, raw_data: dict, output_dir: Path) -> None:
    """
    v2.3：来源页指向 ZIP 内文件，不再依赖外链。
    另附一行提示：完整原始资料在 sources.zip。
    """
    doc.add_heading("数据来源总览", level=1)

    # ZIP 文件说明
    p_note = doc.add_paragraph()
    p_note.add_run(
        "📦 所有原始资料（PDF + JSON）已打包至 "
    )
    p_note.add_run("sources.zip").bold = True
    p_note.add_run(
        "，请在报告同级目录解压查阅。"
    )
    doc.add_paragraph()

    # 来源表格
    sources_table = doc.add_table(rows=1, cols=4)
    sources_table.style = "Table Grid"

    hdr = sources_table.rows[0].cells
    hdr[0].text = "数据源"
    hdr[1].text = "状态"
    hdr[2].text = "PDF"
    hdr[3].text = "原始资料"

    _fill_sources_table(sources_table, raw_data)
    doc.add_paragraph()


def _fill_sources_table(table, raw_data: dict) -> None:
    """填充来源表格（v2.3：新增 PDF 列，指向 ZIP 内文件）"""
    sources_map = [
        ("FDA openFDA",    raw_data.get("fda_drugs", {})),
        ("FDA PSG",        raw_data.get("fda_guidance", {})),
        ("EMA EPAR/SmPC", raw_data.get("ema", {})),
        ("PMDA",           raw_data.get("pmda", {})),
        ("PubMed",         raw_data.get("pubmed", {})),
        ("ICH M13A",       raw_data.get("ich_m13a", {})),
        ("CDE 临床试验",   raw_data.get("cde", {})),
    ]

    for source_name, data in sources_map:
        if not isinstance(data, dict):
            continue

        row = table.add_row().cells
        row[0].text = source_name
        row[1].text = _status_emoji(data.get("status", "")) + " " + (data.get("status", "") or "未知")[:25]

        # PDF 列
        pdf_info = _get_pdf_status(data)
        row[2].text = pdf_info

        # 原始资料列（JSON URL 或文件名）
        url = _extract_first_url(data)
        if url:
            # 截断显示
            row[3].text = url[:60] + ("..." if len(url) > 60 else "")
        else:
            row[3].text = data.get("note", "")[:60]


def _status_emoji(status: str) -> str:
    s = status.lower()
    if "success" in s or "完成" in s or "✅" in s:
        return "✅"
    if "not_found" in s or "未找到" in s or "⚠️" in s:
        return "⚠️"
    if "error" in s or "失败" in s or "❌" in s:
        return "❌"
    return "ℹ️"


def _get_pdf_status(data: dict) -> str:
    """从 raw_data 中判断 PDF 状态。"""
    # EMA SmPC / PMDA IF
    for product in data.get("products", []):
        # 兼容EMA和PMDA的字段名
        pdf_path = product.get("smpc_pdf_path") or product.get("pdf_path", "")
        if pdf_path:
            pdf_parsed = product.get("smpc_pdf_parsed") or product.get("pdf_parsed", False)
            if pdf_parsed:
                return f"✅ 已解析"
            else:
                return "⚠️ PDF（待人工）"

    # FDA PSG
    if data.get("psg_pdf_path"):
        if data.get("psg_parsed"):
            return f"✅ 已解析"
        else:
            return "⚠️ PDF（待人工）"

    # ICH M13A
    if data.get("pdf_path"):
        if data.get("extracted_length", 0) > 200:
            return f"✅ 已解析"
        else:
            return "⚠️ PDF（扫描版）"

    return "—"


# ════════════════════════════════════════════════════════════
# 其他辅助函数（与 v2.2 相同）
# ════════════════════════════════════════════════════════════

def _set_document_styles(doc: Document):
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)
    run = style.element.rPr
    if run is None:
        run = style.element.get_or_add_rPr()
    rFonts = run.get_or_add_rFonts()
    if rFonts is None:
        rFonts = run.make_rFonts()
    rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")


def _markdown_to_doc(doc: Document, markdown_text: str):
    lines = markdown_text.split("\n")
    in_table = False
    table_rows = []

    for line in lines:
        line = line.rstrip()
        if re.match(r"^[-*_]{3,}$", line):
            continue

        if "|" in line and line.strip().startswith("|"):
            if not in_table:
                in_table = True
                table_rows = []
            table_rows.append(line)
            continue
        else:
            if in_table and table_rows:
                _parse_and_add_table(doc, table_rows)
                table_rows = []
                in_table = False

        if line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("#### "):
            doc.add_heading(line[5:], level=4)
        elif line.startswith("- ") or line.startswith("* "):
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(line[2:])
        elif re.match(r"^\d+\. ", line):
            p = doc.add_paragraph(style="List Number")
            p.add_run(re.sub(r"^\d+\. ", "", line))
        elif line.startswith(">"):
            p = doc.add_paragraph()
            run = p.add_run(line[2:])
            run.italic = True
        elif "**" in line:
            _add_bold_paragraph(doc, line)
        elif not line.strip():
            doc.add_paragraph()
        else:
            doc.add_paragraph(line)


def _parse_and_add_table(doc: Document, table_rows: list):
    if len(table_rows) < 2:
        return
    header = [cell.strip() for cell in table_rows[0].split("|") if cell.strip()]
    data_rows = []
    for row_str in table_rows[2:]:
        cells = [cell.strip() for cell in row_str.split("|") if cell.strip()]
        if cells:
            data_rows.append(cells)
    if not header:
        return
    table = doc.add_table(rows=1 + len(data_rows), cols=len(header))
    table.style = "Table Grid"
    for i, h in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = h
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.bold = True
    for ri, row_data in enumerate(data_rows):
        for ci, cell_text in enumerate(row_data):
            if ci < len(header):
                table.rows[ri + 1].cells[ci].text = cell_text
    doc.add_paragraph()


def _add_bold_paragraph(doc: Document, text: str):
    p = doc.add_paragraph()
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            run = p.add_run(part[2:-2])
            run.bold = True
        else:
            p.add_run(part)


def _add_raw_data_appendix(doc: Document, raw_data: dict, parsed_data: dict):
    doc.add_page_break()
    doc.add_heading("附录：原始数据结构化摘要", level=1)
    doc.add_paragraph(
        "以下为本次查询各数据源返回的原始数据结构化摘要。"
        "详细原始内容请查阅 sources.zip。"
    )
    for source_name, data in raw_data.items():
        if isinstance(data, dict) and data.get("status"):
            doc.add_heading(f"【{source_name}】{data.get('drug_name', '')}", level=2)
            p = doc.add_paragraph()
            p.add_run(f"状态：{data.get('status')}\n").bold = True
            for k, v in data.items():
                if k not in ("status", "drug_name", "raw_html", "raw_text"):
                    p.add_run(f"{k}：{str(v)[:200]}\n")


def print_report_info(docx_path: Path, zip_path: Path, drug_name: str):
    docx_kb = docx_path.stat().st_size // 1024
    zip_kb = zip_path.stat().st_size // 1024
    print(f"\n📄 报告已生成：{docx_path.name}  ({docx_kb} KB)")
    print(f"📦 原始资料：{zip_path.name}  ({zip_kb} KB)")
    print(f"   药品：{drug_name}")
    print(f"   目录：{docx_path.parent}")


@dataclass
class ReportOutput:
    output_dir: Path
    docx_path: Optional[Path] = None
    pdf_path: Optional[Path] = None
    zip_path: Optional[Path] = None
    template_docx: Optional[Path] = None
    llm_docx: Optional[Path] = None


def calculate_citation_score(citations: list, total_data_points: int = 0) -> float:
    if not citations or total_data_points == 0:
        return 0.0

    coverage = min(len(citations) / max(total_data_points, 1), 1.0) * 50

    precision = 0.0
    for cit in citations:
        detail_count = sum(1 for f in [cit.pdf_file, cit.page, cit.table_id, cit.figure_id, cit.paragraph] if f)
        precision += min(detail_count / 3, 1.0)
    avg_precision = (precision / len(citations)) * 50

    return round(coverage + avg_precision, 1)


def generate_report(
    drug_name: str,
    raw_data: dict,
    parsed_data: dict,
    markdown_content: str,
    formats: list[str] = None,
    excel_path: str = None,
    citations: list = None,
) -> ReportOutput:
    if formats is None:
        formats = ["docx", "pdf"]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_drug = drug_name.replace(" ", "_").replace("/", "-")
    output_subdir = config.OUTPUT_DIR / f"{safe_drug}_{timestamp}"
    output_subdir.mkdir(parents=True, exist_ok=True)

    result = ReportOutput(output_dir=output_subdir)

    if "docx" in formats:
        docx_path, zip_path = save_report(
            drug_name=drug_name,
            markdown_content=markdown_content,
            raw_data=raw_data,
            parsed_data=parsed_data,
            excel_path=excel_path,
        )
        result.docx_path = docx_path
        result.zip_path = zip_path

    if "pdf" in formats:
        from report_renderer_html import HTMLReportRenderer

        renderer = HTMLReportRenderer()
        report_data = _build_report_data(drug_name, raw_data, markdown_content)
        html_content = renderer.render(report_data, citations=citations)
        pdf_path = output_subdir / "report.pdf"
        try:
            renderer.to_pdf(html_content, pdf_path)
            result.pdf_path = pdf_path
        except Exception as e:
            logger.warning(f"PDF生成失败，仅输出Word: {e}")

    if not result.zip_path and result.docx_path:
        result.zip_path = result.docx_path.parent / "sources.zip"

    return result


def _build_report_data(drug_name: str, raw_data: dict, markdown_content: str) -> dict:
    return {
        "report_title": "仿制药生物等效性情报报告",
        "drug_name": drug_name,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "version": getattr(config, "VERSION", "0.4.0"),
        "chapters": _parse_markdown_to_chapters(markdown_content),
    }


def _parse_markdown_to_chapters(markdown_content: str) -> list[dict]:
    import re as _re
    chapters = []
    current_chapter = None
    for line in markdown_content.split("\n"):
        if line.startswith("## "):
            if current_chapter:
                chapters.append(current_chapter)
            title = line[3:].strip()
            num_match = _re.match(r"^(\d+)[.、\s]", title)
            num = int(num_match.group(1)) if num_match else len(chapters) + 1
            current_chapter = {"number": num, "title": title, "content": ""}
        elif current_chapter is not None:
            current_chapter["content"] += line + "\n"
    if current_chapter:
        chapters.append(current_chapter)
    return chapters
