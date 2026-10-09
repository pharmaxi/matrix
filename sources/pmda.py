"""
sources/pmda.py
数据源：PMDA 日本药品医疗器械局（英文界面）
官网：https://www.pmda.go.jp/english/

v2.4 变化：
  - IF 文件 PDF 完整解析：PK参数、剂型规格、辅料、储存条件、安全信息
  - 使用 utils/pk_extractor.py 提取 PK 参数（Cmax/AUC/tmax/t1/2等）
  - 返回 dict 新增 if_data 结构化字段
  - 保留 pdf_path / pdf_url / pdf_parsed / pk_parameters 向后兼容字段

✅ 接口规范（base.py）：
  ✅ async def query(drug_name: str) -> DataSourceResult
  ✅ def get_source_name() -> str  # 返回 "PMDA"
"""

import re
import logging
import httpx

from .base import BaseDataSource, DataSourceResult
from . import config as _config
from parser import pdf_parser
from utils.pk_extractor import extract_pk_from_text

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

logger = logging.getLogger(__name__)

# PMDA搜索接口（2025年更新）
# 主接口：英文搜索页面
PMDA_SEARCH_URL_EN = "https://www.pmda.go.jp/english/searchij/search?search="
# 备用接口1：日文搜索页面（可能404，需try-except处理）
PMDA_SEARCH_URL_JP = "https://www.pmda.go.jp/searchiji/search?search="
# 备用接口2：新版PMDA药品搜索（2024年后启用）
PMDA_SEARCH_URL_EN_NEW = "https://www.pmda.go.jp/english/review-services/reviews/approved-applications/?keyword="
PMDA_SEARCH_URL_JP_NEW = "https://www.pmda.go.jp/review-services/reviews/approved-applications/?keyword="

def _get_pmda_search_urls(drug_name: str) -> list[tuple[str, str]]:
    """
    生成PMDA搜索URL列表（支持多接口、英文/日文双语搜索）

    策略（v5.0）：
      1. 旧版英文接口（兼容性最好）
      2. 新版英文接口（2024年后数据更全）
      3. 旧版日文接口（可能404）
      4. 新版日文接口

    Returns:
        [(url, lang_label), ...]
    """
    encoded = drug_name.replace(" ", "+")
    return [
        (PMDA_SEARCH_URL_EN + encoded, "en_old"),
        (PMDA_SEARCH_URL_EN_NEW + encoded, "en_new"),
        (PMDA_SEARCH_URL_JP + encoded, "jp_old"),
        (PMDA_SEARCH_URL_JP_NEW + encoded, "jp_new"),
    ]

# 常见药品英日文名称映射（用于增强搜索）
# 格式：{INN名: [日文名, 英文名, 品牌名, ...]}
_DRUG_NAME_MAPPING: dict[str, list[str]] = {
    "metformin": ["メトフォルミン", "metformin", " glucophage"],
    "oseltamivir": ["オセルタミビル", "タミフル", "oseltamivir", "tamiflu"],
    "omeprazole": ["オメプラゾール", "omeprazole", "losec"],
    "dapagliflozin": ["ダパグリフロジン", "dapagliflozin", "forxiga"],
    "nifedipine": ["ニフェジピン", "nifedipine", "adalat"],
    "atorvastatin": ["アトロバスタチン", "atorvastatin", "lipitor"],
    "amlodipine": ["アムロジピン", "amlodipine", "norvasc"],
    "sitagliptin": ["シタグリプチン", "sitagliptin", "januvia"],
    "levofloxacin": ["レボフロキサシン", "levofloxacin", "cravit"],
    "clopidogrel": ["クロピドグレル", "clopidogrel", "plavix"],
    # 2025-01新增：美洛加巴林（日本2019年获批，品牌名Tarlige）
    "mirogabalin": ["ミロガバリン", "mirogabalin", "tarlige", "タリージェ", "德力静"],
}

# PMDA IF 文件 URL pattern（英文页面）
# 格式：/english/review-services/reviews/approved-applications/{id}/review-dialog/000{n}.html
# IF PDF 通常在同一路径下，文件名含 "if"
_PMDA_IF_PATTERNS = [
    r'/english/review-services/([^/]+)/approved-applications/([^/]+)/review-dialog/([^"]+)"',
    r'/english/[^"\']*?(?:IF|if|interview)[^"\']*?\.pdf',
    r'href="([^"]*if[^"]*\.pdf)"',
]


