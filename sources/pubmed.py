"""
sources/pubmed.py
数据源：PubMed 文献数据库
查询某药品的生物等效性研究文献
官网：https://pubmed.ncbi.nlm.nih.gov
API：https://eutils.ncbi.nlm.nih.gov/entrez/eutils/

接口契约（base.py）：
  ✅ async def query(drug_name: str) -> PubMedDataSourceResult
  ✅ def get_source_name() -> str  # 返回 "PubMed"
  ✅ 顶层字段：status / drug_name / source
"""

import httpx
import asyncio
import logging
import xml.etree.ElementTree as ET

import config
from .base import BaseDataSource, PubMedDataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG

try:
    from http_client_pool import get_http_client
    HTTP_POOL_AVAILABLE = True
except ImportError:
    HTTP_POOL_AVAILABLE = False

PUBMED_API_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PUBMED_SEARCH_URL = f"{PUBMED_API_BASE}/esearch.fcgi"
PUBMED_FETCH_URL = f"{PUBMED_API_BASE}/efetch.fcgi"

logger = logging.getLogger(__name__)


class PubMedSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "PubMed"

    async def _do_query(self, drug_name: str, max_results: int = 10) -> PubMedDataSourceResult:
        if not drug_name or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "PubMed",
                "error_detail": "药品名称不能为空",
                "note": "药品名称不能为空",
                "articles": [],
                "count": 0,
            }
        search_term = f"{drug_name} bioequivalence[Title/Abstract]"
        coverage = {
            "query": search_term, "total_hits": None, "retmax": max_results,
            "retrieved": 0, "truncated": True, "search_complete": False,
            "scope": "PubMed bibliographic records and abstracts; full text not retrieved",
        }
        try:
            if not isinstance(max_results, int) or max_results < 1:
                raise ValueError("max_results must be a positive integer")
            params = {
                "db": "pubmed",
                "term": search_term,
                "retmax": max_results,
                "retmode": "json",
                "sort": "relevance",
            }
            if config.PUBMED_API_KEY:
                params["api_key"] = config.PUBMED_API_KEY

            if HTTP_POOL_AVAILABLE:
                client = await get_http_client()
            else:
                client = httpx.AsyncClient(timeout=STANDARD_RETRY_CONFIG.timeout)

            try:
                async def _fetch_search() -> dict:
                    resp = await client.get(PUBMED_SEARCH_URL, params=params)
                    resp.raise_for_status()
                    return resp.json()

                data = await retry_http_request(
                    _fetch_search,
                    max_retries=STANDARD_RETRY_CONFIG.max_retries,
                    retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
                )
            finally:
                if not HTTP_POOL_AVAILABLE and isinstance(client, httpx.AsyncClient):
                    await client.aclose()

            search = data.get("esearchresult")
            if not isinstance(search, dict) or not isinstance(search.get("idlist"), list):
                raise ValueError("PubMed search response has no valid esearchresult/idlist")
            if search.get("ERROR") or search.get("errorlist"):
                raise ValueError(f"PubMed search rejected the query: {search.get('ERROR') or search.get('errorlist')}")
            id_list = search["idlist"]
            total_hits = int(search["count"]) if "count" in search else None
            coverage["total_hits"] = total_hits
            coverage["ids_retrieved"] = len(id_list)
            if not id_list:
                if total_hits != 0:
                    raise ValueError("PubMed returned no IDs without confirming zero total hits")
                coverage.update(truncated=False, search_complete=True)
                return {
                    "status": "not_found",
                    "drug_name": drug_name,
                    "source": "PubMed",
                    "articles": [],
                    "count": 0,
                    "total_count": 0,
                    "search_term": search_term,
                    "coverage": coverage,
                    "note": f"未找到 '{drug_name}' 的生物等效性相关文献",
                }

            articles = await _fetch_article_details(id_list)
            if not articles:
                raise ValueError("PubMed matched IDs but returned no parsed article records")
            returned_ids = {article.get("pmid") for article in articles}
            missing_ids = [pmid for pmid in id_list if pmid not in returned_ids]
            complete = total_hits is not None and len(articles) >= total_hits and not missing_ids
            coverage.update(
                retrieved=len(articles), truncated=not complete,
                search_complete=complete, missing_pmids=missing_ids,
            )

            result = {
                "status": "success",
                "drug_name": drug_name,
                "source": "PubMed",
                "articles": articles,
                "count": len(articles),
                "search_term": search_term,
                "total_count": total_hits,
                "coverage": coverage,
                "note": "完整获取本检索式命中的摘要记录" if complete else "有限检索；尚未获取全部命中记录，详见 coverage",
            }

            from .force_persist import force_persist as _fp_pm
            _fp_pm("pubmed", drug_name, result)

            return result

        except httpx.HTTPStatusError as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "PubMed",
                "error_detail": f"HTTP {e.response.status_code}: {e}",
                "note": "PubMed API请求失败",
                "search_term": search_term,
                "coverage": coverage,
            }
            from .force_persist import force_persist as _fp_pm_err1
            _fp_pm_err1("pubmed", drug_name, error_result)
            return error_result
        except Exception as e:
            error_result = {
                "status": "error",
                "drug_name": drug_name,
                "source": "PubMed",
                "error_detail": f"{type(e).__name__}: {e}",
                "note": "PubMed查询异常",
                "search_term": search_term,
                "coverage": coverage,
            }
            from .force_persist import force_persist as _fp_pm_err2
            _fp_pm_err2("pubmed", drug_name, error_result)
            return error_result

    async def query(self, drug_name: str, max_results: int = 10) -> PubMedDataSourceResult:
        self.before_query(drug_name)
        try:
            result = await self._do_query(drug_name, max_results=max_results)
            self.after_query(result)
            return result
        except Exception as e:
            return self.on_error(e)


