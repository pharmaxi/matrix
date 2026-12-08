"""
parser/pdf_parser.py
==================== 【v3.0 增强】
统一 PDF 解析入口 — 增强版

核心改进（v3.0）：
  1. 解析成功率统计（success_count / total_count）
  2. 分类型异常捕获与详细错误日志
  3. 多策略表格提取，保留页/表/空单元格边界及每次失败
  4. 多模板支持（EMA SmPC / PMDA IF / FDA PSG / ICH M13A）

四级解析策略（按优先级，从高到低）：
  1. pdfplumber — 表格检测+文本提取，对药品PDF最优
  2. pypdf — 基础文本提取，备选
  3. 正则二进制提取（部分原始字符串候选，不证明完整读取）

对外接口：
  parse_pdf_bytes(pdf_bytes: bytes, doc_type: str = "") -> dict
      四级解析，返回结构化结果字典

  parse_pdf_file(pdf_path: str | Path, doc_type: str = "") -> dict
      从本地文件路径解析

  get_parse_success_rate() -> float
      返回全局解析成功率百分比

  reset_stats()
      重置统计计数器
"""

from __future__ import annotations

import logging
import io
import os
import re
import traceback
import zlib
from pathlib import Path
from typing import Any, Callable, Optional

import config

logger = logging.getLogger(__name__)

CACHE_DIR = getattr(config, "CACHE_DIR", Path(__file__).parent.parent / "cache")
MINERU_API_KEY = getattr(config, "MINERU_API_KEY", "")

# ── 全局解析统计 ────────────────────────────────────────
_success_count: int = 0
_total_count: int = 0
_progress_callback: Callable[..., Any] | None = None


def set_progress_callback(callback: Callable[..., Any] | None) -> None:
    """Set a process-local, source-free diagnostic callback, or clear it."""
    global _progress_callback
    if callback is not None and not callable(callback):
        raise TypeError("progress callback must be callable or None")
    _progress_callback = callback


def _progress(stage: str, **details: Any) -> None:
    """Diagnostics must never change extraction or expose document prose."""
    if _progress_callback is not None:
        try:
            _progress_callback(stage, **details)
        except Exception:
            logger.debug("[PDFParser] progress callback failed", exc_info=True)


def get_parse_success_rate() -> float:
    """返回当前全局解析成功率（百分比），无数据时返回 0.0"""
    global _total_count, _success_count
    if _total_count == 0:
        return 0.0
    return round((_success_count / _total_count) * 100, 2)


def reset_stats():
    """重置所有统计计数器"""
    global _success_count, _total_count
    _success_count = 0
    _total_count = 0
    logger.info("[PDFParser] 统计计数器已重置")


# ── 文件安全工具 ────────────────────────────────────────

def _sanitize_filename(filename: str) -> str:
    """清理文件名，防止路径遍历攻击"""
    filename = filename.replace("..", "").replace("/", "").replace("\\", "")
    filename = re.sub(r'[\x00-\x1f\x7f<>"|?*]', "", filename)
    if not filename or filename.startswith("."):
        filename = "_" + filename.lstrip(".")
    return filename or "unnamed"


def _is_path_safe(base_dir: Path, target_path: Path) -> bool:
    """检查目标路径是否在基础目录内（防止路径遍历）"""
    try:
        base_resolved = base_dir.resolve()
        target_resolved = target_path.resolve()
        return target_resolved.is_relative_to(base_resolved)
    except (ValueError, RuntimeError):
        return False


# ── 依赖可用性检查 ─────────────────────────────────────

def _check_mineru() -> bool:
    if not MINERU_API_KEY:
        return False
    try:
        import mineru
        return True
    except ImportError:
        return False


MINERU_AVAILABLE = _check_mineru()


def _check_pdfplumber() -> bool:
    try:
        import pdfplumber
        return True
    except ImportError:
        return False


PDFPLUMBER_AVAILABLE = _check_pdfplumber()


def _check_pypdf() -> bool:
    try:
        import pypdf
        return True
    except ImportError:
        return False


PYPDF_AVAILABLE = _check_pypdf()


# ════════════════════════════════════════════════════════════
# 层级零：MinerU API（最高优先级，高质量解析）
# ════════════════════════════════════════════════════════════

