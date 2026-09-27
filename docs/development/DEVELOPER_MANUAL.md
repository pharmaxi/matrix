---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022034078fb622504301fae5d42cb0c33f24d76b686511cd1e817bca4cf8fc5f827d022100bb485fb6164b0cbfa3affac5f51c4f8734e42a4b343d4c724ea69d9268f48ee4
    ReservedCode2: 304402203ba2858aa26d83adc09bb72e90cdbff292e0c07f7d66eb1ba4bb81f0995ca65e022065799756e17de865271e21a1db4228aa5ac0ef445f6a5071e1c04f674dd4b919
---

# PharmaIntel 仿制药情报平台
## 开发手册 v2.3

> **编制日期**：2026-03-27
> **版本**：v2.3（更新：PDF 存储解析层 + 原始资料 ZIP 输出）
> **目标用户**：有编程基础的临床 PM、AI 协作开发
> **核心原则**：所有数据均来自公开合法的政府/机构数据源，所有数据必须有来源可追溯，人工可核对原始资料

---

# 📖 第一部分：项目背景与目标

## 1.1 临床 PM 的工作痛点

BE 研究设计前，需要从 7+ 个数据源收集分散信息：原研 PK 参数、各国上市状态、BE 指导原则、国内 BE 试验登记……手动搜索往往需要 3-7 天。

## 1.2 本项目的核心价值

```
输入：药品英文通用名（empagliflozin）
    ↓ 约 30-60 秒（并行查询 + PDF 下载解析）
输出：
  ✅ empagliflozin_20260327.docx   ← Word 专业报告
  ✅ empagliflozin_20260327.zip    ← 所有原始资料（PDF + JSON）
                                     可逐条核对，数据来源可点击
```

**v2.3 核心升级**：查询结果包含查询过程中所有原始 PDF 文件，用户无需再访问任何官网即可完成人工核对。

## 1.3 v2.3 升级要点

| 版本 | 核心变化 |
|------|---------|
| v2.0 | 并行查询 9 数据源，LLM 整合报告 |
| v2.1 | NDA 优先，drug_map 品牌名补搜 |
| v2.2 | CDE Playwright 版，完整 BE 字段抓取 |
| **v2.3** | **PDF 存储解析层 + 原始资料 ZIP 输出** |

---

# 🏗️ 第二部分：系统架构（v2.3）

## 2.1 整体架构

```
用户输入药名（英文通用名）
        │
        ▼
┌─────────────────────────────────────────────────────────┐
│  Step 1：并行查询（asyncio.gather）                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │  FDA         │  │  EMA         │  │  PubMed      │  │
│  │  openFDA API │  │  EPAR+SmPC   │  │  EUtils      │  │
│  └──────┬───────┘  └──────┬───────┘  └──────────────┘  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │  FDA PSG     │  │  PMDA        │  │  ICH M13A    │  │
│  │  Guidance    │  │  IF 文件     │  │  PDF         │  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │  CDE临床试验  │  │  DailyMed    │  │  EMA SmPC   │  │
│  │  Playwright   │  │  说明书      │  │  PDF        │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  │
└─────────────────────────┬───────────────────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        ▼                 ▼                 ▼
   cache/{drug}/       cache/{drug}/    cache/{drug}/
   fda_drugs.json      ema.json         pubmed.json
   fda_guidance.json   fda_psg.pdf      ich_m13a.pdf
   ema_smpc.pdf        pmda_if.pdf      cde_trials.json

                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  Step 2：PDF 存储解析层（pdf_parser.py）                  │
│  ┌──────────────────────────────────────────────────┐   │
│  │  PDF 下载 → 缓存检查 → 三级解析（见 2.2）        │   │
│  │  解析结果写回 JSON：pk_parameters + 来源页码     │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  Step 3：Parser 层（label_parser.py 等）                  │
│  读取 cache/ JSON，提取结构化字段（pk_cmax/AUC/tmax…）  │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│  Step 4：LLM 整合（llm_integration.py）                 │
│  接收结构化字段，生成 Word 报告                          │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
              ┌────────────────────────┐
              │  output/{drug}_{ts}/    │
              │  ├── report.docx        │  ← Word 报告
              │  └── sources.zip        │  ← 所有原始资料
              │       ├── fda_drugs.json│
              │       ├── fda_psg.pdf   │
              │       ├── ema_smpc.pdf  │
              │       ├── ich_m13a.pdf  │
              │       ├── cde_trials.json│
              │       └── sources.json  │  ← URL + 本地路径对照表
              └────────────────────────┘
```

