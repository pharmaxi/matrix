---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304402204230fbc26109f3942f6e16563a64488599034b6a6ee587b86729600667ba03d002200e095b9901be0eb3592ea01b55a2eb7b0f8b0736184b12893a174679c494b63b
    ReservedCode2: 304402204c7426051bed5f67e18bf34090428befa7359aaaa7fa2f8c318e7e0314bb563702202164e734b1794f88fb71cdf48ac5fd5bf1dc2889dc9b060d644e6b20b337f2fb
---

# PharmaIntel 开发者手册 v2.4

> 本手册记录 PharmaIntel 仿制药调研系统的架构、设计决策和开发规范。
> 适用对象：希望理解、修改或扩展本系统的开发者。
>
> **最新版本**：v2.4（2026-03-27，测试完成）

---

## 一、系统架构

```
用户输入药品名（INN或商品名）
        │
        ▼
  query_engine.py          ← 单药查询入口
        │
        ▼
  并行查询 9 个数据源（asyncio.gather）
        │
        ├─ CDE 参比制剂目录（cde_reflisted.py）
        ├─ FDA openFDA API（fda_drugs.py）
        ├─ FDA PSG（fda_guidance.py）         ← v2.4 重写
        ├─ EMA EPAR/SmPC（ema.py）           ← v2.4 新增 playwright 通路
        ├─ PMDA（pmda.py）
        ├─ NMPA（nmpa.py）
        ├─ PubMed（pubmed.py）
        ├─ ICH M13A（ich_m13a.py）
        └─ DailyMed（dailymed.py）
        │
        ▼
  llm_integration.py
  _build_template_report()                  ← v2.4 全面升级
        │
        ▼
  report_generator.py → report.docx + sources.zip
```

---

## 二、数据源通路（v2.4）

### FDA openFDA API
- **URL**: `https://api.fda.gov/drug/label.json`
- **认证**: 无需 Key，公开 API
- **查询字段**: `openfda.generic_name` 或 `openfda.brand_name`
- **INN 标准化**: `fda_drugs.py` 内置 `_normalize_inn()` 函数，自动去除 `sodium`、`extended-release` 等药物修饰词
- **返回字段**: 通用名、品牌名、持证商、NDA号、PK参数原文、临床药理章节全文

### FDA PSG（Product-Specific Guidance）
- **问题**: 旧版 KNOLN_PSG_URLS 硬编码 URL，文件迁移后 404
- **v2.4 方案**: playwright 浏览器从 PSG 列表页动态提取 PDF URL
  - 列表页 `https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm?name=<drug>`
  - 使用 chromium 无头浏览器渲染 JS，获取真实 PDF 链接
  - `_fetch_psg_page_via_browser()` → 正则提取 `<a href="...psg/...pdf">`
- **PDF 解析**: pdfplumber（表格优先）→ pypdf（文本备选）→ 正则二进制（兜底）
- **注意**: playwright 需真实浏览器环境，当前沙盒环境无 chromium，浏览器通路为**代码就绪**状态

### EMA EPAR / SmPC
- **问题**: EMA 启用 Cloudflare anti-bot，httpx 直接请求返回 403/404
- **v2.4 方案**: playwright 浏览器渲染绕过
  - 策略 1: httpx 直接请求 EPAR 页面
  - 策略 2: playwright 浏览器请求 EPAR 页面
  - 策略 3: playwright 浏览器访问 EMA 搜索页
  - 策略 4: 已知 brand_slug 映射表直接尝试
- **INN 标准化**: `_slug()` 函数，去除 `sodium`/`extended-release` 等修饰词
- **SmPC PDF**: 从 EPAR 页面提取 PDF 链接 → 下载 → pdfplumber 解析表格 → 提取 PK 参数

### CDE 参比制剂目录
- **来源**: yaozh.com 爬虫（`cde_reflisted.py`）
- **问题**: yaozh.com 对自动化请求返回 403
- **状态**: 代码存在，运行时返回 not_found（待解决）

### PubMed
- **API**: `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi`
- **状态**: ✅ 正常工作
- **返回**: 文章标题、PMID、发表年份、期刊名

### ICH M13A
- **PDF**: `https://database.ich.org/sites/default/files/M13A_DraftGuideline.pdf`
- **问题**: 直接下载被拦截（PDF域阻断）
- **状态**: ⚠️ PDF下载失败，代码就绪

---

## 三、PK 参数提取

### FDA Label 正则提取（`sources/fda_drugs.py` → `_extract_pk_values()`）

支持以下格式（按优先级尝试）：

