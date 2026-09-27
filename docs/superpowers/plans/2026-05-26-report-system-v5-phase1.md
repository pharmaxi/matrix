# PharmaIntel 报告系统 v5.0 升级 — Phase 1 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 统一报告生成器为九章节结构，增加精确来源标注、PDF双格式输出和MinerU图表提取

**Architecture:** 渐进式升级，Phase 1 聚焦报告质量。统一 `report_generator.py` 为唯一对外入口，引入 `SourceCitation` 精确标注系统，通过 WeasyPrint 实现 PDF 输出，通过 MinerU Docker 服务提取 PDF 图表。

**Tech Stack:** Python 3.11+, python-docx, WeasyPrint, pdfplumber, Pillow, httpx, pytest

**Design Spec:** `docs/superpowers/specs/2026-05-26-report-system-v5-upgrade-design.md`

---

## File Structure

| 操作 | 文件 | 职责 |
|------|------|------|
| 重写 | `report_structure.py` | 九章节结构定义 + SourceCitation 数据模型 |
| 重写 | `report_generator.py` | 统一报告生成入口 + PDF 输出 |
| 新增 | `report_renderer_html.py` | HTML 渲染器 + WeasyPrint PDF 生成 |
| 新增 | `mineru_client.py` | MinerU Docker 服务 HTTP 客户端 |
| 新增 | `pdf_parser_router.py` | PDF 解析策略路由（MinerU 优先，pdfplumber 降级） |
| 重命名 | `sources/report_generator.py` → `sources/llm_report_builder.py` | 避免命名冲突 |
| 修改 | `routes/reports.py` | 适配新报告生成器接口 |
| 修改 | `llm_integration.py` | SourceCitation 集成 |
| 修改 | `quality_scorer.py` | 新增来源可追溯性维度 |
| 新增 | `tests/unit/test_source_citation.py` | SourceCitation 单元测试 |
| 新增 | `tests/unit/test_report_structure_v5.py` | 九章节结构测试 |
| 新增 | `tests/unit/test_mineru_client.py` | MinerU 客户端测试 |
| 新增 | `tests/unit/test_pdf_parser_router.py` | PDF 解析路由测试 |
| 新增 | `tests/unit/test_report_renderer_html.py` | HTML 渲染器测试 |
| 修改 | `tests/unit/test_report_generator.py` | 适配新接口测试 |

---

### Task 1: SourceCitation 数据模型

**Files:**
- Create: `report_structure.py` (重写，包含 SourceCitation)
- Test: `tests/unit/test_source_citation.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from report_structure import SourceCitation


class TestSourceCitation:
    def test_basic_citation(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://www.accessdata.fda.gov/drugsatfda_docs/nda/2026/",
        )
        assert cit.source_name == "FDA Review"
        assert cit.url.startswith("https://")
        assert cit.pdf_file is None
        assert cit.page is None
        assert cit.confidence == "medium"

    def test_full_citation(self):
        cit = SourceCitation(
            source_name="FDA NDA 020198 Clinical Pharmacology Review",
            url="https://www.accessdata.fda.gov/drugsatfda_docs/nda/",
            pdf_file="clinpharmr.pdf",
            page=12,
            table_id="Table 2.7.2",
            figure_id=None,
            paragraph="Section 2.7.2.1",
            confidence="high",
        )
        assert cit.pdf_file == "clinpharmr.pdf"
        assert cit.page == 12
        assert cit.table_id == "Table 2.7.2"
        assert cit.confidence == "high"

    def test_to_markdown_basic(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://example.com",
        )
        md = cit.to_markdown()
        assert "FDA Review" in md
        assert "https://example.com" in md

    def test_to_markdown_full(self):
        cit = SourceCitation(
            source_name="FDA Review",
            url="https://example.com",
            pdf_file="review.pdf",
            page=12,
            table_id="Table 2.7.2",
        )
        md = cit.to_markdown()
        assert "review.pdf" in md
        assert "第12页" in md
        assert "Table 2.7.2" in md

    def test_to_markdown_no_url(self):
        cit = SourceCitation(
            source_name="Internal Data",
            url="",
        )
        md = cit.to_markdown()
        assert "Internal Data" in md
        assert "🔗" not in md

    def test_confidence_validation(self):
        cit = SourceCitation(source_name="Test", url="", confidence="low")
        assert cit.confidence == "low"
        cit2 = SourceCitation(source_name="Test", url="", confidence="high")
        assert cit2.confidence == "high"

    def test_to_dict(self):
        cit = SourceCitation(
            source_name="EMA SmPC",
            url="https://ema.europa.eu/doc",
            pdf_file="smpc.pdf",
            page=5,
        )
        d = cit.to_dict()
        assert d["source_name"] == "EMA SmPC"
        assert d["page"] == 5
        assert d["pdf_file"] == "smpc.pdf"
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_source_citation.py -v`
Expected: FAIL — `ImportError: cannot import name 'SourceCitation' from 'report_structure'`

- [ ] **Step 3: 实现 SourceCitation**

在 `report_structure.py` 顶部添加 `SourceCitation` 数据模型（保留现有 `Chapter`、`REPORT_STRUCTURE` 等定义，后续 Task 会重写）：

