"""Wait for query completion and capture final results"""
from playwright.sync_api import sync_playwright
import os
import time

SCREENSHOT_DIR = r"d:\agent\0.PharmaIntel\test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    
    # Navigate to the app
    page.goto('http://localhost:5173/', timeout=30000)
    page.wait_for_load_state('networkidle')
    
    # Check if there's an ongoing query - look for progress indicators
    page_text = page.evaluate("() => document.body.innerText")
    
    if '查询中' in page_text or '进度' in page_text or '正在查询' in page_text:
        print("Ongoing query detected, waiting for completion...")
    else:
        print("No ongoing query detected, starting a new one...")
        
        # Type metformin
        drug_input = page.locator('input[placeholder*="请输入药品名称"]')
        drug_input.click()
        for char in 'metformin':
            drug_input.type(char, delay=100)
        
        page.wait_for_timeout(2000)
        
        # Select metformin from autocomplete
        try:
            page.locator('text=metformin').first.click()
            page.wait_for_timeout(500)
        except:
            pass
        
        # Select dosage form
        dosage_btn = page.locator('button:has-text("选择剂型")')
        dosage_btn.click()
        page.wait_for_timeout(500)
        try:
            page.locator('text=片剂').first.click()
            page.wait_for_timeout(500)
        except:
            pass
        
        # Click query button
        query_btn = page.locator('button:has-text("开始查询")')
        query_btn.click()
        page.wait_for_timeout(3000)
    
    # Now wait for completion - up to 120 seconds
    print("Waiting for query to complete...")
    start_time = time.time()
    last_progress = ""
    query_completed = False
    
    while time.time() - start_time < 120:
        current_url = page.url
        page_text = page.evaluate("() => document.body.innerText.substring(0, 3000)")
        
        # Check for 100% progress or result indicators
        if '100%' in page_text or '查询结果' in page_text or 'result' in current_url.lower():
            query_completed = True
            print(f"Query completed! URL: {current_url}")
            break
        
        # Check for specific completion states
        if '查询中...' not in page_text and '正在查询' not in page_text and '进度' not in page_text:
            # Might have moved to results
            if '结果' in page_text or '药品' in page_text:
                query_completed = True
                print(f"Query likely completed (no progress indicator). URL: {current_url}")
                break
        
        # Print progress updates
        progress_match = None
        for line in page_text.split('\n'):
            if '%' in line and ('进度' in line or '完成' in line):
                progress_match = line.strip()
                break
        
        if progress_match and progress_match != last_progress:
            last_progress = progress_match
            elapsed = int(time.time() - start_time)
            print(f"  [{elapsed}s] Progress: {progress_match}")
        
        page.wait_for_timeout(5000)
    
    if not query_completed:
        print(f"Query did not complete within 120 seconds")
    
    # Take final screenshots
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '10_final_results.png'), full_page=True)
    print("Screenshot 10: Final results saved")
    
    # Also take a viewport-only screenshot
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '11_final_results_viewport.png'))
    print("Screenshot 11: Final results (viewport) saved")
    
    # Print final page state
    print(f"\nFinal URL: {page.url}")
    print(f"Final title: {page.title()}")
    
    # Get detailed page text
    page_text = page.evaluate("() => document.body.innerText.substring(0, 5000)")
    print(f"\nPage text:\n{page_text}")
    
    # Check for any error messages
    errors = page.evaluate("""() => {
        const errorElements = document.querySelectorAll('[class*="error"], [class*="Error"], [class*="alert"], [class*="Alert"]');
        const errors = [];
        for (const el of errorElements) {
            if (el.textContent && el.offsetParent !== null) {
                errors.push(el.textContent.substring(0, 200));
            }
        }
        return errors;
    }""")
    if errors:
        print(f"\nError elements found: {errors}")
    
    browser.close()
    print("\nDone!")
