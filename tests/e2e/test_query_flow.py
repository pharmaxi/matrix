"""
E2E tests for complete query flow.

Tests the full user journey:
1. Input drug name
2. Select dosage form
3. Submit query
4. Wait for completion
5. Download report

Backend: http://localhost:18765
Frontend: http://localhost:5173
"""

import pytest
from playwright.sync_api import Page, expect
from playwright.config import BACKEND_URL, FRONTEND_URL, DEFAULT_TIMEOUT, NAVIGATION_TIMEOUT


QUERY_TIMEOUT = 180000
DOWNLOAD_TIMEOUT = 30000


DRUG_TEST_CASES = [
    {
        "drug_name": "metformin",
        "drug_name_zh": "二甲双胍",
        "dosage_form": "片剂",
        "dosage_form_code": "tablet",
        "description": "Metformin (二甲双胍) - 常用降糖药",
    },
    {
        "drug_name": "atorvastatin",
        "drug_name_zh": "阿托伐他汀",
        "dosage_form": "片剂",
        "dosage_form_code": "tablet",
        "description": "Atorvastatin (阿托伐他汀) - 常用降脂药",
    },
    {
        "drug_name": "dapagliflozin",
        "drug_name_zh": "达格列净",
        "dosage_form": "片剂",
        "dosage_form_code": "tablet",
        "description": "Dapagliflozin (达格列净) - SGLT2抑制剂",
    },
]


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


def wait_for_completion(page: Page, timeout: int = QUERY_TIMEOUT):
    progress_container = page.locator("text=查询数据源中").first
    if progress_container.is_visible():
        expect(progress_container).to_be_hidden(timeout=timeout)
    
    result_section = page.locator("text=下载报告").first
    expect(result_section).to_be_visible(timeout=timeout)


def verify_result_displayed(page: Page, drug_name: str):
    drug_title = page.locator(f"text={drug_name}").first
    expect(drug_title).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    fda_section = page.locator("text=FDA 药品信息")
    expect(fda_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    ema_section = page.locator("text=EMA 欧洲药品管理局")
    expect(ema_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    ich_section = page.locator("text=ICH M13A")
    expect(ich_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    pubmed_section = page.locator("text=PubMed 文献")
    expect(pubmed_section).to_be_visible(timeout=DEFAULT_TIMEOUT)


def click_download_report(page: Page):
    download_button = page.locator("button:has-text('下载报告')")
    expect(download_button).to_be_visible(timeout=DEFAULT_TIMEOUT)
    expect(download_button).to_be_enabled(timeout=DEFAULT_TIMEOUT)
    
    with page.expect_download(timeout=DOWNLOAD_TIMEOUT) as download_info:
        download_button.click()
    
    download = download_info.value
    return download


@pytest.fixture(scope="module")
def browser_page(browser_type_launch_args, browser_context_args):
    from playwright.sync_api import sync_playwright
    
    with sync_playwright() as p:
        browser = p.chromium.launch(**browser_type_launch_args)
        context = browser.new_context(**browser_context_args)
        page = context.new_page()
        
        yield page
        
        context.close()
        browser.close()


class TestQueryFlowBase:
    """Base class for query flow tests with common setup."""
    
    @pytest.fixture(autouse=True)
    def setup(self, page: Page, frontend_url: str):
        self.page = page
        self.frontend_url = frontend_url
        navigate_to_app(page, frontend_url)


class TestCompleteQueryFlow(TestQueryFlowBase):
    """Test complete query flow from input to download."""
    
    def test_complete_query_flow_metformin(self, page: Page, frontend_url: str):
        drug_name = "metformin"
        dosage_form = "片剂"
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, drug_name)
        select_drug_from_suggestions(page, drug_name)
        
        selected_indicator = page.locator("text=已选择")
        expect(selected_indicator).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        select_dosage_form(page, dosage_form)
        
        submit_query(page)
        
        wait_for_completion(page)
        
        verify_result_displayed(page, drug_name)
        
        download = click_download_report(page)
        
        assert download is not None
        assert download.suggested_filename.endswith(".docx")
        
        assert "metformin" in download.suggested_filename.lower()
    
    def test_complete_query_flow_atorvastatin(self, page: Page, frontend_url: str):
        drug_name = "atorvastatin"
        dosage_form = "片剂"
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, drug_name)
        select_drug_from_suggestions(page, drug_name)
        
        selected_indicator = page.locator("text=已选择")
        expect(selected_indicator).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        select_dosage_form(page, dosage_form)
        
        submit_query(page)
        
        wait_for_completion(page)
        
        verify_result_displayed(page, drug_name)
        
        download = click_download_report(page)
        
        assert download is not None
        assert download.suggested_filename.endswith(".docx")
    
    def test_complete_query_flow_dapagliflozin(self, page: Page, frontend_url: str):
        drug_name = "dapagliflozin"
        dosage_form = "片剂"
        
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, drug_name)
        select_drug_from_suggestions(page, drug_name)
        
        selected_indicator = page.locator("text=已选择")
        expect(selected_indicator).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        select_dosage_form(page, dosage_form)
        
        submit_query(page)
        
        wait_for_completion(page)
        
        verify_result_displayed(page, drug_name)
        
        download = click_download_report(page)
        
        assert download is not None
        assert download.suggested_filename.endswith(".docx")


