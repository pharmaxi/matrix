"""
Utility functions for E2E testing.

This module provides helper functions for:
- Page interactions and assertions
- Screenshot and video capture
- Test data generation
- Wait and retry utilities
- API response validation
"""

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional, Union

from playwright.async_api import Page, Locator, expect


async def wait_for_element(
    page: Page,
    selector: str,
    timeout: float = 30000,
    state: str = "visible",
) -> Locator:
    """
    Wait for an element to appear on the page.

    Args:
        page: Playwright page object
        selector: CSS selector for the element
        timeout: Maximum wait time in milliseconds
        state: Element state to wait for ('visible', 'hidden', 'attached', 'detached')

    Returns:
        Locator for the element
    """
    locator = page.locator(selector)
    await locator.wait_for(state=state, timeout=timeout)
    return locator


async def wait_for_text(
    page: Page,
    selector: str,
    text: str,
    timeout: float = 30000,
) -> bool:
    """
    Wait for specific text to appear in an element.

    Args:
        page: Playwright page object
        selector: CSS selector for the element
        text: Text to wait for
        timeout: Maximum wait time in milliseconds

    Returns:
        True if text was found
    """
    locator = page.locator(selector)
    await expect(locator).to_contain_text(text, timeout=timeout)
    return True


async def wait_for_url(
    page: Page,
    url_pattern: str,
    timeout: float = 30000,
) -> bool:
    """
    Wait for URL to match a pattern.

    Args:
        page: Playwright page object
        url_pattern: Regex pattern for URL
        timeout: Maximum wait time in milliseconds

    Returns:
        True if URL matched
    """
    await page.wait_for_url(f"**/{url_pattern}**", timeout=timeout)
    return True


async def fill_input(
    page: Page,
    selector: str,
    value: str,
    clear_first: bool = True,
) -> None:
    """
    Fill an input field with a value.

    Args:
        page: Playwright page object
        selector: CSS selector for the input
        value: Value to fill
        clear_first: Whether to clear the input first
    """
    locator = page.locator(selector)
    if clear_first:
        await locator.clear()
    await locator.fill(value)


async def click_and_wait(
    page: Page,
    selector: str,
    wait_for_selector: Optional[str] = None,
    timeout: float = 30000,
) -> None:
    """
    Click an element and wait for another element to appear.

    Args:
        page: Playwright page object
        selector: CSS selector for the element to click
        wait_for_selector: CSS selector for element to wait for after click
        timeout: Maximum wait time in milliseconds
    """
    await page.click(selector)
    if wait_for_selector:
        await wait_for_element(page, wait_for_selector, timeout)


async def select_option(
    page: Page,
    selector: str,
    value: str,
) -> None:
    """
    Select an option from a dropdown.

    Args:
        page: Playwright page object
        selector: CSS selector for the select element
        value: Value of the option to select
    """
    locator = page.locator(selector)
    await locator.select_option(value)


async def get_element_text(
    page: Page,
    selector: str,
) -> str:
    """
    Get the text content of an element.

    Args:
        page: Playwright page object
        selector: CSS selector for the element

    Returns:
        Text content of the element
    """
    locator = page.locator(selector)
    return await locator.text_content() or ""


async def get_element_attribute(
    page: Page,
    selector: str,
    attribute: str,
) -> Optional[str]:
    """
    Get an attribute value from an element.

    Args:
        page: Playwright page object
        selector: CSS selector for the element
        attribute: Name of the attribute

    Returns:
        Attribute value or None
    """
    locator = page.locator(selector)
    return await locator.get_attribute(attribute)


async def is_element_visible(
    page: Page,
    selector: str,
) -> bool:
    """
    Check if an element is visible.

    Args:
        page: Playwright page object
        selector: CSS selector for the element

    Returns:
        True if element is visible
    """
    try:
        locator = page.locator(selector)
        return await locator.is_visible()
    except Exception:
        return False


