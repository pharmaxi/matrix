"""
Responsive layout tests for PharmaIntel application.

Tests UI rendering across different viewport sizes:
- Desktop: 1920x1080
- Tablet: 768x1024
- Mobile: 375x667

Uses Playwright with pytest for browser automation.
"""

import pytest
from playwright.sync_api import Page, expect
from playwright.config import (
    BACKEND_URL,
    FRONTEND_URL,
    DEFAULT_TIMEOUT,
    NAVIGATION_TIMEOUT,
    HEADLESS,
    SLOW_MO,
    VIEWPORTS,
    ViewportConfig,
    get_viewport_by_name,
)


VIEWPORT_CONFIGS = {
    "desktop": {
        "width": 1920,
        "height": 1080,
        "device_scale_factor": 1.0,
        "is_mobile": False,
        "has_touch": False,
    },
    "tablet": {
        "width": 768,
        "height": 1024,
        "device_scale_factor": 2.0,
        "is_mobile": False,
        "has_touch": True,
    },
    "mobile": {
        "width": 375,
        "height": 667,
        "device_scale_factor": 2.0,
        "is_mobile": True,
        "has_touch": True,
    },
}


def navigate_to_app(page: Page, frontend_url: str):
    page.goto(frontend_url, timeout=NAVIGATION_TIMEOUT)
    page.wait_for_load_state("networkidle", timeout=NAVIGATION_TIMEOUT)


def set_viewport(page: Page, viewport_name: str):
    config = VIEWPORT_CONFIGS[viewport_name]
    page.set_viewport_size({
        "width": config["width"],
        "height": config["height"],
    })


def verify_main_components_visible(page: Page):
    expect(page.locator("h1")).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    drug_input = page.locator("input[placeholder*='药品名称']")
    expect(drug_input).to_be_visible(timeout=DEFAULT_TIMEOUT)


def verify_input_accessible(page: Page):
    drug_input = page.locator("input[placeholder*='药品名称']")
    expect(drug_input).to_be_visible(timeout=DEFAULT_TIMEOUT)
    expect(drug_input).to_be_enabled(timeout=DEFAULT_TIMEOUT)


def verify_dropdown_accessible(page: Page):
    dosage_dropdown = page.locator("button:has-text('选择剂型'), button:has-text('剂型')").first
    expect(dosage_dropdown).to_be_visible(timeout=DEFAULT_TIMEOUT)


def verify_submit_button_visible(page: Page):
    submit_button = page.locator("button:has-text('开始查询')")
    expect(submit_button).to_be_visible(timeout=DEFAULT_TIMEOUT)


def get_element_dimensions(page: Page, selector: str) -> dict:
    element = page.locator(selector).first
    box = element.bounding_box()
    if box:
        return {
            "width": box["width"],
            "height": box["height"],
            "x": box["x"],
            "y": box["y"],
        }
    return {}


def check_text_overflow(page: Page, selector: str) -> bool:
    return page.evaluate(f"""
        () => {{
            const el = document.querySelector('{selector}');
            if (!el) return false;
            return el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight;
        }}
    """)


def check_element_fully_visible(page: Page, selector: str) -> bool:
    return page.evaluate(f"""
        () => {{
            const el = document.querySelector('{selector}');
            if (!el) return false;
            const rect = el.getBoundingClientRect();
            return (
                rect.top >= 0 &&
                rect.left >= 0 &&
                rect.bottom <= window.innerHeight &&
                rect.right <= window.innerWidth
            );
        }}
    """)


