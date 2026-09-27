---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022100916e42f13f708453b6c4396339e3fad02b5e6c6a97c0f3b70f7787e826fec48902204be1bb3d619d3f2c8aba867779cf65d977bb76f50a0d75942e9f2adca4f02c7d
    ReservedCode2: 304502205544acb1c544090665a19af2131ba842e87f4061bff6a516e8461616ae16be90022100cb8060296842cfdb8b6c08a9c33dd8833feb35e26ca124ebc68596f18055a094
---

# M2 EMA 数据源修复计划

**状态**：✅ 方案确定（2026-03-27）
**核心发现**：沙盒可访问 `ema.europa.eu/en/documents/report/` 下的静态 JSON 文件，anti-bot 不拦截

---

## 核心发现

### EMA JSON API 可用（沙盒验证 ✅）

| 端点 | 大小 | 记录数 | 更新时间 |
|------|------|--------|---------|
| `medicines-output-medicines_json-report_en.json` | 6.6 MB | 2674 | 每天 06:07 / 18:50 CET |
| `documents-output-epar_documents_json-report_en.json` | 27 MB | 19564 | 每天 05:50 CET |

- **不是 HTML**：`ema.europa.eu/en/documents/report/...` 是静态 JSON 文件
- **anti-bot 不拦截**：跟 HTML 网站是两套系统
- **数据字段**：`active_substance`、`name_of_medicine`、`ema_product_number`、`medicine_status`、`therapeutic_indication` 等 39 个字段

### fluvastatin 和 nifedipine 不在 EMA 中央数据库

| 药品 | EMA 数据库记录 | 说明 |
|------|-------------|------|
| fluvastatin | **0 条** | 仅国家授权，无 EMA EPAR |
| nifedipine | **0 条** | 老药，仅国家授权 |
| amlodipine | 13 条（复方） | 复方制剂有记录，单方无 |
| simvastatin | 1 条（复方） | 复方制剂有记录 |

**结论**：
- EMA 中央数据库收录"合并用药+新活性成分"
- 老单一成分药品（1990年代前批准的）通常仅获国家授权，不进 EMA EPAR 系统
- `no_epar_record` 是正确结果，不是错误

---

## 重构方案

### 旧版（v2.3/v2.4）问题

```
1. _BRAND_TO_EPAR_SLUG 硬编码映射 → 过期/缺失
2. www.ema.europa.eu/en/search/search → anti-bot 403
3. 不知道区分"anti-bot"和"真的没有EPAR"
```

### 新版（v2.5）策略

```
EMA JSON API（静态文件）→ 精确匹配 active_substance
```

### 数据流

```
query("fluvastatin")
  ↓
GET https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json
  ↓（只需下载一次，缓存复用）
搜索 active_substance 包含 "fluvastatin" 的记录
  ↓
找到 0 条 → status: "not_found"
            failure_reason: "no_ema_central_record"
            note: "fluvastatin 未在 EMA 中央数据库中出现……
                   该药品可能仅获得欧盟国家授权，未走 EMA 中央审批流程。
                   如需 EU 参比制剂，请查询各成员国药监局。"
  ↓（针对 fluvastatin 返回这个结果）
```

---

## 实施步骤

### Step 1：下载并缓存 EMA JSON（一次性）

```python
# sources/ema.py

import httpx, json, hashlib
from pathlib import Path

CACHE_FILE = Path(__file__).parent.parent / "data" / "ema_medicines_cache.json"
CACHE_TTL_HOURS = 12  # 两次更新之间

EMA_JSON_URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"

def _load_ema_cache() -> dict | None:
    """加载缓存，检查是否过期"""
    if not CACHE_FILE.exists():
        return None
    try:
        cached = json.loads(CACHE_FILE.read_text())
        age_hours = (time.time() - cached["cached_at"]) / 3600
        if age_hours > CACHE_TTL_HOURS:
            return None  # 过期
        return cached["data"]
    except Exception:
        return None

async def _refresh_ema_cache() -> dict:
    """从 EMA JSON API 下载最新数据"""
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True,
                                  headers={"Accept": "application/json"}) as client:
        r = await client.get(EMA_JSON_URL)
        r.raise_for_status()
        data = r.json()  # {"meta": {...}, "data": [...]}
    # 写缓存
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps({
        "cached_at": time.time(),
        "data": data
    }, ensure_ascii=False), encoding="utf-8")
    return data

async def get_ema_medicines_db() -> dict:
    """获取 EMA 药品数据库（缓存优先，异步更新）"""
    cached = _load_ema_cache()
    if cached is not None:
        return cached
    return await _refresh_ema_cache()
```

### Step 2：搜索函数