def _mineru_extract(pdf_bytes_or_path, doc_type: str = "") -> dict:
    """
    使用 MinerU API 进行高质量 PDF 解析

    MinerU 提供基于深度学习的 PDF 解析能力，特别适合：
      - 复杂版式的药品监管文档（EMA SmPC, PMDA IF）
      - 包含复杂表格的文档
      - 扫描件或图像型PDF

    Args:
        pdf_bytes_or_path: PDF 内容（bytes）或文件路径
        doc_type: 文档类型标识

    Returns:
        结构化解析结果字典，包含：
          - text: Markdown 格式文本
          - tables: 结构化表格数据
          - metadata: 元信息
          - markdown: 原始 Markdown 输出
    """
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "mineru"},
        "errors": [],
        "partial": False,
        "markdown": "",
    }

    if not MINERU_API_KEY:
        result["errors"].append({
            "type": "ConfigurationError",
            "message": "MinerU API Key 未配置",
        })
        logger.warning("[PDFParser] MinerU 未配置 API Key")
        return result

    try:
        import mineru
        from mineru import SingleFileMineruPipeline

        logger.info(f"[PDFParser] 开始 MinerU 解析 | 类型={doc_type}")

        if isinstance(pdf_bytes_or_path, bytes):
            tmp_path = tempfile_input(pdf_bytes_or_path)
            try:
                pipeline = SingleFileMineruPipeline(
                    api_key=MINERU_API_KEY,
                )
                mineru_result = pipeline.process(tmp_path)
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
        else:
            pipeline = SingleFileMineruPipeline(
                api_key=MINERU_API_KEY,
            )
            mineru_result = pipeline.process(str(pdf_bytes_or_path))

        if isinstance(mineru_result, dict):
            markdown_content = mineru_result.get("content", "") or mineru_result.get("markdown", "")

            result["markdown"] = markdown_content
            result["text"] = _convert_markdown_to_text(markdown_content)

            tables_data = mineru_result.get("tables", [])
            if tables_data and isinstance(tables_data, list):
                processed_tables = []
                for table in tables_data:
                    if isinstance(table, (list, dict)):
                        cleaned = _normalize_mineru_table(table)
                        if cleaned:
                            processed_tables.append(cleaned)
                result["tables"] = processed_tables

            meta = mineru_result.get("metadata", {})
            if isinstance(meta, dict):
                result["metadata"]["pages"] = meta.get("pages", 0)
                result["metadata"]["mineru_version"] = meta.get("version", "")

            logger.info(
                f"[PDFParser] MinerU 解析成功 | "
                f"文本长度={len(result['text'])} | "
                f"表格数={len(result['tables'])}"
            )

        elif isinstance(mineru_result, str):
            result["markdown"] = mineru_result
            result["text"] = _convert_markdown_to_text(mineru_result)
            logger.info(f"[PDFParser] MinerU 解析成功(字符串) | 长度={len(result['text'])}")

        else:
            result["partial"] = True
            result["errors"].append({
                "type": "TypeError",
                "message": f"MinerU 返回类型异常: {type(mineru_result)}",
            })
            logger.warning(f"[PDFParser] MinerU 返回格式异常: {type(mineru_result)}")

    except ImportError as e:
        result["errors"].append({
            "type": "ImportError",
            "message": f"mineru 包未安装或导入失败: {e}",
        })
        result["partial"] = True
        logger.error(f"[PDFParser] MinerU 导入失败: {e}")
        logger.error("提示: 请运行 'pip install mineru' 安装依赖")

    except Exception as e:
        tb_summary = traceback.format_exc(limit=5).splitlines()[-1] if traceback.format_exc() else str(e)
        result["errors"].append({
            "type": type(e).__name__,
            "message": str(e),
            "doc_type": doc_type,
            "stack_summary": tb_summary,
        })
        result["partial"] = True
        logger.error(
            f"[PDFParser] MinerU 解析异常 | 类型={doc_type} | "
            f"错误={type(e).__name__}: {e}"
        )

    return result


