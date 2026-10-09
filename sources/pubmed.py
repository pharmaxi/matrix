"""
sources/pubmed.py
数据源：PubMed 文献数据库
按药名字面短语查询一般文献及共用药品调研九主题（有限候选目录/摘要）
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
import re

import config
from .base import BaseDataSource, PubMedDataSourceResult
from .http_retry import retry_http_request, STANDARD_RETRY_CONFIG
from .pubmed_corpus import get_toolkit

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
        if not isinstance(drug_name, str) or not drug_name.strip():
            return {
                "status": "error",
                "drug_name": drug_name,
                "source": "PubMed",
                "error_detail": "药品名称不能为空",
                "note": "药品名称不能为空",
                "articles": [],
                "count": 0,
            }
        search_term = None
        coverage = {
            "query": None, "total_hits": None, "retmax": None,
            "requested_max_results": max_results, "max_unique_records": 100,
            "retrieved": 0, "truncated": True, "search_complete": False,
            "state": "access_failed", "queries": {}, "queries_executed": 0,
            "missing_pmids": [], "unexpected_pmids": [], "full_text": "not_retrieved",
            "scope": "PubMed bibliographic records and abstracts; full text not retrieved",
            "identity_status": "unconfirmed", "scientific_support": "not_evaluated",
        }
        try:
            if isinstance(max_results, bool) or not isinstance(max_results, int) or max_results < 1:
                raise ValueError("max_results must be a positive integer")

            # The report Skill is the sole owner of the topic plan. make_plan
            # quotes plain names, rejects query control characters, and does not
            # turn a caller's literal input into verified identity or a MeSH term.
            plan = get_toolkit().make_plan(drug_name, [])
            search_term = plan["pubmed_base_query"]
            per_query_limit = min(max_results, 10)
            coverage.update(query=search_term, retmax=per_query_limit)
            queries = {"base": search_term, **plan["pubmed_queries"]}
            for key, term in queries.items():
                coverage["queries"][key] = {
                    "query": term, "retmax": per_query_limit, "total_hits": None,
                    "query_translation": None, "returned_pmids": [],
                    "ids_retrieved": 0, "retrieved": 0, "missing_pmids": [],
                    "state": "not_executed", "truncated": True, "search_complete": False,
                }

            selected_ids = []
            failures = []
            base_zero = False

            if HTTP_POOL_AVAILABLE:
                client = await get_http_client()
            else:
                client = httpx.AsyncClient(timeout=STANDARD_RETRY_CONFIG.timeout)

            try:
                for key, term in queries.items():
                    entry = coverage["queries"][key]
                    if base_zero:
                        entry["state"] = "not_executed_base_zero"
                        continue
                    params = {"db": "pubmed", "term": term, "retmax": per_query_limit,
                              "retmode": "json", "sort": "relevance"}
                    if config.PUBMED_API_KEY:
                        params["api_key"] = config.PUBMED_API_KEY
                    coverage["queries_executed"] += 1
                    try:
                        async def _fetch_search() -> dict:
                            await asyncio.to_thread(get_toolkit().rate_limit_ncbi)
                            resp = await client.get(PUBMED_SEARCH_URL, params=params)
                            resp.raise_for_status()
                            return resp.json()

                        data = await retry_http_request(
                            _fetch_search,
                            max_retries=STANDARD_RETRY_CONFIG.max_retries,
                            retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
                        )
                        search = data.get("esearchresult")
                        if not isinstance(search, dict) or not isinstance(search.get("idlist"), list):
                            raise ValueError("PubMed search response has no valid esearchresult/idlist")
                        if any(search.get(k) for k in ("error", "ERROR", "errorlist")):
                            raise ValueError(f"PubMed search rejected the query: {search.get('error') or search.get('ERROR') or search.get('errorlist')}")
                        total = int(search["count"])
                        entry["total_hits"] = total
                        if key == "base":
                            coverage["total_hits"] = total
                        ids = search["idlist"]
                        entry.update(returned_pmids=ids, ids_retrieved=len(ids),
                                     query_translation=search.get("querytranslation"),
                                     warnings=search.get("warninglist", {}))
                        if total < 0 or any(not isinstance(pmid, str) or not re.fullmatch(r"[1-9][0-9]*", pmid) for pmid in ids):
                            raise ValueError("PubMed search contains invalid Count/PMIDs")
                        if len(ids) > per_query_limit or len(set(ids)) > total:
                            raise ValueError("PubMed search Count/returned IDs exceed the request bound")
                        if not ids and total != 0:
                            raise ValueError("PubMed returned no IDs without confirming zero total hits")
                        entry["traceability_missing"] = not isinstance(entry["query_translation"], str) or not entry["query_translation"].strip()
                        entry["duplicate_returned_pmids"] = len(ids) - len(set(ids))
                        entry["state"] = "searched_hits" if ids else "searched_no_hits"
                        for pmid in ids:
                            if pmid not in selected_ids:
                                selected_ids.append(pmid)
                        base_zero = key == "base" and total == 0
                    except Exception as exc:
                        entry.update(state="access_failed", error_detail=f"{type(exc).__name__}: {exc}")
                        failures.append(f"{key}: {entry['error_detail']}")
            finally:
                if not HTTP_POOL_AVAILABLE:
                    await client.aclose()

            articles = []
            coverage["ids_retrieved"] = len(selected_ids)
            coverage["selected_pmids"] = selected_ids
            coverage["fetch_state"] = "not_executed_no_ids"
            if selected_ids:
                try:
                    fetched = await _fetch_article_details(selected_ids)
                    by_id = {article.get("pmid"): article for article in fetched}
                    coverage["unexpected_pmids"] = [pmid for pmid in by_id if pmid not in selected_ids]
                    # An EFetch record not selected by any executed query is not
                    # silently added to the candidate literature.
                    articles = [by_id[pmid] for pmid in selected_ids if pmid in by_id]
                    coverage["fetch_state"] = "retrieved" if articles else "parse_failed"
                    if not articles:
                        failures.append("EFetch: matched IDs but no selected article records were parsed")
                except Exception as exc:
                    coverage.update(fetch_state="access_failed", fetch_error=f"{type(exc).__name__}: {exc}")
                    failures.append(f"EFetch: {coverage['fetch_error']}")

            returned_ids = {article.get("pmid") for article in articles}
            missing_ids = [pmid for pmid in selected_ids if pmid not in returned_ids]
            for key, entry in coverage["queries"].items():
                if entry["state"] in ("searched_hits", "searched_no_hits"):
                    entry["missing_pmids"] = [pmid for pmid in dict.fromkeys(entry["returned_pmids"]) if pmid not in returned_ids]
                    entry["retrieved"] = len(set(entry["returned_pmids"]) & returned_ids)
                    entry["search_complete"] = (len(set(entry["returned_pmids"])) == entry["total_hits"]
                                                and not entry["missing_pmids"] and not entry["traceability_missing"]
                                                and not entry["duplicate_returned_pmids"])
                    entry["truncated"] = not entry["search_complete"]
                    if not entry["search_complete"]:
                        entry["state"] = "partial"
            for article in articles:
                article["query_membership"] = [key for key, entry in coverage["queries"].items()
                                               if article["pmid"] in entry["returned_pmids"]]
                article["query_membership_status"] = "candidate_not_content_classification"
            complete = (not failures and not coverage["unexpected_pmids"] and
                        all(entry["search_complete"] for entry in coverage["queries"].values()
                            if entry["state"] != "not_executed_base_zero"))
            status = ("not_found" if base_zero and complete else
                      "success" if articles and complete else "partial" if articles or base_zero else "error")
            coverage.update(
                retrieved=len(articles), truncated=not complete,
                search_complete=complete, missing_pmids=missing_ids,
                state="searched_no_hits" if status == "not_found" else "searched_hits" if status == "success" else status,
                failures=failures,
            )

            result = {
                "status": status,
                "drug_name": drug_name,
                "source": "PubMed",
                "articles": articles,
                "count": len(articles),
                "retrieved_count": len(articles),
                "search_term": search_term,
                # Topic hits overlap; only the broad query's Count is a total.
                "total_count": coverage["total_hits"],
                "coverage": coverage,
                "note": (f"本次药名字面标题/摘要基础式未检出 '{drug_name}'；九主题未执行，不代表无相关研究"
                         if status == "not_found" else
                         "已取得本次基础式及九主题命中的全部目录/可得摘要；全文未获取，候选仍待内容与适用性审阅"
                         if status == "success" else
                         "有限候选检索；存在截断、获取或检索追溯缺口，详见 coverage；全文未获取"
                         if status == "partial" else "PubMed检索或摘要获取失败，不是无文献"),
            }
            if failures:
                result["error_detail"] = "; ".join(failures)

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
                "articles": [], "count": 0, "retrieved_count": 0,
                "total_count": coverage["total_hits"],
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
                "articles": [], "count": 0, "retrieved_count": 0,
                "total_count": coverage["total_hits"],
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
            await asyncio.to_thread(get_toolkit().rate_limit_ncbi)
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
    """Use the report Skill's unique parser; retain old adapter's authors string."""
    try:
        articles = get_toolkit().parse_pubmed(xml_text.encode("utf-8"))
        for record in articles:
            record["author_names"] = list(record["authors"])
            record["authors"] = ", ".join(record["authors"][:3])
        return articles
    except Exception as e:
        logger.warning(f"[PubMed] XML解析失败: {type(e).__name__}: {e}")
        raise ValueError("PubMed article XML could not be parsed") from e
