#!/usr/bin/env python3
"""实际API查询测试（EMA + CDE参比制剂 + drug_map）"""
import sys, asyncio, types

# mock playwright（让 cde 不阻塞）
fa = types.ModuleType('playwright.async_api')
fp = types.ModuleType('playwright')
sys.modules['playwright'] = fp
sys.modules['playwright.async_api'] = fa

sys.path.insert(0, '/workspace/仿制药开发')
sys.path.insert(0, '/workspace/仿制药开发/pylibs')

import sources, drug_map

async def run():
    # 1. EMA 真实查询
    print("=== EMA 查询测试（dapagliflozin）===")
    r = await sources.ema.query('dapagliflozin')
    print(f"  status: {r['status']}")
    for p in r.get('products', [])[:2]:
        print(f"  {p.get('title')} | {p.get('inn')} | {p.get('holder')}")

    # 2. CDE参比制剂（内置缓存）
    print("\n=== CDE参比制剂测试（dapagliflozin）===")
    r2 = await sources.cde_reflisted.query('dapagliflozin')
    print(f"  status: {r2['status']}")
    for p in r2.get('records', [])[:2]:
        print(f"  {p.get('drug_name')} | {p.get('brand_name')} | {p.get('batch')} | {p.get('holder')}")

    # 3. drug_map
    print("\n=== drug_map ===")
    print(f"  empagliflozin 品牌名: {drug_map.get_brands_for_inn('empagliflozin')}")
    print(f"  JARDIANCE INN: {drug_map.get_inn_for_brand('JARDIANCE')}")
    print(f"  metformin 品牌名: {drug_map.get_brands_for_inn('metformin')}")

asyncio.run(run())
print("\n✅ 实际查询测试完成")
