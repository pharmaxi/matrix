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
from dataclasses import dataclass, field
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

SOURCE_ALIASES = {
    "fda_drugs": ("fda", "FDA(openFDA)", "FDA (openFDA)", "02_FDA_openFDA"),
    "fda_guidance": ("fda_guid", "FDA(PSG)", "FDA PSG", "03_FDA_PSG"),
    "fda_review": ("FDA(Review)",),
    "ema": ("EMA", "05_EMA"),
    "pmda": ("PMDA", "06_PMDA"),
    "pubmed": ("PubMed", "07_PubMed"),
    "ich_m13a": ("ICH M13A", "08_ICH_M13A"),
    "cde": ("cde_trials", "cde_pub", "CDE临床试验", "CDE 临床试验", "04_CDE临床试验"),
    "cde_reflisted": ("CDE参比制剂目录", "CDE 参比制剂目录"),
    "cde_yzxpj": ("CDE一致性评价",),
    "dailymed": ("DailyMed", "09_DailyMed"),
    "nmpa": ("NMPA",),
}


def _source_data(raw_data: dict, key: str):
    for candidate in (key, *SOURCE_ALIASES.get(key, ())):
        if candidate in raw_data:
            return raw_data[candidate]
    return None


def _source_checksum(data) -> str:
    """Hash the complete canonical JSON value, never a preview of the payload."""
    try:
        payload = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.md5(payload.encode("utf-8")).hexdigest()
    except (TypeError, ValueError):
        return "不可计算"


def _source_fetch_time(data) -> str:
    if isinstance(data, dict):
        for key in ("fetched_at", "retrieved_at", "fetch_time"):
            if data.get(key):
                return str(data[key])
    return "未记录"


def _safe_drug_filename(drug_name: str) -> str:
    # Drug names are labels, not filesystem paths (including on Windows).
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", drug_name).replace(" ", "_").strip(". ") or "drug"