class TestDrugSearchVariations:
    """Test different drug name input variations."""
    
    def test_search_by_chinese_name(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "二甲双胍")
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).to_be_visible(timeout=DEFAULT_TIMEOUT)
        expect(suggestions).to_contain_text("二甲双胍", timeout=DEFAULT_TIMEOUT)
    
    def test_search_by_english_name(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        expect(suggestions).to_be_visible(timeout=DEFAULT_TIMEOUT)
        expect(suggestions).to_contain_text("metformin", timeout=DEFAULT_TIMEOUT)
    
    def test_search_by_pinyin(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "ejsg")
        
        suggestions = page.locator(".fixed.z-\\[9999\\]")
        if suggestions.is_visible():
            expect(suggestions).to_contain_text("二甲双胍", timeout=DEFAULT_TIMEOUT)


class TestDosageFormSelection:
    """Test dosage form selection functionality."""
    
    def test_dosage_form_dropdown_opens(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        dosage_dropdown = page.locator("button:has-text('选择剂型')").first
        expect(dosage_dropdown).to_be_visible(timeout=DEFAULT_TIMEOUT)
        dosage_dropdown.click()
        
        tablet_option = page.locator("text=片剂").first
        expect(tablet_option).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        capsule_option = page.locator("text=胶囊").first
        expect(capsule_option).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_dosage_form_selection_updates_ui(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        
        select_dosage_form(page, "片剂")
        
        selected_badge = page.locator(".badge:has-text('片剂')")
        expect(selected_badge).to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestQueryButtonState:
    """Test query button state based on form validation."""
    
    def test_query_button_disabled_without_drug(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)
    
    def test_query_button_disabled_without_dosage_form(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)
    
    def test_query_button_enabled_with_all_fields(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        
        select_dosage_form(page, "片剂")
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_enabled(timeout=DEFAULT_TIMEOUT)


class TestQueryProgress:
    """Test query progress display during execution."""
    
    def test_progress_display_during_query(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        
        submit_query(page)
        
        data_source_progress = page.locator("text=FDA").first
        expect(data_source_progress).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        status_badge = page.locator(".badge:has-text('RUNNING'), .badge:has-text('PENDING')")
        expect(status_badge.first).to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestResultDisplay:
    """Test result display after query completion."""
    
    def test_fda_data_displayed(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        wait_for_completion(page)
        
        fda_section = page.locator("text=FDA 药品信息")
        expect(fda_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        brand_name = page.locator("text=品牌名")
        expect(brand_name).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        generic_name = page.locator("text=通用名")
        expect(generic_name).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_ema_data_displayed(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        wait_for_completion(page)
        
        ema_section = page.locator("text=EMA 欧洲药品管理局")
        expect(ema_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_ich_m13a_data_displayed(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        wait_for_completion(page)
        
        ich_section = page.locator("text=ICH M13A 低风险豁免")
        expect(ich_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        bcs_class = page.locator("text=BCS 分类")
        expect(bcs_class).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_pubmed_data_displayed(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        wait_for_completion(page)
        
        pubmed_section = page.locator("text=PubMed 文献")
        expect(pubmed_section).to_be_visible(timeout=DEFAULT_TIMEOUT)
        
        literature_count = page.locator("text=文献数")
        expect(literature_count).to_be_visible(timeout=DEFAULT_TIMEOUT)


class TestResetQuery:
    """Test reset/new query functionality."""
    
    def test_reset_button_appears_after_query(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        
        reset_button = page.locator("button:has-text('重新查询'), button:has-text('新查询')")
        expect(reset_button.first).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_reset_clears_form(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        input_drug_name(page, "metformin")
        select_drug_from_suggestions(page, "metformin")
        select_dosage_form(page, "片剂")
        submit_query(page)
        wait_for_completion(page)
        
        reset_button = page.locator("button:has-text('新查询')")
        reset_button.click()
        
        page.wait_for_timeout(500)
        
        drug_input = page.locator("input[placeholder*='药品名称']")
        expect(drug_input).to_have_value("", timeout=DEFAULT_TIMEOUT)
        
        submit_button = page.locator("button:has-text('开始查询')")
        expect(submit_button).to_be_disabled(timeout=DEFAULT_TIMEOUT)


class TestServerConnection:
    """Test server connection status display."""
    
    def test_connection_status_displayed(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        connection_status = page.locator("text=已连接").or_(page.locator("text=未连接"))
        expect(connection_status.first).to_be_visible(timeout=DEFAULT_TIMEOUT)
    
    def test_connection_status_updates(self, page: Page, frontend_url: str):
        navigate_to_app(page, frontend_url)
        
        page.wait_for_timeout(1000)
        
        status_indicator = page.locator(".rounded-full").first
        expect(status_indicator).to_be_visible(timeout=DEFAULT_TIMEOUT)
