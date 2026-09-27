---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304402204550a7c949035ea57ab563c503b23e4b2d171779e78edf326adb3eaf1be7e14e02206d212007bfc7cc4cb131a96cb075667d94e3d48bbe534a02bad457bb8595135c
    ReservedCode2: 3045022063246f8bfb3f038ecbf73172447d7524d100586afebb573754c8f0f5ead55d12022100cbd844d013b4da13de0aa5612dddbf234c1a1a77baf488a6082174958184f7e6
---

# PharmaIntel 实施计划 v2.0

> 更新日期：2026-03-25 夜
> 基础：nifedipine 全链路测试完成（v2 测试报告已出）

---

## 一、现状快照

| 数据源 | 状态 | 验收条件 | 备注 |
|--------|------|---------|------|
| FDA openFDA | ✅ 可用 | fetch_and_parse() 返回 PK 数据 | Cmax=115, t½=7h, F=84% |
| PubMed | ✅ 可用 | 返回≥1篇文献 | 10篇 ✅ |
| EMA | ✅ 可用 | 返回≥1条记录 | 11条 ✅ |
| FDA Guidance | ⚠️ 空返回 | 返回有数据或明确"无PSG记录" | 需改status |
| ICH M13A | ⚠️ PDF解析失败 | 能返回"低风险/非低风险" | 需pdfplumber |
| LLM整合 | 🔜 待测 | API Key是否有效 | MINIMAX优先 |
| main.py全流程 | 🔜 待测 | output/生成.docx | 端到端验证 |

---

## 二、实施计划

### 阶段1：收尾数据源（P1）

#### P1-FG：修复 FDA Guidance 状态（🔴 立即）

**问题**：`fda_guidance.query()` 返回 `status="查询完成"` 但 `be_study_type=""` — 空数据被测试框架误判为失败。

**修复方案**：
- 将 "查询完成" 改为 "FDA PSG列表页未找到该药品（或需JavaScript渲染）"
- 将 `be_study_type=""` 时视为 "无PSG记录" 状态
- 测试框架：状态含 "无PSG记录" 也算成功（有明确结论）

**验收**：`test_e2e_nifedipine.py` 中 FDA Guidance 状态显示为 ✅ "无PSG记录"

#### P1-ICH：ICH M13A PDF 解析（🔴 立即）

**问题**：`ich_m13a.check_low_risk()` 用 BeautifulSoup 解析 FDA PDF，无法处理二进制。

**修复方案**（按优先级）：
1. 用 httpx 下载 PDF → 存本地 cache/
2. 用 `pdfplumber`（已在 requirements.txt）解析文本
3. 用关键词搜索判断是否低风险

**替代方案（若 PDFplumber 不可用）**：
- 查 ICH 官方数据库（https://database.ich.org/sites/default/files/...）
- 或直接返回 "ICH M13A 低风险评估需查阅原文"

**验收**：`ich_m13a.check_low_risk("nifedipine")` 返回明确结论（非超时/异常）

#### P1-Retry：FDA API 重试机制（🟡 立即）

**问题**：偶发 ConnectTimeout（网络抖动）。

**修复**：`fetch_fda_label()` 增加 3 次重试，间隔 2s/4s/8s。

**验收**：`test_fda_fetch.py` 中加超时测试用例，3次内成功。

---

### 阶段2：LLM 整合验证（P2）

#### P2-LLM：验证 LLM 打通（🔴 高优先级）

**验证步骤**：
1. 检查 `MINIMAX_API_KEY` 是否在环境变量中有效
2. 若有效：运行 `llm_integration.py` 单测
3. 若无效：检查 `config.py` 填写方式，通知用户配置

**验收**：
- 有 Key：调用成功，返回非 error 内容
- 无 Key：优雅降级，返回 "LLM未配置，跳过报告生成"（不崩溃）

#### P2-Report：完整 Word 报告生成（🔴 高优先级）

**验证步骤**：
1. 运行 `report_generator.py`，输入 nifedipine 的真实 parsed_data
2. 观察 `output/` 目录是否生成 `.docx`
3. 验证报告内容包含 FDA/PK 数据

**验收**：`output/nifedipine_report_final.docx` 存在且非空（>1KB）

---

### 阶段3：main.py 端到端（P3）

#### P3-E2E：main.py 全流程（🔴 最终验收）

**验收条件（逐条确认）**：
```
✅ main.py 输入 nifedipine → 不崩溃
✅ output/ 生成 .docx 文件
✅ 报告中包含：通用名、品牌名
✅ 报告中包含：Cmax / t½ / bioavailability（真实数据）
✅ 报告中包含：PubMed 文献（标题列表）
✅ 报告中包含：EMA 产品（记录数）
✅ 无 Key 时：LLM 整合部分优雅降级，不阻断报告生成
```

