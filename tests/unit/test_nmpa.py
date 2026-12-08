"""
Unit tests for sources/nmpa.py - NMPA data source module.

Test coverage:
- get_source_name
- _normalize_text
- _extract_approval_info
- _parse_api_response
- query with empty drug name
- query with NMPA disabled
- query with Playwright unavailable
- query success / not_found / error (mocked Playwright)
- _random_delay / _pick_user_agent / _pick_viewport
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import asyncio

from sources.nmpa import (
    query,
    get_source_name,
    _normalize_text,
    _extract_approval_info,
    _parse_api_response,
    _random_delay,
    _pick_user_agent,
    _pick_viewport,
    NMPASource,
    NMPA_SEARCH_URL,
    NMPA_SEARCH_RESULT_URL,
    NMPA_API_URL,
    NMPA_CATEGORY_IDS,
    PAGE_TIMEOUT,
    SEARCH_TIMEOUT,
    MAX_RESULTS,
    USER_AGENTS,
    VIEWPORTS,
)


class TestGetSourceName:
    def test_returns_nmpa(self):
        assert get_source_name() == "NMPA"

    def test_instance_method(self):
        source = NMPASource()
        assert source.get_source_name() == "NMPA"


class TestNormalizeText:
    def test_basic(self):
        assert _normalize_text("hello world") == "hello world"

    def test_whitespace(self):
        assert _normalize_text("  hello   world  ") == "hello world"

    def test_tabs_and_newlines(self):
        assert _normalize_text("hello\t\nworld") == "hello world"

    def test_empty(self):
        assert _normalize_text("") == ""

    def test_none_like(self):
        assert _normalize_text(None) == ""

    def test_chinese(self):
        assert _normalize_text("  阿卡波糖片  ") == "阿卡波糖片"


class TestExtractApprovalInfo:
    def test_standard_fields(self):
        record = {
            "NAME": "阿卡波糖片",
            "APPROVAL_NUMBER": "国药准字H20063188",
            "MANUFACTURER": "杭州中美华东制药有限公司",
            "DOSAGE_FORM": "片剂",
            "SPECIFICATION": "50mg",
            "REGISTRATION_CATEGORY": "化学药品",
            "MARKETING_AUTH_HOLDER": "华东医药",
            "APPROVAL_DATE": "2020-01-15",
        }
        result = _extract_approval_info(record)
        assert result["药品名称"] == "阿卡波糖片"
        assert result["批准文号"] == "国药准字H20063188"
        assert result["生产企业"] == "杭州中美华东制药有限公司"
        assert result["剂型"] == "片剂"
        assert result["规格"] == "50mg"
        assert result["注册分类"] == "化学药品"
        assert result["上市许可持有人"] == "华东医药"
        assert result["批准日期"] == "2020-01-15"

    def test_alternate_keys(self):
        record = {
            "name": "二甲双胍片",
            "approvalNumber": "国药准字H20023371",
            "manufacturer": "中美上海施贵宝",
            "dosageForm": "片剂",
            "specification": "0.5g",
        }
        result = _extract_approval_info(record)
        assert result["药品名称"] == "二甲双胍片"
        assert result["批准文号"] == "国药准字H20023371"
        assert result["生产企业"] == "中美上海施贵宝"

    def test_empty_record(self):
        result = _extract_approval_info({})
        assert result == {}

    def test_empty_values_skipped(self):
        record = {
            "NAME": "测试药品",
            "APPROVAL_NUMBER": "",
            "MANUFACTURER": None,
        }
        result = _extract_approval_info(record)
        assert "药品名称" in result
        assert "批准文号" not in result
        assert "生产企业" not in result

    def test_chinese_keys(self):
        record = {
            "药品名称": "阿莫西林胶囊",
            "批准文号": "国药准字H13023964",
            "剂型": "胶囊剂",
        }
        result = _extract_approval_info(record)
        assert result["药品名称"] == "阿莫西林胶囊"
        assert result["批准文号"] == "国药准字H13023964"
        assert result["剂型"] == "胶囊剂"


class TestParseApiResponse:
    def test_standard_response(self):
        api_data = {
            "data": {
                "list": [
                    {
                        "NAME": "阿卡波糖片",
                        "APPROVAL_NUMBER": "国药准字H20063188",
                        "MANUFACTURER": "杭州中美华东制药",
                        "DOSAGE_FORM": "片剂",
                        "SPECIFICATION": "50mg",
                    },
                    {
                        "NAME": "阿卡波糖胶囊",
                        "APPROVAL_NUMBER": "国药准字H20050665",
                        "MANUFACTURER": "四川绿叶制药",
                        "DOSAGE_FORM": "胶囊剂",
                    },
                ]
            }
        }
        results = _parse_api_response(api_data)
        assert len(results) == 2
        assert results[0]["药品名称"] == "阿卡波糖片"
        assert results[1]["药品名称"] == "阿卡波糖胶囊"

    def test_items_key(self):
        api_data = {
            "data": {
                "items": [
                    {"NAME": "测试药品", "APPROVAL_NUMBER": "国药准字H12345678"},
                ]
            }
        }
        results = _parse_api_response(api_data)
        assert len(results) == 1

    def test_records_key(self):
        api_data = {
            "data": {
                "records": [
                    {"NAME": "测试药品", "APPROVAL_NUMBER": "国药准字H12345678"},
                ]
            }
        }
        results = _parse_api_response(api_data)
        assert len(results) == 1

    def test_data_as_list(self):
        api_data = {
            "data": [
                {"NAME": "测试药品", "APPROVAL_NUMBER": "国药准字H12345678"},
            ]
        }
        results = _parse_api_response(api_data)
        assert len(results) == 1

    def test_empty_data(self):
        results = _parse_api_response({"data": {"list": []}})
        assert results == []

    def test_no_data_key(self):
        results = _parse_api_response({})
        assert results == []

    def test_malformed_item_skipped(self):
        api_data = {
            "data": {
                "list": [
                    "not a dict",
                    {"NAME": "有效药品", "APPROVAL_NUMBER": "国药准字H12345678"},
                ]
            }
        }
        results = _parse_api_response(api_data)
        assert len(results) == 1
        assert results[0]["药品名称"] == "有效药品"

    def test_exception_handling(self):
        results = _parse_api_response(None)
        assert results == []


class TestQueryEmptyDrugName:
    @pytest.mark.asyncio
    async def test_empty_string(self):
        result = await query("")
        assert result["status"] == "error"
        assert result["source"] == "NMPA"
        assert "不能为空" in result["error_message"]

    @pytest.mark.asyncio
    async def test_whitespace_only(self):
        result = await query("   ")
        assert result["status"] == "error"
        assert "不能为空" in result["error_message"]


class TestQueryNmpaDisabled:
    @pytest.mark.asyncio
    async def test_disabled(self):
        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = False
            result = await query("metformin")
            assert result["status"] == "error"
            assert result["source"] == "NMPA"
            assert "禁用" in result["error_message"]


class TestQueryPlaywrightUnavailable:
    @pytest.mark.asyncio
    async def test_no_playwright(self):
        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", False):
                result = await query("metformin")
                assert result["status"] == "error"
                assert "Playwright" in result["error_message"]


class TestQuerySuccess:
    @pytest.mark.asyncio
    async def test_success_via_playwright(self):
        mock_result = {
            "status": "success",
            "drug_name": "metformin",
            "source": "NMPA",
            "total_count": 1,
            "approvals": [{"药品名称": "二甲双胍片", "批准文号": "国药准字H20023371"}],
            "query_time": "2026-05-26T10:00:00",
            "search_url": "https://www.nmpa.gov.cn/datasearch/search-result.html",
        }

        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", True):
                with patch("sources.nmpa.BROWSER_POOL_AVAILABLE", False):
                    with patch("sources.nmpa._search_via_playwright", new_callable=AsyncMock) as mock_search:
                        mock_search.return_value = mock_result
                        result = await query("metformin")
                        assert result["status"] == "success"
                        assert result["total_count"] == 1
                        assert len(result["approvals"]) == 1

    @pytest.mark.asyncio
    async def test_success_via_browser_pool(self):
        mock_result = {
            "status": "success",
            "drug_name": "metformin",
            "source": "NMPA",
            "total_count": 2,
            "approvals": [
                {"药品名称": "二甲双胍片", "批准文号": "国药准字H20023371"},
                {"药品名称": "二甲双胍缓释片", "批准文号": "国药准字H20041966"},
            ],
        }

        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", True):
                with patch("sources.nmpa.BROWSER_POOL_AVAILABLE", True):
                    with patch("sources.nmpa._search_via_browser_pool", new_callable=AsyncMock) as mock_search:
                        mock_search.return_value = mock_result
                        result = await query("metformin")
                        assert result["status"] == "success"
                        assert result["total_count"] == 2


class TestQueryNotFound:
    @pytest.mark.asyncio
    async def test_not_found(self):
        mock_result = {
            "status": "not_found",
            "drug_name": "nonexistent_drug_xyz",
            "source": "NMPA",
            "total_count": 0,
            "approvals": [],
            "note": "NMPA数据库中未找到匹配的药品记录",
        }

        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", True):
                with patch("sources.nmpa.BROWSER_POOL_AVAILABLE", False):
                    with patch("sources.nmpa._search_via_playwright", new_callable=AsyncMock) as mock_search:
                        mock_search.return_value = mock_result
                        result = await query("nonexistent_drug_xyz")
                        assert result["status"] == "not_found"
                        assert result["total_count"] == 0


class TestQueryError:
    @pytest.mark.asyncio
    async def test_timeout_error(self):
        mock_result = {
            "status": "error",
            "drug_name": "metformin",
            "source": "NMPA",
            "error_message": "NMPA查询超时",
            "error_type": "timeout",
        }

        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", True):
                with patch("sources.nmpa.BROWSER_POOL_AVAILABLE", False):
                    with patch("sources.nmpa._search_via_playwright", new_callable=AsyncMock) as mock_search:
                        mock_search.return_value = mock_result
                        result = await query("metformin")
                        assert result["status"] == "error"
                        assert "超时" in result["error_message"]


class TestHelperFunctions:
    def test_random_delay_range(self):
        for _ in range(100):
            delay = _random_delay(1.0, 3.0)
            assert 1.0 <= delay <= 3.0

    def test_pick_user_agent(self):
        ua = _pick_user_agent()
        assert ua in USER_AGENTS
        assert "Mozilla" in ua

    def test_pick_viewport(self):
        vp = _pick_viewport()
        assert vp in VIEWPORTS
        assert "width" in vp
        assert "height" in vp


class TestConstants:
    def test_urls(self):
        assert "nmpa.gov.cn" in NMPA_SEARCH_URL
        assert "nmpa.gov.cn" in NMPA_SEARCH_RESULT_URL
        assert "nmpa.gov.cn" in NMPA_API_URL

    def test_category_ids(self):
        assert "yp_domestic" in NMPA_CATEGORY_IDS
        assert "yp_import" in NMPA_CATEGORY_IDS
        assert "yp_chinese" in NMPA_CATEGORY_IDS

    def test_timeouts(self):
        assert PAGE_TIMEOUT > 0
        assert SEARCH_TIMEOUT > 0
        assert MAX_RESULTS > 0

    def test_user_agents_not_empty(self):
        assert len(USER_AGENTS) > 0

    def test_viewports_not_empty(self):
        assert len(VIEWPORTS) > 0


class TestBaseDataSourceContract:
    @pytest.mark.asyncio
    async def test_result_has_required_fields(self):
        mock_result = {
            "status": "success",
            "drug_name": "metformin",
            "source": "NMPA",
            "total_count": 1,
            "approvals": [],
        }

        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = True
            with patch("sources.nmpa.PLAYWRIGHT_AVAILABLE", True):
                with patch("sources.nmpa.BROWSER_POOL_AVAILABLE", False):
                    with patch("sources.nmpa._search_via_playwright", new_callable=AsyncMock) as mock_search:
                        mock_search.return_value = mock_result
                        result = await query("metformin")
                        assert "status" in result
                        assert "drug_name" in result
                        assert "source" in result
                        assert result["source"] == "NMPA"
                        assert result["status"] in ("success", "not_found", "error")

    @pytest.mark.asyncio
    async def test_error_result_format(self):
        with patch("sources.nmpa.config") as mock_config:
            mock_config.ENABLE_NMPA = False
            result = await query("metformin")
            assert result["status"] == "error"
            assert result["drug_name"] == "metformin"
            assert result["source"] == "NMPA"
