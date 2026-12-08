"""Offline CDE acquisition failures must never become negative drug findings."""
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from sources import cde_yzxpj as cde


ZERO = "<html><p>未查询到相关记录</p></html>"


def table(drug="华法林钠片", malformed=False):
    bad_row = "<tr><td>2</td><td>missing drug and date</td></tr>" if malformed else ""
    return (
        "<table><tr><th>序号</th><th>受理号</th><th>药品名称</th><th>进入中心时间</th></tr>"
        f"<tr><td>1</td><td>CYHB123456</td><td>{drug}</td><td>2026-01-01</td></tr>{bad_row}</table>"
    )


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    monkeypatch.setattr("sources.force_persist.force_persist", Mock())
    monkeypatch.setattr(cde, "_HAS_BROWSER", False)
    monkeypatch.setattr(cde, "_browser_tool", None)
    monkeypatch.setattr(cde, "HTTP_POOL_AVAILABLE", True)
    client = Mock(post=AsyncMock(side_effect=httpx.ConnectError("offline fallback")))
    monkeypatch.setattr(cde, "get_http_client", AsyncMock(return_value=client), raising=False)
    return client


def http_pages(client, content, status=200, second=None, second_status=None):
    bodies = [content, content if second is None else second]
    codes = [status, status if second_status is None else second_status]
    client.post.side_effect = [httpx.Response(code, text=body, request=httpx.Request("POST", url))
                               for code, body, url in zip(codes, bodies, (cde.PASSED_URL, cde.TASK_URL))]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 500])
async def test_http_failure_preserves_status_body_query_and_both_pages(offline_only, status):
    # Even a body containing a zero-result string cannot override HTTP failure.
    http_pages(offline_only, ZERO, status)
    result = await cde.query("华法林钠")
    assert result["status"] == "error"
    assert result["total_count"] == 0
    assert offline_only.post.await_count == 2
    pages = result["attempts"][0]["pages"]
    assert all(p["http_status"] == status and p["response_content"] == ZERO for p in pages)
    assert all(p["error_type"] == "HTTPStatusError" and p["query"] == "华法林钠" for p in pages)
    assert result["query_context"]["page_urls"] == [cde.PASSED_URL, cde.TASK_URL]


@pytest.mark.asyncio
@pytest.mark.parametrize("content,expected", [
    (ZERO, "not_found"),
    ("<p>No results found</p>", "not_found"),
    ("<div>共 0 条</div>", "not_found"),
    ("<p>未找到相关记录。</p>", "not_found"),
    ("<p>暂无数据</p>", "not_found"),
    ("", "error"),
    ("<html><h1>Maintenance</h1></html>", "error"),
    ("<p>验证码</p><p>未查询到相关记录</p>", "error"),
    ("<p>若未查询到相关记录，请重试。</p>", "error"),
    ("<script>no results found</script><h1>Loading</h1>", "error"),
    ("<div><script>no results found</script></div><h1>Loading</h1>", "error"),
    ("<!--<p>No results found</p>--><h1>Loading</h1>", "error"),
    (f"<script>{table()}</script><h1>Loading</h1>", "error"),
    (table("阿司匹林片"), "partial"),
    (table(), "success"),
    (table(malformed=True), "partial"),
], ids=["explicit-cn", "explicit-en", "explicit-count", "explicit-found-zero", "explicit-no-data", "empty", "unknown", "blocked", "conditional",
        "hidden-template", "nested-hidden-template", "commented-zero", "script-records", "unmatched-list", "matched-list", "damaged-list"])
async def test_http_response_requires_explicit_negative_or_valid_records(offline_only, content, expected):
    http_pages(offline_only, content)
    result = await cde.query("华法林钠")
    assert result["status"] == expected
    assert result["coverage"]["pagination_complete"] is False
    assert result["coverage"]["product_identity_verified"] is False
    if expected == "not_found":
        assert result["coverage"]["page_statuses"] == ["not_found", "not_found"]