## 2.2 PDF 解析三级策略

```
收到 PDF 字节流
    │
    ▼ 优先
层级一：MinerU（配置了 key 时自动使用）
  → mineru.PDFReader，提取 text_blocks（含表格旁文字）
  → 优点：能识别图表旁边文字，还原表格结构
  → 缺点：需要安装，沙箱可能受限
    │
    ▼ 次优先
层级二：pdfplumber（pip install pdfplumber）
  → pdfplumber.open() → page.extract_text()
  → 优点：纯 Python，跨平台
  → 缺点：无法解析扫描版 PDF
    │
    ▼ 兜底（永远可用）
层级三：正则二进制提取
  → 提取 PDF 二进制中的字面字符串 `(...)`
  → 提取 FlateDecode 压缩流中的文字
  → 优点：永不失败，总能返回点什么（乱序、丢格式）
  → 缺点：表格无法还原，扫描版完全无效

解析结果统一写入 dict["pk_parameters"] + dict["pdf_pages"]
来源页码标注在解析结果的注释字段中
```

## 2.3 存储策略（cache/）

```
cache/                          ← 已存在，复用
  {drug}/                       ← 按药名分目录
    fda_drugs.json              ← API 原始响应（TTL 7天）
    ema.json                    ← API 原始响应
    fda_psg.pdf                 ← FDA PSG PDF（永久，直到手动清理）
    ema_smpc__{product}.pdf    ← EMA SmPC PDF（永久）
    pmda_if__{product}.pdf      ← PMDA IF PDF（永久）
    ich_m13a.pdf                ← ICH M13A PDF（已缓存，永久）
    parsed/
      ema_smpc.json             ← 结构化解析结果（含 PK 参数）
      fda_psg.json              ← 结构化解析结果
      pmda_if.json              ← 结构化解析结果
```

**cache/ 检查逻辑**：
1. JSON 存在且未过期（7 天）→ 直接读取，不重新请求
2. PDF 存在 → 直接使用，不重新下载
3. 缺失或过期 → 重新获取

---

# 📂 第三部分：文件夹结构（v2.3）

```
pharmaintel-ui/                # React 前端（已部署）
output/                        # 报告输出目录
    {drug}_{timestamp}/
        report.docx            # Word 报告
        sources.zip            # 所有原始资料压缩包
cache/                         # API 响应 + PDF 缓存（7 天 TTL）
    {drug}/
        fda_drugs.json        # FDA API 原始响应
        fda_guidance.json     # FDA PSG 响应
        ema.json               # EMA API 响应
        fda_psg.pdf            # FDA PSG PDF（如已下载）
        ema_smpc__{slug}.pdf   # EMA SmPC PDF
        pmda_if__{id}.pdf      # PMDA IF PDF
        ich_m13a.pdf           # ICH M13A PDF（TTL 长）
        parsed/                 # 结构化解析结果
            ema_smpc.json
            fda_psg.json
            pmda_if.json
config.py                      # 配置文件
main.py                        # CLI 主入口
server.py                      # FastAPI 服务端
query.py                       # CDE 公示平台 CLI
requirements.txt               # 依赖清单
drug_map.py                    # INN ↔ 品牌名双向映射
llm_integration.py              # LLM 整合
report_generator.py             # Word 报告 + ZIP 生成
sources/                        # ═══════════════════════
    __init__.py
    base.py                    # 接口契约 + TypedDict
    fda_drugs.py               # FDA openFDA API
    fda_guidance.py            # FDA PSG（含 PDF 下载解析）
    ema.py                     # EMA EPAR + SmPC PDF 下载解析
    pmda.py                    # PMDA IF PDF 下载解析
    nmpa.py                    # NMPA（默认关闭）
    cde.py                     # CDE 临床试验（Playwright）
    cde_yzxpj.py               # CDE 一致性评价
    cde_reflisted.py           # CDE 参比制剂目录
    dailymed.py                # DailyMed 说明书
    pubmed.py                  # PubMed EUtils
    ich_m13a.py                # ICH M13A（改用 pdf_parser）
parser/                        # ═══════════════════════
    __init__.py
    label_parser.py            # FDA/EMA/PMDA 说明书解析
    review_parser.py           # 审评报告解析
    clinical_parser.py         # CDE 临床试验解析
    pdf_parser.py              # 【v2.3 新增】统一 PDF 解析入口
tests/                         # 单元测试
docs/                          # 开发文档
```

