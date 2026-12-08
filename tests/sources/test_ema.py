"""
Tests for sources/ema.py - EMA data source module.

Test coverage:
- EMA JSON API query
- EPAR data retrieval
- SmPC PDF parsing (mocked)
- Product search and filtering
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx
import json
from pathlib import Path

from sources.ema import (
    query,
    _normalize_inn,
    _match_records,
    _record_to_product,
    _get_ema_db,
    _fetch_ema_json,
    get_source_name,
    _download_smpc_pdf,
    _parse_smpc_pdf,
)


class TestEmaJsonApiQuery:
    """Test EMA JSON API query functionality."""
    
    @pytest.fixture
    def mock_ema_db(self):
        return {
            "meta": {"last_updated": "2026-03-31"},
            "data": [
                {
                    "name_of_medicine": "Forxiga",
                    "active_substance": "dapagliflozin propanediol monohydrate",
                    "ema_product_number": "EMEA/H/C/002322",
                    "medicine_status": "Authorised",
                    "therapeutic_area_mesh": "Diabetes Mellitus, Type 2",
                    "atc_code_human": "A10BK01",
                    "therapeutic_indication": "Treatment of type 2 diabetes",
                    "marketing_authorisation_developer_applicant_holder": "AstraZeneca",
                    "european_commission_decision_date": "12/11/2012",
                    "generic": "No",
                    "orphan_medicine": "No",
                    "biosimilar": "No",
                    "conditional_approval": "No",
                    "prime_priority_medicine": "No",
                },
                {
                    "name_of_medicine": "Dapagliflozin Mylan",
                    "active_substance": "dapagliflozin",
                    "ema_product_number": "EMEA/H/C/005123",
                    "medicine_status": "Authorised",
                    "generic": "Yes",
                    "orphan_medicine": "No",
                    "biosimilar": "No",
                },
            ]
        }
    
    @pytest.mark.asyncio
    async def test_query_success(self, mock_ema_db):
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = mock_ema_db
            with patch("sources.ema._download_smpc_pdf") as mock_download:
                mock_download.return_value = (Path("/tmp/test.pdf"), False)
                
                result = await query("dapagliflozin")
                
                assert result["status"] == "success"
                assert result["drug_name"] == "dapagliflozin"
                assert result["source"] == "EMA"
                assert "products" in result
                assert result["total_count"] >= 1
                
    @pytest.mark.asyncio
    async def test_query_not_found(self, mock_ema_db):
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = mock_ema_db
            
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            assert result["total_count"] == 0
            assert "no_ema_central_record" in result.get("failure_reason", "")
            
    @pytest.mark.asyncio
    async def test_query_timeout(self):
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.side_effect = httpx.TimeoutException("Timeout")
            
            result = await query("dapagliflozin")
            
            assert result["status"] == "error"
            assert result["failure_reason"] == "network_timeout"
            
    @pytest.mark.asyncio
    async def test_query_http_error(self):
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_response = MagicMock()
            mock_response.status_code = 503
            mock_db.side_effect = httpx.HTTPStatusError(
                "503", request=MagicMock(), response=mock_response
            )
            
            result = await query("dapagliflozin")
            
            assert result["status"] == "error"
            assert "503" in result["failure_reason"]
            
    @pytest.mark.asyncio
    async def test_query_empty_database(self):
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = {"data": []}
            
            result = await query("dapagliflozin")
            
            assert result["status"] == "error"
            assert result["failure_reason"] == "ema_db_empty"


class TestEparDataRetrieval:
    """Test EPAR data retrieval functionality."""
    
    @pytest.fixture
    def sample_product(self):
        return {
            "name_of_medicine": "Keytruda",
            "active_substance": "pembrolizumab",
            "ema_product_number": "EMEA/H/C/003820",
            "medicine_status": "Authorised",
            "therapeutic_area_mesh": "Melanoma",
            "atc_code_human": "L01XC18",
            "therapeutic_indication": "Treatment of melanoma",
            "marketing_authorisation_developer_applicant_holder": "Merck",
            "european_commission_decision_date": "17/07/2015",
            "generic": "No",
            "orphan_medicine": "No",
            "biosimilar": "No",
        }
    
    def test_record_to_product_conversion(self, sample_product):
        product = _record_to_product(sample_product)
        
        assert product["product_name"] == "Keytruda"
        assert product["active_substance"] == "pembrolizumab"
        assert product["ema_product_number"] == "EMEA/H/C/003820"
        assert product["medicine_status"] == "Authorised"
        assert product["holder"] == "Merck"
        assert product["is_generic"] == False
        assert product["is_orphan"] == False
        assert "epar_url" in product
        assert "smpc_url" in product
        assert "003820" in product["epar_url"]
        
    def test_record_to_product_generic(self):
        record = {
            "name_of_medicine": "Generic Drug",
            "active_substance": "test_substance",
            "ema_product_number": "EMEA/H/C/009999",
            "medicine_status": "Authorised",
            "generic": "Yes",
            "orphan_medicine": "No",
            "biosimilar": "No",
        }
        
        product = _record_to_product(record)
        assert product["is_generic"] == True
        
    def test_record_to_product_orphan(self):
        record = {
            "name_of_medicine": "Orphan Drug",
            "active_substance": "rare_disease_drug",
            "ema_product_number": "EMEA/H/C/008888",
            "medicine_status": "Authorised",
            "generic": "No",
            "orphan_medicine": "Yes",
            "biosimilar": "No",
        }
        
        product = _record_to_product(record)
        assert product["is_orphan"] == True
        
    def test_record_to_product_biosimilar(self):
        record = {
            "name_of_medicine": "Biosimilar Drug",
            "active_substance": "biologic",
            "ema_product_number": "EMEA/H/C/007777",
            "medicine_status": "Authorised",
            "generic": "No",
            "orphan_medicine": "No",
            "biosimilar": "Yes",
        }
        
        product = _record_to_product(record)
        assert product["is_biosimilar"] == True


class TestSmpcPdfParsing:
    """Test SmPC PDF parsing functionality."""
    
    @pytest.mark.asyncio
    async def test_parse_pdf_not_exists(self, tmp_path):
        non_existent_pdf = tmp_path / "nonexistent.pdf"
        
        result = await _parse_smpc_pdf(non_existent_pdf, "test_drug")
        
        assert result["status"] == "error"
        assert "不存在" in result.get("error", "")
        
    @pytest.mark.asyncio
    async def test_parse_pdf_from_cache(self, tmp_path):
        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 fake pdf content")
        
        cache_file = Path(str(pdf_path) + ".json")
        cached_data = {
            "parsed_at": "2026-03-31T00:00:00",
            "pk_parsed": {"Cmax": "100 ng/mL", "t1/2": "12 hours"},
            "extraction_method": "regex",
        }
        cache_file.write_text(json.dumps(cached_data))
        
        result = await _parse_smpc_pdf(pdf_path, "test_drug")
        
        assert result["status"] == "success"
        assert result.get("from_cache") == True
        assert result["pk_parsed"]["Cmax"] == "100 ng/mL"


class TestProductSearchAndFiltering:
    """Test product search and filtering functionality."""
    
    @pytest.fixture
    def sample_records(self):
        return [
            {
                "name_of_medicine": "Lipitor",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/000086",
                "medicine_status": "Authorised",
                "inn": "atorvastatin",
            },
            {
                "name_of_medicine": "Atorvastatin Generic A",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/001111",
                "medicine_status": "Authorised",
                "inn": "atorvastatin",
            },
            {
                "name_of_medicine": "Metformin",
                "active_substance": "metformin hydrochloride",
                "ema_product_number": "EMEA/H/C/002222",
                "medicine_status": "Authorised",
                "inn": "metformin",
            },
            {
                "name_of_medicine": "Unrelated Drug",
                "active_substance": "other_substance",
                "ema_product_number": "EMEA/H/C/003333",
                "medicine_status": "Authorised",
                "inn": "other",
            },
        ]
    
    def test_match_by_active_substance(self, sample_records):
        matches = _match_records(sample_records, "atorvastatin")
        
        assert len(matches) >= 2
        for m in matches:
            assert "atorvastatin" in m.get("active_substance", "").lower()
            
    def test_match_by_product_name(self, sample_records):
        matches = _match_records(sample_records, "lipitor")
        
        assert len(matches) >= 1
        assert matches[0]["name_of_medicine"] == "Lipitor"
        
    def test_match_no_results(self, sample_records):
        matches = _match_records(sample_records, "nonexistent_drug")
        
        assert len(matches) == 0
        
    def test_match_inn_normalization(self, sample_records):
        matches = _match_records(sample_records, "metformin hydrochloride")
        
        assert len(matches) >= 1
        assert "metformin" in matches[0].get("active_substance", "").lower()


class TestSmpcPdfDownload:
    """Test SmPC PDF download functionality."""
    
    @pytest.mark.asyncio
    async def test_download_http_error(self, tmp_path):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 404
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            cache_dir = tmp_path / "cache" / "test_drug"
            cache_dir.mkdir(parents=True, exist_ok=True)
            
            with patch("sources.ema.Path") as mock_path:
                mock_cache_dir = MagicMock()
                mock_cache_dir.mkdir = MagicMock()
                mock_cache_dir.__truediv__ = MagicMock(return_value=cache_dir / "test.pdf")
                mock_cache_dir.exists.return_value = False
                
                mock_parent = MagicMock()
                mock_parent.__truediv__ = MagicMock(return_value=mock_cache_dir)
                
                mock_path.return_value.parent.parent = tmp_path
                mock_path.return_value.__truediv__ = MagicMock(return_value=mock_cache_dir)
                
                pdf_path, success = await _download_smpc_pdf(
                    product_name="TestProduct",
                    smpc_url="https://example.com/notfound.pdf",
                    drug_name="test_drug",
                )
                
                assert success == False
                
    @pytest.mark.asyncio
    async def test_download_timeout(self, tmp_path):
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.TimeoutException("Timeout")
            )
            
            cache_dir = tmp_path / "cache" / "test_drug"
            cache_dir.mkdir(parents=True, exist_ok=True)
            
            with patch("sources.ema.Path") as mock_path:
                mock_cache_dir = MagicMock()
                mock_cache_dir.mkdir = MagicMock()
                mock_cache_dir.__truediv__ = MagicMock(return_value=cache_dir / "test.pdf")
                mock_cache_dir.exists.return_value = False
                
                mock_path.return_value.parent.parent = tmp_path
                mock_path.return_value.__truediv__ = MagicMock(return_value=mock_cache_dir)
                
                pdf_path, success = await _download_smpc_pdf(
                    product_name="TestProduct",
                    smpc_url="https://example.com/slow.pdf",
                    drug_name="test_drug",
                )
                
                assert success == False


class TestGetSourceName:
    """Test get_source_name function."""
    
    def test_returns_ema(self):
        assert get_source_name() == "EMA"


class TestIntegration:
    """Integration tests for EMA module."""
    
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_ema_query(self):
        result = await query("dapagliflozin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "EMA"
        assert "drug_name" in result
        
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_ema_query_multiple_products(self):
        result = await query("atorvastatin")
        
        assert result["status"] in ("success", "not_found", "error")
        if result["status"] == "success":
            assert len(result.get("products", [])) >= 1
