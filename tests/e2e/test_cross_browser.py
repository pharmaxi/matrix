"""
Cross-browser compatibility tests for PharmaIntel application.

Tests UI rendering and functionality across multiple browsers:
- Chrome (Chromium)
- Firefox
- Safari (WebKit)
- Edge (Chromium-based)

Uses Playwright with pytest for browser automation.
"""

import pytest
from playwright.sync_api import Page, expect, Browser, BrowserContext
from playwright.config import (
    BACKEND_URL,
    FRONTEND_URL,
    DEFAULT_TIMEOUT,
    NAVIGATION_TIMEOUT,
    HEADLESS,
    SLOW_MO,
)


BROWSER_CHANNELS = {
    "chrome": "chrome",
    "firefox": "firefox",
    "webkit": "webkit",
    "msedge": "msedge",
}


def navigate_to_app(page: Page, frontend_url: str):
    page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
    page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)


def verify_main_components(page: Page):
    expect(page.locator("h1")).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    drug_input = page.locator("input[placeholder*='药品名称']")
    expect(drug_input).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    dosage_dropdown = page.locator("button:has-text('选择剂型'), button:has-text('剂型')").first
    expect(dosage_dropdown).to_be_visible(timeout=DEFAULT_TIMEOUT)


def verify_input_functionality(page: Page):
    drug_input = page.locator("input[placeholder*='药品名称']")
    drug_input.click()
    drug_input.fill("metformin")
    page.wait_for_timeout(300)
    
    expect(drug_input).to_have_value("metformin", timeout=DEFAULT_TIMEOUT)


def verify_dropdown_functionality(page: Page):
    dosage_dropdown = page.locator("button:has-text('选择剂型'), button:has-text('剂型')").first
    dosage_dropdown.click()
    page.wait_for_timeout(200)
    
    tablet_option = page.locator("text=片剂").first
    expect(tablet_option).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)


def verify_button_states(page: Page):
    submit_button = page.locator("button:has-text('开始查询')")
    expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)


def verify_styling_rendered(page: Page):
    main_container = page.locator("main, .container, [class*='container']").first
    expect(main_container).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    buttons = page.locator("button")
    expect(buttons.first).to_be_visible(timeout=DEFAULT_TIMEOUT)


def check_console_errors(page: Page) -> list:
    errors = []
    
    def handle_console(msg):
        if msg.type == "error":
            errors.append(msg.text)
    
    page.on("console", handle_console)
    return errors


def measure_page_load_time(page: Page, frontend_url: str) -> float:
    import time
    start_time = time.time()
    page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
    page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)
    end_time = time.time()
    return end_time - start_time


class TestChromeBrowser:
    """Test UI rendering and functionality in Chrome browser."""
    
    @pytest.fixture
    def chrome_browser(self, playwright):
        browser = playwright.chromium.launch(
            channel="chrome",
            headless=HEADLESS,
            slow_mo=SLOW_MO,
        )
        yield browser
        browser.close()
    
    @pytest.fixture
    def chrome_page(self, chrome_browser):
        context = chrome_browser.new_context(
            viewport={"width": 1920, "height": 1080},
            base_url=FRONTEND_URL,
        )
        page = context.new_page()
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
        context.close()
    
    def test_chrome_ui_rendering(self, chrome_page: Page, frontend_url: str):
        navigate_to_app(chrome_page, frontend_url)
        verify_main_components(chrome_page)
        verify_styling_rendered(chrome_page)
    
    def test_chrome_input_interaction(self, chrome_page: Page, frontend_url: str):
        navigate_to_app(chrome_page, frontend_url)
        verify_input_functionality(chrome_page)
    
    def test_chrome_dropdown_interaction(self, chrome_page: Page, frontend_url: str):
        navigate_to_app(chrome_page, frontend_url)
        verify_dropdown_functionality(chrome_page)
    
    def test_chrome_button_states(self, chrome_page: Page, frontend_url: str):
        navigate_to_app(chrome_page, frontend_url)
        verify_button_states(chrome_page)
    
    def test_chrome_performance(self, chrome_page: Page, frontend_url: str):
        load_time = measure_page_load_time(chrome_page, frontend_url)
        assert load_time < 10.0, f"Page load time {load_time:.2f}s exceeds 10s threshold"
    
    def test_chrome_no_console_errors(self, chrome_page: Page, frontend_url: str):
        errors = check_console_errors(chrome_page)
        navigate_to_app(chrome_page, frontend_url)
        chrome_page.wait_for_timeout(1000)
        
        critical_errors = [e for e in errors if "error" in e.lower() and "warning" not in e.lower()]
        assert len(critical_errors) == 0, f"Console errors found: {critical_errors}"