class PMDASource(BaseDataSource):
    def get_source_name(self) -> str:
        return "PMDA"

    async def _do_query(self, drug_name: str, use_drugfuture: bool = True) -> DataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "PMDA",
                "error_detail": "药品名称不能为空",
                "note": "药品名称不能为空",
            }

        if use_drugfuture:
            try:
                from .pmda_drugfuture import query_pmda_with_drugfuture
                df_result = await query_pmda_with_drugfuture(drug_name)

                if df_result.get("status") == "success":
                    logger.info(f"[PMDA] ✅ DrugFuture增强查询成功: {drug_name}")
                    return df_result
                else:
                    logger.info(f"[PMDA] ℹ️ DrugFuture无结果，使用标准PMDA API")
            except Exception as df_err:
                logger.warning(f"[PMDA] ⚠️ DrugFuture增强失败: {df_err}")

        last_search_url = ""
        last_error = ""
        try:
            search_urls = _get_pmda_search_urls(drug_name)
            all_results, last_search_url, last_error = await _try_pmda_search_urls(search_urls, drug_name)

            if not all_results and drug_name.lower() in _DRUG_NAME_MAPPING:
                aliases = _DRUG_NAME_MAPPING[drug_name.lower()]
                logger.info(f"[PMDA] 🔍 INN名搜索无结果，尝试 {len(aliases)} 个品牌名/别名...")
                for alias in aliases[:3]:
                    alias_urls = _get_pmda_search_urls(alias)
                    alias_results, alias_url, alias_err = await _try_pmda_search_urls(alias_urls, drug_name)
                    if alias_err:
                        last_error = "; ".join(filter(None, (last_error, alias_err)))
                    if alias_results:
                        logger.info(f"[PMDA] ✅ 别名'{alias}'搜索成功: {len(alias_results)} 条结果")
                        all_results = alias_results
                        last_search_url = alias_url
                        break

            if not all_results:
                return {
                    "status": "error" if last_error else "not_found",
                    "drug_name": drug_name,
                    "source": "PMDA",
                    "products": [],
                    "note": (f"PMDA 检索未完成，不能判断是否有药品记录: {last_error}" if last_error
                             else f"PMDA 已检索页面明确返回零结果: '{drug_name}'"),
                    "search_urls_attempted": [u for u, _ in search_urls],
                    "last_error": last_error,
                }

            first = all_results[0]
            page_url = first.get("url", "")

            if page_url:
                if_result = await _fetch_and_parse_if_pdf(drug_name, page_url)
                first["pdf_url"] = if_result.get("pdf_url", "")
                first["pdf_path"] = if_result.get("pdf_path", "")
                first["pdf_parsed"] = if_result.get("pdf_parsed", False)
                first["pk_parameters"] = if_result.get("pk_parameters", "")
                first["if_data"] = if_result.get("if_data", {})
                if if_result["error"]:
                    first["note"] = if_result["error"]
            else:
                first["pdf_path"] = ""
                first["pdf_url"] = ""
                first["pdf_parsed"] = False
                first["pk_parameters"] = ""
                first["if_data"] = {}

            from .force_persist import force_persist
            success_result = {
                "status": "success",
                "drug_name": drug_name,
                "source": "PMDA",
                "products": all_results,
                "if_data": first.get("if_data", {}),
                "search_url": last_search_url,
                "note": f"找到 {len(all_results)} 条 PMDA 记录（双语搜索）",
            }
            force_persist("pmda", drug_name, success_result)
            return success_result

        except httpx.HTTPStatusError as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "PMDA",
                "error_detail": f"HTTP {e.response.status_code}",
                "note": f"PMDA 页面请求失败 ({last_search_url}): {e}",
            }
            from .force_persist import force_persist as _fp1
            _fp1("pmda", drug_name, error_result)
            return error_result
        except Exception as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "PMDA",
                "error_detail": f"{type(e).__name__}: {e}",
                "note": f"PMDA 查询异常（已尝试英文/日文双语搜索，最后错误: {last_error or e}）",
            }
            from .force_persist import force_persist as _fp2
            _fp2("pmda", drug_name, error_result)
            return error_result

    async def query(self, drug_name: str, use_drugfuture: bool = True) -> DataSourceResult:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, use_drugfuture=use_drugfuture)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = PMDASource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, use_drugfuture: bool = True) -> DataSourceResult:
    return await _source.query(drug_name, use_drugfuture=use_drugfuture)