def _convert_markdown_to_text(markdown_content: str) -> str:
    """将 Markdown 内容转换为纯文本"""
    import re

    text = markdown_content

    text = re.sub(r'#{1,6}\s*', '', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'^\|.*\|$', '', text, flags=re.MULTILINE)
    text = re.sub(r'[-+*]\s+', '\n• ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


def _normalize_mineru_table(table_data) -> Optional[dict]:
    """标准化 MinerU 返回的表格数据"""
    if isinstance(table_data, list) and len(table_data) > 0:
        headers = table_data[0]
        rows = table_data[1:] if len(table_data) > 1 else []

        normalized_headers = ["" if h is None else str(h).strip() for h in headers]
        normalized_rows = [
            [str(cell).strip() if cell is not None else "" for cell in row]
            for row in rows
        ]

        return {
            "headers": normalized_headers,
            "rows": normalized_rows,
        }

    elif isinstance(table_data, dict):
        headers = table_data.get("headers", [])
        rows = table_data.get("data", []) or table_data.get("rows", [])

        if headers or rows:
            return {
                "headers": [str(h).strip() if h is not None else "" for h in headers],
                "rows": [[str(c).strip() if c is not None else "" for c in row] for row in rows],
            }

    return None


# ════════════════════════════════════════════════════════════
# 层级一：pdfplumber（主解析器，表格+文本）
# ════════════════════════════════════════════════════════════

def _pdfplumber_extract(pdf_bytes_or_path, doc_type: str = "") -> dict:
    """Extract page-bound native text/tables; image content remains unreviewed."""
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "pdfplumber"},
        "errors": [],
        "partial": False,
        "pages": [],
    }
    pages_text: list[str] = []
    all_tables: list[dict] = []
    temporary = None
    try:
        import pdfplumber
        if isinstance(pdf_bytes_or_path, bytes):
            temporary = tempfile_input(pdf_bytes_or_path)
        _progress("document.open.start", method="pdfplumber")
        with pdfplumber.open(temporary or str(pdf_bytes_or_path)) as pdf:
            result["metadata"]["pages"] = len(pdf.pages)
            _progress("document.open.end", method="pdfplumber", pages_total=len(pdf.pages))
            for page_idx, page in enumerate(pdf.pages):
                page_result = _extract_page_data(page, page_idx, doc_type)
                result["pages"].append(page_result)
                pages_text.append(page_result["text"])
                for table_index, table in enumerate(page_result["tables"], 1):
                    all_tables.append({"page": page_idx + 1, "table_index": table_index,
                                       "data": table, "raw_data": page_result["raw_tables"][table_index - 1]})
                result["errors"].extend(page_result["errors"])
                result["partial"] |= page_result["partial"]
            _progress("document.close.start", method="pdfplumber")
        _progress("document.close.end", method="pdfplumber")
    except Exception as e:
        tb_summary = traceback.format_exc(limit=5).splitlines()[-1] if traceback.format_exc() else str(e)
        error_detail = {
            "type": type(e).__name__,
            "message": str(e),
            "doc_type": doc_type,
            "stack_summary": tb_summary,
        }
        result["errors"].append(error_detail)
        result["partial"] = True
        logger.error(
            f"[PDFParser] pdfplumber 提取异常 | 类型={doc_type} | "
            f"错误={type(e).__name__}: {e}"
        )
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    # Equal headers alone are not evidence that two tables continue each other.
    result["tables"] = _merge_cross_page_tables(all_tables)
    result["text"] = "\n".join(pages_text)
    result["coverage"] = _page_coverage(result, table_capable=True)
    result["partial"] |= not result["coverage"]["native_content_complete"]
    return result


