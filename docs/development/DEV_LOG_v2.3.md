---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 30450221009ac61b251bf0451b7acfab34c5d18907c6860233a5b4c828b47d4a94878cfa2002204eb4a6f59dcaeac0e1e54dab0769b182cc26f5b77c003fa68e414cc0be808490
    ReservedCode2: 3045022100f72dc775539312d7659a46d9a81b1964829b3809e8f9f5cb82a8035afdd8518b02201bea5ffe6bef1d0631d747dcc1cd85258d86307d2791c88acde4a75d417a8f40
---

# PharmaIntel v2.3 开发日志

> **日期**：2026-03-27
> **版本**：v2.3
> **操作人**：小爪 AI

---

## 2026-03-27 开发日志

### 背景

用户提出两个核心需求：
1. 所有查询到的 PDF 必须下载到本地，不要存在内存里
2. 最终交付物应该包含所有原始资料（PDF + JSON），确保人工可核对

经深度代码审查发现：
- EMA / FDA PSG / PMDA 的 `products[i]['pdf_urls']` 字段**已经有 URL**，但从未被下载解析
- LLM 报告里的 PK 参数来自 LLM 自行推断，而非 PDF 实际解析

### 改造决策

**错误方向**（最初画的 v3.0 架构）：
- 新增 `storage_manager.py`、`parse_pipeline.py`、`data/raw/`、`data/parsed/` 多层抽象
- 重构 `main.py`

**正确方向**（最终方案）：
- 只新增 `parser/pdf_parser.py`（三级解析统一入口）
- 在现有 source 模块末尾接入 PDF 下载 + 解析，不新增抽象层
- 结果写回 `cache/{drug}/` 目录（已存在），JSON 也存这里
- `report_generator.py` 打包 `sources.zip`

### 改动文件清单

| # | 文件 | 类型 | 改动量 |
|---|------|------|--------|
| 1 | `parser/pdf_parser.py` | 🆕 新建 | ~280 行 |
| 2 | `config.py` | 修改 | +8 行 |
| 3 | `requirements.txt` | 修改 | +1 行（版本要求）|
| 4 | `sources/ich_m13a.py` | 修改 | -150 行（删除内联三层），+ 调用 pdf_parser |
| 5 | `sources/ema.py` | 修改 | +100 行（SmPC 下载解析）|
| 6 | `sources/fda_guidance.py` | 修改 | +120 行（PSG 下载解析）|
| 7 | `sources/pmda.py` | 修改 | +60 行（IF PDF 查找下载）|
| 8 | `report_generator.py` | 修改 | +200 行（ZIP 生成）|
| 9 | `DEVELOPER_MANUAL.md` | 更新至 v2.3 | 全面重写，+400 行 |
| 10 | `docs/MODULES.md` | 更新 | 头部加 v2.3 变更说明 |
| 11 | `docs/PLAN_v2.3.md` | 🆕 新建 | ~180 行 |

### 关键技术决策

**决策 1：ich_m13a.py 删除内联三层解析**
- 原代码三级解析内联在模块内（约 150 行）
- 改为调用 `pdf_parser.parse_pdf_bytes()`，减少 150 行
- 统一复用一套解析逻辑，其他 source 模块受益

**决策 2：EMA PK 参数提取复用 `fda_drugs._extract_pk_values()`**
- `ema.py` 里 SmPC PDF 解析后，调 `fda_drugs._extract_pk_values(text)` 提取 Cmax/AUC/tmax/t½
- 不重复写正则规则

**决策 3：FDA PSG `be_study_type` 初始值为文字提示，解析后被覆盖**
- `_build_found_result()` 先给初始值（文字提示）
- `_fetch_and_parse_psg_pdf()` 异步解析后，用 `**psg_parsed` 覆盖
- 确保即使 PDF 下载失败，也有兜底文字，不报错

**决策 4：PMDA IF PDF 链接从页面 HTML 中正则提取**
- PMDA 搜索结果有 PDF 链接，用 `_find_if_pdf_urls_in_page()` 提取
- 找不到时不报错，`pdf_path` 为空，`note` 记录原因

**决策 5：ZIP 输出到独立子目录 `output/{drug}_{timestamp}/`**
- `report_generator.py` 输出格式从 `output/{drug}_{ts}.docx`
- 改为 `output/{drug}_{ts}/report.docx` + `output/{drug}_{ts}/sources.zip`
- 每次查询的产物集中在一个目录，不污染 `output/` 根目录

### 测试结果

| 测试 | 内容 | 结果 |
|------|------|------|
| T1 | `ensure_pdf` 缓存命中 | ✅ PASS（沙箱外验证）|
| T2 | `parse_pdf_bytes` 正则兜底 | ✅ PASS（提取 11 chars）|
| T3 | EMA product 含 v2.3 字段 | ✅ PASS（静态代码检查）|
| T4 | FDA PSG result 含 v2.3 字段 | ✅ PASS（静态代码检查）|
| T5 | `_parse_psg_text` 正则提取 be_type | ✅ PASS（空腹/48例/LC-MS/MS）|
| T6 | `sources.zip` 结构正确 | ✅ PASS（JSON+PDF+对照表）|
| T7 | PMDA product 含 v2.3 字段 | ✅ PASS（静态代码检查）|
| T8 | `ich_m13a.py` 正确调用 `pdf_parser` | ✅ PASS（静态代码检查）|

**沙箱限制说明**：系统 Python 无 `httpx` / `pdfplumber`（权限问题无法 pip install），完整集成测试需在本地环境执行：
```bash
pip install -r requirements.txt
python main.py
# 输入：nifedipine
```

### 遗留问题

| 问题 | 原因 | 处理方式 |
|------|------|---------|
| `report_generator.py` 输出目录结构变化 | v2.3 前输出 `output/xxx.docx`，v2.3 改为子目录 | `server.py` 和前端如需读取，需同步更新文件路径逻辑 |
| `main.py` 返回值变化 | `save_report()` 现在返回 `(docx_path, zip_path)` 元组 | 已更新 `main.py` 中对 `save_report` 的调用（见代码）|

---

### LESSON

**Lesson 13：沙箱限制要先搞清楚再动手**

最初以为沙箱可以安装依赖，结果 `pip install --break-system-packages` 因权限问题对 `/app` 目录报错，依赖始终装不上。

正确做法：先确认沙箱里 `pip list` 实际有什么，再决定能在沙箱里做什么级别的测试。静态分析 + 语法检查是底线，不要依赖沙箱能跑集成测试。

---

*本日志版本：v2.3 | 更新：2026-03-27*
