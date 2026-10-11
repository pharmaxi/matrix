"""Offline regressions for omitted text, uncertain searches and wrong labels."""
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from sources import dailymed, pmda, pubmed


@pytest.fixture(autouse=True)
def no_persistence(monkeypatch):
    monkeypatch.setattr("sources.force_persist.force_persist", Mock())


def mock_html_client(monkeypatch, module, html="", error=None):
    response = httpx.Response(200, text=html, request=httpx.Request("GET", "https://example.test/search"))
    client = AsyncMock()
    client.get = AsyncMock(return_value=response, side_effect=error)
    client.__aenter__.return_value = client
    monkeypatch.setattr(module.httpx, "AsyncClient", Mock(return_value=client))
    if hasattr(module, "retry_http_request"):
        async def request_once(fn, **kwargs):
            return await fn()
        monkeypatch.setattr(module, "retry_http_request", request_once)
    return client


def test_pubmed_retains_inline_title_all_abstract_sections_and_long_text():
    long_text = "Study background. " * 100
    xml = f'''<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
      <ArticleTitle>Study of <i>drug</i> absorption</ArticleTitle><Abstract>
        <AbstractText Label="BACKGROUND">{long_text}</AbstractText>
        <AbstractText Label="RESULTS">Serious <b>adverse</b> reactions occurred.</AbstractText>
        <AbstractText Label="CONCLUSIONS">Do not omit this conclusion.</AbstractText>
      </Abstract></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>'''
    article = pubmed._parse_pubmed_xml(xml)[0]
    assert article["title"] == "Study of drug absorption"
    assert long_text.strip() in article["abstract"]
    assert "RESULTS: Serious adverse reactions occurred." in article["abstract"]
    assert article["abstract"].endswith("CONCLUSIONS: Do not omit this conclusion.")
    assert [section["label"] for section in article["abstract_sections"]] == ["BACKGROUND", "RESULTS", "CONCLUSIONS"]
    assert len(article["abstract"]) > 1000


def test_pubmed_malformed_xml_is_not_empty_evidence():
    with pytest.raises(ValueError, match="XML"):
        pubmed._parse_pubmed_xml("<PubmedArticleSet>")


@pytest.mark.asyncio
@pytest.mark.parametrize("total, ids, expected", [(27, ["1", "2"], "partial"), (0, [], "not_found"), (27, [], "error")])
async def test_pubmed_reports_search_coverage_and_does_not_hide_missing_hits(monkeypatch, total, ids, expected):
    client = Mock(get=AsyncMock(return_value=httpx.Response(
        200, json={"esearchresult": {"count": str(total), "idlist": ids, "querytranslation": '"metformin"[Title/Abstract]'}},
        request=httpx.Request("GET", pubmed.PUBMED_SEARCH_URL),
    )))
    monkeypatch.setattr(pubmed, "HTTP_POOL_AVAILABLE", True)
    monkeypatch.setattr(pubmed, "get_http_client", AsyncMock(return_value=client))
    monkeypatch.setattr(pubmed, "_fetch_article_details", AsyncMock(return_value=[{"pmid": pmid} for pmid in ids]))
    result = await pubmed.PubMedSource()._do_query("metformin", max_results=2)
    assert result["status"] == expected
    coverage = result["coverage"]
    assert coverage["query"] == pubmed.get_toolkit().make_plan("metformin", [])["pubmed_base_query"]
    assert coverage["total_hits"] == total
    assert coverage["retmax"] == 2
    assert coverage["retrieved"] == len(ids)
    assert coverage["truncated"] is (total > len(ids))
    assert result["search_term"] == coverage["query"]


@pytest.mark.asyncio
async def test_pubmed_missing_fetch_records_are_disclosed(monkeypatch):
    response = httpx.Response(200, json={"esearchresult": {"count": "2", "idlist": ["1", "2"], "querytranslation": '"metformin"[Title/Abstract]'}},
                              request=httpx.Request("GET", pubmed.PUBMED_SEARCH_URL))
    monkeypatch.setattr(pubmed, "HTTP_POOL_AVAILABLE", True)
    monkeypatch.setattr(pubmed, "get_http_client", AsyncMock(return_value=Mock(get=AsyncMock(return_value=response))))
    monkeypatch.setattr(pubmed, "_fetch_article_details", AsyncMock(return_value=[{"pmid": "1"}]))
    result = await pubmed.PubMedSource()._do_query("metformin")
    assert result["coverage"]["missing_pmids"] == ["2"]
    assert result["coverage"]["truncated"] is True
    assert result["coverage"]["search_complete"] is False