class TestDesktopLayout:
    """Test desktop layout (1920x1080)."""
    
    @pytest.fixture
    def desktop_page(self, page: Page):
        set_viewport(page, "desktop")
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
    
    def test_desktop_main_components_visible(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        verify_main_components_visible(desktop_page)
    
    def test_desktop_input_accessible(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        verify_input_accessible(desktop_page)
    
    def test_desktop_dropdown_accessible(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        verify_dropdown_accessible(desktop_page)
    
    def test_desktop_submit_button_visible(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        verify_submit_button_visible(desktop_page)
    
    def test_desktop_input_width(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        
        drug_input = desktop_page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        
        assert input_box is not None
        assert input_box["width"] > 300, f"Input width {input_box['width']} is too narrow for desktop"
    
    def test_desktop_layout_horizontal(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        
        main_container = desktop_page.locator("main, .container, [class*='container']").first
        container_box = main_container.bounding_box()
        
        assert container_box is not None
        assert container_box["width"] > 1000, "Desktop layout should be wide"
    
    def test_desktop_no_horizontal_scroll(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        
        scroll_width = desktop_page.evaluate("document.documentElement.scrollWidth")
        client_width = desktop_page.evaluate("document.documentElement.clientWidth")
        
        assert scroll_width <= client_width + 20, "Desktop layout should not have horizontal scroll"
    
    def test_desktop_heading_size(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        
        main_heading = desktop_page.locator("h1")
        font_size = main_heading.evaluate("el => window.getComputedStyle(el).fontSize")
        font_size_value = float(font_size.replace("px", ""))
        
        assert font_size_value >= 24, f"Heading font size {font_size_value}px is too small for desktop"
    
    def test_desktop_full_functionality(self, desktop_page: Page, frontend_url: str):
        navigate_to_app(desktop_page, frontend_url)
        
        drug_input = desktop_page.locator("input[placeholder*='药品名称']")
        drug_input.click()
        drug_input.fill("metformin")
        desktop_page.wait_for_timeout(300)
        
        suggestions = desktop_page.locator(".fixed.z-\\[9999\\]")
        if suggestions.is_visible():
            expect(suggestions).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        dosage_dropdown = desktop_page.locator("button:has-text('选择剂型')").first
        dosage_dropdown.click()
        desktop_page.wait_for_timeout(200)
        
        tablet_option = desktop_page.locator("text=片剂").first
        expect(tablet_option).to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestTabletLayout:
    """Test tablet layout (768x1024)."""
    
    @pytest.fixture
    def tablet_page(self, page: Page):
        set_viewport(page, "tablet")
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
    
    def test_tablet_main_components_visible(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        verify_main_components_visible(tablet_page)
    
    def test_tablet_input_accessible(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        verify_input_accessible(tablet_page)
    
    def test_tablet_dropdown_accessible(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        verify_dropdown_accessible(tablet_page)
    
    def test_tablet_submit_button_visible(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        verify_submit_button_visible(tablet_page)
    
    def test_tablet_input_width(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        drug_input = tablet_page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        
        assert input_box is not None
        assert input_box["width"] > 200, f"Input width {input_box['width']} is too narrow for tablet"
    
    def test_tablet_layout_adapts(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        main_container = tablet_page.locator("main, .container, [class*='container']").first
        container_box = main_container.bounding_box()
        
        assert container_box is not None
        assert container_box["width"] <= 768, "Tablet layout should fit within viewport"
    
    def test_tablet_no_horizontal_scroll(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        scroll_width = tablet_page.evaluate("document.documentElement.scrollWidth")
        client_width = tablet_page.evaluate("document.documentElement.clientWidth")
        
        assert scroll_width <= client_width + 20, "Tablet layout should not have horizontal scroll"
    
    def test_tablet_touch_targets(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        buttons = tablet_page.locator("button").all()
        for button in buttons[:5]:
            box = button.bounding_box()
            if box:
                min_touch_size = 44
                assert box["height"] >= min_touch_size * 0.8, \
                    f"Button height {box['height']} is too small for touch target"
    
    def test_tablet_dropdown_interaction(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        dosage_dropdown = tablet_page.locator("button:has-text('选择剂型')").first
        dosage_dropdown.click()
        tablet_page.wait_for_timeout(200)
        
        tablet_option = tablet_page.locator("text=片剂").first
        expect(tablet_option).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        tablet_option.click()
        tablet_page.wait_for_timeout(200)
    
    def test_tablet_input_interaction(self, tablet_page: Page, frontend_url: str):
        navigate_to_app(tablet_page, frontend_url)
        
        drug_input = tablet_page.locator("input[placeholder*='药品名称']")
        drug_input.tap()
        drug_input.fill("metformin")
        tablet_page.wait_for_timeout(300)
        
        expect(drug_input).to_have_value("metformin", timeout=DEFAULT_TIMEOUT)


class TestMobileLayout:
    """Test mobile layout (375x667)."""
    
    @pytest.fixture
    def mobile_page(self, page: Page):
        set_viewport(page, "mobile")
        page.set_default_timeout(DEFAULT_TIMEOUT)
        yield page
    
    def test_mobile_main_components_visible(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        verify_main_components_visible(mobile_page)
    
    def test_mobile_input_accessible(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        verify_input_accessible(mobile_page)
    
    def test_mobile_dropdown_accessible(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        verify_dropdown_accessible(mobile_page)
    
    def test_mobile_submit_button_visible(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        verify_submit_button_visible(mobile_page)
    
    def test_mobile_input_width(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        drug_input = mobile_page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        
        assert input_box is not None
        assert input_box["width"] > 150, f"Input width {input_box['width']} is too narrow for mobile"
    
    def test_mobile_layout_stacked(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        main_container = mobile_page.locator("main, .container, [class*='container']").first
        container_box = main_container.bounding_box()
        
        assert container_box is not None
        assert container_box["width"] <= 375, "Mobile layout should fit within viewport"
    
    def test_mobile_no_horizontal_scroll(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        scroll_width = mobile_page.evaluate("document.documentElement.scrollWidth")
        client_width = mobile_page.evaluate("document.documentElement.clientWidth")
        
        assert scroll_width <= client_width + 20, "Mobile layout should not have horizontal scroll"
    
    def test_mobile_touch_targets(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        buttons = mobile_page.locator("button").all()
        for button in buttons[:5]:
            box = button.bounding_box()
            if box:
                min_touch_size = 44
                assert box["height"] >= min_touch_size * 0.8, \
                    f"Button height {box['height']} is too small for touch target"
    
    def test_mobile_font_sizes(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        main_heading = mobile_page.locator("h1")
        font_size = main_heading.evaluate("el => window.getComputedStyle(el).fontSize")
        font_size_value = float(font_size.replace("px", ""))
        
        assert font_size_value >= 18, f"Heading font size {font_size_value}px is too small for mobile"
    
    def test_mobile_input_interaction(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        drug_input = mobile_page.locator("input[placeholder*='药品名称']")
        drug_input.tap()
        drug_input.fill("metformin")
        mobile_page.wait_for_timeout(300)
        
        expect(drug_input).to_have_value("metformin", timeout=DEFAULT_TIMEOUT)
    
    def test_mobile_dropdown_full_width(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        dosage_dropdown = mobile_page.locator("button:has-text('选择剂型')").first
        dropdown_box = dosage_dropdown.bounding_box()
        
        assert dropdown_box is not None
        assert dropdown_box["width"] > 200, "Dropdown should be wide enough on mobile"
    
    def test_mobile_elements_not_overlapping(self, mobile_page: Page, frontend_url: str):
        navigate_to_app(mobile_page, frontend_url)
        
        drug_input = mobile_page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        
        dosage_dropdown = mobile_page.locator("button:has-text('选择剂型')").first
        dropdown_box = dosage_dropdown.bounding_box()
        
        if input_box and dropdown_box:
            assert input_box["y"] + input_box["height"] <= dropdown_box["y"] + 50, \
                "Input and dropdown should not overlap"


class TestResponsiveBreakpoints:
    """Test responsive behavior at key breakpoints."""
    
    @pytest.mark.parametrize("width,height", [
        (1920, 1080),
        (1440, 900),
        (1366, 768),
        (1280, 720),
        (1024, 768),
        (768, 1024),
        (414, 896),
        (375, 667),
        (320, 568),
    ])
    def test_viewport_renders_correctly(self, page: Page, frontend_url: str, width: int, height: int):
        page.set_viewport_size({"width": width, "height": height})
        navigate_to_app(page, frontend_url)
        
        verify_main_components_visible(page)
        
        scroll_width = page.evaluate("document.documentElement.scrollWidth")
        assert scroll_width <= width + 20, f"Horizontal scroll at {width}x{height}"
    
    def test_resize_from_desktop_to_mobile(self, page: Page, frontend_url: str):
        page.set_viewport_size({"width": 1920, "height": 1080})
        navigate_to_app(page, frontend_url)
        verify_main_components_visible(page)
        
        page.set_viewport_size({"width": 375, "height": 667})
        page.wait_for_timeout(500)
        
        verify_main_components_visible(page)
    
    def test_resize_from_mobile_to_desktop(self, page: Page, frontend_url: str):
        page.set_viewport_size({"width": 375, "height": 667})
        navigate_to_app(page, frontend_url)
        verify_main_components_visible(page)
        
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.wait_for_timeout(500)
        
        verify_main_components_visible(page)


class TestResponsiveImages:
    """Test image responsiveness across viewports."""
    
    def test_images_responsive_desktop(self, page: Page, frontend_url: str):
        set_viewport(page, "desktop")
        navigate_to_app(page, frontend_url)
        
        images = page.locator("img").all()
        for img in images:
            box = img.bounding_box()
            if box:
                assert box["width"] <= 1920, "Image should not exceed viewport width"
    
    def test_images_responsive_mobile(self, page: Page, frontend_url: str):
        set_viewport(page, "mobile")
        navigate_to_app(page, frontend_url)
        
        images = page.locator("img").all()
        for img in images:
            box = img.bounding_box()
            if box:
                assert box["width"] <= 375, "Image should not exceed viewport width on mobile"


class TestResponsiveTypography:
    """Test typography responsiveness across viewports."""
    
    def test_heading_scales_appropriately(self, page: Page, frontend_url: str):
        page.set_viewport_size({"width": 1920, "height": 1080})
        navigate_to_app(page, frontend_url)
        
        main_heading = page.locator("h1")
        desktop_font_size = main_heading.evaluate("el => window.getComputedStyle(el).fontSize")
        desktop_size = float(desktop_font_size.replace("px", ""))
        
        page.set_viewport_size({"width": 375, "height": 667})
        page.wait_for_timeout(500)
        
        mobile_font_size = main_heading.evaluate("el => window.getComputedStyle(el).fontSize")
        mobile_size = float(mobile_font_size.replace("px", ""))
        
        assert mobile_size <= desktop_size, "Mobile heading should not be larger than desktop"
    
    def test_body_text_readable_on_all_sizes(self, page: Page, frontend_url: str):
        for viewport_name in ["desktop", "tablet", "mobile"]:
            config = VIEWPORT_CONFIGS[viewport_name]
            page.set_viewport_size({
                "width": config["width"],
                "height": config["height"],
            })
            
            navigate_to_app(page, frontend_url)
            
            body_text = page.locator("body")
            font_size = body_text.evaluate("el => window.getComputedStyle(el).fontSize")
            font_size_value = float(font_size.replace("px", ""))
            
            assert font_size_value >= 14, f"Body text too small on {viewport_name}: {font_size_value}px"


class TestResponsiveNavigation:
    """Test navigation responsiveness across viewports."""
    
    def test_navigation_visible_on_desktop(self, page: Page, frontend_url: str):
        set_viewport(page, "desktop")
        navigate_to_app(page, frontend_url)
        
        nav_elements = page.locator("nav, [role='navigation'], header").first
        expect(nav_elements).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_navigation_visible_on_mobile(self, page: Page, frontend_url: str):
        set_viewport(page, "mobile")
        navigate_to_app(page, frontend_url)
        
        nav_elements = page.locator("nav, [role='navigation'], header").first
        expect(nav_elements).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_mobile_menu_toggle_if_present(self, page: Page, frontend_url: str):
        set_viewport(page, "mobile")
        navigate_to_app(page, frontend_url)
        
        menu_toggle = page.locator("button[aria-label*='menu'], button[aria-label*='导航'], .menu-toggle").first
        if menu_toggle.is_visible():
            expect(menu_toggle).to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestResponsiveForms:
    """Test form responsiveness across viewports."""
    
    def test_form_elements_full_width_mobile(self, page: Page, frontend_url: str):
        set_viewport(page, "mobile")
        navigate_to_app(page, frontend_url)
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        input_box = drug_input.bounding_box()
        
        if input_box:
            assert input_box["width"] > 250, "Form input should be nearly full width on mobile"
    
    def test_form_labels_visible_all_sizes(self, page: Page, frontend_url: str):
        for viewport_name in ["desktop", "tablet", "mobile"]:
            config = VIEWPORT_CONFIGS[viewport_name]
            page.set_viewport_size({
                "width": config["width"],
                "height": config["height"],
            })
            
            navigate_to_app(page, frontend_url)
            
            drug_input = page.locator("input[placeholder*='药品名称']")
            expect(drug_input).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_form_submit_button_accessible_all_sizes(self, page: Page, frontend_url: str):
        for viewport_name in ["desktop", "tablet", "mobile"]:
            config = VIEWPORT_CONFIGS[viewport_name]
            page.set_viewport_size({
                "width": config["width"],
                "height": config["height"],
            })
            
            navigate_to_app(page, frontend_url)
            
            submit_button = page.locator("button:has-text('开始查询')")
            expect(submit_button).to_be_visible(timeout=DEFAULT_TIMEOUT)