def _extract_page_data(page, page_idx: int, doc_type: str = "") -> dict:
    """
    提取单页的文本和表格数据

    根据文档类型选择不同的表格检测策略：
      - EMA SmPC: 使用 table_settings 精确匹配 PK 参数表
      - PMDA IF: 宽松模式，日文文档可能有特殊排版
      - FDA PSG: 表格密集型，多策略检测
      - ICH M13A: 标准学术格式
      - 默认: 通用策略
    """
    page_number = page_idx + 1
    page_result = {"page": page_number, "text": "", "tables": [], "raw_tables": [],
                   "errors": [], "partial": False, "raw_table_attempts": [],
                   "coverage": {"text_status": "not_attempted", "table_status": "not_attempted",
                                "image_status": "not_assessed", "image_count": None,
                                "table_attempts": []}}
    coverage = page_result["coverage"]

    _progress("page.text.start", method="pdfplumber", page=page_number)
    try:
        text = page.extract_text()
        if text is not None and not isinstance(text, str):
            raise TypeError("text result is not a string or None")
        page_result["text"] = text or ""
        coverage["text_status"] = "extracted" if (text or "").strip() else "empty"
        if coverage["text_status"] == "empty":
            page_result["partial"] = True
    except Exception as error:
        coverage["text_status"] = "failed"
        page_result["partial"] = True
        page_result["errors"].append({"page": page_number, "strategy": "text",
                                      "type": type(error).__name__, "error": f"文本提取失败: {error}"})
    _progress("page.text.end", method="pdfplumber", page=page_number,
              status=coverage["text_status"], text_characters=len(page_result["text"]))

    _progress("page.images.start", method="pdfplumber", page=page_number)
    try:
        images = page.images
        if not isinstance(images, (list, tuple)):
            raise TypeError("image inventory is not a list")
        coverage["image_count"] = len(images)
        coverage["image_status"] = "unreviewed" if images else "none_detected"
    except Exception as error:
        page_result["errors"].append({"page": page_number, "strategy": "image_inventory",
                                      "type": type(error).__name__, "error": str(error)})
    if coverage["image_status"] != "none_detected":
        page_result["partial"] = True
    _progress("page.images.end", method="pdfplumber", page=page_number,
              status=coverage["image_status"], image_count=coverage["image_count"])

    try:
        # 根据文档类型配置表格提取参数
        table_settings = _get_table_settings(doc_type)

        for strategy in ("table_settings", "fallback"):
            _progress("page.tables.start", method="pdfplumber", page=page_number, strategy=strategy)
            try:
                tables = (page.extract_tables(table_settings=table_settings)
                          if strategy == "table_settings" else page.extract_tables())
                if not isinstance(tables, list):
                    raise TypeError("table result is not a list")
                page_result["raw_table_attempts"].append({"strategy": strategy, "tables": tables})
                cleaned_tables, raw_tables = [], []
                for table in tables:
                    cleaned = _clean_table_data(table)
                    if any(any(cell for cell in row) for row in cleaned):
                        cleaned_tables.append(cleaned)
                        raw_tables.append(table)
                page_result["tables"] = cleaned_tables
                page_result["raw_tables"] = raw_tables
                coverage["table_status"] = "extracted" if strategy == "table_settings" else "fallback_extracted"
                coverage["table_attempts"].append({"strategy": strategy, "status": "completed",
                                                     "table_count": len(page_result["tables"])})
                _progress("page.tables.end", method="pdfplumber", page=page_number,
                          strategy=strategy, status="completed", table_count=len(page_result["tables"]))
                break
            except Exception as error:
                page_result["errors"].append({
                    "page": page_number, "strategy": strategy, "type": type(error).__name__,
                    "error": f"表格提取失败: {error}"})
                page_result["partial"] = True
                coverage["table_status"] = "failed"
                coverage["table_attempts"].append({"strategy": strategy, "status": "failed",
                                                 "error_type": type(error).__name__})
                _progress("page.tables.end", method="pdfplumber", page=page_number,
                          strategy=strategy, status="failed", error_type=type(error).__name__)
    except Exception as e:
        page_result["errors"].append({
            "page": page_idx + 1,
            "error": f"页面级异常: {type(e).__name__}: {e}",
        })
        page_result["partial"] = True
        logger.warning(
            f"[PDFParser] 页面{page_idx + 1}提取部分失败 | 类型={doc_type} | 错误={e}"
        )

    return page_result


def _page_coverage(result: dict, *, table_capable: bool) -> dict:
    """Mechanical extraction coverage only; never a scientific approval."""
    pages = result.get("pages", [])
    expected = result.get("metadata", {}).get("pages", 0)
    observed_all = isinstance(expected, int) and expected > 0 and len(pages) == expected
    text_complete = observed_all and all(p["coverage"]["text_status"] == "extracted" for p in pages)
    tables_complete = table_capable and observed_all and all(
        p["coverage"]["table_status"] == "extracted" for p in pages)
    images_complete = observed_all and all(p["coverage"]["image_status"] == "none_detected" for p in pages)
    page_states = [{"page": page["page"], **page["coverage"], "partial": page["partial"]} for page in pages]
    failed_strategies = [{key: error[key] for key in ("page", "strategy", "type") if key in error}
                         for error in result.get("errors", []) if isinstance(error, dict)]
    return {"schema_version": "matrix-pdf-extraction-coverage/v1", "pages_total": expected,
            "pages_observed": len(pages), "text_complete": bool(text_complete),
            "text_pages": sum(p["coverage"]["text_status"] == "extracted" for p in pages),
            "empty_text_pages": sum(p["coverage"]["text_status"] == "empty" for p in pages),
            "failed_text_pages": sum(p["coverage"]["text_status"] == "failed" for p in pages),
            "image_unreviewed_pages": sum(p["coverage"]["image_status"] != "none_detected" for p in pages),
            "table_failure_pages": sum(p["coverage"]["table_status"] in {"failed", "fallback_extracted"} for p in pages),
            "pages": page_states, "failed_strategies": failed_strategies,
            "text_status": "extracted" if text_complete else "partial_or_unavailable",
            "table_status": ("detected_tables_extracted" if tables_complete else
                             "partial" if table_capable else "not_supported"),
            "image_review_status": "no_images_detected" if images_complete else "not_performed",
            "ocr_status": "not_performed", "semantic_review": "not_performed",
            "tables_complete": bool(tables_complete), "images_reviewed": False,
            "native_content_complete": bool(text_complete and tables_complete and images_complete
                                              and not result.get("errors")),
            "document_content_complete": False,
            "scope": "native text and detected tables only; visual and semantic review not performed",
            "medical_review": "not_performed", "ocr_performed": False}