---

# 🔌 第四部分：模块化开发接口规范（v2.3）

## 4.1 数据源模块契约（与 v2.1 相同）

所有 `sources/` 下的模块必须遵循 base.py 契约：

```python
# 契约一：统一返回 dict（禁止抛异常）
async def query(drug_name: str) -> dict:
    try:
        data = await _fetch(drug_name)
        return {
            "status": "success",      # 必须有
            "drug_name": drug_name,   # 必须有
            "source": "FDA",          # 必须有
            # ... 其他自定义字段
        }
    except Exception as e:
        return {
            "status": "error",
            "drug_name": drug_name,
            "source": "FDA",
            "note": f"查询失败: {e}"
        }

# 契约二：get_source_name() 必须实现
def get_source_name() -> str:
    return "FDA PSG"

# 契约三：PDF 相关字段（v2.3 新增，PDF 模块必须）
# 若 PDF 已下载解析，dict 中应包含：
{
    "pdf_path": "cache/{drug}/ema_smpc__{slug}.pdf",   # 本地路径
    "pdf_url": "https://www.ema.europa.eu/...",       # 原始 URL
    "pdf_parsed": True,                                # 是否已解析
    "pk_parameters": "...",                            # 解析出的 PK 参数
}
```

## 4.2 PDF 解析模块接口（parser/pdf_parser.py）

```python
"""
parser/pdf_parser.py — 统一 PDF 解析入口

三级策略（按优先级）：
  1. MinerU（配置 MINERU_API_KEY 时使用）
  2. pdfplumber（pip install pdfplumber）
  3. 正则二进制提取（永不失败，兜底用）

对外接口：
  parse_pdf_bytes(pdf_bytes: bytes) -> str
      返回：提取的纯文本

  parse_pdf_url(url: str, save_path: str) -> dict
      下载 URL → 存 save_path → 解析 → 返回结构化结果
      {
          "text": str,          # 提取文本
          "pages": int,         # 页数
          "method": str,       # 使用的解析方法
          "path": str,         # 本地文件路径
          "success": bool,      # 是否成功
      }

  ensure_pdf(url: str, drug: str, source: str, filename: str) -> dict
      缓存检查 → 存在直接返回 → 不存在则下载 + 解析
      {
          "path": str,         # 本地 PDF 路径
          "url": str,          # 原始 URL
          "downloaded": bool,  # 是否新下载
      }
"""

# 使用示例
from parser.pdf_parser import ensure_pdf, parse_pdf_bytes

result = await ensure_pdf(
    url="https://www.ema.europa.eu/.../product-information_en.pdf",
    drug="empagliflozin",
    source="ema",
    filename="smpc_forxiga.pdf"
)
if result["path"]:
    text = parse_pdf_bytes(Path(result["path"]).read_bytes())
```

---

# 📐 第五部分：已有模块说明（v2.3 更新）

## 5.1 模块状态总览