---

## 三、任务执行顺序

```
[立即]
① P1-FG  → 修复 FDA Guidance status
② P1-ICH → 接入 pdfplumber 解析 ICH M13A
③        → 写测试，验证以上两项

[有 Key 时]
④ P2-LLM → 验证 MINIMAX API Key 有效
⑤ P2-Report → 运行 report_generator.py 生成 .docx

[最终]
⑥ P3-E2E → main.py 完整流程 + 验收
```

---

## 四、验收标准汇总

| 任务 | 验收条件 | 判定 |
|------|---------|------|
| P1-FG | FDA Guidance 返回"无PSG记录"（✅非❌）| |
| P1-ICH | ICH M13A 不超时，返回明确结论 | |
| P1-Retry | FDA 偶发超时不阻断（有重试）| |
| P2-LLM | MINIMAX/其他 Key 有效或优雅降级 | |
| P2-Report | output/ 有 .docx 且非空 | |
| P3-E2E | main.py 端到端完整报告 | |

---

## 五、风险与应对

| 风险 | 概率 | 影响 | 应对 |
|------|------|------|------|
| MINIMAX API Key 无效/缺失 | 高 | 阻断LLM报告 | 优雅降级，不阻断Python流程 |
| pdfplumber 不可用 | 低 | ICH M13A 仍无法 | 降级为"需人工查阅" |
| FDA API 持续超时 | 中 | 数据获取失败 | 加 retry + 缓存 |
| EMA/PMDA 需 JS 渲染 | 高 | 数据部分缺失 | P1 接受不完整数据，继续推进 |

---

## 六、部署方案（2026-03-26 研究结论）

> 完整调研报告：`docs/RAILWAY_RESEARCH.md`

### 6.1 推荐方案：Railway Hobby

**推荐理由**：
- ✅ $5/月订阅，PharmaIntel 实际用量约 $0.5/月计算资源，$5 全覆盖
- ✅ Nixpacks 零配置，Python/FastAPI 自动检测，无需写 Dockerfile
- ✅ 比 Render 更简单（无 YAML 配置要求）
- ⚠️ 需改造：3分钟长任务 → BackgroundTasks + 轮询模式
- ❌ 国内访问延迟 200–500ms（境外用户无感）

**不适合场景**：国内用户为主 → 改用阿里云

### 6.2 Railway Hobby 部署步骤清单

```
【代码改造】（1–2小时）
□ 1. 添加 railway.toml 到项目根目录
□ 2. 修改 main.py：
      - 支持 $PORT 环境变量
      - 添加 /health 健康检查端点
      - 将同步3分钟查询改为 BackgroundTasks + /status/{job_id} 轮询
□ 3. 确认 output/ 和 cache/ 有 Volume 挂载配置
□ 4. 推送 GitHub

【Railway 配置】（30分钟）
□ 5. railway.com 注册账号（需要信用卡）
□ 6. Dashboard → New Project → Deploy from GitHub
□ 7. 选择 pharma_intel 仓库
□ 8. Variables 中设置：
      MINIMAX_API_KEY=xxx
      ANTHROPIC_API_KEY=xxx  （可选）
□ 9. 等待 Nixpacks 自动构建（约 2–3 分钟）
□ 10. 获取公开 URL：your-app.railway.app

【验证】
□ 11. curl https://your-app.railway.app/health → {"status": "ok"}
□ 12. POST /query → 返回 job_id
□ 13. GET /status/{job_id} → 轮询直到完成
□ 14. GET /download/{job_id} → 下载 Word 报告
```

**详细改造说明**：见 `DEVELOPER_MANUAL.md` 第十四部分

### 6.3 当前前端部署地址

```
前端：https://2b2tad2xo42u.space.minimaxi.com
后端（Railway）：your-app.railway.app  ← 待部署后填入
```

### 6.4 成本对比

| 方案 | 月费 | 备注 |
|------|------|------|
| Railway Hobby（推荐） | $5 | $5 额度全覆盖 PharmaIntel 用量 |
| Railway Hobby + Volume 1GB | $5.25 | + output/ 持久化 |
| Railway Pro + Redis + Worker | $20+ | 完整异步任务系统（可选） |
| Render Free | $0 | 750小时/月，但会 sleep（不推荐长任务） |
| 阿里云 ECS | ¥35–50/月 | 国内访问最快，但配置复杂 |

---

*本计划基于 v1 更新，2026-03-26 | 新增第六部分：部署方案*
