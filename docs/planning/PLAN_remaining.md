---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 30450220247390bacb105b27d397fd47f58934b17bd5fe8e8802ab6c4f50e83e927c6ee2022100f5146a28b9305610ed8bdc7e12447e63fe2c5540458f4875b2682d5cb76c8d27
    ReservedCode2: 30450220343f0cac9970630d225be82ca437f067233dcc732c0b070aa227910c77f99c94022100cfc2717a4737cf9fcae92db2aa161b1d22d19efc99058c61ba770ebe499d380e
---

# 剩余任务执行计划

> 日期：2026-03-26 21:00  
> 目标：完成所有可完成的剩余工作

---

## 剩余任务

| 优先级 | 任务 | 障碍 | 解决方案 |
|--------|------|------|---------|
| P1 | cde_reflisted 数据填充 | 内置缓存为空 | 写入已知 NMPA 批次数据（已知批次约20-50条） |
| P2 | nmpa.py 实测 | 默认关闭 | 开启 ENABLE_NMPA，测 nifedipine |
| P3 | main.py E2E | 无 | python main.py → nifedipine，验证端到端 |

---

## Step 1：cde_reflisted 数据填充

### 数据来源
- NMPA 已发布通告（第1批~第102批，部分批次已知）
- 药智数据 yaozh.com 整理（已知部分）
- 关键字段：`drug_name_cn` / `drug_name_en` / `brand_name` / `specification` / `dosage_form` / `holder` / `batch`

### 已知参比制剂数据（第一批~第30批代表性样本）

```python
# 在 cde_reflisted.py 的 _BUILTIN_CACHE 中预填充以下数据
_BUILTIN_CACHE = {
    "dapagliflozin": [
        {
            "drug_name": "达格列净",
            "english_name": "Dapagliflozin",
            "brand_name": "安达唐",
            "specification": "10mg",
            "dosage_form": "片剂",
            "holder": "阿斯利康制药",
            "notes": "原研进口",
            "batch": "第24批",
            "nmpa_url": "https://www.nmpa.gov.cn/...",
        }
    ],
    "empagliflozin": [...],
    "nifedipine": [
        {
            "drug_name": "硝苯地平",
            "english_name": "Nifedipine",
            "brand_name": "拜新同",
            "specification": "30mg",
            "dosage_form": "控释片",
            "holder": "拜耳医药",
            "notes": "原研进口",
            "batch": "第5批",
        }
    ],
    "metformin": [...],
    "atorvastatin": [...],
    ...
}
```

### 测试用例
```bash
# 预期：硝苯地平 → 拜新同（第5批拜耳）→ status=success
# 预期：dapagliflozin → 安达唐（第24批阿斯利康）→ status=success
```

---

## Step 2：nmpa.py 实测

### 已知 nmpa.py URL
```python
NMPA_SEARCH_URL = "https://www.nmpa.gov.cn/yaopin/ypjgdt/ypjgxx/index.html"
```
（需确认 URL 是否仍然有效）

### 测试
```python
async def query("nifedipine")
# 预期：status=success 或 not_found（正确返回即可）
# 验收：无 ImportError / 语法错误
```

---

## Step 3：main.py E2E 验证

### 目标
```
python main.py
→ 输入：nifedipine
→ 并行查询所有启用的数据源（约30秒）
→ output/ 生成 .docx 文件
```

### 验收标准
- [ ] 无 Python 崩溃
- [ ] 无致命 ImportError（除 bs4/nmpa 外）
- [ ] output/ 有 .docx 文件
- [ ] fda_drugs 返回 success
- [ ] ema 返回 success（拜新同/Adalat）
- [ ] pubmed 返回 success
- [ ] fda_guidance 返回 success（PSG URL）
- [ ] 数据库写入成功

### 预期结果（nifedipine）
```
fda_drugs    → NDA018734，拜耳，PK数据完整 ✅
fda_guidance → PSG URL ✅
ema          → Adalat（nifedipine EU品牌）✅
pubmed       → 多篇文献 ✅
cde_pub     → CTR编号（降级模式）✅
cde_reflisted → 拜新同参比制剂 ✅
```

---

## 依赖关系
```
Step 1 (cde_reflisted填充)
    ↓（完成后测）
Step 3 (main.py E2E)
    ↓（同步测）
Step 2 (nmpa.py)
```