| 模块 | 文件 | v2.3 状态 | 变化 |
|------|------|----------|------|
| FDA openFDA | `sources/fda_drugs.py` | ✅ 完成 | 同 v2.1 |
| FDA PSG | `sources/fda_guidance.py` | ✅ 完成 | **新增 PDF 下载解析** |
| EMA | `sources/ema.py` | ✅ 完成 | **新增 SmPC PDF 下载解析** |
| PMDA | `sources/pmda.py` | ✅ 完成 | **新增 IF 文件 PDF 下载解析** |
| ICH M13A | `sources/ich_m13a.py` | ✅ 完成 | **改用 pdf_parser.py** |
| DailyMed | `sources/dailymed.py` | ✅ 完成 | 同 v2.1 |
| PubMed | `sources/pubmed.py` | ✅ 完成 | 同 v2.1 |
| CDE 临床试验 | `sources/cde.py` | ✅ 完成 | Playwright 版，全量 BE 字段 |
| CDE 一致性评价 | `sources/cde_yzxpj.py` | ⚠️ JS 渲染 | 同 v2.1 |
| CDE 参比制剂 | `sources/cde_reflisted.py` | ✅ 完成 | 内置缓存 |
| NMPA | `sources/nmpa.py` | 🔜 待开发 | 默认关闭 |
| drug_map | `drug_map.py` | ✅ 完成 | INN↔品牌名双向映射 |
| **pdf_parser** | `parser/pdf_parser.py` | 🆕 **v2.3 新增** | 统一 PDF 解析入口 |

## 5.2 EMA（sources/ema.py）v2.3 变化

**新增**：SmPC PDF 下载 + 解析

```
query() 执行流程（v2.3）：
  Step 1  EPAR 页面抓取（原有逻辑，不变）
  Step 2  从 products[i]['pdf_urls'] 取 SmPC PDF URL
  Step 3  ensure_pdf() 下载到 cache/{drug}/ema_smpc__{slug}.pdf
  Step 4  parse_pdf_bytes() 提取 SmPC 全文
  Step 5  正则提取 PK 参数（Cmax/AUC/tmax/t½/生物利用度）
  Step 6  写入 products[i]['pk_parameters'] + 'pdf_parsed'=True

返回新增字段：
{
    "products": [{
        "title": "Forxiga",
        "pdf_urls": ["...product-information_en.pdf"],
        "pdf_path": "cache/empagliflozin/ema_smpc__forxiga.pdf",  # v2.3 新增
        "pdf_parsed": True,                                         # v2.3 新增
        "pk_parameters": "Cmax: 387ng/mL, AUC: 2340ng·h/mL ...", # v2.3 新增
        "pk_parsed": {                                             # v2.3 新增
            "Cmax": "387", "AUC": "2340", "tmax": "1.5",
            "t1/2": "12.9", "bioavailability": "78%"
        }
    }]
}
```

**缓存逻辑**：
- `cache/{drug}/ema_smpc__{slug}.pdf` 存在 → 直接用，不重复下载
- PDF 下载失败 → `pdf_path` 为空，`pdf_parsed` 为 False，流程继续不报错

## 5.3 FDA PSG（sources/fda_guidance.py）v2.3 变化

**新增**：PSG PDF 下载 + 解析

```
query() 执行流程（v2.3）：
  Step 1  KNOWN_PSG_URLS 缓存命中 or PSG 列表页抓取（原有逻辑）
  Step 2  取 psg_url
  Step 3  ensure_pdf() 下载到 cache/{drug}/fda_psg.pdf
  Step 4  parse_pdf_bytes() 提取全文
  Step 5  正则提取 BE 研究设计字段：
            - 空腹/餐后要求
            - 参比制剂（RLD）名称
            - 样本量
            - 分析方法
  Step 6  写入返回 dict

返回新增字段：
{
    "psg_pdf_path": "cache/empagliflozin/fda_psg.pdf",   # v2.3 新增
    "psg_parsed": True,                                    # v2.3 新增
    "be_study_type": "空腹 + 餐后",                       # v2.3 新增（原来只有提示文字）
    "rld_name": "Forxiga（阿斯利康）",                     # v2.3 新增
    "sample_size": "48例",                                # v2.3 新增
    "analytical_method": "LC-MS/MS",                       # v2.3 新增
}
```

