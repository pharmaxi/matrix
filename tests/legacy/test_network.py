#!/usr/bin/env python3
"""
测试网络连接和 API 访问
"""

import sys
import os
import httpx

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config

print("=== 网络连接测试 ===")

# 测试 1: 测试 Minimax API 连接
print("\n1. 测试 Minimax API 连接:")
try:
    response = httpx.get(config.MINIMAX_BASE_URL, timeout=10)
    print(f"   状态码: {response.status_code}")
    print("   ✓ Minimax API 连接成功")
except Exception as e:
    print(f"   ✗ Minimax API 连接失败: {e}")

# 测试 2: 测试 FDA API 连接
print("\n2. 测试 FDA API 连接:")
try:
    fda_url = "https://api.fda.gov/drug/label.json"
    response = httpx.get(fda_url, params={"limit": 1}, timeout=10)
    print(f"   状态码: {response.status_code}")
    print("   ✓ FDA API 连接成功")
except Exception as e:
    print(f"   ✗ FDA API 连接失败: {e}")

# 测试 3: 测试 EMA API 连接
print("\n3. 测试 EMA API 连接:")
try:
    ema_url = "https://www.ema.europa.eu/en"
    response = httpx.get(ema_url, timeout=10)
    print(f"   状态码: {response.status_code}")
    print("   ✓ EMA 网站连接成功")
except Exception as e:
    print(f"   ✗ EMA 网站连接失败: {e}")

# 测试 4: 测试 PubMed API 连接
print("\n4. 测试 PubMed API 连接:")
try:
    pubmed_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    response = httpx.get(pubmed_url, params={"db": "pubmed", "term": "dapagliflozin", "retmax": 1}, timeout=10)
    print(f"   状态码: {response.status_code}")
    print("   ✓ PubMed API 连接成功")
except Exception as e:
    print(f"   ✗ PubMed API 连接失败: {e}")

# 测试 5: 测试 CDE 网站连接
print("\n5. 测试 CDE 网站连接:")
try:
    cde_url = config.CDE_SEARCH_URL
    response = httpx.get(cde_url, timeout=10)
    print(f"   状态码: {response.status_code}")
    print("   ✓ CDE 网站连接成功")
except Exception as e:
    print(f"   ✗ CDE 网站连接失败: {e}")

print("\n=== 测试完成 ===")