async def search_drug(drug_name: str, limit: int = 5) -> list[dict]:
    """Bounded official-link suggestions; link labels are not confirmed drug IDs."""
    if not drug_name.strip() or limit < 1:
        return []
    rows, url, error = await _try_pmda_search_urls(_get_pmda_search_urls(drug_name), drug_name)
    if error and not rows:
        raise RuntimeError("PMDA suggestion retrieval failed")
    return [{"name": row["title"], "name_jp": row["title"], "name_cn": "",
             "id": row.get("url", ""), "source_url": row.get("url") or url,
             "identity_match_status": "candidate"} for row in rows[:limit]]


# ─────────────────────────────────────────────────────────
# PMDA IF PDF 解析辅助
# ─────────────────────────────────────────────────────────

def _find_if_pdf_urls_in_page(html: str, base_url: str) -> list[str]:
    """
    从 PMDA 页面 HTML 中查找 IF 文件 PDF 链接。
    返回 URL 列表（可能为空）。
    """
    urls = set()

    # 找所有 PDF 链接
    for pat in [
        r'href="([^"]*\.pdf[^"]*)"',
        r"href='([^']*\.pdf[^']*)'",
    ]:
        for m in re.finditer(pat, html, re.IGNORECASE):
            url = m.group(1).split("?")[0].split("#")[0]
            # 过滤明显不是 IF 的
            url_lower = url.lower()
            if any(kw in url_lower for kw in ["/if", "_if", "interview", "ifile"]):
                if url.startswith("//"):
                    url = "https:" + url
                elif url.startswith("/"):
                    url = "https://www.pmda.go.jp" + url
                urls.add(url)

    return list(urls)


def _extract_if_formulation(text: str) -> dict:
    formulation = {"dosage_form": "", "strength": "", "excipients": []}
    if not text:
        return formulation

    dosage_form_pats = [
        r"(?:剤形|剤型|Dosage\s+Form|Form\s+of\s+preparation|Pharmaceutical\s+form)[:\s：]*([^\n,，]{2,80})",
        r"(?:錠|カプセル|注射|シロップ|顆粒|散剤|液|軟膏|クリーム|坐剤|ドライシロップ|フィルム)[^\n]{0,60}",
        r"(?:Tablet|Capsule|Injection|Syrup|Granule|Powder|Solution|Ointment|Cream|Suppository|Film-coated)[^\n]{0,60}",
    ]
    for pat in dosage_form_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip() if m.lastindex else m.group(0).strip()
            val = re.sub(r"\s{2,}", " ", val)[:120]
            if val:
                formulation["dosage_form"] = val
                break

    strength_pats = [
        r"(?:規格|Strength|Content|Potency|含有量)[:\s：]*([^\n,，]{2,100})",
        r"\d+(?:\.\d+)?\s*(?:mg|μg|g|mL|%|mg/mL|mg/g)(?:\s*/\s*\d+)?(?:\s*(?:錠|カプセル|瓶|筒|包|シリンジ))?",
    ]
    for pat in strength_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip() if m.lastindex else m.group(0).strip()
            val = re.sub(r"\s{2,}", " ", val)[:120]
            if val:
                formulation["strength"] = val
                break

    excipient_pats = [
        r"(?:添加物|賦形剤|Excipients?|Inactive\s+ingredients?)[:\s：]*([^\n]{5,500})",
        r"(?:含有する添加物|添加物として)[：:\s]*([^\n]{5,500})",
    ]
    for pat in excipient_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            for sep in ["、", ",", "，", ";", "；"]:
                if sep in raw:
                    items = [x.strip() for x in raw.split(sep) if x.strip()]
                    formulation["excipients"] = items[:30]
                    break
            if not formulation["excipients"] and raw:
                formulation["excipients"] = [raw[:200]]
            break

    return formulation


