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
import asyncio
import logging
import hashlib
import unicodedata
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit
import httpx
from bs4 import BeautifulSoup

from .base import BaseDataSource, DataSourceResult
from . import config as _config
from parser import pdf_parser
from parser.pdf_worker import parse_pdf_file_isolated, PDFWorkerError
from utils.pk_extractor import extract_pk_from_text

# 导入HTTP连接池（用于连接复用，提升40%+网络性能）
try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

logger = logging.getLogger(__name__)

# Historical endpoints retained as import constants; the current adapter uses
# the public PmdaSearch name form below, not these formerly guessed URLs.
PMDA_SEARCH_URL_EN = "https://www.pmda.go.jp/english/searchij/search?search="
# 备用接口1：日文搜索页面（可能404，需try-except处理）
PMDA_SEARCH_URL_JP = "https://www.pmda.go.jp/searchiji/search?search="
# 备用接口2：新版PMDA药品搜索（2024年后启用）
PMDA_SEARCH_URL_EN_NEW = "https://www.pmda.go.jp/english/review-services/reviews/approved-applications/?keyword="
PMDA_SEARCH_URL_JP_NEW = "https://www.pmda.go.jp/review-services/reviews/approved-applications/?keyword="
PMDA_PRODUCT_SEARCH_URL = "https://www.pmda.go.jp/PmdaSearch/iyakuSearch/"
PMDA_REVIEW_LIST_URL = "https://www.pmda.go.jp/english/review-services/reviews/approved-information/drugs/0001.html"
PMDA_PRODUCT_PAGE_LIMIT = 100


def _name_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

def _get_pmda_search_urls(drug_name: str) -> list[tuple[str, str]]:
    """Compatibility descriptor for the current public search-form entry."""
    # The old four guessed endpoints are not the current product search form.
    return [(PMDA_PRODUCT_SEARCH_URL, "official_name_form")]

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

def _pmda_search_terms(drug_name: str) -> list[dict]:
    terms = [{"term": drug_name.strip(), "basis": "user_input", "source_url": None}]
    key = _name_key(drug_name)
    for inn, aliases in _DRUG_NAME_MAPPING.items():
        if key in {_name_key(inn), *(_name_key(alias) for alias in aliases)}:
            for alias in aliases:
                if re.search(r"[\u3040-\u30ff]", alias) and _name_key(alias) != key:
                    terms.append({"term": alias.strip(), "basis": "declared_search_alias",
                                  "source_url": None})
            break
    return terms[:3]


def _official_url(href: str, base_url: str) -> str:
    url = urljoin(base_url, href)
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {"www.pmda.go.jp", "www.info.pmda.go.jp"}:
        return ""
    if parsed.username or parsed.password:
        return ""
    return url


def _pmda_form_data(html: str, term: str, scope: str = "name") -> list[tuple[str, str]]:
    if not term.strip() or len(term) > 80 or scope not in {"name", "physchemofactingredients", "allsearch"}:
        raise ValueError("PMDA query name/scope is outside the bounded public form")
    soup = BeautifulSoup(html, "html.parser")
    form = soup.find("form", id="iyakuSearchForm")
    if not form or form.get("method", "").lower() != "post" or _official_url(form.get("action", ""), PMDA_PRODUCT_SEARCH_URL) != PMDA_PRODUCT_SEARCH_URL.rstrip("/"):
        raise ValueError("PMDA product search form is not recognized")
    data = []
    for element in form.find_all(["input", "select"]):
        name = element.get("name")
        if not name:
            continue
        if element.name == "select":
            option = element.find("option", selected=True) or element.find("option")
            value = option.get("value", "") if option else ""
        else:
            kind = element.get("type", "text")
            if kind in {"button", "image", "submit"} or (kind in {"radio", "checkbox"} and not element.has_attr("checked")):
                continue
            value = element.get("value", "")
        if name == "nameWord":
            value = term if scope == "name" else ""
        if name == "koumoku1Value" and scope != "name":
            value = scope
        if name == "koumoku1Word" and scope != "name":
            value = term
        if name == "ListRows":
            value = str(PMDA_PRODUCT_PAGE_LIMIT)
        # Choose the original public document columns explicitly.
        if name.startswith("dispColumnsList["):
            continue
        data.append((name, value))
    if not any(name == "nameWord" for name, _ in data):
        raise ValueError("PMDA search name field is missing")
    data.extend([(f"dispColumnsList[{index}]", value) for index, value in
                 ((0, "1"), (1, "2"), (2, "3"), (3, "23"), (8, "11"))])
    data.extend([("btnA.x", "5"), ("btnA.y", "5")])
    return data