def save_report(
    drug_name: str,
    markdown_content: str,
    raw_data: dict,
    parsed_data: dict,
    excel_path: str = None,
) -> tuple[Path, Path]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_drug = _safe_drug_filename(drug_name)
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

    successful = sum(isinstance(v, dict) and v.get("status") == "success" for v in raw_data.values())
    doc.add_paragraph(
        f"来源获取状态：{successful}/{len(raw_data)} 个返回 success。"
        "该状态仅说明接口返回结果；资料完整性、现行适用性、翻译和结论仍须核对。"
    )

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

        checksum_short = _source_checksum(data)
        fetch_time = _source_fetch_time(data)

        note = ""
        if status == "success":
            note = "✅ 已获取（待核对）"
        elif status == "not_found":
            note = "⚠️ 未找到"
        else:
            note = f"❌ {str(data.get('error', '')) if isinstance(data, dict) else ''}"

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
    (output_subdir / "report.md").write_text(markdown_content, encoding="utf-8")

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
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_drug = _safe_drug_filename(drug_name)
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
            checksum_short = _source_checksum(data)
            note = "✅ 已获取（待核对）" if status == "success" else ("⚠️ 未找到" if status == "not_found" else f"❌ {str(data.get('error', '')) if isinstance(data, dict) else ''}")
            row[0].text = name
            row[1].text = status
            row[2].text = checksum_short
            row[3].text = _source_fetch_time(data)
            row[4].text = note

        _add_raw_data_appendix(doc, raw_data, parsed_data)

        try:
            doc.save(str(docx_path))
        except (PermissionError, OSError) as e:
            logger.error(f"[save_dual_report] 保存Word文件失败: {docx_path} - {e}")
            raise

        docx_path.with_suffix(".md").write_text(md_content, encoding="utf-8")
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
        ("nmpa", "nmpa.json"),
    ]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        raw_bytes = json.dumps(raw_data, ensure_ascii=False, indent=2).encode("utf-8")
        zf.writestr("raw_data.json", raw_bytes)
        sources_manifest.append({
            "source": "all_sources", "local_path": "raw_data.json",
            "type": "json", "in_zip": True,
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "note": "完整输入快照，包含所有原始键名及新增数据源；单源校验以完整排序JSON计算MD5。",
        })
        for source_key, filename in json_files:
            json_data = _source_data(raw_data, source_key)
            if json_data is None:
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
                "sha256": hashlib.sha256(json_bytes).hexdigest(),
                "canonical_json_md5": _source_checksum(json_data),
                "fetched_at": _source_fetch_time(json_data),
            })

        # Include referenced PDFs from every source, including review documents.
        # Distinct files with the same basename must never overwrite one another.
        archived_paths = {}

        def archive_pdfs(value, location):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key.endswith("_path") and isinstance(item, str) and item.lower().endswith(".pdf"):
                        pdf_path = Path(item)
                        resolved = str(pdf_path.resolve())
                        entry = {
                            "source": location, "original_path": item,
                            "original_url": value.get(key[:-5] + "_url") or value.get("pdf_url") or value.get("source_url", ""),
                            "type": "pdf", "in_zip": pdf_path.is_file(),
                        }
                        if entry["in_zip"]:
                            if resolved not in archived_paths:
                                archived_paths[resolved] = f"pdf/{len(archived_paths) + 1:03d}_{pdf_path.name}"
                                zf.write(pdf_path, archived_paths[resolved])
                            entry["local_path"] = archived_paths[resolved]
                        else:
                            entry["note"] = "原文路径不存在，未打包；须补取核实"
                        sources_manifest.append(entry)
                    elif isinstance(item, (dict, list)):
                        archive_pdfs(item, f"{location}.{key}")
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    archive_pdfs(item, f"{location}[{index}]")

        archive_pdfs(raw_data, "raw_data")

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
    for product in data.get("products") or []:
        if not isinstance(product, dict):
            continue
        epar_url = product.get("epar_url", "")
        if isinstance(epar_url, str) and epar_url.startswith("http"):
            return epar_url
    
    # articles 列表里找
    for article in data.get("articles") or []:
        if not isinstance(article, dict):
            continue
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
        "  report*.md     — 完整报告正文快照（与对应Word正文相同）",
        "  sources.zip    — 原始返回数据与已取得原文压缩包",
        "  README.txt     — 本文件",
        "",
        "sources.zip 内含以下文件（请用 ZIP 工具解压）：",
        "  raw_data.json      — 全部来源完整输入快照（包括未列出的新增来源）",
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
        "  pdf/*.pdf           — 各数据源已取得的 PDF（如有）",
        "  sources.json        — URL ↔ 本地路径对照表",
        "  注意：缺失原文将在清单中标记 in_zip=false；未取得文件不代表已验证。",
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
        "📦 原始返回数据与已取得的PDF打包至 "
    )
    p_note.add_run("sources.zip").bold = True
    p_note.add_run(
        "，请在报告同级目录解压查阅。未取得原文见sources.json缺失记录。"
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
    for source_name, source_value in raw_data.items():
        data = source_value if isinstance(source_value, dict) else {"status": "结构异常"}

        row = table.add_row().cells
        row[0].text = source_name
        row[1].text = _status_emoji(data.get("status", "")) + " " + (data.get("status", "") or "未知")[:25]

        # PDF 列
        pdf_info = _get_pdf_status(data)
        row[2].text = pdf_info

        # 原始资料列（JSON URL 或文件名）
        url = _extract_first_url(data)
        row[3].text = f"raw_data.json → {source_name}\n{url or str(data.get('note', ''))}"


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
    """Report actual file availability without treating extraction as verification."""
    paths = set()

    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.endswith("_path") and isinstance(item, str) and item.lower().endswith(".pdf"):
                    paths.add(item)
                elif isinstance(item, (dict, list)):
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(data)
    if not paths:
        return "—（未记录本地PDF）"
    available = sum(Path(path).is_file() for path in paths)
    return f"本地文件 {available}/{len(paths)}（内容待核对）"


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
    in_code = False

    for line in lines:
        line = line.rstrip()
        if line.lstrip().startswith("```"):
            if table_rows:
                _parse_and_add_table(doc, table_rows)
                table_rows = []
                in_table = False
            in_code = not in_code
            continue
        if in_code:
            doc.add_paragraph(line)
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

        if re.match(r"^[-*_]{3,}$", line):
            continue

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
            run = p.add_run(line[1:].lstrip())
            run.italic = True
        elif "**" in line:
            _add_bold_paragraph(doc, line)
        elif not line.strip():
            doc.add_paragraph()
        else:
            doc.add_paragraph(line)

    if table_rows:
        _parse_and_add_table(doc, table_rows)


def _split_table_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line)]