def _extract_if_storage(text: str) -> dict:
    storage = {"temperature": "", "shelf_life": ""}
    if not text:
        return storage

    temp_pats = [
        r"(?:保存方法|貯法|Storage\s+(?:conditions?|temperature))[:\s：]*([^\n.。]{3,150})",
        r"(?:室温|冷所|冷暗所|凍結を避ける|25℃以下|15～25℃|2～8℃|30℃以下|室温保存|冷所保存)(?:[^\n.。]{0,80})",
    ]
    for pat in temp_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip() if m.lastindex else m.group(0).strip()
            val = re.sub(r"\s{2,}", " ", val)[:150]
            if val:
                storage["temperature"] = val
                break

    shelf_pats = [
        r"(?:使用期限|有効期間|Shelf[- ]?life|Expir(?:y|ation)\s+(?:date|period))[:\s：]*([^\n.。]{2,100})",
        r"(?:使用期限|有効期間)\s*(?:は|:)?\s*(?:製造後|製造日から)\s*(\d+\s*(?:年|月|ヶ月|カ月|years?|months?))",
    ]
    for pat in shelf_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            val = m.group(1).strip() if m.lastindex else m.group(0).strip()
            val = re.sub(r"\s{2,}", " ", val)[:120]
            if val:
                storage["shelf_life"] = val
                break

    return storage


def _extract_if_safety(text: str) -> dict:
    safety = {"contraindications": [], "adverse_reactions": [], "drug_interactions": []}
    if not text:
        return safety

    contra_pats = [
        r"(?:禁忌|Contraindications?)[:\s：]*([^\n]{5,1000})",
    ]
    for pat in contra_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            for sep in ["、", ",", "，", "\n", ";", "；"]:
                if sep in raw:
                    items = [x.strip() for x in raw.split(sep) if x.strip() and len(x.strip()) > 1]
                    safety["contraindications"] = items[:20]
                    break
            if not safety["contraindications"] and raw:
                safety["contraindications"] = [raw[:300]]
            break

    adr_pats = [
        r"(?:副作用|重大な副作用|Adverse\s+Reactions?|Side\s+Effects?)[:\s：]*([^\n]{5,1500})",
    ]
    for pat in adr_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            for sep in ["、", ",", "，", "\n", ";", "；"]:
                if sep in raw:
                    items = [x.strip() for x in raw.split(sep) if x.strip() and len(x.strip()) > 1]
                    safety["adverse_reactions"] = items[:30]
                    break
            if not safety["adverse_reactions"] and raw:
                safety["adverse_reactions"] = [raw[:300]]
            break

    interaction_pats = [
        r"(?:相互作用|Drug\s+Interactions?|併用禁忌|併用注意)[:\s：]*([^\n]{5,1000})",
    ]
    for pat in interaction_pats:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            for sep in ["、", ",", "，", "\n", ";", "；"]:
                if sep in raw:
                    items = [x.strip() for x in raw.split(sep) if x.strip() and len(x.strip()) > 1]
                    safety["drug_interactions"] = items[:20]
                    break
            if not safety["drug_interactions"] and raw:
                safety["drug_interactions"] = [raw[:300]]
            break

    return safety


def _parse_if_text_to_structured(text: str) -> dict:
    pk = extract_pk_from_text(text)
    formulation = _extract_if_formulation(text)
    storage = _extract_if_storage(text)
    safety = _extract_if_safety(text)
    return {
        "pk_parameters": pk,
        "formulation": formulation,
        "storage": storage,
        "safety": safety,
    }