def _parse_pmda_product_page(html: str, query_term: str, scope: str = "name") -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    if "検索結果" not in title:
        raise ValueError("PMDA returned a form or unrecognized page, not search results")
    text = soup.get_text(" ", strip=True)
    table = soup.find("table", id="ResultList")
    if "条件に該当する添付文書はありませんでした" in text:
        if table and any(tr.find_all("td", recursive=False) for tr in table.find_all("tr")):
            raise ValueError("PMDA zero-result message conflicts with product rows")
        return {"products": [], "reported_total": 0, "reported_pages": 0, "explicit_zero": True}
    if not table:
        raise ValueError("PMDA result table and explicit zero-result message are missing")
    count = re.search(r"検索結果\s*([\d,]+)\s*件[／/]全\s*([\d,]+)\s*ページ", text)
    if not count:
        raise ValueError("PMDA result count/page metadata are missing")
    rows = []
    valid_rows = 0
    for tr in table.find_all("tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 3:
            continue
        valid_rows += 1
        generic = cells[0].get_text(" ", strip=True)
        brand = cells[1].get_text(" ", strip=True)
        manufacturer = cells[2].get_text(" ", strip=True)
        # Name search can return partial matches; require the term in name fields,
        # never in a label's interactions, navigation or other document text.
        compact = lambda value: "".join(_name_key(value).split())
        if scope == "name" and compact(query_term) not in compact(generic + " " + brand):
            continue
        links = []
        for cell in cells[3:]:
            for anchor in cell.find_all("a", href=True):
                url = _official_url(anchor["href"], PMDA_PRODUCT_SEARCH_URL)
                if url:
                    links.append({"title": anchor.get_text(" ", strip=True), "url": url})
        general = cells[0].find("a", href=True)
        general_url = _official_url(general["href"], PMDA_PRODUCT_SEARCH_URL) if general else ""
        label = next((link["url"] for link in links if "/ResultDataSetPDF/" in link["url"]), "")
        if_url = next((link["url"] for link in links if "/go/interview/" in link["url"]), "")
        rows.append({"title": brand, "generic_name": generic, "brand_name": brand,
                     "manufacturer": manufacturer, "url": general_url,
                     "label_pdf_url": label, "if_pdf_url": if_url, "document_links": links,
                     "query_term": query_term, "query_scope": scope, "identity_match_status": "candidate",
                     "pdf_path": "", "pdf_url": "", "pdf_parsed": False, "pk_parameters": ""})
    return {"products": rows[:PMDA_PRODUCT_PAGE_LIMIT], "reported_rows": valid_rows,
            "reported_total": int(count.group(1).replace(",", "")),
            "reported_pages": int(count.group(2).replace(",", "")), "explicit_zero": False}


def _pmda_heading_value(heading) -> str:
    """Read this heading's following field, stopping at the next heading.

    A heading's parent can also contain a chemical-name or interaction section.
    Reading that complete parent would turn unrelated body mentions into names.
    """
    parts = []

    def collect(node):
        name = getattr(node, "name", None)
        if name and re.fullmatch(r"h[1-6]", name, re.I):
            return True
        if name in {"script", "style"}:
            return False
        if isinstance(node, str):
            parts.append(str(node))
            return False
        for child in getattr(node, "children", ()):
            if collect(child):
                return True
        return False

    for sibling in heading.next_siblings:
        if collect(sibling):
            break
    return " ".join(part.strip() for part in parts if part.strip())


def _pmda_label_name_basis(html: str, term: str, scope: str) -> dict:
    """Only explicit general/brand name blocks can bind a discovered label."""
    soup = BeautifulSoup(html, "html.parser")
    fields = []
    for block_id, header in (("HDR_PhyschemOfActIngredients", "一般的名称"),
                             ("HDR_ApprovalEtc", "販売名英語表記")):
        block = soup.find("div", id=block_id)
        if not block:
            continue
        for heading in block.find_all("h3"):
            if heading.get_text(" ", strip=True) == header:
                value = _pmda_heading_value(heading)
                fields.append({"locator": f"#{block_id}/h3={header}",
                               "original": header + " " + value, "value_original": value,
                               "field": header, "range": "following field up to next heading, within heading parent"})
    needle = re.escape(_name_key(term))
    pattern = re.compile(r"(?<![a-z0-9])" + needle + r"(?![a-z0-9])", re.I)
    allowed = "一般的名称" if scope == "physchemofactingredients" else "販売名英語表記"
    matching = [field for field in fields if field["field"] == allowed and pattern.search(_name_key(field["value_original"]))]
    relation = "containing" if matching else "unmatched"
    for field in matching:
        parenthesized = re.findall(r"[（(]([^()（）]+)[）)]", field["original"])
        if scope == "physchemofactingredients" and any(_name_key(name) == _name_key(term) for name in parenthesized):
            relation = "exact"
    return {"matching_fields": matching, "name_fields": fields, "matched": bool(matching),
            "name_relation": relation,
            "identity_match_status": "candidate", "human_approved": False}


async def _query_pmda_official(drug_name: str) -> dict:
    attempts, products, errors = [], [], []
    terms = [{**candidate, "scope": "name"} for candidate in _pmda_search_terms(drug_name)]
    # English/JAN/brand discovery is generic and does not depend on a drug whitelist.
    if re.search(r"[a-zA-Z]", drug_name) and not re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", drug_name):
        terms[1:1] = [{"term": drug_name.strip(), "basis": "official_general_name_field_discovery",
                       "source_url": PMDA_PRODUCT_SEARCH_URL, "scope": "physchemofactingredients"},
                      {"term": drug_name.strip(), "basis": "bounded_brand_discovery_requires_name_block",
                       "source_url": PMDA_PRODUCT_SEARCH_URL, "scope": "allsearch"}]
    last_parsed = {}
    async with httpx.AsyncClient(timeout=_config.REQUEST_TIMEOUT_SECONDS, follow_redirects=True,
                                 headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ja,en;q=0.8"}) as client:
        try:
            response = await client.get(PMDA_PRODUCT_SEARCH_URL)
            response.raise_for_status()
            form_html = response.text
            attempts.append({"method": "GET", "url": str(response.url), "role": "search_form",
                             "http_status": response.status_code, "response_bytes": len(response.content),
                             "response_sha256": hashlib.sha256(response.content).hexdigest()})
        except Exception as exc:
            return {"products": [], "attempts": [{"method": "GET", "url": PMDA_PRODUCT_SEARCH_URL,
                     "role": "search_form", "error": f"{type(exc).__name__}: {exc}"}],
                    "error": f"{type(exc).__name__}: {exc}", "reported_total": None, "reported_pages": None}
        for candidate in terms:
            attempt = {"method": "POST", "url": PMDA_PRODUCT_SEARCH_URL.rstrip("/"), **candidate}
            try:
                data = _pmda_form_data(form_html, candidate["term"], candidate["scope"])
                # Persist JSON arrays before the audit walk. Tuple pairs are
                # encoded as arrays by JSON but are not walked as text fields;
                # keeping tuples here would silently omit controls until reload.
                attempt["form_fields"] = [[name, value] for name, value in data]
                response = await client.post(attempt["url"], content=urlencode(data),
                                             headers={"Content-Type": "application/x-www-form-urlencoded"})
                response.raise_for_status()
                attempt.update(http_status=response.status_code, response_url=str(response.url),
                               response_bytes=len(response.content), response_sha256=hashlib.sha256(response.content).hexdigest())
                parsed = _parse_pmda_product_page(response.text, candidate["term"], candidate["scope"])
                last_parsed = parsed
                if candidate["scope"] == "name" and parsed["reported_total"] > 0 and not parsed["products"]:
                    errors.append("PMDA positive name-search Count has no matching target name fields; identity unresolved, not zero hits")
                    attempt["target_name_state"] = "unresolved"
                if candidate["scope"] != "name":
                    discovered = parsed["products"]
                    verified, rejected = [], []
                    for product in discovered[:10]:
                        label_url = product["label_pdf_url"].replace("/ResultDataSetPDF/", "/")
                        label_attempt = {"method": "GET", "url": label_url, "role": "name_block_verification",
                                         "term": candidate["term"], "scope": candidate["scope"]}
                        try:
                            if not label_url:
                                raise ValueError("Discovered product has no explicit label link")
                            label_response = await client.get(label_url)
                            label_response.raise_for_status()
                            basis = _pmda_label_name_basis(label_response.text, candidate["term"], candidate["scope"])
                            label_attempt.update(http_status=label_response.status_code, response_bytes=len(label_response.content),
                                                 response_sha256=hashlib.sha256(label_response.content).hexdigest(), matched=basis["matched"])
                            if not basis["matched"]:
                                rejected.append({"title": product["title"], "reason": "query_not_in_explicit_target_name_block"})
                            else:
                                product.update(name_basis={**basis, "source_url": label_url,
                                               "response_sha256": label_attempt["response_sha256"]},
                                               url=label_url)
                                verified.append(product)
                        except Exception as exc:
                            label_attempt["error"] = f"{type(exc).__name__}: {exc}"
                            errors.append(label_attempt["error"])
                            rejected.append({"title": product["title"], "reason": "name_block_not_obtained"})
                        attempts.append(label_attempt)
                    parsed["products"] = verified
                    attempt.update(discovered_rows=len(discovered), inspected_rows=min(10, len(discovered)),
                                   rejected_rows=rejected, identity_verification_limit=10)
                    if discovered and not verified:
                        errors.append("PMDA discovery returned rows but no target name block was verified")
                attempt.update(reported_total=parsed["reported_total"], reported_pages=parsed["reported_pages"],
                               reported_rows=parsed.get("reported_rows", 0),
                               returned_matching_rows=len(parsed["products"]), explicit_zero=parsed["explicit_zero"])
                products = parsed["products"]
                attempts.append(attempt)
                if products:
                    return {**parsed, "attempts": attempts, "error": "; ".join(errors)}
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                attempt["error"] = message
                errors.append(message)
                attempts.append(attempt)
    return {"products": products, "attempts": attempts, "error": "; ".join(errors),
            "reported_total": last_parsed.get("reported_total"), "reported_pages": last_parsed.get("reported_pages")}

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

        last_search_url = ""
        last_error = ""
        try:
            official = await _query_pmda_official(drug_name)
            all_results = official["products"]
            last_error = official["error"]
            last_search_url = PMDA_PRODUCT_SEARCH_URL
            query_counts = [{key: attempt.get(key) for key in ("term", "scope", "reported_total", "reported_pages",
                            "reported_rows", "returned_matching_rows", "explicit_zero", "target_name_state")}
                            for attempt in official["attempts"] if attempt.get("method") == "POST"
                            and attempt.get("reported_total") is not None]
            coverage = {"retrieval_status": "partial", "state": "partial", "scope": "bounded_official_name_search",
                        "total_hits": official.get("reported_total"), "retrieved": len(all_results),
                        "total_hits_scope": "last_parsed_query_only; per-query Counts are separate, not summed",
                        "per_query_counts": query_counts, "truncated": True, "search_complete": False,
                        "page_limit": PMDA_PRODUCT_PAGE_LIMIT, "pages_retrieved_per_term": 1 if query_counts else 0,
                        "result_pages_obtained": len(query_counts),
                        "reported_total": official.get("reported_total"),
                        "reported_pages": official.get("reported_pages"),
                        "identity_verification_limit": 10, "identity_match_status": "candidate",
                        "all_pmda_products_complete": False, "fulltext_complete": False,
                        "note": "检索限指定名称/英日名称字段与首100行；英文发现仅复核前10行名称块。不是全PMDA/全部文件查全。"}

            if not all_results:
                return {
                    "status": "error" if last_error else "not_found",
                    "drug_name": drug_name,
                    "source": "PMDA",
                    "products": [],
                    "note": (f"PMDA 检索未完成，不能判断是否有药品记录: {last_error}" if last_error
                             else f"PMDA 指定查询未取得目标名称候选: '{drug_name}'；不表示日本未批准或全源查全"),
                    "search_urls_attempted": [attempt["url"] for attempt in official["attempts"]],
                    "search_attempts": official["attempts"], "coverage": coverage,
                    "last_error": last_error,
                }

            first = all_results[0]
            page_url = first.get("url", "")

            if page_url:
                if_result = await _fetch_and_parse_if_pdf(drug_name, page_url, first.get("if_pdf_url", ""))
                first["pdf_url"] = if_result.get("pdf_url", "")
                first["pdf_path"] = if_result.get("pdf_path", "")
                first["pdf_parsed"] = if_result.get("pdf_parsed", False)
                first["pk_parameters"] = if_result.get("pk_parameters", "")
                first["if_data"] = if_result.get("if_data", {})
                first["if_text"] = if_result.get("if_text", "")
                first["text_acquisition_scope"] = if_result.get("text_acquisition_scope", "not_acquired")
                first["pdf_download_status"] = if_result.get("pdf_download_status", "not_acquired")
                first["pdf_parse_status"] = if_result.get("pdf_parse_status", "not_attempted")
                first["pdf_process_isolation"] = if_result.get("pdf_process_isolation", {})
                first["pdf_parse_metadata"] = if_result.get("pdf_parse_metadata", {})
                first["pdf_parse_errors"] = if_result.get("pdf_parse_errors", [])
                first["pdf_parse_coverage"] = if_result.get("pdf_parse_coverage", {})
                first["pdf_parse_pages"] = if_result.get("pdf_parse_pages", [])
                first["pdf_parse_attempts"] = if_result.get("pdf_parse_attempts", [])
                first["if_pdf_tables"] = if_result.get("if_pdf_tables", [])
                if if_result.get("extraction_artifact"):
                    first["extraction_artifact"] = if_result["extraction_artifact"]
                    first["extraction_payload_scope"] = if_result["extraction_payload_scope"]
                first["professional_review_state"] = "pending"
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
                "status": "partial" if first.get("pdf_parse_status") in {"parse_failed", "partial"} else "success",
                "drug_name": drug_name,
                "source": "PMDA",
                "products": all_results,
                "if_data": first.get("if_data", {}),
                "search_url": last_search_url,
                "search_attempts": official["attempts"], "coverage": coverage,
                "note": f"取得 {len(all_results)} 条PMDA目标名称候选记录；文件/医学审阅及全源覆盖待核。",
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
             "generic_name_jp": row.get("generic_name", ""),
             "name_basis": row.get("name_basis", {}), "query_scope": row.get("query_scope", "name"),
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


def _pdf_payload_trace(parsed: dict) -> dict:
    """Keep full extraction once in its bound worker artifact, not N copies.

    Native page text/tables/attempts remain byte-complete in the original
    worker JSON. The ordinary task retains the complete joined text and
    mechanical page/coverage/table inventories. Externalized fields are not
    silently counted as translated, reviewed, or missing source evidence.
    Legacy test/source results without an artifact retain their original shape.
    """
    trace = {"pdf_parse_metadata": parsed.get("metadata", {}),
             "pdf_parse_errors": parsed.get("errors", []),
             "pdf_parse_coverage": parsed.get("coverage", {}),
             "pdf_parse_pages": parsed.get("pages", []),
             "pdf_parse_attempts": parsed.get("attempts", []),
             "pdf_process_isolation": parsed.get("process_isolation", {}),
             "if_pdf_tables": parsed.get("tables", [])}
    artifact = parsed.get("extraction_artifact")
    if artifact is None:
        return trace
    if (not isinstance(artifact, dict) or artifact.get("schema_version") != "matrix-pdf-extraction-artifact/v1"
            or artifact.get("media_type") != "application/json" or not isinstance(artifact.get("path"), str)
            or type(artifact.get("bytes")) is not int or artifact["bytes"] <= 0
            or not isinstance(artifact.get("sha256"), str) or not isinstance(artifact.get("source_pdf_sha256"), str)):
        raise ValueError("invalid internal PDF extraction artifact")
    trace["extraction_artifact"] = artifact
    trace["pdf_parse_coverage"] = {**parsed.get("coverage", {}),
                                   "detected_table_fragments": len(parsed.get("tables", []))}
    trace["extraction_payload_scope"] = {
        "status": "externalized_complete_extraction",
        "full_extraction_location": "source_extractions/; resolve captured binding in runtime_source_documents.json",
        "payload_text_scope": "complete joined if_text plus mechanical coverage/page/table inventories",
        "externalized_scope": "complete per-page text, original detected tables, raw table attempts and extraction attempts",
        "translation_scope": "externalized fields are not included in payload translation coverage; full professional translation remains pending",
        "professional_review_state": "pending", "medical_approval": False,
    }
    pages = parsed.get("pages", [])
    trace["pdf_parse_pages"] = [
        {"page": page.get("page"), "partial": page.get("partial"),
         "coverage": page.get("coverage", {}),
         "errors": page.get("errors", []), "json_pointer": f"/result/pages/{index}"}
        for index, page in enumerate(pages) if isinstance(page, dict)]
    trace["pdf_parse_attempts"] = [
        {**{key: attempt[key] for key in ("method", "status", "partial", "success") if key in attempt},
         "errors_count": len(attempt.get("errors", [])) if isinstance(attempt.get("errors"), list) else None,
         "json_pointer": f"/result/attempts/{index}"}
        for index, attempt in enumerate(parsed.get("attempts", [])) if isinstance(attempt, dict)]
    trace["if_pdf_tables"] = {
        "status": "externalized_not_payload_translated", "count": len(parsed.get("tables", [])),
        "json_pointer": "/result/tables",
        "page_table_inventory": [{"page": page.get("page"), "count": len(page.get("tables", [])),
                                  "json_pointer": f"/result/pages/{index}/tables"}
                                 for index, page in enumerate(pages) if isinstance(page, dict)],
        "scope": "All original table bytes are retained in the bound extraction JSON; inventory is not medical interpretation.",
        "professional_review_state": "pending"}
    return trace


async def _fetch_and_parse_if_pdf(
    drug_name: str,
    page_url: str,
    if_pdf_url: str = "",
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
        "pdf_download_status": "not_acquired",
        "pdf_parse_status": "not_attempted",
        "pdf_process_isolation": {},
        "error": None,
    }

    if_urls = [_official_url(if_pdf_url, page_url)] if if_pdf_url else []
    if_urls = [url for url in if_urls if url]
    try:
        if if_urls:
            html = ""
        else:
            html = await _fetch_pmda_page_html(page_url)
    except Exception as exc:
        _empty["error"] = f"PMDA 页面访问异常 ({type(exc).__name__}): {exc}。URL: {page_url}"
        return _empty

    if not if_urls:
        if len(html) < 200:
            _empty["error"] = f"PMDA 页面内容过短({len(html)}字符)，可能为重定向页或无数据页。URL: {page_url}"
            return _empty
        if_urls = _find_if_pdf_urls_in_page(html, page_url)
    if not if_urls:
        _empty["error"] = f"页面中未找到IF(Interview Form)文件链接。建议手动验证: {page_url}"
        return _empty

    target_url = if_urls[0]
    filename = target_url.split("/")[-1].split("?")[0] or "if.pdf"
    dl = await pdf_parser.ensure_pdf(url=target_url, drug=drug_name, source="pmda", filename=filename)
    if not dl.get("path"):
        _empty["pdf_url"] = target_url
        _empty["error"] = f"IF PDF下载失败: {dl.get('error', '未知错误')}。PDF源URL: {target_url}"
        return _empty
    if dl.get("size", 0) < 1024:
        _empty.update(pdf_path=dl["path"], pdf_url=target_url,
                      pdf_download_status="acquired", pdf_parse_status="parse_failed",
                      error=f"IF PDF文件过小({dl.get('size', 0)}B)，可能为错误页面或空文件")
        return _empty
    try:
        parsed = await asyncio.to_thread(parse_pdf_file_isolated, dl["path"], doc_type="if",
                                        diagnostics_root=Path(dl["path"]).parent / ".pdf-diagnostics")
        text = parsed.get("text", "") if isinstance(parsed, dict) else str(parsed)
        trace = _pdf_payload_trace(parsed)
        if not text.strip():
            observed = parsed.get("coverage", {}).get("pages_observed", 0)
            _empty.update(pdf_path=dl["path"], pdf_url=target_url, pdf_download_status="acquired",
                          pdf_parse_status="partial" if parsed.get("partial") and type(observed) is int and observed > 0 else "parse_failed",
                          **trace, error="IF PDF未取得可用原生文本，图像/OCR/空白页状态须回查覆盖记录")
            return _empty
        if_data = _parse_if_text_to_structured(text)
        pk = "; ".join(f"{key}: {value}" for key, value in if_data.get("pk_parameters", {}).items()
                       if key != "raw_snippet" and value)
        return {"pdf_path": dl["path"], "pdf_url": target_url, "pdf_parsed": True,
                "pk_parameters": pk or text[:3000], "if_data": if_data,
                "if_text": text, "text_acquisition_scope": "downloaded_if_extracted_text",
                "pdf_download_status": "acquired",
                "pdf_parse_status": "partial" if parsed.get("partial") or parsed.get("errors") else "parsed",
                **trace,
                "professional_review_state": "pending", "error": None}
    except PDFWorkerError as exc:
        _empty.update(pdf_path=dl["path"], pdf_url=target_url, pdf_download_status="acquired",
                      pdf_parse_status="parse_failed", pdf_process_isolation={"status": "failed", "code": exc.code,
                                                                             **exc.diagnostics},
                      text_acquisition_scope="downloaded_if_pdf_text_not_acquired",
                      error=f"IF PDF隔离解析失败 ({exc.code})；已下载PDF及产品候选保留，文本/表格未完整取得")
        return _empty
    except Exception as exc:
        _empty.update(pdf_path=dl["path"], pdf_url=target_url, pdf_download_status="acquired",
                      pdf_parse_status="parse_failed", error=f"IF PDF解析异常 ({type(exc).__name__}): {exc}")
        return _empty


async def _fetch_pmda_page_html(page_url: str) -> str:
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
    except Exception:
        raise
    return html


# ─────────────────────────────────────────────────────────
# PMDA搜索辅助函数（v5.0新增）
# ─────────────────────────────────────────────────────────

async def _try_pmda_search_urls(
    search_urls: list[tuple[str, str]],
    drug_name: str,
) -> tuple[list[dict], str, str]:
    """Legacy suggestion signature, routed to the same current native adapter.

    Caller-supplied historical URL descriptors are not fetched. Full attempt
    metadata is available from query(); this tuple keeps existing callers valid.
    """
    result = await _query_pmda_official(drug_name)
    return result["products"], PMDA_PRODUCT_SEARCH_URL, result["error"]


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