## 5.4 PMDA（sources/pmda.py）v2.3 变化

**新增**：IF 文件 PDF 查找 + 下载 + 解析

```
query() 执行流程（v2.3）：
  Step 1  搜索结果解析（原有逻辑，返回 products 列表）
  Step 2  从搜索结果中尝试提取 IF 文件 PDF URL
           （PMDA 搜索结果结构已知：URL pattern 固定）
  Step 3  若找到 IF PDF URL → ensure_pdf() 下载
  Step 4  parse_pdf_bytes() → 提取 PK 参数（日文需额外处理）
  Step 5  写入返回 dict

返回新增字段（products[i]）：
{
    "pdf_path": "cache/nifedipine/pmda_if__{id}.pdf",   # v2.3 新增
    "pdf_parsed": False,                                  # v2.3 新增（扫描版可能失败）
    "pk_parameters": "...",
}
```

**已知限制**：
- PMDA IF 文件可能为日文扫描图片版，pdfplumber 无法提取文字
- 这种情况：`pdf_parsed=False`，`pk_parameters` 为空，注明"需人工核实"
- 不阻塞流程，不报错

## 5.5 ICH M13A（sources/ich_m13a.py）v2.3 变化

**改造**：内联三级解析 → 改为调用 `pdf_parser.py`

```python
# v2.3 之前：内联三层解析逻辑
async def check_low_risk(drug_name: str) -> dict:
    pdf_bytes = await _download_m13a_pdf()
    text = _extract_with_mineru(pdf_bytes) or \
           _extract_with_pdfplumber(pdf_bytes) or \
           _extract_with_regex(pdf_bytes)
    ...

# v2.3：委托 pdf_parser.py
async def check_low_risk(drug_name: str) -> dict:
    pdf_path = os.path.join(CACHE_DIR, "ich_m13a.pdf")
    url = ICH_M13A_URLS[0]

    # 缓存检查
    if not os.path.exists(pdf_path):
        async with httpx.AsyncClient() as client:
            resp = await client.get(url)
            Path(pdf_path).write_bytes(resp.content)

    # 解析
    text = parse_pdf_bytes(Path(pdf_path).read_bytes())
    result = _is_low_risk_by_content(text, drug_name)
    return {"status": "success", ..., **result}
```

## 5.6 pdf_parser.py（parser/pdf_parser.py）🆕 v2.3 新增

**核心逻辑**：复用 ich_m13a.py 中已验证的三级解析代码，统一导出给所有 source 模块调用。

```python
def parse_pdf_bytes(pdf_bytes: bytes) -> str:
    """
    三级解析，优先用最准确的方法。

    Returns:
        提取的纯文本（可能乱序，供正则提取用）
    """
    # 层级一：MinerU
    if MINERU_AVAILABLE:
        text = _mineru_extract(pdf_bytes)
        if len(text) > 200:
            return text

    # 层级二：pdfplumber
    if PDFPLUMBER_AVAILABLE:
        text = _pdfplumber_extract(pdf_bytes)
        if len(text) > 200:
            return text

    # 层级三：正则兜底
    return _regex_binary_extract(pdf_bytes)


async def ensure_pdf(url: str, drug: str, source: str, filename: str) -> dict:
    """
    下载 PDF（带缓存）到 cache/{drug}/{source}__{filename}
    Returns: {"path": str, "url": str, "downloaded": bool}
    """
    cache_dir = Path(CACHE_DIR) / drug
    cache_dir.mkdir(parents=True, exist_ok=True)
    save_path = cache_dir / f"{source}__{filename}"

    if save_path.exists():
        return {"path": str(save_path), "url": url, "downloaded": False}

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(url)
        save_path.write_bytes(resp.content)

    return {"path": str(save_path), "url": url, "downloaded": True}
```

---

# 📦 第六部分：报告输出（v2.3）

## 6.1 输出结构

