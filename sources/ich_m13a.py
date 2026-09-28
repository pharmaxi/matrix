"""
sources/ich_m13a.py
数据源：ICH M13A 通用指南（不进行品种豁免判定）

v2.3 变化：PDF 解析改为调用 parser/pdf_parser.py（统一三级解析）

PDF 解析策略（优先级顺序）：
  1. MinerU（推荐，已安装时）
  2. pdfplumber（备选）
  3. 正则二进制提取（兜底，始终可用）
"""

import os
import httpx
import logging
from pathlib import Path

from .base import BaseDataSource, ICHM13ADataSourceResult
from parser import pdf_parser
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG

logger = logging.getLogger(__name__)

try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False


ICH_M13A_URLS = [
    "https://www.fda.gov/media/175305/download",  # FDA hosted（美国）
    "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf",  # ICH Step4 Final（2024-07-23）
]

# ICH M13A PDF 是品种无关的通用文档，全量缓存，不按药名分目录
CACHE_FILE = Path(__file__).parent.parent / "cache" / "ich_m13a.pdf"


# ============================================================
# Legacy keyword exports, retained for API compatibility only. Never evidence
# of a queried product's BCS class or eligibility for a biowaiver.
# ============================================================

BCS_CLASS_I_KEYWORDS = [
    "metoprolol", "propranolol", "verapamil", "diltiazem",
    "chloroquine", "quinidine", "prednisone", "dipyridamole",
]

BCS_CLASS_III_KEYWORDS = [
    " cimetidine", "ranitidine", "amiloride", "acarbose",
    "levofloxacin", "atenolol",
]

LOW_RISK_POSITIVE_KEYWORDS = [
    "low risk", "biowaiver", "bcS class i", "bcS class iii",
    "highly soluble", "highly permeable",
    "rapidly dissolving", "reference list",
]

LOW_RISK_NEGATIVE_KEYWORDS = [
    "narrow therapeutic index", "nti",
    "BCS class II", "bcS class ii",
    "food effect", "food interaction",
    "not eligible", "not suitable", "not recommended",
]


def _is_low_risk_by_content(text: str, drug_name: str) -> dict:
    """Record guideline mentions without inferring product-specific eligibility."""
    text_lower = text.lower()
    drug_lower = drug_name.lower().strip()
    idx = text_lower.find(drug_lower) if drug_lower else -1
    return {
        "is_low_risk": None,
        "is_bcs_1_or_3": None,
        "bcs_class": "unknown",
        "confidence": "none",
        "assessment_status": "requires_product_evidence",
        "drug_mentioned": idx >= 0,
        "note": (
            "ICH M13A 通用指南的药名或关键词检索不能判定本品的 BCS 分类、"
            "低风险状态或 BE 豁免资格；药名未出现也不构成不适用证据。"
            "需结合品种、剂型、给药途径、溶解性/渗透性/溶出等适用证据，"
            "以及申报地区现行采用版本进行专业审阅。"
        ),
        "context": text[max(0, idx - 150):idx + 300] if idx >= 0 else "",
    }