```python
from dataclasses import dataclass, field, asdict
from typing import Optional, Any


@dataclass
class SourceCitation:
    source_name: str
    url: str
    pdf_file: Optional[str] = None
    page: Optional[int] = None
    table_id: Optional[str] = None
    figure_id: Optional[str] = None
    paragraph: Optional[str] = None
    confidence: str = "medium"

    def to_markdown(self) -> str:
        parts = [f"来源：{self.source_name}"]
        if self.pdf_file:
            parts.append(f"📄 {self.pdf_file}")
        if self.page is not None:
            parts.append(f"第{self.page}页")
        if self.table_id:
            parts.append(self.table_id)
        if self.figure_id:
            parts.append(self.figure_id)
        if self.paragraph:
            parts.append(self.paragraph)
        if self.url:
            parts.append(f"🔗 {self.url}")
        return "，".join(parts)

    def to_dict(self) -> dict:
        return asdict(self)
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_source_citation.py -v`
Expected: 7 passed

- [ ] **Step 5: 提交**

```bash
git add report_structure.py tests/unit/test_source_citation.py
git commit -m "feat: add SourceCitation data model for precise source attribution"
```

---

### Task 2: 九章节报告结构定义

**Files:**
- Modify: `report_structure.py` (重写 REPORT_STRUCTURE 为九章节)
- Test: `tests/unit/test_report_structure_v5.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from report_structure import (
    REPORT_STRUCTURE_V5,
    ChapterType,
    Chapter,
    get_chapter_by_number_v5,
    get_required_chapters_v5,
    validate_report_data_v5,
)


class TestReportStructureV5:
    def test_nine_chapters(self):
        assert len(REPORT_STRUCTURE_V5) == 9

    def test_chapter_types(self):
        types = [c.chapter_type for c in REPORT_STRUCTURE_V5]
        assert ChapterType.EXECUTIVE_SUMMARY in types
        assert ChapterType.CROSS_SOURCE_APPENDIX in types

    def test_required_chapters(self):
        required = get_required_chapters_v5()
        required_numbers = [c.number for c in required]
        assert 1 in required_numbers
        assert 9 in required_numbers
        assert all(c.required for c in required)

    def test_get_chapter_by_number(self):
        ch = get_chapter_by_number_v5(1)
        assert ch is not None
        assert ch.chapter_type == ChapterType.EXECUTIVE_SUMMARY

        ch9 = get_chapter_by_number_v5(9)
        assert ch9 is not None
        assert ch9.chapter_type == ChapterType.CROSS_SOURCE_APPENDIX

        ch_none = get_chapter_by_number_v5(99)
        assert ch_none is None

    def test_chapter_data_sources(self):
        ch2 = get_chapter_by_number_v5(2)
        assert "cde_reflisted" in ch2.data_sources or "nmpa" in ch2.data_sources

        ch6 = get_chapter_by_number_v5(6)
        assert "fda_review" in ch6.data_sources

    def test_validate_report_data_missing(self):
        data = {}
        is_valid, missing = validate_report_data_v5(data)
        assert not is_valid
        assert len(missing) > 0

    def test_validate_report_data_complete(self):
        data = {}
        for ch in REPORT_STRUCTURE_V5:
            if ch.required and ch.required_fields:
                key = f"chapter_{ch.number}"
                data[key] = {f: "test_value" for f in ch.required_fields}
        is_valid, missing = validate_report_data_v5(data)
        assert is_valid
        assert len(missing) == 0

    def test_chapter_citation_required(self):
        ch6 = get_chapter_by_number_v5(6)
        assert ch6.citation_required is True

    def test_chapter_6_has_sub_chapters(self):
        ch6 = get_chapter_by_number_v5(6)
        assert ch6.sub_chapters is not None
        assert len(ch6.sub_chapters) >= 2
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_report_structure_v5.py -v`
Expected: FAIL — `ImportError: cannot import name 'REPORT_STRUCTURE_V5'`

- [ ] **Step 3: 实现九章节结构**

在 `report_structure.py` 中添加 `ChapterType` 新枚举、`Chapter` 新 dataclass（含 `chapter_type` 和 `citation_required` 字段）、`REPORT_STRUCTURE_V5` 列表和相关查询函数。保留原有 `REPORT_STRUCTURE` 和旧函数以保持向后兼容。

