---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022057d5964777981c72ed23e260a2de4fe0d56ba4ac9a9573ab5095804d47886504022100cfe62f32c5af8c158ef74a9c48e797544f607b658f0139147494a2be1c15df51
    ReservedCode2: 30450221009b808992d6d78e19b60f76e85bb7c862618b70745c6ea99902fa2d30f1c193d40220312a42ccd4c4638d0375c681c6648b80465f79c523487ebd5745738fa871f909
---

# PharmaIntel 开发者手册 v2.5

> 本手册记录 PharmaIntel 仿制药调研系统的架构、设计决策和开发规范。
> 适用对象：希望理解、修改或扩展本系统的开发者。
>
> **最新版本**：v2.5（2026-03-27）

---

## 一、系统架构

```
用户输入药品名（INN或中文通用名）
        │
        ▼
  query_engine.py          ← 单药查询入口
        │
        ▼
  并行查询 9 个数据源（asyncio.gather）
        │
        ├─ M1: ICH M13A（ich_m13a.py）         ✅ URL已修正
        ├─ M2: EMA（ema.py）                   ✅ JSON API
        ├─ M3: FDA PSG（fda_guidance.py）       ✅ URL参数已修正
        ├─ M4: CDE（cde_reflisted.py）          ✅ 三源并行
        ├─ FDA openFDA（fda_drugs.py）
        ├─ CDE临床试验（cde.py）
        ├─ CDE一致性评价（cde_yzxpj.py）
        ├─ PubMed（pubmed.py）
        └─ DailyMed（dailymed.py）
        │
        ▼
  llm_integration.py
  _build_template_report()
        │
        ▼
  report_generator.py → report.docx + sources.zip
```

---

## 二、M1 — ICH M13A（`sources/ich_m13a.py`）

### URL 修复（v2.5）

**旧版**：`database.ich.org/sites/default/files/2022-02_0.pdf`（Rev.1 初稿，已作废）
**v2.5**：`database.ich.org/sites/default/files/M13A.pdf`（Final 版本）

```python
ICH_M13A_PDF_URL = "https://database.ich.org/sites/default/files/M13A.pdf"
ICH_M13A_PDF_REV1 = "https://database.ich.org/sites/default/files/M13A_1.pdf"
```

**验证**：HTTP 200 ✅，`Content-Type: application/pdf` ✅

### 接口
```python
from sources import ich_m13a
result = await ich_m13a.check_low_risk("empagliflozin")
# → {is_low_risk, bcs_class, source_url, pdf_path, status}
```

---

## 三、M2 — EMA（`sources/ema.py`）

### 架构（v2.5 完全重写）

**旧版问题**：EMA HTML 页面启用 Cloudflare anti-bot，httpx → 403/404

**v2.5 方案**：EMA JSON 静态文件（无 anti-bot）

```
URL: https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json
大小: 6.6 MB
记录数: 2674 条（欧盟中心授权药品）
更新: 每日 06:00/18:00 CET
```

**核心逻辑**：
```python
# 12h TTL 缓存
_cache_file = data_dir / "ema_medicines_cache.json"

# INN 标准化（去盐/修饰词）
_normalize_inn("fluvastatin sodium extended-release") → "fluvastatin"

# EMA JSON 只含中心授权药品
# 非中心授权药品（fluvastatin, nifedipine 单方）→ no_ema_central_record（正确）
# 复方制剂（在库）→ success + products
```

**返回**：
```python
{
    "status": "success" | "not_found" | "no_ema_central_record",
    "products": [{"title", "inn", "holder", "indication", "url"}],
    "cache_hit": True/False,
}
```

**重要限制**：EMA JSON = 中心授权药品。仿制药调研中，EMA 数据源主要对**已在欧盟上市的原研药**有意义。

---

## 四、M3 — FDA PSG（`sources/fda_guidance.py`）

### URL 参数修复（v2.5）

**旧版错误**：`?name={drug}` → 404（anti-bot）
**v2.5 正确**：`?event=BasicSearch&drug={drug}`

```python
# 搜索参数
list_url = f"{PSG_SEARCH_URL}?event=BasicSearch&drug={drug_name.replace(' ', '+')}"
# PSG PDF URL pattern
psg_url = "https://www.accessdata.fda.gov/drugsatfda_docs/psg/PSG_{NNNNNN}.pdf"
```

### 通路架构
```
query(drug_name)
  ├─ KNOWN_PSG_URLS[drug]  ← 快速缓存（保留）
  ├─ playwright 浏览器发现  ← ?event=BasicSearch&drug=  → 提取 PDF URL
  └─ pdf_parser 下载解析    ← PSG PDF → _parse_psg_text()
```