async def check_low_risk(drug_name: str) -> dict:
    """
    获取 ICH M13A 指南；品种适用性保留为待证据审阅。
    v2.3：PDF 解析委托给 pdf_parser.parse_pdf_bytes()（三级解析）
    """
    if not drug_name or not drug_name.strip():
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "ICH M13A",
            "error_message": "药品名称不能为空",
            "is_low_risk": None,
            "confidence": "none",
        }

    if CACHE_FILE.exists():
        try:
            pdf_bytes = CACHE_FILE.read_bytes()
            if len(pdf_bytes) > 1000:
                text = pdf_parser.parse_pdf_bytes(pdf_bytes)
                if len(text) > 100:
                    result = _is_low_risk_by_content(text, drug_name)
                    cache_result = {
                        "status": "success",
                        "drug_name": drug_name,
                        "source": "ICH M13A",
                        "source_url": str(CACHE_FILE),
                        "pdf_path": str(CACHE_FILE),
                        "extracted_length": len(text),
                        **result,
                    }
                    from .force_persist import force_persist as _fp_ich_cache
                    _fp_ich_cache("ich_m13a", drug_name, cache_result)
                    return cache_result
        except Exception as e:
            logger.warning(f"[ICH M13A] 缓存PDF解析失败: {type(e).__name__}: {e}")

    # Step 1：下载 PDF
    pdf_bytes = None
    used_url = ""
    last_error = ""

    for url in ICH_M13A_URLS:
        try:
            async def _fetch_pdf(_url=url):
                if HTTP_POOL_AVAILABLE:
                    client = await get_http_client()
                else:
                    client = httpx.AsyncClient(
                        timeout=STANDARD_RETRY_CONFIG.timeout,
                        follow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0"},
                    )

                try:
                    resp = await client.get(_url)
                    if resp.status_code == 200 and len(resp.content) > 1000:
                        return resp.content
                    raise httpx.HTTPStatusError(
                        f"Invalid response (status={resp.status_code}, size={len(resp.content)})",
                        request=httpx.Request("GET", _url),
                        response=resp,
                    )
                finally:
                    if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                        await client.aclose()

            pdf_bytes = await retry_http_request(
                _fetch_pdf,
                max_retries=STANDARD_RETRY_CONFIG.max_retries,
                retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
            )
            used_url = url
            break
        except Exception as e:
            last_error = str(e)
            continue

    if not pdf_bytes:
        dl_fail = {
            "status": "error",
            "drug_name": drug_name,
            "source": "ICH M13A",
            "error_message": f"ICH M13A PDF 下载失败: {last_error}",
            "is_low_risk": None,
            "confidence": "none",
            "source_url": "",
            "pdf_path": "",
            "note": (
                f"ICH M13A PDF 无法下载（{last_error}），"
                "请人工查阅：\n"
                "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf"
            ),
        }
        from .force_persist import force_persist as _fp_ich_dl
        _fp_ich_dl("ich_m13a", drug_name, dl_fail)
        return dl_fail

    # Step 2：保存到缓存
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_bytes(pdf_bytes)
    except Exception as e:
        logger.warning(f"[ICH M13A] PDF缓存保存失败: {type(e).__name__}: {e}")

    # Step 3：三级解析（委托 pdf_parser）
    text = pdf_parser.parse_pdf_bytes(pdf_bytes)

    if len(text) < 100:
        parse_fail = {
            "status": "error",
            "drug_name": drug_name,
            "source": "ICH M13A",
            "error_message": "ICH M13A PDF 文本提取失败（文件可能为扫描版）",
            "is_low_risk": None,
            "confidence": "none",
            "source_url": used_url,
            "pdf_path": str(CACHE_FILE),
            "extracted_length": len(text),
            "note": (
                f"PDF 文本提取失败（正文长度仅 {len(text)} 字符）。"
                "该 PDF 可能是扫描版，建议使用 MinerU OCR 解析，"
                "或人工查阅：\n"
                "https://database.ich.org/sites/default/files/ICH_M13A_Step4_Final_Guideline_2024_0723.pdf"
            ),
        }
        from .force_persist import force_persist as _fp_ich_pf
        _fp_ich_pf("ich_m13a", drug_name, parse_fail)
        return parse_fail

    # Step 4：记录指南内容，禁止由关键词生成品种判定
    result = _is_low_risk_by_content(text, drug_name)

    success_result = {
        "status": "success",
        "drug_name": drug_name,
        "source": "ICH M13A",
        "source_url": used_url,
        "pdf_path": str(CACHE_FILE),
        "extracted_length": len(text),
        **result,
    }
    from .force_persist import force_persist as _fp_ich_ok
    _fp_ich_ok("ich_m13a", drug_name, success_result)
    return success_result


class ICHM13ASource(BaseDataSource):
    def get_source_name(self) -> str:
        return "ICH M13A"

    async def _do_query(self, drug_name: str) -> ICHM13ADataSourceResult:
        return await check_low_risk(drug_name)


_source = ICHM13ASource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str):
    return await _source.query(drug_name)
