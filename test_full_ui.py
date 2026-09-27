"""Full UI test for PharmaIntel frontend"""
from playwright.sync_api import sync_playwright
import os
import time

SCREENSHOT_DIR = r"d:\agent\0.PharmaIntel\test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    
    # ===== Step 1: Navigate to the page =====
    print("Step 1: Navigating to http://localhost:5173/ ...")
    page.goto('http://localhost:5173/', timeout=30000)
    page.wait_for_load_state('networkidle')
    
    # ===== Step 2: Take screenshot of initial page =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '01_initial_page.png'), full_page=True)
    print("Screenshot 1: Initial page saved")
    
    # ===== Step 3: Type "metformin" into drug name input =====
    print("\nStep 3: Typing 'metformin' into drug name input...")
    drug_input = page.locator('input[placeholder*="请输入药品名称"]')
    drug_input.click()
    drug_input.fill('metformin')
    # Type character by character to trigger autocomplete
    drug_input.fill('')
    for char in 'metformin':
        drug_input.type(char, delay=100)
    
    # ===== Step 4: Wait for autocomplete suggestions and select metformin =====
    print("Step 4: Waiting for autocomplete suggestions...")
    try:
        # Wait for autocomplete dropdown to appear
        page.wait_for_selector('[class*="autocomplete"], [class*="suggestion"], [class*="dropdown"], [role="option"], [class*="list-item"]', timeout=5000)
        print("Autocomplete dropdown appeared")
    except Exception as e:
        print(f"Autocomplete dropdown wait timed out, trying alternative selectors...")
        # Try to find any visible list/dropdown items
        page.wait_for_timeout(2000)
    
    # Take screenshot showing autocomplete
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '02_autocomplete_suggestions.png'), full_page=True)
    print("Screenshot 2: Autocomplete suggestions saved")
    
    # Find and click the metformin suggestion
    suggestion_found = False
    # Try various selectors for autocomplete items
    selectors_to_try = [
        'text=metformin',
        '[class*="autocomplete"] >> text=metformin',
        '[class*="suggestion"] >> text=metformin',
        '[class*="item"] >> text=metformin',
        '[role="option"]',
    ]
    
    for sel in selectors_to_try:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=1000):
                loc.click()
                suggestion_found = True
                print(f"Clicked suggestion using selector: {sel}")
                break
        except:
            continue
    
    if not suggestion_found:
        print("Could not find autocomplete suggestion, trying to find any visible option...")
        # List all visible elements that might be suggestions
        all_visible = page.evaluate("""() => {
            const elements = document.querySelectorAll('*');
            const visible = [];
            for (const el of elements) {
                if (el.textContent && el.textContent.toLowerCase().includes('metformin') && el.offsetParent !== null) {
                    visible.push({
                        tag: el.tagName,
                        text: el.textContent.substring(0, 100),
                        class: el.className.substring(0, 100),
                        id: el.id
                    });
                }
            }
            return visible;
        }""")
        print(f"Visible elements containing 'metformin': {all_visible}")
        
        # Try clicking on the first visible one that's not the input
        for el_info in all_visible:
            if el_info['tag'] != 'INPUT':
                try:
                    page.locator(f"{el_info['tag']} >> text=metformin").first.click()
                    suggestion_found = True
                    print(f"Clicked element: {el_info}")
                    break
                except:
                    continue
    
    if not suggestion_found:
        print("WARNING: Could not select from autocomplete. The input value should still be 'metformin'")
    
    page.wait_for_timeout(500)
    
    # ===== Step 5: Screenshot showing drug selected =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '03_drug_selected.png'), full_page=True)
    print("Screenshot 3: Drug selected saved")
    
    # ===== Step 6: Select dosage form (片剂 / tablet) =====
    print("\nStep 6: Selecting dosage form...")
    dosage_btn = page.locator('button:has-text("选择剂型")')
    dosage_btn.click()
    page.wait_for_timeout(500)
    
    # Screenshot showing dosage form dropdown
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '04_dosage_dropdown.png'), full_page=True)
    print("Screenshot 4: Dosage form dropdown saved")
    
    # Find and click 片剂 option
    dosage_selected = False
    dosage_selectors = [
        'text=片剂',
        'text= Tablet',
        '[class*="option"] >> text=片剂',
        '[class*="item"] >> text=片剂',
        '[role="option"] >> text=片剂',
    ]
    
    for sel in dosage_selectors:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=1000):
                loc.click()
                dosage_selected = True
                print(f"Selected dosage form using selector: {sel}")
                break
        except:
            continue
    
    if not dosage_selected:
        # Try to find any visible elements with 片剂
        dosage_elements = page.evaluate("""() => {
            const elements = document.querySelectorAll('*');
            const visible = [];
            for (const el of elements) {
                if (el.textContent && el.textContent.includes('片剂') && el.offsetParent !== null) {
                    visible.push({
                        tag: el.tagName,
                        text: el.textContent.substring(0, 100),
                        class: el.className.substring(0, 100)
                    });
                }
            }
            return visible;
        }""")
        print(f"Visible elements containing '片剂': {dosage_elements}")
        
        for el_info in dosage_elements:
            if el_info['tag'] != 'BUTTON' or '选择剂型' not in el_info['text']:
                try:
                    page.locator(f"text=片剂").first.click()
                    dosage_selected = True
                    print(f"Clicked dosage element: {el_info}")
                    break
                except:
                    continue
    
    if not dosage_selected:
        print("WARNING: Could not select dosage form from dropdown")
    
    page.wait_for_timeout(500)
    
    # ===== Step 7: Screenshot showing dosage form selected =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '05_dosage_selected.png'), full_page=True)
    print("Screenshot 5: Dosage form selected saved")
    
    # ===== Step 8: Make sure at least one datasource is selected =====
    print("\nStep 8: Checking datasource selection...")
    selected_datasources = page.locator('.datasource-item.selected').all()
    print(f"Currently selected datasources: {len(selected_datasources)}")
    
    if len(selected_datasources) == 0:
        # Try to select at least one datasource
        print("No datasources selected, trying to select FDA and EMA...")
        fda_checkbox = page.locator('text=FDA').first
        ema_checkbox = page.locator('text=EMA').first
        try:
            fda_checkbox.click()
            ema_checkbox.click()
            print("Selected FDA and EMA datasources")
        except Exception as e:
            print(f"Error selecting datasources: {e}")
    else:
        # Print which datasources are selected
        for ds in selected_datasources:
            try:
                text = ds.evaluate("el => el.textContent || 'N/A'")
                print(f"  Selected: {text.strip()[:50]}")
            except:
                pass
    
    # ===== Step 9: Screenshot of complete form =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '06_complete_form.png'), full_page=True)
    print("Screenshot 6: Complete form saved")
    
    # ===== Step 10: Click "开始查询" button =====
    print("\nStep 10: Clicking '开始查询' button...")
    query_btn = page.locator('button:has-text("开始查询")')
    
    # Check if button is disabled
    is_disabled = query_btn.is_disabled()
    print(f"Query button disabled: {is_disabled}")
    
    if not is_disabled:
        query_btn.click()
        print("Clicked '开始查询' button")
    else:
        print("Query button is disabled! Checking form state...")
        # Check what's missing
        drug_value = drug_input.evaluate("el => el.value")
        print(f"Drug input value: {drug_value}")
    
    # ===== Step 11: Wait for progress page =====
    print("\nStep 11: Waiting for progress page...")
    try:
        page.wait_for_url('**/progress**', timeout=10000)
        print("Progress page URL detected")
    except:
        print("Progress page URL not detected, checking current state...")
    
    page.wait_for_timeout(2000)
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '07_progress_page.png'), full_page=True)
    print("Screenshot 7: Progress page saved")
    
    # ===== Step 12: Wait for query to complete (up to 60 seconds) =====
    print("\nStep 12: Waiting for query to complete (up to 60 seconds)...")
    start_time = time.time()
    query_completed = False
    
    while time.time() - start_time < 60:
        current_url = page.url
        page_text = page.evaluate("() => document.body.innerText.substring(0, 2000)")
        
        # Check for completion indicators
        if 'result' in current_url.lower() or '结果' in page_text or '完成' in page_text or '查询完成' in page_text:
            query_completed = True
            print(f"Query appears completed! URL: {current_url}")
            break
        
        # Check for error indicators
        if '错误' in page_text or 'error' in page_text.lower() or '失败' in page_text:
            print(f"Possible error detected in page text")
            break
        
        # Take periodic screenshots
        elapsed = int(time.time() - start_time)
        if elapsed % 10 == 0 and elapsed > 0:
            page.screenshot(path=os.path.join(SCREENSHOT_DIR, f'08_progress_{elapsed}s.png'), full_page=True)
            print(f"  Progress screenshot at {elapsed}s - URL: {current_url}")
        
        page.wait_for_timeout(3000)
    
    if not query_completed:
        print(f"Query did not complete within 60 seconds")
    
    # ===== Step 13: Screenshot of results page =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '09_results_page.png'), full_page=True)
    print("Screenshot 9: Results page saved")
    
    # Print current page state
    print(f"\nFinal URL: {page.url}")
    print(f"Final page title: {page.title()}")
    
    # Get page text for analysis
    page_text = page.evaluate("() => document.body.innerText.substring(0, 3000)")
    print(f"\nPage text (first 3000 chars):\n{page_text}")
    
    browser.close()
    print("\nTest completed!")