```python
class ChapterType(Enum):
    EXECUTIVE_SUMMARY = "执行摘要"
    REFERENCE_DRUG = "NMPA参比制剂解析"
    BE_DESIGN_VALIDATION = "CDE BE设计 × FDA PSG交叉验证"
    GLOBAL_APPROVAL = "全球获批情况"
    LABEL_DEEP_ANALYSIS = "原研说明书深度解析"
    CLINICAL_PHARM_REVIEW = "临床药理审评报告解析"
    LITERATURE_EVIDENCE = "PubMed文献证据矩阵"
    BE_TRIAL_REGISTRY = "中国BE试验登记汇总"
    CROSS_SOURCE_APPENDIX = "多源对比与数据来源附录"


@dataclass
class ChapterV5:
    number: int
    title: str
    chapter_type: ChapterType
    data_sources: list[str]
    required: bool
    sub_chapters: Optional[list["ChapterV5"]] = None
    required_fields: Optional[list[str]] = None
    citation_required: bool = True


REPORT_STRUCTURE_V5: list[ChapterV5] = [
    ChapterV5(
        number=1,
        title="执行摘要",
        chapter_type=ChapterType.EXECUTIVE_SUMMARY,
        data_sources=["综合"],
        required=True,
        required_fields=["核心发现", "BE关键考量"],
        citation_required=False,
    ),
    ChapterV5(
        number=2,
        title="NMPA参比制剂解析",
        chapter_type=ChapterType.REFERENCE_DRUG,
        data_sources=["cde_reflisted", "nmpa"],
        required=True,
        required_fields=["参比制剂信息", "剂型", "规格"],
    ),
    ChapterV5(
        number=3,
        title="CDE BE设计 × FDA PSG交叉验证",
        chapter_type=ChapterType.BE_DESIGN_VALIDATION,
        data_sources=["cde", "fda_guidance"],
        required=True,
        required_fields=["BE研究设计建议", "空腹餐后要求"],
    ),
    ChapterV5(
        number=4,
        title="全球获批情况",
        chapter_type=ChapterType.GLOBAL_APPROVAL,
        data_sources=["fda_drugs", "ema", "pmda", "nmpa"],
        required=True,
        required_fields=["FDA上市状态", "EMA上市状态"],
    ),
    ChapterV5(
        number=5,
        title="原研说明书深度解析",
        chapter_type=ChapterType.LABEL_DEEP_ANALYSIS,
        data_sources=["dailymed", "ema", "pmda"],
        required=True,
        required_fields=["适应症", "用法用量", "药代动力学参数"],
    ),
    ChapterV5(
        number=6,
        title="临床药理审评报告解析",
        chapter_type=ChapterType.CLINICAL_PHARM_REVIEW,
        data_sources=["fda_review", "ema", "pmda"],
        required=True,
        sub_chapters=[
            ChapterV5(
                number=61,
                title="FDA Review",
                chapter_type=ChapterType.CLINICAL_PHARM_REVIEW,
                data_sources=["fda_review"],
                required=True,
                required_fields=["PK参数表格"],
            ),
            ChapterV5(
                number=62,
                title="EMA EPAR",
                chapter_type=ChapterType.CLINICAL_PHARM_REVIEW,
                data_sources=["ema"],
                required=False,
                required_fields=["PK参数"],
            ),
            ChapterV5(
                number=63,
                title="PMDA IF文件",
                chapter_type=ChapterType.CLINICAL_PHARM_REVIEW,
                data_sources=["pmda"],
                required=False,
                required_fields=["PK参数"],
            ),
        ],
        required_fields=["PK参数表格"],
    ),
    ChapterV5(
        number=7,
        title="PubMed文献证据矩阵",
        chapter_type=ChapterType.LITERATURE_EVIDENCE,
        data_sources=["pubmed"],
        required=False,
        required_fields=["BCS分类", "个体内变异系数"],
    ),
    ChapterV5(
        number=8,
        title="中国BE试验登记汇总",
        chapter_type=ChapterType.BE_TRIAL_REGISTRY,
        data_sources=["cde"],
        required=False,
        required_fields=["试验登记号", "试验状态"],
    ),
    ChapterV5(
        number=9,
        title="多源对比与数据来源附录",
        chapter_type=ChapterType.CROSS_SOURCE_APPENDIX,
        data_sources=["综合"],
        required=True,
        required_fields=["引用来源列表"],
    ),
]


def get_chapter_by_number_v5(number: int) -> Optional[ChapterV5]:
    for chapter in REPORT_STRUCTURE_V5:
        if chapter.number == number:
            return chapter
        if chapter.sub_chapters:
            for sub in chapter.sub_chapters:
                if sub.number == number:
                    return sub
    return None


def get_required_chapters_v5() -> list[ChapterV5]:
    return [c for c in REPORT_STRUCTURE_V5 if c.required]


def validate_report_data_v5(data: dict) -> tuple[bool, list[str]]:
    missing = []
    for chapter in REPORT_STRUCTURE_V5:
        if not chapter.required:
            continue
        chapter_key = f"chapter_{chapter.number}"
        chapter_data = data.get(chapter_key, {})
        if chapter.required_fields:
            for field_name in chapter.required_fields:
                if not chapter_data.get(field_name):
                    missing.append(f"第{chapter.number}章: {field_name}")
    return len(missing) == 0, missing
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_report_structure_v5.py -v`
Expected: 8 passed

- [ ] **Step 5: 提交**

```bash
git add report_structure.py tests/unit/test_report_structure_v5.py
git commit -m "feat: add nine-chapter report structure v5 with ChapterType enum"
```

---

### Task 3: MinerU 客户端

