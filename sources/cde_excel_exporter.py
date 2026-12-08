"""
sources/cde_excel_exporter.py
=============================
CDE 数据 Excel 导出模块

将 CDE 公示平台查询到的数据（临床试验 + 参比制剂）导出为专业格式 Excel 文件。
双 Sheet 结构：
  - Sheet1 "临床试验"：trial_id, title, status, enrollment, sponsor, start_date, completion_date
  - Sheet2 "参比制剂"：drug_name, dosage_form, specification, holder, approval_date, is_ref_listed

特性：
  - openpyxl 专业样式（深蓝表头、交替行色、日期格式化）
  - openpyxl 不可用时自动降级为 CSV
  - 列宽自适应（最小12，最大40）
  - 性能 < 3s / 100 rows
"""

import os
import csv
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

BASE_SOURCES_DIR = Path("sources")

HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
DATA_FONT = Font(name="微软雅黑", size=10)
ALT_ROW_FILL = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style='thin', color='D9D9D9'),
    right=Side(style='thin', color='D9D9D9'),
    top=Side(style='thin', color='D9D9D9'),
    bottom=Side(style='thin', color='D9D9D9'),
)
CENTER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT_ALIGN = Alignment(horizontal="left", vertical="center", wrap_text=True)
RIGHT_ALIGN = Alignment(horizontal="right", vertical="center")

TRIALS_HEADERS = ["试验编号", "试验名称", "试验状态", "计划入组", "申办者", "开始日期", "完成日期"]
REFLISTED_HEADERS = ["药品名称", "剂型", "规格", "持证商", "批准日期", "是否参比制剂"]

TRIALS_FIELDS = ["trial_id", "title", "status", "enrollment", "sponsor", "start_date", "completion_date"]
REFLISTED_FIELDS = ["drug_name", "dosage_form", "specification", "holder", "approval_date", "is_ref_listed"]


def _apply_header_style(cell) -> None:
    cell.fill = HEADER_FILL
    cell.font = HEADER_FONT
    cell.alignment = CENTER_ALIGN
    cell.border = THIN_BORDER


def _apply_data_style(row_idx: int, cell, is_numeric: bool = False) -> None:
    cell.font = DATA_FONT
    cell.border = THIN_BORDER
    if row_idx % 2 == 0:
        cell.fill = ALT_ROW_FILL
    if is_numeric:
        cell.alignment = RIGHT_ALIGN
    else:
        cell.alignment = LEFT_ALIGN


def _format_date(value: Any) -> str:
    if not value:
        return ""
    s = str(value).strip()
    if len(s) >= 10:
        return s[:10]
    return s


def _format_is_ref_listed(value: Any) -> str:
    if value is True or value == "True" or value == "true" or value == 1 or value == "是":
        return "✓ 是"
    return "✗ 否"


def _auto_adjust_width(ws, min_width: int = 12, max_width: int = 40) -> None:
    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for row in ws.iter_rows(min_col=col_idx, max_col=col_idx):
            for cell in row:
                if cell.value:
                    val_len = 0
                    for ch in str(cell.value):
                        val_len += 2 if ord(ch) > 127 else 1
                    if val_len > max_len:
                        max_len = val_len
        adjusted = min(max(max_len + 3, min_width), max_width)
        ws.column_dimensions[col_letter].width = adjusted


def _extract_trials_records(trials_data: Dict) -> List[Dict]:
    records = []
    if not trials_data or not isinstance(trials_data, dict):
        return records
    raw = trials_data.get("registrations", trials_data.get("records", trials_data.get("results", trials_data.get("data", []))))
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                record = {}
                for field in TRIALS_FIELDS:
                    v = item.get(field, "")
                    if field in ("enrollment",) and v:
                        try:
                            v = int(v)
                        except (ValueError, TypeError):
                            pass
                    record[field] = v
                if record.get("trial_id") or record.get("title"):
                    records.append(record)
    return records