```python
async def query(drug_name: str) -> DataSourceResult:
    db = await get_ema_medicines_db()
    records = db.get("data", [])
    
    drug_lower = drug_name.lower()
    
    # 精确匹配 active_substance
    matched = [
        rec for rec in records
        if drug_lower in rec.get("active_substance", "").lower()
    ]
    
    if not matched:
        return {
            "status": "not_found",
            "drug_name": drug_name,
            "source": "EMA",
            "failure_reason": "no_ema_central_record",
            "note": (
                f"「{drug_name}」未在 EMA 中央药品数据库（2674个已授权药品）中找到。\n"
                f"\n"
                f"这通常意味着该药品：\n"
                f"  1. 仅获得了某个 EU 成员国的国家授权（未走 EMA 中央审批流程）\n"
                f"  2. 在 EMA 系统中没有 EPAR（欧洲公共评估报告）\n"
                f"\n"
                f"建议：\n"
                f"  1. 查询药品的 EU 国家授权情况（各成员国药监局）\n"
                f"  2. 参比制剂选择：\n"
                f"     • 原研药已在美国 FDA 批准 → 可用 FDA 批准作为参比\n"
                f"     • 考虑 ICH M13A 生物等效性指导原则\n"
            ),
            "results": [],
            "total_count": 0,
        }
    
    # 提取关键信息
    results = []
    for rec in matched:
        results.append({
            "product_name": rec.get("name_of_medicine", ""),
            "active_substance": rec.get("active_substance", ""),
            "ema_product_number": rec.get("ema_product_number", ""),
            "status": rec.get("medicine_status", ""),
            "therapeutic_indication": rec.get("therapeutic_indication", ""),
            "atc_code": rec.get("atc_code_human", ""),
            "holder": rec.get("marketing_authorisation_developer_applicant_holder", ""),
            "authorization_date": rec.get("european_commission_decision_date", ""),
        })
    
    return {
        "status": "success",
        "drug_name": drug_name,
        "source": "EMA",
        "results": results,
        "total_count": len(results),
        "failure_reason": None,
    }
```

### Step 3：弃用旧 HTML 逻辑

```
删除：
- _fetch_epar()         ← 走 HTML anti-bot 路线
- _ema_search_strict()  ← 走 HTML anti-bot 路线
- _BRAND_TO_EPAR_SLUG  ← 过期硬编码映射
- PSG_SLUG_MAP         ← 同上
- 所有 httpx + anti-bot 判断逻辑
```

---

## 验收标准（有网环境）

```python
# fluvastatin → 正确的"无记录"响应
r = asyncio.run(query("fluvastatin"))
assert r["status"] == "not_found"
assert r["failure_reason"] == "no_ema_central_record"
assert "国家授权" in r["note"] or "EMA 中央" in r["note"]

# nifedipine → 同上（老药无 EMA 记录）
r = asyncio.run(query("nifedipine"))
assert r["status"] == "not_found"
assert r["failure_reason"] == "no_ema_central_record"

# 找一个真实在 EMA 数据库里的药（模拟）
# 根据下面搜索确认有结果的药来测试
```

```bash
# 手动验证EMA数据库内容
curl -s "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json" \
  | python3 -c "
import json,sys
data = json.load(sys.stdin)
records = data['data']
# 找一条 active_substance 包含单个他汀的
for r in records:
    ap = r.get('active_substance','')
    if 'atorvastatin' in ap.lower() and ';' not in ap:
        print('Single atorvastatin:', json.dumps(r, indent=2)[:500])
        break
else:
    # 找任一有 single active substance 的记录
    for r in records[:20]:
        ap = r.get('active_substance','')
        if ';' not in ap and len(ap) > 2:
            print('Sample:', json.dumps(r, indent=2)[:500])
            break
"
```

---

## 已知限制

| 情况 | 结果 | 说明 |
|------|------|------|
| 老单一成分药品（fluvastatin 等） | not_found | 正确：该药仅国家授权 |
| 复方制剂（amlodipine+valsartan 等） | success | EMA 有记录 |
| 2004年后新批的新活性成分 | success | 有 EMA EPAR |

---

## 实施优先级

1. **立即**：实现 JSON 获取 + 缓存 + 查询逻辑
2. **立即**：删除所有 HTML/anti-bot 相关代码
3. **验证后**：测试 amlodipine（复方，有记录）
4. **验证后**：确认 fluvastatin 返回 no_ema_central_record

---

## 文件变更

| 文件 | 变更 |
|------|------|
| `sources/ema.py` | 重写：JSON API 替代 HTML 爬虫；删除 anti-bot 逻辑 |
| `sources/base.py` | 确认 `DataSourceResult` 类型不变 |
