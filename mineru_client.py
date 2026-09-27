import os
import logging
from dataclasses import dataclass, field
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class PKTable:
    page: int
    csv: str
    caption: str


@dataclass
class PKChart:
    page: int
    image_base64: str
    chart_type: str
    caption: str


@dataclass
class MinerUParseResult:
    status: str
    text_blocks: list[dict] = field(default_factory=list)
    tables: list[PKTable] = field(default_factory=list)
    charts: list[PKChart] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @classmethod
    def from_api_response(cls, data: dict) -> "MinerUParseResult":
        tables = [
            PKTable(page=t.get("page", 0), csv=t.get("csv", ""), caption=t.get("caption", ""))
            for t in data.get("tables", [])
        ]
        charts = [
            PKChart(
                page=c.get("page", 0),
                image_base64=c.get("image_base64", ""),
                chart_type=c.get("type", "unknown"),
                caption=c.get("caption", ""),
            )
            for c in data.get("charts", [])
        ]
        return cls(
            status=data.get("status", "unknown"),
            text_blocks=data.get("text_blocks", []),
            tables=tables,
            charts=charts,
            metadata=data.get("metadata", {}),
        )


class MinerUClient:
    def __init__(self, base_url: Optional[str] = None, timeout: float = 120.0):
        self.base_url = base_url or os.getenv("MINERU_URL", "http://localhost:18766")
        self._client = httpx.AsyncClient(timeout=timeout)

    async def parse_pdf(
        self,
        pdf_path: str,
        modes: Optional[list[str]] = None,
        page_range: Optional[str] = None,
    ) -> MinerUParseResult:
        if modes is None:
            modes = ["text", "table", "chart"]
        payload = {
            "pdf_path": pdf_path,
            "extract_modes": modes,
        }
        if page_range:
            payload["page_range"] = page_range

        response = await self._client.post(
            f"{self.base_url}/parse-pdf",
            json=payload,
        )
        response.raise_for_status()
        return MinerUParseResult.from_api_response(response.json())

    async def extract_pk_tables(self, pdf_path: str) -> list[PKTable]:
        result = await self.parse_pdf(pdf_path, modes=["table"])
        pk_keywords = ["pk", "pharmacokinet", "cmax", "auc", "tmax", "half-life", "t1/2", "bioavail"]
        pk_tables = []
        for table in result.tables:
            caption_lower = table.caption.lower()
            csv_lower = table.csv.lower()
            if any(kw in caption_lower or kw in csv_lower for kw in pk_keywords):
                pk_tables.append(table)
        return pk_tables if pk_tables else result.tables

    async def extract_pk_charts(self, pdf_path: str) -> list[PKChart]:
        result = await self.parse_pdf(pdf_path, modes=["chart"])
        pk_keywords = ["concentration", "plasma", "pk", "pharmacokinet", "curve", "mean"]
        pk_charts = []
        for chart in result.charts:
            caption_lower = chart.caption.lower()
            if any(kw in caption_lower for kw in pk_keywords):
                pk_charts.append(chart)
        return pk_charts if pk_charts else result.charts

    async def health_check(self) -> bool:
        try:
            response = await self._client.get(f"{self.base_url}/health", timeout=5.0)
            return response.status_code == 200
        except (httpx.ConnectError, httpx.TimeoutException):
            return False

    async def close(self):
        await self._client.aclose()