def _get_table_settings(doc_type: str) -> dict:
    """
    根据文档类型返回优化的表格提取设置

    不同监管机构的 PDF 格式差异很大：
      - EMA SmPC: 表格边框清晰，列对齐严格
      - PMDA IF: 日文混排，可能使用虚线或无边框
      - FDA PSG: 复杂嵌套表格，需要宽松垂直策略
      - ICH M13A: 学术格式，标准表格
    """
    base_settings = {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
    }

    type_configs = {
        "smpc": {
            **base_settings,
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
            "snap_tolerance": 4,
        },
        "ema": {
            **base_settings,
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
            "snap_tolerance": 4,
        },
        "if": {
            **base_settings,
            "vertical_strategy": "text",
            "horizontal_strategy": "text",
            "snap_tolerance": 5,
            "text_x_tolerance": 5,
        },
        "pmda": {
            **base_settings,
            "vertical_strategy": "text",
            "horizontal_strategy": "text",
            "snap_tolerance": 5,
            "text_x_tolerance": 5,
        },
        "psg": {
            **base_settings,
            "vertical_strategy": "lines_strict",
            "horizontal_strategy": "lines",
            "snap_tolerance": 3,
        },
        "fda": {
            **base_settings,
            "vertical_strategy": "lines_strict",
            "horizontal_strategy": "lines",
            "snap_tolerance": 3,
        },
        "ich_m13a": {
            **base_settings,
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
            "snap_tolerance": 4,
        },
        "ich": {
            **base_settings,
            "vertical_strategy": "lines",
            "horizontal_strategy": "lines",
            "snap_tolerance": 4,
        },
    }

    doc_key = doc_type.lower().strip()
    return type_configs.get(doc_key, base_settings)


def _clean_table_data(raw_table: list) -> list[list[str]]:
    """
    清理原始表格数据

    处理逻辑：
      - None → 空字符串
      - 去除首尾空白
      - 保留空行及列位置；None不推断为重复数值或合并语义
    """
    if not raw_table:
        return []

    cleaned_rows: list[list[str]] = []
    for row in raw_table:
        if not isinstance(row, (list, tuple)):
            raise TypeError("table row is not a list or tuple")
        cleaned_rows.append(["" if cell is None else str(cell).strip() for cell in row])
    return cleaned_rows


def _merge_cross_page_tables(tables: list) -> list[dict]:
    """
    保留独立表格边界；仅相同表头不证明跨页连续。

    历史函数名保留兼容。原始extract_tables不提供可信的连续关系，
    因此不再将相邻表、同页表或跨多页同表头的数据静默拼接。

    Returns:
        结构化表格列表 [{"headers": [...], "rows": [[...], ...]}, ...]
    """
    if not tables:
        return []

    structured: list[dict] = []

    for item in tables:
        binding = item if isinstance(item, dict) else {}
        table = binding.get("data", []) if binding else item
        if not table or len(table) == 0:
            continue

        headers = table[0]
        rows = table[1:] if len(table) > 1 else []

        structured.append({
            "headers": ["" if h is None else str(h) for h in headers],
            "rows": [["" if c is None else str(c) for c in row] for row in rows],
            "page": binding.get("page"), "table_index": binding.get("table_index"),
            "raw_data": binding.get("raw_data", table), "cross_page_merged": False,
        })

    return structured


def _headers_match(h1: list, h2: list, threshold: float = 0.7) -> bool:
    """判断两个表头是否足够相似以进行跨页合并"""
    if not h1 or not h2:
        return False
    if len(h1) != len(h2):
        return False
    s1 = [str(x).lower().strip() if x is not None else "" for x in h1]
    s2 = [str(x).lower().strip() if x is not None else "" for x in h2]
    # Empty cells and substrings (e.g. AUC versus AUC0-t) are not equivalent.
    matches = sum(1 for a, b in zip(s1, s2) if a and b and a == b)
    return (matches / len(s1)) >= threshold


# ════════════════════════════════════════════════════════════
# 层级二：pypdf（备选解析器）
# ════════════════════════════════════════════════════════════

