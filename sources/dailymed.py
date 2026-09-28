"""
sources/dailymed.py
数据源：DailyMed（NIH维护的药品说明书数据库）

✅ 接口规范（base.py）：
  - async def query(drug_name) -> dict
  - def get_source_name() -> str  # 返回 "DailyMed"

依赖：
  ✅ 零外部依赖（纯 httpx + re，不需 bs4）
  ✅ 沙箱可运行，本地/生产环境均可

URL构造：
  搜索页：https://dailymed.nlm.nih.gov/dailymed/search.cfm?search={drug}&type=brand
  详情页：https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid={setid}
"""

import httpx
import re
import logging
from html import unescape
from urllib.parse import parse_qs, urlparse
from typing import Optional
import config

from .base import BaseDataSource, DataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG

try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

DAILYMED_SEARCH = "https://dailymed.nlm.nih.gov/dailymed/search.cfm"
DAILYMED_DRUG_PAGE = "https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm"

logger = logging.getLogger(__name__)

# ── 中文标签规范化（英中对照）────────────────────
LABEL_CN: dict[str, str] = {
    "brand name":           "品牌名",
    "generic name":         "通用名",
    "dosage form":          "剂型",
    "route":                "给药途径",
    "company":              "申请人",
    "ndc code":             "NDC码",
    "approval date":        "批准日期",
    "12.1 mechanism":       "作用机制",
    "12.3 pharmacokinetics": "药代动力学",
    "6 adverse":            "不良反应",
    "8 use in specific":    "特殊人群用药",
}

CN_LABEL_KEYWORDS = [
    "品牌名", "通用名", "剂型", "给药途径",
    "申请人", "批准日期", "NDC",
]


class DailyMedSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "DailyMed"

    async def _do_query(self, drug_name: str) -> DataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "DailyMed",
                "note": "药品名称不能为空",
            }
        try:
            setid = await _find_setid(drug_name)
            if not setid:
                not_found_result = {
                    "status": "not_found",
                    "drug_name": drug_name,
                    "source": "DailyMed",
                    "note": f"DailyMed 未找到该药品（{drug_name}）。搜索页：{DAILYMED_SEARCH}",
                }
                from .force_persist import force_persist as _fp_dm_nf
                _fp_dm_nf("dailymed", drug_name, not_found_result)
                return not_found_result

            detail_url = f"{DAILYMED_DRUG_PAGE}?setid={setid}"

            async def _fetch_detail_page():
                if HTTP_POOL_AVAILABLE:
                    client = await get_http_client()
                else:
                    client = httpx.AsyncClient(
                        timeout=STANDARD_RETRY_CONFIG.timeout,
                        follow_redirects=True,
                        headers={"User-Agent": "Mozilla/5.0"},
                    )

                try:
                    resp = await client.get(detail_url)
                    resp.raise_for_status()
                    return resp.text
                finally:
                    if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                        await client.aclose()

            html = await retry_http_request(
                _fetch_detail_page,
                max_retries=STANDARD_RETRY_CONFIG.max_retries,
                retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
            )

            text = _strip_html(html)
            info = _extract_all_fields(text, html, detail_url)

            result = {
                "status": "success",
                "drug_name": drug_name,
                "source": "DailyMed",
                "detail_url": detail_url,
                "setid": setid,
                **info,
            }

            from .force_persist import force_persist as _fp_dm
            _fp_dm("dailymed", drug_name, result)

            return result

        except httpx.HTTPStatusError as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "DailyMed",
                "note": f"DailyMed HTTP 错误：{e.response.status_code}",
            }
            from .force_persist import force_persist as _fp_dm_err1
            _fp_dm_err1("dailymed", drug_name, error_result)
            return error_result
        except Exception as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "DailyMed",
                "note": f"DailyMed 查询失败：{str(e)}",
            }
            from .force_persist import force_persist as _fp_dm_err2
            _fp_dm_err2("dailymed", drug_name, error_result)
            return error_result


_source = DailyMedSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str) -> dict:
    return await _source.query(drug_name)


# ─────────────────────────────────────────────────────────
# 私有函数（纯 httpx + re，不依赖 bs4）
# ─────────────────────────────────────────────────────────

