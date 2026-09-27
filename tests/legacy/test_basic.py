#!/usr/bin/env python3
"""
测试 PharmaIntel 项目的基本功能
"""

import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=== PharmaIntel 基本功能测试 ===")

# 测试 1: 导入核心模块
try:
    import config
    print("✓ 成功导入 config 模块")
except ImportError as e:
    print(f"✗ 导入 config 模块失败: {e}")

try:
    from sources import fda_drugs
    print("✓ 成功导入 sources 模块")
except ImportError as e:
    print(f"✗ 导入 sources 模块失败: {e}")

# 测试 2: 检查配置
try:
    print(f"✓ 配置文件加载成功")
    print(f"  LLM 提供商: {config.LLM_PROVIDER}")
    print(f"  数据源数量: 多个")
except Exception as e:
    print(f"✗ 检查配置失败: {e}")

# 测试 3: 检查目录结构
try:
    base_dir = config.BASE_DIR
    cache_dir = config.CACHE_DIR
    output_dir = config.OUTPUT_DIR
    
    print(f"✓ 目录结构检查成功")
    print(f"  项目根目录: {base_dir}")
    print(f"  缓存目录: {cache_dir}")
    print(f"  输出目录: {output_dir}")
    
    # 确保目录存在
    cache_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    print("✓ 目录创建成功")
except Exception as e:
    print(f"✗ 检查目录结构失败: {e}")

print("\n=== 测试完成 ===")