async def is_element_enabled(
    page: Page,
    selector: str,
) -> bool:
    """
    Check if an element is enabled.

    Args:
        page: Playwright page object
        selector: CSS selector for the element

    Returns:
        True if element is enabled
    """
    try:
        locator = page.locator(selector)
        return await locator.is_enabled()
    except Exception:
        return False


async def take_screenshot(
    page: Page,
    name: str,
    output_dir: Optional[Path] = None,
    full_page: bool = True,
) -> Path:
    """
    Take a screenshot of the page.

    Args:
        page: Playwright page object
        name: Name for the screenshot file
        output_dir: Directory to save screenshots (default: ./screenshots)
        full_page: Whether to capture the full page

    Returns:
        Path to the screenshot file
    """
    if output_dir is None:
        output_dir = Path("./screenshots")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"{name}_{timestamp}.png"
    filepath = output_dir / filename

    await page.screenshot(path=str(filepath), full_page=full_page)
    return filepath


async def retry_action(
    action: Callable,
    max_retries: int = 3,
    delay: float = 1.0,
    exceptions: tuple = (Exception,),
) -> Any:
    """
    Retry an action with exponential backoff.

    Args:
        action: Async function to execute
        max_retries: Maximum number of retries
        delay: Initial delay between retries
        exceptions: Tuple of exceptions to catch

    Returns:
        Result of the action

    Raises:
        Last exception if all retries fail
    """
    last_exception = None
    for attempt in range(max_retries + 1):
        try:
            return await action()
        except exceptions as e:
            last_exception = e
            if attempt < max_retries:
                await asyncio.sleep(delay * (2 ** attempt))
    raise last_exception


async def wait_for_api_response(
    page: Page,
    url_pattern: str,
    timeout: float = 30000,
) -> dict:
    """
    Wait for a specific API response.

    Args:
        page: Playwright page object
        url_pattern: Pattern to match API URL
        timeout: Maximum wait time in milliseconds

    Returns:
        Response body as dictionary
    """
    async with page.expect_response(
        lambda response: url_pattern in response.url and response.ok,
        timeout=timeout,
    ) as response_info:
        pass

    response = await response_info.value
    return await response.json()


async def mock_api_response(
    page: Page,
    url_pattern: str,
    response_data: dict,
    status: int = 200,
) -> None:
    """
    Mock an API response.

    Args:
        page: Playwright page object
        url_pattern: Pattern to match API URL
        response_data: Data to return
        status: HTTP status code
    """
    await page.route(
        f"**/{url_pattern}",
        lambda route: route.fulfill(
            status=status,
            content_type="application/json",
            body=json.dumps(response_data),
        ),
    )


async def clear_mock(page: Page, url_pattern: str) -> None:
    """
    Clear a mocked API response.

    Args:
        page: Playwright page object
        url_pattern: Pattern to match API URL
    """
    await page.unroute(f"**/{url_pattern}")


async def wait_for_spinner_to_disappear(
    page: Page,
    timeout: float = 60000,
) -> None:
    """
    Wait for loading spinner to disappear.

    Args:
        page: Playwright page object
        timeout: Maximum wait time in milliseconds
    """
    spinner_selectors = [
        '[data-testid="loading-spinner"]',
        '.spinner',
        '.loading',
        '[role="progressbar"]',
        '.animate-spin',
    ]

    for selector in spinner_selectors:
        try:
            locator = page.locator(selector)
            if await locator.count() > 0:
                await locator.first.wait_for(state="hidden", timeout=timeout)
        except Exception:
            pass


async def scroll_to_element(
    page: Page,
    selector: str,
) -> None:
    """
    Scroll to make an element visible.

    Args:
        page: Playwright page object
        selector: CSS selector for the element
    """
    locator = page.locator(selector)
    await locator.scroll_into_view_if_needed()


async def hover_element(
    page: Page,
    selector: str,
) -> None:
    """
    Hover over an element.

    Args:
        page: Playwright page object
        selector: CSS selector for the element
    """
    locator = page.locator(selector)
    await locator.hover()