def _pypdf_extract(pdf_bytes_or_path, doc_type: str = "") -> dict:
    """Text-only fallback: page coverage and table/image gaps stay explicit."""
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "pypdf"},
        "errors": [],
        "partial": True,
        "pages": [],
    }
    pages_text: list[str] = []
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes_or_path) if isinstance(pdf_bytes_or_path, bytes)
                                 else str(pdf_bytes_or_path))
        result["metadata"]["pages"] = len(reader.pages)
        for page_idx, page in enumerate(reader.pages):
            page_number = page_idx + 1
            page_result = {"page": page_number, "text": "", "tables": [], "errors": [], "partial": True,
                           "coverage": {"text_status": "not_attempted", "table_status": "not_extracted",
                                        "image_status": "not_assessed", "image_count": None,
                                        "table_attempts": []}}
            _progress("page.text.start", method="pypdf", page=page_number)
            try:
                text = page.extract_text()
                if text is not None and not isinstance(text, str):
                    raise TypeError("text result is not a string or None")
                page_result["text"] = text or ""
                page_result["coverage"]["text_status"] = "extracted" if (text or "").strip() else "empty"
            except Exception as error:
                page_result["coverage"]["text_status"] = "failed"
                page_result["errors"].append({"page": page_number, "strategy": "text",
                                              "type": type(error).__name__, "error": f"pypdf 页面提取失败: {error}"})
                result["errors"].extend(page_result["errors"])
            _progress("page.text.end", method="pypdf", page=page_number,
                      status=page_result["coverage"]["text_status"], text_characters=len(page_result["text"]))
            _progress("page.tables.start", method="pypdf", page=page_number)
            _progress("page.tables.end", method="pypdf", page=page_number, status="not_supported", table_count=0)
            result["pages"].append(page_result)
            pages_text.append(page_result["text"])
    except Exception as e:
        tb_summary = traceback.format_exc(limit=5).splitlines()[-1] if traceback.format_exc() else str(e)
        result["errors"].append({
            "type": type(e).__name__,
            "message": str(e),
            "doc_type": doc_type,
            "stack_summary": tb_summary,
        })
        result["partial"] = True
        logger.error(f"[PDFParser] pypdf 提取异常 | 类型={doc_type} | 错误={e}")
    result["text"] = "\n".join(pages_text)
    result["coverage"] = _page_coverage(result, table_capable=False)
    return result


# ════════════════════════════════════════════════════════════
# 层级三：正则二进制提取（兜底，始终可用）
# ════════════════════════════════════════════════════════════

