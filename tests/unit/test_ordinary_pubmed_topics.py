"""Offline HTTP evidence for ordinary names, broad queries and shared nine topics."""
from unittest.mock import Mock
from xml.sax.saxutils import escape

import httpx
import pytest

from sources import pubmed


def article_xml(pmids):
    return "<PubmedArticleSet>" + "".join(
        f"""<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>
        <ArticleTitle>Study of <i>candidate</i> {pmid}</ArticleTitle>
        <Abstract><AbstractText Label="RESULTS">{escape('Adverse observations. ' * 90)}</AbstractText>
        <AbstractText Label="CONCLUSIONS">Do not omit negative observations.</AbstractText></Abstract>
        </Article></MedlineCitation></PubmedArticle>""" for pmid in pmids
    ) + "</PubmedArticleSet>"


@pytest.fixture
def fake_http(monkeypatch):
    """Exercise all HTTP callbacks/parser without a network client or model."""
    searches, fetches = [], []
    toolkit = pubmed.get_toolkit()
    monkeypatch.setattr(toolkit, "rate_limit_ncbi", lambda: None)
    monkeypatch.setattr(pubmed, "HTTP_POOL_AVAILABLE", False)
    monkeypatch.setattr(pubmed.config, "PUBMED_API_KEY", "")
    monkeypatch.setattr("sources.force_persist.force_persist", Mock())

    async def once(fn, **_kwargs):
        return await fn()
    monkeypatch.setattr(pubmed, "retry_http_request", once)

    def install(responses, *, fetch_ids=None, fetch_error=None):
        class Client:
            def __init__(self, **_kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                await self.aclose()

            async def aclose(self):
                pass

            async def get(self, url, params):
                request = httpx.Request("GET", url, params=params)
                if url == pubmed.PUBMED_FETCH_URL:
                    fetches.append(dict(params))
                    if fetch_error:
                        return httpx.Response(fetch_error, request=request)
                    ids = params["id"].split(",") if fetch_ids is None else fetch_ids
                    return httpx.Response(200, text=article_xml(ids), request=request)
                assert url == pubmed.PUBMED_SEARCH_URL
                searches.append(dict(params))
                value = responses[params["term"]]
                if isinstance(value, int):
                    return httpx.Response(value, request=request)
                if callable(value):
                    value = value(params)
                return httpx.Response(200, json={"esearchresult": value}, request=request)

        monkeypatch.setattr(pubmed.httpx, "AsyncClient", Client)
        return searches, fetches

    return install


def responses_for(name, *, base_count=3, base_ids=("1", "2")):
    plan = pubmed.get_toolkit().make_plan(name, [])
    terms = {"base": plan["pubmed_base_query"], **plan["pubmed_queries"]}
    responses = {term: {"count": "0", "querytranslation": term, "idlist": []}
                 for term in terms.values()}
    responses[terms["base"]].update(count=str(base_count), idlist=list(base_ids))
    return terms, responses


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["finerenone", "mirogabalin", "华法林钠", "Compound Q-17 (hydrate)"])
async def test_ordinary_names_use_broad_and_unique_shared_nine_topics(fake_http, name):
    terms, responses = responses_for(name)
    responses[terms["PK_ADME"]].update(count="2", idlist=["2", "3"])
    responses[terms["safety"]].update(count="1", idlist=["3"])
    searches, fetches = fake_http(responses)
    result = await pubmed.query(name)
    assert result["status"] == "partial"
    assert [p["term"] for p in searches] == list(terms.values())
    assert len(searches) == 10 and len(fetches) == 1
    assert fetches[0]["id"] == "1,2,3"
    assert result["count"] == result["retrieved_count"] == 3
    assert result["total_count"] == result["coverage"]["total_hits"] == 3
    assert result["coverage"]["queries"]["BE_relative_BA"]["state"] == "searched_no_hits"
    assert result["coverage"]["queries"]["base"]["state"] == "partial"
    assert result["coverage"]["queries"]["PK_ADME"]["query_translation"] == terms["PK_ADME"]
    assert result["coverage"]["queries"]["PK_ADME"]["returned_pmids"] == ["2", "3"]
    assert result["coverage"]["full_text"] == "not_retrieved"
    assert result["coverage"]["identity_status"] == "unconfirmed"
    record = result["articles"][2]
    assert record["query_membership"] == ["PK_ADME", "safety"]
    assert record["classification_status"] == "pending_content_review"
    assert record["scientific_support"] == "not_evaluated"
    assert len(record["abstract"]) > 1000 and record["abstract"].endswith("Do not omit negative observations.")


@pytest.mark.asyncio
async def test_base_zero_skips_topics_without_claiming_ten_executed_queries(fake_http):
    terms, responses = responses_for("无登记药物甲", base_count=0, base_ids=())
    searches, fetches = fake_http(responses)
    result = await pubmed.query("无登记药物甲")
    assert result["status"] == "not_found"
    assert result["coverage"]["queries_executed"] == len(searches) == 1
    assert not fetches and result["total_count"] == result["count"] == 0
    assert result["coverage"]["queries"]["base"]["state"] == "searched_no_hits"
    for key, entry in result["coverage"]["queries"].items():
        if key != "base":
            assert entry["state"] == "not_executed_base_zero"
            assert entry["total_hits"] is entry["query_translation"] is None
    assert "九主题未执行" in result["note"]