_source = PubMedSource()


def get_source_name() -> str:
    return _source.get_source_name()


async def query(drug_name: str, max_results: int = 10) -> PubMedDataSourceResult:
    return await _source.query(drug_name, max_results=max_results)


async def _fetch_article_details(id_list: list) -> list:
    """根据PMID列表获取文献详细信息。"""
    if not id_list:
        return []

    params = {
        "db": "pubmed",
        "id": ",".join(id_list),
        "retmode": "xml",
    }
    if config.PUBMED_API_KEY:
        params["api_key"] = config.PUBMED_API_KEY

    async with httpx.AsyncClient(timeout=STANDARD_RETRY_CONFIG.timeout) as client:
        async def _fetch_details() -> str:
            resp = await client.get(PUBMED_FETCH_URL, params=params)
            resp.raise_for_status()
            return resp.text

        xml_text = await retry_http_request(
            _fetch_details,
            max_retries=STANDARD_RETRY_CONFIG.max_retries,
            retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
        )

    return _parse_pubmed_xml(xml_text)


def _parse_pubmed_xml(xml_text: str) -> list:
    """解析PubMed XML响应，提取关键字段。"""
    articles = []
    try:
        root = ET.fromstring(xml_text)
        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID", "")
            title_node = article.find(".//ArticleTitle")
            title = "".join(title_node.itertext()).strip() if title_node is not None else ""
            abstract_sections = []
            for section in article.findall(".//Abstract/AbstractText"):
                text = "".join(section.itertext()).strip()
                label = section.get("Label") or section.get("NlmCategory") or ""
                abstract_sections.append({"label": label, "text": text})
            abstract = "\n\n".join(
                f"{section['label']}: {section['text']}" if section["label"] else section["text"]
                for section in abstract_sections
            )
            journal = article.findtext(".//Journal/Title", "")
            year = article.findtext(".//PubDate/Year", "")
            authors = article.findall(".//Author")
            author_names = [
                f"{a.findtext('LastName', '')} {a.findtext('ForeName', '')}"
                for a in authors[:3] if a.findtext("LastName", "")
            ]
            articles.append({
                "pmid": pmid,
                "title": title,
                "abstract": abstract,
                "abstract_sections": abstract_sections,
                "journal": journal,
                "year": year,
                "authors": ", ".join(author_names),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            })
    except Exception as e:
        logger.warning(f"[PubMed] XML解析失败: {type(e).__name__}: {e}")
        raise ValueError("PubMed article XML could not be parsed") from e
    return articles
