"""
Unit tests for sources/ich_m13a.py

Test coverage:
- Low-risk exemption judgment
- BCS classification identification
- Result formatting
- PDF download and parsing
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx
from pathlib import Path

from sources.ich_m13a import (
    query,
    check_low_risk,
    get_source_name,
    _is_low_risk_by_content,
    ICH_M13A_URLS,
    BCS_CLASS_I_KEYWORDS,
    BCS_CLASS_III_KEYWORDS,
    LOW_RISK_POSITIVE_KEYWORDS,
    LOW_RISK_NEGATIVE_KEYWORDS,
    CACHE_FILE,
)


class TestGetSourceName:
    def test_returns_ich_m13a(self):
        assert get_source_name() == "ICH M13A"


class TestConstants:
    def test_urls_defined(self):
        assert len(ICH_M13A_URLS) >= 1
        assert any("ich.org" in url for url in ICH_M13A_URLS)
        
    def test_bcs_class_i_keywords(self):
        assert "metoprolol" in BCS_CLASS_I_KEYWORDS
        assert "propranolol" in BCS_CLASS_I_KEYWORDS
        
    def test_bcs_class_iii_keywords(self):
        assert "ranitidine" in BCS_CLASS_III_KEYWORDS
        assert "atenolol" in BCS_CLASS_III_KEYWORDS
        
    def test_positive_keywords(self):
        assert "low risk" in LOW_RISK_POSITIVE_KEYWORDS
        assert "biowaiver" in LOW_RISK_POSITIVE_KEYWORDS
        
    def test_negative_keywords(self):
        assert "narrow therapeutic index" in LOW_RISK_NEGATIVE_KEYWORDS
        assert "nti" in LOW_RISK_NEGATIVE_KEYWORDS


class TestIsLowRiskByContent:
    def test_drug_not_found(self):
        text = "Some random text without drug names"
        result = _is_low_risk_by_content(text, "nonexistent_drug")
        
        assert result["is_low_risk"] is False
        assert result["confidence"] == "high"
        assert "未找到" in result["note"]
        
    def test_bcs_class_i_drug_found(self):
        text = "metoprolol is a beta blocker used for hypertension."
        result = _is_low_risk_by_content(text, "metoprolol")
        
        assert result["is_low_risk"] is True
        assert result["is_bcs_1_or_3"] is True
        assert result["bcs_class"] == "I"
        assert result["confidence"] == "high"
        
    def test_bcs_class_iii_drug_found(self):
        text = "ranitidine is an H2 blocker."
        result = _is_low_risk_by_content(text, "ranitidine")
        
        assert result["is_low_risk"] is True
        assert result["is_bcs_1_or_3"] is True
        assert result["bcs_class"] == "III"
        
    def test_drug_with_exclusion_keywords_in_context(self):
        text = """
        Warfarin is an anticoagulant drug.
        Warfarin has a narrow therapeutic index.
        """
        result = _is_low_risk_by_content(text, "warfarin")
        
        assert result["is_low_risk"] is False
        assert result["confidence"] == "high"
        assert "排除条件" in result["note"]
        
    def test_drug_with_positive_keywords_only(self):
        text = """
        testdrug is a new compound.
        This drug is considered low risk for biowaiver.
        It has high solubility.
        """
        result = _is_low_risk_by_content(text, "testdrug")
        
        assert result["is_low_risk"] is True
        assert result["confidence"] == "medium"
        
    def test_drug_found_but_uncertain(self):
        text = "unknowndrug is listed in this file. Some extra content."
        result = _is_low_risk_by_content(text, "unknowndrug")
        
        assert result["is_low_risk"] is None
        assert result["confidence"] == "low"
        assert "无法明确判断" in result["note"]
        
    def test_context_extraction(self):
        text = "Some text before metoprolol and some text after."
        result = _is_low_risk_by_content(text, "metoprolol")
        
        assert result["context"] != ""
        assert "metoprolol" in result["context"].lower()
        
    def test_keyword_hit_counting(self):
        text = "metoprolol is low risk and eligible for biowaiver."
        result = _is_low_risk_by_content(text, "metoprolol")
        
        assert result["positive_keyword_hits"] >= 1
        assert isinstance(result["negative_keyword_hits"], int)
        
    def test_drug_name_variants(self):
        text = "metoprolol tartrate is a beta blocker."
        result = _is_low_risk_by_content(text, "metoprolol tartrate")
        
        assert result["is_low_risk"] is not None
        
    def test_drug_name_with_hyphen(self):
        text = "some-drug is mentioned here."
        result = _is_low_risk_by_content(text, "some drug")
        
        assert result["is_low_risk"] is not None


class TestCheckLowRisk:
    @pytest.mark.asyncio
    async def test_cache_hit(self, tmp_path):
        mock_cache = tmp_path / "ich_m13a.pdf"
        mock_cache.write_bytes(b"Test PDF content with metoprolol" * 100)
        mock_text = "metoprolol is a beta blocker low risk biowaiver"
        
        with patch("sources.ich_m13a.CACHE_FILE", mock_cache):
            with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                mock_parse.return_value = mock_text
                
                result = await check_low_risk("metoprolol")
                
                assert result["drug_name"] == "metoprolol"
                        
    @pytest.mark.asyncio
    async def test_download_failure(self):
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    side_effect=httpx.ConnectError("Network error")
                )
                
                result = await check_low_risk("test_drug")
                
                assert "❌" in result["status"]
                assert result["is_low_risk"] is None
                assert result["confidence"] == "none"
                
    @pytest.mark.asyncio
    async def test_download_timeout(self):
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    side_effect=httpx.TimeoutException("Timeout")
                )
                
                result = await check_low_risk("test_drug")
                
                assert "❌" in result["status"]
                assert result["is_low_risk"] is None
                
    @pytest.mark.asyncio
    async def test_http_error(self):
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_response = MagicMock()
                mock_response.status_code = 403
                
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    return_value=mock_response
                )
                
                result = await check_low_risk("test_drug")
                
                assert "❌" in result["status"]
                
    @pytest.mark.asyncio
    async def test_pdf_parse_failure(self):
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.content = b"Valid PDF bytes" * 100
                
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    return_value=mock_response
                )
                
                with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                    mock_parse.return_value = ""
                    
                    result = await check_low_risk("test_drug")
                    
                    assert "⚠️" in result["status"]
                    assert result["is_low_risk"] is None
                    
    @pytest.mark.asyncio
    async def test_pdf_parse_very_short(self):
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.content = b"Valid PDF bytes" * 100
                
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    return_value=mock_response
                )
                
                with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                    mock_parse.return_value = "short"
                    
                    result = await check_low_risk("test_drug")
                    
                    assert "⚠️" in result["status"]
                    assert result["extracted_length"] < 100
                    
    @pytest.mark.asyncio
    async def test_successful_download_and_parse(self):
        mock_cache = MagicMock()
        mock_cache.exists.return_value = False
        mock_cache.parent.mkdir = MagicMock()
        mock_cache.write_bytes = MagicMock()
        mock_cache.__str__ = lambda self: "/mock/cache/ich_m13a.pdf"
        
        with patch("sources.ich_m13a.CACHE_FILE", mock_cache):
            with patch("httpx.AsyncClient") as mock_client:
                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_response.content = b"Valid PDF content" * 100
                
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    return_value=mock_response
                )
                
                with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                    mock_parse.return_value = "metoprolol is a beta blocker low risk biowaiver. " * 10
                    
                    result = await check_low_risk("metoprolol")
                    
                    assert result["drug_name"] == "metoprolol"
                    assert result["is_low_risk"] is True
                    
    @pytest.mark.asyncio
    async def test_fallback_urls(self):
        call_count = [0]
        
        def mock_get(url, *args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise httpx.ConnectError("First URL failed")
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.content = b"Valid PDF content" * 100
            return mock_response
            
        with patch("sources.ich_m13a.CACHE_FILE") as mock_cache:
            mock_cache.exists.return_value = False
            with patch("httpx.AsyncClient") as mock_client:
                mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                    side_effect=mock_get
                )
                
                with patch("parser.pdf_parser.parse_pdf_bytes") as mock_parse:
                    mock_parse.return_value = "test drug content"
                    
                    result = await check_low_risk("test")
                    
                    assert call_count[0] >= 1


class TestQuery:
    @pytest.mark.asyncio
    async def test_query_alias(self):
        with patch("sources.ich_m13a.check_low_risk") as mock_check:
            mock_check.return_value = {
                "status": "✅ ICH M13A PDF 解析完成",
                "drug_name": "test",
                "is_low_risk": True,
            }
            
            result = await query("test")
            
            assert result["is_low_risk"] is True
            mock_check.assert_called_once_with("test")


class TestResultFormatting:
    def test_result_structure(self):
        text = "metoprolol is a beta blocker"
        result = _is_low_risk_by_content(text, "metoprolol")
        
        required_keys = [
            "is_low_risk",
            "is_bcs_1_or_3",
            "confidence",
            "note",
            "context",
        ]
        
        for key in required_keys:
            assert key in result, f"Missing key: {key}"
            
    def test_confidence_levels(self):
        text_not_found = "random text"
        result_not_found = _is_low_risk_by_content(text_not_found, "unknown")
        assert result_not_found["confidence"] == "high"
        
        text_uncertain = "unknowndrug listed here"
        result_uncertain = _is_low_risk_by_content(text_uncertain, "unknowndrug")
        assert result_uncertain["confidence"] == "low"
        
    def test_bcs_class_determination(self):
        text_bcs1 = "metoprolol is a beta blocker"
        result_bcs1 = _is_low_risk_by_content(text_bcs1, "metoprolol")
        assert result_bcs1["bcs_class"] == "I"
        
        text_bcs3 = "ranitidine is an H2 blocker"
        result_bcs3 = _is_low_risk_by_content(text_bcs3, "ranitidine")
        assert result_bcs3["bcs_class"] == "III"
        
        text_unknown = "unknowndrug mentioned"
        result_unknown = _is_low_risk_by_content(text_unknown, "unknowndrug")
        assert result_unknown["bcs_class"] == "unknown"


class TestEdgeCases:
    def test_empty_text(self):
        result = _is_low_risk_by_content("", "any_drug")
        assert result["is_low_risk"] is False
        
    def test_very_long_text(self):
        text = "metoprolol " * 10000
        result = _is_low_risk_by_content(text, "metoprolol")
        assert result["is_low_risk"] is not None
        
    def test_special_characters_in_drug_name(self):
        text = "drug-name is mentioned"
        result = _is_low_risk_by_content(text, "drug-name")
        assert result["is_low_risk"] is not None
        
    def test_case_insensitivity(self):
        text = "METOPROLOL is mentioned"
        result = _is_low_risk_by_content(text, "metoprolol")
        assert result["is_low_risk"] is not None


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_ich_m13a_query(self):
        pytest.skip("Integration test - requires network access")
        result = await check_low_risk("metoprolol")
        
        assert result["status"] in (
            "✅ ICH M13A PDF 解析完成",
            "✅ 从缓存解析 ICH M13A PDF 完成",
            "❌ ICH M13A PDF 下载失败",
            "⚠️ ICH M13A PDF 文本提取失败",
        )
        assert "drug_name" in result
