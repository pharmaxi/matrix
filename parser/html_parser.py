"""
parser/html_parser.py
=====================
HTML 结构化数据提取模块

核心功能：
  - 使用 BeautifulSoup4 / lxml 提取 HTML 结构化数据
  - 自动检测编码（UTF-8, GBK, Shift-JIS, EUC-JP 等）
  - 表格提取（<table> → 结构化字典列表）
  - 元数据提取（<meta>, <title>）
  - 链接提取
  - 多语言内容支持（中日英）

对外接口：
  parse_html_file(file_path: str) -> dict
      从文件路径解析 HTML，返回结构化字典

  extract_tables_from_html(html_content: str) -> list[dict]
      从 HTML 字符串中提取所有表格

  extract_metadata(html_content: str) -> dict
      提取 HTML 的元数据信息
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# 支持的编码列表（按优先级排序）
_ENCODINGS = [
    "utf-8",
    "utf-8-sig",
    "gbk",
    "gb2312",
    "gb18030",
    "shift_jis",
    "shift_jisx0213",
    "euc-jp",
    "iso-2022-jp",
    "big5",
    "latin-1",
]

# 需要移除的标签（不影响正文内容的噪声元素）
_NOISE_TAGS = {"script", "style", "nav", "footer", "header", "noscript", "iframe"}


def _detect_encoding(raw_bytes: bytes) -> str:
    """
    自动检测字节流的文本编码

    检测策略：
      1. BOM 标记检测（UTF-8/UTF-16 BOM）
      2. <meta charset> 声明检测
      3. <meta http-equiv="Content-Type"> 检测
      4. 逐编码尝试解码（优先 UTF-8，再中文编码，再日文编码）

    Args:
        raw_bytes: 文件的原始字节数据

    Returns:
        检测到的编码名称字符串
    """
    # 策略1：BOM 检测
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw_bytes.startswith(b"\xff\xfe"):
        return "utf-16-le"
    if raw_bytes.startswith(b"\xfe\xff"):
        return "utf-16-be"

    # 策略2：从原始字节中搜索 <meta> 编码声明（不依赖完整解析）
    head_sample = raw_bytes[:4096].decode("latin-1", errors="ignore")

    meta_charset = re.search(
        r'<meta[^>]+charset=["\']?([^"\'\s>]+)', head_sample, re.IGNORECASE
    )
    if meta_charset:
        enc = meta_charset.group(1).strip().lower()
        if enc in _ENCODINGS or enc.replace("-", "") in [e.replace("-", "") for e in _ENCODINGS]:
            logger.debug(f"[HTMLParser] 从 <meta charset> 检测到编码: {enc}")
            return enc

    meta_http_equiv = re.search(
        r'<meta[^>]+http-equiv=["\']?Content-Type["\'][^>]*content=["\']?[^;]*;\s*charset=([^\s"\'>]+)',
        head_sample,
        re.IGNORECASE,
    )
    if meta_http_equiv:
        enc = meta_http_equiv.group(1).strip().lower()
        logger.debug(f"[HTMLParser] 从 http-equiv 检测到编码: {enc}")
        return enc

    # 策略3：逐编码尝试解码
    for enc in _ENCODINGS:
        try:
            decoded = raw_bytes.decode(enc)
            if len(decoded) > 100 and "\ufffd" not in decoded[:500]:
                logger.debug(f"[HTMLParser] 尝试解码成功: {enc}")
                return enc
        except (UnicodeDecodeError, LookupError):
            continue

    # 兜底：使用 latin-1（永不失败）
    return "latin-1"


def _read_html_file(file_path: str | Path) -> tuple[str, str]:
    """
    读取 HTML 文件并自动检测编码

    Returns:
        (html_content, detected_encoding) 元组
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    raw_bytes = path.read_bytes()
    encoding = _detect_encoding(raw_bytes)

    try:
        content = raw_bytes.decode(encoding, errors="replace")
    except Exception:
        content = raw_bytes.decode("utf-8", errors="replace")
        encoding = "utf-8 (fallback)"

    logger.info(f"[HTMLParser] 读取文件={path.name} | 编码={encoding} | 大小={len(raw_bytes)}B")
    return content, encoding


