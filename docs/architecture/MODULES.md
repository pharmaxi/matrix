---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304402207040e69af36446d50dbe34899d6521f6cbf8bad05bf9621f69913c1780730cf102205a712e5e52857af571325ce084b99bd233f89cd77e3b50e0360b4ee777ed9bab
    ReservedCode2: 304502204ef1c3231f94cbcbc24948cfdb37fa3cdf0456582a16e8c52bae1146b8859bb80221008c6b3b028314e76ab745ee58e418f5107cf4675b56ade572c7134ec4606ec335
---

# 模块使用说明

> 每个模块的独立用法、接口说明、返回格式、测试方法。
> 按需查阅，无需通读全项目。

> **v2.3 变更提示（2026-03-27）**：
> EMA / FDA PSG / PMDA 新增 PDF 下载解析字段（`pdf_path` / `pdf_parsed` / `pk_parameters`）；
> 新增 `parser/pdf_parser.py` 统一 PDF 解析入口；
> 报告输出新增 `sources.zip`（所有原始资料）；
> 详见 [PLAN_v2.3.md](./PLAN_v2.3.md) 和 DEVELOPER_MANUAL.md v2.3。

---

## 目录

1. [FDA openFDA](#1-fda-openfda-sourcesfda_drugspy) — 药品PK参数
2. [FDA PSG](#2-fda-psg-sourcesfda_guidancepy) — BE研究指南
3. [CDE临床试验](#3-cde临床试验-sourcescdepy) — Playwright版 ⭐
4. [CDE一致性评价](#4-cde一致性评价-sourcescde_yzxpjpy)
5. [CDE参比制剂](#5-cde参比制剂-sourcescde_reflistedpy)
6. [EMA](#6-ema-sourcesemapy)
7. [PubMed](#7-pubmed-sourcespubmedpy)
8. [ICH M13A](#8-ich-m13a-sourcesich_m13apy)
9. [main.py](#9-完整流程-mainpy) — 12源并行查询
10. [query.py](#10-cde公示平台-querypy) — Excel输出

---

## 1. FDA openFDA (`sources/fda_drugs.py`)

**功能**：FDA上市药品信息，PK参数（NDA优先，自动补搜品牌名）

**接口**：
```python
from sources import fda_drugs
result = await fda_drugs.query("empagliflozin")
```

**返回字段**：
```python
{
    "status": "success",          # success | not_found | error
    "drug_name": "empagliflozin",
    "source": "FDA",
    "brand_name": "JARDIANCE",
    "generic_name": "empagliflozin",
    "manufacturer": "Boehringer Ingelheim",
    "application_number": "NDA202293",
    "pk_parsed": {
        "Cmax": "687", "AUC": "", "tmax": "1.5",
        "t1/2": "7", "bioavailability": "84",
        "protein_binding": "84",
    },
    "products": [...],            # 所有申请人的所有规格
}
```

**测试**：
```bash
python main.py  # 输入 empagliflozin，查看FDA部分输出
```

---

## 2. FDA PSG (`sources/fda_guidance.py`)

**功能**：FDA生物等效性研究指南（有已知URL缓存）

**接口**：
```python
from sources import fda_guidance
result = await fda_guidance.query("nifedipine")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "nifedipine",
    "source": "FDA PSG",
    "has_psg": True,
    "psg_url": "https://www.accessdata.fda.gov/drugsatfda_docs/psg/...",
}
```

**已知URL缓存**：`nifedipine` 等品种无需网络请求

**测试**：
```bash
python -c "
import asyncio
from sources import fda_guidance
async def t():
    r = await fda_guidance.query('nifedipine')
    print(r['status'], r.get('has_psg'))
asyncio.run(t())
"
```

---

## 3. CDE临床试验 (`sources/cde.py`) ⭐ 新版

**功能**：CDE药物临床试验公示平台，Playwright浏览器自动化，全量抓取

**依赖**：
```bash
pip install playwright
playwright install chromium   # 只需一次
```

**接口**：
```python
from sources import cde
result = await cde.query("empagliflozin")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "empagliflozin",
    "source": "CDE",
    "total_count": 10,
    "registrations": [{
        "reg_no": "CTR2023xxxx",
        "drug_name": "恩格列净片",
        "applicant_name": "勃林格殷格翰",
        "trial_status": "进行中",
        "trial_category": "空腹",
        "period": "2周期",
        "planned_enrollment": "48",
        "actual_enrollment": "48",
        "blood_sampling_duration": "24",
        "clinical_institution": "首都医科大学附属北京朝阳医院",
        "first_public_date": "2023-03-15",
        "protocol_no": "CTR2023xxxx",
    }],
    "search_url": "https://www.chinadrugtrials.org.cn/...?keywords=empagliflozin",
}
```

**Excel输出（推荐方式）**：
```bash
python query.py "empagliflozin" --format excel
# 输出：output/CDE_empagliflozin_20260326_1430.xlsx
```

**测试**：
```bash
# 沙箱语法检查
python3 -m py_compile sources/cde.py && echo "OK"

# 本地端到端
pip install -r requirements.txt && playwright install chromium
python query.py "empagliflozin" --format excel
```

---

## 4. CDE一致性评价 (`sources/cde_yzxpj.py`)

**功能**：CDE仿制药质量与疗效一致性评价公示

**接口**：
```python
from sources import cde_yzxpj
result = await cde_yzxpj.query("empagliflozin")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "empagliflozin",
    "source": "CDE一致性评价",
    "passed_records": [{
        "acceptance_no": "CYHB25xxxx",
        "drug_name": "恩格列净片",
        "enter_date": "2025-01-10",
        "review_pharma": "批准",
        "review_clinical": "批准",
    }],
    "task_records": [...],
    "total_passed": 1,
    "total_tasks": 0,
}
```

**注意**：需要浏览器渲染，httpx降级时数据不完整

---

## 5. CDE参比制剂 (`sources/cde_reflisted.py`)

**功能**：仿制药参比制剂目录（内置缓存，无需网络）

**接口**：
```python
from sources import cde_reflisted
result = await cde_reflisted.query("dapagliflozin")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "CDE参比制剂",
    "records": [{
        "drug_name": "达格列净",
        "english_name": "Dapagliflozin",
        "brand_name": "安达唐",
        "specification": "10mg",
        "dosage_form": "片剂",
        "holder": "阿斯利康制药有限公司",
        "batch": "第24批",
    }],
}
```

**内置缓存药品**（12个）：dapagliflozin, empagliflozin, nifedipine, metformin, atorvastatin, amlodipine, sitagliptin, rosuvastatin, valsartan, clopidogrel, esomeprazole, lacosamide

**扩展缓存**：在 `_BUILTIN_CACHE` 字典中按同样格式添加即可

---

## 6. EMA (`sources/ema.py`)

**功能**：EMA欧洲药品管理局 EPAR 产品信息

**接口**：
```python
from sources import ema
result = await ema.query("dapagliflozin")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "dapagliflozin",
    "source": "EMA",
    "products": [{
        "title": "Forxiga",
        "inn": "dapagliflozin",
        "holder": "AstraZeneca AB",
        "indication": "Type 2 diabetes mellitus",
        "url": "https://www.ema.europa.eu/...",
    }],
}
```

**测试**：`python main.py` → 输入 dapagliflozin

---

## 7. PubMed (`sources/pubmed.py`)

**功能**：PubMed EUtils 文献检索

**接口**：
```python
from sources import pubmed
result = await pubmed.search("empagliflozin", max_results=10)
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "empagliflozin",
    "source": "PubMed",
    "count": 10,
    "articles": [{
        "title": "Empagliflozin and cardiovascular outcomes...",
        "year": 2022,
        "journal": "NEJM",
        "pmid": "36136954",
        "doi": "10.1056/NEJMoa...",
    }],
}
```

---

## 8. ICH M13A (`sources/ich_m13a.py`)

**功能**：ICH M13A 低风险BCS I/III类豁免评估

**接口**：
```python
from sources import ich_m13a
result = await ich_m13a.check_low_risk("empagliflozin")
```

**返回字段**：
```python
{
    "status": "success",
    "drug_name": "empagliflozin",
    "source": "ICH M13A",
    "is_low_risk": False,
    "is_bcs_1_or_3": False,
    "bcs_class": "unknown",
    "confidence": "low",
    "note": "Empagliflozin is SGLT-2 inhibitor...",
    "source_url": "https://www.fda.gov/media/175305/download",
}
```

**PDF解析三级策略**：mineru > pdfplumber > zlib正则（兜底）

---

## 9. 完整流程 (`main.py`)

**功能**：12源并行查询 → LLM整合 → Word报告

```bash
python main.py
# → 输入药名（英文通用名）
# → 等待2-3分钟
# → output/ 里生成 Word 报告
```

**流程**：
1. 输入药名
2. 并行查询所有启用数据源
3. LLM整合各国数据
4. 生成Word报告

**数据源启用控制**（`config.py`）：
```python
ENABLE_FDA_DRUGS = True      # FDA PK参数
ENABLE_FDA_GUIDANCE = True   # FDA PSG指南
ENABLE_EMA = True             # EMA
ENABLE_CDE = True             # CDE临床试验
ENABLE_PUBMED = True          # PubMed文献
ENABLE_ICH_M13A = True       # ICH M13A豁免
# ... 其他开关
```

---

## 10. CDE公示平台 (`query.py`)

**功能**：独立CLI工具，输出Excel/CSV/JSON/Markdown

```bash
# 默认Excel
python query.py "恩格列净片"

# 指定格式
python query.py "恩格列净片" --format csv
python query.py "恩格列净片" --format json
python query.py "恩格列净片" --format markdown

# 最大记录数（调试）
python query.py "恩格列净片" --max 10

# 上传飞书
python query.py "恩格列净片" --feishu
```

**Python API**：
```python
import asyncio, sys
sys.path.insert(0, '/workspace/仿制药开发')
from query import main_async

async def run():
    return await main_async(
        drug_name="恩格列净片",
        fmt="excel",
        max_records=None,      # None=全量
        feishu_upload=False,
    )

result = asyncio.run(run())
print(result["summary"])       # Markdown摘要
print(result["output_path"])   # 本地文件路径
```

**返回dict**：
```python
{
    "status": "success",
    "drug_name": "恩格列净片",
    "total_count": 35,
    "records": [...],
    "output_format": "excel",
    "output_path": "output/CDE_恩格列净片_20260326_1430.xlsx",
    "feishu_file_token": None,
    "summary": "## CDE 临床试验查询结果...\n",
}
```

---

## 调试技巧

**只看某个数据源**：
```python
import asyncio
from sources import fda_drugs

async def t():
    r = await fda_drugs.query("empagliflozin")
    print(r)

asyncio.run(t())
```

**查看所有数据源状态**：
```python
import asyncio
from sources import (fda_drugs, fda_guidance, ema, pubmed, ich_m13a, cde)

async def t():
    for name, fn in [("FDA", fda_drugs), ("PSG", fda_guidance), ("EMA", ema), ("PubMed", pubmed), ("ICH", ich_m13a)]:
        r = await fn("empagliflozin")
        print(f"{name}: {r['status']}")

asyncio.run(t())
```

---

*模块文档生成：2026-03-26*
