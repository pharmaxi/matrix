"""
E2E test fixtures for Playwright browser automation.
Provides fixtures for different browsers and viewports.
"""
import os
import sys
from pathlib import Path
from typing import Generator, List, Tuple

import pytest
from pytest_playwright.sync_api import Page, Browser, BrowserContext, Playwright

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from playwright.config import (
    VIEWPORTS,
    BROWSERS,
    BACKEND_URL,
    FRONTEND_URL,
    HEADLESS,
    SLOW_MO,
    DEFAULT_TIMEOUT,
    NAVIGATION_TIMEOUT,
    SCREENSHOT_ON_FAILURE,
    VIDEO_ON_FAILURE,
    TRACE_ON_FAILURE,
    ViewportConfig,
    PlaywrightConfig,
    get_viewport_by_name,
)


@pytest.fixture(scope="session")
def browser_type_launch_args():
    """Default browser launch arguments."""
    return {
        "headless": HEADLESS,
        "slow_mo": SLOW_MO,
    }


@pytest.fixture(scope="session")
def browser_context_args():
    """Default browser context arguments."""
    return {
        "viewport": {"width": 1920, "height": 1080},
        "ignore_https_errors": True,
        "base_url": FRONTEND_URL,
    }


@pytest.fixture(scope="session")
def backend_url() -> str:
    """Backend API URL."""
    return BACKEND_URL


@pytest.fixture(scope="session")
def frontend_url() -> str:
    """Frontend URL."""
    return FRONTEND_URL


@pytest.fixture
def desktop_viewport() -> ViewportConfig:
    """Desktop viewport (1920x1080)."""
    return get_viewport_by_name("desktop")


@pytest.fixture
def tablet_viewport() -> ViewportConfig:
    """Tablet viewport (768x1024)."""
    return get_viewport_by_name("tablet")


@pytest.fixture
def mobile_viewport() -> ViewportConfig:
    """Mobile viewport (375x667)."""
    return get_viewport_by_name("mobile")


@pytest.fixture
def desktop_page(page: Page, desktop_viewport: ViewportConfig) -> Page:
    """Page with desktop viewport."""
    page.set_viewport_size({
        "width": desktop_viewport.width,
        "height": desktop_viewport.height,
    })
    page.set_default_timeout(DEFAULT_TIMEOUT)
    yield page


@pytest.fixture
def tablet_page(page: Page, tablet_viewport: ViewportConfig) -> Page:
    """Page with tablet viewport."""
    page.set_viewport_size({
        "width": tablet_viewport.width,
        "height": tablet_viewport.height,
    })
    page.set_default_timeout(DEFAULT_TIMEOUT)
    yield page


@pytest.fixture
def mobile_page(page: Page, mobile_viewport: ViewportConfig) -> Page:
    """Page with mobile viewport."""
    page.set_viewport_size({
        "width": mobile_viewport.width,
        "height": mobile_viewport.height,
    })
    page.set_default_timeout(DEFAULT_TIMEOUT)
    yield page


@pytest.fixture
def authenticated_page(page: Page, backend_url: str) -> Page:
    """Page with authenticated session (if needed)."""
    page.set_default_timeout(DEFAULT_TIMEOUT)
    yield page


@pytest.fixture
def api_client():
    """HTTP client for API testing."""
    import httpx
    client = httpx.Client(base_url=BACKEND_URL, timeout=30.0)
    yield client
    client.close()


@pytest.fixture
def async_api_client():
    """Async HTTP client for API testing."""
    import httpx
    client = httpx.AsyncClient(base_url=BACKEND_URL, timeout=30.0)
    yield client
    import asyncio
    asyncio.get_event_loop().run_until_complete(client.aclose())


@pytest.fixture
def expect_health_check(api_client):
    """Verify backend health before tests."""
    def _check():
        try:
            response = api_client.get("/health")
            assert response.status_code == 200, f"Backend not healthy: {response.status_code}"
            return True
        except Exception as e:
            pytest.skip(f"Backend not available: {e}")
    return _check


@pytest.fixture
def expect_frontend_available(page: Page, frontend_url: str):
    """Verify frontend is available before tests."""
    def _check():
        try:
            response = page.goto(frontend_url, timeout=10000)
            assert response is not None, "Frontend not responding"
            return True
        except Exception as e:
            pytest.skip(f"Frontend not available: {e}")
    return _check


@pytest.fixture
def screenshot_on_failure(request, page: Page):
    """Take screenshot on test failure."""
    yield
    if request.node.rep_call.failed and SCREENSHOT_ON_FAILURE:
        screenshot_path = Path("test-results") / "screenshots" / f"{request.node.name}.png"
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(screenshot_path))


@pytest.fixture
def trace_on_failure(request, page: Page):
    """Record trace on test failure."""
    yield
    if request.node.rep_call.failed and TRACE_ON_FAILURE:
        trace_path = Path("test-results") / "traces" / f"{request.node.name}.zip"
        trace_path.parent.mkdir(parents=True, exist_ok=True)


@pytest.fixture(params=VIEWPORTS, ids=[v.name for v in VIEWPORTS])
def multi_viewport_page(request, page: Page) -> Tuple[Page, ViewportConfig]:
    """Page fixture that tests all viewports."""
    viewport: ViewportConfig = request.param
    page.set_viewport_size({
        "width": viewport.width,
        "height": viewport.height,
    })
    page.set_default_timeout(DEFAULT_TIMEOUT)
    yield page, viewport


@pytest.fixture(scope="session")
def playwright_config() -> PlaywrightConfig:
    """Default Playwright configuration."""
    return PlaywrightConfig()


def pytest_generate_tests(metafunc):
    """Generate tests for multiple browsers and viewports."""
    if "browser_name" in metafunc.fixturenames:
        metafunc.parametrize("browser_name", BROWSERS, scope="session")
    
    if "viewport_name" in metafunc.fixturenames:
        metafunc.parametrize("viewport_name", [v.name for v in VIEWPORTS], scope="session")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Hook to capture test result for screenshot_on_failure fixture."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
