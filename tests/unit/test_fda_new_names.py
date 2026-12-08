"""New, unlisted names use actual adapter contracts without a live HTTP call."""
import hashlib
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from sources import fda_drugs as fda
from sources import data_persistence


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(fda, "_FDA_CACHE", {})
    monkeypatch.setattr(fda.drug_map, "get_inn_for_brand", lambda _: None)
    monkeypatch.setattr(fda.drug_map, "get_brands_for_inn", lambda _: [])
    def persist(source, name, value):
        target = tmp_path / "source.json"
        target.write_text(json.dumps(value), encoding="utf-8")
        return target
    monkeypatch.setattr(data_persistence, "save_json_data", persist)


def response(payload, status=200):
    return httpx.Response(status, json=payload, request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))


def label(generic="SYNTHETIC NOVEL", brand="SYNTHETIC BRAND", pk="full original PK", interactions=""):
    return {"openfda": {"generic_name": [generic], "brand_name": [brand], "application_number": ["NDA000000"]},
            "pharmacokinetics": [pk], "drug_interactions": [interactions], "active_ingredient": [generic]}


@pytest.mark.asyncio
async def test_unlisted_brand_uses_same_literal_brand_field_after_zero(monkeypatch):
    hit = label()
    hit["pharmacokinetics"] = ["A" * 4500, "SECOND ORIGINAL PARAGRAPH"]
    hit["adverse_reactions"] = ["B" * 1000, "NEGATIVE FINDING RETAINED"]
    fetch = AsyncMock(side_effect=[response({"error": {"code": "NOT_FOUND", "message": "No matches found!"}},404),
                                    response({"meta": {"results": {"total": 1}}, "results": [hit]})])
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    result = await fda.FDADrugsSource()._do_query("SYNTHETIC BRAND")
    assert result["status"] == "success" and result["identity_status"] == "candidate_only"
    assert [call.args[1]["search"] for call in fetch.await_args_list] == [
        'openfda.generic_name:"SYNTHETIC BRAND"', 'openfda.brand_name:"SYNTHETIC BRAND"']
    assert result["native_queries"][0]["state"] == "explicit_zero_results"
    assert result["raw_api_responses"][1]["response"]["results"][0] == hit
    assert "SECOND ORIGINAL PARAGRAPH" in result["raw_api_responses"][1]["response"]["results"][0]["pharmacokinetics"][1]
    assert result["coverage"]["scope"] == "specified_openfda_label_name_field_query"
    assert result["coverage"]["total_hits"] == result["coverage"]["retrieved"] == 1
    assert result["coverage"]["all_us_products_verified"] is False


@pytest.mark.asyncio
async def test_explicit_api_negative_is_not_retried_and_body_hash_matches(monkeypatch):
    negative = response({"error": {"code": "NOT_FOUND", "message": "No matches found!"}}, 404)
    client = type("Client", (), {"get": AsyncMock(return_value=negative)})()
    monkeypatch.setattr(fda, "HTTP_POOL_AVAILABLE", True)
    monkeypatch.setattr(fda, "get_http_client", AsyncMock(return_value=client))
    raw = await fda.fetch_fda_label_async("SYNTHETIC MISSING")
    assert client.get.await_count == 1
    context = raw["_matrix_native_query_context"]
    assert context["state"] == "explicit_zero_results" and context["http_status"] == 404
    assert context["total_hits"] == 0 and context["response_sha256"] == hashlib.sha256(negative.content).hexdigest()


@pytest.mark.parametrize("payload,status", [("blocked",404), ({"error":{"code":"NOT_FOUND","message":"unknown route"}},404),
                                                  ({"error":{"code":"NOT_FOUND","message":"No matches found!"}},403)])
def test_only_exact_official_json_negative_can_establish_zero(payload,status):
    assert fda._is_explicit_no_matches(response(payload,status)) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [httpx.ConnectError("TLS offline"), httpx.ReadTimeout("timed out"),
                                  httpx.HTTPStatusError("blocked",request=httpx.Request("GET","https://api.fda.gov/drug/label.json"),response=response("blocked",404))])
async def test_access_failure_is_error_without_brand_supplement(monkeypatch,error):
    fetch=AsyncMock(side_effect=error)
    monkeypatch.setattr(fda,"_fetch_with_retry_async",fetch)
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="error" and fetch.await_count==1
    assert result["identity_status"]=="unconfirmed"


@pytest.mark.asyncio
async def test_all_specified_name_fields_zero_does_not_mean_unapproved(monkeypatch):
    negative=response({"error":{"code":"NOT_FOUND","message":"No matches found!"}},404)
    fetch=AsyncMock(return_value=negative)
    monkeypatch.setattr(fda,"_fetch_with_retry_async",fetch)
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC MISSING")
    assert result["status"]=="not_found" and fetch.await_count==2
    assert result["coverage"]["total_hits"]==0
    assert "不表示FDA未批准" in result["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [
    {"results": []},
    {"meta": {"results": {"total": 7}}, "results": []},
    {"meta": {"results": {"total": 0}}, "results": [label()]},
    {"meta": {"results": {"total": 1}}, "results": [label(), label()]},
    {"meta": {"results": {"total": False}}, "results": []},
    {"meta": [], "results": []},
])
async def test_unverified_or_contradictory_count_is_error_keeps_original_and_never_zero_supplements(monkeypatch, payload):
    obtained = response(payload)
    fetch = AsyncMock(return_value=obtained)
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    result = await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"] == "error" and fetch.await_count == 1
    assert result["native_queries"][0]["state"] == "response_unverified"
    assert result["native_queries"][0]["response_sha256"] == hashlib.sha256(obtained.content).hexdigest()
    assert result["raw_api_responses"][0]["response"] == payload
    assert result["raw_api_responses"][0]["original_response_text"] == obtained.text
    assert result["identity_status"] == "unconfirmed"


