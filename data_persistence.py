"""
data_persistence.py — 数据持久化框架

将所有数据源查询结果保存到本地文件系统，支持：
- JSON 数据自动序列化保存
- PDF 文件存储
- 元数据索引生成
- README.md 索引自动更新

目录结构：
  sources_output/
  ├── {datasource_id}/
  │   └── {drug_name}_{datasource_id}.json
  ├── metadata/
  │   └── {task_id}_metadata.json
  ├── reports/
  │   ├── {task_id}_llm_report.md
  │   └── {task_id}_standard_report.md
  └── README.md
"""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from logging_config import get_logger

logger = get_logger(__name__)

_DEFAULT_BASE_DIR = Path(__file__).parent / "sources_output"

_SUBDIRS = [
    "cde_trials",
    "cde_reflisted",
    "fda_drugs",
    "fda_guidance",
    "ema",
    "pmda",
    "nmpa",
    "pubmed",
    "dailymed",
    "fda_review",
    "ich_m13a",
    "cde_yzxpj",
    "metadata",
    "reports",
]

_FORBIDDEN_CHARS = set('\\ / : * ? " < > |')


def _safe_filename(name: str, max_length: int = 200) -> str:
    safe = "".join(c for c in name if c not in _FORBIDDEN_CHARS)
    return safe.strip()[:max_length] or "_unknown"


def ensure_sources_dir(base_dir: Optional[Path] = None) -> Path:
    if base_dir is None:
        base_dir = _DEFAULT_BASE_DIR
    base_dir = Path(base_dir)
    base_dir.mkdir(parents=True, exist_ok=True)
    for subdir in _SUBDIRS:
        (base_dir / subdir).mkdir(exist_ok=True)
    logger.info(f"数据持久化目录已就绪: {base_dir}")
    return base_dir


def save_json_data(
    datasource_id: str,
    drug_name: str,
    data: Any,
    base_dir: Optional[Path] = None,
) -> Optional[Path]:
    try:
        if base_dir is None:
            base_dir = _DEFAULT_BASE_DIR
        base_dir = Path(base_dir)
        ds_dir = base_dir / datasource_id
        ds_dir.mkdir(parents=True, exist_ok=True)

        safe_name = _safe_filename(drug_name)
        filename = f"{safe_name}_{datasource_id}.json"
        filepath = ds_dir / filename

        json_str = json.dumps(data, indent=2, ensure_ascii=False, default=str)
        filepath.write_text(json_str, encoding="utf-8")

        size_kb = len(json_str.encode("utf-8")) / 1024
        logger.info(f"数据已持久化 | datasource={datasource_id} | drug={drug_name} | path={filepath} | size={size_kb:.1f}KB")
        return filepath
    except Exception as e:
        logger.error(f"数据持久化失败 | datasource={datasource_id} | drug={drug_name} | error={e}")
        return None


