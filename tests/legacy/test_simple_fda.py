#!/usr/bin/env python3
"""简单 FDA API 测试"""
import httpx
import json

print("测试 FDA API...")
url = "https://api.fda.gov/drug/label.json"
params = {"search": 'openfda.generic_name:"rosuvastatin"', "limit": 1}
timeout = httpx.Timeout(15.0, connect=8.0)

try:
    print("发送请求...")
    response = httpx.get(url, params=params, timeout=timeout)
    print(f"状态码: {response.status_code}")
    data = response.json()
    results = data.get("results", [])
    if results:
        print(f"✓ FDA API 成功返回 {len(results)} 条结果")
        first = results[0]
        openfda = first.get("openfda", {})
        print(f"  品牌名: {openfda.get('brand_name', ['N/A'])[0] if openfda.get('brand_name') else 'N/A'}")
        print(f"  通用名: {openfda.get('generic_name', ['N/A'])[0] if openfda.get('generic_name') else 'N/A'}")
    else:
        print("⚠ FDA API 返回空结果")
except Exception as e:
    print(f"✗ FDA API 测试失败: {e}")

print("\n测试完成")
