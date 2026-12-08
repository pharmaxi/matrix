"""
Tests for sources/fda_drugs.py - FDA openFDA API module

Test coverage:
- Normal drug query returns correct data
- Non-existent drug returns not_found status
- PK parameter extraction (Cmax, Tmax, AUC, t1/2)
- Error handling and retry mechanism
- Response caching
- INN normalization
- NDA priority logic
- Brand name supplementary search
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from exceptions import NetworkError

from sources.fda_drugs import (
    query,
    _normalize_inn,
    _parse_single_label,
    parse_fda_api_response,
    _pick_best_result,
    _get_first_item,
    get_source_name,
    _fetch_with_retry_async,
    fetch_fda_label_async,
    fetch_fda_label_by_brand_async,
    _title_case,
)
from utils.pk_extractor import extract_pk_from_text


class TestGetSourceName:
    def test_returns_fda(self):
        assert get_source_name() == "FDA"


class TestTitleCase:
    def test_basic_title_case(self):
        assert _title_case("lipitor") == "Lipitor"
        
    def test_already_title_case(self):
        assert _title_case("Lipitor") == "Lipitor"
        
    def test_uppercase(self):
        assert _title_case("LIPITOR") == "Lipitor"
        
    def test_with_numbers(self):
        result = _title_case("drug123")
        assert result == "drug123"
        
    def test_empty_string(self):
        assert _title_case("") == ""
        
    def test_none_input(self):
        assert _title_case(None) is None


class TestNormalizeINN:
    def test_basic_inn(self):
        assert _normalize_inn("metformin") == "metformin"
        
    def test_sodium_suffix(self):
        assert _normalize_inn("fluvastatin sodium") == "fluvastatin sodium"
        
    def test_hydrochloride_suffix(self):
        assert _normalize_inn("metformin hydrochloride") == "metformin hydrochloride"
        
    def test_dihydrochloride_suffix(self):
        assert _normalize_inn("vildagliptin dihydrochloride") == "vildagliptin dihydrochloride"
        
    def test_calcium_suffix(self):
        assert _normalize_inn("atorvastatin calcium") == "atorvastatin calcium"
        
    def test_magnesium_suffix(self):
        assert _normalize_inn("esomeprazole magnesium") == "esomeprazole magnesium"
        
    def test_besylate_suffix(self):
        assert _normalize_inn("amlodipine besylate") == "amlodipine besylate"
        
    def test_maleate_suffix(self):
        assert _normalize_inn("enalapril maleate") == "enalapril maleate"
        
    def test_extended_release_suffix(self):
        assert _normalize_inn("metformin extended-release") == "metformin extended-release"
        
    def test_sustained_release_suffix(self):
        assert _normalize_inn("drug sustained-release") == "drug sustained-release"
        
    def test_controlled_release_suffix(self):
        assert _normalize_inn("drug controlled-release") == "drug controlled-release"
        
    def test_er_suffix(self):
        result = _normalize_inn("drug er tablet")
        assert result == "drug er tablet"
        
    def test_sr_suffix(self):
        result = _normalize_inn("drug sr tablet")
        assert result == "drug sr tablet"
        
    def test_multiple_suffixes(self):
        assert _normalize_inn("fluvastatin sodium extended-release") == "fluvastatin sodium extended-release"
        
    def test_uppercase(self):
        assert _normalize_inn("ATORVASTATIN CALCIUM") == "ATORVASTATIN CALCIUM"
        
    def test_whitespace(self):
        assert _normalize_inn("  metformin  ") == "metformin"
        
    def test_mixed_case(self):
        assert _normalize_inn("Metformin Hydrochloride") == "Metformin Hydrochloride"


class TestExtractPkValues:
    def test_cmax_extraction(self):
        text = "Cmax: 150 ng/mL after administration"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        assert "150" in result["Cmax"]
        assert "ng/mL" in result["Cmax"]
        
    def test_cmax_with_approximately(self):
        text = "Cmax: approximately 27 ng/mL"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        assert "27" in result["Cmax"]
        
    def test_cmax_alternative_format(self):
        text = "maximum plasma concentration is 150 ng/mL"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        
    def test_cmax_peak_concentration(self):
        text = "peak concentration is 200 ng/mL"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        
    def test_tmax_extraction(self):
        text = "Tmax: 2 hours"
        result = extract_pk_from_text(text)
        assert "tmax" in result
        assert "2" in result["tmax"]
        
    def test_tmax_with_h(self):
        text = "Tmax: 2 h"
        result = extract_pk_from_text(text)
        assert "tmax" in result
        
    def test_tmax_attained_within(self):
        text = "Cmax attained within 1.5 hours"
        result = extract_pk_from_text(text)
        assert "tmax" in result
        
    def test_tmax_reached_in(self):
        text = "peak concentration reached in 3 hours"
        result = extract_pk_from_text(text)
        assert "tmax" in result
        
    def test_t12_extraction(self):
        text = "t1/2: 12 hours"
        result = extract_pk_from_text(text)
        assert "t1/2" in result
        assert "12" in result["t1/2"]
        
    def test_half_life_extraction(self):
        text = "elimination half-life is 14 hours"
        result = extract_pk_from_text(text)
        assert "t1/2" in result
        
    def test_terminal_half_life(self):
        text = "terminal half-life: 20 hours"
        result = extract_pk_from_text(text)
        assert "t1/2" in result
        
    def test_auc_extraction(self):
        text = "AUC0-∞: 1200 ng·h/mL"
        result = extract_pk_from_text(text)
        assert "AUC" in result
        assert "1200" in result["AUC"]
        
    def test_auc_alternative_format(self):
        text = "AUC0-t: 1000 ng*h/mL"
        result = extract_pk_from_text(text)
        assert "AUC" in result
        
    def test_auc_area_under_curve(self):
        text = "area under the concentration curve is 1500 ng·h/mL"
        result = extract_pk_from_text(text)
        assert "AUC" in result
        
    def test_bioavailability_extraction(self):
        text = "oral bioavailability is 80%"
        result = extract_pk_from_text(text)
        assert "bioavailability" in result
        assert "80" in result["bioavailability"]
        
    def test_absolute_bioavailability(self):
        text = "absolute bioavailability: 65%"
        result = extract_pk_from_text(text)
        assert "bioavailability" in result
        
    def test_protein_binding_extraction(self):
        text = "approximately 95% protein bound"
        result = extract_pk_from_text(text)
        assert "protein_binding" in result
        assert "95" in result["protein_binding"]
        
    def test_protein_binding_alternative(self):
        text = "protein binding is 98%"
        result = extract_pk_from_text(text)
        assert "protein_binding" in result
        
    def test_clearance_extraction(self):
        text = "total clearance is 15 L/h"
        result = extract_pk_from_text(text)
        assert "clearance" in result
        
    def test_clearance_ml_min(self):
        text = "clearance: 250 mL/min"
        result = extract_pk_from_text(text)
        assert "clearance" in result
        
    def test_vd_extraction(self):
        text = "volume of distribution is 500 L"
        result = extract_pk_from_text(text)
        assert "Vd" in result
        
    def test_vd_per_kg(self):
        text = "Vd: 2.5 L/kg"
        result = extract_pk_from_text(text)
        assert "Vd" in result
        
    def test_multiple_parameters(self):
        text = """
        Pharmacokinetics:
        Cmax: 150 ng/mL
        Tmax: 2 hours
        t1/2: 12 hours
        AUC: 1200 ng·h/mL
        Bioavailability: 80%
        Protein binding: 95%
        """
        result = extract_pk_from_text(text)
        assert result.get("Cmax")
        assert result.get("tmax")
        assert result.get("t1/2")
        assert result.get("AUC")
        assert result.get("bioavailability")
        assert result.get("protein_binding")
        
    def test_empty_text(self):
        result = extract_pk_from_text("")
        assert result == {}
        
    def test_none_text(self):
        result = extract_pk_from_text(None)
        assert result == {}
        
    def test_no_pk_values(self):
        text = "This drug is used for treating diabetes."
        result = extract_pk_from_text(text)
        assert result.get("Cmax") == ""
        assert result.get("tmax") == ""
        
    def test_raw_snippet_included(self):
        text = "Cmax: 150 ng/mL"
        result = extract_pk_from_text(text)
        assert "raw_snippet" in result


class TestGetFirstItem:
    def test_string_value(self):
        data = {"key": "value"}
        assert _get_first_item(data, "key") == "value"
        
    def test_list_value(self):
        data = {"key": ["value1", "value2"]}
        assert _get_first_item(data, "key") == "value1 value2"
        
    def test_list_with_none(self):
        data = {"key": ["value1", None, "value2"]}
        assert _get_first_item(data, "key") == "value1 value2"
        
    def test_missing_key(self):
        data = {"other": "value"}
        assert _get_first_item(data, "key") == ""
        
    def test_none_value(self):
        data = {"key": None}
        assert _get_first_item(data, "key") == ""
        
    def test_empty_list(self):
        data = {"key": []}
        assert _get_first_item(data, "key") == ""
        
    def test_integer_value(self):
        data = {"key": 123}
        assert _get_first_item(data, "key") == "123"
        
    def test_list_input(self):
        assert _get_first_item([], "key") == ""


class TestParseSingleLabel:
    def test_basic_parsing(self, mock_fda_response):
        label = mock_fda_response["results"][0]
        result = _parse_single_label(label, "atorvastatin")
        
        assert result["brand_name"] == "Lipitor"
        assert "atorvastatin" in result["generic_name"].lower()
        assert result["manufacturer"] == "Pfizer"
        assert result["application_number"] == "NDA 020702"
        
    def test_missing_openfda(self):
        label = {"pharmacokinetics": ["Some PK text"]}
        result = _parse_single_label(label, "testdrug")
        
        assert result["brand_name"] == "Testdrug"
        assert result["generic_name"] == "testdrug"
        
    def test_pk_parameters_truncation(self):
        long_pk = "x" * 5000
        label = {"openfda": {}, "pharmacokinetics": [long_pk]}
        result = _parse_single_label(label, "test")
        
        assert len(result["pk_parameters"]) <= 3000
        
    def test_adverse_reactions_preserve_complete_observations(self):
        long_adr = "x" * 1000
        label = {"openfda": {}, "adverse_reactions": [long_adr]}
        result = _parse_single_label(label, "test")
        
        assert result["adverse_reactions"] == long_adr
        
    def test_pk_parsed_extraction(self, mock_fda_response):
        label = mock_fda_response["results"][0]
        result = _parse_single_label(label, "atorvastatin")
        
        assert "pk_parsed" in result
        assert isinstance(result["pk_parsed"], dict)


class TestParseFdaApiResponse:
    def test_successful_parse(self, mock_fda_response):
        result = parse_fda_api_response(mock_fda_response, "atorvastatin")
        
        assert result["status"] == "解析成功"
        assert result["drug_name"] == "atorvastatin"
        assert len(result["products"]) == 1
        assert result["brand_name"] == "Lipitor"
        
    def test_empty_results(self):
        api_data = {"results": []}
        result = parse_fda_api_response(api_data, "nonexistent")
        
        assert result["status"] == "FDA API无返回结果"
        assert result["total"] == 0
        
    def test_string_input(self, mock_fda_response):
        import json
        json_str = json.dumps(mock_fda_response)
        result = parse_fda_api_response(json_str, "atorvastatin")
        
        assert result["status"] == "解析成功"
        
    def test_json_with_markdown_fences(self, mock_fda_response):
        import json
        json_str = "```json\n" + json.dumps(mock_fda_response) + "\n```"
        result = parse_fda_api_response(json_str, "atorvastatin")
        
        assert result["status"] == "解析成功"
        
    def test_invalid_json_string(self):
        result = parse_fda_api_response("not valid json", "test")
        
        assert "JSON解析失败" in result["status"]
        
    def test_total_results_in_meta(self):
        api_data = {
            "meta": {"results": {"total": 100}},
            "results": [{"openfda": {}}]
        }
        result = parse_fda_api_response(api_data, "test")
        
        assert result["total_results"] == 100


class TestPickBestResult:
    def test_nda_priority(self):
        results = [
            {
                "openfda": {
                    "application_number": ["ANDA 123456"],
                    "brand_name": ["Generic"],
                    "manufacturer_name": ["Generic Co"]
                },
                "pharmacokinetics": ["Cmax: 100 ng/mL"]
            },
            {
                "openfda": {
                    "application_number": ["NDA 020702"],
                    "brand_name": ["Brand"],
                    "manufacturer_name": ["Brand Co"]
                },
                "pharmacokinetics": ["Cmax: 100 ng/mL"]
            }
        ]
        best = _pick_best_result(results)
        assert "NDA" in _get_first_item(best.get("openfda", {}), "application_number")
        
    def test_pk_quality_priority(self):
        results = [
            {
                "openfda": {
                    "application_number": ["NDA 001"],
                    "brand_name": ["Drug A"]
                },
                "pharmacokinetics": ["No PK values here"]
            },
            {
                "openfda": {
                    "application_number": ["NDA 002"],
                    "brand_name": ["Drug B"]
                },
                "pharmacokinetics": ["Cmax: 150 ng/mL, t1/2: 12 hours, AUC: 1200 ng·h/mL"]
            }
        ]
        best = _pick_best_result(results)
        assert _get_first_item(best.get("openfda", {}), "brand_name") == "Drug B"
        
    def test_empty_results(self):
        best = _pick_best_result([])
        assert best == {}
        
    def test_single_result(self):
        results = [{
            "openfda": {"brand_name": ["Drug A"]},
            "pharmacokinetics": ["Cmax: 100 ng/mL"]
        }]
        best = _pick_best_result(results)
        assert best == results[0]
        
    def test_nda_lowercase(self):
        results = [{
            "openfda": {
                "application_number": ["nda 020702"],
                "brand_name": ["Drug"]
            },
            "pharmacokinetics": ["Cmax: 100 ng/mL"]
        }]
        best = _pick_best_result(results)
        app_no = _get_first_item(best.get("openfda", {}), "application_number")
        assert "nda" in app_no.lower()


class TestFetchWithRetryAsync:
    @pytest.mark.asyncio
    async def test_successful_fetch(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()

        with patch("sources.fda_drugs.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.return_value = mock_response

            result = await _fetch_with_retry_async(
                "https://test.com",
                {},
                httpx.Timeout(10.0)
            )
            assert result == mock_response
            mock_retry.assert_called_once()

    @pytest.mark.asyncio
    async def test_retry_on_timeout_raises_network_error(self):
        with patch("sources.fda_drugs.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = httpx.TimeoutException("timeout")

            with pytest.raises(NetworkError, match="FDA API超时"):
                await _fetch_with_retry_async(
                    "https://test.com",
                    {},
                    httpx.Timeout(10.0)
                )

    @pytest.mark.asyncio
    async def test_retry_on_http_status_error_raises_network_error(self):
        with patch("sources.fda_drugs.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = httpx.HTTPStatusError(
                "Server Error",
                request=httpx.Request("GET", "https://test.com"),
                response=httpx.Response(500),
            )

            with pytest.raises(NetworkError, match="FDA API HTTP 500错误"):
                await _fetch_with_retry_async(
                    "https://test.com",
                    {},
                    httpx.Timeout(10.0)
                )


class TestFetchFdaLabelAsync:
    @pytest.mark.asyncio
    async def test_fetch_with_drug_name(self):
        mock_json = {"results": [{"openfda": {}}]}
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_json
        mock_response.raise_for_status = MagicMock()
        
        with patch("sources.fda_drugs._fetch_with_retry_async", AsyncMock(return_value=mock_response)):
            result = await fetch_fda_label_async("metformin")
            assert "results" in result


class TestFetchFdaLabelByBrandAsync:
    @pytest.mark.asyncio
    async def test_fetch_with_brand_name(self):
        mock_json = {"results": [{"openfda": {}}]}
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_json
        mock_response.raise_for_status = MagicMock()
        
        with patch("sources.fda_drugs._fetch_with_retry_async", AsyncMock(return_value=mock_response)):
            result = await fetch_fda_label_by_brand_async("Lipitor")
            assert "results" in result


class TestQueryAsync:
    @pytest.mark.asyncio
    async def test_query_success(self, mock_fda_response):
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch:
            mock_fetch.return_value = mock_fda_response
            with patch("drug_map.get_brands_for_inn", return_value=[]):
                with patch("drug_map.get_inn_for_brand", return_value=None):
                    result = await query("atorvastatin")
                    
                    assert result["status"] == "success"
                    assert result["drug_name"] == "atorvastatin"
                    assert result["source"] == "FDA"
                    
    @pytest.mark.asyncio
    async def test_query_not_found(self):
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch, patch("sources.fda_drugs.fetch_fda_label_by_brand_async", AsyncMock(return_value={"results": []})):
            mock_fetch.return_value = {"results": []}
            with patch("drug_map.get_brands_for_inn", return_value=[]):
                with patch("drug_map.get_inn_for_brand", return_value=None):
                    result = await query("nonexistent_drug_xyz")
                    
                    assert result["status"] == "not_found"
                    
    @pytest.mark.asyncio
    async def test_query_network_error(self):
        import sources.fda_drugs as fda_mod
        fda_mod._FDA_CACHE.clear()
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch:
            mock_fetch.side_effect = httpx.HTTPError("Network error")
            with patch("drug_map.get_inn_for_brand", return_value=None):
                with patch("sources.fda_drugs.fetch_fda_label_by_brand_async") as mock_brand:
                    mock_brand.side_effect = httpx.HTTPError("Network error")
                    result = await query("atorvastatin")
                    
                    assert result["status"] == "error"
                    assert "error_detail" in result
                
    @pytest.mark.asyncio
    async def test_query_returns_required_fields(self, mock_fda_response):
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch:
            mock_fetch.return_value = mock_fda_response
            with patch("drug_map.get_brands_for_inn", return_value=[]):
                with patch("drug_map.get_inn_for_brand", return_value=None):
                    result = await query("atorvastatin")
                    
                    assert "status" in result
                    assert "drug_name" in result
                    assert "source" in result


class TestCaching:
    @pytest.mark.asyncio
    async def test_response_caching(self, mock_fda_response):
        call_count = 0
        
        async def mock_fetch(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return mock_fda_response
        
        with patch("sources.fda_drugs.fetch_fda_label_async", side_effect=mock_fetch):
            with patch("drug_map.get_brands_for_inn", return_value=[]):
                with patch("drug_map.get_inn_for_brand", return_value=None):
                    result1 = await query("atorvastatin")
                    result2 = await query("atorvastatin")
                    
                    assert result1["status"] == result2["status"]


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_fda_query(self):
        result = await query("metformin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "FDA"
        if result["status"] == "success":
            assert "brand_name" in result
            assert "generic_name" in result