@pytest.mark.asyncio
async def test_one_matching_http_page_and_failed_other_page_is_partial(offline_only):
    http_pages(offline_only, table(), second="service unavailable", second_status=500)
    result = await cde.query("华法林钠")
    assert result["status"] == "partial"
    assert result["total_passed"] == 1 and result["total_tasks"] == 0
    assert result["coverage"]["page_statuses"] == ["success", "error"]
    assert result["attempts"][0]["pages"][1]["http_status"] == 500


def enable_mcp(monkeypatch, response=None, error=None):
    browser = AsyncMock(return_value=response, side_effect=error)
    monkeypatch.setattr(cde, "_HAS_BROWSER", True)
    monkeypatch.setattr(cde, "_browser_tool", browser)
    return browser


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [
    None, [], {}, ["bad", "bad"], [{"content": ZERO}],
    [{"content": ZERO}] * 3,
    [{"isError": True, "content": "denied"}] * 2,
    [{"content": ""}] * 2,
    [{"content": {"text": ZERO}}] * 2,
    [{"isError": None, "content": ZERO}] * 2,
    [{"isError": 0, "content": ZERO}] * 2,
    [{"isError": [], "content": ZERO}] * 2,
], ids=["none", "empty-list", "dict", "bad-items", "missing-page", "extra-page", "tool-errors", "empty-content", "bad-content",
        "null-error-flag", "numeric-error-flag", "list-error-flag"])
async def test_mcp_invalid_acquisition_is_error_and_fallback_keeps_original(offline_only, monkeypatch, response):
    enable_mcp(monkeypatch, response)
    result = await cde.query("华法林钠")
    assert result["status"] == "error"
    assert result["attempts"][0]["method"] == "mcp"
    assert result["attempts"][0]["raw_response"] == response
    assert all(p["status"] == "error" for p in result["attempts"][0]["pages"])
    assert result["attempts"][1]["method"] == "httpx"
    assert offline_only.post.await_count == 2


@pytest.mark.asyncio
async def test_mcp_exception_preserved_even_when_http_explicitly_finds_zero(offline_only, monkeypatch):
    enable_mcp(monkeypatch, error=RuntimeError("tool unavailable"))
    http_pages(offline_only, ZERO)
    result = await cde.query("华法林钠")
    assert result["status"] == "not_found"
    assert result["attempts"][0]["error_type"] == "RuntimeError"
    assert result["attempts"][0]["error_detail"] == "tool unavailable"
    assert result["coverage"]["method"] == "httpx"
    assert result["coverage"]["page_statuses"] == ["not_found", "not_found"]


@pytest.mark.asyncio
async def test_mcp_explicit_zero_needs_both_pages_and_does_not_fallback(offline_only, monkeypatch):
    enable_mcp(monkeypatch, [{"isError": False, "content": ZERO}, {"content": [{"type": "text", "text": "No results found"}]}])
    result = await cde.query("华法林钠")
    assert result["status"] == "not_found"
    offline_only.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_mcp_matching_page_plus_tool_error_keeps_records_and_partial(offline_only, monkeypatch):
    response = [{"content": table()}, {"isError": True, "content": "upstream error"}]
    enable_mcp(monkeypatch, response)
    result = await cde.query("华法林钠")
    assert result["status"] == "partial"
    assert result["total_count"] == 1
    assert result["attempts"][0]["raw_response"] == response
    assert result["coverage"]["page_statuses"] == ["success", "error"]
    offline_only.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_mcp_markdown_table_is_usable_but_unmatched_list_is_not_negative(offline_only, monkeypatch):
    content = "|序号|受理号|药品名称|进入中心时间|\n|---|---|---|---|\n|1|CYHB123456|华法林钠片|2026-01-01|"
    enable_mcp(monkeypatch, [{"content": content}, {"content": ZERO}])
    result = await cde.query("华法林钠")
    assert result["status"] == "success" and result["total_passed"] == 1
    offline_only.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_mcp_no_match_in_valid_list_stays_partial(offline_only, monkeypatch):
    enable_mcp(monkeypatch, [{"content": table("阿司匹林片")}, {"content": ZERO}])
    result = await cde.query("华法林钠")
    assert result["status"] == "partial" and result["total_count"] == 0
    offline_only.post.assert_not_awaited()