async def _fetch_and_parse_if_pdf(
    drug_name: str,
    page_url: str,
) -> dict:
    """
    从 PMDA 页面找 IF PDF URL → 下载 → 解析 → 结构化提取。

    Returns:
        {
            "pdf_path": str,
            "pdf_url": str,
            "pdf_parsed": bool,
            "pk_parameters": str,        # 向后兼容：PK参数摘要文本
            "if_data": dict,             # v2.4新增：结构化IF数据
            "error": str | None,
        }
    """
    _empty = {
        "pdf_path": "",
        "pdf_url": "",
        "pdf_parsed": False,
        "pk_parameters": "",
        "if_data": {},
        "error": None,
    }

    try:
        if HTTP_POOL_AVAILABLE:
            client = await get_http_client()
        else:
            client = httpx.AsyncClient(
                timeout=_config.REQUEST_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0"},
            )

        try:
            resp = await client.get(page_url)
            resp.raise_for_status()
            html = resp.text
        finally:
            if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                await client.aclose()
    except httpx.HTTPStatusError as e:
        _empty["error"] = f"PMDA 页面访问失败 (HTTP {e.response.status_code}): 可能该药品在PMDA无审查报告或页面已变更。建议手动访问: {page_url}"
        return _empty
    except Exception as e:
        _empty["error"] = f"PMDA 页面访问异常 ({type(e).__name__}): {e}。URL: {page_url}"
        return _empty

    if len(html) < 200:
        _empty["error"] = f"PMDA 页面内容过短({len(html)}字符)，可能为重定向页或无数据页。URL: {page_url}"
        return _empty

    if_urls = _find_if_pdf_urls_in_page(html, page_url)
    if not if_urls:
        _empty["error"] = f"页面中未找到IF(Interview Form)文件链接。可能原因: (1)该药品无IF文档 (2)IF仅提供日文版 (3)页面结构变更。建议手动验证: {page_url}"
        return _empty

    target_url = if_urls[0]
    filename = target_url.split("/")[-1].split("?")[0] or f"if.pdf"

    dl = await pdf_parser.ensure_pdf(
        url=target_url,
        drug=drug_name,
        source="pmda",
        filename=filename,
    )
    if not dl.get("path"):
        dl_error = dl.get("error", "未知错误")
        _empty["pdf_url"] = target_url
        _empty["error"] = f"IF PDF下载失败: {dl_error}。PDF源URL: {target_url}"
        return _empty

    if dl.get("size", 0) < 1024:
        _empty["pdf_path"] = dl["path"]
        _empty["pdf_url"] = target_url
        _empty["error"] = f"IF PDF文件过小({dl.get('size', 0)}B)，可能为错误页面或空文件。路径: {dl['path']}"
        return _empty

    try:
        parsed = pdf_parser.parse_pdf_file(dl["path"], doc_type="if")
        text = parsed.get("text", "") if isinstance(parsed, dict) else str(parsed)

        if len(text) < 50:
            _empty["pdf_path"] = dl["path"]
            _empty["pdf_url"] = target_url
            _empty["error"] = f"IF PDF文本提取过短({len(text)}字符)，可能为扫描版/图片PDF/加密PDF，无法提取文字内容"
            return _empty

        if_data = _parse_if_text_to_structured(text)

        pk_summary_parts = []
        for k, v in if_data.get("pk_parameters", {}).items():
            if k == "raw_snippet" or not v:
                continue
            pk_summary_parts.append(f"{k}: {v}")
        pk_summary = "; ".join(pk_summary_parts)

        return {
            "pdf_path": dl["path"],
            "pdf_url": target_url,
            "pdf_parsed": True,
            "pk_parameters": pk_summary or text[:3000],
            "if_data": if_data,
            "error": None,
        }
    except Exception as e:
        _empty["pdf_path"] = dl["path"]
        _empty["pdf_url"] = target_url
        _empty["error"] = f"IF PDF解析异常 ({type(e).__name__}): {e}"
        return _empty


# ─────────────────────────────────────────────────────────
# PMDA搜索辅助函数（v5.0新增）
# ─────────────────────────────────────────────────────────

