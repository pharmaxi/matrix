"""Search inputs accepted by DailyMed, soft-empty pages and complete label handoff."""
import hashlib
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sources import dailymed as dm


@pytest.fixture(autouse=True)
def isolate_persistence(monkeypatch):
    monkeypatch.setattr("sources.force_persist.force_persist", Mock())


def install_html(monkeypatch, html, detail=None):
    search = httpx.Response(200,text=html,request=httpx.Request("GET",dm.DAILYMED_SEARCH))
    response_list=[search]
    if detail is not None:
        response_list.append(httpx.Response(200,text=detail,request=httpx.Request("GET",dm.DAILYMED_DRUG_PAGE)))
    client=AsyncMock()
    client.__aenter__.return_value=client
    client.get=AsyncMock(side_effect=response_list)
    monkeypatch.setattr(dm.httpx,"AsyncClient",Mock(return_value=client))
    monkeypatch.setattr(dm,"HTTP_POOL_AVAILABLE",False)
    async def once(fn,**kwargs):return await fn()
    monkeypatch.setattr(dm,"retry_http_request",once)
    return client,search


@pytest.mark.asyncio
async def test_single_hit_redirect_requires_official_label_heading_and_reuses_original(monkeypatch):
    html='<h1>Label: <span id="drug-label">SYNTHETIC NOVEL- synthetic ingredient tablets</span></h1><p>Complete end.</p>'
    client,_=install_html(monkeypatch,html)
    final_url='https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=synthetic-one'
    direct=httpx.Response(200,text=html,request=httpx.Request('GET',final_url))
    client.get=AsyncMock(return_value=direct)
    result=await dm.DailyMedSource()._do_query('SYNTHETIC NOVEL')
    assert result['status']=='success' and result['setid']=='synthetic-one'
    assert client.get.await_count==1 and result['detail_url']==final_url
    assert result['original_label_html']==html
    assert result['query_context']['response_kind']=='direct_label_redirect'
    assert result['coverage']['total_hits'] is None and result['coverage']['search_complete'] is False


@pytest.mark.asyncio
async def test_single_hit_wrong_label_cannot_use_body_interaction(monkeypatch):
    html='<h1>Label: OTHER DRUG</h1><p>SYNTHETIC NOVEL interaction.</p>'
    client,_=install_html(monkeypatch,html)
    client.get=AsyncMock(return_value=httpx.Response(200,text=html,request=httpx.Request('GET','https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=wrong')))
    result=await dm.DailyMedSource()._do_query('SYNTHETIC NOVEL')
    assert result['status']=='error' and 'setid' not in result
    assert result['query_context']['state']=='direct_label_name_unmatched'


@pytest.mark.parametrize('href',['https://other.example/drugInfo.cfm?setid=x','https://dailymed.nlm.nih.gov/dailymed/image.cfm?setid=x',
                                 'https://dailymed.nlm.nih.gov/dailymed/search.cfm?setid=x','https://user@dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=x'])
def test_only_official_label_document_urls_accepted(href):
    assert dm._official_label_url(href)==''


@pytest.mark.asyncio
@pytest.mark.parametrize("name",["SYNTHETIC NOVEL", "Synthetic+Second & Third", "Synthetic / extended-release", "SYNTHETIC 日本語"])
async def test_actual_search_parameter_accepts_complete_original_word(monkeypatch,name):
    install_html(monkeypatch,"<p>No results found</p>")
    context={}
    assert await dm._find_setid(name,context)==""
    params=parse_qs(urlparse(context["search_url"]).query)
    assert params=={"query":[name],"labeltype":["human"]}
    assert context["state"]=="explicit_zero_results" and context["total_hits"]==0


@pytest.mark.asyncio
async def test_keyword_not_received_zero_is_error_and_keeps_actual_page(monkeypatch):
    html="<span>(0 results)</span><p>No results were found because you did not enter a keyword.</p>"
    install_html(monkeypatch,html)
    result=await dm.DailyMedSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="error" and "zero on this page" in result["note"]
    assert result["query_context"]["state"]=="query_not_received"
    assert result["query_context"]["original_response_html"]==html


@pytest.mark.asyncio
async def test_bounded_one_label_keeps_whole_original_and_partial_scope(monkeypatch):
    search='<span>(24 results)</span><a href="?setid=synthetic">SYNTHETIC NOVEL tablets</a>'
    detail='<h1>Label: <span id="drug-label">SYNTHETIC NOVEL</span></h1><h2>12.3 Pharmacokinetics</h2><p>'+('Full original. '*600)+'</p><p>Negative finding retained at end.</p>'
    _,response=install_html(monkeypatch,search,detail)
    result=await dm.DailyMedSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="success" and result["identity_status"]=="candidate_only"
    assert result["original_label_html"]==detail and result["original_label_text"].endswith("Negative finding retained at end.")
    assert result["query_context"]["response_sha256"]==hashlib.sha256(response.content).hexdigest()
    assert result["query_context"]["selected_setid"]=="synthetic"
    assert result["coverage"]["retrieved"]==1 and result["coverage"]["total_hits"]==24
    assert result["coverage"]["search_complete"] is False


@pytest.mark.asyncio
async def test_query_header_and_interaction_result_cannot_select_wrong_label(monkeypatch):
    html='<h1>Search SYNTHETIC NOVEL</h1><p>SYNTHETIC NOVEL interactions</p><a href="?setid=wrong">OTHER DRUG tablets</a>'
    install_html(monkeypatch,html)
    result=await dm.DailyMedSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="error" and "setid" not in result
    assert result["query_context"]["original_response_html"]==html


@pytest.mark.asyncio
async def test_matched_search_link_but_wrong_detail_heading_is_not_accepted(monkeypatch):
    search='<a href="?setid=synthetic">SYNTHETIC NOVEL tablets</a>'
    detail='<h1>OTHER DRUG</h1><p>SYNTHETIC NOVEL interaction</p>'
    install_html(monkeypatch,search,detail)
    result=await dm.DailyMedSource()._do_query('SYNTHETIC NOVEL')
    assert result['status']=='error' and 'pk_parameters' not in result
    assert result['query_context']['label_state']=='name_unmatched'


@pytest.mark.parametrize('heading', [
 '<h1>Search results for SYNTHETIC NOVEL</h1><p>Request blocked.</p>',
 '<h1>Verify your browser: SYNTHETIC NOVEL</h1>',
 '<h1>Access denied SYNTHETIC NOVEL</h1>',
 '<h1>SYNTHETIC NOVEL</h1><p>Original label not provided.</p>',
 '<h1>Search results: <span id="drug-label">SYNTHETIC NOVEL</span></h1>',
])
def test_query_or_error_heading_cannot_be_label_identity(heading):
 assert dm._label_heading_matches(heading,'SYNTHETIC NOVEL') is False


@pytest.mark.asyncio
async def test_official_redirect_with_query_error_h1_is_error_not_target(monkeypatch):
 html='<h1>Search results for SYNTHETIC NOVEL</h1><p>Request blocked.</p>'
 client,_=install_html(monkeypatch,html)
 client.get=AsyncMock(return_value=httpx.Response(200,text=html,request=httpx.Request('GET','https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=synthetic')))
 result=await dm.DailyMedSource()._do_query('SYNTHETIC NOVEL')
 assert result['status']=='error' and 'pk_parameters' not in result
 assert result['query_context']['state']=='direct_label_name_unmatched'
