"""
sources/ich_m13a.py
数据源：ICH M13A 低风险豁免清单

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
    "https://database.ich.org/sites/default/files/2022-03/M13A_DraftGuideline_2022.pdf",  # 旧草案（备用）
]

# ICH M13A PDF 是品种无关的通用文档，全量缓存，不按药名分目录
CACHE_FILE = Path(__file__).parent.parent / "cache" / "ich_m13a.pdf"


# ============================================================
# BCS 分类关键词（与 pdf_parser 解耦）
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
    """基于 PDF 全文内容判断是否属于 ICH M13A 低风险豁免范围。"""
    text_lower = text.lower()
    drug_lower = drug_name.lower()

    drug_name_variants = [
        drug_lower,
        drug_lower.replace(" ", ""),
        drug_lower.replace("-", ""),
    ]
    drug_found = any(v in text_lower for v in drug_name_variants)

    if not drug_found:
        return {
            "is_low_risk": False,
            "is_bcs_1_or_3": None,
            "confidence": "high",
            "note": (
                f"在 ICH M13A 原文中未找到「{drug_name}」。"
                "该药品可能不在低风险豁免范围内，或尚未被 ICH M13A 覆盖。"
            ),
            "context": "",
        }

    idx = text_lower.find(drug_lower.replace(" ", ""))
    if idx == -1:
        for v in drug_name_variants:
            idx = text_lower.find(v)
            if idx != -1:
                break

    context = ""
    if idx != -1:
        context = text[max(0, idx - 150):idx + 300]

    is_bcs_1 = any(kw in text_lower for kw in BCS_CLASS_I_KEYWORDS)
    is_bcs_3 = any(kw in text_lower for kw in BCS_CLASS_III_KEYWORDS)
    is_bcs_1_or_3 = is_bcs_1 or is_bcs_3

    positive_count = sum(1 for kw in LOW_RISK_POSITIVE_KEYWORDS if kw in text_lower)
    negative_count = sum(1 for kw in LOW_RISK_NEGATIVE_KEYWORDS if kw in text_lower)

    context_lower = context.lower()
    has_exclusion = any(kw in context_lower for kw in LOW_RISK_NEGATIVE_KEYWORDS)

    if has_exclusion:
        is_low_risk = False
        confidence = "high"
        note = (
            f"在 ICH M13A 原文中找到「{drug_name}」，"
            "但上下文含有排除条件（如窄治疗窗、BCS II类等），"
            "不适用低风险豁免。"
        )
    elif positive_count > 0 and not (is_bcs_1 or is_bcs_3):
        is_low_risk = True
        confidence = "medium"
        note = (
            f"在 ICH M13A 原文中找到「{drug_name}」，"
            "该药品可能在低风险豁免范围内，"
            "建议进一步查阅原文确认适用条件。"
        )
    elif is_bcs_1_or_3:
        is_low_risk = True
        confidence = "high"
        note = (
            f"在 ICH M13A 原文中找到「{drug_name}」，"
            f"该药品属于 BCS {'I' if is_bcs_1 else 'III'} 类，"
            "符合 ICH M13A 低风险豁免条件。"
        )
    else:
        is_low_risk = None
        confidence = "low"
        note = (
            f"在 ICH M13A 原文中找到「{drug_name}」，"
            "但无法明确判断低风险状态，"
            "建议人工查阅原文：\n"
            "https://database.ich.org/sites/default/files/2022-03/M13A_DraftGuideline_2022.pdf"
        )

    return {
        "is_low_risk": is_low_risk,
        "is_bcs_1_or_3": is_bcs_1_or_3,
        "bcs_class": "I" if is_bcs_1 else ("III" if is_bcs_3 else "unknown"),
        "confidence": confidence,
        "note": note,
        "context": context,
        "positive_keyword_hits": positive_count,
        "negative_keyword_hits": negative_count,
    }


async def check_low_risk(drug_name: str) -> dict:
    """
    检查某药品是否在 ICH M13A 低风险豁免清单中。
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
                "https://database.ich.org/sites/default/files/2022-03/M13A_DraftGuideline_2022.pdf"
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
                "https://database.ich.org/sites/default/files/2022-03/M13A_DraftGuideline_2022.pdf"
            ),
        }
        from .force_persist import force_persist as _fp_ich_pf
        _fp_ich_pf("ich_m13a", drug_name, parse_fail)
        return parse_fail

    # Step 4：判断低风险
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
