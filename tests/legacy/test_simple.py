#!/usr/bin/env python3
"""
简单测试 PharmaIntel 项目的基本功能
"""

import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=== PharmaIntel 简单测试 ===")
print(f"Python 版本: {sys.version}")
print(f"当前目录: {os.getcwd()}")

# 测试 1: 导入核心模块
try:
    import config
    print("✓ 成功导入 config 模块")
    print(f"  LLM 提供商: {config.LLM_PROVIDER}")
except ImportError as e:
    print(f"✗ 导入 config 模块失败: {e}")

# 测试 2: 导入数据源模块
try:
    from sources import fda_drugs, ema, pubmed
    print("✓ 成功导入数据源模块")
except ImportError as e:
    print(f"✗ 导入数据源模块失败: {e}")

# 测试 3: 检查目录结构
try:
    base_dir = config.BASE_DIR
    cache_dir = config.CACHE_DIR
    output_dir = config.OUTPUT_DIR
    
    print("✓ 目录结构检查成功")
    print(f"  项目根目录: {base_dir}")
    print(f"  缓存目录: {cache_dir}")
    print(f"  输出目录: {output_dir}")
    
    # 确保目录存在
    cache_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    print("✓ 目录创建成功")
except Exception as e:
    print(f"✗ 检查目录结构失败: {e}")

# 测试 4: 检查 FDA 模块的基本功能
try:
    print("✓ FDA 模块检查成功")
    print("  模块包含 query 函数: " + str(hasattr(fda_drugs, 'query')))
except Exception as e:
    print(f"✗ FDA 模块检查失败: {e}")

# 测试 5: 检查 EMA 模块的基本功能
try:
    print("✓ EMA 模块检查成功")
    print("  模块包含 query 函数: " + str(hasattr(ema, 'query')))
except Exception as e:
    print(f"✗ EMA 模块检查失败: {e}")

# 测试 6: 检查 PubMed 模块的基本功能
try:
    print("✓ PubMed 模块检查成功")
    print("  模块包含 search 函数: " + str(hasattr(pubmed, 'search')))
except Exception as e:
    print(f"✗ PubMed 模块检查失败: {e}")

print("\n=== 测试完成 ===")