@pytest.mark.asyncio
async def test_fully_retrieved_small_plan_is_still_candidate_abstracts(fake_http):
    terms, responses = responses_for("compound z", base_count=2)
    responses[terms["DDI"]].update(count="1", idlist=["2"])
    fake_http(responses)
    result = await pubmed.query("compound z")
    assert result["status"] == "success"
    assert result["coverage"]["search_complete"] is True
    assert result["coverage"]["truncated"] is False
    assert result["coverage"]["full_text"] == "not_retrieved"
    assert all(article["classification_status"] == "pending_content_review" for article in result["articles"])


@pytest.mark.asyncio
async def test_total_and_fetch_are_bounded_not_summed_topic_hits(fake_http):
    terms, responses = responses_for("metformin")
    for index, term in enumerate(terms.values()):
        responses[term] = lambda params, index=index, term=term: {
            "count": "1200", "querytranslation": term,
            "idlist": [str(index * 10 + n) for n in range(1, params["retmax"] + 1)],
        }
    searches, fetches = fake_http(responses)
    result = await pubmed.query("metformin", max_results=5000)
    assert all(params["retmax"] == 10 for params in searches)
    assert len(fetches) == 1 and len(fetches[0]["id"].split(",")) == 100
    assert result["count"] == 100 and result["total_count"] == 1200
    assert result["coverage"]["max_unique_records"] == 100
    assert result["status"] == "partial"


@pytest.mark.asyncio
async def test_topic_failure_does_not_discard_other_topics_or_become_zero(fake_http):
    terms, responses = responses_for("finerenone", base_count=2)
    responses[terms["BE_relative_BA"]] = 503
    responses[terms["safety"]].update(count="1", idlist=["2"])
    searches, fetches = fake_http(responses)
    result = await pubmed.query("finerenone")
    assert result["status"] == "partial" and result["count"] == 2
    assert len(searches) == 10 and len(fetches) == 1
    entry = result["coverage"]["queries"]["BE_relative_BA"]
    assert entry["state"] == "access_failed" and entry["total_hits"] is None
    assert "503" in entry["error_detail"]
    assert result["coverage"]["queries"]["safety"]["state"] == "searched_hits"


@pytest.mark.asyncio
async def test_missing_fetch_and_unexpected_records_keep_selected_pmids(fake_http):
    _, responses = responses_for("mirogabalin", base_count=2)
    fake_http(responses, fetch_ids=["1", "999"])
    result = await pubmed.query("mirogabalin")
    assert result["status"] == "partial" and result["count"] == 1
    assert result["coverage"]["missing_pmids"] == ["2"]
    assert result["coverage"]["unexpected_pmids"] == ["999"]
    assert result["coverage"]["queries"]["base"]["missing_pmids"] == ["2"]
    assert result["coverage"]["selected_pmids"] == ["1", "2"]
    assert [article["pmid"] for article in result["articles"]] == ["1"]


@pytest.mark.asyncio
async def test_fetch_failure_is_not_no_literature(fake_http):
    _, responses = responses_for("compound r", base_count=2)
    fake_http(responses, fetch_error=500)
    result = await pubmed.query("compound r")
    assert result["status"] == "error" and result["articles"] == []
    assert result["total_count"] == 2 and result["coverage"]["missing_pmids"] == ["1", "2"]
    assert result["coverage"]["fetch_state"] == "access_failed"
    assert "500" in result["error_detail"]


@pytest.mark.asyncio
async def test_unknown_query_translation_is_null_and_not_fabricated(fake_http):
    terms, responses = responses_for("compound k", base_count=2)
    del responses[terms["base"]]["querytranslation"]
    fake_http(responses)
    result = await pubmed.query("compound k")
    assert result["status"] == "partial"
    entry = result["coverage"]["queries"]["base"]
    assert entry["query_translation"] is None and entry["traceability_missing"] is True
    assert entry["search_complete"] is False


@pytest.mark.asyncio
async def test_positive_count_without_ids_is_failed_not_zero(fake_http):
    terms, responses = responses_for("compound h", base_count=8, base_ids=())
    searches, fetches = fake_http(responses)
    result = await pubmed.query("compound h")
    assert len(searches) == 10 and not fetches
    assert result["status"] == "error" and result["total_count"] == 8
    assert result["coverage"]["queries"]["base"]["state"] == "access_failed"


@pytest.mark.asyncio
async def test_repeated_ids_are_deduplicated_and_anomaly_recorded(fake_http):
    terms, responses = responses_for("compound j", base_count=2, base_ids=("1", "1", "2"))
    searches, fetches = fake_http(responses)
    result = await pubmed.query("compound j")
    assert len(searches) == 10 and fetches[0]["id"] == "1,2"
    assert result["coverage"]["queries"]["base"]["duplicate_returned_pmids"] == 1
    assert result["status"] == "partial" and result["count"] == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ['metformin" OR aspirin', "metformin[All Fields]", "metformin\nOR aspirin"])
async def test_control_syntax_is_rejected_without_http(fake_http, name):
    searches, fetches = fake_http({})
    result = await pubmed.query(name)
    assert result["status"] == "error" and not searches and not fetches


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, -1, True, 2.5])
async def test_invalid_limits_fail_before_http(fake_http, limit):
    searches, fetches = fake_http({})
    result = await pubmed.query("finerenone", max_results=limit)
    assert result["status"] == "error" and not searches and not fetches
