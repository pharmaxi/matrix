"""
parser/pdf_parser.py
==================== 【v3.0 增强】
统一 PDF 解析入口 — 增强版

核心改进（v3.0）：
  1. 解析成功率统计（success_count / total_count）
  2. 分类型异常捕获与详细错误日志
  3. 多策略表格提取（跨页表格、合并单元格、多检测算法）
  4. 多模板支持（EMA SmPC / PMDA IF / FDA PSG / ICH M13A）

四级解析策略（按优先级，从高到低）：
  1. pdfplumber — 表格检测+文本提取，对药品PDF最优
  2. pypdf — 基础文本提取，备选
  3. 正则二进制提取（兜底，永不失败）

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
import os
import re
import traceback
import zlib
from pathlib import Path
from typing import Any, Optional

import config

logger = logging.getLogger(__name__)

CACHE_DIR = getattr(config, "CACHE_DIR", Path(__file__).parent.parent / "cache")
MINERU_API_KEY = getattr(config, "MINERU_API_KEY", "")

# ── 全局解析统计 ────────────────────────────────────────
_success_count: int = 0
_total_count: int = 0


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
                        cleaned = self._normalize_mineru_table(table)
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

        normalized_headers = [str(h).strip() for h in headers]
        normalized_rows = [
            [str(cell).strip() if cell else "" for cell in row]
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
                "headers": [str(h).strip() for h in headers],
                "rows": [[str(c).strip() if c else "" for c in row] for row in rows],
            }

    return None


# ════════════════════════════════════════════════════════════
# 层级一：pdfplumber（主解析器，表格+文本）
# ════════════════════════════════════════════════════════════

def _pdfplumber_extract(pdf_bytes_or_path, doc_type: str = "") -> dict:
    """
    使用 pdfplumber 提取 PDF 文本和表格（结构化结果）

    增强点：
      - 按文档类型选择最优表格提取策略
      - 跨页表格自动合并
      - 合并单元格处理
      - 分类型异常捕获
    """
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "pdfplumber"},
        "errors": [],
        "partial": False,
    }

    try:
        import pdfplumber

        pages_text: list[str] = []
        all_tables: list[list[list[Any]]] = []
        prev_table_tail: list[Any] | None = None

        if isinstance(pdf_bytes_or_path, bytes):
            tmp_path = tempfile_input(pdf_bytes_or_path)
            try:
                with pdfplumber.open(tmp_path) as pdf:
                    result["metadata"]["pages"] = len(pdf.pages)
                    for page_idx, page in enumerate(pdf.pages):
                        page_result = _extract_page_data(page, page_idx, doc_type)
                        pages_text.append(page_result["text"])
                        all_tables.extend(page_result["tables"])
                        result["errors"].extend(page_result["errors"])
                        if page_result["partial"]:
                            result["partial"] = True
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
        else:
            with pdfplumber.open(str(pdf_bytes_or_path)) as pdf:
                result["metadata"]["pages"] = len(pdf.pages)
                for page_idx, page in enumerate(pdf.pages):
                    page_result = _extract_page_data(page, page_idx, doc_type)
                    pages_text.append(page_result["text"])
                    all_tables.extend(page_result["tables"])
                    result["errors"].extend(page_result["errors"])
                    if page_result["partial"]:
                        result["partial"] = True

        # 跨页表格合并：如果相邻两页的表头相同，合并数据行
        merged_tables = _merge_cross_page_tables(all_tables)
        result["tables"] = merged_tables
        result["text"] = "\n".join(t for t in pages_text if t)
        return result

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
    page_result = {"text": "", "tables": [], "errors": [], "partial": False}

    try:
        # 根据文档类型配置表格提取参数
        table_settings = _get_table_settings(doc_type)

        # 策略1：使用配置的 table_settings 提取表格
        try:
            tables = page.extract_tables(table_settings=table_settings)
            processed_tables = []
            for table in tables:
                cleaned = _clean_table_data(table)
                if cleaned and len(cleaned) >= 1:
                    processed_tables.append(cleaned)
            page_result["tables"] = processed_tables
        except Exception as e:
            page_result["errors"].append({
                "page": page_idx + 1,
                "strategy": "table_settings",
                "error": f"表格提取失败: {e}",
            })
            # 策略1失败时尝试策略2
            try:
                fallback_tables = page.extract_tables()
                processed_fallback = []
                for table in fallback_tables:
                    cleaned = _clean_table_data(table)
                    if cleaned and len(cleaned) >= 1:
                        processed_fallback.append(cleaned)
                page_result["tables"] = processed_fallback
            except Exception as e2:
                page_result["errors"].append({
                    "page": page_idx + 1,
                    "strategy": "fallback",
                    "error": f"备用表格提取也失败: {e2}",
                })
                page_result["partial"] = True

        # 提取普通文本
        try:
            text = page.extract_text()
            if text:
                page_result["text"] = text
        except Exception as e:
            page_result["errors"].append({
                "page": page_idx + 1,
                "error": f"文本提取失败: {e}",
            })
            page_result["partial"] = True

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
      - 合并单元格（None值继承左侧或上方单元格）
      - 去除首尾空白
      - 过滤全空行
    """
    if not raw_table:
        return []

    cleaned_rows: list[list[str]] = []
    prev_row: list[str] | None = None

    for row in raw_table:
        cells: list[str] = []
        for col_idx, cell in enumerate(row):
            if cell is None:
                # 尝试从上一行同列继承（纵向合并单元格）
                inherited = ""
                if prev_row and col_idx < len(prev_row):
                    inherited = prev_row[col_idx]
                cells.append(inherited)
            else:
                cells.append(str(cell).strip())

        # 跳过全空行
        non_empty = [c for c in cells if c]
        if non_empty:
            cleaned_rows.append(cells)
            prev_row = cells
        elif cleaned_rows:
            # 保留空行作为行分隔标记（可能是格式需要）
            pass

    return cleaned_rows


