---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304402204d8a9f5a2d39895c1f41be5ea41b55cffddee3adcde11166a605d5a76e6bd5b0022075e68e6891bea5a8a10638e12780fe009d24f986743ff38b88da2e3b35861f00
    ReservedCode2: 3045022050fc30f45860aac6215bd131213fb4f7e52faefdd7e0c9e5a008ba9bf1b380c402210081112809d413343229b45504c2ff2aa8b93298e044705608541c73079953b6c0
---

# M2 EMA 查询逻辑修复 — 验证报告

**模块**：sources/ema.py
**日期**：2026-03-27
**测试环境**：沙盒（已确认可访问 EMA JSON API）

---

## ✅ 已完成

**完全重写 ema.py**，用 EMA JSON API 静态文件替代所有 HTML 爬虫逻辑。

---

## 方案确定过程

### 关键发现

**ema-mcp（openpharma-org/ema-mcp）揭示了 EMA JSON API 路径**：
- 基础 URL：`https://www.ema.europa.eu/en/documents/report/`
- 药品数据库：`medicines-output-medicines_json-report_en.json`（6.6 MB，2674条，每天 CET 06:00/18:00 更新）
- anti-bot **不拦截 JSON 文件**，只拦截 HTML 网站

**沙盒探测确认**：
```
✅ HTTP 200 | 6,598,200 bytes | application/json
   timestamp: "2026-03-27T06:07:15Z"（当天）
```

### EMA 数据库内容分析

| 药品 | 结果 | 原因 |
|------|------|------|
| fluvastatin | 0 条 | 仅国家授权，无 EMA EPAR |
| nifedipine | 0 条 | 老药，仅国家授权 |
| amlodipine | 13 条（复方）| EMA 有复方制剂记录（amlodipine + valsartan 等）|
| simvastatin | 1 条（复方）| 同上 |

---

## 新版 v2.5 数据流

```
query("fluvastatin")
  ↓
_load_cache() → 检查 data/ema_medicines_cache.json 是否过期
  ↓（首次，缓存为空）
_fetch_ema_json()
  GET https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json
  → HTTP 200, 6.6MB JSON 写入缓存
  ↓
_match_records(2674条, "fluvastatin")
  → INN 提取：normalize_inn("fluvastatin") → "fluvastatin"
  → 搜索 active_substance 字段：0 条
  ↓
{
  "status": "not_found",
  "failure_reason": "no_ema_central_record",
  "note": "「fluvastatin」未在 EMA 中央药品数据库（2674个）中找到……",
}
```

---

## 关键代码变更

### EMA JSON 获取

```python
EMA_MEDICINES_JSON_URL = (
    "https://www.ema.europa.eu/en/documents/report/"
    "medicines-output-medicines_json-report_en.json"
)

async def _fetch_ema_json() -> dict:
    async with httpx.AsyncClient(timeout=60.0, ..., headers={"Accept": "application/json"}) as client:
        r = await client.get(EMA_MEDICINES_JSON_URL)
        r.raise_for_status()
        return r.json()  # {"meta": {...}, "data": [...]}
```

### INN 提取

```python
def _normalize_inn(name: str) -> str:
    """fluvastatin sodium extended-release → fluvastatin"""
    n = name.lower().strip()
    for suffix in [" sodium", " hydrochloride", " extended-release", ...]:
        n = n.replace(suffix, " ")
    n = re.sub(r"\s*[\d\.]+\s*(?:mg|mcg|g|ml|%).*", "", n).strip()
    return n.split()[0]
```

### 匹配策略

```python
def _match_records(records, drug_name):
    inn = _normalize_inn(drug_name)
    scored = []
    for rec in records:
        score = 0
        ap = rec.get("active_substance", "") or ""
        if inn in ap.lower(): score += 100
        if drug_name.lower() in ap.lower(): score += 30
        if score > 0: scored.append((score, rec))
    scored.sort(key=lambda x: x[0], reverse=True)
    top_score = scored[0][0] if scored else 0
    return [rec for score, rec in scored if score >= top_score * 0.6]
```

---

## 沙盒验证结果

```
fluvastatin:  t=3.3s  |  status=not_found  |  fr=no_ema_central_record  ✅
              （首次请求：下载 6.6MB JSON 并缓存）
              
fluvastatin:  t=0.028s |  status=not_found  |  fr=no_ema_central_record  ✅
              （第2次请求：缓存命中，ms级响应）

nifedipine:  status=not_found  |  fr=no_ema_central_record  ✅

amlodipine:  status=success  |  total_count=13  ✅
  → Amlodipine/Valsartan Mylan | amlodipine besilate;valsartan | Authorised
```

### 缓存文件

```
/workspace/仿制药开发/data/ema_medicines_cache.json  (5.1 MB)
  cached_at: 1774597763.3617182
  records: 2674
  timestamp: 2026-03-27T06:07:15Z
  TTL: 12小时
```

---

## 弃用的旧代码（完全删除）

| 旧代码 | 问题 |
|--------|------|
| `_fetch_epar()` | HTML + anti-bot 403 |
| `_ema_search_strict()` | HTML + anti-bot 403 |
| `_fetch_via_browser()` | playwright（无需）|
| `_parse_epar_html()` | HTML 解析（无需）|
| `_parse_ema_search_html()` | HTML 解析（无需）|
| `_BRAND_TO_EPAR_SLUG` 硬编码字典 | 过期/不完整 |
| 所有 Cloudflare/anti-bot 判断逻辑 | 用 JSON API 彻底绕过 |

---

## 有网环境验收标准

```python
# fluvastatin → not_found + no_ema_central_record
r = await query("fluvastatin")
assert r["status"] == "not_found"
assert r["failure_reason"] == "no_ema_central_record"
assert "EMA 中央药品数据库" in r["note"]

# amlodipine → success + total_count ≥ 1
r = await query("amlodipine")
assert r["status"] == "success"
assert r["total_count"] >= 1
assert any(p["is_authorised"] for p in r["products"])

# 缓存过期后重新下载（TTL=12h，测试时手动删缓存）
import os; os.remove("data/ema_medicines_cache.json")
r = await query("fluvastatin")  # 重新下载
assert r["db_total_records"] == 2674
```

---

## 已知限制说明

| 场景 | 结果 | 原因 |
|------|------|------|
| 老单一成分他汀（fluvastatin、nifedipine 等）| not_found | 正确：仅国家授权，无 EMA EPAR |
| 复方制剂（amlodipine + valsartan 等）| success + 复方记录 | EMA 有记录 |
| EMA 数据库收录的新活性成分 | success | 有 EMA EPAR |

**这不是 bug**，是 EMA 中央审批制度本身的覆盖范围决定的。
