#!/usr/bin/env python3
"""
简单测试网络连接
"""

import sys
import os
import socket
import traceback

print("=== 简单网络连接测试 ===")
print(f"Python 版本: {sys.version}")

# 测试 1: 测试 DNS 解析
print("\n1. 测试 DNS 解析:")
try:
    print("   解析 google.com...")
    ip = socket.gethostbyname("google.com")
    print(f"   google.com IP: {ip}")
    print("   ✓ DNS 解析成功")
except Exception as e:
    print(f"   ✗ DNS 解析失败: {e}")
    traceback.print_exc()

# 测试 2: 测试本地网络
print("\n2. 测试本地网络:")
try:
    print("   测试本地连接...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    s.connect(("127.0.0.1", 80))
    s.close()
    print("   ✓ 本地网络连接成功")
except Exception as e:
    print(f"   ✗ 本地网络连接失败: {e}")
    # 本地连接失败是正常的，因为可能没有本地服务器

# 测试 3: 测试 HTTP 连接（使用 urllib）
print("\n3. 测试 HTTP 连接:")
try:
    import urllib.request
    print("   连接 http://example.com...")
    response = urllib.request.urlopen("http://example.com", timeout=10)
    print(f"   状态码: {response.getcode()}")
    print("   ✓ HTTP 连接成功")
except Exception as e:
    print(f"   ✗ HTTP 连接失败: {e}")
    traceback.print_exc()

# 测试 4: 测试 HTTPS 连接（使用 urllib）
print("\n4. 测试 HTTPS 连接:")
try:
    import urllib.request
    print("   连接 https://example.com...")
    response = urllib.request.urlopen("https://example.com", timeout=10)
    print(f"   状态码: {response.getcode()}")
    print("   ✓ HTTPS 连接成功")
except Exception as e:
    print(f"   ✗ HTTPS 连接失败: {e}")
    traceback.print_exc()

print("\n=== 测试完成 ===")
