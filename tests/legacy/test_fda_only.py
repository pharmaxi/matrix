#!/usr/bin/env python3
"""
只测试 FDA 模块的功能
"""

import sys
import os
import asyncio
import traceback

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources import fda_drugs

print("=== FDA 模块测试 ===")
print(f"Python 版本: {sys.version}")

async def test_fda_only():
    drug_name = "dapagliflozin"
    print(f"测试药品: {drug_name}")
    
    try:
        print("\n调用 FDA 模块的 query 函数...")
        result = await fda_drugs.query(drug_name)
        print(f"状态: {result.get('status')}")
        print(f"品牌名: {result.get('brand_name')}")
        print(f"通用名: {result.get('generic_name')}")
        print(f"制造商: {result.get('manufacturer')}")
        print(f"申请号: {result.get('application_number')}")
        print("✓ 测试成功")
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    try:
        asyncio.run(test_fda_only())
    except Exception as e:
        print(f"✗ 测试过程中发生错误: {e}")
        traceback.print_exc()
    print("\n=== 测试完成 ===")
