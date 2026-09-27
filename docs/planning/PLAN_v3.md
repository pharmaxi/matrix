---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304502201b665dbf9fe1ecd89f78f3533dc1b080c12bd5029b4f098508c3b224bb799a20022100fc8dc7a84aa6fb695a491eda08945dd42892b9f7016d73c8987dfa16a3d23240
    ReservedCode2: 304502205fb84db4cf513c0bd7ee95e11b19fec83a69f4632b68b01d47fd7536bbd20e77022100935afb84df7cc898bfae3249450fc1c7f026e567ddd3a95c0e7aadb2f1195c51
basis: 开发者日志(2026-03-26) + 开发者手册(v2.0) + 现状盘点
created: 2026-03-26T00:00:00Z
version: v3.0
---

# PharmaIntel 实施计划 v3.0

> 整理日期：2026-03-26
> 当前基准：2026-03-26 开发者日志完成后

---

## 一、现状快照

```
✅ 已完成（今日 2026-03-26）
  ├── base.py 契约统一（10个模块 100% 符合接口规范）
  ├── BeautifulSoup 依赖全移除（10个模块零 bs4 依赖）
  ├── inn_rules.py（300+药品 INN 中英文对照）
  ├── 前端中文界面 + 部署（https://k5cwe2zpkw4k.space.minimaxi.com）
  ├── sources/fda_guidance.py（P1-FG ✅）
  ├── sources/ich_m13a.py（P1-ICH ✅）
  └── sources/fda_drugs.py（P1-Retry ✅ + 正则加强 + Title Case）

🔴 待完成
  ├── P2-LLM    MINIMAX API Key 连通验证
  ├── P2-Report Word 报告生成（接 LLM）
  └── P3-E2E    main.py 端到端验证
```

---

## 二、待开发任务清单

### P1-Retry：FDA API 偶发超时自动重试 ✅

**问题**：偶发 `ConnectTimeout`，无重试机制，网络抖动直接导致查询失败。

**现状**：`fda_drugs.py` 已实现 3 次重试（1s / 2s / 4s）指数退避。

**涉及文件**：`sources/fda_drugs.py`

**验收**：沙箱网络不稳定，以本地执行为准。

---

### P2-LLM：MiniMax API Key 连通验证

**问题**：不知道 Key 是否有效，不知道 base URL 是否正确。

**现状**：`llm_integration.py` 已写好，但未实测。

**目标**：单次调用验证，返回非 error 结构。

**涉及文件**：`llm_integration.py`、`config.py`

**验收**：
```
python -c "import asyncio; from llm_integration import generate_summary; print(asyncio.run(generate_summary({'fda': {'brand_name':'test'}})))"
→ 返回非 error 内容
```

**可能结果**：
- ✅ Key 有效 → 继续 P2-Report
- ❌ Key 无效/配额用尽 → 降级为"无 LLM 摘要，报告仅含原始数据"
- ❌ 格式错误 → 修复 `llm_integration.py`

---

### P2-Report：Word 报告生成

**前置条件**：P2-LLM 验证通过。

**问题**：`report_generator.py` 未在真实 Key 下跑过。

**目标**：给定 nifedipine 的真实数据，生成 `.docx` 到 `output/`。

**涉及文件**：`report_generator.py`、`llm_integration.py`

**验收**：
```
python main.py
→ 输入：nifedipine
→ output/ 有 .docx 文件（> 5KB）
→ 报告含：通用名、品牌名、PK 参数、文献标题
```

---

### P3-E2E：main.py 端到端验证

**前置条件**：P2-Report 验收通过。

**目标**：完整流程跑通，报告内容经人工确认可用。

**验收清单**：
```
□ main.py 输入 nifedipine → 无崩溃
□ output/ 生成 .docx（> 5KB）
□ 报告含：通用名、品牌名
□ 报告含：Cmax / t½ / bioavailability（真实数据）
□ 报告含：PubMed 文献（≥1篇标题）
□ 报告含：EMA 产品记录
□ 无 LLM Key 时：降级不阻断，报告仍生成
```

---

## 三、部署相关（本次不纳入开发）

部署方案已确认（见 `DEVELOPER_MANUAL.md` 第八部分）：

| 平台 | 状态 | 备注 |
|------|------|------|
| 前端（已部署） | ✅ 完成 | https://k5cwe2zpkw4k.space.minimaxi.com |
| 腾讯/阿里云轻量 | 🔜 用户决策 | 本地运行验证后决定 |
| Railway | 备选（境外） | 需改 server.py 轮询模式 |

**本次开发期间使用本地运行**（`python main.py`）。

---

## 四、执行顺序（已更新）

```
第一步 → P1-Retry    ✅ 已完成（重试机制 + 正则加强 + Title Case）
第二步 → P2-LLM      未开始（Key 验证）
第三步 → P2-Report   未开始（Word 报告）
第四步 → P3-E2E      未开始（人工确认）
```

---

## 五、风险与降级

| 风险 | 概率 | 影响 | 应对 |
|------|------|------|------|
| MiniMax Key 无效/配额用尽 | 高 | 阻断 P2-Report | 降级：generate_summary 返回空字符串，报告仍生成 |
| 沙箱网络超时 | 中 | P1-Retry 测试不准 | 以本地执行为准（沙箱测仅验证不崩溃） |
| report_generator.docx 格式乱码 | 低 | 报告不可用 | 安装 fonts-noto-cjk（文档已有说明） |
| server.py 3分钟超时 | 高（沙箱） | 无法沙箱测试 | 本地测试，server.py 轮询改造另计 |
