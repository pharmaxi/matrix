---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3044022007cbc29389bfee615946c2e623cec22d97ff0a078607919cf46c62de672ebbd402201946fd27a8e82bfcc92b929c64afd7d23ab0218dd5fcffa103f745070e8ca018
    ReservedCode2: 304502202625d36387b14ea4eeb70ecdb75e3888fea5fe8a751f033f7530c8f572a301410221008f76b1969e7b75b44ec6fd8a763fb9851919706f4e4288c3e9e7101cdef6549f
---

# PharmaIntel v2.3 开发计划

> **版本**：v2.3
> **日期**：2026-03-27
> **目标**：完成 PDF 存储解析层 + 原始资料 ZIP 输出

---

## 一、目标描述

### 1.1 核心产出

每次查询后，用户拿到两个文件：

| 文件 | 内容 |
|------|------|
| `report.docx` | Word 报告（与现有相同）|
| `sources.zip` | 所有原始资料（PDF + JSON），可逐条核对 |

`sources.zip` 内含：
- FDA/EMA/PMDA 原始 API 响应（JSON）
- EMA SmPC PDF、FDA PSG PDF、ICH M13A PDF
- `sources.json`（URL ↔ 本地路径对照表，人工核对时知道每条数据来自哪个文件）

### 1.2 验收标准

```
给定药名 "nifedipine"
  → output/nifedipine_20260327/ 下有 report.docx + sources.zip
  → sources.zip 内含 nifedipine 的 EMA SmPC PDF + FDA PSG PDF + ICH M13A PDF
  → sources.json 中每条数据对应到具体文件名
  → Word 报告里的 PK 参数来自 PDF 解析结果，非 LLM 自行推断
```

---

## 二、任务拆分

### 阶段一：基础设施（不破坏现有逻辑）

#### Task 1：新建 `parser/pdf_parser.py`
**内容**：从 `sources/ich_m13a.py` 抽出三级解析逻辑，封装为独立模块。

**接口**：
```python
def parse_pdf_bytes(pdf_bytes: bytes) -> str
    """三级解析，返回纯文本"""

async def ensure_pdf(url: str, drug: str, source: str, filename: str) -> dict
    """下载 PDF 到 cache/{drug}/{source}__{filename}，返回路径"""
    # 缓存存在时直接返回，不重复下载
```

**状态**：依赖项阶段一完成

#### Task 2：更新 `config.py`
**内容**：新增配置项
```python
MINERU_API_KEY = os.getenv("MINERU_API_KEY", "")   # 可选，有则用 MinerU
MINERU_AVAILABLE = bool(MINERU_API_KEY)            # 运行时判断
PDF_STORAGE_DIR = BASE_DIR / "cache"               # PDF 存储根目录
```

#### Task 3：更新 `requirements.txt`
**内容**：新增
```
pdfplumber>=0.11.0
```

---

### 阶段二：数据源 PDF 接入

#### Task 4：改造 `sources/ich_m13a.py`
**改动**：内联三级解析 → 改为调用 `pdf_parser.parse_pdf_bytes()`
**验证**：
```python
r = await ich_m13a.check_low_risk("empagliflozin")
assert r["status"] == "success"
assert "is_low_risk" in r
```
**影响**：其他 source 无感知

#### Task 5：改造 `sources/ema.py`
**改动**：在 `query()` 返回前，调用 `ensure_pdf()` 下载 SmPC PDF，`parse_pdf_bytes()` 提取文本，正则提取 PK 参数。

**新增返回字段**（`products[i]`）：
```python
"pdf_path": str,       # 本地路径，e.g. "cache/empagliflozin/ema_smpc__forxiga.pdf"
"pdf_parsed": bool,   # 是否成功解析出文字
"pk_parameters": str,  # Cmax/AUC/tmax/t½ 等原文片段
```

**正则提取规则**（与 `fda_drugs.py` 的 `_extract_pk_values()` 复用）：
```python
# 与 fda_drugs._extract_pk_values 相同逻辑
# 优先从解析文本中提取数值
# 若解析文本 < 200 字符：pdf_parsed=False，pk_parameters=原始提示
```

#### Task 6：改造 `sources/fda_guidance.py`
**改动**：在 `query()` 返回 success 时，调用 `ensure_pdf()` 下载 PSG PDF，`parse_pdf_bytes()` 提取文本，正则提取 BE 设计信息。

