#!/usr/bin/env python3
"""
综合验证脚本 - 测试 playwright、pdfplumber 和各模块功能
"""

import sys
import os
import asyncio
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("PharmaIntel 综合验证测试")
print("=" * 60)

# 1. 验证 Playwright 和 Chromium
print("\n[1] Playwright 和 Chromium 验证")
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("https://example.com", timeout=10000)
        print(f"   ✓ Chromium 启动成功，页面标题: {page.title()}")
        browser.close()
except Exception as e:
    print(f"   ✗ Chromium 启动失败: {e}")

# 2. 验证 PDF 解析 (pdfplumber)
print("\n[2] pdfplumber 功能验证")
try:
    import pdfplumber
    print("   ✓ pdfplumber 已安装")
except ImportError:
    print("   ✗ pdfplumber 未安装，尝试安装...")
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "pdfplumber", "--user"], check=True)

# 3. 验证 httpx (用于 API 请求)
print("\n[3] httpx 功能验证")
try:
    import httpx
    response = httpx.get("https://api.fda.gov/drug/label.json", params={"limit": 1}, timeout=10)
    print(f"   ✓ FDA API 连接成功 (状态码: {response.status_code})")
except Exception as e:
    print(f"   ✗ FDA API 连接失败: {e}")

# 4. 验证 FDA 数据源模块
print("\n[4] FDA 数据源模块验证")
try:
    from sources import fda_drugs
    print("   ✓ FDA 模块导入成功")

    async def test_fda():
        result = await fda_drugs.query("rosuvastatin")
        return result

    result = asyncio.run(test_fda())
    if result.get("status") == "success":
        print(f"   ✓ FDA 查询成功: {result.get('brand_name', 'N/A')}")
        print(f"     通用名: {result.get('generic_name', 'N/A')}")
    else:
        print(f"   ⚠ FDA 查询状态: {result.get('status')}")
except Exception as e:
    print(f"   ✗ FDA 模块测试失败: {e}")

# 5. 验证 CDE 模块
print("\n[5] CDE 模块验证")
try:
    from sources import cde
    print("   ✓ CDE 模块导入成功")
except Exception as e:
    print(f"   ✗ CDE 模块导入失败: {e}")

print("\n" + "=" * 60)
print("验证完成")
print("=" * 60)
