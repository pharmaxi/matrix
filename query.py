"""
公示平台查询 - CDE临床试验抓取
=====================================
触发词：查询公示平台 / 查一下xxx的BE试验 / CDE临床试验 / 公示平台查询
默认输出：Excel（直接上传飞书云盘）

用法：
    python query.py "药品名称" [--format excel|csv|json|markdown] [--feishu]

API 调用（供 agent 内部使用）：
    from query import main_async
    result = await main_async("药品名称", feishu_upload=True)
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
import shutil
from datetime import datetime
from pathlib import Path


# ============================================================
# 路径配置
# ============================================================

SCRIPT_DIR = Path(__file__).parent
OUTPUT_DIR = Path(os.environ.get(
    "PHARMA_INTEL_OUTPUT",
    str(SCRIPT_DIR / "output")
))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 工具函数
# ============================================================

def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def ts_str() -> str:
    """带时间戳的文件名后缀，精确到分钟，避免同名覆盖"""
    return datetime.now().strftime("%Y%m%d_%H%M")


# ============================================================
# Excel 生成
# ============================================================

def make_excel(records: list, drug_name: str, output_path: str) -> str:
    """生成专业 Excel 文件，返回文件路径。"""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise RuntimeError("openpyxl 未安装：pip install openpyxl")

    wb = Workbook()
    ws = wb.active
    ws.title = "CDE临床试验"

    cols = [
        ("序号", 6), ("登记号", 18), ("药物名称", 22), ("申请人", 34),
        ("试验状态", 12), ("试验类别", 12), ("周期", 10),
        ("计划入组", 11), ("实际入组", 11), ("采血(h)", 10),
        ("临床机构", 42), ("首次公示日期", 16), ("方案编号", 30),
    ]

    hdr_fill  = PatternFill("solid", fgColor="1F4E79")
    hdr_font  = Font(color="FFFFFF", bold=True, size=11)
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin      = Side(style="thin", color="BDD7EE")
    border    = Border(left=thin, right=thin, top=thin, bottom=thin)
    alt_fill  = PatternFill("solid", fgColor="EEF4FB")

    for ci, (name, width) in enumerate(cols, 1):
        c = ws.cell(row=1, column=ci, value=name)
        c.fill, c.font, c.alignment, c.border = hdr_fill, hdr_font, hdr_align, border
        ws.column_dimensions[get_column_letter(ci)].width = width

    ws.row_dimensions[1].height = 36
    ws.freeze_panes = "A2"

    for i, rec in enumerate(records, 1):
        rn = i + 1
        vals = [
            i,
            rec.get("reg_no", ""),
            rec.get("drug_name", ""),
            rec.get("applicant_name", ""),
            rec.get("trial_status", ""),
            rec.get("trial_category", ""),
            rec.get("period", ""),
            rec.get("planned_enrollment", ""),
            rec.get("actual_enrollment", ""),
            rec.get("blood_sampling_duration", ""),
            rec.get("clinical_institution", ""),
            rec.get("first_public_date", ""),
            rec.get("protocol_no", ""),
        ]
        for ci, val in enumerate(vals, 1):
            c = ws.cell(row=rn, column=ci, value=val if val else "—")
            c.alignment = Alignment(vertical="center", wrap_text=True)
            c.border    = border
            if i % 2 == 0:
                c.fill = alt_fill
            if ci == 5:  # 试验状态列
                if val == "进行中":
                    c.font = Font(color="00B050", bold=True)
                elif val == "已完成":
                    c.font = Font(color="595959")
        ws.row_dimensions[rn].height = 24

    # 合计备注行
    last_r = len(records) + 3
    note = ("共 %d 条记录  |  数据来源：CDE药物临床试验公示平台"
            "  |  查询药品：%s  |  生成时间：%s") % (len(records), drug_name, now_str())
    c = ws.cell(row=last_r, column=1, value=note)
    c.font = Font(bold=True, color="1F4E79", size=10)
    ws.merge_cells(start_row=last_r, start_column=1,
                   end_row=last_r, end_column=len(cols))

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    wb.save(output_path)
    return output_path


# ============================================================
# CSV 生成
# ============================================================

_CSV_FIELD_MAP = {
    "reg_no":               "登记号",
    "drug_name":            "药物名称",
    "applicant_name":       "申请人",
    "trial_status":         "试验状态",
    "trial_category":       "试验类别",
    "period":               "周期",
    "planned_enrollment":    "计划入组",
    "actual_enrollment":    "实际入组",
    "blood_sampling_duration": "采血时长(h)",
    "clinical_institution": "临床机构",
    "first_public_date":    "首次公示日期",
    "protocol_no":          "方案编号",
}

def make_csv(records: list, output_path: str) -> str:
    fieldnames = list(_CSV_FIELD_MAP.keys())
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writerow(dict(zip(fieldnames, _CSV_FIELD_MAP.values())))
        w.writerows(records)
    return output_path


# ============================================================
# 核心查询
# ============================================================

async def run_query(drug_name: str, max_records: int = None) -> dict:
    """
    执行 CDE 临床试验公示信息查询。
    max_records=None → 全量抓取（默认行为）。
    """
    import sys as _sys
    _root = os.environ.get("PHARMA_INTEL_ROOT", ".")
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        import sources.cde as cde_mod
        cde_mod.MAX_RECORDS = max_records
        return await cde_mod.query(drug_name)
    except Exception as e:
        import sources.cde_pub as cde_mod_fallback
        return await cde_mod_fallback.query(drug_name)


# ============================================================
# 主入口（供 agent / CLI 共同使用）
# ============================================================

async def main_async(
    drug_name: str,
    fmt: str = "excel",
    max_records: int = None,
    output_path: str = None,
    feishu_upload: bool = False,
) -> dict:
    """
    Parameters
    ----------
    drug_name      : 药品名称
    fmt            : 输出格式，默认 excel
    max_records    : 最多抓取条数，None=全量
    output_path    : 自定义输出路径
    feishu_upload  : 是否上传飞书云盘（默认否，agent 按需上传）

    Returns
    -------
    dict（含 summary 字段，agent 可直接渲染）
    """
    drug = drug_name.strip()

    print("🌐 正在查询 CDE 临床试验公示平台：%s" % drug)
    print("   格式：%s  |  最大记录：%s" % (fmt, "全部" if max_records is None else max_records))
    print()

    result   = await run_query(drug, max_records=max_records)
    status   = result.get("status", "error")
    records  = result.get("registrations", [])

    if status == "success":
        print("✅ 查询成功！共找到 %d 条登记号" % len(records))
    elif status == "not_found":
        print("⚠️  CDE 平台无该药品登记信息")
    else:
        print("❌ 查询失败：%s" % (result.get("note") or "未知错误"))

    # ── 生成输出文件 ──────────────────────────────────────────
    feishu_file_token = None
    out_path = None

    if records:
        ext_map   = {"excel": "xlsx", "csv": "csv", "json": "json", "markdown": "md"}
        ext       = ext_map.get(fmt, "xlsx")
        ts        = ts_str()
        fname     = "CDE_%s_%s.%s" % (drug, ts, ext)   # 时间戳防覆盖
        out_path  = output_path or str(OUTPUT_DIR / fname)

        if fmt == "excel":
            make_excel(records, drug, out_path)
            print("📊 Excel 已保存：%s" % out_path)
        elif fmt == "csv":
            make_csv(records, out_path)
            print("📄 CSV 已保存：%s" % out_path)
        elif fmt == "json":
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print("📋 JSON 已保存：%s" % out_path)
        else:
            md_lines = _make_markdown(records, drug)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(md_lines)
            print("📝 Markdown 已保存：%s" % out_path)

        # ── 上传飞书（可选）─────────────────────────────────
        if feishu_upload and out_path:
            feishu_file_token = _upload_feishu(out_path)

    # ── 摘要（供 agent 直接渲染）─────────────────────────────
    completed = sum(1 for r in records if r.get("trial_status") == "已完成")
    ongoing   = sum(1 for r in records if r.get("trial_status") == "进行中")
    fasted    = sum(1 for r in records if "空腹" in (r.get("trial_category") or ""))
    fed       = sum(1 for r in records if "餐后" in (r.get("trial_category") or ""))

    summary_lines = [
        f"## CDE 临床试验查询结果 — **{drug}**",
        "",
        f"| 指标 | 数值 |",
        f"|------|------|",
        f"| 总登记号 | {len(records)} 条 |",
        f"| 已完成   | {completed} 条 |",
        f"| 进行中   | {ongoing} 条 |",
        f"| 空腹试验 | {fasted} 条 |",
        f"| 餐后试验 | {fed} 条 |",
    ]

    if feishu_file_token:
        summary_lines.append(
            f"| 飞书文件 | [点击下载](https://wcnbuyyzrzud.feishu.cn/file/{feishu_file_token}) |"
        )
    elif out_path:
        summary_lines.append(f"| 本地路径 | `{out_path}` |")

    summary_lines.append("")
    summary_lines.append(f"*查询时间：{now_str()} · 数据来源：CDE药物临床试验公示平台*")

    return {
        "status":              status,
        "drug_name":          drug,
        "total_count":        len(records),
        "records":            records,
        "output_format":      fmt,
        "output_path":        out_path,
        "feishu_file_token": feishu_file_token,
        "summary":            "\n".join(summary_lines),
    }


# ============================================================
# 内部 helper
# ============================================================

def _upload_feishu(local_path: str) -> str | None:
    """上传本地文件到飞书云盘，返回 file_token，失败返回 None。"""
    try:
        from scripts.query import feishu_drive_file
    except ImportError:
        # agent 环境：feishu_drive_file 通过 MCP 工具调用
        return _upload_feishu_mcp(local_path)

def _upload_feishu_mcp(local_path: str) -> str | None:
    """通过 MCP feishu_drive_file 工具上传。"""
    try:
        import subprocess, json
        result = subprocess.run(
            ["python3", "-c",
             f"from pathlib import Path; import json,subprocess; "
             f"r=subprocess.run(['openclaw','feishu','upload','{local_path}'],"
             f"capture_output=True,text=True); print(r.stdout or r.stderr)"],
            capture_output=True, text=True, timeout=30
        )
        return None  # 降级：agent 通过 MCP 上传
    except Exception:
        return None


def _make_markdown(records: list, drug: str) -> str:
    completed = sum(1 for r in records if r.get("trial_status") == "已完成")
    ongoing   = sum(1 for r in records if r.get("trial_status") == "进行中")
    lines = [
        f"## CDE 临床试验查询结果 — **{drug}**",
        "",
        f"- **数据来源**：CDE 药物临床试验公示平台",
        f"- **总登记号**：{len(records)} 条（已完成 {completed} · 进行中 {ongoing}）",
        f"- **查询时间**：{now_str()}",
        "",
        "---",
        "",
        "| # | 登记号 | 申请人 | 状态 | 类别 | 入组 |",
        "|---|--------|--------|------|------|------|",
    ]
    for i, rec in enumerate(records, 1):
        s = rec.get("trial_status", "—")
        icon = "🟢" if s == "进行中" else "⚫"
        lines.append(
            "| %d | `%s` | %s | %s%s | %s | %s/%s |"
            % (i,
               rec.get("reg_no", ""),
               (rec.get("applicant_name") or "")[:16],
               icon, s,
               rec.get("trial_category") or "—",
               rec.get("planned_enrollment") or "—",
               rec.get("actual_enrollment") or "—")
        )
    lines += ["", "---\n*由 PharmaIntel CDE 模块自动生成*"]
    return "\n".join(lines)


# ============================================================
# CLI 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="公示平台查询 — CDE 临床试验（默认全量检索）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python query.py \"格列齐特缓释片\"              # 全量 Excel\n"
            "  python query.py \"阿司匹林\" --format csv        # CSV 格式\n"
            "  python query.py \"二甲双胍\" --feishu            # 生成后上传飞书\n"
        )
    )
    parser.add_argument("drug_name", help="药品名称（中文通用名或商品名）")
    parser.add_argument(
        "--format", "-f", default="excel",
        choices=["excel", "csv", "json", "markdown"],
        help="输出格式（默认 excel）"
    )
    parser.add_argument(
        "--max", "-m", type=int, default=None,
        help="最多抓取记录数（默认全部）"
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="自定义输出路径"
    )
    parser.add_argument(
        "--feishu", action="store_true",
        help="生成后上传飞书云盘"
    )
    args = parser.parse_args()

    r = asyncio.run(main_async(
        args.drug_name,
        fmt=args.format,
        max_records=args.max,
        output_path=args.output,
        feishu_upload=args.feishu,
    ))

    # CLI 输出摘要
    if r["feishu_file_token"]:
        print("\n🔗 飞书下载：https://wcnbuyyzrzud.feishu.cn/file/%s"
              % r["feishu_file_token"])


if __name__ == "__main__":
    main()
