#!/usr/bin/env python3
"""
测试 FDA 模块的简化版本，跳过品牌名补搜
"""

import sys
import os
import asyncio
import traceback

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources.fda_drugs import fetch_fda_label, parse_fda_api_response, _wrap_result

print("=== FDA 模块简化测试 ===")
print(f"Python 版本: {sys.version}")

async def test_fda_simple():
    drug_name = "dapagliflozin"
    print(f"测试药品: {drug_name}")
    
    try:
        # 直接调用 fetch_fda_label 函数
        print("\n1. 调用 fetch_fda_label 函数...")
        raw_data = fetch_fda_label(drug_name)
        print(f"   结果类型: {type(raw_data)}")
        print(f"   结果包含 'results': {'results' in raw_data}")
        if 'results' in raw_data:
            print(f"   结果数量: {len(raw_data['results'])}")
        
        # 解析结果
        print("\n2. 调用 parse_fda_api_response 函数...")
        parsed = parse_fda_api_response(raw_data, drug_name)
        print(f"   状态: {parsed.get('status')}")
        print(f"   品牌名: {parsed.get('brand_name')}")
        print(f"   通用名: {parsed.get('generic_name')}")
        print(f"   制造商: {parsed.get('manufacturer')}")
        print(f"   申请号: {parsed.get('application_number')}")
        
        # 包装结果
        print("\n3. 调用 _wrap_result 函数...")
        wrapped = _wrap_result(parsed, drug_name)
        print(f"   状态: {wrapped.get('status')}")
        print(f"   品牌名: {wrapped.get('brand_name')}")
        print(f"   通用名: {wrapped.get('generic_name')}")
        print("   ✓ 测试成功")
        
    except Exception as e:
        print(f"   ✗ 测试失败: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    try:
        asyncio.run(test_fda_simple())
    except Exception as e:
        print(f"✗ 测试过程中发生错误: {e}")
        traceback.print_exc()
    print("\n=== 测试完成 ===")