**新增返回字段**：
```python
"psg_pdf_path": str,
"psg_parsed": bool,
"be_study_type": str,      # "空腹 + 餐后"
"rld_name": str,          # 参比制剂名称
"sample_size": str,       # "48例"
"analytical_method": str,  # "LC-MS/MS"
```

#### Task 7：改造 `sources/pmda.py`
**改动**：在搜索结果解析后，尝试找 IF 文件 PDF URL，下载 + 解析。

**IF PDF URL 构造**：
- PMDA 搜索结果已有 PDF 链接，直接从 `products[i]['url']` 提取
- IF URL pattern：`https://www.pmda.go.jp/.../review-dialog/...if.pdf`

**边界处理**：
- 找不到 IF PDF URL：`pdf_path` 为空，不报错
- PDF 解析失败（扫描版）：`pdf_parsed=False`，PDF 本身仍保存到 `cache/`

---

### 阶段三：报告生成改造

#### Task 8：改造 `report_generator.py`
**新增**：
```python
def save_report(drug_name, markdown_content, raw_data, parsed_data) -> Path:
    """生成 output/{drug}_{ts}/report.docx"""
    # 原有逻辑不变
    # 新增：生成同目录 sources.zip

def _create_sources_zip(drug_dir: Path, raw_data: dict) -> Path:
    """从 cache/{drug}/ 打包所有原始资料为 sources.zip"""
    # 1. 扫描 cache/{drug}/ 下所有文件（JSON + PDF）
    # 2. 生成 sources.json（URL ↔ 路径对照表）
    # 3. 打包为 ZIP
```

**ZIP 内容清单**：
```
sources.zip
  fda_drugs.json
  ema.json
  ema_smpc__forxiga.pdf      # 有且有时
  fda_guidance.json
  fda_psg.pdf                 # 有且有时
  pmda.json
  pmda_if__xxx.pdf            # 有且有时
  ich_m13a.pdf
  pubmed.json
  cde_trials.json
  sources.json                 # 对照表
```

---

### 阶段四：测试与文档

#### Task 9：本地验证
```bash
# 1. 安装新依赖
pip install pdfplumber

# 2. 运行测试
python main.py
# 输入：nifedipine

# 3. 检查
ls output/nifedipine_*/
# 应有：report.docx + sources.zip

unzip -l output/nifedipine_*/sources.zip
# 应含：fda_guidance.json, ema.json, ich_m13a.pdf 等
```

#### Task 10：更新文档
- `docs/MODULES.md` — 更新模块说明
- `docs/TECH_RETROSPECTIVE_20260326.md` — 追加 v2.3 技术复盘

---

## 三、文件改动汇总

| Task | 文件 | 类型 | 改动量 |
|------|------|------|--------|
| 1 | `parser/pdf_parser.py` | 🆕 新建 | ~100 行 |
| 2 | `config.py` | 修改 | ~8 行 |
| 3 | `requirements.txt` | 修改 | ~1 行 |
| 4 | `sources/ich_m13a.py` | 修改 | ~20 行 |
| 5 | `sources/ema.py` | 修改 | ~60 行 |
| 6 | `sources/fda_guidance.py` | 修改 | ~60 行 |
| 7 | `sources/pmda.py` | 修改 | ~40 行 |
| 8 | `report_generator.py` | 修改 | ~80 行 |
| 9 | 本地验证 | — | — |
| 10 | 文档更新 | — | — |
| **合计** | | | **~370 行** |

---

## 四、风险与缓解

| 风险 | 概率 | 缓解方案 |
|------|------|---------|
| EMA SmPC PDF 是扫描版（图片）| 中 | `pdf_parsed=False`，原始 PDF 仍保存，人工可核对 |
| PMDA IF URL 找不到 | 中 | 降级：只保存 JSON，注明"IF 文件需手动下载" |
| PDF 下载超时阻塞 | 低 | `ensure_pdf` 加 timeout=30s，超时跳过不阻塞 |
| 重复下载耗时间 | 低 | `ensure_pdf` 缓存检查，存在直接返回 |
| 解析文本 < 200 字 | 低 | 触发正则兜底，仍返回文本；若全部 < 200 才标失败 |

---

## 五、不在本次范围内

以下内容在 v3.0 处理，不在 v2.3：

- [ ] `sources/nmpa.py` 实现（国内药品数据）
- [ ] Redis 持久化任务队列（替代内存 dict）
- [ ] PMDA IF 日文 OCR（PaddleOCR）
- [ ] 前端 UI 改造（显示 PDF 下载进度）
- [ ] 水平扩展（多 worker）