def _regex_binary_extract(pdf_bytes: bytes, doc_type: str = "") -> dict:
    """正则从 PDF 二进制直接提取可读字符串（兜底方法）"""
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "regex_binary"},
        "errors": [],
        "partial": True,
        "pages": [],
        "stream_attempts": [],
    }
    text_parts: list[str] = []

    # 方法1：括号字符串（PDF 字面量）
    try:
        for part in re.findall(rb"\(((?:[^\(\)\\]|\\.|\([^\)]*\))*)\)", pdf_bytes):
            try:
                decoded = part.decode("latin-1", errors="ignore")
                if re.search(r"[A-Za-z]{3,}", decoded):
                    cleaned = re.sub(r"[\x00-\x1F\x7F]", " ", decoded)
                    text_parts.append(cleaned)
            except Exception:
                pass
    except Exception as e:
        result["errors"].append({"strategy": "literal_strings", "error": str(e)})

    # 方法2：FlateDecode 压缩流
    try:
        for stream_index, match in enumerate(re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", pdf_bytes, re.DOTALL), 1):
            try:
                decompressed = zlib.decompress(match.group(1))
                text = decompressed.decode("latin-1", errors="ignore")
                if re.search(r"[A-Za-z]{4,}", text):
                    text_parts.append(text)
                result["stream_attempts"].append({"stream": stream_index, "status": "decoded"})
            except Exception as error:
                # This blind fallback cannot determine whether a stream is
                # compressed or content-bearing; retain the failed attempt.
                result["stream_attempts"].append({"stream": stream_index, "status": "decode_failed",
                                                  "error_type": type(error).__name__})
    except Exception as e:
        result["errors"].append({"strategy": "flate_decode", "error": str(e)})

    result["text"] = "\n".join(text_parts)
    result["coverage"] = _page_coverage(result, table_capable=False)
    return result


# ════════════════════════════════════════════════════════════
# 临时文件工具
# ════════════════════════════════════════════════════════════

def tempfile_input(pdf_bytes: bytes) -> str:
    """将 bytes 写入临时文件，返回路径。调用方负责删除。"""
    fd, path = tempfile.mkstemp(suffix=".pdf")
    os.write(fd, pdf_bytes)
    os.close(fd)
    return path


import tempfile


# ════════════════════════════════════════════════════════════
# 公开接口（v3.0 增强：返回结构化字典 + 成功率统计）
# ════════════════════════════════════════════════════════════

def parse_pdf_bytes(pdf_bytes: bytes, doc_type: str = "") -> dict:
    """
    五级 PDF 解析（v3.1 增强：新增 MinerU 支持），按优先级自动选择最准确的方法。

    解析策略优先级：
      0. MinerU API - 基于深度学习的高质量解析（需配置API Key）
      1. pdfplumber - 表格检测+文本提取，对药品PDF最优
      2. pypdf - 基础文本提取，备选
      3. 正则二进制提取（始终仅部分候选，不证明全文完整）

    v3.1 返回结构化字典（而非纯文本），包含：
      - text: 提取的纯文本
      - tables: 结构化表格列表 [{"headers":[], "rows":[[]]}]
      - metadata: 元信息（页数、使用的解析方法）
      - markdown: MinerU 的 Markdown 输出（如有）
      - errors: 错误列表（即使部分成功也会记录）
      - partial: 是否为部分成功
      - success: 本机原生文本/检测表格技术提取是否无已知缺口；非全文/医学批准
      - attempts/pages/coverage: 每次策略及页级原文、错误与覆盖缺口

    Args:
        pdf_bytes: PDF 文件的字节内容
        doc_type: 文档类型标识（smpc/if/psg/ich_m13a 等），用于优化解析策略

    Returns:
        结构化解析结果字典
    """
    global _total_count, _success_count
    _total_count += 1
    _progress("parser.start", bytes_count=len(pdf_bytes))
    attempts: list[dict] = []
    accumulated_errors: list[dict] = []
    selected = None
    selected_method = "none"
    strategies = [("mineru", MINERU_AVAILABLE, _mineru_extract),
                  ("pdfplumber", PDFPLUMBER_AVAILABLE, _pdfplumber_extract),
                  ("pypdf", PYPDF_AVAILABLE, _pypdf_extract),
                  ("regex_binary", True, _regex_binary_extract)]
    for method, available, extract in strategies:
        if not available:
            continue
        _progress("parser.attempt.start", method=method)
        try:
            parsed = extract(pdf_bytes, doc_type)
            if not isinstance(parsed, dict):
                raise TypeError("parser result is not a dictionary")
        except Exception as error:
            parsed = {"text": "", "tables": [], "metadata": {"pages": 0, "method": method},
                      "errors": [{"type": type(error).__name__, "message": str(error)}], "partial": True}
        has_content = bool(str(parsed.get("text", "")).strip() or parsed.get("tables"))
        attempt = {"method": method, "status": "content_extracted" if has_content else "no_content",
                   "result": parsed}
        attempts.append(attempt)
        accumulated_errors.extend({**error, "method": method} if isinstance(error, dict)
                                  else {"method": method, "error": str(error)}
                                  for error in parsed.get("errors", []))
        if not has_content:
            accumulated_errors.append({"method": method, "type": "NoContentExtracted",
                                       "message": "No native text or detected table content was extracted"})
        _progress("parser.attempt.end", method=method, status=attempt["status"],
                  text_characters=len(parsed.get("text", "")), table_count=len(parsed.get("tables", [])))
        # Preserve the richest page-bound result if every strategy is empty.
        if (selected is None or (not selected.get("pages") and parsed.get("pages"))
                or (not selected.get("text", "").strip() and not selected.get("tables") and has_content)):
            selected, selected_method = parsed, method
        if parsed.get("text", "").strip():
            selected, selected_method = parsed, method
            break
    selected = selected or {"text": "", "tables": [], "metadata": {"pages": 0, "method": "none"}}
    coverage = selected.get("coverage") or _page_coverage(selected, table_capable=False)
    coverage = {**coverage, "attempted_methods": [attempt["method"] for attempt in attempts],
                "failed_strategies": [{key: error[key] for key in ("method", "page", "strategy", "type") if key in error}
                                      for error in accumulated_errors]}
    partial = bool(selected.get("partial") or accumulated_errors or len(attempts) > 1
                   or not coverage.get("native_content_complete"))
    result = {"doc_type": doc_type, "markdown": "", **selected,
              "schema_version": "matrix-pdf-extraction/v1", "errors": accumulated_errors,
              "attempts": attempts, "coverage": coverage, "partial": partial,
              "success": bool((selected.get("text", "").strip() or selected.get("tables")) and not partial)}
    _success_count += int(result["success"])
    _log_parse_result(result, selected_method)
    _progress("parser.end", method=selected_method, status="partial" if partial else "completed",
              text_characters=len(result["text"]), table_count=len(result["tables"]),
              pages_total=result.get("metadata", {}).get("pages", 0), error_count=len(accumulated_errors))
    return result


def parse_pdf_file(pdf_path: str | Path, doc_type: str = "") -> dict:
    """
    从本地 PDF 文件路径解析（v3.0 增强版，返回结构化字典）

    Args:
        pdf_path: PDF 文件路径
        doc_type: 文档类型标识

    Returns:
        结构化解析结果字典
    """
    p = Path(pdf_path)
    if not p.exists():
        return {
            "schema_version": "matrix-pdf-extraction/v1",
            "text": "",
            "tables": [],
            "metadata": {"pages": 0, "method": "none"},
            "errors": [{"error": f"文件不存在: {pdf_path}"}],
            "partial": True,
            "success": False,
            "doc_type": doc_type,
            "pages": [],
            "attempts": [],
            "coverage": _page_coverage({"metadata": {"pages": 0}, "pages": []}, table_capable=False),
        }
    return parse_pdf_bytes(p.read_bytes(), doc_type)


def _log_parse_result(result: dict, method: str):
    """记录解析结果的日志"""
    status = "OK" if result["success"] else ("PARTIAL" if result["partial"] else "FAIL")
    text_len = len(result.get("text", ""))
    table_count = len(result.get("tables", []))
    error_count = len(result.get("errors", []))

    logger.info(
        f"[PDFParser] {status} | 方法={method} | "
        f"类型={result.get('doc_type', '未知')} | "
        f"文本={text_len}字符 | 表格={table_count}个 | 错误={error_count}个"
    )

    if error_count > 0:
        for err in result["errors"][:3]:
            logger.debug(f"[PDFParser]   错误详情: {err}")


# ════════════════════════════════════════════════════════════
# 向后兼容接口（返回纯文本字符串）
# ════════════════════════════════════════════════════════════

def parse_pdf_bytes_legacy(pdf_bytes: bytes) -> str:
    """向后兼容：返回纯文本字符串（旧版接口）"""
    result = parse_pdf_bytes(pdf_bytes)
    return result.get("text", "")


def parse_pdf_file_legacy(pdf_path: str | Path) -> str:
    """向后兼容：返回纯文本字符串（旧版接口）"""
    result = parse_pdf_file(pdf_path)
    return result.get("text", "")


# ════════════════════════════════════════════════════════════
# PDF 下载（缓存）
# ════════════════════════════════════════════════════════════

async def ensure_pdf(
    url: str,
    drug: str,
    source: str,
    filename: str,
    max_size_mb: int = 50,
) -> dict:
    """下载 PDF 到 cache/ 目录（带缓存检查）"""
    import httpx

    safe_filename = _sanitize_filename(filename)
    cache_dir = Path(CACHE_DIR) / drug
    cache_dir.mkdir(parents=True, exist_ok=True)
    save_path = cache_dir / f"{source}__{safe_filename}"

    if not _is_path_safe(cache_dir, save_path):
        return {
            "path": "",
            "url": url,
            "downloaded": False,
            "size": 0,
            "error": "非法文件路径，已拒绝",
        }

    if save_path.exists():
        size = save_path.stat().st_size
        return {
            "path": str(save_path),
            "url": url,
            "downloaded": False,
            "size": size,
            "error": None,
        }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=15.0),
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
                "Referer": "https://www.ema.europa.eu/",
                "Accept": "application/pdf,*/*",
            },
        ) as client:
            resp = await client.get(url)

            if resp.status_code != 200:
                return {
                    "path": "",
                    "url": url,
                    "downloaded": False,
                    "size": 0,
                    "error": f"HTTP {resp.status_code}",
                }

            content = resp.content
            size_mb = len(content) / (1024 * 1024)

            if size_mb > max_size_mb:
                return {
                    "path": "",
                    "url": url,
                    "downloaded": False,
                    "size": 0,
                    "error": f"文件过大（{size_mb:.1f}MB > {max_size_mb}MB），已跳过",
                }

            save_path.write_bytes(content)
            return {
                "path": str(save_path),
                "url": url,
                "downloaded": True,
                "size": len(content),
                "error": None,
            }

    except Exception as e:
        return {
            "path": "",
            "url": url,
            "downloaded": False,
            "size": 0,
            "error": str(e),
        }