async def drag_and_drop(
    page: Page,
    source_selector: str,
    target_selector: str,
) -> None:
    """
    Drag and drop an element.

    Args:
        page: Playwright page object
        source_selector: CSS selector for the source element
        target_selector: CSS selector for the target element
    """
    source = page.locator(source_selector)
    target = page.locator(target_selector)
    await source.drag_to(target)


async def check_accessibility(
    page: Page,
) -> list[dict]:
    """
    Run basic accessibility checks on the page.

    Args:
        page: Playwright page object

    Returns:
        List of accessibility issues found
    """
    issues = []

    images = await page.locator("img").all()
    for img in images:
        alt = await img.get_attribute("alt")
        if alt is None:
            src = await img.get_attribute("src") or "unknown"
            issues.append({
                "type": "missing_alt",
                "element": "img",
                "src": src,
                "message": "Image missing alt attribute",
            })

    buttons = await page.locator("button").all()
    for button in buttons:
        text = await button.text_content()
        aria_label = await button.get_attribute("aria-label")
        if not text and not aria_label:
            issues.append({
                "type": "missing_label",
                "element": "button",
                "message": "Button has no accessible name",
            })

    inputs = await page.locator("input").all()
    for input_elem in inputs:
        input_type = await input_elem.get_attribute("type")
        if input_type != "hidden":
            label = await input_elem.get_attribute("aria-label")
            placeholder = await input_elem.get_attribute("placeholder")
            input_id = await input_elem.get_attribute("id")

            has_label = False
            if label:
                has_label = True
            elif input_id:
                label_elem = page.locator(f'label[for="{input_id}"]')
                if await label_elem.count() > 0:
                    has_label = True

            if not has_label and not placeholder:
                issues.append({
                    "type": "missing_label",
                    "element": "input",
                    "message": "Input has no associated label",
                })

    return issues


def validate_task_response(response: dict) -> tuple[bool, list[str]]:
    """
    Validate a task response from the API.

    Args:
        response: API response dictionary

    Returns:
        Tuple of (is_valid, list of errors)
    """
    errors = []
    required_fields = ["task_id", "status", "message"]

    for field in required_fields:
        if field not in response:
            errors.append(f"Missing required field: {field}")

    valid_statuses = ["PENDING", "RUNNING", "DONE", "ERROR"]
    if "status" in response and response["status"] not in valid_statuses:
        errors.append(f"Invalid status: {response['status']}")

    return len(errors) == 0, errors


def validate_query_result(response: dict) -> tuple[bool, list[str]]:
    """
    Validate a query result from the API.

    Args:
        response: API response dictionary

    Returns:
        Tuple of (is_valid, list of errors)
    """
    errors = []
    required_fields = ["task_id", "drug_name", "status", "data"]

    for field in required_fields:
        if field not in response:
            errors.append(f"Missing required field: {field}")

    if "data" in response:
        data = response["data"]
        if not isinstance(data, dict):
            errors.append("'data' field must be a dictionary")
        else:
            expected_sources = ["fda", "ema", "pubmed", "ich_m13a"]
            for source in expected_sources:
                if source not in data:
                    errors.append(f"Missing data source: {source}")

    return len(errors) == 0, errors


def validate_source_health(response: dict) -> tuple[bool, list[str]]:
    """
    Validate a source health check response.

    Args:
        response: API response dictionary

    Returns:
        Tuple of (is_valid, list of errors)
    """
    errors = []

    if "sources" not in response:
        errors.append("Missing 'sources' field")
    else:
        for source in response["sources"]:
            if "id" not in source:
                errors.append("Source missing 'id' field")
            if "status" not in source:
                errors.append(f"Source {source.get('id', 'unknown')} missing 'status' field")
            elif source["status"] not in ["healthy", "error", "not_configured"]:
                errors.append(f"Invalid status for source {source.get('id', 'unknown')}")

    return len(errors) == 0, errors


