---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022100872e8145b2ad3cc3777b3461e652ca209f364298293de623b2ce3ff08f9c5426022062672692d0b3a1bc457c77d8295b246029bf8c9912390fd9073fbb2c0a2ba821
    ReservedCode2: 3046022100de3233e78d6c00031a766bbb142d9ed7e0de6bc12730be185d036f4d1f094f0d022100a5286eeb085c729da1e69f5f5851c39059f3b04de92a2cade925deaefb9f198e
---

# PharmaIntel v2.5 工作计划

> **基准日期**：2026-03-27
> **版本**：v2.5
> **目标**：完成四大数据源网络验证，输出 v2.5 测试报告

---

## 一、v2.5 当前状态（2026-03-27）

### ✅ 已完成

| # | 任务 | 文件 | 验证 |
|---|------|------|------|
| M1 | ICH M13A URL 修正 | `sources/ich_m13a.py` | HTTP 200 ✅ |
| M2 | EMA JSON API 重构 | `sources/ema.py` | 2674条记录 ✅ |
| M3 | FDA PSG URL 参数修正 | `sources/fda_guidance.py` | `?event=BasicSearch&drug=` ✅ |
| M4 | CDE 解析器修复 | `sources/cde_reflisted.py` | 舒林酸片 13条 ✅ |

### 🔲 待完成

| # | 任务 | 依赖 | 备注 |
|---|------|------|------|
| M5 | 完整流程实测（12源并行） | playwright 环境 | 端到端测试 |
| M6 | v2.5 测试报告 | M5 | `docs/TEST_REPORT_v2.5.md` |
| M7 | 用户手册更新至 v2.5 | — | 本轮同步完成 |

---

## 二、M5 — 完整流程实测（playwright 环境）

### 目标
在有 chromium 的环境中运行 `python main.py`，输入测试药品，验证：
1. EMA playwright 通路：成功获取 EPAR/SmPC
2. FDA PSG playwright 通路：成功提取 PDF URL + 解析
3. CDE yaozh：成功返回结果（而非 403）

### 测试矩阵

| 药品 | 用途 | 预期 |
|------|------|------|
| Fluvastatin sodium extended-release | M2/M3/M4 联动 | EMA no_record + FDA PSG found + CDE 13条 |
| Dapagliflozin | 欧盟中心授权 | EMA success + FDA success |
| Amlodipine besylate | 复方制剂 | EMA 复方 found |
| Nifedipine | 非中心授权 | EMA no_record（预期行为） |

### 预期输出
```
output/
  fluvastatin_v25_test/
    report.md          # 完整报告
    sources.json       # 原始数据
    sources.zip        # PDF+原始文件
```

---

## 三、M6 — 测试报告（TEST_REPORT_v2.5.md）

### 格式
```markdown
## 测试药品：<INN>
### 网络验证
- ICH M13A: HTTP 200 / 路径 / 文件大小
- EMA JSON: HTTP 200 / 记录数 / 缓存命中
- FDA PSG: playwright found / PDF URL / 解析结果
- CDE: drugfuture N条 / yaozh N条 / 内置缓存 N条
### 数据质量
- INN 标准化：fluvastatin sodium → fluvastatin ✅
- CDE form/spec 匹配：缓释片+80mg → 2 exact ✅
### 报告输出
- 字数 / 章节数 / 完成度
```

---

## 四、M7 — 用户手册 v2.5

**同步更新**（本次已执行）：
- 系统概述：v2.5 新增 M2 EMA JSON API 说明
- ICH M13A：更新为 `database.ich.org` final URL
- CDE 参比制剂：更新为三源并行架构
- 已知限制：EMA 非中心授权药品说明

---

## 五、下一步（P0：playwright 环境实测）

**触发条件**：在有 chromium 的环境（Linux with playwright installed / macOS / Windows）中运行：

```bash
cd /workspace/仿制药开发
playwright install chromium   # 只需一次
/app/.venv/bin/python3 main.py
# → 输入：fluvastatin sodium extended-release
# → 等待 3-5 分钟
# → 检查 output/fluvastatin_v25_test/report.md
```

**验证标准**：
- ✅ EMA：status = `no_ema_central_record`（预期）
- ✅ FDA PSG：has_psg = True，be_study_type 非空
- ✅ CDE：total_count ≥ 7，缓释片 80mg exact ≥ 2

---

## 六、中期计划（v2.6 候选）

| 优先级 | 任务 | 说明 |
|--------|------|------|
| P1 | PMDA 数据源日语 INN 映射 | 日文化名 + CDE 公示平台联动 |
| P2 | PubMed 搜索质量提升 | LLM 辅助摘要生成 |
| P3 | LLM 报告质量 | 接入 MiniMax/DeepSeek API |
| P4 | 多药品并行调研 | Excel 批量输入 → 批量报告 |

---

*计划制定：2026-03-27*
*下次检查：playwright 环境可用时*
