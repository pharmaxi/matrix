"""Step 1: Navigate to the page and take initial screenshot + DOM inspection"""
from playwright.sync_api import sync_playwright
import os

SCREENSHOT_DIR = r"d:\agent\0.PharmaIntel\test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    
    # Navigate
    page.goto('http://localhost:5173/', timeout=30000)
    page.wait_for_load_state('networkidle')
    
    # Screenshot 1: Initial page
    page.screenshot(path=os.path.join(SCREENSHOT_DIR, '01_initial_page.png'), full_page=True)
    print("Screenshot 1: Initial page saved")
    
    # Inspect DOM - find all inputs, buttons, selects
    inputs = page.locator('input').all()
    print(f"\nFound {len(inputs)} input elements:")
    for i, inp in enumerate(inputs):
        tag = inp.evaluate("el => el.tagName")
        input_type = inp.evaluate("el => el.type || 'N/A'")
        input_name = inp.evaluate("el => el.name || 'N/A'")
        input_placeholder = inp.evaluate("el => el.placeholder || 'N/A'")
        input_id = inp.evaluate("el => el.id || 'N/A'")
        input_class = inp.evaluate("el => el.className || 'N/A'")
        print(f"  [{i}] tag={tag}, type={input_type}, name={input_name}, placeholder={input_placeholder}, id={input_id}, class={input_class[:80]}")
    
    buttons = page.locator('button').all()
    print(f"\nFound {len(buttons)} button elements:")
    for i, btn in enumerate(buttons):
        btn_text = btn.evaluate("el => el.textContent || 'N/A'")
        btn_type = btn.evaluate("el => el.type || 'N/A'")
        btn_class = btn.evaluate("el => el.className || 'N/A'")
        btn_disabled = btn.evaluate("el => el.disabled")
        print(f"  [{i}] text='{btn_text.strip()[:50]}', type={btn_type}, disabled={btn_disabled}, class={btn_class[:80]}")
    
    selects = page.locator('select').all()
    print(f"\nFound {len(selects)} select elements:")
    for i, sel in enumerate(selects):
        sel_name = sel.evaluate("el => el.name || 'N/A'")
        sel_id = sel.evaluate("el => el.id || 'N/A'")
        sel_class = sel.evaluate("el => el.className || 'N/A'")
        print(f"  [{i}] name={sel_name}, id={sel_id}, class={sel_class[:80]}")
    
    # Also check for any dropdown-like elements (divs with role or custom dropdowns)
    dropdowns = page.locator('[role="listbox"], [role="combobox"], [class*="dropdown"], [class*="select"]').all()
    print(f"\nFound {len(dropdowns)} dropdown-like elements:")
    for i, dd in enumerate(dropdowns):
        dd_role = dd.evaluate("el => el.getAttribute('role') || 'N/A'")
        dd_class = dd.evaluate("el => el.className || 'N/A'")
        print(f"  [{i}] role={dd_role}, class={dd_class[:80]}")
    
    # Print page title
    print(f"\nPage title: {page.title()}")
    
    # Print page URL
    print(f"Page URL: {page.url}")
    
    browser.close()