def _extract_reflisted_records(reflisted_data: Dict) -> List[Dict]:
    records = []
    if not reflisted_data or not isinstance(reflisted_data, dict):
        return records
    raw = reflisted_data.get("reference_drugs", reflisted_data.get("records", reflisted_data.get("results", reflisted_data.get("data", []))))
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                record = {}
                for field in REFLISTED_FIELDS:
                    v = item.get(field, "")
                    record[field] = v
                if record.get("drug_name"):
                    records.append(record)
    return records


def _create_trials_sheet(wb: Workbook, trials_records: List[Dict]) -> None:
    ws = wb.create_sheet(title="临床试验", index=0)
    for col_idx, header in enumerate(TRIALS_HEADERS, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        _apply_header_style(cell)
    numeric_fields = {"enrollment"}
    for row_idx, record in enumerate(trials_records, 2):
        for col_idx, field in enumerate(TRIALS_FIELDS, 1):
            value = record.get(field, "")
            if field in ("start_date", "completion_date"):
                value = _format_date(value)
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            _apply_data_style(row_idx, cell, is_numeric=(field in numeric_fields))
    ws.freeze_panes = "A2"
    _auto_adjust_width(ws)


def _create_reflisted_sheet(wb: Workbook, reflisted_records: List[Dict]) -> None:
    ws = wb.create_sheet(title="参比制剂", index=1)
    for col_idx, header in enumerate(REFLISTED_HEADERS, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        _apply_header_style(cell)
    for row_idx, record in enumerate(reflisted_records, 2):
        for col_idx, field in enumerate(REFLISTED_FIELDS, 1):
            value = record.get(field, "")
            if field == "approval_date":
                value = _format_date(value)
            elif field == "is_ref_listed":
                value = _format_is_ref_listed(value)
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            _apply_data_style(row_idx, cell)
    ws.freeze_panes = "A2"
    _auto_adjust_width(ws)


def _fallback_csv_export(trials_records: List[Dict], reflisted_records: List[Dict], drug_name: str, output_dir: Path) -> str:
    safe_name = drug_name.replace("/", "_").replace("\\", "_").replace(":", "_").replace("*", "_").replace("?", "_").replace('"', "_").replace("<", "_").replace(">", "_").replace("|", "_").strip()
    paths = []
    if trials_records:
        csv_path = output_dir / f"{safe_name}_cde_trials.csv"
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=TRIALS_HEADERS)
            writer.writeheader()
            for rec in trials_records:
                row = {TRIALS_HEADERS[i]: rec.get(TRIALS_FIELDS[i], "") for i in range(len(TRIALS_FIELDS))}
                row["开始日期"] = _format_date(row.get("开始日期", ""))
                row["完成日期"] = _format_date(row.get("完成日期", ""))
                writer.writerow(row)
        paths.append(str(csv_path))
        logger.info(f"[Excel] ⚠ openpyxl不可用，已降级为CSV: {csv_path.name}")
    if reflisted_records:
        csv_path = output_dir / f"{safe_name}_cde_reflisted.csv"
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=REFLISTED_HEADERS)
            writer.writeheader()
            for rec in reflisted_records:
                row = {REFLISTED_HEADERS[i]: rec.get(REFLISTED_FIELDS[i], "") for i in range(len(REFLISTED_FIELDS))}
                row["批准日期"] = _format_date(row.get("批准日期", ""))
                row["是否参比制剂"] = _format_is_ref_listed(row.get("是否参比制剂", ""))
                writer.writerow(row)
        paths.append(str(csv_path))
        logger.info(f"[Excel] ⚠ openpyxl不可用，已降级为CSV: {csv_path.name}")
    return "; ".join(paths)


