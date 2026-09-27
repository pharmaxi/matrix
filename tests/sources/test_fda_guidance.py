"""
Tests for sources/fda_guidance.py - FDA PSG (Product-Specific Guidance) module

Test coverage:
- PSG guidance query
- PDF download and parsing
- BE study type identification
- Drug name normalization and matching
- Error handling
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from sources.fda_guidance import (
    query,
    get_source_name,
    extract_drug_base_name,
    normalize_drug_name_for_search,
    strict_drug_match,
    _parse_psg_text,
    _fetch_page_via_browser,
    _fetch_psg_page_via_browser,
    _fetch_and_parse_psg_pdf,
    _build_found_result,
    _build_not_found_result,
    _build_error_result,
    PSG_SEARCH_URL,
)


class TestGetSourceName:
    def test_returns_fda_psg(self):
        assert get_source_name() == "FDA PSG"


class TestExtractDrugBaseName:
    def test_simple_drug_name(self):
        base, form = extract_drug_base_name("metformin")
        assert base == "metformin"
        assert form is None
        
    def test_tablet_suffix(self):
        base, form = extract_drug_base_name("metformin片")
        assert base == "metformin"
        assert form == "片"
        
    def test_capsule_suffix(self):
        base, form = extract_drug_base_name("omeprazole胶囊")
        assert base == "omeprazole"
        assert form == "胶囊"
        
    def test_sustained_release_tablet(self):
        base, form = extract_drug_base_name("metformin缓释片")
        assert base == "metformin"
        assert form == "缓释片"
        
    def test_controlled_release_tablet(self):
        base, form = extract_drug_base_name("drug控释片")
        assert base == "drug"
        assert form == "控释片"
        
    def test_extended_release_capsule(self):
        base, form = extract_drug_base_name("drug缓释胶囊")
        assert base == "drug"
        assert form == "缓释胶囊"
        
    def test_injection(self):
        base, form = extract_drug_base_name("drug注射液")
        assert base == "drug"
        assert form == "注射液"
        
    def test_oral_solution(self):
        base, form = extract_drug_base_name("drug口服溶液")
        assert base == "drug"
        assert form == "口服溶液"
        
    def test_granules(self):
        base, form = extract_drug_base_name("drug颗粒")
        assert base == "drug"
        assert form == "颗粒"
        
    def test_ointment(self):
        base, form = extract_drug_base_name("drug软膏")
        assert base == "drug"
        assert form == "软膏"
        
    def test_eye_drops(self):
        base, form = extract_drug_base_name("drug滴眼液")
        assert base == "drug"
        assert form == "滴眼液"
        
    def test_patch(self):
        base, form = extract_drug_base_name("drug贴剂")
        assert base == "drug"
        assert form == "贴剂"
        
    def test_inhaler(self):
        base, form = extract_drug_base_name("drug吸入剂")
        assert base == "drug"
        assert form == "吸入剂"
        
    def test_whitespace_handling(self):
        base, form = extract_drug_base_name("  metformin  ")
        assert base == "metformin"


class TestNormalizeDrugNameForSearch:
    def test_basic_normalization(self):
        result = normalize_drug_name_for_search("Metformin")
        assert result == "metformin"
        
    def test_with_dosage_form(self):
        result = normalize_drug_name_for_search("Metformin片")
        assert "metformin" in result.lower()
        
    def test_whitespace_handling(self):
        result = normalize_drug_name_for_search("  Metformin  ")
        assert result == "metformin"
        
    def test_uppercase(self):
        result = normalize_drug_name_for_search("ATORVASTATIN")
        assert result == "atorvastatin"


class TestStrictDrugMatch:
    def test_exact_match_in_url(self):
        is_match, score = strict_drug_match(
            "metformin",
            "Some text about metformin",
            "https://example.com/metformin_psg.pdf"
        )
        assert is_match
        assert score >= 0.5
        
    def test_match_in_text(self):
        is_match, score = strict_drug_match(
            "metformin",
            "This PSG is for metformin tablets",
            "https://example.com/psg.pdf"
        )
        assert is_match
        
    def test_no_match(self):
        is_match, score = strict_drug_match(
            "metformin",
            "This PSG is for atorvastatin",
            "https://example.com/atorvastatin.pdf"
        )
        assert not is_match
        
    def test_dosage_form_match(self):
        is_match, score = strict_drug_match(
            "metformin片",
            "This PSG is for metformin tablet",
            "https://example.com/metformin.pdf"
        )
        assert score >= 0.3
        
    def test_case_insensitive(self):
        is_match, score = strict_drug_match(
            "METFORMIN",
            "metformin guidance",
            "https://example.com/METFORMIN.pdf"
        )
        assert is_match
        
    def test_space_handling(self):
        is_match, score = strict_drug_match(
            "meta min",
            "meta min guidance",
            "https://example.com/meta_min.pdf"
        )
        assert score >= 0.3


class TestParsePsgText:
    def test_fasting_study(self):
        text = "The bioequivalence study should be conducted under fasting conditions."
        result = _parse_psg_text(text)
        assert result["be_study_type"] == "空腹"
        
    def test_fed_study(self):
        text = "A fed study is required with a high-fat meal."
        result = _parse_psg_text(text)
        assert result["be_study_type"] == "餐后"
        
    def test_fasting_and_fed(self):
        text = "Both fasting and fed studies are required."
        result = _parse_psg_text(text)
        assert result["be_study_type"] == "空腹 + 餐后"
        
    def test_rld_extraction(self):
        text = "Reference Listed Drug: Lipitor 10 mg tablets"
        result = _parse_psg_text(text)
        assert "Lipitor" in result["rld_name"] or result["rld_name"]
        
    def test_sample_size_extraction(self):
        text = "The study should include at least 36 subjects in a crossover design."
        result = _parse_psg_text(text)
        assert "36" in result["sample_size"]
        
    def test_analytical_method_lc_ms(self):
        text = "Analytical method: LC-MS/MS validated assay"
        result = _parse_psg_text(text)
        assert "LC-MS" in result["analytical_method"] or "analytical" in result["analytical_method"].lower()
        
    def test_crossover_design(self):
        text = "A randomized, two-way crossover study design is recommended."
        result = _parse_psg_text(text)
        assert result["study_design"] == "交叉设计"
        
    def test_parallel_design(self):
        text = "A parallel group design is recommended."
        result = _parse_psg_text(text)
        assert result["study_design"] == "平行组设计"
        
    def test_replicate_design(self):
        text = "A replicate design study is required."
        result = _parse_psg_text(text)
        assert result["study_design"] == "重复设计"
        
    def test_pk_parameters_detection(self):
        text = "PK parameters: Cmax, AUC0-t, AUC0-∞, and Tmax should be analyzed."
        result = _parse_psg_text(text)
        assert "CMAX" in result["pk_parameters"] or "AUC" in result["pk_parameters"]
        
    def test_empty_text(self):
        result = _parse_psg_text("")
        assert result["be_study_type"] == ""
        assert result["study_design"] == ""
        
    def test_text_truncation(self):
        long_text = "x" * 10000
        result = _parse_psg_text(long_text)
        assert "pk_parameters_detail" in result


class TestBuildFoundResult:
    def test_basic_result(self):
        result = _build_found_result("metformin", "https://example.com/psg.pdf")
        
        assert result["status"] == "success"
        assert result["drug_name"] == "metformin"
        assert result["source"] == "FDA PSG"
        assert result["has_psg"] is True
        assert result["psg_url"] == "https://example.com/psg.pdf"
        
    def test_contains_required_fields(self):
        result = _build_found_result("test", "https://test.com/psg.pdf")
        
        assert "status" in result
        assert "drug_name" in result
        assert "source" in result
        assert "psg_pdf_path" in result
        assert "psg_parsed" in result


class TestBuildNotFoundResult:
    def test_basic_result(self):
        result = _build_not_found_result("nonexistent")
        
        assert result["status"] == "not_found"
        assert result["drug_name"] == "nonexistent"
        assert result["source"] == "FDA PSG"
        assert result["has_psg"] is False
        
    def test_with_browser_result(self):
        browser_result = {"reason": "no_psg_record"}
        result = _build_not_found_result("test", browser_result)
        
        assert result["failure_reason"] == "no_psg_record"
        
    def test_contains_fda_page_url(self):
        result = _build_not_found_result("metformin")
        
        assert "fda_psg_page_url" in result
        assert "metformin" in result["fda_psg_page_url"]


class TestBuildErrorResult:
    def test_playwright_unavailable(self):
        browser_result = {
            "error": "executable doesn't exist",
            "html_length": 0
        }
        result = _build_error_result("test", browser_result)
        
        assert result["status"] == "error"
        assert result["failure_reason"] == "playwright_unavailable"
        
    def test_browser_error(self):
        browser_result = {
            "error": "Some error",
            "html_length": 100
        }
        result = _build_error_result("test", browser_result)
        
        assert result["status"] == "error"
        assert "browser_error" in result["failure_reason"]
        
    def test_contains_required_fields(self):
        result = _build_error_result("test", {"error": "test error"})
        
        assert "status" in result
        assert "drug_name" in result
        assert "source" in result


class TestFetchPsgPageViaBrowser:
    @pytest.mark.asyncio
    async def test_successful_fetch(self):
        mock_html = """
        <html>
        <body>
        <a href="/drugsatfda_docs/psg/metformin_psg.pdf">PSG PDF</a>
        </body>
        </html>
        """
        
        with patch("sources.fda_guidance._fetch_page_via_browser", return_value=mock_html):
            result = await _fetch_psg_page_via_browser("metformin")
            
            assert result["status"] in ("found", "not_found", "error")
            
    @pytest.mark.asyncio
    async def test_empty_html(self):
        with patch("sources.fda_guidance._fetch_page_via_browser", return_value=""):
            result = await _fetch_psg_page_via_browser("metformin")
            
            assert result["status"] == "error"
            
    @pytest.mark.asyncio
    async def test_rate_limited(self):
        html_with_rate_limit = "excessive-requests apology page" + "x" * 2000
        
        with patch("sources.fda_guidance._fetch_page_via_browser", return_value=html_with_rate_limit):
            result = await _fetch_psg_page_via_browser("metformin")
            
            assert result["status"] == "error"
            assert result.get("reason") == "rate_limited"


class TestFetchAndParsePsgPdf:
    @pytest.mark.asyncio
    async def test_pdf_download_failure(self):
        with patch("parser.pdf_parser.ensure_pdf", new_callable=AsyncMock) as mock_ensure:
            mock_ensure.return_value = {"error": "Download failed"}
            result = await _fetch_and_parse_psg_pdf("test", "https://example.com/psg.pdf")
            
            assert result["psg_parsed"] is False
            assert "error" in result
            
    @pytest.mark.asyncio
    async def test_pdf_parse_success(self):
        mock_pdf_result = {
            "path": "/tmp/psg.pdf"
        }
        mock_text = """
        Bioequivalence Study Recommendations
        Fasting and fed studies are required.
        Reference Listed Drug: TestDrug
        36 subjects in a crossover design.
        """ * 10
        
        with patch("parser.pdf_parser.ensure_pdf", new_callable=AsyncMock) as mock_ensure:
            mock_ensure.return_value = mock_pdf_result
            with patch("sources.fda_guidance.pdf_parser.parse_pdf_file", return_value=mock_text):
                result = await _fetch_and_parse_psg_pdf("test", "https://example.com/psg.pdf")
                
                assert result["psg_parsed"] is True
                
    @pytest.mark.asyncio
    async def test_pdf_text_too_short(self):
        mock_pdf_result = {"path": "/tmp/psg.pdf"}
        short_text = "short"
        
        with patch("parser.pdf_parser.ensure_pdf", new_callable=AsyncMock) as mock_ensure:
            mock_ensure.return_value = mock_pdf_result
            with patch("parser.pdf_parser.parse_pdf_file", return_value=short_text):
                result = await _fetch_and_parse_psg_pdf("test", "https://example.com/psg.pdf")
                
                assert result["psg_parsed"] is False


class TestQueryAsync:
    @pytest.mark.asyncio
    async def test_query_known_url(self):
        with patch.dict("sources.fda_guidance.KNOWN_PSG_URLS", {"metformin": "https://example.com/psg.pdf"}):
            with patch("sources.fda_guidance._fetch_and_parse_psg_pdf") as mock_parse:
                mock_parse.return_value = {
                    "psg_parsed": True,
                    "be_study_type": "空腹 + 餐后"
                }
                result = await query("metformin")
                
                assert result["status"] == "success"
                
    @pytest.mark.asyncio
    async def test_query_browser_found(self):
        browser_result = {
            "status": "found",
            "url": "https://example.com/psg.pdf",
            "match_score": 0.8
        }
        
        with patch("sources.fda_guidance._fetch_psg_page_via_browser", return_value=browser_result):
            with patch("sources.fda_guidance._fetch_and_parse_psg_pdf") as mock_parse:
                mock_parse.return_value = {
                    "psg_parsed": True,
                    "be_study_type": "空腹"
                }
                result = await query("testdrug")
                
                assert result["status"] == "success"
                
    @pytest.mark.asyncio
    async def test_query_not_found(self):
        browser_result = {
            "status": "not_found",
            "reason": "no_psg_record"
        }
        
        with patch("sources.fda_guidance._fetch_psg_page_via_browser", return_value=browser_result):
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            
    @pytest.mark.asyncio
    async def test_query_browser_error(self):
        browser_result = {
            "status": "error",
            "error": "Browser error"
        }
        
        with patch("sources.fda_guidance._fetch_psg_page_via_browser", return_value=browser_result):
            result = await query("testdrug")
            
            assert result["status"] == "error"
            
    @pytest.mark.asyncio
    async def test_query_returns_required_fields(self):
        browser_result = {"status": "not_found", "reason": "test"}
        
        with patch("sources.fda_guidance._fetch_psg_page_via_browser", return_value=browser_result):
            result = await query("testdrug")
            
            assert "status" in result
            assert "drug_name" in result
            assert "source" in result


class TestFetchPageViaBrowser:
    def test_returns_string(self):
        with patch("playwright.sync_api.sync_playwright") as mock_pw:
            mock_browser = MagicMock()
            mock_page = MagicMock()
            mock_page.content.return_value = "<html>test</html>"
            mock_page.goto = MagicMock()
            mock_page.wait_for_load_state = MagicMock()
            mock_page.wait_for_timeout = MagicMock()
            
            mock_context = MagicMock()
            mock_context.new_page.return_value = mock_page
            
            mock_browser.new_context.return_value = mock_context
            mock_browser.close = MagicMock()
            
            mock_chromium = MagicMock()
            mock_chromium.launch.return_value = mock_browser
            
            mock_pw.return_value.__enter__.return_value.chromium = mock_chromium
            
            result = _fetch_page_via_browser("https://test.com")
            assert isinstance(result, str)
            
    def test_handles_exception(self):
        with patch("playwright.sync_api.sync_playwright", side_effect=Exception("Test error")):
            result = _fetch_page_via_browser("https://test.com")
            assert result == ""


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_psg_query(self):
        result = await query("metformin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "FDA PSG"
        assert "drug_name" in result
