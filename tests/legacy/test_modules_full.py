#!/usr/bin/env python3
"""
1. 移走 cde.py（依赖 playwright，阻塞所有导入）
2. 测试其他所有模块
3. 恢复 cde.py
4. 输出完整报告
"""
import sys, os, shutil, subprocess, tempfile

CDE_SRC = '/workspace/仿制药开发/sources/cde.py'
CDE_BAK = '/tmp/cde_backup.py'

def run_tests():
    # 移走 cde.py（测试其他模块时需要）
    if os.path.exists(CDE_SRC):
        shutil.copy(CDE_SRC, CDE_BAK)
        os.remove(CDE_SRC)
        print("✅ cde.py 已移走（避免 playwright import 阻塞）")
    else:
        print("⚠️  cde.py 不在原位，跳过移走")

    sys.path.insert(0, '/workspace/仿制药开发')
    sys.path.insert(0, '/workspace/仿制药开发/pylibs')

    # ── 测试1：sources 包导入 ──────────────────────────
    print("\n=== 测试：sources 包导入 ===")
    try:
        import sources
        print("  ✅ import sources 成功")
        names = ['fda_drugs','ema','pubmed','ich_m13a','dailymed',
                 'fda_guidance','fda_review','nmpa','pmda',
                 'cde_yzxpj','cde_reflisted']
        for n in names:
            m = getattr(sources, n, None)
            src = getattr(m,'get_source_name',lambda:'?')() if m else '❌NOT FOUND'
            print(f"    {'✅' if m else '❌'} {n}: {src}")
    except Exception as e:
        print(f"  ❌ import sources 失败: {e}")

    # ── 测试2：drug_map（独立文件）────────────────────
    print("\n=== 测试：drug_map ===")
    try:
        import drug_map
        brands = drug_map.get_brands_for_inn('atorvastatin')
        print(f"  ✅ drug_map.get_brands_for_inn('atorvastatin') = {brands}")
    except Exception as e:
        print(f"  ❌ drug_map: {e}")

    # ── 测试3：config 配置──────────────────────────────
    print("\n=== 测试：config 配置 ===")
    try:
        import config
        items = ['ENABLE_FDA_DRUGS','ENABLE_EMA','ENABLE_CDE',
                  'CDE_SEARCH_URL','CDE_MAX_RECORDS']
        for k in items:
            v = getattr(config, k, '❌缺失')
            print(f"  {'✅' if v != '❌缺失' else '❌'} {k} = {v}")
    except Exception as e:
        print(f"  ❌ config: {e}")

    # ── 测试4：query.py 语法 ──────────────────────────
    print("\n=== 测试：query.py 语法 ===")
    try:
        import py_compile
        py_compile.compile('/workspace/仿制药开发/query.py', doraise=True)
        print("  ✅ query.py 语法正确")
    except Exception as e:
        print(f"  ❌ query.py 语法错误: {e}")

    # ── 测试5：main.py 语法 ──────────────────────────
    print("\n=== 测试：main.py 语法 ===")
    try:
        import py_compile
        py_compile.compile('/workspace/仿制药开发/main.py', doraise=True)
        print("  ✅ main.py 语法正确")
    except Exception as e:
        print(f"  ❌ main.py 语法错误: {e}")

    print()

if __name__ == '__main__':
    print("=" * 55)
    print("PharmaIntel 全模块沙箱测试")
    print("=" * 55)
    run_tests()
    print()

    # 恢复 cde.py
    if os.path.exists(CDE_BAK):
        shutil.copy(CDE_BAK, CDE_SRC)
        os.remove(CDE_BAK)
        print("✅ cde.py 已恢复")
    else:
        print("⚠️  cde.py 备份不存在，跳过恢复")

    print("\n" + "=" * 55)
    print("注意：CDE(query)模块需要本地 playwright 环境")
    print("本地验证：pip install -r requirements.txt")
    print("         playwright install chromium")
    print("         python query.py empagliflozin --format excel")
    print("=" * 55)