def export_cde_to_excel(
    trials_data: Optional[Dict[str, Any]] = None,
    reflisted_data: Optional[Dict[str, Any]] = None,
    drug_name: str = "",
    output_dir: Optional[Path] = None,
) -> str:
    """
    导出 CDE 数据到 Excel 文件

    Args:
        trials_data: CDE临床试验查询结果（来自 sources/cde_trials/{drug}.json）
        reflisted_data: CDE参比制剂数据（来自 sources/cde_reflisted/{drug}.json）
        drug_name: 药品名称
        output_dir: 输出目录（默认 sources/cde/）

    Returns:
        生成的文件路径

    Raises:
        Exception: 如果 openpyxl 不可用且 CSV 降级也失败
    """
    t_start = datetime.now()
    safe_name = drug_name.replace("/", "_").replace("\\", "_").replace(":", "_").replace("*", "_").replace("?", '_').replace('"', "_").replace("<", "_").replace(">", "_").replace("|", "_").strip() or "unknown"

    if output_dir is None:
        output_dir = BASE_SOURCES_DIR / "cde"
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    trials_records = _extract_trials_records(trials_data or {})
    reflisted_records = _extract_reflisted_records(reflisted_data or {})

    if not trials_records and not reflisted_records:
        logger.warning(f"[Excel] ⚠ 无数据可导出 | drug={drug_name}")
        return ""

    if not OPENPYXL_AVAILABLE:
        logger.warning("[Excel] ⚠ openpyxl 未安装，降级为 CSV 格式")
        return _fallback_csv_export(trials_records, reflisted_records, drug_name, output_dir)

    try:
        wb = Workbook()
        wb.remove(wb.active)

        if trials_records:
            _create_trials_sheet(wb, trials_records)
        if reflisted_records:
            _create_reflisted_sheet(wb, reflisted_records)

        filepath = output_dir / f"{safe_name}_cde_data.xlsx"
        wb.save(str(filepath))

        file_size_kb = filepath.stat().st_size / 1024
        elapsed_ms = (datetime.now() - t_start).total_seconds() * 1000

        logger.info(
            f"[Excel] ✓ {filepath.name} 已生成 ({file_size_kb:.1f}KB) | "
            f"临床试验={len(trials_records)}条 | 参比制剂={len(reflisted_records)}条 | "
            f"耗时={elapsed_ms:.0f}ms"
        )
        return str(filepath)

    except Exception as e:
        logger.error(f"[Excel] ✗ Excel生成失败，尝试CSV降级: {e}")
        return _fallback_csv_export(trials_records, reflisted_records, drug_name, output_dir)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    sample_trials = {
        "registrations": [
            {"trial_id": "CTR20230001", "title": "布洛芬缓释胶囊生物等效性试验", "status": "进行中",
             "enrollment": 48, "sponsor": "某某药业股份有限公司", "start_date": "2023-06-15",
             "completion_date": "2024-12-31"},
            {"trial_id": "CTR20230002", "title": "布洛芬片人体生物利用度研究", "status": "已完成",
             "enrollment": 36, "sponsor": "某某制药有限公司", "start_date": "2023-03-01",
             "completion_date": "2023-09-30"},
            {"trial_id": "CTR20230003", "title": "布洛芬口服混悬液I期临床", "status": "招募中",
             "enrollment": 60, "sponsor": "某研究院", "start_date": "2024-01-10",
             "completion_date": ""},
        ]
    }

    sample_reflisted = {
        "reference_drugs": [
            {"drug_name": "布洛芬缓释胶囊", "dosage_form": "缓释胶囊", "specification": "0.3g",
             "holder": "Abbott Laboratories（雅培制药）", "approval_date": "1995-01-01",
             "is_ref_listed": True},
            {"drug_name": "布洛芬片", "dosage_form": "片剂", "specification": "0.2g",
             "holder": "某国内药企", "approval_date": "2000-05-15",
             "is_ref_listed": False},
            {"drug_name": "布洛芬软胶囊", "dosage_form": "软胶囊", "specification": "0.2g",
             "holder": "另一制药公司", "approval_date": "2010-08-20",
             "is_ref_listed": True},
        ]
    }

    result = export_cde_to_excel(sample_trials, sample_reflisted, "ibuprofen")
    print(f"\n[OK] Export result: {result}")