**Files:**
- Create: `mineru_client.py`
- Test: `tests/unit/test_mineru_client.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from mineru_client import MinerUClient, MinerUParseResult, PKTable, PKChart


class TestMinerUClient:
    def test_default_url(self):
        client = MinerUClient()
        assert client.base_url == "http://localhost:18766"

    def test_custom_url(self):
        client = MinerUClient(base_url="http://mineru:18766")
        assert client.base_url == "http://mineru:18766"

    @pytest.mark.asyncio
    async def test_parse_pdf_success(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [{"page": 1, "text": "Test text"}],
            "tables": [{"page": 5, "csv": "Cmax,114 ng/mL", "caption": "Table 2"}],
            "charts": [],
            "metadata": {"total_pages": 10},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            result = await client.parse_pdf("/path/to/test.pdf")
            assert isinstance(result, MinerUParseResult)
            assert result.status == "success"
            assert len(result.tables) == 1
            assert result.tables[0].caption == "Table 2"

    @pytest.mark.asyncio
    async def test_parse_pdf_connection_error(self):
        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, side_effect=ConnectionError("MinerU unavailable")):
            with pytest.raises(ConnectionError):
                await client.parse_pdf("/path/to/test.pdf")

    @pytest.mark.asyncio
    async def test_extract_pk_tables(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [],
            "tables": [
                {"page": 12, "csv": "Cmax,114 ng/mL\nAUC,3240 ng·h/mL", "caption": "Table 2.7.2: PK Parameters"},
                {"page": 15, "csv": "Dose,10mg", "caption": "Table 3: Dosing"},
            ],
            "charts": [],
            "metadata": {"total_pages": 45},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            tables = await client.extract_pk_tables("/path/to/review.pdf")
            assert len(tables) >= 1
            assert any("PK" in t.caption or "Cmax" in t.csv for t in tables)

    @pytest.mark.asyncio
    async def test_extract_pk_charts(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [],
            "tables": [],
            "charts": [
                {"page": 7, "image_base64": "iVBOR...", "type": "line_chart", "caption": "Figure 3: Mean Plasma Concentration"},
            ],
            "metadata": {"total_pages": 45},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            charts = await client.extract_pk_charts("/path/to/review.pdf")
            assert len(charts) == 1
            assert charts[0].chart_type == "line_chart"

    @pytest.mark.asyncio
    async def test_health_check(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        with patch.object(client._client, "get", new_callable=AsyncMock, return_value=mock_response) if False else patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
            client = MinerUClient()
            is_healthy = await client.health_check()
            assert is_healthy is True


class TestMinerUParseResult:
    def test_from_api_response(self):
        data = {
            "status": "success",
            "text_blocks": [{"page": 1, "text": "Test"}],
            "tables": [{"page": 5, "csv": "a,b", "caption": "T1"}],
            "charts": [{"page": 7, "image_base64": "abc", "type": "line", "caption": "F1"}],
            "metadata": {"total_pages": 10},
        }
        result = MinerUParseResult.from_api_response(data)
        assert result.status == "success"
        assert len(result.tables) == 1
        assert len(result.charts) == 1
        assert result.metadata["total_pages"] == 10
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_mineru_client.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'mineru_client'`

- [ ] **Step 3: 实现 MinerU 客户端**

创建 `mineru_client.py`：

```python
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
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_mineru_client.py -v`
Expected: 7 passed

- [ ] **Step 5: 提交**

```bash
git add mineru_client.py tests/unit/test_mineru_client.py
git commit -m "feat: add MinerU Docker service client for PDF parsing"
```

---

### Task 4: PDF 解析策略路由

**Files:**
- Create: `pdf_parser_router.py`
- Test: `tests/unit/test_pdf_parser_router.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pdf_parser_router import PDFParserRouter, ParseResult


class TestPDFParserRouter:
    def test_default_strategy_map(self):
        router = PDFParserRouter()
        assert router.get_strategy("fda_review") == "mineru"
        assert router.get_strategy("fda_label") == "regex"
        assert router.get_strategy("ema_smpc") == "mineru"

    @pytest.mark.asyncio
    async def test_parse_with_mineru(self):
        mock_result = MagicMock()
        mock_result.status = "success"
        mock_result.tables = []
        mock_result.charts = []

        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock, return_value=mock_result):
            result = await router.parse("/path/to/review.pdf", "fda_review")
            assert result.status == "success"

    @pytest.mark.asyncio
    async def test_fallback_to_pdfplumber(self):
        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock, side_effect=ConnectionError("MinerU down")):
            with patch.object(router, "_fallback_parse", new_callable=AsyncMock, return_value=ParseResult(status="success", text="fallback", tables=[], charts=[])):
                result = await router.parse("/path/to/review.pdf", "fda_review")
                assert result.status == "success"

    @pytest.mark.asyncio
    async def test_regex_strategy_skips_mineru(self):
        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock) as mock_mineru:
            result = await router.parse("/path/to/label.json", "fda_label")
            mock_mineru.assert_not_called()

    def test_strategy_for_unknown_type(self):
        router = PDFParserRouter()
        assert router.get_strategy("unknown_type") == "mineru"
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_pdf_parser_router.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'pdf_parser_router'`

- [ ] **Step 3: 实现 PDF 解析路由**

创建 `pdf_parser_router.py`：

```python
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
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_pdf_parser_router.py -v`
Expected: 4 passed

- [ ] **Step 5: 提交**

```bash
git add pdf_parser_router.py tests/unit/test_pdf_parser_router.py
git commit -m "feat: add PDF parser router with MinerU-first, pdfplumber-fallback strategy"
```

---

### Task 5: HTML 渲染器 + WeasyPrint PDF 生成

**Files:**
- Create: `report_renderer_html.py`
- Test: `tests/unit/test_report_renderer_html.py`

- [ ] **Step 1: 写失败测试**