class TestFirefoxBrowser:
    """Test UI rendering and functionality in Firefox browser."""
    
    @pytest.fixture
    def firefox_browser(self, playwright):
        browser = playwright.firefox.launch(
            headless=HEADLESS,
            slow_mo=SLOW_MO,
        )
        yield browser
        browser.close()
    
    @pytest.fixture
    def firefox_page(self, firefox_browser):
        context = firefox_browser.new_context(
            viewport={"width": 1920, "height": 1080},
            base_url=FRONTEND_URL,
        )
        page = context.new_page()
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
        context.close()
    
    def test_firefox_ui_rendering(self, firefox_page: Page, frontend_url: str):
        navigate_to_app(firefox_page, frontend_url)
        verify_main_components(firefox_page)
        verify_styling_rendered(firefox_page)
    
    def test_firefox_input_interaction(self, firefox_page: Page, frontend_url: str):
        navigate_to_app(firefox_page, frontend_url)
        verify_input_functionality(firefox_page)
    
    def test_firefox_dropdown_interaction(self, firefox_page: Page, frontend_url: str):
        navigate_to_app(firefox_page, frontend_url)
        verify_dropdown_functionality(firefox_page)
    
    def test_firefox_button_states(self, firefox_page: Page, frontend_url: str):
        navigate_to_app(firefox_page, frontend_url)
        verify_button_states(firefox_page)
    
    def test_firefox_performance(self, firefox_page: Page, frontend_url: str):
        load_time = measure_page_load_time(firefox_page, frontend_url)
        assert load_time < 10.0, f"Page load time {load_time:.2f}s exceeds 10s threshold"
    
    def test_firefox_no_console_errors(self, firefox_page: Page, frontend_url: str):
        errors = check_console_errors(firefox_page)
        navigate_to_app(firefox_page, frontend_url)
        firefox_page.wait_for_timeout(1000)
        
        critical_errors = [e for e in errors if "error" in e.lower() and "warning" not in e.lower()]
        assert len(critical_errors) == 0, f"Console errors found: {critical_errors}"


class TestSafariWebKitBrowser:
    """Test UI rendering and functionality in Safari/WebKit browser."""
    
    @pytest.fixture
    def webkit_browser(self, playwright):
        browser = playwright.webkit.launch(
            headless=HEADLESS,
            slow_mo=SLOW_MO,
        )
        yield browser
        browser.close()
    
    @pytest.fixture
    def webkit_page(self, webkit_browser):
        context = webkit_browser.new_context(
            viewport={"width": 1920, "height": 1080},
            base_url=FRONTEND_URL,
        )
        page = context.new_page()
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
        context.close()
    
    def test_webkit_ui_rendering(self, webkit_page: Page, frontend_url: str):
        navigate_to_app(webkit_page, frontend_url)
        verify_main_components(webkit_page)
        verify_styling_rendered(webkit_page)
    
    def test_webkit_input_interaction(self, webkit_page: Page, frontend_url: str):
        navigate_to_app(webkit_page, frontend_url)
        verify_input_functionality(webkit_page)
    
    def test_webkit_dropdown_interaction(self, webkit_page: Page, frontend_url: str):
        navigate_to_app(webkit_page, frontend_url)
        verify_dropdown_functionality(webkit_page)
    
    def test_webkit_button_states(self, webkit_page: Page, frontend_url: str):
        navigate_to_app(webkit_page, frontend_url)
        verify_button_states(webkit_page)
    
    def test_webkit_performance(self, webkit_page: Page, frontend_url: str):
        load_time = measure_page_load_time(webkit_page, frontend_url)
        assert load_time < 10.0, f"Page load time {load_time:.2f}s exceeds 10s threshold"
    
    def test_webkit_no_console_errors(self, webkit_page: Page, frontend_url: str):
        errors = check_console_errors(webkit_page)
        navigate_to_app(webkit_page, frontend_url)
        webkit_page.wait_for_timeout(1000)
        
        critical_errors = [e for e in errors if "error" in e.lower() and "warning" not in e.lower()]
        assert len(critical_errors) == 0, f"Console errors found: {critical_errors}"


