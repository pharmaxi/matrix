#!/usr/bin/env python3
"""
简单测试 HTTP 请求功能
"""

import sys
import os
import httpx

print("=== 简单 HTTP 请求测试 ===")
print(f"Python 版本: {sys.version}")

# 测试 HTTP 请求
try:
    url = "https://api.fda.gov/drug/label.json"
    params = {"search": 'openfda.generic_name:"dapagliflozin"', "limit": 3}
    timeout = httpx.Timeout(15.0, connect=8.0)
    
    print("\n发送 HTTP 请求到 FDA API...")
    response = httpx.get(url, params=params, timeout=timeout)
    print(f"状态码: {response.status_code}")
    
    # 测试 JSON 解析
    print("\n解析 JSON 响应...")
    data = response.json()
    print(f"结果类型: {type(data)}")
    print(f"包含 'results': {'results' in data}")
    if 'results' in data:
        print(f"结果数量: {len(data['results'])}")
    
    print("\n✓ 测试成功")
    
except Exception as e:
    print(f"\n✗ 测试失败: {e}")
    import traceback
    traceback.print_exc()

print("\n=== 测试完成 ===")