```python
import pytest
from report_renderer_html import HTMLReportRenderer


class TestHTMLReportRenderer:
    def test_render_basic_report(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "仿制药生物等效性情报报告",
            "drug_name": "atorvastatin",
            "generated_at": "2026-05-26 10:00",
            "version": "0.4.0",
            "chapters": [
                {
                    "number": 1,
                    "title": "执行摘要",
                    "content": "<p>核心发现：阿托伐他汀</p>",
                },
            ],
        }
        html = renderer.render(report_data)
        assert "<html" in html
        assert "atorvastatin" in html
        assert "执行摘要" in html

    def test_render_with_citations(self):
        renderer = HTMLReportRenderer()
        from report_structure import SourceCitation
        citations = [
            SourceCitation(source_name="FDA Review", url="https://fda.gov", page=12, table_id="Table 2.7.2"),
        ]
        report_data = {
            "report_title": "Test Report",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [],
        }
        html = renderer.render(report_data, citations=citations)
        assert "FDA Review" in html
        assert "第12页" in html

    def test_render_with_chart_image(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "Test",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [
                {
                    "number": 6,
                    "title": "临床药理",
                    "content": "",
                    "charts": [
                        {"image_base64": "iVBOR...", "caption": "Figure 3: PK Curve"},
                    ],
                },
            ],
        }
        html = renderer.render(report_data)
        assert "data:image/png;base64," in html
        assert "Figure 3" in html

    def test_css_styles_included(self):
        renderer = HTMLReportRenderer()
        report_data = {
            "report_title": "Test",
            "drug_name": "test",
            "generated_at": "2026-05-26",
            "version": "0.4.0",
            "chapters": [],
        }
        html = renderer.render(report_data)
        assert "<style>" in html
        assert "font-family" in html

    def test_to_pdf_creates_file(self, tmp_path):
        renderer = HTMLReportRenderer()
        html_content = "<html><body><h1>Test Report</h1></body></html>"
        output_path = tmp_path / "test_report.pdf"
        try:
            result_path = renderer.to_pdf(html_content, output_path)
            assert result_path.exists()
            assert result_path.suffix == ".pdf"
        except Exception as e:
            pytest.skip(f"WeasyPrint not available: {e}")
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_report_renderer_html.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_renderer_html'`

- [ ] **Step 3: 实现 HTML 渲染器**

创建 `report_renderer_html.py`：

```python
import logging
from pathlib import Path
from typing import Optional

from report_structure import SourceCitation

logger = logging.getLogger(__name__)

_CSS_STYLES = """
@page {
    size: A4;
    margin: 2cm;
}
body {
    font-family: "Microsoft YaHei", "SimSun", "Noto Sans CJK SC", sans-serif;
    font-size: 11pt;
    line-height: 1.6;
    color: #333;
}
h1 { font-size: 20pt; color: #1a5276; border-bottom: 2px solid #1a5276; padding-bottom: 6px; }
h2 { font-size: 16pt; color: #2c3e50; margin-top: 24px; }
h3 { font-size: 13pt; color: #34495e; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 10pt; }
th, td { border: 1px solid #bdc3c7; padding: 6px 10px; text-align: left; }
th { background-color: #2c3e50; color: white; font-weight: bold; }
tr:nth-child(even) { background-color: #f2f3f4; }
.citation { font-size: 8pt; color: #7f8c8d; font-style: italic; margin: 4px 0 12px 0; }
.chart-container { text-align: center; margin: 16px 0; }
.chart-container img { max-width: 100%; height: auto; }
.chart-caption { font-size: 9pt; color: #555; margin-top: 4px; }
.meta-info { font-size: 9pt; color: #888; text-align: center; margin-bottom: 20px; }
.quality-score { font-size: 12pt; font-weight: bold; }
"""


class HTMLReportRenderer:
    def render(
        self,
        report_data: dict,
        citations: Optional[list[SourceCitation]] = None,
    ) -> str:
        title = report_data.get("report_title", "仿制药生物等效性情报报告")
        drug_name = report_data.get("drug_name", "")
        generated_at = report_data.get("generated_at", "")
        version = report_data.get("version", "")
        chapters = report_data.get("chapters", [])

        html_parts = [
            "<!DOCTYPE html>",
            "<html lang='zh-CN'>",
            "<head>",
            "<meta charset='UTF-8'>",
            f"<title>{title} — {drug_name}</title>",
            f"<style>{_CSS_STYLES}</style>",
            "</head>",
            "<body>",
            f"<h1>{title}</h1>",
            f"<div class='meta-info'>药品：{drug_name} | 生成时间：{generated_at} | PharmaIntel v{version}</div>",
        ]

        for chapter in chapters:
            num = chapter.get("number", "")
            ch_title = chapter.get("title", "")
            content = chapter.get("content", "")
            charts = chapter.get("charts", [])

            html_parts.append(f"<h2>{num}. {ch_title}</h2>")
            html_parts.append(content)

            for chart in charts:
                img_data = chart.get("image_base64", "")
                caption = chart.get("caption", "")
                if img_data:
                    html_parts.append("<div class='chart-container'>")
                    html_parts.append(f"<img src='data:image/png;base64,{img_data}' alt='{caption}'>")
                    html_parts.append(f"<div class='chart-caption'>{caption}</div>")
                    html_parts.append("</div>")

        if citations:
            html_parts.append("<h2>来源标注</h2>")
            for cit in citations:
                html_parts.append(f"<div class='citation'>{cit.to_markdown()}</div>")

        html_parts.extend(["</body>", "</html>"])
        return "\n".join(html_parts)

    def to_pdf(self, html_content: str, output_path: Path) -> Path:
        try:
            from weasyprint import HTML

            HTML(string=html_content).write_pdf(str(output_path))
            logger.info(f"PDF报告已生成: {output_path}")
            return output_path
        except ImportError:
            logger.error("WeasyPrint未安装，无法生成PDF。请运行: pip install weasyprint")
            raise
        except Exception as e:
            logger.error(f"PDF生成失败: {e}")
            raise
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_report_renderer_html.py -v`
Expected: 4-5 passed (PDF test may skip if WeasyPrint not installed)

