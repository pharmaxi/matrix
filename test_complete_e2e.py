"""Complete end-to-end UI test for PharmaIntel - fresh start"""
from playwright.sync_api import sync_playwright
import os
import time

SCREENSHOT_DIR = r"d:\agent\0.PharmaIntel\test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    
    # ===== Step 1 & 2: Navigate and screenshot initial page =====
    print("Step 1-2: Navigate to page and take initial screenshot...")
    page.goto('http://localhost:5173/', timeout=30000)
    page.wait_for_load_state('networkidle')
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '01_initial_page.png'), full_page=True)
    print("  Screenshot 1 saved: 01_initial_page.png")
    
    # ===== Step 3: Type "metformin" =====
    print("\nStep 3: Type 'metformin' into drug name input...")
    drug_input = page.locator('input[placeholder*="请输入药品名称"]')
    drug_input.click()
    # Type slowly to trigger autocomplete
    for char in 'metformin':
        drug_input.type(char, delay=150)
    
    print("  Typed 'metformin'")
    
    # ===== Step 4: Wait for autocomplete and select =====
    print("\nStep 4: Wait for autocomplete suggestions...")
    page.wait_for_timeout(2000)  # Wait for API response
    
    # Take screenshot of autocomplete
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '02_autocomplete.png'), full_page=True)
    print("  Screenshot 2 saved: 02_autocomplete.png")
    
    # Try to find and click the metformin suggestion
    # First, let's see what's visible
    visible_suggestions = page.evaluate("""() => {
        const items = document.querySelectorAll('[class*="suggestion"], [class*="autocomplete"], [class*="option"], [role="option"], [class*="item"]');
        const results = [];
        for (const item of items) {
            if (item.offsetParent !== null && item.textContent.trim()) {
                results.push({
                    text: item.textContent.substring(0, 100).trim(),
                    tag: item.tagName,
                    class: item.className.substring(0, 100)
                });
            }
        }
        return results;
    }""")
    print(f"  Visible suggestion items: {visible_suggestions}")
    
    # Try clicking metformin text
    try:
        metformin_option = page.locator('text=二甲双胍').first
        if metformin_option.is_visible(timeout=2000):
            metformin_option.click()
            print("  Selected '二甲双胍' from autocomplete")
        else:
            raise Exception("Not visible")
    except:
        try:
            metformin_option = page.locator('text=Metformin').first
            if metformin_option.is_visible(timeout=2000):
                metformin_option.click()
                print("  Selected 'Metformin' from autocomplete")
            else:
                raise Exception("Not visible")
        except:
            try:
                page.locator('text=metformin').first.click()
                print("  Selected 'metformin' text")
            except:
                print("  WARNING: Could not select from autocomplete")
    
    page.wait_for_timeout(1000)
    
    # ===== Step 5: Screenshot showing drug selected =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '03_drug_selected.png'), full_page=True)
    print("\nStep 5: Screenshot 3 saved: 03_drug_selected.png")
    
    # Verify drug is selected
    drug_value = drug_input.evaluate("el => el.value")
    print(f"  Drug input value: '{drug_value}'")
    
    # Check if there's a selected drug indicator
    selected_drug = page.evaluate("""() => {
        const el = document.querySelector('[class*="selected"], [class*="Selected"]');
        if (el) return el.textContent.substring(0, 100);
        return null;
    }""")
    if selected_drug:
        print(f"  Selected drug indicator: {selected_drug}")
    
    # ===== Step 6: Select dosage form =====
    print("\nStep 6: Select dosage form (片剂)...")
    dosage_btn = page.locator('button:has-text("选择剂型")')
    dosage_btn.click()
    page.wait_for_timeout(800)
    
    # Screenshot of dosage dropdown
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '04_dosage_dropdown.png'), full_page=True)
    print("  Screenshot 4 saved: 04_dosage_dropdown.png")
    
    # Find dosage options
    dosage_options = page.evaluate("""() => {
        const all = document.querySelectorAll('*');
        const options = [];
        for (const el of all) {
            const text = el.textContent.trim();
            if ((text.includes('片剂') || text.includes('Tablet') || text.includes('胶囊') || text.includes('注射')) 
                && el.offsetParent !== null 
                && el.tagName !== 'BUTTON') {
                options.push({
                    tag: el.tagName,
                    text: text.substring(0, 80),
                    class: el.className.substring(0, 80)
                });
            }
        }
        return options.slice(0, 10);
    }""")
    print(f"  Dosage options found: {dosage_options}")
    
    # Click 片剂
    try:
        tablet_option = page.locator('text=片剂').first
        tablet_option.click()
        print("  Selected '片剂'")
    except Exception as e:
        print(f"  Error selecting 片剂: {e}")
    
    page.wait_for_timeout(500)
    
    # ===== Step 7: Screenshot showing dosage form selected =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '05_dosage_selected.png'), full_page=True)
    print("\nStep 7: Screenshot 5 saved: 05_dosage_selected.png")
    
    # ===== Step 8: Check datasource selection =====
    print("\nStep 8: Checking datasource selection...")
    selected_ds = page.locator('.datasource-item.selected').all()
    print(f"  Selected datasources: {len(selected_ds)}")
    for ds in selected_ds:
        try:
            text = ds.evaluate("el => el.textContent || 'N/A'")
            print(f"    - {text.strip()[:60]}")
        except:
            pass
    
    # ===== Step 9: Screenshot of complete form =====
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '06_complete_form.png'), full_page=True)
    print("\nStep 9: Screenshot 6 saved: 06_complete_form.png")
    
    # ===== Step 10: Click "开始查询" =====
    print("\nStep 10: Clicking '开始查询'...")
    query_btn = page.locator('button:has-text("开始查询")')
    is_disabled = query_btn.is_disabled()
    print(f"  Button disabled: {is_disabled}")
    
    if not is_disabled:
        query_btn.click()
        print("  Clicked '开始查询'")
    else:
        print("  ERROR: Button is disabled!")
        # Debug: check form state
        page_text = page.evaluate("() => document.body.innerText.substring(0, 2000)")
        print(f"  Page text: {page_text[:500]}")
    
    # ===== Step 11: Wait for progress page =====
    print("\nStep 11: Waiting for progress page...")
    page.wait_for_timeout(3000)
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '07_progress_page.png'), full_page=True)
    print("  Screenshot 7 saved: 07_progress_page.png")
    
    # Print current state
    current_url = page.url
    page_title = page.title()
    print(f"  URL: {current_url}")
    print(f"  Title: {page_title}")
    
    # ===== Step 12: Wait for query completion (up to 90 seconds) =====
    print("\nStep 12: Waiting for query to complete (up to 90 seconds)...")
    start_time = time.time()
    query_completed = False
    last_progress_pct = -1
    poll_count = 0
    
    while time.time() - start_time < 90:
        poll_count += 1
        page_text = page.evaluate("() => document.body.innerText.substring(0, 4000)")
        current_url = page.url
        
        # Extract progress percentage
        import re
        progress_matches = re.findall(r'(\d+)%', page_text)
        current_pct = int(progress_matches[0]) if progress_matches else -1
        
        # Check for completion
        if '100%' in page_text:
            query_completed = True
            print(f"  Query reached 100%!")
            break
        
        # Check if we've moved to results view
        if '查询结果' in page_text or '/result' in current_url:
            query_completed = True
            print(f"  Results page detected!")
            break
        
        # Check if all datasources are done (no "查询中" remaining)
        if '查询中' not in page_text and current_pct > 0 and '完成' in page_text:
            # Check if there are still running queries
            running_count = page_text.count('查询中')
            if running_count == 0:
                query_completed = True
                print(f"  All datasources completed!")
                break
        
        # Print progress
        if current_pct != last_progress_pct:
            last_progress_pct = current_pct
            elapsed = int(time.time() - start_time)
            print(f"  [{elapsed}s] Progress: {current_pct}%, URL: {current_url}")
        
        # Take periodic screenshots
        if poll_count % 6 == 0:
            elapsed = int(time.time() - start_time)
            page.screenshot(path=os.path.join(SCREENSHOT_DIR, f'08_progress_{elapsed}s.png'), full_page=True)
        
        page.wait_for_timeout(5000)
    
    if not query_completed:
        elapsed = int(time.time() - start_time)
        print(f"  Query did not complete within 90 seconds (elapsed: {elapsed}s)")
    
    # ===== Step 13: Screenshot of results page =====
    page.wait_for_timeout(2000)
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '09_results_page.png'), full_page=True)
    print("\nStep 13: Screenshot 9 saved: 09_results_page.png")
    
    # Also scroll down and take more screenshots if there's content
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(500)
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '10_results_scrolled.png'), full_page=True)
    print("  Screenshot 10 saved: 10_results_scrolled.png")
    
    # Print final state
    print(f"\nFinal URL: {page.url}")
    print(f"Final title: {page.title()}")
    
    page_text = page.evaluate("() => document.body.innerText.substring(0, 5000)")
    print(f"\nFinal page text:\n{page_text}")
    
    # Check for errors
    error_indicators = ['错误', '失败', 'error', 'Error', 'failed', 'FAILED']
    found_errors = [ind for ind in error_indicators if ind in page_text]
    if found_errors:
        print(f"\n⚠️ Error indicators found: {found_errors}")
        # Extract error details
        for line in page_text.split('\n'):
            for ind in found_errors:
                if ind in line:
                    print(f"  Error line: {line.strip()[:150]}")
    
    browser.close()
    print("\n✅ Test completed!")