async def _find_setid(drug_name: str) -> str:
    """从搜索页找到 setid"""
    search_url = f"{DAILYMED_SEARCH}?search={drug_name.replace(' ', '+')}&type=brand"
    try:
        async def _fetch_search_page() -> str:
            async with httpx.AsyncClient(
                timeout=STANDARD_RETRY_CONFIG.timeout,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0"},
            ) as client:
                resp = await client.get(search_url)
                resp.raise_for_status()
                return resp.text

        html = await retry_http_request(
            _fetch_search_page,
            max_retries=STANDARD_RETRY_CONFIG.max_retries,
            retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
        )

        drug_lower = re.sub(r"\s+", " ", drug_name.lower().replace("-", " ")).strip()
        drug_pattern = re.compile(r"(?<!\w)" + re.escape(drug_lower) + r"(?!\w)")
        # Match the actual label link text, never nearby query headings or a
        # neighboring result. Nested spans are flattened before matching.
        anchors = re.findall(r'<a\b[^>]*href\s*=\s*[\"\']([^\"\']+)[\"\'][^>]*>(.*?)</a\s*>', html, re.I | re.S)
        for href, label_html in anchors:
            setids = parse_qs(urlparse(unescape(href)).query).get("setid", [])
            label = re.sub(r"\s+", " ", unescape(_strip_html(label_html)).lower().replace("-", " ")).strip()
            if setids and drug_pattern.search(label):
                return setids[0]

        setid_matches = list(re.finditer(r'setid=([^"&]+)', html))
        # Unmatched links are not evidence for the requested product. A changed
        # page or block screen also cannot establish a negative search result.
        if setid_matches:
            raise ValueError("DailyMed returned label links but none could be matched to the requested drug")
        visible_text = _strip_html(html).lower()
        if not any(marker in visible_text for marker in ("no results", "no matches", "0 results", "no labels found")):
            raise ValueError("DailyMed search response has no recognizable results or explicit zero-result message")

    except Exception as e:
        logger.warning(f"[DailyMed] setid搜索失败: {type(e).__name__}: {e}")
        raise
    return ""


def _strip_html(html: str) -> str:
    """移除 HTML 标签，保留纯文本"""
    # 移除 <script> 和 <style> 整块
    text = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL | re.IGNORECASE)
    # 替换块级标签为空格
    text = re.sub(r"</(p|div|tr|li|th|td|br|h[1-6])>", " ", text, flags=re.IGNORECASE)
    # 移除所有标签
    text = re.sub(r"<[^>]+>", "", text)
    # 合并空白
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_all_fields(text: str, html: str, page_url: str) -> dict:
    """从纯文本中提取所有关键字段（纯正则）"""
    text_lower = text.lower()

    # ── PK 参数正则提取 ──────────────────────
    def extract_pk(pattern: str) -> str:
        m = re.search(pattern, text, re.IGNORECASE)
        return m.group(0).strip() if m else ""

    pk_cmax = extract_pk(
        r"Cmax[:\s]*\d+(?:\.\d+)?\s*(?:nmol|ng|μg|g|mg|mcg|mmol|µmol|L|mL)/[Ll]"
    )
    pk_auc = extract_pk(
        r"AUC[:\s]*\d+(?:\.\d+)?\s*(?:nmol|ng|μg|g|mg|mcg|mmol|µmol)?[·.]?(?:h|hr|Hour)?/?[Ll]"
    )
    pk_tmax = extract_pk(
        r"tmax[:\s]*\d+(?:\.\d+)?\s*(?:hour|hr|h|min|minutes?)"
    )
    pk_t12 = extract_pk(
        r"(?:t_½|half.?life|t½)[:\s]*\d+(?:\.\d+)?\s*(?:hour|hr|h|day|d|minutes?)"
    )
    pk_cl = extract_pk(
        r"clearance[:\s]*\d+(?:\.\d+)?\s*(?:L/h|mL/min|mL/h)"
    )
    pk_f = extract_pk(
        r"bioavailability[:\s]*\d+(?:\.\d+)?%"
    )
    pk_pb = extract_pk(
        r"protein\s*binding[:\s]*\d+(?:\.\d+)?%"
    )

    # ── 提取 PK 章节段落 ────────────────────
    pk_section = _extract_section(text, [
        "12.3 pharmacokinetics",
        "pharmacokinetics",
        "12.2 pharmacodynamics",
        "clinical pharmacology",
    ])

    # ── 提取不良反应章节 ────────────────────
    adverse_section = _extract_section(text, [
        "6 adverse reactions",
        "adverse reactions",
        "6.1 clinical trial",
        "most common adverse",
    ])

    # ── 提取机制 ──────────────────────────
    mechanism = _extract_section(text, [
        "12.1 mechanism of action",
        "mechanism of action",
    ])

    # ── 提取特殊人群 ──────────────────────
    special_pop = _extract_section(text, [
        "special populations",
        "8 use in specific populations",
        "pediatric use",
        "geriatric use",
        "hepatic impairment",
        "renal impairment",
        "pregnancy",
    ])

    return {
        "pk_parameters": pk_section[:5000],
        "pk_cmax": pk_cmax[:100],
        "pk_auc": pk_auc[:100],
        "pk_tmax": pk_tmax[:50],
        "pk_t12": pk_t12[:50],
        "pk_clearance": pk_cl[:50],
        "pk_bioavailability": pk_f[:50],
        "pk_protein_binding": pk_pb[:50],
        "adverse_reactions": adverse_section[:600],
        "mechanism": mechanism[:2000],
        "special_populations": special_pop[:400],
        "source_url": page_url,
    }


def _extract_section(text: str, keywords: list[str], max_chars: int = 500) -> str:
    """根据关键词在文本中找到章节段落"""
    text_lower = text.lower()
    lines = text.split("\n")

    for kw in keywords:
        idx = text_lower.find(kw)
        if idx != -1:
            return text[idx:idx + max_chars].strip()

    return ""


def _safe_get_field(text: str, keyword: str, max_chars: int = 200) -> str:
    """在文本中找关键词所在行/段落"""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    idx = text_lower.find(kw_lower)
    if idx == -1:
        return ""
    return text[idx:idx + max_chars].strip()