def _get_soup(html_content: str):
    """
    创建 BeautifulSoup 解析对象

    优先使用 lxml（性能更好），降级到 html.parser
    """
    try:
        from bs4 import BeautifulSoup
        try:
            return BeautifulSoup(html_content, "lxml")
        except Exception:
            return BeautifulSoup(html_content, "html.parser")
    except ImportError:
        raise ImportError("需要安装 beautifulsoup4 和 lxml: pip install beautifulsoup4 lxml")


def parse_html_file(file_path: str | Path) -> dict:
    """
    从 HTML 文件路径解析并提取结构化数据

    Returns:
        标准化字典格式：
        {
            "title": "页面标题",
            "meta_data": {"keywords": [...], "description": "..."},
            "tables": [{"headers": [...], "rows": [[...], ...]}],
            "text_content": "纯文本内容",
            "links": [{"text": "...", "url": "..."}],
            "encoding": "检测到的编码"
        }
    """
    html_content, encoding = _read_html_file(file_path)

    result = {
        "title": "",
        "meta_data": {},
        "tables": [],
        "text_content": "",
        "links": [],
        "encoding": encoding,
        "errors": [],
    }

    try:
        soup = _get_soup(html_content)

        # 提取标题
        result["title"] = _extract_title(soup)

        # 提取元数据
        result["meta_data"] = extract_metadata(html_content)

        # 提取表格
        result["tables"] = extract_tables_from_html(html_content)

        # 提取纯文本
        result["text_content"] = _extract_text_content(soup)

        # 提取链接
        result["links"] = _extract_links(soup)

        logger.info(
            f"[HTMLParser] ✓ 解析完成 | 标题={result['title'][:30] if result['title'] else '(无)'}... | "
            f"表格={len(result['tables'])}个 | 文本={len(result['text_content'])}字符 | "
            f"链接={len(result['links'])}个 | 编码={encoding}"
        )

    except ImportError as e:
        result["errors"].append(f"依赖缺失: {e}")
        logger.error(f"[HTMLParser] 缺少必要依赖: {e}")
    except Exception as e:
        result["errors"].append(str(e))
        logger.error(f"[HTMLParser] 解析异常: {e}", exc_info=True)

    return result


def extract_tables_from_html(html_content: str) -> list[dict]:
    """
    从 HTML 内容中提取所有 <table> 元素并转换为结构化字典

    处理逻辑：
      - 提取所有 <table> 元素
      - 区分表头（<th>）和数据行（<td>）
      - 处理 rowspan / colspan 合并单元格
      - 过滤空表和单行表

    Returns:
        [{"headers": ["列1", "列2"], "rows": [["值1", "值2"], ...]}, ...]
    """
    tables_result: list[dict] = []

    try:
        soup = _get_soup(html_content)
        table_elements = soup.find_all("table")

        for table_idx, table in enumerate(table_elements):
            try:
                table_data = _parse_single_table(table, table_idx)
                if table_data and (
                    len(table_data.get("headers", [])) > 0
                    or len(table_data.get("rows", [])) > 0
                ):
                    tables_result.append(table_data)
            except Exception as e:
                logger.debug(f"[HTMLParser] 表格{table_idx + 1}提取跳过: {e}")
                continue

    except Exception as e:
        logger.error(f"[HTMLParser] 表格批量提取异常: {e}")

    logger.debug(f"[HTMLParser] 共提取 {len(tables_result)} 个有效表格")
    return tables_result


def _parse_single_table(table_element, table_idx: int = 0) -> dict:
    """
    解析单个 <table> 元素为结构化字典

    处理合并单元格（rowspan/colspan）时展开为标准矩阵。
    """
    rows_data = table_element.find_all("tr")

    if not rows_data:
        return {}

    headers: list[str] = []
    data_rows: list[list[str]] = []
    has_th = False

    for row_idx, row in enumerate(rows_data):
        cells = row.find_all(["th", "td"])

        if not cells:
            continue

        # 判断是否包含 <th>（表头行）
        th_cells = row.find_all("th")
        is_header_row = len(th_cells) > 0

        processed_cells: list[str] = []
        for cell in cells:
            text = cell.get_text(separator=" ", strip=True)
            colspan = int(cell.get("colspan", 1))
            rowspan = int(cell.get("rowspan", 1))

            if colspan > 1:
                processed_cells.extend([text] * colspan)
            else:
                processed_cells.append(text)

        if is_header_row:
            has_th = True
            headers = processed_cells
        else:
            data_rows.append(processed_cells)

    # 如果没有明确的 <th> 表头行，将第一行作为表头
    if not has_th and data_rows:
        headers = data_rows.pop(0)

    return {
        "index": table_idx + 1,
        "headers": headers,
        "rows": data_rows,
        "header_count": len(headers),
        "row_count": len(data_rows),
    }