```
output/
  empagliflozin_20260327_153020/     ← 每次查询一个文件夹
      report.docx                   ← Word 报告（与 v2.2 相同）
      sources.zip                    ← 【v2.3 新增】所有原始资料压缩包
      README.txt                     ← 内容清单说明
```

## 6.2 sources.zip 内容清单

```
sources.zip/
  ├── fda_drugs.json                ← FDA openFDA API 原始响应
  ├── fda_guidance.json              ← FDA PSG 响应
  ├── fda_guidance.pdf               ← FDA PSG PDF（如已下载）
  ├── ema.json                      ← EMA EPAR 原始响应
  ├── ema_smpc.pdf                  ← EMA SmPC PDF（如已下载）
  ├── pmda.json                     ← PMDA 搜索结果
  ├── pmda_if.pdf                   ← PMDA IF PDF（如已下载）
  ├── ich_m13a.json                 ← ICH M13A 响应
  ├── ich_m13a.pdf                  ← ICH M13A PDF
  ├── pubmed.json                  ← PubMed 文献响应
  ├── cde_trials.json              ← CDE 临床试验数据
  ├── dailymed.json                ← DailyMed 响应
  └── sources.json                  ← 【关键】URL ↔ 本地路径对照表
```

`sources.json` 格式：

```json
{
  "generated_at": "2026-03-27T15:30:20+08:00",
  "drug_name": "empagliflozin",
  "files": [
    {
      "source": "FDA openFDA",
      "local_path": "fda_drugs.json",
      "original_url": "https://api.fda.gov/drug/label.json?search=...",
      "downloaded": true
    },
    {
      "source": "EMA SmPC",
      "local_path": "ema_smpc.pdf",
      "original_url": "https://www.ema.europa.eu/.../product-information_en.pdf",
      "downloaded": true,
      "parsed": true
    },
    {
      "source": "FDA PSG",
      "local_path": "fda_guidance.pdf",
      "original_url": "https://www.accessdata.fda.gov/...",
      "downloaded": true,
      "parsed": false,
      "note": "PSG PDF 无文本层，仅供人工查阅"
    }
  ]
}
```

## 6.3 Word 报告变化

`sources_page()` 改为指向 ZIP 内对应文件路径，不依赖外网链接：

```
┌─────────────────────────────────────────┐
│ 数据来源总览                             │
├──────────┬──────────┬──────────────────┤
│ 数据源   │ 状态      │ 原始资料          │
├──────────┼──────────┼──────────────────┤
│ FDA PSG  │ ✅ 已下载 │ sources.zip 内    │  ← 指向 ZIP 内路径
│ EMA SmPC │ ✅ 已解析 │ sources.zip 内    │
│ ICH M13A │ ✅ 已解析 │ sources.zip 内    │
│ PMDA IF  │ ⚠️ 扫描版 │ sources.zip 内    │
└──────────┴──────────┴──────────────────┘
```

---

# 🔄 第七部分：主流程与调用方式

## 7.1 CLI 开发调试（main.py）

```bash
python main.py
# 输入药名：empagliflozin
# 等待约 30-60 秒（含 PDF 下载时间）
# 报告生成到 output/{drug}_{ts}/（含 sources.zip）
```

## 7.2 生产服务（server.py）

```bash
python server.py
# 访问：http://localhost:18765
# 报告下载：GET /tasks/{task_id}/report        → Word 文件
# 原始资料：GET /tasks/{task_id}/sources.zip   → ZIP 文件（新增）
```

---

# 🧪 第八部分：单元测试规范

## 8.1 测试场景（每个 source 模块必须覆盖）

| 场景 | 说明 |
|------|------|
| PDF 已缓存 | 不发 HTTP 请求，直接用本地文件 |
| PDF 下载成功 | 保存到正确路径，解析正常 |
| PDF 下载失败 | `pdf_path` 为空，`pdf_parsed` 为 False，流程继续 |
| PDF 是扫描版 | `pdf_parsed` 为 False，原始 PDF 仍保存 |
| JSON 缓存有效 | 直接读缓存，不调 API |

## 8.2 pdf_parser 测试用例

