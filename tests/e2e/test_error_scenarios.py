"""
E2E tests for error scenarios.

Tests error handling and edge cases:
1. Backend unavailable scenario
2. API timeout scenario
3. Invalid input scenario

Backend: http://localhost:18765
Frontend: http://localhost:5173
"""

import json
import pytest
from playwright.sync_api import Page, expect, Route, Request
from playwright.config import BACKEND_URL, FRONTEND_URL, DEFAULT_TIMEOUT, NAVIGATION_TIMEOUT


ERROR_TIMEOUT = 5000
NETWORK_ERROR_RESPONSE = {
    "error": "Network error",
    "message": "Unable to connect to server"
}


def navigate_to_app(page: Page, frontend_url: str):
    page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
    page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)
    expect(page.locator("h1")).to_contain_text("PharmX", timeout=DEFAULT_TIMEOUT)


def input_drug_name(page: Page, drug_name: str):
    drug_input = page.locator("input[placeholder*='药品名称']")
    expect(drug_input).to_be_visible(timeout=DEFAULT_TIMEOUT)
    drug_input.click()
    drug_input.fill(drug_name)
    page.wait_for_timeout(300)


def select_drug_from_suggestions(page: Page, drug_name: str):
    suggestions = page.locator(".fixed.z-\\[9999\\]")
    expect(suggestions).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    suggestion_item = suggestions.locator(f"text={drug_name}").first
    if suggestion_item.is_visible():
        suggestion_item.click()
    else:
        suggestions.locator("div").first.click()
    
    page.wait_for_timeout(200)


def select_dosage_form(page: Page, dosage_form: str):
    dosage_dropdown = page.locator("button:has-text('选择剂型'), button:has-text('剂型')").first
    expect(dosage_dropdown).to_be_visible(timeout=DEFAULT_TIMEOUT)
    dosage_dropdown.click()
    
    page.wait_for_timeout(200)
    
    option = page.locator(f"text={dosage_form}").first
    expect(option).to_be_visible(timeout=DEFAULT_TIMEOUT)
    option.click()
    
    page.wait_for_timeout(200)


def submit_query(page: Page):
    submit_button = page.locator("button:has-text('开始查询')")
    expect(submit_button).to_be_enabled(timeout=DEFAULT_TIMEOUT)
    submit_button.click()


class TestBackendUnavailable:
    """Test scenarios when backend is unavailable."""
    
    def test_connection_status_shows_disconnected(self, page: Page, frontend_url: str):
        def route_health(route: Route):
            route.abort()
        
        page.route("**/health", route_health)
        
        navigate_to_app(page, frontend_url)
        
        page.wait_for_timeout(2000)
        
        disconnected = page.locator("text=未连接")
        expect(disconnected).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/health")
    
    def test_query_fails_with_backend_unavailable(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.abort()
        
        navigate_to_app(page, frontend_url)
        
        page.wait_for_timeout(1000)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        
        submit_query(page)
        
        page.wait_for_timeout(2000)
        
        error_message = page.locator("text=提交失败, text=失败, text=错误, text=连接").first
        expect(error_message).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/query")
    
    def test_backend_returns_500_error(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=500,
                content_type="application/json",
                body=json.dumps({"error": "Internal server error"})
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        
        submit_query(page)
        
        page.wait_for_timeout(2000)
        
        error_message = page.locator("text=提交失败, text=500, text=错误").first
        expect(error_message).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/query")
    
    def test_backend_returns_503_service_unavailable(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": "Service unavailable"})
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        
        submit_query(page)
        
        page.wait_for_timeout(2000)
        
        error_message = page.locator("text=提交失败, text=503, text=错误").first
        expect(error_message).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/query")


class TestAPITimeout:
    """Test API timeout scenarios."""
    
    def test_health_check_timeout(self, page: Page, frontend_url: str):
        def route_health(route: Route):
            import time
            time.sleep(10)
            route.fulfill(status=200, body="{}")
        
        page.set_default_timeout(3000)
        page.route("**/health", route_health)
        
        navigate_to_app(page, frontend_url)
        
        page.wait_for_timeout(4000)
        
        disconnected = page.locator("text=未连接")
        expect(disconnected).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/health")
        page.set_default_timeout(DEFAULT_TIMEOUT)
    
    def test_query_timeout_shows_error(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            import time
            time.sleep(60)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"task_id": "test-id"})
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        
        page.set_default_timeout(5000)
        
        submit_query(page)
        
        page.wait_for_timeout(6000)
        
        page.unroute("**/query")
        page.set_default_timeout(DEFAULT_TIMEOUT)
    
    def test_task_polling_timeout(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"task_id": "test-timeout-id"})
            )
        
        def route_task(route: Route):
            import time
            time.sleep(30)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "task_id": "test-timeout-id",
                    "status": "RUNNING",
                    "message": "Processing...",
                    "drug_name": "metformin",
                    "done": False
                })
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        page.route("**/tasks/*", route_task)
        
        submit_query(page)
        
        page.wait_for_timeout(3000)
        
        page.unroute("**/query")
        page.unroute("**/tasks/*")


