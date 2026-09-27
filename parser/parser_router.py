"""
parser/parser_router.py
=======================
解析器路由器 — 根据文件类型自动选择正确的解析器

核心功能：
  - 根据文件扩展名自动分发到对应解析器
  - 可扩展的注册表设计，支持动态注册新文件类型
  - 统一的返回格式（dict），屏蔽底层解析器差异

支持类型：
  .pdf    → pdf_parser.parse_pdf_bytes()
  .html   → html_parser.parse_html_file()
  .htm    → html_parser.parse_html_file()
  .xlsx   → pandas.read_excel()
  .xls    → pandas.read_excel()
  .json   → json.load()

使用示例：
  router = ParserRouter()
  result = router.parse_file("data/smpc.pdf")
  result = router.parse_file("report.html")
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

# 类型别名：解析器函数签名
ParserFunc = Callable[[str | Path], dict]


class ParserRouter:
    """
    文件类型 → 解析函数 的路由映射表

    设计原则：
      - 开放封闭：通过 register() 扩展，无需修改已有代码
      - 统一接口：所有解析器返回 dict 格式
      - 容错降级：未知类型返回错误信息字典
    """

    def __init__(self):
        self._registry: dict[str, tuple[ParserFunc, str]] = {}
        self._register_builtin_parsers()

    def _register_builtin_parsers(self):
        """注册内置解析器"""
        self.register(".pdf", self._parse_pdf, "pdf")
        self.register(".html", self._parse_html, "html")
        self.register(".htm", self._parse_html, "html")
        self.register(".xlsx", self._parse_excel, "excel")
        self.register(".xls", self._parse_excel, "excel")
        self.register(".json", self._parse_json, "json")

    def register(self, extension: str, parser_func: ParserFunc, doc_type: str = ""):
        """
        注册新的文件类型解析器

        Args:
            extension: 文件扩展名（含点号，如 ".csv"）
            parser_func: 解析函数，签名为 (file_path) -> dict
            doc_type: 文档类型标识（传递给底层解析器）
        """
        ext = extension.lower() if extension.startswith(".") else f".{extension}"
        self._registry[ext] = (parser_func, doc_type)
        logger.debug(f"[ParserRouter] 已注册解析器: {ext} → {parser_func.__name__}")

    def parse_file(self, file_path: str | Path) -> dict:
        """
        根据文件扩展名自动选择解析器并执行解析

        Args:
            file_path: 待解析文件的路径

        Returns:
            统一格式的解析结果字典，至少包含：
            {"success": bool, "data": ..., "errors": [...], "source_type": "..."}
        """
        path = Path(file_path)
        ext = path.suffix.lower()

        if not path.exists():
            return {
                "success": False,
                "data": None,
                "errors": [f"文件不存在: {file_path}"],
                "source_type": "unknown",
            }

        parser_entry = self._registry.get(ext)
        if not parser_entry:
            supported = ", ".join(sorted(self._registry.keys()))
            return {
                "success": False,
                "data": None,
                "errors": [f"不支持的文件类型: {ext}（支持: {supported}）"],
                "source_type": "unknown",
            }

        parser_func, doc_type = parser_entry

        try:
            result = parser_func(path)
            result.setdefault("source_type", doc_type)
            result.setdefault("success", True)
            logger.info(
                f"[ParserRouter] OK {path.name} | 类型={doc_type} | "
                f"解析器={parser_func.__name__}"
            )
            return result
        except Exception as e:
            logger.error(f"[ParserRouter] FAIL {path.name} 解析失败: {e}", exc_info=True)
            return {
                "success": False,
                "data": None,
                "errors": [f"{type(e).__name__}: {e}"],
                "source_type": doc_type,
            }

    @property
    def supported_extensions(self) -> list[str]:
        """返回当前所有已注册的文件扩展名列表"""
        return sorted(self._registry.keys())

    # ── 内置解析方法 ────────────────────────────────────────

    @staticmethod
    def _parse_pdf(file_path: Path) -> dict:
        from . import pdf_parser
        return pdf_parser.parse_pdf_file(file_path)

    @staticmethod
    def _parse_html(file_path: Path) -> dict:
        from . import html_parser
        return html_parser.parse_html_file(file_path)

    @staticmethod
    def _parse_excel(file_path: Path) -> dict:
        import pandas as pd
        df = pd.read_excel(str(file_path), sheet_name=None)
        sheets = {}
        for name, data in df.items():
            sheets[name] = data.replace({float("nan"): None}).to_dict(orient="records")
        return {"success": True, "data": sheets, "sheets": list(sheets.keys()), "errors": []}

    @staticmethod
    def _parse_json(file_path: Path) -> dict:
        content = json.loads(file_path.read_text(encoding="utf-8"))
        return {"success": True, "data": content, "errors": []}