def _table_cells(table_rows: list[str]) -> list[list[str]]:
    if len(table_rows) < 2:
        return []
    divider = _split_table_row(table_rows[1])
    if not divider or not all(re.fullmatch(r":?-{3,}:?", cell) for cell in divider):
        return []
    rows = [_split_table_row(table_rows[0]), *[_split_table_row(row) for row in table_rows[2:]]]
    # Retain surplus cells as well as empty cells; never silently shift or drop data.
    columns = max(len(row) for row in rows)
    return [row + [""] * (columns - len(row)) for row in rows]


def _parse_and_add_table(doc: Document, table_rows: list):
    rows = _table_cells(table_rows)
    if not rows:
        for line in table_rows:
            doc.add_paragraph(line)
        return
    header, *data_rows = rows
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
                    value = str(v)
                    preview = value[:200] + ("……【摘要截断，完整内容见raw_data.json】" if len(value) > 200 else "")
                    p.add_run(f"{k}：{preview}\n")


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
    errors: dict[str, str] = field(default_factory=dict)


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
    if not formats or set(formats) - {"docx", "pdf"}:
        raise ValueError("formats须包含docx或pdf")

    result = ReportOutput(output_dir=Path(config.OUTPUT_DIR))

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
        result.output_dir = docx_path.parent
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_drug = _safe_drug_filename(drug_name)
        result.output_dir = config.OUTPUT_DIR / f"{safe_drug}_{timestamp}"
        result.output_dir.mkdir(parents=True, exist_ok=True)
        result.zip_path = result.output_dir / "sources.zip"
        _create_sources_zip(drug_name, raw_data, result.zip_path, excel_path)
        (result.output_dir / "report.md").write_text(markdown_content, encoding="utf-8")
        _write_readme(drug_name, raw_data, result.output_dir)

    if "pdf" in formats:
        from report_renderer_html import HTMLReportRenderer

        renderer = HTMLReportRenderer()
        report_data = _build_report_data(drug_name, raw_data, markdown_content)
        html_content = renderer.render(report_data, citations=citations)
        pdf_path = result.output_dir / "report.pdf"
        try:
            renderer.to_pdf(html_content, pdf_path)
            if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
                raise RuntimeError("渲染器未写出非空PDF文件")
            result.pdf_path = pdf_path
        except Exception as e:
            result.errors["pdf"] = str(e)
            logger.warning(f"PDF生成失败: {e}")
            if result.docx_path is None:
                raise RuntimeError(f"请求的PDF报告生成失败: {e}") from e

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
    chapters = []
    current_chapter = {"number": "", "title": "", "content": "", "content_format": "markdown"}
    in_code = False
    for line in markdown_content.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if line.startswith("## ") and not in_code:
            if current_chapter["content"].strip() or current_chapter["title"]:
                chapters.append(current_chapter)
            title = line[3:].strip()
            num_match = re.match(r"^(\d+)[.、\s]\s*", title)
            num = int(num_match.group(1)) if num_match else ""
            if num_match:
                title = title[num_match.end():]
            current_chapter = {"number": num, "title": title, "content": "", "content_format": "markdown"}
        else:
            current_chapter["content"] += line + "\n"
    if current_chapter["content"].strip() or current_chapter["title"]:
        chapters.append(current_chapter)
    return chapters