def _merge_cross_page_tables(tables: list[list[list[Any]]]) -> list[dict]:
    """
    合并跨页表格

    当一个表格在页面底部被截断并在下一页继续时，
    通过比较表头来识别并合并这些分片。

    Returns:
        结构化表格列表 [{"headers": [...], "rows": [[...], ...]}, ...]
    """
    if not tables:
        return []

    structured: list[dict] = []

    for table in tables:
        if not table or len(table) == 0:
            continue

        headers = table[0]
        rows = table[1:] if len(table) > 1 else []

        # 尝试与前一个表格合并（相同表头则追加行）
        if (
            structured
            and _headers_match(structured[-1]["headers"], headers)
        ):
            structured[-1]["rows"].extend(rows)
        else:
            structured.append({
                "headers": [str(h) for h in headers],
                "rows": [[str(c) if c else "" for c in row] for row in rows],
            })

    return structured


def _headers_match(h1: list, h2: list, threshold: float = 0.7) -> bool:
    """判断两个表头是否足够相似以进行跨页合并"""
    if not h1 or not h2:
        return False
    if len(h1) != len(h2):
        return False
    s1 = [str(x).lower().strip() for x in h1]
    s2 = [str(x).lower().strip() for x in h1]
    matches = sum(1 for a, b in zip(s1, s2) if a == b or a in b or b in a)
    return (matches / len(s1)) >= threshold


# ════════════════════════════════════════════════════════════
# 层级二：pypdf（备选解析器）
# ════════════════════════════════════════════════════════════