class TestEdgeBrowser:
    """Test UI rendering and functionality in Microsoft Edge browser (Chromium-based)."""
    
    @pytest.fixture
    def edge_browser(self, playwright):
        browser = playwright.chromium.launch(
            channel="msedge",
            headless=HEADLESS,
            slow_mo=SLOW_MO,
        )
        yield browser
        browser.close()
    
    @pytest.fixture
    def edge_page(self, edge_browser):
        context = edge_browser.new_context(
            viewport={"width": 1920, "height": 1080},
            base_url=FRONTEND_URL,
        )
        page = context.new_page()
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
        context.close()
    
    def test_edge_ui_rendering(self, edge_page: Page, frontend_url: str):
        navigate_to_app(edge_page, frontend_url)
        verify_main_components(edge_page)
        verify_styling_rendered(edge_page)
    
    def test_edge_input_interaction(self, edge_page: Page, frontend_url: str):
        navigate_to_app(edge_page, frontend_url)
        verify_input_functionality(edge_page)
    
    def test_edge_dropdown_interaction(self, edge_page: Page, frontend_url: str):
        navigate_to_app(edge_page, frontend_url)
        verify_dropdown_functionality(edge_page)
    
    def test_edge_button_states(self, edge_page: Page, frontend_url: str):
        navigate_to_app(edge_page, frontend_url)
        verify_button_states(edge_page)
    
    def test_edge_performance(self, edge_page: Page, frontend_url: str):
        load_time = measure_page_load_time(edge_page, frontend_url)
        assert load_time < 10.0, f"Page load time {load_time:.2f}s exceeds 10s threshold"
    
    def test_edge_no_console_errors(self, edge_page: Page, frontend_url: str):
        errors = check_console_errors(edge_page)
        navigate_to_app(edge_page, frontend_url)
        edge_page.wait_for_timeout(1000)
        
        critical_errors = [e for e in errors if "error" in e.lower() and "warning" not in e.lower()]
        assert len(critical_errors) == 0, f"Console errors found: {critical_errors}"


class TestCrossBrowserConsistency:
    """Test UI consistency across different browsers."""
    
    @pytest.fixture
    def chromium_page(self, page: Page):
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
    
    def test_layout_consistency_chromium(self, chromium_page: Page, frontend_url: str):
        navigate_to_app(chromium_page, frontend_url)
        
        main_heading = chromium_page.locator("h1")
        heading_box = main_heading.bounding_box()
        assert heading_box is not None
        assert heading_box["width"] > 0
        assert heading_box["height"] > 0
        
        drug_input = chromium_page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        assert input_box is not None
        assert input_box["width"] > 200
    
    def test_font_rendering_chromium(self, chromium_page: Page, frontend_url: str):
        navigate_to_app(chromium_page, frontend_url)
        
        main_heading = chromium_page.locator("h1")
        font_size = main_heading.evaluate("el => window.getComputedStyle(el).fontSize")
        assert font_size is not None
        assert float(font_size.replace("px", "")) > 0
    
    def test_color_rendering_chromium(self, chromium_page: Page, frontend_url: str):
        navigate_to_app(chromium_page, frontend_url)
        
        submit_button = chromium_page.locator("button:has-text('开始查询')")
        bg_color = submit_button.evaluate("el => window.getComputedStyle(el).backgroundColor")
        assert bg_color is not None


class TestBrowserSpecificFeatures:
    """Test browser-specific features and fallbacks."""
    
    def test_css_grid_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        grid_support = page.evaluate("""
            () => {
                return CSS.supports('display', 'grid');
            }
        """)
        assert grid_support is True, "CSS Grid not supported"
    
    def test_css_flexbox_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        flexbox_support = page.evaluate("""
            () => {
                return CSS.supports('display', 'flex');
            }
        """)
        assert flexbox_support is True, "CSS Flexbox not supported"
    
    def test_css_custom_properties_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        custom_props_support = page.evaluate("""
            () => {
                return CSS.supports('--test', '0');
            }
        """)
        assert custom_props_support is True, "CSS Custom Properties not supported"
    
    def test_local_storage_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        storage_support = page.evaluate("""
            () => {
                try {
                    localStorage.setItem('test', 'test');
                    localStorage.removeItem('test');
                    return true;
                } catch (e) {
                    return false;
                }
            }
        """)
        assert storage_support is True, "LocalStorage not supported"
    
    def test_session_storage_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        storage_support = page.evaluate("""
            () => {
                try {
                    sessionStorage.setItem('test', 'test');
                    sessionStorage.removeItem('test');
                    return true;
                } catch (e) {
                    return false;
                }
            }
        """)
        assert storage_support is True, "SessionStorage not supported"
    
    def test_fetch_api_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        fetch_support = page.evaluate("""
            () => {
                return typeof fetch === 'function';
            }
        """)
        assert fetch_support is True, "Fetch API not supported"
    
    def test_promise_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        promise_support = page.evaluate("""
            () => {
                return typeof Promise === 'function';
            }
        """)
        assert promise_support is True, "Promise not supported"
    
    def test_async_await_support(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        async_support = page.evaluate("""
            () => {
                try {
                    eval('(async () => {})');
                    return true;
                } catch (e) {
                    return false;
                }
            }
        """)
        assert async_support is True, "Async/Await not supported"