```python
# parser/test_pdf_parser.py
import pytest
from parser.pdf_parser import parse_pdf_bytes

def test_regex_extract_returns_text():
    """兜底层正则提取，任意 PDF 都不应返回空"""
    sample_pdf = Path("tests/fixtures/sample.pdf").read_bytes()
    text = parse_pdf_bytes(sample_pdf)
    assert len(text) > 0

def test_mineru_used_when_available(monkeypatch):
    """MinerU 可用时优先使用"""
    monkeypatch.setattr("parser.pdf_parser.MINERU_AVAILABLE", True)
    text = parse_pdf_bytes(b"%PDF-1.4 ...")
    # 应调用 mineru，不应降级到正则
```

---

# 🚀 第九部分：本地运行与部署

## 9.1 依赖清单（v2.3 新增）

```bash
# v2.3 新增依赖
pip install pdfplumber>=0.11.0

# 可选（提升 PDF 解析质量）
pip install mineru     # 若已安装，继续用；未安装不影响（自动降级）
pip install paddleocr   # 日文/扫描版 PDF 备选（v3.0）
```

## 9.2 部署（腾讯云轻量，¥99/年）

```bash
# 1. 克隆项目
git clone <your-repo> /opt/pharma_intel
cd /opt/pharma_intel

# 2. 安装依赖
pip install -r requirements.txt
pip install pdfplumber

# 3. 配置 API Key（编辑 config.py）
# MINERU_API_KEY = "your-key"  # 可选

# 4. 运行
python server.py
```

---

# 📋 第十部分：v2.3 改动清单（供 Code Review）

| # | 文件 | 改动类型 | 说明 |
|---|------|---------|------|
| 1 | `parser/pdf_parser.py` | 🆕 新增 | 三级 PDF 解析统一入口 |
| 2 | `sources/ema.py` | 修改 | SmPC PDF 下载 + 解析，新增 `pk_parameters` 字段 |
| 3 | `sources/fda_guidance.py` | 修改 | PSG PDF 下载 + 解析，更新 `be_study_type` |
| 4 | `sources/pmda.py` | 修改 | IF PDF 查找 + 下载 + 解析 |
| 5 | `sources/ich_m13a.py` | 修改 | 内联三级解析 → 调用 `pdf_parser` |
| 6 | `report_generator.py` | 修改 | 新增 ZIP 生成，Word 报告内含 sources.zip |
| 7 | `config.py` | 修改 | 新增 `MINERU_API_KEY` 配置项（可选）|
| 8 | `requirements.txt` | 修改 | 新增 `pdfplumber>=0.11.0` |
| 9 | `DEVELOPER_MANUAL.md` | 更新 | 本文档，v2.3 |
| 10 | `docs/MODULES.md` | 更新 | 模块说明更新 |

---

# 📌 附录：接口契约速查

```python
# sources/base.py 统一导入
from sources import (
    DataSourceResult,
    FDADataSourceResult,
    PubMedDataSourceResult,
    ICHM13ADataSourceResult,
    DataSourceError,
    BaseDataSource,
)

# 每个数据源模块必须实现
async def query(drug_name: str) -> DataSourceResult:
    """
    Returns:
        dict（含顶层：status / drug_name / source）
        status: "success" | "not_found" | "error"
        PDF 字段（PDF 模块）：pdf_path / pdf_url / pdf_parsed / pk_parameters
    """

def get_source_name() -> str

# pdf_parser.py 核心接口
from parser.pdf_parser import parse_pdf_bytes, ensure_pdf

text = parse_pdf_bytes(pdf_bytes)        # 三级解析，返回纯文本
result = await ensure_pdf(url, drug, source, filename)  # 下载+缓存
```

---

*本手册版本：v2.3 | 最后更新：2026-03-27（PDF 存储解析层 + 原始资料 ZIP 输出）*
*更新内容：新增 pdf_parser.py；ema/fda_guidance/pmda 新增 PDF 下载解析；report_generator 输出 sources.zip*
*维护者：PharmaIntel 项目组*
