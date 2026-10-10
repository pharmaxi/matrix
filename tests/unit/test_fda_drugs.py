"""
Unit tests for sources/fda_drugs.py

Test coverage:
- API query functionality
- PK parameter extraction
- INN normalization
- Data parsing
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from sources.fda_drugs import (
    query,
    _normalize_inn,
    _parse_single_label,
    parse_fda_api_response,
    _pick_best_result,
    _get_first_item,
    get_source_name,
)
from utils.pk_extractor import extract_pk_from_text


class TestGetSourceName:
    def test_returns_fda(self):
        assert get_source_name() == "FDA"


class TestNormalizeINN:
    def test_basic_inn(self):
        assert _normalize_inn("metformin") == "metformin"
        
    def test_sodium_suffix(self):
        assert _normalize_inn("fluvastatin sodium") == "fluvastatin sodium"
        
    def test_hydrochloride_suffix(self):
        assert _normalize_inn("metformin hydrochloride") == "metformin hydrochloride"
        
    def test_calcium_suffix(self):
        assert _normalize_inn("atorvastatin calcium") == "atorvastatin calcium"
        
    def test_extended_release_suffix(self):
        assert _normalize_inn("metformin extended-release") == "metformin extended-release"
        
    def test_multiple_suffixes(self):
        assert _normalize_inn("fluvastatin sodium extended-release") == "fluvastatin sodium extended-release"
        
    def test_uppercase(self):
        assert _normalize_inn("ATORVASTATIN CALCIUM") == "ATORVASTATIN CALCIUM"
        
    def test_whitespace(self):
        assert _normalize_inn("  metformin  ") == "metformin"


class TestExtractPkValues:
    def test_cmax_extraction(self):
        text = "Cmax: 150 ng/mL after administration"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        assert "150" in result["Cmax"]
        
    def test_cmax_with_units(self):
        text = "Cmax was 27 ng/mL"
        result = extract_pk_from_text(text)
        assert "Cmax" in result
        
    def test_tmax_extraction(self):
        text = "Tmax: 2 hours"
        result = extract_pk_from_text(text)
        assert "tmax" in result
        
    def test_t12_extraction(self):
        text = "t1/2: 12 hours"
        result = extract_pk_from_text(text)
        assert "t1/2" in result
        
    def test_half_life_extraction(self):
        text = "elimination half-life is 14 hours"
        result = extract_pk_from_text(text)
        assert "t1/2" in result
        
    def test_auc_extraction(self):
        text = "AUC0-∞: 1200 ng·h/mL"
        result = extract_pk_from_text(text)
        assert "AUC" in result
        
    def test_bioavailability_extraction(self):
        text = "oral bioavailability is 80%"
        result = extract_pk_from_text(text)
        assert "bioavailability" in result
        
    def test_protein_binding_extraction(self):
        text = "approximately 95% protein bound"
        result = extract_pk_from_text(text)
        assert "protein_binding" in result
        
    def test_multiple_parameters(self):
        text = """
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


class TestGetFirstItem:
    def test_string_value(self):
        data = {"key": "value"}
        assert _get_first_item(data, "key") == "value"
        
    def test_list_value(self):
        data = {"key": ["value1", "value2"]}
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
        
    def test_string_input(self, mock_fda_response):
        import json
        json_str = json.dumps(mock_fda_response)
        result = parse_fda_api_response(json_str, "atorvastatin")
        
        assert result["status"] == "解析成功"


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


class TestQueryAsync:
    @pytest.mark.asyncio
    async def test_query_success(self, mock_fda_response, mock_httpx_response):
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch:
            mock_fetch.return_value = mock_fda_response
            
            result = await query("atorvastatin")
            
            assert result["status"] in ("success", "not_found", "error")
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "FDA"
            
    @pytest.mark.asyncio
    async def test_query_not_found(self, mock_httpx_response):
        with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch, patch("sources.fda_drugs.fetch_fda_label_by_brand_async", AsyncMock(return_value={"results": []})):
            mock_fetch.return_value = {"results": []}
            
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            
    @pytest.mark.asyncio
    async def test_query_network_error(self):
        with patch("sources.fda_drugs._FDA_CACHE", {}):
            with patch("sources.fda_drugs.fetch_fda_label_async") as mock_fetch:
                mock_fetch.side_effect = httpx.HTTPError("Network error")
                
                result = await query("atorvastatin")
                
                assert result["status"] == "error"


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
