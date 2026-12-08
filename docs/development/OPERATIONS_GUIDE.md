# PharmaIntel 运维操作手册

> **版本**: v1.0 | **更新日期**: 2026-04-04  
> **适用角色**: 运维工程师、测试人员、DevOps

---

## 目录

1. [Debug 模式操作指南](#1-debug-模式操作指南)
2. [常见问题诊断（Top 5）](#2-常见问题诊断-top-5)
3. [质量门禁与熔断机制详解](#3-质量门禁与熔断机制详解)
4. [复盘报告撰写模板](#4-复盘报告撰写模板)
5. [生产环境巡检清单](#5-生产环境巡检清单)

---

## 1. Debug 模式操作指南

### 1.1 何时使用 Debug 模式

| 场景 | 推荐模式 | 原因 |
|------|----------|------|
| 新数据源首次接入验证 | ✅ Debug | 逐步观察每步输出，快速定位问题 |
| 数据源 API 变更排查 | ✅ Debug | 详细日志 + 指标表格便于分析 |
| 性能瓶颈定位 | ✅ Debug | 每步独立计时，精确到毫秒 |
| LLM Prompt 调优 | ✅ Debug | 可单独执行 Step 7 验证报告质量 |
| 生产环境日常查询 | ✅ Production | 并发高效，自动容错 |
| 批量药品查询 | ✅ Production | 多源并发，总耗时最短 |

### 1.2 操作步骤

#### Step 0: 环境准备

```bash
# 1. 进入项目目录
cd d:\agent\0.PharmaIntel

# 2. 激活虚拟环境
.venv\Scripts\activate

# 3. 验证 Python 环境
python --version   # 需要 3.11+

# 4. 验证关键依赖
python -c "import httpx, asyncio; print('✅ 核心依赖正常')"
```

#### Step 1: 选择数据源并执行

```bash
# EMA 测试（推荐首选 —— 最稳定）
python main.py --mode debug --source "05_EMA" "Oseltamivir"

# CDE 测试（中文药名）
python main.py --mode debug --source "04_CDE临床试验" "达格列净"

# PMDA 测试
python main.py --mode debug --source "06_PMDA" "Oseltamivir"
```

#### Step 2: 观察输出

Debug 模式会输出以下信息：

```
======================================================================
  🔍 [Debug] 05_EMA  |  Oseltamivir  |  全部 (1-7)
======================================================================

[05_EMA] Step1.KEYWORD 关键词准备
[05_EMA] Step2.QUERY 查询数据源
[05_EMA] Step3.FETCH 获取原始数据
[05_EMA] Step4.STORE 持久化存储
[05_EMA] Step5.PARSE 解析数据
[05_EMA] Step6.MAPPING_REPORT 生成映射报告
[05_EMA] Step7.LLM_REPORT 生成LLM报告

  步骤              状态     耗时(s)   数据量    备注
  ───────────────── ──────── ──────── ─────── ────────────────────
  KEYWORD           ✓       0.0001       0  
  QUERY             ✓       2.3456       5  5 条
  FETCH             ✓       8.9012       5  5 条
  STORE             ✓       0.1234       5  5 条
  PARSE             ✓       1.5678       5  5 条
  MAPPING_REPORT    ✓       0.2345       1  1 条
  LLM_REPORT        ✓      45.6789       1  1 条
  ───────────────── ──────── ──────── ─────── ────────────────────
  总计: 59.8519s  |  步骤数: 7
======================================================================

📝 复盘报告已生成: .trae/specs/datasource-workflow-implementation/reviews/diagnostic_20260404_093000.md
```

#### Step 3: 解读指标表

| 列名 | 含义 | 正常值参考 |
|------|------|-----------|
| **步骤** | WorkflowStep 枚举名称 | — |
| **状态** | `✓`=成功 `✗`=失败 `⊘`=跳过 | 全部为 `✓` |
| **耗时(s)** | 该步骤执行时间（秒） | QUERY<10s, FETCH<30s, LLM<120s |
| **数据量** | 该步骤处理的数据条数/字节数 | >0 表示有数据产出 |
| **备注** | 自动摘要或错误信息前28字符 | 无错误信息 |

**异常指标判断**：
- ⚠️ QUERY 耗时 >15s → 可能网络延迟或API响应慢
- ⚠️ FETCH 耗时 >60s → PDF下载可能卡住或文件过大
- ⚠️ LLM_REPORT 耗时 >180s → LLM服务可能过载
- ❌ 数据量 = 0 且状态 = ✓ → 数据源返回空结果
- ❌ 状态 = ✗ → 查看备注中的错误详情

#### Step 4: 检查生成的文件

```
outputs/
├── 05_EMA/
│   └── ema_YYYYMMDD_HHMMSS/
│       ├── mapping_report.json    # 字段映射报告
│       ├── llm_report.md          # LLM 分析报告
│       └── raw_data/              # 原始数据缓存
│           └── *.pdf              # 下载的 SmPC PDF 文件

.trae/specs/datasource-workflow-implementation/reviews/
└── diagnostic_YYYYMMDD_HHMMSS.md  # 自动生成的诊断复盘报告
```

### 1.3 完整示例：EMA Oseltamivir 测试会话

```bash
$ python main.py --mode debug --source "05_EMA" "Oseltamivir"

======================================================================
  🔍 [Debug] 05_EMA  |  Oseltamivir  |  全部 (1-7)
======================================================================

INFO     [05_EMA] Step1.KEYWORD 关键词准备
INFO     [05_EMA] Step2.QUERY 查询数据源
INFO     [EMA-MCP] 查询EMA药品数据库: oseltamivir
INFO     [05_EMA] Step3.FETCH 获取原始数据
INFO     [EMA-MCP] 下载SmPC PDF: Tamiflu_25mg...
INFO     [05_EMA] Step4.STORE 持久化存储
INFO     已保存: cache/oseltamivir/ema_smpc_Tamiflu.pdf
INFO     [05_EMA] Step5.PARSE 解析数据
INFO     [EMA-PARSER] PK参数提取: Cmax=...
INFO     [05_EMA] Step6.MAPPING_REPORT 生成映射报告
INFO     [05_EMA] Step7.LLM_REPORT 生成LLM报告
INFO     [LLM] 调用Claude生成分析报告...

  步骤              状态     耗时(s)   数据量    备注
  ───────────────── ──────── ──────── ─────── ────────────────────
  KEYWORD           ✓       0.0001       0  
  QUERY             ✓       2.1345       3  3 条
  FETCH             ✓       7.8923       3  3 条
  STORE             ✓       0.0987       3  3 条
  PARSE             ✓       1.2345       3  3 条
  MAPPING_REPORT    ✓       0.1876       1  1 条
  LLM_REPORT        ✓      42.5678       1  1 条
  ───────────────── ──────── ──────── ─────── ────────────────────
  总计: 54.1155s  |  步骤数: 7
======================================================================

📝 复盘报告已生成: .trae/specs/.../reviews/diagnostic_20260404_093000.md
```

**结果判断**：
- ✅ 所有步骤状态为 `✓` → **测试通过**
- ✅ 总耗时 < 120s → **性能达标**
- ✅ 数据量均 >0 → **数据完整**
- 📄 复盘报告已生成 → **可归档记录**

---

## 2. 常见问题诊断（Top 5）

### 2.1 问题速查表

| # | 问题现象 | 典型日志/报错 | 可能原因 | 解决方案 | 优先级 |
|---|---------|---------------|---------|---------|--------|
| 1 | **数据源返回空结果** | `mapping_report.json` 全为 null；数据量=0 | 网络/API 错误、数据源不可达 | 检查连通性，验证 API 端点 | P1 |
| 2 | **Playwright 启动失败** | `"Chromium not found"` / `"Executable doesn't exist"` | Chromium 未安装或路径错误 | 运行 `playwright install chromium` | P1 |
| 3 | **熔断器触发** | `"🔴 熔断触发! Circuit OPEN"` 日志 | 连续 ≥2 次失败 | 检查数据源状态，等待冷却或手动 reset | P1 |
| 4 | **循环检测跳过请求** | `"⚠️ 循环检测跳过"` 日志 | 第 3+ 次相同请求 | **预期行为**，或清空缓存重试 | P2 |
| 5 | **日文乱码 (PMDA)** | PMDA 显示 mojibake（乱码字符） | 编码检测错误 | 验证 `_handle_encoding_issues()` 回退链 | P1 |

### 2.2 详细诊断与修复

#### 问题 1：数据源返回空结果

**症状**：
```
QUERY             ✓       2.3000       0  
FETCH             ✓       0.0100       0  
PARSE             ✓       0.0500       0  
```
所有步骤数据量为 0，但状态显示成功。

**诊断步骤**：

```bash
# 1. 手动测试网络连通性
curl -I https://www.ema.europa.eu/en/medicines

# 2. 检查 API 是否变更（查看实际返回）
python -c "
import httpx
r = httpx.get('https://www.ema.europa.eu/api/...', timeout=10)
print(r.status_code)
print(r.text[:500])
"

# 3. 查看 debug 模式的详细日志
python main.py --mode debug --source "05_EMA" "Oseltamivir" 2>&1 | grep -E "(ERROR|WARN|failed)"
```

**常见修复**：
- API 端点 URL 变更 → 更新代码中的 URL 常量
- 需要 VPN/代理 → 配置 HTTP_PROXY / HTTPS_PROXY
- API 返回格式变化 → 更新解析逻辑

---

#### 问题 2：Playwright 启动失败

**症状**：
```
Error: Executable doesn't exist: C:\...\ms-playwright\chromium-xxx\chrome-win\chrome.exe
```

**修复命令**：

```bash
# 安装 Playwright 浏览器
playwright install chromium

# 如果上述命令不可用，尝试通过 pip 安装
pip install playwright
playwright install chromium

# 验证安装
python -c "from playwright.sync_api import sync_playwright; print('✅ Playwright OK')"
```

**降级方案**：CDE 数据源在 Playwright 不可用时自动回退到 httpx 路径。

---

#### 问题 3：熔断器触发

**症状**：
```
🔴 熔断触发! 数据源 [06_PMDA] 连续失败达到阈值
📝 诊断报告已生成: .trae/specs/.../reviews/diagnostic_xxx.md
CircuitOpenError: Circuit breaker OPEN for 06_PMDA, failures: 2
```

**理解熔断器行为**：

```
时间线:
  T+0s   第1次请求 → 失败 → failure_count = 1 (CLOSED)
  T+30s  第2次请求 → 失败 → failure_count = 2 → 触发 OPEN!
  T+30s  第3次请求 → 直接拒绝 (CircuitOpenError) ← 冷却期开始
  ...
  T+330s 冷却结束 → HALF_OPEN → 允许1次探测
  T+331s 探测成功 → CLOSED ✅ 恢复正常
  T+331s 探测失败 → OPEN ← 重新计时
```

**恢复选项**：

```bash
# 方案 A：等待冷却（默认 300 秒 / 5 分钟）
# 无需操作，自动恢复

# 方案 B：手动重置（需修改代码或使用管理接口）
# 在 Python 交互式中:
from quality_pipeline.circuit_breaker import CircuitBreaker
cb = CircuitBreaker(name="CB_06_PMDA")
cb.reset()  # 强制恢复为 CLOSED

# 方案 C：检查并修复根本原因后重启服务
```

**诊断报告位置**：`.trae/specs/datasource-workflow-implementation/reviews/`

---

#### 问题 4：循环检测跳过请求

**症状**：
```
⚠️ 循环检测跳过: 跳过重复请求 (原因: 循环检测, 已执行3次, 参数指纹: a1b2c3d4e5f6)
```

**这是预期行为还是问题？**

| 场景 | 判断 | 处理方式 |
|------|------|----------|
| 用户连续3次输入相同药名查询同一数据源 | ✅ 正常 | LoopDetector 正确拦截了重复请求 |
| 自动重试逻辑导致重复 | ⚠️ 需检查 | 重试前应清除指纹或增加随机参数 |
| 不同药名产生相同指纹 | ❌ Bug | 检查 `_hash_params()` 的序列化逻辑 |

**如需强制重新执行**：清空 LoopDetector 历史（当前版本需重启进程）。

---

#### 问题 5：PMDA 日文乱码

**症状**：
```
PARSE             ✓       1.2000       1  1 条
# 但解析出的日文字段显示为乱码: ç§´ã°ã‚„ã§™äºˆå½¢
```

**原因链路**：
```
HTTP Response (Shift_JIS/EUC-JP) 
  → httpx 默认 UTF-8 解码 
  → 编码不匹配 
  → 乱码
```

**诊断**：

```bash
# 检查原始响应的编码声明
python -c "
import httpx
r = httpx.get('https://www.drugfuture.com/pmda/...')
print('Content-Type:', r.headers.get('content-type'))
print('Apparent Encoding:', r.apparent_encoding)
print('Raw bytes (first 100):', r.content[:100])
"
```

**修复方向**：确保 PMDA 适配器的 `_handle_encoding_issues()` 方法包含以下回退链：
1. Content-Type 声明的编码
2. `apparent_encoding` 自动检测
3. 手动尝试 Shift_JIS → EUC-JP → UTF-8
4. `chardet` 库检测（如果可用）

---

## 3. 质量门禁与熔断机制详解

### 3.1 质量阈值标准

| 维度 | EMA/PMDA 目标值 | CDE 目标值 | 当前达成情况 |
|------|----------------|-----------|-------------|
| **完整性 (Completeness)** | ≥ 90% | ≥ 90% | EMA ✅ ~95%, CDE ⚠️ ~33% |
| **准确性 (Accuracy)** | 100% | 100% | ✅ 各源内部一致 |
| **覆盖率 (Coverage)** | ≥ 95% | ≥ 90% | EMA ✅, PMDA ⚠️, CDE ⚠️ |

> 注：框架本身 100% 可用，数据层受外部因素影响（见已知问题）

### 3.2 CircuitBreaker 状态机详解

```
                    ┌──────────────┐
                    │   CLOSED     │ ◄── 正常运行
                    │  (允许请求)   │
                    └──────┬───────┘
                           │
              连续失败 >= failure_threshold (默认2)
                           │
                           ▼
                    ┌──────────────┐
         ┌────────►│    OPEN      │◄─── 拒绝所有请求
         │         │  (熔断中)     │
         │         └──────┬───────┘
         │                │
         │     recovery_timeout 到期 (默认300s)
         │                │
         │                ▼
         │         ┌──────────────┐
         │         │  HALF_OPEN   │ ◄── 允许探测请求
         │         │  (试探恢复)   │
         │         └──┬───────┬───┘
         │            │       │
         │    探测成功  │   探测失败
         │            │       │
         │            ▼       └──→ OPEN (重新计时)
         │    ┌──────────────┐
         └────┤    CLOSED    │
              └──────────────┘
```

**各状态行为对比**：

| 状态 | 请求处理 | 计数器行为 | 日志级别 |
|------|---------|-----------|---------|
| **CLOSED** | 正常执行 | 失败计数累加，成功归零 | INFO |
| **OPEN** | 抛出 `CircuitOpenError` | 不变（冷却中） | WARNING |
| **HALF_OPEN** | 允许1个探测请求 | 成功→CLOSED, 失败→OPEN | INFO |

### 3.3 恢复流程

```
熔断触发后的恢复路径:

  自动恢复（推荐）
  ├── 等待 300 秒冷却期结束
  ├── 系统自动进入 HALF_OPEN 状态
  ├── 下一个请求作为探测请求发出
  └── 成功 → CLOSED ✅  / 失败 → 重新计时

  手动干预（紧急情况）
  ├── 排查并修复数据源问题
  ├── 通过管理接口调用 circuit_breaker.reset()
  ├── 或重启应用进程
  └── 验证恢复：执行一次 debug 模式测试
```

### 3.4 诊断报告存储

```
.trae/specs/datasource-workflow-implementation/reviews/
├── diagnostic_20260404_093000.md    # Debug 模式自动生成
├── diagnostic_20260404_101500.md    # 熔断触发时自动生成
├── diagnostic_20260404_143000.md    # 手动调用生成
└── ...
```

每份报告包含：
- 执行摘要（整体评分、错误统计）
- 错误详情表（按严重程度排序）
- 质量进展指标仪表盘
- 工作流步骤时序记录
- 改进建议（自动生成）

---

## 4. 复盘报告撰写模板

当系统出现异常或需要阶段性总结时，基于 DiagnosticReporter 输出进行人工补充。

### 4.1 报告结构模板

```markdown
# 【复盘报告】{数据源} - {药品名} - {日期}

## 一、基本信息

| 项目 | 内容 |
|------|------|
| 数据源 | {source_id} |
| 药品名称 | {drug_name} |
| 执行时间 | {timestamp} |
| 执行模式 | production / debug |
| 执行人 | {operator} |

## 二、执行概况

> 此处引用 DiagnosticReporter 自动生成的「执行摘要」部分

## 三、人工分析

### 3.1 根因分析

**问题描述**：{简要描述观察到的问题}

**根因判定**：
- [ ] 网络层面：{DNS/防火墙/代理问题}
- [ ] API层面：{端点变更/限流/认证失效}
- [ ] 数据层面：{目标数据不存在/格式变更}
- [ ] 代码层面：{解析逻辑缺陷/边界条件}
- [ ] 环境层面：{依赖缺失/配置错误}

**证据链**：
1. {证据1：日志片段或截图}
2. {证据2：API返回示例}
3. {证据3：与其他正常数据源的对比}

### 3.2 与历史表现对比

| 对比维度 | 本次 | 上次正常 | 变化 |
|---------|------|---------|------|
| 总耗时 | {X}s | {Y}s | {±Z}% |
| 数据量 | {N}条 | {M}条 | {±K}% |
| 错误数 | {E}个 | {0}个 | 新增 |
|成功率 | {R}% | 100% | ↓ |

## 四、改进措施

### 4.1 即时行动项

| # | 行动项 | 负责人 | 截止时间 | 状态 |
|---|--------|--------|---------|------|
| 1 | {具体行动} | {姓名} | {日期} | ⬜ 待办 |

### 4.2 长期优化建议

1. {建议1：基于本次问题的系统性改进}
2. {建议2：预防类似问题的机制}

## 五、后续验证计划

### 5.1 回归测试计划

- [ ] 修复后立即执行：`python main.py --mode debug --source "{source_id}" "{drug_name}"`
- [ ] 验证标准：所有7步状态为 ✓，总耗时 < {阈值}s
- [ ] 预计完成时间：{日期}

### 5.2 监控关注点

- 未来 {N} 天内持续观察该数据源的成功率
- 设置告警规则：连续失败 ≥ 1 次即通知

## 六、结论与签名

**结论**：{PASS / FAIL / CONDITIONAL_PASS}

**复盘人**：{name}  
**日期**：{date}

---
*附录：自动生成的原始诊断报告*
{在此粘贴 diagnostic_xxx.md 的完整内容}
```

### 4.2 填写要点

1. **根因分析要具体**：避免"网络问题"这种笼统描述，应写出具体是哪个环节
2. **证据要有据可查**：附上日志行号、API 响应片段、截图
3. **行动项要 SMART**：具体的(S)、可衡量(M)、可实现(A)、相关(R)、有时限(T)
4. **后续验证不能省略**：没有验证的修复等于没修

---

## 5. 生产环境巡检清单

### 5.1 每日巡检（5分钟）

- [ ] 检查日志最后 100 行是否有 ERROR 级别日志
  ```bash
  tail -n 100 logs/pharmaintel.log | grep -i "error"
  ```
- [ ] 确认最近一次查询是否成功完成
- [ ] 检查磁盘空间（cache/ 和 output/ 目录增长情况）
- [ ] 快速浏览 `.trae/specs/.../reviews/` 是否有新生成的诊断报告

### 5.2 每周巡检（15分钟）

- [ ] 统计本周各数据源成功率
  ```bash
  grep -c "status.*completed" logs/pharmaintel.log
  grep -c "status.*failed" logs/pharmaintel.log
  ```
- [ ] 检查熔断器状态（是否有长期 OPEN 的实例）
- [ ] 审阅本周生成的诊断报告，确认无未处理 P1 问题
- [ ] 验证 LLM 缓存命中率（避免不必要的 API 调用）

### 5.3 每月巡检（30分钟）

- [ ] 完整执行一轮 Debug 模式测试（每个数据源至少一次）
- [ ] 清理超过 30 天的 cache 和 output 文件
- [ ] 更新本手册中的「常见问题」部分（如有新发现的问题模式）
- [ ] 检查依赖库是否有安全更新
  ```bash  pip audit  # 或 pip list --outdated
  ```

### 5.4 故障响应 SOP

```
收到告警（熔断触发 / 查询失败率飙升）
  │
  ├─ 1. 确认影响范围
  │    └─ 单源故障 vs 全局故障？
  │
  ├─ 2. 快速诊断（5分钟内）
  │    ├─ 查看最新 ERROR 日志
  │    ├─ 检查诊断报告（reviews/ 目录）
  │    └─ 手动执行 Debug 模式复现
  │
  ├─ 3. 决策
  │    ├─ 可快速修复 → 修复 + 验证 + 恢复
  │    ├─ 需要调查 → 记录问题 + 通知相关人员
  │    └─ 外部依赖问题 → 联系上游 / 启用降级方案
  │
  └─ 4. 复盘（24小时内）
       └─ 撰写复盘报告（使用 §4 模板）
```

---

## 附录

### A. 关键文件路径速查

| 用途 | 路径 |
|------|------|
| 应用日志 | `logs/pharmaintel.log` |
| 错误日志 | `logs/pharmaintel_error.log` |
| 诊断报告 | `.trae/specs/datasource-workflow-implementation/reviews/` |
| 查询输出 | `outputs/{SOURCE_ID}/` |
| 数据缓存 | `cache/{drug_name}/` |
| SQLite 数据库 | `data/pharmaintel.db` |
| 任务队列 | `data/tasks.db` |

### B. 有用的调试命令

```bash
# 查看最近的错误日志
Get-Content logs/pharmaintel_error.log -Tail 50

# 搜索特定数据源的日志
Select-String -Path logs/pharmaintel.log -Pattern "05_EMA" | Select-Object -Last 30

# 统计今日查询次数
(Get-Content logs/pharmaintel.log | Select-String "查询任务完成").Count

# 检查端口占用
netstat -ano | findstr :8000

# 查看进程内存占用
tasklist | findstr python
```

### C. 联系与升级

| 场景 | 联系方式 |
|------|---------|
| 一般技术问题 | 查看 [WORKFLOW_ENGINE_GUIDE.md](./WORKFLOW_ENGINE_GUIDE.md) |
| Bug 报告 | 提交 Issue 到项目仓库 |
| 紧急故障 | 参考 §5.4 故障响应 SOP |
| 功能需求 | 在项目文档目录提交规格说明 |

---

*本文档由 Task 13 自动生成 · 最后更新: 2026-04-04*