| 参数 | 正则模式 | 示例 |
|------|---------|------|
| Cmax | `Cmax[:\s]+([\d\.]+)\s*ng/mL` | Cmax: 234 ng/mL |
| Cmax | `peak\s+concentration...([\d\.]+)\s*ng/mL` | peak plasma concentration 234 ng/mL |
| tmax | `tmax[:\s]+([\d\.]+)\s*hours?` | tmax: 3 h |
| tmax | `approximately\s+([\d\.]+)\s*hours?` | reaches peak in approximately 3 hours ✅ |
| tmax | `T\s*max[^0-9]{0,5}([\d\.]+)\s*h\b` | T max 6h ✅ |
| t1/2 | `elimination\s+half.life...([\d\.]+)\s*hours?` | elimination half-life approximately 7.1 h |
| bioavailability | `bioavailability[^0-9]{0,20}([\d\.]+\s*%)` | bioavailability 78% |
| bioavailability | `approximately\s+([\d\.]+\s*%)\s+bioavailability` | approximately 29% ... bioavailability ✅ |
| protein_binding | `(\d+\s*%\s*bound\s+to\s+plasma\s+proteins)` | Fluvastatin is 98% bound to plasma proteins ✅ |
| protein_binding | `([\d\.]+\s*%)\s+bound\s+to\s+plasma` | is 98% bound to plasma ✅ |

### EMA SmPC PDF 提取（`sources/ema.py` → `_extract_pk_from_text()`）
- EMA SmPC 格式比 FDA Label 更结构化，包含参数表格
- v2.4 支持从 PDF 文本中提取 EMA 格式的 PK 参数

### PDF 解析三级策略（`parser/pdf_parser.py`）
1. **pdfplumber** — 表格检测 + 文本提取（对 SmPC/IF PDF 最优）
2. **pypdf** — 基础文本提取（标准 PDF）
3. **正则二进制** — 永不失败，扫描版 PDF 最后防线

---

## 四、模板报告生成（`llm_integration.py` → `_build_template_report()`）

v2.4 模板包含以下章节：

| 章节 | 内容 | 数据来源 |
|------|------|---------|
| 一、基本信息 | 通用名、品牌名、持证商、NDA号、CDE参比制剂 | FDA openFDA、CDE |
| 二、PK参数对比 | 多源PK对比表（FDA Label + EMA SmPC）| FDA（正则提取）、EMA（PDF解析）|
| 三、PSG BE设计 | BE研究类型、RLD、样本量、分析方法 | FDA PSG |
| 四、ICH M13A | BCS低风险评估 | ICH M13A PDF |
| 五、EMA数据 | EPAR产品信息、SmPC解析状态 | EMA |
| 六、PubMed文献 | 标题、PMID、年份、期刊 | PubMed API |
| 七、临床药理与适应症 | 临床药理、适应症、用法用量 | FDA Label |
| 八、不良反应 | 不良反应原文 | FDA Label |
| 九、特殊人群 | 妊娠、哺乳、老年 | FDA Label |
| 十、数据来源汇总 | 各数据源状态一览表 | — |
| 十一、置信度评级 | 符号说明 | — |

---

## 五、已知局限（v2.4）

| 问题 | 根因 | 解法 | 状态 |
|------|------|------|------|
| EMA 全部返回 not_found | anti-bot（Cloudflare）| playwright 浏览器渲染 | 代码就绪，待环境测试 |
| FDA PSG error | playwright 未安装 | playwright 浏览器封装 | 代码就绪，待环境测试 |
| CDE 全部返回 not_found | yaozh.com 封禁 | 换数据源（如NMPA API）| 待处理 |
| ICH M13A PDF 下载失败 | PDF 域阻断 | 换 URL 或 proxy | 待处理 |
| PK 参数 Cmax/AUC 多数为空 | FDA 老药 Label 无具体数值 | 从 EMA/PMDA PDF 提取 | EMA通路待测 |
| 报告正文内容单薄 | 无 LLM API | 接入 MiniMax/DeepSeek | P0（最优先） |

### 已验证修复（v2.4）
- ✅ INN标准化：`fluvastatin sodium extended-release` → `fluvastatin` 实测通过
- ✅ PK正则提取：tmax=3h、bioavailability=29%、protein_binding=98% 均已正则提取
- ✅ FDA临床内容字段：直接取`raw_data["FDA(openFDA)"]`，基本信息/临床药理/适应症均有实质内容
- ✅ 模板报告：6005字，11章节，结构完整

---

## 六、快速开始

### 运行单药查询
```python
import asyncio
from sources.fda_drugs import query as fda_query
from sources.pubmed import query as pubmed_query
from llm_integration import _build_template_report

async def main():
    raw = {}
    raw["FDA(openFDA)"] = await fda_query("fluvastatin")
    raw["PubMed"] = await pubmed_query("fluvastatin")
    report = _build_template_report("fluvastatin", raw, {})
    print(report)

asyncio.run(main())
```

### 完整测试
```bash
cd /workspace
python3 仿制药开发/scripts/test_v24.py
```

### 查看最新报告
```bash
ls -t /workspace/仿制药开发/output/*/report.md | head -1
```

---

## 七、文件清单（v2.4 变更）

