# PharmaIntel 功能说明文档

> **版本**：v2.7
> **最后更新**：2026-03-31

---

## 目录

1. [数据源说明](#一数据源说明)
2. [报告生成功能](#二报告生成功能)
3. [剂型和规格验证](#三剂型和规格验证)
4. [INN 映射功能](#四inn-映射功能)
5. [LLM 整合功能](#五llm-整合功能)
6. [安全与性能](#六安全与性能)

---

## 一、数据源说明

### 1.1 数据源总览

PharmaIntel 整合了 **12 个权威数据源**，覆盖全球主要药品监管机构：

| 数据源 | 地区 | 数据类型 | 更新频率 | API 类型 |
|--------|------|----------|----------|----------|
| FDA openFDA | 美国 | 药品说明书、PK 参数 | 实时 | REST API |
| FDA PSG | 美国 | BE 研究指南 | 不定期 | Web 抓取 |
| FDA Review | 美国 | 审评报告 | 不定期 | Web 抓取 |
| EMA | 欧洲 | EPAR 产品信息 | 实时 | REST API |
| PMDA | 日本 | IF 文件 | 不定期 | Web 抓取 |
| NMPA | 中国 | 药品注册信息 | 不定期 | Web 抓取 |
| CDE 临床试验 | 中国 | BE 试验登记 | 实时 | Playwright |
| CDE 参比制剂 | 中国 | 参比制剂目录 | 不定期 | 多源并行 |
| CDE 一致性评价 | 中国 | 审评进度 | 不定期 | Web 抓取 |
| PubMed | 全球 | 医学文献 | 实时 | REST API |
| ICH M13A | 国际 | 低风险豁免指南 | 静态 | PDF 解析 |
| DailyMed | 美国 | 药品说明书 | 实时 | REST API |

---

### 1.2 FDA openFDA

#### 功能概述

FDA openFDA 是美国食品药品监督管理局提供的开放 API，包含完整的药品标签信息。

#### 数据内容

| 字段 | 说明 | 示例 |
|------|------|------|
| brand_name | 品牌名 | JARDIANCE |
| generic_name | 通用名 | empagliflozin |
| manufacturer | 生产企业 | Boehringer Ingelheim |
| application_number | NDA/ANDA 号 | NDA202293 |
| route | 给药途径 | oral |
| dosage_form | 剂型 | tablet |
| indications | 适应症 | Type 2 diabetes mellitus |
| adverse_reactions | 不良反应 | urinary tract infection... |
| clinical_pharmacology | 临床药理 | PK parameters... |

#### PK 参数提取

系统自动从 FDA Label 中提取以下 PK 参数：

- **Cmax**：峰浓度
- **AUC**：药时曲线下面积
- **tmax**：达峰时间
- **t½**：末端消除半衰期
- **F**：绝对生物利用度
- **蛋白结合率**：血浆蛋白结合率

#### API 端点

```
https://api.fda.gov/drug/label.json?search=openfda.generic_name:empagliflozin
```

#### 使用示例

```python
from sources import fda_drugs
import asyncio

async def query_fda():
    result = await fda_drugs.query("empagliflozin")
    print(f"品牌名: {result.get('brand_name')}")
    print(f"PK参数: {result.get('pk_parsed')}")

asyncio.run(query_fda())
```

---

### 1.3 FDA PSG（Product-Specific Guidance）

#### 功能概述

FDA PSG 提供针对特定药品的生物等效性研究指南，是仿制药研发的重要参考。

#### 数据内容

| 字段 | 说明 |
|------|------|
| has_psg | 是否有专用 PSG |
| psg_url | PSG PDF 下载链接 |
| be_study_type | 推荐 BE 研究类型（空腹/餐后） |
| rld_name | 参比制剂名称 |
| study_design | 试验设计建议 |
| sample_size | 样本量建议 |
| analytical_method | 分析方法建议 |

#### 已知 URL 缓存

系统内置常用药品的 PSG URL 缓存，无需网络请求即可返回：

- nifedipine
- metformin
- atorvastatin
- 等数十种常用药品

#### 使用示例

```python
from sources import fda_guidance
import asyncio

async def query_psg():
    result = await fda_guidance.query("nifedipine")
    if result.get("has_psg"):
        print(f"PSG URL: {result.get('psg_url')}")
        print(f"BE类型: {result.get('be_study_type')}")

asyncio.run(query_psg())
```

---

### 1.4 CDE 临床试验公示

#### 功能概述

查询中国 CDE 药物临床试验登记与信息公示平台的 BE 试验信息。

#### 技术实现

使用 **Playwright** 浏览器自动化技术，绕过反爬虫机制，获取完整数据。

#### 数据内容

| 字段 | 说明 |
|------|------|
| reg_no | 登记号（CTR 号） |
| drug_name | 药物名称 |
| applicant_name | 申办方 |
| trial_status | 试验状态 |
| trial_category | 试验类别（空腹/餐后） |
| period | 周期数 |
| planned_enrollment | 计划入组人数 |
| actual_enrollment | 实际入组人数 |
| blood_sampling_duration | 采血时长 |
| clinical_institution | 临床机构 |
| first_public_date | 首次公示日期 |

#### 输出格式

| 格式 | 说明 | 文件扩展名 |
|------|------|------------|
| Excel | 完整表格，含格式 | .xlsx |
| CSV | 逗号分隔 | .csv |
| JSON | 结构化数据 | .json |
| Markdown | 文档格式 | .md |

#### 使用示例

```bash
# 命令行
python query.py "恩格列净片" --format excel

# Python API
from query import main_async
import asyncio

result = asyncio.run(main_async(
    drug_name="恩格列净片",
    fmt="excel",
    max_records=None
))
print(f"输出文件: {result['output_path']}")
```

---

### 1.5 CDE 参比制剂目录

#### 功能概述

查询 NMPA 发布的仿制药参比制剂目录，获取原研药品信息。

#### 三源并行架构

```
┌─────────────────┐
│  drugfuture.com │ ──▶ 美国橙皮书/国际公认同种药品
└─────────────────┘
         │
         ▼
┌─────────────────┐
│  db.yaozh.com   │ ──▶ 中国参比制剂目录
└─────────────────┘
         │
         ▼
┌─────────────────┐
│   内置缓存      │ ──▶ 已知品种备份（离线可用）
└─────────────────┘
```

#### 数据内容

| 字段 | 说明 |
|------|------|
| drug_name | 药品名称（中文） |
| english_name | 英文名称 |
| brand_name | 商品名 |
| specification | 规格 |
| dosage_form | 剂型 |
| holder | 持证商 |
| batch | 获批批次 |
| approval_status | 审批状态 |

#### 内置缓存药品

系统内置以下药品的缓存数据：

- dapagliflozin（达格列净）
- empagliflozin（恩格列净）
- nifedipine（硝苯地平）
- metformin（二甲双胍）
- atorvastatin（阿托伐他汀）
- amlodipine（氨氯地平）
- sitagliptin（西格列汀）
- rosuvastatin（瑞舒伐他汀）
- valsartan（缬沙坦）
- clopidogrel（氯吡格雷）
- esomeprazole（埃索美拉唑）
- lacosamide（拉考沙胺）

---

### 1.6 EMA（欧洲药品管理局）

#### 功能概述

获取 EMA 欧洲药品管理局的 EPAR（European Public Assessment Report）产品信息。

#### 数据内容

| 字段 | 说明 |
|------|------|
| title | 产品名称 |
| inn | 国际非专利名称 |
| holder | 持证商 |
| indication | 适应症 |
| auth_status | 授权状态 |
| auth_date | 授权日期 |
| epar_url | EPAR 页面链接 |
| smpc_pdf_url | SmPC PDF 下载链接 |

#### PDF 解析

系统自动下载并解析 SmPC PDF，提取：

- PK 参数（Cmax、AUC、tmax、t½ 等）
- 适应症
- 用法用量
- 禁忌症
- 不良反应

#### 使用示例

```python
from sources import ema
import asyncio

async def query_ema():
    result = await ema.query("dapagliflozin")
    for product in result.get("products", []):
        print(f"产品: {product.get('title')}")
        print(f"持证商: {product.get('holder')}")
        if product.get("smpc_pdf_parsed"):
            print(f"PK参数: {product.get('pk_parsed')}")

asyncio.run(query_ema())
```

---

### 1.7 PubMed

#### 功能概述

检索 PubMed 数据库中与生物等效性相关的最新文献。

#### 数据内容

| 字段 | 说明 |
|------|------|
| title | 文献标题 |
| year | 发表年份 |
| journal | 期刊名称 |
| pmid | PubMed ID |
| doi | DOI |
| url | 文献链接 |

#### 检索策略

系统自动构建检索式：

```
{drug_name} AND (bioequivalence OR "bioequivalence study" OR "BE study")
```

#### 使用示例

```python
from sources import pubmed
import asyncio

async def search_pubmed():
    result = await pubmed.search("empagliflozin", max_results=10)
    for article in result.get("articles", []):
        print(f"{article.get('title')} ({article.get('year')})")

asyncio.run(search_pubmed())
```

---

### 1.8 ICH M13A

#### 功能概述

基于 ICH M13A 指南，评估药品是否适用于 BCS I/III 类豁免。

#### 评估逻辑

```
药品信息
    │
    ▼
┌─────────────────┐
│ BCS 分类查询   │
└─────────────────┘
    │
    ├── BCS I 类（高溶解、高渗透）──▶ ✅ 低风险，可能豁免
    │
    ├── BCS III 类（高溶解、低渗透）──▶ ⚠️ 需评估
    │
    └── 其他 ──▶ ❌ 非低风险，需完整 BE 研究
```

#### 数据内容

| 字段 | 说明 |
|------|------|
| is_low_risk | 是否为低风险 |
| is_bcs_1_or_3 | 是否为 BCS I/III 类 |
| bcs_class | BCS 分类 |
| confidence | 置信度 |
| note | 评估说明 |
| source_url | 来源 URL |

---

## 二、报告生成功能

### 2.1 报告结构

生成的 Word 报告采用**八章节标准结构**：

```
1. 参比制剂及各国上市情况
   ├── 1.1 基本信息
   ├── 1.2 CDE 参比制剂信息
   └── 1.3 各国上市状态

2. 原研说明书信息
   ├── 2.1 适应症
   ├── 2.2 用法用量
   └── 2.3 药代动力学参数

3. 中国 BE 试验信息汇总

4. 指导原则
   └── FDA PSG 信息

5. 原研审评资料
   ├── 5.1 FDA Review
   ├── 5.2 EMA SmPC EPAR
   └── 5.3 PMDA IF 文件

6. 文献数据
   ├── 6.1 BCS 分类评估
   └── 6.2 PubMed 文献

7. 安全性信息
   ├── 7.1 黑框警告
   ├── 7.2 禁忌症
   ├── 7.3 药物相互作用
   └── 7.4 不良反应

8. 参考文献
   └── 数据来源汇总
```

### 2.2 输出文件

每次查询生成独立目录：`output/{药品名}_{时间戳}/`

| 文件 | 说明 |
|------|------|
| `report.docx` | Word 报告 |
| `sources.zip` | 原始数据包 |
| `README.txt` | 文件说明 |

### 2.3 PK 参数对比表

报告核心内容之一，对比各国来源的 PK 参数：

| PK 参数 | FDA Label | EMA SmPC | 数据来源 | 置信度 |
|---------|-----------|----------|----------|--------|
| Cmax | 687 ng/mL | 687 ng/mL | FDA + EMA | ✅ 高 |
| AUC | — | — | — | ❌ 无数据 |
| tmax | 1.5 h | 1.5 h | FDA + EMA | ✅ 高 |
| t½ | 7 h | 7 h | FDA + EMA | ✅ 高 |

### 2.4 置信度标注

| 置信度 | 说明 |
|--------|------|
| ✅ 高 | 官方说明书原文 |
| ⚠️ 中 | Review/文献数据 |
| ❌ 低 | 需人工核实 |

---

## 三、剂型和规格验证

### 3.1 支持的剂型

系统支持 **26 种标准化剂型**，按类别分组：

#### 口服固体制剂

| 剂型代码 | 剂型名称 | 常用单位 |
|----------|----------|----------|
| tablet | 片剂 | mg, g |
| coated_tablet | 薄膜衣片 | mg, g |
| sustained_release_tablet | 缓释片 | mg, g |
| controlled_release_tablet | 控释片 | mg, g |
| enteric_coated_tablet | 肠溶片 | mg, g |
| dispersible_tablet | 分散片 | mg, g |
| orally_disintegrating_tablet | 口崩片 | mg, g |
| capsule | 胶囊剂 | mg, g |
| sustained_release_capsule | 缓释胶囊 | mg, g |
| granule | 颗粒剂 | mg, g |
| powder | 散剂 | mg, g |

#### 口服液体制剂

| 剂型代码 | 剂型名称 | 常用单位 |
|----------|----------|----------|
| syrup | 糖浆剂 | mg/ml, ml |
| oral_solution | 口服溶液 | mg/ml, ml, % |
| oral_suspension | 口服混悬液 | mg/ml, ml |

#### 注射剂

| 剂型代码 | 剂型名称 | 常用单位 |
|----------|----------|----------|
| injection | 注射剂 | mg, mg/ml, ml, g |
| powder_for_injection | 注射用冻干粉 | mg, g |
| solution_for_injection | 注射液 | mg/ml, ml, mg |

#### 外用制剂

| 剂型代码 | 剂型名称 | 常用单位 |
|----------|----------|----------|
| ointment | 软膏剂 | %, g, mg/g |
| cream | 乳膏剂 | %, g, mg/g |
| gel | 凝胶剂 | %, g, mg/g |
| patch | 贴剂 | mg, mg/贴, cm² |
| eye_drops | 滴眼剂 | %, mg/ml, ml |
| eye_ointment | 眼膏剂 | %, g, mg/g |

#### 吸入制剂

| 剂型代码 | 剂型名称 | 常用单位 |
|----------|----------|----------|
| nasal_spray | 鼻喷剂 | mg, mg/喷, µg |
| inhaler | 吸入剂 | µg, mg, µg/吸 |
| nebulizer_solution | 雾化吸入溶液 | mg/ml, ml |

### 3.2 规格验证

#### 格式要求

规格格式：`数值 + 单位`

**正确示例**：
- `30mg`
- `10ml`
- `5mg/ml`
- `0.5%`

**错误示例**：
- `30`（缺少单位）
- `mg30`（单位位置错误）
- `30 毫克`（应使用英文单位）

#### 验证逻辑

```python
from drug_form_spec import validate_specification

# 验证规格
is_valid, error, matched = validate_specification("30mg", "tablet")
if is_valid:
    print(f"规格有效: {matched.display_name}")
else:
    print(f"规格无效: {error}")
```

### 3.3 剂型规格联动

系统支持根据剂型动态加载对应的规格选项：

```python
from drug_form_spec import get_specification_options

# 获取片剂的常用规格
specs = get_specification_options("tablet")
# 返回: [{"value": "5mg", "label": "5mg"}, {"value": "10mg", "label": "10mg"}, ...]
```

---

## 四、INN 映射功能

### 4.1 功能概述

INN（International Nonproprietary Name）映射功能支持：

- 品牌名 → 通用名
- 通用名 → 品牌名
- 中文名 → 英文名
- 英文名 → 中文名

### 4.2 使用示例

```python
from drug_map import DrugMap

drug_map = DrugMap()

# 品牌名查通用名
result = drug_map.get_generic_name("JARDIANCE")
# 返回: "empagliflozin"

# 通用名查品牌名
brands = drug_map.get_brand_names("empagliflozin")
# 返回: ["JARDIANCE", " Glyxambi", ...]

# 中文查英文
english = drug_map.to_english("恩格列净")
# 返回: "empagliflozin"
```

### 4.3 支持的映射

| 类型 | 示例 |
|------|------|
| 品牌名 → INN | JARDIANCE → empagliflozin |
| INN → 品牌名 | empagliflozin → JARDIANCE |
| 中文 → 英文 | 恩格列净 → empagliflozin |
| 英文 → 中文 | empagliflozin → 恩格列净 |

---

## 五、LLM 整合功能

### 5.1 支持的 LLM 提供商

| 提供商 | 配置项 | 模型 |
|--------|--------|------|
| MiniMax | MINIMAX_API_KEY | abab6.5-chat |
| OpenAI | OPENAI_API_KEY | gpt-4 |
| Anthropic | ANTHROPIC_API_KEY | claude-3-opus |
| DeepSeek | OPENAI_API_KEY_THIRD | deepseek-chat |
| 硅基流动 | OPENAI_API_KEY_THIRD | Qwen/Qwen2.5 |

### 5.2 配置方法

编辑 `.env` 文件：

```env
# 选择 LLM 提供商
LLM_PROVIDER=minimax

# 配置 API Key
MINIMAX_API_KEY=your_api_key_here
```

### 5.3 降级策略

当 LLM API 不可用时，系统自动降级为**模板报告**：

- 不报错
- 生成结构化报告
- 标注「需人工核实」

### 5.4 报告生成流程

```
原始数据（12 个数据源）
        │
        ▼
┌─────────────────┐
│   数据解析层    │
│  （结构化提取） │
└─────────────────┘
        │
        ▼
┌─────────────────┐
│   LLM 整合层    │
│ （智能分析）    │
└─────────────────┘
        │
        ▼
┌─────────────────┐
│   报告生成层    │
│ （Word 输出）   │
└─────────────────┘
```

---

## 六、安全与性能

### 6.1 安全防护

| 防护类型 | 说明 |
|----------|------|
| SQL 注入防护 | 检测并阻止 SQL 注入攻击 |
| XSS 防护 | 过滤跨站脚本攻击 |
| CSRF 防护 | Token 验证机制 |
| 输入验证 | 药品名称、剂型、规格验证 |
| 请求大小限制 | 最大请求体 10MB |
| User-Agent 过滤 | 阻止恶意爬虫 |

### 6.2 性能优化

| 优化项 | 说明 |
|--------|------|
| 并发控制 | 最大并发 10 个请求 |
| 超时控制 | 单数据源超时 45 秒 |
| 熔断器 | 失败 5 次后熔断 |
| 缓存 | 默认缓存 7 天 |
| 响应压缩 | Gzip 压缩 |

### 6.3 监控指标

系统提供 Prometheus 监控指标：

| 指标 | 说明 |
|------|------|
| http_requests_total | HTTP 请求总数 |
| http_request_duration_seconds | 请求耗时 |
| datasource_query_duration_seconds | 数据源查询耗时 |
| cache_hits_total | 缓存命中次数 |
| cache_misses_total | 缓存未命中次数 |

---

*文档版本：v2.7 | 最后更新：2026-03-31*