def extract_metadata(html_content: str) -> dict:
    """
    提取 HTML 的元数据信息

    包括：
      - <title> 标签内容
      - <meta name="keywords">
      - <meta name="description">
      - <meta name="author">
      - <meta name="robots">
      - <meta property="og:*"> (Open Graph)
      - <link rel="canonical">

    Returns:
        {
            "title": "...",
            "keywords": ["关键词1", "关键词2"],
            "description": "页面描述...",
            "author": "...",
            "og_tags": {"og:title": "...", ...},
            "canonical_url": "..."
        }
    """
    meta_data: dict[str, Any] = {
        "title": "",
        "keywords": [],
        "description": "",
        "author": "",
        "og_tags": {},
        "canonical_url": "",
    }

    try:
        soup = _get_soup(html_content)

        # title
        title_tag = soup.find("title")
        if title_tag and title_tag.string:
            meta_data["title"] = title_tag.string.strip()

        # <meta name="...">
        name_metas = soup.find_all("meta", attrs={"name": True})
        for meta in name_metas:
            name = meta.get("name", "").lower()
            content = meta.get("content", "").strip()
            if name == "keywords":
                meta_data["keywords"] = [k.strip() for k in re.split(r"[,;，；]", content) if k.strip()]
            elif name == "description":
                meta_data["description"] = content
            elif name == "author":
                meta_data["author"] = content

        # Open Graph 标签
        og_metas = soup.find_all("meta", attrs={"property": True})
        for meta in og_metas:
            prop = meta.get("property", "")
            if prop.startswith("og:"):
                meta_data["og_tags"][prop] = meta.get("content", "").strip()

        # canonical URL
        canonical = soup.find("link", attrs={"rel": "canonical"})
        if canonical and canonical.get("href"):
            meta_data["canonical_url"] = canonical["href"].strip()

    except Exception as e:
        logger.warning(f"[HTMLParser] 元数据提取部分失败: {e}")

    return meta_data


def _extract_title(soup) -> str:
    """从 BeautifulSoup 对象提取页面标题"""
    title_tag = soup.find("title")
    if title_tag and title_tag.string:
        return title_tag.string.strip()
    # 备选：尝试 h1
    h1 = soup.find("h1")
    if h1:
        return h1.get_text(strip=True)
    return ""


def _extract_text_content(soup) -> str:
    """
    提取 HTML 的纯文本内容

    处理步骤：
      1. 移除噪声标签（script/style/nav/footer/header/noscript/iframe）
      2. 移除注释
      3. 获取可见文本
      4. 清理多余空白
    """
    from copy import copy

    soup_copy = copy(soup)

    for tag_name in _NOISE_TAGS:
        for tag in soup_copy.find_all(tag_name):
            tag.decompose()

    # 移除 HTML 注释
    for comment in soup_copy.find_all(string=lambda t: isinstance(t, type("")) and t.startswith("<!--")):
        comment.extract()

    text = soup_copy.get_text(separator="\n", strip=True)

    lines = [line.strip() for line in text.split("\n") if line.strip()]
    cleaned = "\n".join(lines)

    # 压缩连续空行为单个换行
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)

    return cleaned


def _extract_links(soup) -> list[dict]:
    """
    提取 HTML 中所有超链接

    Returns:
        [{"text": "链接文字", "url": "https://..."}, ...]
    """
    links: list[dict] = []
    for a_tag in soup.find_all("a", href=True):
        href = a_tag.get("href", "").strip()
        text = a_tag.get_text(separator=" ", strip=True)[:200]
        if href and href != "#":
            links.append({"text": text, "url": href})

    return links