def test_pmda_does_not_let_navigation_consume_result_limit():
    navigation = "".join(f'<a href="/nav{i}">Home menu {i}</a>' for i in range(30))
    html = navigation + '<a href="/drug/metformin">Metformin product information</a>'
    result = pmda._parse_pmda_results(html, drug_name="metformin")
    assert len(result) == 1
    assert result[0]["url"] == "https://www.pmda.go.jp/drug/metformin"


@pytest.mark.asyncio
@pytest.mark.parametrize("html, error, expected", [
    ("", httpx.ConnectError("offline"), "error"),
    ("<html><h1>Verify your browser</h1></html>", None, "error"),
    ("<html><p>No results found</p></html>", None, "not_found"),
], ids=["transport", "unrecognized-page", "explicit-empty"])
async def test_pmda_distinguishes_failed_search_from_valid_empty(monkeypatch, html, error, expected):
    if expected == "not_found":
        form = '''<form id="iyakuSearchForm" action="/PmdaSearch/iyakuSearch" method="POST">
          <input name="nameWord" value=""><select name="ListRows"><option value="10">10</option></select>
          <select name="koumoku1Value"><option value=""></option></select><input name="koumoku1Word" value="">
          <select name="howtoRdSearchSel"><option value="or">or</option></select></form>'''
        client = mock_html_client(monkeypatch, pmda, form)
        client.post = AsyncMock(return_value=httpx.Response(
            200, text="<title>医療用医薬品 検索結果</title><p>条件に該当する添付文書はありませんでした。</p>",
            request=httpx.Request("POST", pmda.PMDA_PRODUCT_SEARCH_URL.rstrip("/"))))
    else:
        mock_html_client(monkeypatch, pmda, html, error)
    result = await pmda.PMDASource()._do_query("testcompound", use_drugfuture=False)
    assert result["status"] == expected
    assert bool(result["last_error"]) is (expected == "error")


@pytest.mark.asyncio
async def test_pmda_404_is_not_drug_absence(monkeypatch):
    response = httpx.Response(404, request=httpx.Request("GET", "https://example.test/moved"))
    error = httpx.HTTPStatusError("moved endpoint", request=response.request, response=response)
    mock_html_client(monkeypatch, pmda, error=error)
    result = await pmda.PMDASource()._do_query("testcompound", use_drugfuture=False)
    assert result["status"] == "error"


@pytest.mark.asyncio
async def test_dailymed_unmatched_first_label_and_query_heading_are_not_a_match(monkeypatch):
    html = '<h1>metformin</h1><a href="?setid=wrong">Aspirin tablets</a>'
    mock_html_client(monkeypatch, dailymed, html)
    result = await dailymed.DailyMedSource()._do_query("metformin")
    assert result["status"] == "error"
    assert "setid" not in result


@pytest.mark.asyncio
async def test_dailymed_link_identity_ignores_nested_markup(monkeypatch):
    html = '<a href="?setid=correct&amp;type=brand"><span>METFORMIN</span> hydrochloride tablets</a>'
    mock_html_client(monkeypatch, dailymed, html)
    assert await dailymed._find_setid("metformin") == "correct"


@pytest.mark.asyncio
@pytest.mark.parametrize("html, error, expected", [
    ("", httpx.TimeoutException("slow"), "error"),
    ("<html><p>Access denied</p></html>", None, "error"),
    ("<html><p>No results found</p></html>", None, "not_found"),
], ids=["transport", "unrecognized-page", "explicit-empty"])
async def test_dailymed_distinguishes_failed_search_from_valid_empty(monkeypatch, html, error, expected):
    mock_html_client(monkeypatch, dailymed, html, error)
    result = await dailymed.DailyMedSource()._do_query("metformin")
    assert result["status"] == expected