@pytest.mark.asyncio
async def test_positive_record_without_count_stays_partial_unknown(monkeypatch):
    monkeypatch.setattr(fda, "_fetch_with_retry_async", AsyncMock(return_value=response({"results": [label()]})))
    result = await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"] == "success" and result["coverage"]["state"] == "partial"
    assert result["coverage"]["total_hits"] is None and result["coverage"]["search_complete"] is False


@pytest.mark.asyncio
async def test_consistent_explicit_zero_count_can_supplement_same_literal(monkeypatch):
    fetch = AsyncMock(return_value=response({"meta": {"results": {"total": 0}}, "results": []}))
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    result = await fda.FDADrugsSource()._do_query("SYNTHETIC MISSING")
    assert result["status"] == "not_found" and fetch.await_count == 2
    assert all(item["state"] == "explicit_zero_results" for item in result["native_queries"])


@pytest.mark.asyncio
async def test_interaction_body_mention_cannot_become_target_pk(monkeypatch):
    wrong=label("SYNTHETIC OTHER", "OTHER BRAND", "OTHER PK 999", "SYNTHETIC NOVEL interaction")
    monkeypatch.setattr(fda,"_fetch_with_retry_async",AsyncMock(return_value=response({"results":[wrong]})))
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="error" and result["identity_status"]=="unconfirmed"
    assert result["products"][0]["name_match"]["state"]=="name_field_unmatched"
    assert result["pk_parameters"]==result["drug_interactions"]==""
    assert result["raw_api_responses"][0]["response"]["results"]==[wrong]


@pytest.mark.asyncio
async def test_partial_label_set_is_not_called_complete(monkeypatch):
    monkeypatch.setattr(fda,"_fetch_with_retry_async",AsyncMock(return_value=response({"meta":{"results":{"total":20}},"results":[label()]})))
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="success"
    assert result["coverage"]["state"]=="partial" and result["coverage"]["search_complete"] is False
    assert result["coverage"]["truncated"] is True and result["coverage"]["retrieved"]==1


@pytest.mark.asyncio
async def test_suggestion_for_unlisted_brand_is_bounded_and_candidate(monkeypatch):
    fetch=AsyncMock(side_effect=[response({"meta":{"results":{"total":0}},"results":[]}),response({"results":[label()]})])
    monkeypatch.setattr(fda,"_fetch_with_retry_async",fetch)
    rows=await fda.search_drug_by_name("SYNTHETIC BRAND",limit=2)
    assert rows[0]["name"]=="SYNTHETIC NOVEL" and rows[0]["identity_match_status"]=="candidate"
    assert fetch.await_count==2 and all(call.args[1]["limit"]==2 for call in fetch.await_args_list)
    assert len(rows[0]["native_queries"])==2


@pytest.mark.asyncio
async def test_suggestion_rejects_wrong_name_with_interaction_mention(monkeypatch):
    wrong=label("SYNTHETIC OTHER", "OTHER BRAND", interactions="SYNTHETIC NOVEL interaction")
    monkeypatch.setattr(fda,"_fetch_with_retry_async",AsyncMock(return_value=response({"results":[wrong]})))
    with pytest.raises(RuntimeError, match="target identity is unresolved"):
        await fda.search_drug_by_name("SYNTHETIC NOVEL")


@pytest.mark.asyncio
async def test_exact_single_name_precedes_component_in_combination_without_rewriting_identity(monkeypatch):
    single=label(pk="Single original PK")
    combo=label("SYNTHETIC NOVEL AND SECOND INGREDIENT", pk="half-life Cmax AUC0 ng/mL combination original")
    monkeypatch.setattr(fda,"_fetch_with_retry_async",AsyncMock(return_value=response({"meta":{"results":{"total":2}},"results":[combo,single]})))
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["pk_parameters"]=="Single original PK" and result["generic_name"]=="SYNTHETIC NOVEL"
    assert result["products"][0]["name_match"]["name_relation"]=="containing_name"
    assert result["products"][1]["name_match"]["name_relation"]=="exact_name"
    assert result["products"][0]["api_identity"]["generic_name"]==["SYNTHETIC NOVEL AND SECOND INGREDIENT"]
    assert result["coverage"]["exact_name_field_records"]==1


@pytest.mark.asyncio
@pytest.mark.parametrize("raw",[{}, {"error":{"message":"unexpected"}}, {"results":"not a list"}, {"results":[None]}])
async def test_success_http_malformed_payload_is_not_negative(monkeypatch,raw):
    fetch=AsyncMock(return_value=response(raw))
    monkeypatch.setattr(fda,"_fetch_with_retry_async",fetch)
    result=await fda.FDADrugsSource()._do_query("SYNTHETIC NOVEL")
    assert result["status"]=="error" and fetch.await_count==1