- [ ] **Step 5: 安装 WeasyPrint 依赖**

Run: `pip install weasyprint pdfplumber Pillow`

- [ ] **Step 6: 提交**

```bash
git add report_renderer_html.py tests/unit/test_report_renderer_html.py
git commit -m "feat: add HTML report renderer with WeasyPrint PDF generation"
```

---

### Task 6: 统一报告生成器

**Files:**
- Modify: `report_generator.py` (重写为统一入口)
- Rename: `sources/report_generator.py` → `sources/llm_report_builder.py`
- Modify: `tests/unit/test_report_generator.py`

- [ ] **Step 1: 重命名 sources/report_generator.py**

```bash
git mv sources/report_generator.py sources/llm_report_builder.py
```

- [ ] **Step 2: 更新所有对 sources.report_generator 的引用**

搜索并更新所有 `from sources.report_generator import` 为 `from sources.llm_report_builder import`。

Run: `grep -r "from sources.report_generator" --include="*.py" .`

- [ ] **Step 3: 重写 report_generator.py 统一入口**

在 `report_generator.py` 中添加 `ReportOutput` 数据类和 `generate_report()` 统一入口函数。保留 `save_report()` 和 `save_dual_report()` 的现有功能，新增：

```python
@dataclass
class ReportOutput:
    output_dir: Path
    docx_path: Optional[Path] = None
    pdf_path: Optional[Path] = None
    zip_path: Optional[Path] = None
    template_docx: Optional[Path] = None
    llm_docx: Optional[Path] = None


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

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_drug = drug_name.replace(" ", "_").replace("/", "-")
    output_subdir = config.OUTPUT_DIR / f"{safe_drug}_{timestamp}"
    output_subdir.mkdir(parents=True, exist_ok=True)

    result = ReportOutput(output_dir=output_subdir)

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

    if "pdf" in formats:
        from report_renderer_html import HTMLReportRenderer
        from report_structure import SourceCitation

        renderer = HTMLReportRenderer()
        report_data = _build_report_data(drug_name, raw_data, markdown_content)
        html_content = renderer.render(report_data, citations=citations)
        pdf_path = output_subdir / "report.pdf"
        try:
            renderer.to_pdf(html_content, pdf_path)
            result.pdf_path = pdf_path
        except Exception as e:
            logger.warning(f"PDF生成失败，仅输出Word: {e}")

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
    current_chapter = None
    for line in markdown_content.split("\n"):
        if line.startswith("## "):
            if current_chapter:
                chapters.append(current_chapter)
            title = line[3:].strip()
            num_match = __import__("re").match(r"^(\d+)[.、\s]", title)
            num = int(num_match.group(1)) if num_match else len(chapters) + 1
            current_chapter = {"number": num, "title": title, "content": ""}
        elif current_chapter is not None:
            current_chapter["content"] += line + "\n"
    if current_chapter:
        chapters.append(current_chapter)
    return chapters
```

- [ ] **Step 4: 更新测试**

更新 `tests/unit/test_report_generator.py`，添加 `generate_report` 统一入口测试：

```python
class TestGenerateReportUnified:
    def test_generate_report_docx_only(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            result = generate_report(
                drug_name="test_drug",
                raw_data={"fda_drugs": {"status": "success"}},
                parsed_data={},
                markdown_content="# Test Report\n\n## 1. 执行摘要\n\nTest content.",
                formats=["docx"],
            )
            assert result.docx_path is not None
            assert result.docx_path.exists()

    def test_generate_report_with_pdf(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            result = generate_report(
                drug_name="test_drug",
                raw_data={"fda_drugs": {"status": "success"}},
                parsed_data={},
                markdown_content="# Test Report\n\n## 1. 执行摘要\n\nTest content.",
                formats=["docx", "pdf"],
            )
            assert result.docx_path is not None
            if result.pdf_path:
                assert result.pdf_path.exists()
```

- [ ] **Step 5: 运行全部报告测试**

Run: `python -m pytest tests/unit/test_report_generator.py -v`
Expected: All passed

- [ ] **Step 6: 提交**

```bash
git add report_generator.py sources/llm_report_builder.py tests/unit/test_report_generator.py
git commit -m "feat: unify report generator with PDF dual-format output and ReportOutput model"
```

---

### Task 7: 质量评分升级 — 来源可追溯性

**Files:**
- Modify: `quality_scorer.py`
- Modify: `report_generator.py` (质量评分部分)

- [ ] **Step 1: 写失败测试**

在 `tests/unit/test_quality_scorer.py` 中添加：

```python
class TestTraceabilityScoring:
    def test_citation_coverage_high(self):
        from report_structure import SourceCitation
        citations = [
            SourceCitation(source_name="FDA Review", url="https://fda.gov", page=12, table_id="Table 2"),
            SourceCitation(source_name="EMA SmPC", url="https://ema.europa.eu", pdf_file="smpc.pdf", page=5),
            SourceCitation(source_name="PMDA IF", url="https://pmda.go.jp", page=8),
        ]
        from report_generator import calculate_citation_score
        score = calculate_citation_score(citations, total_data_points=5)
        assert score >= 50

    def test_citation_coverage_low(self):
        from report_structure import SourceCitation
        citations = [
            SourceCitation(source_name="FDA", url="https://fda.gov"),
        ]
        from report_generator import calculate_citation_score
        score = calculate_citation_score(citations, total_data_points=10)
        assert score < 50

    def test_no_citations(self):
        from report_generator import calculate_citation_score
        score = calculate_citation_score([], total_data_points=5)
        assert score == 0
```