```
仿制药开发/
├── config.py                          ← 全局配置（API Keys、数据源开关）
├── db.py                             ← SQLite 缓存
├── drug_map.py                       ← 药品名映射（INN ↔ 品牌名）
├── llm_integration.py                 ← LLM 调用 + 模板报告生成器（v2.4 全面重写）
├── report_generator.py                ← Markdown → docx + zip 打包
├── sources/
│   ├── __init__.py                   ← 导出接口
│   ├── base.py                       ← DataSourceResult 等数据类
│   ├── ema.py                        ← v2.4 新增 playwright 通路 + SmPC PDF 解析
│   ├── fda_guidance.py               ← v2.4 新增 playwright 动态 URL 发现
│   ├── fda_drugs.py                  ← v2.4 修复 INN 标准化 + pk_parsed 补全
│   ├── pubmed.py                     ← PubMed API
│   ├── ich_m13a.py                   ← ICH M13A PDF
│   ├── cde_reflisted.py              ← CDE 参比制剂目录
│   ├── pmda.py / nmpa.py / dailymed.py
│   └── config.py                     ← shim: 透传到根 config.py
├── parser/
│   ├── pdf_parser.py                  ← v2.4 三级 PDF 解析策略
│   ├── label_parser.py               ← FDA/EMA 说明书解析
│   ├── review_parser.py              ← FDA NDA Review 解析
│   └── clinical_parser.py             ← 临床数据解析
└── docs/
    ├── DEVELOPER_MANUAL.md            ← 本手册
    └── v2.4_CHANGELOG.md             ← v2.4 变更日志
```

---

## 八、命名规范

- **药品名（drug_name）**: 英文 INN 或品牌名，由用户直接输入
- **INN**: 原料药国际非专利名，去除盐基/剂型修饰，如 `fluvastatin`、`nifedipine`
- **数据源返回字段**: snake_case，如 `generic_name`、`application_number`、`pk_parsed`
- **报告章节标题**: 中文，如 `## 二、药代动力学参数（PK）对比`
- **DataSourceResult**: 统一 `{"status": "success"|"not_found"|"error", "source": "...", ...}`

---

## 九、配置说明（config.py）

```python
# 数据源开关
ENABLE_CDE = True
ENABLE_EMA = True
ENABLE_PMDA = True
ENABLE_NMPA = True
ENABLE_PUBMED = True
ENABLE_DAILYMED = True

# API Keys（留空则使用模板报告，不调用 LLM）
OPENAI_API_KEY = ""
MINIMAX_API_KEY = ""     # 推荐 MiniMax（中文理解更强）
DEEPSEEK_API_KEY = ""

# 缓存
CACHE_DIR = Path(__file__).parent / "cache"

# PDF 解析
MINERU_API_KEY = ""      # MinerU API（如启用）
```

---

## 十、报告格式标准（REPORT_FORMAT_v1.md）

**核心原则**：有什么数据，如实呈现什么；无数据明确告知获取方式。

**动态章节**（非固定模板）：报告章节数 = 实际获取到数据的源数量

**每个成功数据源章节标准格式**：
1. 原始来源 URL
2. PK 参数表（Markdown 表格，保留原始单位）
3. 原文引用（`>` 块引用格式，保留原始表格和格式）
4. 要点摘要（3-5条，有据可查）

**失败章节标准格式**：
- 标注状态（❌查询失败）
- 写明失败原因
- 给出手动查询路径（URL + 搜索词）

**禁止**：凭空填充 / 套用固定模板 / 截断原文 / LLM 臆测

详见：`docs/REPORT_FORMAT_v1.md`

## 十一、测试报告（v2.4）



详见：`/workspace/仿制药开发/docs/TEST_REPORT_v2.4.md`

### 氟伐他汀钠缓释片测试结果摘要

```
药品：fluvastatin（Lescol XL 80mg缓释片）
INN标准化：fluvastatin sodium extended-release → fluvastatin ✅

PK参数提取结果：
  tmax: 3 hours ✅（from "approximately 3 hours"）
  生物利用度: 29% ✅（from "approximately 29%"）
  血浆蛋白结合率: 98% ✅（from "98% bound to plasma proteins"）
  Cmax/AUC: FDA老药Label未给出数值（属正常，需EMA SmPC补充）

FDA Label临床内容：
  ✅ 临床药理学：12 CLINICAL PHARMACOLOGY 全文（机制+药效学）
  ✅ 适应症：INDICATIONS AND USAGE 全文
  ✅ 用法用量：DOSAGE AND ADMINISTRATION 全文
  ✅ 药物相互作用：具体药物列表完整
  ✅ 特殊人群：妊娠/哺乳/老年章节完整

报告字数：6005字 / 11章节 / 全Markdown格式

未解决：
  ⚠️ EMA not_found（anti-bot封禁，playwright代码就绪）
  ⚠️ FDA PSG error（playwright未安装，代码就绪）
  ⚠️ CDE not_found（yaozh.com封禁）
  ⚠️ ICH M13A PDF下载失败（域阻断）
```