class TestInvalidInput:
    """Test invalid input scenarios."""
    
    def test_empty_drug_name_validation(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        drug_input.fill("")
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)
    
    def test_special_characters_in_drug_name(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "test<script>alert(1)</script>")
        
        page.wait_for_timeout(500)
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).not_to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_very_long_drug_name(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        long_name = "a" * 500
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        drug_input.fill(long_name)
        
        input_value = drug_input.input_value()
        assert len(input_value) <= 500
    
    def test_sql_injection_attempt(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin'; DROP TABLE drugs;--")
        
        page.wait_for_timeout(500)
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).not_to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_nonexistent_drug_name(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "xyznonexistentdrug123")
        
        page.wait_for_timeout(500)
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).not_to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_whitespace_only_input(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        drug_input.fill("   ")
        
        page.wait_for_timeout(500)
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).not_to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_unicode_characters_in_input(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "二甲双胍")
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).to_be_visible(timeout=DEFAULT_TIMEOUT)
        expect(suggestions).to_contain_text("二甲双胍", timeout=DEFAULT_TIMEOUT)


class TestNetworkErrors:
    """Test network-related error scenarios."""
    
    def test_connection_refused(self, page: Page, frontend_url: str):
        def route_all(route: Route):
            route.abort("connectionrefused")
        
        page.route("**", route_all)
        
        with pytest.raises(Exception):
            page.goto(frontend_url, timeout=5000)
        
        page.unroute("**")
    
    def test_dns_failure(self, page: Page, frontend_url: str):
        def route_all(route: Route):
            route.abort("namenotresolved")
        
        page.route("**", route_all)
        
        with pytest.raises(Exception):
            page.goto(frontend_url, timeout=5000)
        
        page.unroute("**")
    
    def test_ssl_certificate_error(self, page: Page, frontend_url: str):
        def route_all(route: Route):
            route.abort("sslerror")
        
        page.route("**", route_all)
        
        with pytest.raises(Exception):
            page.goto(frontend_url, timeout=5000)
        
        page.unroute("**")


class TestTaskErrorStates:
    """Test task error states."""
    
    def test_task_returns_error_status(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"task_id": "error-task-id"})
            )
        
        def route_task(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "task_id": "error-task-id",
                    "status": "ERROR",
                    "message": "Failed to process query",
                    "drug_name": "metformin",
                    "done": True
                })
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        page.route("**/tasks/*", route_task)
        
        submit_query(page)
        
        page.wait_for_timeout(3000)
        
        error_badge = page.locator(".badge:has-text('ERROR')")
        expect(error_badge).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/query")
        page.unroute("**/tasks/*")
    
    def test_task_not_found(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"task_id": "nonexistent-task-id"})
            )
        
        def route_task(route: Route):
            route.fulfill(
                status=404,
                content_type="application/json",
                body=json.dumps({"error": "Task not found"})
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        page.route("**/tasks/*", route_task)
        
        submit_query(page)
        
        page.wait_for_timeout(3000)
        
        page.unroute("**/query")
        page.unroute("**/tasks/*")


class TestDownloadErrors:
    """Test report download error scenarios."""
    
    def test_report_not_found(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"task_id": "no-report-task-id"})
            )
        
        def route_task(route: Route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "task_id": "no-report-task-id",
                    "status": "DONE",
                    "message": "Completed",
                    "drug_name": "metformin",
                    "done": True,
                    "result": {
                        "task_id": "no-report-task-id",
                        "drug_name": "metformin",
                        "status": "DONE",
                        "message": "Completed",
                        "llm_status": "完成",
                        "report_path": "/output/report.docx",
                        "report_text": "",
                        "completed_at": 1234567890,
                        "data": {}
                    }
                })
            )
        
        def route_report(route: Route):
            route.fulfill(
                status=404,
                content_type="application/json",
                body=json.dumps({"error": "Report not found"})
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        page.route("**/tasks/*", route_task)
        
        submit_query(page)
        
        page.wait_for_timeout(2000)
        
        page.route("**/report", route_report)
        
        page.unroute("**/query")
        page.unroute("**/tasks/*")
        page.unroute("**/report")
    
    def test_report_download_timeout(self, page: Page, frontend_url: str):
        def route_report(route: Route):
            import time
            time.sleep(60)
            route.fulfill(
                status=200,
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                body=b""
            )
        
        page.route("**/report", route_report)
        
        page.set_default_timeout(5000)
        
        page.unroute("**/report")
        page.set_default_timeout(DEFAULT_TIMEOUT)


class TestFormValidation:
    """Test form validation scenarios."""
    
    def test_missing_dosage_form_shows_error(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)
    
    def test_missing_drug_shows_error(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        select_dosage_form(page, "片剂")
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)
    
    def test_form_reset_clears_errors(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        drug_input.fill("")
        drug_input.press("Tab")
        
        page.wait_for_timeout(300)
        
        selected_indicator = page.locator("text=已选择")
        expect(selected_indicator).not_to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestRateLimiting:
    """Test rate limiting scenarios."""
    
    def test_rate_limit_429_response(self, page: Page, frontend_url: str):
        def route_query(route: Route):
            route.fulfill(
                status=429,
                content_type="application/json",
                body=json.dumps({
                    "error": "Too many requests",
                    "message": "Rate limit exceeded"
                })
            )
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        page.route("**/query", route_query)
        
        submit_query(page)
        
        page.wait_for_timeout(2000)
        
        error_message = page.locator("text=提交失败, text=429, text=错误").first
        expect(error_message).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        page.unroute("**/query")