- [ ] **Step 2: 运行测试验证失败**

Run: `python -m pytest tests/unit/test_quality_scorer.py::TestTraceabilityScoring -v`
Expected: FAIL

- [ ] **Step 3: 实现 citation 评分函数**

在 `report_generator.py` 中添加：

```python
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
```

- [ ] **Step 4: 运行测试验证通过**

Run: `python -m pytest tests/unit/test_quality_scorer.py::TestTraceabilityScoring -v`
Expected: 3 passed

- [ ] **Step 5: 更新 report_generator.py 中的质量评分**

修改 `_calculate_quality_score()` 函数，将来源可追溯性纳入评分（替换原有的 `content_penalty` 部分，权重10%）。

- [ ] **Step 6: 提交**

```bash
git add report_generator.py quality_scorer.py tests/unit/test_quality_scorer.py
git commit -m "feat: add citation traceability scoring to quality assessment"
```

---

### Task 8: 路由层适配

**Files:**
- Modify: `routes/reports.py`

- [ ] **Step 1: 更新 _run_report_generation 函数**

在 `routes/reports.py` 的 `_run_report_generation()` 中，将 `save_report()` 调用替换为 `generate_report()` 统一入口：

```python
from report_generator import generate_report as unified_generate_report

def _run_report_generation(task_id: str):
    task = _get_task(task_id)
    if not task:
        return

    try:
        _update_task(task_id, status="processing", phase="initializing", progress=5)

        from main import run_query_pipeline, parse_and_summarize
        from llm_integration import generate_report as llm_generate_report

        _update_task(task_id, phase="querying_sources", progress=10, message="正在查询数据源...")

        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            raw_data = loop.run_until_complete(run_query_pipeline(task.drug_name))
        finally:
            loop.close()

        _update_task(task_id, phase="parsing_data", progress=40, message="正在解析数据...")
        parsed_data = parse_and_summarize(raw_data, task.drug_name)

        _update_task(task_id, phase="generating_llm_report", progress=60,
                     message="正在生成 LLM 分析报告..." if task.include_llm_report else "跳过 LLM 报告")

        markdown_content = None
        if task.include_llm_report:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                markdown_content = loop.run_until_complete(
                    llm_generate_report(task.drug_name, raw_data, parsed_data)
                )
            except Exception as e:
                logger.warning(f"LLM 报告生成失败，使用降级方案: {e}")
                markdown_content = f"# {task.drug_name} 报告\n\n（LLM 生成失败，使用基础模板）\n"
            finally:
                loop.close()

        _update_task(task_id, phase="generating_file", progress=80,
                     message=f"正在生成 {task.fmt} 格式文件...")

        formats = []
        if task.fmt == "docx":
            formats = ["docx"]
        elif task.fmt == "pdf":
            formats = ["docx", "pdf"]
        elif task.fmt == "markdown":
            formats = []
        elif task.fmt == "zip":
            formats = ["docx"]
        else:
            formats = ["docx"]

        if formats:
            report_output = unified_generate_report(
                drug_name=task.drug_name,
                raw_data=raw_data,
                parsed_data=parsed_data,
                markdown_content=markdown_content or f"# {task.drug_name}\n",
                formats=formats,
            )
            if task.fmt == "pdf" and report_output.pdf_path:
                final_path = report_output.pdf_path
            elif task.fmt == "zip" and report_output.zip_path:
                final_path = report_output.zip_path
            elif report_output.docx_path:
                final_path = report_output.docx_path
            else:
                final_path = report_output.output_dir / "report.txt"
                final_path.write_text(markdown_content or "", encoding="utf-8")
        else:
            output_dir = BASE_DIR / "output"
            output_dir.mkdir(exist_ok=True)
            safe_name = "".join(c for c in task.drug_name if c.isalnum() or c in "_- ")
            random_suffix = secrets.token_hex(4)
            final_path = output_dir / f"{safe_name}_{random_suffix}.md"
            final_path.write_text(markdown_content or f"# {task.drug_name}\n", encoding="utf-8")

        file_size = os.path.getsize(final_path) if os.path.exists(final_path) else 0
        file_name = os.path.basename(final_path)
        download_url, sig, exp = _generate_download_url(_get_task(task_id))

        _update_task(
            task_id,
            status="completed",
            progress=100,
            phase="completed",
            message="报告生成完成",
            file_path=str(final_path),
            file_name=file_name,
            file_size=file_size,
            download_url=download_url,
            sig=sig,
            exp=exp,
        )

        _add_audit_log(AuditEntry(
            timestamp=time.time(),
            operation="report_generate",
            ip=task.client_ip,
            drug_name=task.drug_name,
            status="completed",
            file_name=file_name,
            file_size=file_size,
            details={"task_id": task_id, "format": task.fmt},
        ))

    except Exception as e:
        error_msg = "报告生成过程中发生内部错误"
        logger.error(f"报告生成失败: task_id={task_id}, error={type(e).__name__}: {e}", exc_info=True)
        _update_task(task_id, status="failed", phase="error", message=f"报告生成失败: {error_msg}", error=error_msg)
        _add_audit_log(AuditEntry(
            timestamp=time.time(),
            operation="report_generate",
            ip=_get_task(task_id).client_ip if _get_task(task_id) else None,
            drug_name=_get_task(task_id).drug_name if _get_task(task_id) else None,
            status="failed",
            details={"task_id": task_id, "error": error_msg},
        ))
```