def extract_drug_name_from_text(text: str) -> Optional[str]:
    """
    Extract a drug name from text using common patterns.

    Args:
        text: Text to extract from

    Returns:
        Extracted drug name or None
    """
    patterns = [
        r"药品名称[：:]\s*([^\n,，]+)",
        r"Drug[：:]\s*([^\n,，]+)",
        r"查询[：:]\s*([^\n,，]+)",
        r"Query[：:]\s*([^\n,，]+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()

    return None


def generate_test_report(
    test_name: str,
    results: list[dict],
    output_path: Optional[Path] = None,
) -> str:
    """
    Generate a simple test report in markdown format.

    Args:
        test_name: Name of the test
        results: List of test results
        output_path: Path to save the report (optional)

    Returns:
        Report content as string
    """
    lines = [
        f"# E2E Test Report: {test_name}",
        "",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## Results Summary",
        "",
    ]

    passed = sum(1 for r in results if r.get("passed", False))
    failed = len(results) - passed

    lines.append(f"- Total: {len(results)}")
    lines.append(f"- Passed: {passed}")
    lines.append(f"- Failed: {failed}")
    lines.append("")

    if failed > 0:
        lines.append("## Failed Tests")
        lines.append("")
        for result in results:
            if not result.get("passed", False):
                lines.append(f"### {result.get('name', 'Unknown')}")
                lines.append(f"- Error: {result.get('error', 'No error message')}")
                lines.append("")

    lines.append("## Detailed Results")
    lines.append("")
    for result in results:
        status = "✅" if result.get("passed", False) else "❌"
        lines.append(f"- {status} {result.get('name', 'Unknown')}")

    report = "\n".join(lines)

    if output_path:
        output_path.write_text(report, encoding="utf-8")

    return report


class E2ETestHelper:
    """Helper class for E2E testing with common operations."""

    def __init__(self, page: Page, base_url: str = ""):
        self.page = page
        self.base_url = base_url

    async def navigate(self, path: str = "") -> None:
        """Navigate to a URL path."""
        url = f"{self.base_url}{path}" if self.base_url else path
        await self.page.goto(url)

    async def fill_form(self, fields: dict[str, str]) -> None:
        """Fill multiple form fields."""
        for selector, value in fields.items():
            await fill_input(self.page, selector, value)

    async def submit_form(self, submit_selector: str) -> None:
        """Submit a form by clicking the submit button."""
        await self.page.click(submit_selector)

    async def wait_for_navigation(self, timeout: float = 30000) -> None:
        """Wait for page navigation to complete."""
        await self.page.wait_for_load_state("networkidle", timeout=timeout)

    async def get_page_title(self) -> str:
        """Get the page title."""
        return await self.page.title()

    async def get_current_url(self) -> str:
        """Get the current URL."""
        return self.page.url

    async def reload_page(self) -> None:
        """Reload the current page."""
        await self.page.reload()

    async def go_back(self) -> None:
        """Navigate back in history."""
        await self.page.go_back()

    async def go_forward(self) -> None:
        """Navigate forward in history."""
        await self.page.go_forward()

    async def accept_dialog(self) -> None:
        """Accept a browser dialog."""
        self.page.on("dialog", lambda dialog: dialog.accept())

    async def dismiss_dialog(self) -> None:
        """Dismiss a browser dialog."""
        self.page.on("dialog", lambda dialog: dialog.dismiss())

    async def get_console_logs(self) -> list[str]:
        """Get console logs from the page."""
        logs = []

        def handle_console(msg):
            logs.append(f"[{msg.type}] {msg.text}")

        self.page.on("console", handle_console)
        return logs

    async def check_no_console_errors(self) -> tuple[bool, list[str]]:
        """Check that there are no console errors."""
        errors = []

        def handle_console(msg):
            if msg.type == "error":
                errors.append(msg.text)

        self.page.on("console", handle_console)
        return len(errors) == 0, errors
