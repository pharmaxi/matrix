#!/usr/bin/env python3
"""
测试 HTTP 请求功能
"""

import sys
import os
import httpx
import traceback

print("=== HTTP 请求测试 ===")
print(f"Python 版本: {sys.version}")

# 测试 1: 测试基本 HTTP 请求
print("\n1. 测试基本 HTTP 请求:")
try:
    url = "https://api.fda.gov/drug/label.json"
    params = {"search": 'openfda.generic_name:"dapagliflozin"', "limit": 3}
    timeout = httpx.Timeout(15.0, connect=8.0)
    
    print("   发送 HTTP 请求...")
    response = httpx.get(url, params=params, timeout=timeout)
    print(f"   状态码: {response.status_code}")
    print("   ✓ HTTP 请求成功")
    
    # 测试 2: 测试 JSON 解析
    print("\n2. 测试 JSON 解析:")
    try:
        data = response.json()
        print(f"   结果类型: {type(data)}")
        print(f"   结果包含 'results': {'results' in data}")
        if 'results' in data:
            print(f"   结果数量: {len(data['results'])}")
        print("   ✓ JSON 解析成功")
    except Exception as e:
        print(f"   ✗ JSON 解析失败: {e}")
        traceback.print_exc()
        
except Exception as e:
    print(f"   ✗ HTTP 请求失败: {e}")
    traceback.print_exc()

# 测试 3: 测试带重试的 HTTP 请求
print("\n3. 测试带重试的 HTTP 请求:")
try:
    def fetch_with_retry(url, params, timeout):
        """带指数退避的 GET 请求"""
        max_retries = 3
        retry_delays = (1, 2, 4)  # 秒（指数退避）
        last_err = Exception("unknown")
        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.get(url, params=params)
                    resp.raise_for_status()
                    return resp
            except httpx.HTTPError as e:
                last_err = e
                if attempt < max_retries - 1:
                    import time
                    print(f"   重试 {attempt+1}/{max_retries}...")
                    time.sleep(retry_delays[attempt])
        raise last_err
    
    url = "https://api.fda.gov/drug/label.json"
    params = {"search": 'openfda.generic_name:"dapagliflozin"', "limit": 3}
    timeout = httpx.Timeout(15.0, connect=8.0)
    
    print("   发送带重试的 HTTP 请求...")
    response = fetch_with_retry(url, params, timeout)
    print(f"   状态码: {response.status_code}")
    print("   ✓ 带重试的 HTTP 请求成功")
    
except Exception as e:
    print(f"   ✗ 带重试的 HTTP 请求失败: {e}")
    traceback.print_exc()

print("\n=== 测试完成 ===")