async def _try_pmda_search_urls(
    search_urls: list[tuple[str, str]],
    drug_name: str,
) -> tuple[list[dict], str, str]:
    """
    尝试多个PMDA搜索URL，返回第一个成功的结果。

    Args:
        search_urls: [(url, lang_label), ...]
        drug_name: 目标药品名（用于日志）

    Returns:
        (results_list, last_successful_url, last_error_message)
    """
    all_results = []
    last_search_url = ""
    last_error = ""

    for search_url, lang_label in search_urls:
        last_search_url = search_url
        try:
            async with httpx.AsyncClient(
                timeout=_config.REQUEST_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ja,en-US;q=0.9,en;q=0.8"},
            ) as client:
                resp = await client.get(search_url)
                resp.raise_for_status()
                html = resp.text

            results = _parse_pmda_results(html, search_url, drug_name=drug_name)

            if results:
                logger.info(f"[PMDA] {lang_label.upper()}搜索找到 {len(results)} 条结果: {drug_name}")
                all_results.extend(results)
                break
            else:
                visible_text = re.sub(r'<(?:script|style)\b[^>]*>.*?</(?:script|style)>', '', html, flags=re.I | re.S)
                visible_text = re.sub(r'<[^>]+>', ' ', visible_text).lower()
                no_results = any(marker in visible_text for marker in (
                    "no results", "no records found", "0 results",
                    "検索結果はありません", "該当する情報はありません", "該当する医薬品はありません",
                ))
                if not no_results:
                    raise ValueError("PMDA response had no verified matching links or explicit zero-result message")
                logger.info(f"[PMDA] {lang_label.upper()}搜索明确返回零结果，尝试下一个接口...")

        except Exception as e:
            last_error = "; ".join(filter(None, (last_error, f"{lang_label}: {type(e).__name__}: {e}")))
            logger.warning(f"[PMDA] {lang_label.upper()}搜索失败: {e}")
            continue

    return all_results, last_search_url, last_error


# ─────────────────────────────────────────────────────────
# PMDA结果解析
# ─────────────────────────────────────────────────────────


def _parse_pmda_results(html: str, search_url: str = "", drug_name: str = "") -> list[dict]:
    """
    从 PMDA 搜索页提取结果（纯正则 + 药品名相关性评分）。
    
    v4.0 改进：
      - 增加药品名相关性评分（避免返回无关结果）
      - 扩展 skip_kws 降低误判率
      - 支持日文/英文混合内容匹配
    """
    results = []
    drug_lower = drug_name.lower().strip() if drug_name else ""

    links = re.findall(
        r'<a\s+href="([^"]+)"[^>]*>\s*([^<]{4,200})\s*</a>',
        html,
        re.IGNORECASE,
    )

    expanded_search_terms = {drug_lower}
    if drug_lower in _DRUG_NAME_MAPPING:
        for alias in _DRUG_NAME_MAPPING[drug_lower]:
            expanded_search_terms.add(alias.lower())
            expanded_search_terms.add(alias.lower().replace(" ", ""))

    for href, title in links:
        title = title.strip()
        if len(title) < 5:
            continue
        skip_kws = [
            "home", "menu", "sitemap", "privacy", "copyright", "about", "search",
            "top page", "ホーム", "メニュー", "サイトマップ",
            "pmda", "pmda go", "pharmaceuticals",
            "english", "日本語", "language",
            "contact us", "お問い合わせ",
            "accessibility", "利用規約",
        ]
        if any(kw in title.lower() for kw in skip_kws):
            continue
        if href and not href.startswith("http"):
            href = "https://www.pmda.go.jp" + href

        relevance_score = _calc_relevance(title, drug_lower, expanded_search_terms)

        results.append({
            "title": title,
            "url": href,
            "description": "",
            "relevance_score": relevance_score,
            "pdf_path": "",
            "pdf_url": "",
            "pdf_parsed": False,
            "pk_parameters": "",
        })

    results.sort(key=lambda x: x["relevance_score"], reverse=True)
    return [r for r in results if r["relevance_score"] > 0][:10]


def _calc_relevance(title: str, drug_lower: str, search_terms: set) -> float:
    """
    计算搜索结果与目标药品名的相关性分数。
    
    Scoring:
      - 完全匹配药品名: +1.0
      - 部分匹配(包含搜索词): +0.5
      - 昵称/商品名匹配: +0.3
      - 无任何匹配: 0.0 (将被过滤)
    """
    if not drug_lower:
        return 0.5

    title_lower = title.lower().replace(" ", "")
    score = 0.0

    if drug_lower.replace(" ", "") in title_lower:
        score += 1.0

    for term in search_terms:
        term_clean = term.replace(" ", "").lower()
        if term_clean and term_clean in title_lower:
            score += 0.5
            break

    return min(score, 2.0)
