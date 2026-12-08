"""
Unit tests for llm_integration.py

Test coverage:
- Prompt building
- Report generation
- Template fallback
- API key handling
- Multi-provider support
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from llm_integration import (
    generate_report,
    _build_prompt,
    _build_template_report,
    _build_pk_table,
    _build_psg_section,
    _build_ema_section,
    _format_text_field,
    _pk_cell,
)


class TestFormatTextField:
    def test_empty_text(self):
        assert _format_text_field("") == "无相关信息"
        
    def test_none_text(self):
        assert _format_text_field(None) == "无相关信息"
        
    def test_short_text(self):
        assert _format_text_field("Short text") == "Short text"
        
    def test_long_text_truncation(self):
        long_text = "A" * 500
        result = _format_text_field(long_text, max_len=100)
        assert len(result) <= 103
        assert result.endswith("...")
        
    def test_indent(self):
        result = _format_text_field("Test", indent=True)
        assert result.startswith("    ")


class TestPkCell:
    def test_empty_value(self):
        assert _pk_cell("") == "未可靠提取参数值（回查同次已取得原文与研究条件；可从其他数据源补充）"
        
    def test_none_value(self):
        assert _pk_cell(None) == "未可靠提取参数值（回查同次已取得原文与研究条件；可从其他数据源补充）"
        
    def test_no_info_value(self):
        assert _pk_cell("无相关信息") == "未可靠提取参数值（回查同次已取得原文与研究条件；可从其他数据源补充）"
        
    def test_valid_value(self):
        assert _pk_cell("150 ng/mL") == "**150 ng/mL**"


class TestBuildPkTable:
    def test_empty_data(self):
        result = _build_pk_table({}, [])
        assert "PK参数" in result
        assert "FDA Label" in result
        assert "EMA SmPC" in result
        
    def test_fda_data_only(self):
        fda_pk = {
            "Cmax": "150 ng/mL",
            "AUC": "1200 ng·h/mL",
            "tmax": "2 hours",
            "t1/2": "12 hours"
        }
        result = _build_pk_table(fda_pk, [])
        
        assert "150 ng/mL" in result
        assert "1200" in result
        assert "FDA Label" in result
        
    def test_ema_data_fallback(self):
        fda_pk = {}
        ema_products = [{
            "pk_parsed": {
                "Cmax": "140 ng/mL",
                "AUC": "1100 ng·h/mL"
            },
            "pdf_parsed": True
        }]
        result = _build_pk_table(fda_pk, ema_products)
        
        assert "140 ng/mL" in result
        assert "EMA SmPC" in result


class TestBuildPsgSection:
    def test_not_found(self):
        fda_guid = {"status": "not_found"}
        result = _build_psg_section(fda_guid)
        
        assert "本次未检出 PSG" in result
        assert "ICH M13A" in result
        
    def test_success_with_be_type(self):
        fda_guid = {
            "status": "success",
            "be_study_type": "Fasting and fed",
            "rld_name": "Lipitor",
            "study_design": "Randomized, crossover",
            "sample_size": "36 subjects",
            "psg_url": "https://example.com/psg.pdf"
        }
        result = _build_psg_section(fda_guid)
        
        assert "Fasting and fed" in result
        assert "Lipitor" in result
        assert "36 subjects" in result
        
    def test_success_minimal(self):
        fda_guid = {"status": "success"}
        result = _build_psg_section(fda_guid)
        
        assert "success" in result


class TestBuildEmaSection:
    def test_not_found(self):
        ema_raw = {
            "status": "not_found",
            "tried_urls": ["https://example1.com", "https://example2.com"]
        }
        result = _build_ema_section(ema_raw)
        
        assert "未找到" in result
        
    def test_success_with_products(self):
        ema_raw = {
            "status": "success",
            "products": [
                {
                    "title": "Lipitor",
                    "holder": "Pfizer",
                    "pdf_parsed": True,
                    "pk_parsed": {
                        "Cmax": "27 ng/mL",
                        "t1/2": "14 hours"
                    }
                }
            ]
        }
        result = _build_ema_section(ema_raw)
        
        assert "Lipitor" in result
        assert "Pfizer" in result
        assert "成功解析" in result


class TestBuildPrompt:
    def test_basic_prompt(self):
        raw_data = {}
        parsed_data = {
            "fda_label": {
                "brand_name": "Lipitor",
                "company": "Pfizer"
            }
        }
        
        prompt = _build_prompt("atorvastatin", raw_data, parsed_data)
        
        assert "atorvastatin" in prompt
        assert "Lipitor" in prompt
        assert "Pfizer" in prompt
        
    def test_with_pubmed(self):
        raw_data = {
            "pubmed": {
                "articles": [
                    {
                        "title": "BE Study",
                        "year": "2024",
                        "journal": "J Clin Pharm",
                        "pmid": "12345678",
                        "url": "https://pubmed.gov/12345678"
                    }
                ]
            }
        }
        parsed_data = {}
        
        prompt = _build_prompt("test", raw_data, parsed_data)
        
        assert "BE Study" in prompt
        assert "2024" in prompt
        
    def test_with_ich_m13a(self):
        raw_data = {
            "ich_m13a": {
                "status": "success",
                "is_low_risk": True,
                "note": "BCS Class I"
            }
        }
        parsed_data = {}
        
        prompt = _build_prompt("test", raw_data, parsed_data)
        
        assert "ICH M13A" in prompt
        assert "BCS Class I" in prompt


class TestBuildTemplateReport:
    def test_basic_report(self):
        raw_data = {
            "FDA(openFDA)": {
                "status": "success",
                "brand_name": "Lipitor",
                "generic_name": "atorvastatin",
                "manufacturer": "Pfizer",
                "application_number": "NDA 020702",
                "pk_parsed": {
                    "Cmax": "27 ng/mL"
                }
            },
            "EMA": {"status": "not_found"},
            "PubMed": {"articles": []},
            "ICH M13A": {},
            "FDA(PSG)": {"status": "not_found"},
            "CDE参比制剂目录": {},
            "CDE临床试验": {},
            "PMDA": {},
            "FDA(Review)": {}
        }
        parsed_data = {}
        
        report = _build_template_report("atorvastatin", raw_data, parsed_data)
        
        assert "atorvastatin" in report
        assert "Lipitor" in report
        assert "NDA 020702" in report
        
    def test_report_structure(self):
        raw_data = {
            "FDA(openFDA)": {"status": "success"},
            "EMA": {"status": "not_found"},
            "PubMed": {"articles": []},
            "ICH M13A": {},
            "FDA(PSG)": {"status": "not_found"},
            "CDE参比制剂目录": {},
            "CDE临床试验": {},
            "PMDA": {},
            "FDA(Review)": {}
        }
        parsed_data = {}
        
        report = _build_template_report("test", raw_data, parsed_data)
        
        assert "参比制剂" in report
        assert "BE" in report
        assert "PK" in report
        assert "安全性" in report
        assert "数据来源" in report


class TestGenerateReport:
    @pytest.mark.asyncio
    async def test_no_api_key_fallback(self):
        with patch("config.MINIMAX_API_KEY", ""):
            with patch("config.ANTHROPIC_API_KEY", ""):
                with patch("config.OPENAI_API_KEY", ""):
                    raw_data = {
                        "FDA(openFDA)": {"status": "success"},
                        "EMA": {"status": "not_found"},
                        "PubMed": {"articles": []},
                        "ICH M13A": {},
                        "FDA(PSG)": {"status": "not_found"},
                        "CDE参比制剂目录": {},
                        "CDE临床试验": {},
                        "PMDA": {},
                        "FDA(Review)": {}
                    }
                    parsed_data = {}
                    
                    result = await generate_report("test", raw_data, parsed_data)
                    
                    assert "test" in result.lower()
                    assert isinstance(result, str)
                    
    @pytest.mark.asyncio
    async def test_minimax_api_call(self, mock_llm_response):
        with patch("config.MINIMAX_API_KEY", "test_key"):
            with patch("config.LLM_PROVIDER", "minimax"):
                with patch("httpx.AsyncClient") as mock_client:
                    mock_response = MagicMock()
                    mock_response.json.return_value = mock_llm_response
                    mock_response.raise_for_status = MagicMock()
                    
                    mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                        return_value=mock_response
                    )
                    
                    raw_data = {
                        "FDA(openFDA)": {"status": "success"},
                        "EMA": {"status": "not_found"},
                        "PubMed": {"articles": []},
                        "ICH M13A": {},
                        "FDA(PSG)": {"status": "not_found"},
                        "CDE参比制剂目录": {},
                        "CDE临床试验": {},
                        "PMDA": {},
                        "FDA(Review)": {}
                    }
                    parsed_data = {}
                    
                    result = await generate_report("test", raw_data, parsed_data)
                    
                    assert "BE Report" in result or "test" in result.lower()


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_full_report_generation(self):
        raw_data = {
            "FDA(openFDA)": {
                "status": "success",
                "brand_name": "Lipitor",
                "generic_name": "atorvastatin",
                "manufacturer": "Pfizer",
                "pk_parsed": {"Cmax": "27 ng/mL"}
            },
            "EMA": {"status": "not_found"},
            "PubMed": {"articles": []},
            "ICH M13A": {},
            "FDA(PSG)": {"status": "not_found"},
            "CDE参比制剂目录": {},
            "CDE临床试验": {},
            "PMDA": {},
            "FDA(Review)": {}
        }
        parsed_data = {}
        
        result = await generate_report("atorvastatin", raw_data, parsed_data)
        
        assert isinstance(result, str)
        assert len(result) > 100