def _pypdf_extract(pdf_bytes_or_path, doc_type: str = "") -> dict:
    """使用 pypdf 提取 PDF 文本（结构化结果）"""
    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "pypdf"},
        "errors": [],
        "partial": False,
    }

    try:
        import pypdf

        pages_text: list[str] = []
        if isinstance(pdf_bytes_or_path, bytes):
            tmp_path = tempfile_input(pdf_bytes_or_path)
            try:
                reader = pypdf.PdfReader(tmp_path)
                result["metadata"]["pages"] = len(reader.pages)
                for page_idx, page in enumerate(reader.pages):
                    try:
                        t = page.extract_text()
                        if t:
                            pages_text.append(t)
                    except Exception as e:
                        result["errors"].append({
                            "page": page_idx + 1,
                            "error": f"pypdf 页面提取失败: {e}",
                        })
                        result["partial"] = True
            finally:
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
        else:
            reader = pypdf.PdfReader(str(pdf_bytes_or_path))
            result["metadata"]["pages"] = len(reader.pages)
            for page_idx, page in enumerate(reader.pages):
                try:
                    t = page.extract_text()
                    if t:
                        pages_text.append(t)
                except Exception as e:
                    result["errors"].append({
                        "page": page_idx + 1,
                        "error": f"pypdf 页面提取失败: {e}",
                    })
                    result["partial"] = True

        result["text"] = "\n".join(pages_text)
        return result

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
        for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]+endstream", pdf_bytes, re.DOTALL):
            try:
                decompressed = zlib.decompress(match.group(1))
                text = decompressed.decode("latin-1", errors="ignore")
                if re.search(r"[A-Za-z]{4,}", text):
                    text_parts.append(text)
            except Exception:
                pass
    except Exception as e:
        result["errors"].append({"strategy": "flate_decode", "error": str(e)})

    result["text"] = "\n".join(text_parts)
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
      3. 正则二进制提取（兜底，永不失败）

    v3.1 返回结构化字典（而非纯文本），包含：
      - text: 提取的纯文本
      - tables: 结构化表格列表 [{"headers":[], "rows":[[]]}]
      - metadata: 元信息（页数、使用的解析方法）
      - markdown: MinerU 的 Markdown 输出（如有）
      - errors: 错误列表（即使部分成功也会记录）
      - partial: 是否为部分成功
      - success: 是否整体成功（文本长度 > 阈值）

    Args:
        pdf_bytes: PDF 文件的字节内容
        doc_type: 文档类型标识（smpc/if/psg/ich_m13a 等），用于优化解析策略

    Returns:
        结构化解析结果字典
    """
    global _total_count, _success_count
    _total_count += 1

    result = {
        "text": "",
        "tables": [],
        "metadata": {"pages": 0, "method": "none"},
        "errors": [],
        "partial": False,
        "success": False,
        "doc_type": doc_type,
        "markdown": "",
    }

    # 层级零：MinerU（最高优先级，需API Key）
    if MINERU_AVAILABLE:
        parsed = _mineru_extract(pdf_bytes, doc_type)
        if parsed and len(parsed.get("text", "")) > 100:
            result.update(parsed)
            result["success"] = not result["partial"]
            _success_count += int(result["success"])
            _log_parse_result(result, "mineru")
            return result
        else:
            logger.info("[PDFParser] MinerU 解析未达到质量标准，降级到下一策略")

    # 层级一：pdfplumber（主解析器）
    if PDFPLUMBER_AVAILABLE:
        parsed = _pdfplumber_extract(pdf_bytes, doc_type)
        if parsed and len(parsed.get("text", "")) > 100:
            result.update(parsed)
            result["success"] = not result["partial"]
            _success_count += int(result["success"])
            _log_parse_result(result, "pdfplumber")
            return result

    # 层级二：pypdf（备选）
    if PYPDF_AVAILABLE:
        parsed = _pypdf_extract(pdf_bytes, doc_type)
        if parsed and len(parsed.get("text", "")) > 100:
            result.update(parsed)
            result["success"] = not result["partial"]
            _success_count += int(result["success"])
            _log_parse_result(result, "pypdf")
            return result

    # 层级三：正则兜底
    parsed = _regex_binary_extract(pdf_bytes, doc_type)
    if parsed and parsed.get("text"):
        result.update(parsed)
        result["success"] = len(result["text"]) > 50
        _success_count += int(result["success"])
        _log_parse_result(result, "regex_binary")
        return result

    # 全部失败
    result["success"] = False
    _log_parse_result(result, "none")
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
            "text": "",
            "tables": [],
            "metadata": {"pages": 0, "method": "none"},
            "errors": [{"error": f"文件不存在: {pdf_path}"}],
            "partial": False,
            "success": False,
            "doc_type": doc_type,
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
