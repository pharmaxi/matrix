#!/usr/bin/env python3
"""所有模块导入测试（mock playwright）"""
import sys, types

# 完整 mock playwright（骗过 cde.py）
fake_async_api = types.ModuleType('playwright.async_api')
fake_playwright = types.ModuleType('playwright')

class FakeAsyncPlaywright:
    pass

fake_async_api.async_playwright = FakeAsyncPlaywright
sys.modules['playwright'] = fake_playwright
sys.modules['playwright.async_api'] = fake_async_api

sys.path.insert(0, '/workspace/仿制药开发')

import sources
print("sources 全部模块导入成功！")
for name in ['fda_drugs','ema','pubmed','ich_m13a','drug_map',
             'cde','cde_pub','cde_yzxpj','cde_reflisted',
             'fda_guidance','fda_review','dailymed','nmpa','pmda']:
    m = getattr(sources, name, None)
    if m is None:
        print(f"  {name}: NOT FOUND")
        continue
    src = getattr(m, 'get_source_name', lambda: '?')()
    print(f"  ✅ {name}: source={src}")

print()
# 实际 API 调用测试（httpx 需要在 pylibs）
import asyncio

async def quick_query_test(mod, drug, name):
    fn = getattr(mod, 'query', getattr(mod, 'search', getattr(mod, 'check_low_risk', None)))
    if fn is None:
        return
    try:
        r = await fn(drug)
        print(f"  {name}.query('{drug}'): status={r.get('status')}")
    except Exception as e:
        print(f"  {name}.query('{drug}'): ERROR {type(e).__name__}: {e}")

print("=== API 快速测试 ===")
asyncio.run(quick_query_test(sources.ema, 'dapagliflozin', 'ema'))
asyncio.run(quick_query_test(sources.fda_guidance, 'nifedipine', 'fda_guidance'))
print("注意：CDE/PubMed/FDA-drugs 需要真实网络，可能超时")
