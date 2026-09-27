import logging
from dataclasses import dataclass, field
from typing import Optional

from mineru_client import MinerUClient

logger = logging.getLogger(__name__)


@dataclass
class ParseResult:
    status: str
    text: str = ""
    tables: list[dict] = field(default_factory=list)
    charts: list[dict] = field(default_factory=list)
    source: str = ""


_DOC_STRATEGY_MAP = {
    "fda_label": "regex",
    "fda_review": "mineru",
    "fda_psg": "mineru",
    "ema_smpc": "mineru",
    "ema_epar": "mineru",
    "pmda_if": "mineru",
    "ich_m13a": "mineru",
}


class PDFParserRouter:
    def __init__(self, mineru_client: Optional[MinerUClient] = None):
        self._mineru_client = mineru_client or MinerUClient()

    def get_strategy(self, doc_type: str) -> str:
        return _DOC_STRATEGY_MAP.get(doc_type, "mineru")

    async def parse(self, pdf_path: str, doc_type: str) -> ParseResult:
        strategy = self.get_strategy(doc_type)

        if strategy == "regex":
            return ParseResult(
                status="skipped",
                text="Structured text source, no PDF parsing needed",
                source="regex",
            )

        try:
            mineru_result = await self._mineru_client.parse_pdf(pdf_path)
            return ParseResult(
                status=mineru_result.status,
                text="",
                tables=[{"page": t.page, "csv": t.csv, "caption": t.caption} for t in mineru_result.tables],
                charts=[{"page": c.page, "image_base64": c.image_base64, "caption": c.caption} for c in mineru_result.charts],
                source="mineru",
            )
        except (ConnectionError, TimeoutError, Exception) as e:
            logger.warning(f"MinerU不可用，降级为pdfplumber: {pdf_path} — {e}")
            return await self._fallback_parse(pdf_path)

    async def _fallback_parse(self, pdf_path: str) -> ParseResult:
        try:
            import pdfplumber

            tables = []
            text_parts = []
            with pdfplumber.open(pdf_path) as pdf:
                for i, page in enumerate(pdf.pages):
                    page_text = page.extract_text() or ""
                    if page_text:
                        text_parts.append(page_text)
                    for table in (page.extract_tables() or []):
                        if table:
                            csv_rows = []
                            for row in table:
                                csv_rows.append(",".join(str(c or "") for c in row))
                            tables.append({
                                "page": i + 1,
                                "csv": "\n".join(csv_rows),
                                "caption": f"Table from page {i + 1}",
                            })

            return ParseResult(
                status="success",
                text="\n".join(text_parts),
                tables=tables,
                charts=[],
                source="pdfplumber",
            )
        except ImportError:
            logger.error("pdfplumber未安装，无法降级解析PDF")
            return ParseResult(status="error", text="pdfplumber not available", source="none")
        except Exception as e:
            logger.error(f"pdfplumber解析失败: {e}")
            return ParseResult(status="error", text=str(e), source="pdfplumber_error")
