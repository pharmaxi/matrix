#!/usr/bin/env python3
"""
测试 FDA 模块的异步处理
"""

import sys
import os
import asyncio
import traceback
import httpx

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sources import fda_drugs

print("=== FDA 模块异步测试 ===")
print(f"Python 版本: {sys.version}")

async def test_fda_async():
    drug_name = "dapagliflozin"
    print(f"测试药品: {drug_name}")
    
    # 测试 1: 直接测试 HTTP 请求
    print("\n1. 测试直接 HTTP 请求:")
    try:
        url = "https://api.fda.gov/drug/label.json"
        params = {"search": f'openfda.generic_name:"{drug_name}"', "limit": 3}
        timeout = httpx.Timeout(15.0, connect=8.0)
        
        print("   发送 HTTP 请求...")
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=timeout)
        print(f"   状态码: {response.status_code}")
        print("   ✓ HTTP 请求成功")
        
        # 测试 2: 测试 fetch_fda_label 函数
        print("\n2. 测试 fetch_fda_label 函数:")
        try:
            from sources.fda_drugs import fetch_fda_label
            print("   调用 fetch_fda_label 函数...")
            result = fetch_fda_label(drug_name)
            print(f"   结果类型: {type(result)}")
            if isinstance(result, dict):
                print(f"   结果包含 'results': {'results' in result}")
                if 'results' in result:
                    print(f"   结果数量: {len(result['results'])}")
            print("   ✓ fetch_fda_label 函数测试成功")
        except Exception as e:
            print(f"   ✗ fetch_fda_label 函数测试失败: {e}")
            traceback.print_exc()
        
        # 测试 3: 测试 parse_fda_api_response 函数
        print("\n3. 测试 parse_fda_api_response 函数:")
        try:
            from sources.fda_drugs import parse_fda_api_response
            print("   调用 parse_fda_api_response 函数...")
            parsed = parse_fda_api_response(result, drug_name)
            print(f"   状态: {parsed.get('status')}")
            print(f"   品牌名: {parsed.get('brand_name')}")
            print(f"   通用名: {parsed.get('generic_name')}")
            print("   ✓ parse_fda_api_response 函数测试成功")
        except Exception as e:
            print(f"   ✗ parse_fda_api_response 函数测试失败: {e}")
            traceback.print_exc()
            
    except Exception as e:
        print(f"   ✗ HTTP 请求失败: {e}")
        traceback.print_exc()
    
    # 测试 4: 测试异步 query 函数
    print("\n4. 测试异步 query 函数:")
    try:
        print("   调用异步 query 函数...")
        result = await fda_drugs.query(drug_name)
        print(f"   状态: {result.get('status')}")
        print(f"   品牌名: {result.get('brand_name')}")
        print(f"   通用名: {result.get('generic_name')}")
        print("   ✓ 异步 query 函数测试成功")
    except Exception as e:
        print(f"   ✗ 异步 query 函数测试失败: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    try:
        asyncio.run(test_fda_async())
    except Exception as e:
        print(f"✗ 测试过程中发生错误: {e}")
        traceback.print_exc()
    print("\n=== 测试完成 ===")
