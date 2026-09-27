#!/usr/bin/env python3
"""
核心功能验证测试 - 不依赖 Chromium
"""

import sys
import os
import asyncio
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("PharmaIntel 核心功能验证测试")
print("=" * 60)

# 1. 验证 httpx 和 FDA API
print("\n[1] FDA API 连接测试")
try:
    import httpx
    from sources import fda_drugs

    async def test_fda():
        result = await fda_drugs.query("rosuvastatin")
        return result

    result = asyncio.run(test_fda())
    if result.get("status") == "success":
        print(f"   ✓ FDA API 查询成功")
        print(f"     品牌名: {result.get('brand_name', 'N/A')}")
        print(f"     通用名: {result.get('generic_name', 'N/A')}")
        print(f"     制造商: {result.get('manufacturer', 'N/A')}")
    else:
        print(f"   ⚠ FDA 查询状态: {result.get('status')}")
        print(f"     错误详情: {result.get('error_detail', 'N/A')}")
except Exception as e:
    print(f"   ✗ FDA API 测试失败: {e}")
    traceback.print_exc()

# 2. 验证 EMA 模块
print("\n[2] EMA 模块测试")
try:
    from sources import ema

    async def test_ema():
        result = await ema.query("rosuvastatin")
        return result

    result = asyncio.run(test_ema())
    if result.get("status") == "success":
        print(f"   ✓ EMA API 查询成功")
    else:
        print(f"   ⚠ EMA 查询状态: {result.get('status')}")
except Exception as e:
    print(f"   ✗ EMA 模块测试失败: {e}")

# 3. 验证 PubMed 模块
print("\n[3] PubMed 模块测试")
try:
    from sources import pubmed

    async def test_pubmed():
        result = await pubmed.query("rosuvastatin")
        return result

    result = asyncio.run(test_pubmed())
    if result.get("status") == "success":
        print(f"   ✓ PubMed 查询成功，文献数: {result.get('count', 0)}")
    else:
        print(f"   ⚠ PubMed 查询状态: {result.get('status')}")
except Exception as e:
    print(f"   ✗ PubMed 模块测试失败: {e}")

# 4. 验证 CDE 模块（不含浏览器）
print("\n[4] CDE 模块导入测试")
try:
    from sources import cde
    print(f"   ✓ CDE 模块导入成功")
    print(f"     可用方法: query")
except Exception as e:
    print(f"   ✗ CDE 模块导入失败: {e}")

# 5. 验证 pdfplumber
print("\n[5] pdfplumber 测试")
try:
    import pdfplumber
    print(f"   ✓ pdfplumber 已安装")
except ImportError:
    print(f"   ⚠ pdfplumber 未安装（需要手动安装）")

print("\n" + "=" * 60)
print("核心功能验证完成")
print("=" * 60)
