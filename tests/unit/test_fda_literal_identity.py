"""Execute the FDA adapter offline, including persistence and its own cache."""

import json
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from sources import data_persistence
from sources import fda_drugs as fda


@pytest.fixture
def isolated_fda(monkeypatch, tmp_path):
    monkeypatch.setattr(fda, "_FDA_CACHE", {})
    monkeypatch.setattr(fda.drug_map, "get_inn_for_brand", lambda _: None)
    monkeypatch.setattr(fda.drug_map, "get_brands_for_inn", lambda _: [])

    def persist(source, name, value):
        path = tmp_path / "fda.json"
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    monkeypatch.setattr(data_persistence, "save_json_data", persist)
    return tmp_path / "fda.json"


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["warfarin sodium", "warfarin potassium", "metformin hydrochloride",
                                 "Drug extended-release", "sitagliptin+metformin", "Janumet",
                                 'name" OR other', "  MiXeD Unknown  "])
async def test_api_query_does_not_strip_salts_forms_or_components(monkeypatch, name):
    response = httpx.Response(200, json={"meta": {"results": {"total": 0}}, "results": []}, request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))
    fetch = AsyncMock(return_value=response)
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    raw = await fda.fetch_fda_label_async(name)
    expected = name.strip().replace("\\", "\\\\").replace('"', '\\"')
    assert fetch.await_args.args[1]["search"] == f'openfda.generic_name:"{expected}"'
    context = raw["_matrix_native_query_context"]
    assert context["requested_name"] == name
    assert context["salt_stripped"] is False
    assert context["state"] == "explicit_zero_results" and context["http_status"] == 200
    assert context["api_returned_identity"] == []


@pytest.mark.asyncio
async def test_returned_potassium_candidate_is_separate_from_sodium_input_and_persisted(monkeypatch, isolated_fda):
    label = {"openfda": {"generic_name": ["WARFARIN POTASSIUM"], "substance_name": ["WARFARIN POTASSIUM"],
                         "application_number": ["NDA000000"], "brand_name": ["SYNTHETIC"]}}
    response = httpx.Response(200, json={"results": [label]}, request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))
    monkeypatch.setattr(fda, "_fetch_with_retry_async", AsyncMock(return_value=response))
    result = await fda.FDADrugsSource()._do_query("warfarin sodium")
    assert result["drug_name"] == "warfarin sodium"
    assert result["native_queries"][0]["search"] == 'openfda.generic_name:"warfarin sodium"'
    assert result["native_queries"][0]["api_returned_identity"][0]["generic_name"] == ["WARFARIN POTASSIUM"]
    assert result["products"][0]["api_identity"]["generic_name"] == ["WARFARIN POTASSIUM"]
    assert result["status"] == "error" and result["identity_status"] == "unconfirmed"
    assert result["products"][0]["identity_status"] == "candidate_only"
    assert result["products"][0]["name_match"]["state"] == "name_field_unmatched"
    assert result["pk_parameters"] == result["generic_name"] == ""
    saved = json.loads(isolated_fda.read_text(encoding="utf-8"))
    assert saved["native_queries"] == result["native_queries"]
    assert saved["products"][0]["api_identity"]["substance_name"] == ["WARFARIN POTASSIUM"]


def test_missing_api_identity_is_not_filled_from_user_name():
    product = fda._parse_single_label({"openfda": {}}, "warfarin sodium")
    assert product["api_identity"]["generic_name"] is None
    assert product["api_identity"]["substance_name"] is None
    assert product["identity_status"] == "candidate_only"


@pytest.mark.asyncio
async def test_unsourced_brand_fallback_is_reviewable_and_never_queried_or_learned(monkeypatch, isolated_fda):
    monkeypatch.setattr(fda.drug_map, "get_brands_for_inn", lambda _: ["Unverified other salt", "Unverified combination"])
    learn = Mock()
    monkeypatch.setattr(fda.drug_map, "learn_from_result", learn)
    response = httpx.Response(200, json={"meta": {"results": {"total": 0}}, "results": []}, request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))
    fetch = AsyncMock(return_value=response)
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    result = await fda.FDADrugsSource()._do_query("warfarin sodium")
    assert result["status"] == "not_found"
    assert result["unexecuted_legacy_brand_candidates"] == ["Unverified other salt", "Unverified combination"]
    assert result["brand_supplement_status"] == "requires_source_backed_mapping"
    assert fetch.await_count == 2
    assert result["native_queries"][1]["search"] == 'openfda.brand_name:"warfarin sodium"'
    learn.assert_not_called()


@pytest.mark.asyncio
async def test_requested_combination_brand_stays_intact_even_if_legacy_inn_is_single_component(monkeypatch, isolated_fda):
    monkeypatch.setattr(fda.drug_map, "get_inn_for_brand", lambda name: "sitagliptin" if name == "Janumet" else None)
    response = httpx.Response(200, json={"results": [{"openfda": {
        "generic_name": ["SITAGLIPTIN AND METFORMIN HYDROCHLORIDE"], "brand_name": ["JANUMET"]}}]},
        request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))
    fetch = AsyncMock(return_value=response)
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    result = await fda.FDADrugsSource()._do_query("Janumet")
    assert fetch.await_args.args[1]["search"] == 'openfda.brand_name:"Janumet"'
    assert result["products"][0]["api_identity"]["generic_name"] == ["SITAGLIPTIN AND METFORMIN HYDROCHLORIDE"]
    assert result["drug_name"] == "Janumet"


@pytest.mark.asyncio
async def test_source_cache_separates_salts_and_exact_original_names(monkeypatch, isolated_fda):
    response = httpx.Response(200, json={"meta": {"results": {"total": 0}}, "results": []}, request=httpx.Request("GET", "https://api.fda.gov/drug/label.json"))
    fetch = AsyncMock(return_value=response)
    monkeypatch.setattr(fda, "_fetch_with_retry_async", fetch)
    source = fda.FDADrugsSource()
    for name in ("warfarin sodium", "warfarin potassium", "Warfarin Sodium", "warfarin sodium"):
        result = await source._do_query(name)
        assert result["drug_name"] == name
        assert result["native_queries"][0]["requested_name"] == name
    assert fetch.await_count == 6 and len(fda._FDA_CACHE) == 3


@pytest.mark.asyncio
async def test_failed_source_query_retains_attempted_full_name_without_claiming_http_response(monkeypatch, isolated_fda):
    monkeypatch.setattr(fda, "_fetch_with_retry_async", AsyncMock(side_effect=httpx.ConnectError("offline fake")))
    result = await fda.FDADrugsSource()._do_query("warfarin potassium")
    assert result["status"] == "error"
    assert result["native_queries"][0]["search"] == 'openfda.generic_name:"warfarin potassium"'
    assert result["native_queries"][0]["state"] == "invocation_failed"
    assert "http_status" not in result["native_queries"][0]
    assert result["identity_status"] == "unconfirmed"
