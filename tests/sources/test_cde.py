"""
Unit tests for sources/cde.py

Test coverage:
- Playwright browser automation
- Clinical trial data extraction
- Excel output generation
- Error handling for network issues
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock, call
import asyncio
from pathlib import Path
from datetime import datetime

from sources.cde import (
    query,
    query_sync,
    get_source_name,
    _normalize_text,
    _extract_number_only,
    _clean_drug_name,
    _text,
    generate_excel,
    generate_markdown_table,
    _launch_browser,
    _close_browser,
    _wait_list_page,
    _wait_detail_loaded,
    _collect_on_page,
    _get_total_pages,
    _get_current_page,
    _go_to_page,
    _expand_all_panels,
    _get_table_value,
    _get_table_values,
    _get_panel_element,
    _get_panel_text,
    _get_panel_values,
    _detect_trial_category,
    _detect_period,
    _extract_clinical_institutions,
    _extract_enrollment,
    _extract_blood_sampling_duration,
    _open_detail_and_get_page,
    _scrape_detail,
    _collect_registrations,
    _is_chinese,
    _split_text_runs,
    _display_width,
    _safe_filename,
)


class TestGetSourceName:
    def test_returns_cde(self):
        assert get_source_name() == "CDE"


class TestNormalizeText:
    def test_basic_text(self):
        assert _normalize_text("  test  ") == "test"
        
    def test_multiple_spaces(self):
        assert _normalize_text("test   value") == "test value"
        
    def test_newlines_and_tabs(self):
        assert _normalize_text("test\n\tvalue") == "test value"
        
    def test_empty_string(self):
        assert _normalize_text("") == ""
        
    def test_none_value(self):
        assert _normalize_text(None) == ""
        
    def test_numeric_value(self):
        assert _normalize_text(123) == "123"


class TestExtractNumberOnly:
    def test_simple_number(self):
        assert _extract_number_only("100") == "100"
        
    def test_total_pattern(self):
        assert _extract_number_only("总人数100例") == "100"
        
    def test_total_enrollment_pattern(self):
        assert _extract_number_only("总入组人数50") == "50"
        
    def test_domestic_foreign_sum(self):
        assert _extract_number_only("国内30例，国外20例") == "50"
        
    def test_empty_string(self):
        assert _extract_number_only("") == ""
        
    def test_no_numbers(self):
        assert _extract_number_only("无数字") == ""


class TestCleanDrugName:
    def test_basic_name(self):
        assert _clean_drug_name("metformin") == "metformin"
        
    def test_remove_alias_colon(self):
        assert _clean_drug_name("metformin 曾用名:二甲双胍") == "metformin"
        
    def test_remove_alias_chinese_colon(self):
        assert _clean_drug_name("metformin 曾用名：二甲双胍") == "metformin"
        
    def test_whitespace_handling(self):
        assert _clean_drug_name("  metformin  ") == "metformin"
        
    def test_empty_string(self):
        assert _clean_drug_name("") == ""


class TestIsChinese:
    def test_chinese_character(self):
        assert _is_chinese("中") == True
        
    def test_english_character(self):
        assert _is_chinese("a") == False
        
    def test_number(self):
        assert _is_chinese("1") == False


class TestSplitTextRuns:
    def test_chinese_only(self):
        runs = _split_text_runs("中文测试")
        assert len(runs) == 1
        assert runs[0][1] == "zh"
        
    def test_english_only(self):
        runs = _split_text_runs("English test")
        assert len(runs) == 1
        assert runs[0][1] == "en"
        
    def test_mixed_text(self):
        runs = _split_text_runs("测试test测试")
        assert len(runs) == 3
        assert runs[0][1] == "zh"
        assert runs[1][1] == "en"
        assert runs[2][1] == "zh"
        
    def test_empty_string(self):
        assert _split_text_runs("") == []


class TestDisplayWidth:
    def test_english_width(self):
        assert _display_width("test") == 4
        
    def test_chinese_width(self):
        assert _display_width("测试") == 4
        
    def test_mixed_width(self):
        assert _display_width("test测试") == 8


class TestSafeFilename:
    def test_normal_name(self):
        assert _safe_filename("test_file") == "test_file"
        
    def test_illegal_chars(self):
        result = _safe_filename('test<>:"/\\|?*file')
        assert "<" not in result
        assert ">" not in result
        assert ":" not in result
        assert '"' not in result
        assert "/" not in result
        assert "\\" not in result
        assert "|" not in result
        assert "?" not in result
        assert "*" not in result
        
    def test_empty_string(self):
        assert _safe_filename("") == "临床试验公示结果"


class TestGenerateMarkdownTable:
    def test_empty_records(self):
        result = generate_markdown_table([])
        assert result == "暂无 CDE 临床试验数据"
        
    def test_single_record(self):
        records = [{
            "reg_no": "CTR20240001",
            "drug_name": "Test Drug",
            "applicant_name": "Test Company",
            "trial_status": "进行中",
            "first_public_date": "2024-01-01",
            "trial_category": "空腹",
            "period": "2周期",
            "clinical_institution": "Test Hospital",
            "planned_enrollment": "50",
        }]
        result = generate_markdown_table(records)
        assert "| 序号 |" in result
        assert "CTR20240001" in result
        assert "Test Drug" in result
        
    def test_max_rows_limit(self):
        records = [{"reg_no": f"CTR2024000{i}"} for i in range(25)]
        result = generate_markdown_table(records, max_rows=10)
        assert "共 25 条记录" in result
        assert "显示前 10 条" in result


class TestGenerateExcel:
    @pytest.fixture
    def sample_records(self):
        return [
            {
                "reg_no": "CTR20240001",
                "drug_name": "Test Drug",
                "specification": "100mg",
                "applicant_name": "Test Company",
                "trial_status": "进行中",
                "first_public_date": "2024-01-01",
                "protocol_no": "PROT-001",
                "trial_category": "空腹",
                "period": "2周期",
                "clinical_institution": "Test Hospital",
                "planned_enrollment": "50",
                "actual_enrollment": "48",
                "blood_sampling_duration": "24",
            }
        ]
        
    def test_empty_records(self):
        result = generate_excel("test", [])
        assert result == ""
        
    def test_generate_success(self, sample_records, tmp_path):
        output_dir = str(tmp_path)
        result = generate_excel("test_drug", sample_records, output_dir=output_dir)
        
        assert result != ""
        assert result.endswith(".xlsx")
        assert Path(result).exists()
        
    def test_filename_sanitization(self, sample_records, tmp_path):
        output_dir = str(tmp_path)
        result = generate_excel('test<>drug', sample_records, output_dir=output_dir)
        
        assert "<" not in result
        assert ">" not in result


class TestTextHelper:
    @pytest.mark.asyncio
    async def test_text_extraction(self):
        mock_element = AsyncMock()
        mock_element.inner_text = AsyncMock(return_value="  test text  ")
        
        result = await _text(mock_element)
        assert result == "  test text  "


class TestBrowserLifecycle:
    @pytest.mark.asyncio
    async def test_close_browser_handles_none(self):
        await _close_browser(None, None)
        
    @pytest.mark.asyncio
    async def test_close_browser_handles_exception(self):
        mock_browser = AsyncMock()
        mock_browser.close = AsyncMock(side_effect=Exception("Test error"))
        mock_pw_manager = AsyncMock()
        mock_pw_manager.__aexit__ = AsyncMock(side_effect=Exception("Test error"))
        
        await _close_browser(mock_browser, mock_pw_manager)


class TestListPageParsing:
    @pytest.fixture
    def mock_page(self):
        page = AsyncMock()
        page.query_selector_all = AsyncMock()
        page.evaluate = AsyncMock()
        page.title = AsyncMock()
        return page
        
    @pytest.mark.asyncio
    async def test_collect_on_page(self, mock_page):
        mock_link1 = AsyncMock()
        mock_link1.inner_text = AsyncMock(return_value="CTR20240001")
        mock_link1.get_attribute = AsyncMock(return_value="row_1")
        
        mock_link2 = AsyncMock()
        mock_link2.inner_text = AsyncMock(return_value="CTR20240002")
        mock_link2.get_attribute = AsyncMock(return_value="row_2")
        
        mock_page.query_selector_all = AsyncMock(return_value=[mock_link1, mock_link2])
        
        records = await _collect_on_page(mock_page, 1)
        
        assert len(records) == 2
        assert records[0]["reg_no"] == "CTR20240001"
        assert records[0]["page_num"] == 1
        
    @pytest.mark.asyncio
    async def test_collect_on_page_dedup(self, mock_page):
        mock_link = AsyncMock()
        mock_link.inner_text = AsyncMock(return_value="CTR20240001")
        mock_link.get_attribute = AsyncMock(return_value="row_1")
        
        mock_page.query_selector_all = AsyncMock(return_value=[mock_link, mock_link])
        
        records = await _collect_on_page(mock_page, 1)
        
        assert len(records) == 1
        
    @pytest.mark.asyncio
    async def test_get_total_pages(self, mock_page):
        mock_i1 = AsyncMock()
        mock_i1.inner_text = AsyncMock(return_value="1")
        mock_i2 = AsyncMock()
        mock_i2.inner_text = AsyncMock(return_value="5")
        
        mock_page.query_selector_all = AsyncMock(return_value=[mock_i1, mock_i2])
        
        result = await _get_total_pages(mock_page)
        assert result == 5
        
    @pytest.mark.asyncio
    async def test_get_total_pages_fallback(self, mock_page):
        mock_page.query_selector_all = AsyncMock(return_value=[])
        
        result = await _get_total_pages(mock_page)
        assert result == 1
        
    @pytest.mark.asyncio
    async def test_get_current_page(self, mock_page):
        mock_i = AsyncMock()
        mock_i.inner_text = AsyncMock(return_value="3")
        
        mock_page.query_selector = AsyncMock(return_value=mock_i)
        
        result = await _get_current_page(mock_page)
        assert result == 3


class TestDetailPageParsing:
    @pytest.fixture
    def mock_page(self):
        page = AsyncMock()
        page.query_selector_all = AsyncMock()
        page.query_selector = AsyncMock()
        page.evaluate = AsyncMock()
        return page
        
    @pytest.mark.asyncio
    async def test_get_table_value(self, mock_page):
        mock_elem = AsyncMock()
        mock_elem.inner_text = AsyncMock(return_value="test value")
        mock_page.query_selector_all = AsyncMock(return_value=[mock_elem])
        
        result = await _get_table_value(mock_page, "药物名称")
        assert result == "test value"
        
    @pytest.mark.asyncio
    async def test_get_table_value_empty(self, mock_page):
        mock_page.query_selector_all = AsyncMock(return_value=[])
        
        result = await _get_table_value(mock_page, "不存在字段")
        assert result == ""
        
    @pytest.mark.asyncio
    async def test_get_table_values(self, mock_page):
        mock_elem1 = AsyncMock()
        mock_elem1.inner_text = AsyncMock(return_value="value1")
        mock_elem2 = AsyncMock()
        mock_elem2.inner_text = AsyncMock(return_value="value2")
        
        mock_page.query_selector_all = AsyncMock(return_value=[mock_elem1, mock_elem2])
        
        result = await _get_table_values(mock_page, "单位名称")
        assert result == ["value1", "value2"]


class TestTrialCategoryDetection:
    @pytest.fixture
    def mock_page(self):
        page = AsyncMock()
        return page
        
    @pytest.mark.asyncio
    async def test_detect_fasting(self, mock_page):
        async def mock_table_value(page, label):
            if "题目" in label:
                return "空腹生物等效性试验"
            return ""
            
        async def mock_panel_text(page, heading):
            return ""
            
        with patch("sources.cde._get_table_value", side_effect=mock_table_value):
            with patch("sources.cde._get_panel_text", side_effect=mock_panel_text):
                result = await _detect_trial_category(mock_page)
                assert result == "空腹"
                
    @pytest.mark.asyncio
    async def test_detect_fed(self, mock_page):
        async def mock_table_value(page, label):
            if "题目" in label:
                return "餐后生物等效性试验"
            return ""
            
        async def mock_panel_text(page, heading):
            return ""
            
        with patch("sources.cde._get_table_value", side_effect=mock_table_value):
            with patch("sources.cde._get_panel_text", side_effect=mock_panel_text):
                result = await _detect_trial_category(mock_page)
                assert result == "餐后"
                
    @pytest.mark.asyncio
    async def test_detect_both(self, mock_page):
        async def mock_table_value(page, label):
            if "题目" in label:
                return "空腹/餐后生物等效性试验"
            return ""
            
        async def mock_panel_text(page, heading):
            return ""
            
        with patch("sources.cde._get_table_value", side_effect=mock_table_value):
            with patch("sources.cde._get_panel_text", side_effect=mock_panel_text):
                result = await _detect_trial_category(mock_page)
                assert result == "空腹/餐后"


class TestPeriodDetection:
    @pytest.fixture
    def mock_page(self):
        page = AsyncMock()
        return page
        
    @pytest.mark.asyncio
    async def test_detect_2_period(self, mock_page):
        async def mock_panel_text(page, heading):
            if "信息" in heading or "分组" in heading:
                return "两周期交叉设计"
            return ""
            
        async def mock_table_value(page, label):
            return ""
            
        with patch("sources.cde._get_panel_text", side_effect=mock_panel_text):
            with patch("sources.cde._get_table_value", side_effect=mock_table_value):
                result = await _detect_period(mock_page)
                assert result == "2周期"
                
    @pytest.mark.asyncio
    async def test_detect_4_period(self, mock_page):
        async def mock_panel_text(page, heading):
            if "信息" in heading or "分组" in heading:
                return "四周期完全重复设计"
            return ""
            
        async def mock_table_value(page, label):
            return ""
            
        with patch("sources.cde._get_panel_text", side_effect=mock_panel_text):
            with patch("sources.cde._get_table_value", side_effect=mock_table_value):
                result = await _detect_period(mock_page)
                assert result == "4周期"


class TestBloodSamplingDuration:
    @pytest.fixture
    def mock_page(self):
        page = AsyncMock()
        return page
        
    @pytest.mark.asyncio
    async def test_extract_duration_range(self, mock_page):
        async def mock_table_value(page, label):
            return "采血时间0-24小时"
            
        with patch("sources.cde._get_table_value", side_effect=mock_table_value):
            result = await _extract_blood_sampling_duration(mock_page)
            assert result == "24"
            
    @pytest.mark.asyncio
    async def test_extract_duration_single(self, mock_page):
        async def mock_table_value(page, label):
            return "采血至72h"
            
        with patch("sources.cde._get_table_value", side_effect=mock_table_value):
            result = await _extract_blood_sampling_duration(mock_page)
            assert result == "72"


class TestQueryAsync:
    @pytest.mark.asyncio
    async def test_query_error_on_browser_failure(self):
        with patch("sources.cde._collect_registrations") as mock_collect:
            mock_collect.side_effect = Exception("Browser failed")
            
            result = await query("test_drug")
            
            assert result["status"] == "error"
            assert result["drug_name"] == "test_drug"
            assert result["source"] == "CDE"
            assert "Browser failed" in result["note"]
            
    @pytest.mark.asyncio
    async def test_query_not_found(self):
        with patch("sources.cde._collect_registrations") as mock_collect:
            mock_collect.return_value = []
            
            result = await query("nonexistent_drug")
            
            assert result["status"] == "not_found"
            assert result["drug_name"] == "nonexistent_drug"
            assert "未搜索到" in result["note"]
            
    @pytest.mark.asyncio
    async def test_query_success(self):
        mock_records = [
            {
                "reg_no": "CTR20240001",
                "drug_name": "test_drug",
                "applicant_name": "Test Company",
            }
        ]
        
        with patch("sources.cde._collect_registrations") as mock_collect:
            mock_collect.return_value = mock_records
            with patch("sources.cde.generate_markdown_table") as mock_md:
                mock_md.return_value = "| test |"
                with patch("sources.cde.generate_excel") as mock_excel:
                    mock_excel.return_value = "/path/to/excel.xlsx"
                    
                    result = await query("test_drug")
                    
                    assert result["status"] == "success"
                    assert result["total_count"] == 1
                    assert result["registrations"] == mock_records
                    
    @pytest.mark.asyncio
    async def test_query_no_report(self):
        mock_records = [{"reg_no": "CTR20240001"}]
        
        with patch("sources.cde._collect_registrations") as mock_collect:
            mock_collect.return_value = mock_records
            with patch("sources.cde.generate_markdown_table") as mock_md:
                mock_md.return_value = "| test |"
                
                result = await query("test_drug", generate_report=False)
                
                assert result["status"] == "success"
                assert "excel_path" not in result


class TestQuerySync:
    def test_query_sync_success(self):
        mock_result = {
            "status": "success",
            "drug_name": "test_drug",
            "source": "CDE",
        }
        
        with patch("sources.cde.query") as mock_query:
            mock_query.return_value = AsyncMock(return_value=mock_result)
            
            async def async_return():
                return mock_result
            mock_query.return_value = async_return()
            
            with patch("asyncio.new_event_loop") as mock_loop:
                mock_loop.return_value.run_until_complete.return_value = mock_result
                
                result = query_sync("test_drug")
                
                assert result["status"] == "success"


class TestNetworkErrorHandling:
    @pytest.mark.asyncio
    async def test_timeout_handling(self):
        from playwright.async_api import TimeoutError as PwTimeoutError
        
        with patch("sources.cde._launch_browser") as mock_launch:
            mock_launch.side_effect = PwTimeoutError("Page load timeout")
            
            result = await query("test_drug")
            
            assert result["status"] == "error"
            assert "timeout" in result["note"].lower() or "异常" in result["note"]
            
    @pytest.mark.asyncio
    async def test_connection_error(self):
        with patch("sources.cde._launch_browser") as mock_launch:
            mock_launch.side_effect = ConnectionError("Network unreachable")
            
            result = await query("test_drug")
            
            assert result["status"] == "error"


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_cde_query(self):
        pytest.skip("Integration test - requires Playwright browser")
        result = await query("metformin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "CDE"
        if result["status"] == "success":
            assert "registrations" in result