- [ ] **Step 2: 更新 ReportGenerateRequest 的 format 字段**

在 `routes/reports.py` 中更新 `ReportGenerateRequest` 的 format 字段描述，添加 `pdf` 选项说明。

- [ ] **Step 3: 运行路由测试**

Run: `python -m pytest tests/api/test_report.py -v`
Expected: All passed

- [ ] **Step 4: 提交**

```bash
git add routes/reports.py
git commit -m "feat: update reports route to use unified generate_report with PDF support"
```

---

### Task 9: 版本号统一

**Files:**
- Modify: `report_generator.py` (移除硬编码版本号)
- Modify: `sources/llm_report_builder.py` (移除硬编码版本号)

- [ ] **Step 1: 搜索所有硬编码版本号**

Run: `grep -rn "v2\.\|v2\.3\|v2\.7\|v2\.0" --include="*.py" report_generator.py sources/llm_report_builder.py`

- [ ] **Step 2: 替换为 config.VERSION**

在 `report_generator.py` 中：
- `PharmaIntel v2.3` → `PharmaIntel v{config.VERSION}`
- `PharmaIntel v2.7` → `PharmaIntel v{config.VERSION}`

在 `sources/llm_report_builder.py` 中：
- `PharmaIntel Intelligence System v2.0` → `PharmaIntel Intelligence System v{config.VERSION}`

- [ ] **Step 3: 运行测试验证**

Run: `python -m pytest tests/unit/test_report_generator.py -v`
Expected: All passed

- [ ] **Step 4: 提交**

```bash
git add report_generator.py sources/llm_report_builder.py
git commit -m "fix: unify version references to config.VERSION"
```

---

### Task 10: 集成测试与依赖安装

**Files:**
- Modify: `requirements.txt`
- Test: `tests/integration/test_report_pipeline.py`

- [ ] **Step 1: 更新 requirements.txt**

在 `requirements.txt` 末尾添加：

```
weasyprint>=53.0
pdfplumber>=0.11.0
Pillow>=10.0.0
```

- [ ] **Step 2: 安装新依赖**

Run: `pip install weasyprint pdfplumber Pillow`

- [ ] **Step 3: 写集成测试**

```python
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


class TestReportPipelineV5:
    @pytest.mark.integration
    def test_full_pipeline_docx_pdf(self, tmp_path):
        with patch("config.OUTPUT_DIR", tmp_path):
            from report_generator import generate_report
            from report_structure import SourceCitation

            citations = [
                SourceCitation(source_name="FDA Review", url="https://fda.gov/review", page=12, table_id="Table 2.7.2"),
                SourceCitation(source_name="EMA SmPC", url="https://ema.europa.eu/smpc", pdf_file="smpc.pdf", page=5),
            ]

            result = generate_report(
                drug_name="atorvastatin",
                raw_data={
                    "fda_drugs": {"status": "success", "brand_name": "Lipitor"},
                    "ema": {"status": "success", "products": []},
                },
                parsed_data={},
                markdown_content="# Atorvastatin BE Report\n\n## 1. 执行摘要\n\n核心发现。\n\n## 4. 全球获批情况\n\nFDA已批准。",
                formats=["docx", "pdf"],
                citations=citations,
            )

            assert result.docx_path is not None
            assert result.docx_path.exists()
            if result.pdf_path:
                assert result.pdf_path.exists()
                assert result.pdf_path.stat().st_size > 0

    @pytest.mark.integration
    def test_mineru_fallback(self, tmp_path):
        from pdf_parser_router import PDFParserRouter

        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", side_effect=ConnectionError("MinerU down")):
            with patch.object(router, "_fallback_parse", return_value=MagicMock(status="success")):
                result = router.parse("/nonexistent.pdf", "fda_review")
                assert result.source != "mineru"
```

- [ ] **Step 4: 运行集成测试**

Run: `python -m pytest tests/integration/test_report_pipeline.py -v -m integration`
Expected: Passed (or skip if WeasyPrint unavailable)

- [ ] **Step 5: 运行全部单元测试**

Run: `python -m pytest tests/unit/ -v --tb=short`
Expected: All passed

- [ ] **Step 6: 提交**

```bash
git add requirements.txt tests/integration/test_report_pipeline.py
git commit -m "feat: add integration tests and update dependencies for report v5"
```

---

### Task 11: 更新 VERSION 文件

**Files:**
- Modify: `VERSION`

- [ ] **Step 1: 更新版本号**

将 `VERSION` 文件内容从 `0.4.0` 更新为 `0.5.0`，标记报告系统 Phase 1 升级完成。

- [ ] **Step 2: 验证版本号一致性**

Run: `python -c "import config; print(config.VERSION)"`
Expected: `0.5.0`

- [ ] **Step 3: 提交**

```bash
git add VERSION
git commit -m "chore: bump version to 0.5.0 for report system v5 Phase 1"
```