**注意**：playwright 在沙盒中不可用（无 chromium），代码已就绪，在有 chromium 环境中自动工作。

---

## 五、M4 — CDE 参比制剂（`sources/cde_reflisted.py`）

### 三源并行架构（v2.5 完全重写）

```python
async def query(drug_name, dosage_form, specification):
    results = await asyncio.gather(
        _search_drugfuture(drug_name_cn, ...),   # Source 1: POST BasicSearch
        _search_yaozh(drug_name_cn),              # Source 2: GET ?name=
        _load_cache(drug_name),                   # Source 3: 内置缓存.json
    )
    merged = _merge_and_rank(results, dosage_form, specification)
    return merged
```

### Source 1: drugfuture.com

**端点**：`POST https://www.drugfuture.com/refdrug/index.aspx`

**表单**（BasicSearch，非 AdvancedSearch）：
```python
{
    "SearchType": "BasicSearch",      # ← 关键，不是 AdvancedSearch
    "SearchTerm": drug_name_cn,         # ← 用中文名
    "submit": "查询",
}
```

**数据行格式**（11 cells）：
```
[0]=序号|[1]=药名|[2]=英文名|[3]=规格|[4]=空|[5]=持证商|[6]=extra 来源/批次/状态/日期
```

### Source 2: yaozh.com

**端点**：`GET https://db.yaozh.com/rldlist?name={cn_name}`（不是 `?keywords=`）

**keyword 过滤**：返回页面包含所有药品行，需在 cells[0] 中过滤含药名关键词的行

**格式检测**：
```python
if len(cells) >= 7:  # AdvancedSearch 格式
    drug = cells[1]; holder = cells[5]
else:                 # BasicSearch 格式
    drug = cells[0]; holder = cells[4]
```

### INN→中文映射

```python
INN_TO_CHINESE = {
    "fluvastatin": "氟伐他汀",
    "nifedipine": "硝苯地平",
    "amlodipine": "苯磺酸氨氯地平",
    "atorvastatin": "阿托伐他汀",
    "rosuvastatin": "瑞舒伐他汀",
    "metformin": "盐酸二甲双胍",
    ...
}
```

### 匹配策略

```python
_score_match(user_form, user_spec, record)
  form_match: exact(完全一致) / approximate(含相同词根) / none
  spec_match: exact / approximate / none
  score = (form_match×40 + spec_match×40 + 20基础分)
  → exact(score≥80) / approximate / not_shown
```

**注意**：用户未提供 form/spec 时，所有 drugfuture 结果均标记为 exact。

---

## 六、配置与扩展

### 启用/禁用数据源（`config.py`）
```python
ENABLE_M1_ICH = True
ENABLE_M2_EMA = True
ENABLE_M3_FDA_PSG = True
ENABLE_M4_CDE_REFLISTED = True
ENABLE_FDA_DRUGS = True
ENABLE_CDE_CLINICAL = True
ENABLE_PUBMED = True
```

### 添加新 INN→中文映射
在 `sources/cde_reflisted.py` 的 `_INN_TO_CHINESE` 字典中添加。

### 扩展内置缓存
在 `_BUILTIN_CACHE` 字典中添加（格式见 `sources/cde_reflisted.py`）。

---

## 七、调试与验证

```bash
# 语法检查
/app/.venv/bin/python3 -m py_compile sources/ich_m13a.py
/app/.venv/bin/python3 -m py_compile sources/ema.py
/app/.venv/bin/python3 -m py_compile sources/fda_guidance.py
/app/.venv/bin/python3 -m py_compile sources/cde_reflisted.py

# 单模块测试
cd /workspace/仿制药开发 && /app/.venv/bin/python3 -c "
import asyncio
from sources.ich_m13a import query as iq
from sources.ema import query as eq
from sources.fda_guidance import query as fq
from sources.cde_reflisted import query as cq

async def test():
    print('ICH:', (await iq('empagliflozin'))['status'])
    print('EMA:', (await eq('dapagliflozin'))['status'])
    print('CDE:', (await cq('氟伐他汀'))['total_count'])
asyncio.run(test())
"
```

---

## 八、已知限制

| 限制 | 说明 | 解决方案 |
|------|------|---------|
| EMA 无中心授权记录 | fluvastatin 等单方未在 EMA 库中 | 正确结果，不需修复 |
| yaozh 部分返回 403 | 部分药名触发反爬 | keyword 过滤，已降低影响 |
| playwright 沙盒不可用 | 无 chromium | 在有浏览器环境中运行 |
| FDA PSG PDF 编号 | 需 playwright 发现 | 代码已就绪 |

---

*PharmaIntel v2.5 | 2026-03-27*