def save_pdf_file(
    datasource_id: str,
    drug_name: str,
    pdf_content: Any,
    filename: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Optional[Path]:
    try:
        if base_dir is None:
            base_dir = _DEFAULT_BASE_DIR
        base_dir = Path(base_dir)
        ds_dir = base_dir / datasource_id
        ds_dir.mkdir(parents=True, exist_ok=True)

        safe_name = _safe_filename(drug_name)
        if filename is None:
            filename = f"{safe_name}_{datasource_id}.pdf"
        filepath = ds_dir / filename

        if isinstance(pdf_content, (bytes, bytearray)):
            filepath.write_bytes(bytes(pdf_content))
        elif isinstance(pdf_content, str):
            src = Path(pdf_content)
            if src.is_file():
                shutil.copy2(src, filepath)
            else:
                filepath.write_bytes(pdf_content.encode("utf-8"))
        else:
            raise TypeError(f"不支持的 pdf_content 类型: {type(pdf_content)}")

        logger.info(f"PDF 已保存 | datasource={datasource_id} | drug={drug_name} | path={filepath}")
        return filepath
    except Exception as e:
        logger.error(f"PDF 保存失败 | datasource={datasource_id} | drug={drug_name} | error={e}")
        return None


def save_metadata(
    task_id: str,
    drug_name: str,
    stats: dict,
    base_dir: Optional[Path] = None,
) -> Optional[Path]:
    try:
        if base_dir is None:
            base_dir = _DEFAULT_BASE_DIR
        base_dir = Path(base_dir)
        meta_dir = base_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)

        metadata = {
            "task_id": task_id,
            "drug_name": drug_name,
            "timestamp": datetime.now().isoformat(),
            "datasources": stats.get("datasources", {}),
            "file_paths": stats.get("file_paths", {}),
            "statistics": {
                "total_datasources": stats.get("total_datasources", 0),
                "success_count": stats.get("success_count", 0),
                "error_count": stats.get("error_count", 0),
                "total_size_kb": stats.get("total_size_kb", 0),
                "pipeline_duration_s": stats.get("pipeline_duration_s", 0),
            },
        }

        filepath = meta_dir / f"{task_id}_metadata.json"
        json_str = json.dumps(metadata, indent=2, ensure_ascii=False, default=str)
        filepath.write_text(json_str, encoding="utf-8")

        logger.info(f"元数据已保存 | task_id={task_id} | path={filepath}")
        return filepath
    except Exception as e:
        logger.error(f"元数据保存失败 | task_id={task_id} | error={e}")
        return None


def get_source_path(
    datasource_id: str,
    drug_name: str,
    ext: str = "json",
    base_dir: Optional[Path] = None,
) -> Path:
    if base_dir is None:
        base_dir = _DEFAULT_BASE_DIR
    base_dir = Path(base_dir)
    safe_name = _safe_filename(drug_name)
    return base_dir / datasource_id / f"{safe_name}_{datasource_id}.{ext}"


def read_json_data(
    datasource_id: str,
    drug_name: str,
    base_dir: Optional[Path] = None,
) -> Optional[Any]:
    try:
        filepath = get_source_path(datasource_id, drug_name, "json", base_dir)
        if not filepath.exists():
            return None
        return json.loads(filepath.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"读取 JSON 失败 | datasource={datasource_id} | drug={drug_name} | error={e}")
        return None


def read_text_file(filepath: str) -> Optional[str]:
    try:
        p = Path(filepath)
        if not p.exists():
            return None
        return p.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"读取文本文件失败 | path={filepath} | error={e}")
        return None


def update_readme_index(base_dir: Optional[Path] = None) -> Optional[Path]:
    try:
        if base_dir is None:
            base_dir = _DEFAULT_BASE_DIR
        base_dir = Path(base_dir)
        meta_dir = base_dir / "metadata"

        entries = []
        if meta_dir.exists():
            for f in sorted(meta_dir.glob("*_metadata.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:10]:
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    entries.append(data)
                except Exception:
                    pass

        lines = [
            "# PharmaIntel 数据持久化索引\n",
            f"> 最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
            "",
            "## 最近 10 次查询记录\n",
            "| 时间 | 药品名 | Task ID | 数据源数 | 成功/失败 |",
            "|------|--------|---------|----------|-----------|",
        ]

        for entry in entries:
            ts = entry.get("timestamp", "-")[:19].replace("T", " ")
            dn = entry.get("drug_name", "-")
            tid = entry.get("task_id", "-")
            stat = entry.get("statistics", {})
            total = stat.get("total_datasources", 0)
            ok = stat.get("success_count", 0)
            err = stat.get("error_count", 0)
            lines.append(f"| {ts} | {dn} | {tid} | {total} | {ok}/{err} |")

        if not entries:
            lines.append("| *(暂无记录)* | | | | |")

        lines.extend([
            "",
            "---",
            "\n*由 PharmaIntel 数据持久化框架自动生成*\n",
        ])

        readme_path = base_dir / "README.md"
        readme_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info(f"README 索引已更新 | path={readme_path} | 记录数={len(entries)}")
        return readme_path
    except Exception as e:
        logger.error(f"README 索引更新失败 | error={e}")
        return None
