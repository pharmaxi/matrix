"""
Unit tests for sources/ema.py

Test coverage:
- EMA JSON API query
- Drug name matching
- INN normalization
- Record conversion
- Error handling
- PK parameter extraction
- Cache management
- PDF parsing (mocked)
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock, mock_open
import httpx
import json
from pathlib import Path
import time

from sources.ema import (
    query,
    _normalize_inn,
    _match_records,
    _record_to_product,
    _get_ema_db,
    _fetch_ema_json,
    get_source_name,
    _load_cache,
    _save_cache,
    _extract_pk_section,
    _parse_llm_pk_response,
)
from utils.pk_extractor import extract_pk_from_text


class TestGetSourceName:
    def test_returns_ema(self):
        assert get_source_name() == "EMA"


class TestNormalizeInn:
    def test_basic_inn(self):
        assert _normalize_inn("metformin") == "metformin"
        
    def test_sodium_suffix(self):
        assert _normalize_inn("fluvastatin sodium") == "fluvastatin"
        
    def test_hydrochloride_suffix(self):
        assert _normalize_inn("metformin hydrochloride") == "metformin"
        
    def test_calcium_suffix(self):
        assert _normalize_inn("atorvastatin calcium") == "atorvastatin"
        
    def test_besylate_suffix(self):
        assert _normalize_inn("amlodipine besylate") == "amlodipine"
        
    def test_extended_release(self):
        assert _normalize_inn("metformin extended-release") == "metformin"
        
    def test_with_dosage_spec(self):
        result = _normalize_inn("metformin 500mg")
        assert "metformin" in result
        
    def test_uppercase(self):
        assert _normalize_inn("ATORVASTATIN") == "atorvastatin"
        
    def test_whitespace(self):
        assert _normalize_inn("  metformin  ") == "metformin"
        
    def test_complex_name(self):
        result = _normalize_inn("dapagliflozin propanediol monohydrate")
        assert "dapagliflozin" in result


class TestMatchRecords:
    @pytest.fixture
    def sample_records(self):
        return [
            {
                "name_of_medicine": "Lipitor",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/000086",
                "medicine_status": "Authorised",
                "inn": "atorvastatin"
            },
            {
                "name_of_medicine": "Atorvastatin Generic",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/001234",
                "medicine_status": "Authorised",
                "inn": "atorvastatin"
            },
            {
                "name_of_medicine": "Metformin",
                "active_substance": "metformin hydrochloride",
                "ema_product_number": "EMEA/H/C/002345",
                "medicine_status": "Authorised",
                "inn": "metformin"
            }
        ]
        
    def test_exact_match(self, sample_records):
        matches = _match_records(sample_records, "atorvastatin")
        assert len(matches) >= 1
        assert all("atorvastatin" in r.get("active_substance", "").lower() for r in matches)
        
    def test_no_match(self, sample_records):
        matches = _match_records(sample_records, "nonexistent_drug")
        assert len(matches) == 0
        
    def test_partial_match(self, sample_records):
        matches = _match_records(sample_records, "lipitor")
        assert len(matches) >= 1
        
    def test_inn_match(self, sample_records):
        matches = _match_records(sample_records, "metformin")
        assert len(matches) >= 1


class TestRecordToProduct:
    def test_conversion(self):
        record = {
            "name_of_medicine": "Lipitor",
            "active_substance": "atorvastatin",
            "ema_product_number": "EMEA/H/C/000086",
            "medicine_status": "Authorised",
            "therapeutic_area_mesh": "Hypercholesterolemia",
            "atc_code_human": "C10AA05",
            "therapeutic_indication": "Treatment of hypercholesterolemia",
            "marketing_authorisation_developer_applicant_holder": "Pfizer",
            "european_commission_decision_date": "27/06/1997",
            "generic": "No",
            "orphan_medicine": "No",
            "biosimilar": "No"
        }
        
        product = _record_to_product(record)
        
        assert product["product_name"] == "Lipitor"
        assert product["active_substance"] == "atorvastatin"
        assert product["ema_product_number"] == "EMEA/H/C/000086"
        assert product["medicine_status"] == "Authorised"
        assert product["holder"] == "Pfizer"
        assert product["is_generic"] == False
        assert product["is_orphan"] == False
        assert "epar_url" in product
        assert "smpc_url" in product
        
    def test_generic_product(self):
        record = {
            "name_of_medicine": "Atorvastatin Generic",
            "active_substance": "atorvastatin",
            "ema_product_number": "EMEA/H/C/001234",
            "medicine_status": "Authorised",
            "generic": "Yes",
            "orphan_medicine": "No",
            "biosimilar": "No"
        }
        
        product = _record_to_product(record)
        assert product["is_generic"] == True
        
    def test_orphan_product(self):
        record = {
            "name_of_medicine": "Orphan Drug",
            "active_substance": "rare_disease_drug",
            "ema_product_number": "EMEA/H/C/009999",
            "medicine_status": "Authorised",
            "generic": "No",
            "orphan_medicine": "Yes",
            "biosimilar": "No"
        }
        
        product = _record_to_product(record)
        assert product["is_orphan"] == True


class TestQueryAsync:
    @pytest.mark.asyncio
    async def test_query_success(self, mock_ema_response):
        with patch("sources.ema._get_ema_db") as mock_db:
            mock_db.return_value = mock_ema_response
            
            result = await query("atorvastatin", use_mcp=False)
            
            assert result["status"] in ("success", "not_found")
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "EMA"
            
    @pytest.mark.asyncio
    async def test_query_not_found(self, mock_ema_response):
        with patch("sources.ema._get_ema_db") as mock_db:
            mock_db.return_value = mock_ema_response
            
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            assert result["total_count"] == 0
            
    @pytest.mark.asyncio
    async def test_query_timeout(self):
        with patch("sources.ema._get_ema_db") as mock_db:
            mock_db.side_effect = httpx.TimeoutException("Timeout")
            
            result = await query("atorvastatin")
            
            assert result["status"] == "error"
            assert result["failure_reason"] in ("network_timeout", "ema_api_timeout")
            
    @pytest.mark.asyncio
    async def test_query_http_error(self):
        with patch("sources.ema._get_ema_db") as mock_db:
            mock_response = MagicMock()
            mock_response.status_code = 403
            mock_db.side_effect = httpx.HTTPStatusError(
                "403", request=MagicMock(), response=mock_response
            )
            
            result = await query("atorvastatin")
            
            assert result["status"] == "error"
            assert "403" in result["failure_reason"]
            
    @pytest.mark.asyncio
    async def test_query_empty_database(self):
        with patch("sources.ema._get_ema_db") as mock_db:
            mock_db.return_value = {"data": []}
            
            result = await query("atorvastatin")
            
            assert result["status"] == "error"
            assert result["failure_reason"] == "ema_db_empty"


class TestFetchEmaJson:
    @pytest.mark.asyncio
    async def test_fetch_success(self):
        with patch("sources.ema._fetch_ema_json", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = {"data": [{"medicineName": "Test"}]}
            result = await _fetch_ema_json()
            assert "data" in result
            
    @pytest.mark.asyncio
    async def test_fetch_timeout(self):
        with patch("sources.ema.HTTP_POOL_AVAILABLE", False):
            with patch("httpx.AsyncClient") as mock_client:
                mock_client.return_value.__aenter__.return_value.stream = MagicMock(
                    side_effect=httpx.TimeoutException("Timeout")
                )
                with pytest.raises(httpx.TimeoutException):
                    await _fetch_ema_json()


class TestCacheManagement:
    def test_load_cache_not_exists(self, tmp_path):
        with patch("sources.ema._CACHE_FILE", tmp_path / "nonexistent.json"):
            result = _load_cache()
            assert result is None
            
    def test_load_cache_expired(self, tmp_path):
        cache_file = tmp_path / "expired_cache.json"
        old_time = time.time() - (13 * 3600)
        cache_data = {"cached_at": old_time, "data": {"test": "value"}}
        cache_file.write_text(json.dumps(cache_data))
        
        with patch("sources.ema._CACHE_FILE", cache_file):
            result = _load_cache()
            assert result is None
            
    def test_load_cache_valid(self, tmp_path):
        cache_file = tmp_path / "valid_cache.json"
        cache_data = {"cached_at": time.time(), "data": {"test": "value"}}
        cache_file.write_text(json.dumps(cache_data))
        
        with patch("sources.ema._CACHE_FILE", cache_file):
            result = _load_cache()
            assert result == {"test": "value"}
            
    def test_load_cache_corrupted(self, tmp_path):
        cache_file = tmp_path / "corrupted_cache.json"
        cache_file.write_text("not valid json")
        
        with patch("sources.ema._CACHE_FILE", cache_file):
            result = _load_cache()
            assert result is None
            
    def test_save_cache(self, tmp_path):
        cache_file = tmp_path / "new_cache.json"
        test_data = {"meta": {}, "data": [{"test": "value"}]}
        
        with patch("sources.ema._CACHE_FILE", cache_file):
            _save_cache(test_data)
            
        assert cache_file.exists()
        saved = json.loads(cache_file.read_text())
        assert "cached_at" in saved
        assert saved["data"] == test_data


class TestPkExtraction:
    def test_extract_cmax(self):
        text = "Cmax: 150 ng/mL after oral administration"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "150" in result.get("Cmax", "")
        assert "ng/mL" in result.get("Cmax", "")
        
    def test_extract_tmax(self):
        text = "Tmax: 2 hours after oral administration"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "2" in result.get("tmax", "")
        assert "h" in result.get("tmax", "")
        
    def test_extract_half_life(self):
        text = "The elimination half-life (t1/2) is 14 hours"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "14" in result.get("t1/2", "")
        
    def test_extract_auc(self):
        text = "AUC0-∞ was 1200 ng·h/mL"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "1200" in result.get("AUC", "")
        
    def test_extract_bioavailability(self):
        text = "Oral bioavailability is approximately 80%"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "80" in result.get("bioavailability", "")
        
    def test_extract_protein_binding(self):
        text = "Plasma protein binding is 98%"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "98" in result.get("protein_binding", "")
        
    def test_extract_clearance(self):
        text = "Total clearance is 25 L/h"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "25" in result.get("clearance", "")
        
    def test_extract_vd(self):
        text = "Volume of distribution is approximately 500 L"
        result = extract_pk_from_text(text, max_chars=10000)
        assert "500" in result.get("Vd", "")
        
    def test_extract_multiple_params(self):
        text = """
        Cmax: 27 ng/mL
        Tmax: 1-2 hours
        t1/2: 14 hours
        Protein binding: 98%
        """
        result = extract_pk_from_text(text, max_chars=10000)
        assert "27" in result.get("Cmax", "")
        assert "14" in result.get("t1/2", "")
        assert "98" in result.get("protein_binding", "")
        
    def test_extract_empty_text(self):
        result = extract_pk_from_text("", max_chars=10000)
        assert result.get("Cmax", "") == ""
        assert result.get("tmax", "") == ""
        
    def test_extract_no_match(self):
        text = "This text has no PK parameters"
        result = extract_pk_from_text(text, max_chars=10000)
        assert all(not v for k, v in result.items() if k != "raw_snippet")


class TestPkSectionExtraction:
    def test_extract_section_5_2(self):
        full_text = """
        Some introduction text.
        5.2 Pharmacokinetic properties
        Cmax: 150 ng/mL
        Tmax: 2 hours
        5.3 Preclinical safety data
        Some other text.
        """
        result = _extract_pk_section(full_text)
        assert "Cmax" in result
        assert "150" in result
        assert "Preclinical" not in result
        
    def test_extract_section_no_marker(self):
        full_text = "No section markers here, just plain text."
        result = _extract_pk_section(full_text)
        assert result == full_text
        
    def test_extract_section_case_insensitive(self):
        full_text = """
        PHARMACOKINETIC PROPERTIES
        Cmax: 100 ng/mL
        """
        result = _extract_pk_section(full_text.lower())
        assert "cmax" in result.lower()


class TestLlmPkParsing:
    def test_parse_valid_json(self):
        response = '{"Cmax": {"value": "150", "unit": "ng/mL", "confidence": "high"}}'
        result = _parse_llm_pk_response(response)
        assert result.get("Cmax", {}).get("value") == "150"
        
    def test_parse_json_with_markdown(self):
        response = '''```json
        {"Cmax": {"value": "150", "unit": "ng/mL", "confidence": "high"}}
        ```'''
        result = _parse_llm_pk_response(response)
        assert "Cmax" in result
        
    def test_parse_invalid_json(self):
        response = "This is not JSON"
        result = _parse_llm_pk_response(response)
        assert result == {}
        
    def test_parse_json_embedded_in_text(self):
        response = 'Here is the result: {"Cmax": {"value": "150"}} end.'
        result = _parse_llm_pk_response(response)
        assert result.get("Cmax", {}).get("value") == "150"


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_ema_query(self):
        result = await query("dapagliflozin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] in ("EMA", "EMA (MCP Enhanced)")
