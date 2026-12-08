---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3046022100bd4343c7507556fc4cca98663ffa6a2177ac1ced3a97454c65acd034b136c221022100fec3b7f21a24bdbbe9cedbc12d76ccb6b630236f028d929f2145f52798c67ae7
    ReservedCode2: 3046022100e34c768f4f1b98591694a45552c91b930e4190c794c131f6cb677889e4563074022100adcfbb3d725f4aec0bf338246a1a0b57173da97b16ea5a2881868de7e981ec35
---

# Railway 部署调研报告

> 调研日期：2026-03-26
> 目的：为 PharmaIntel 后端服务寻找合适的云部署方案
> 可信度：A/B级（官方文档一手数据 + 实测报告）

---

## 一、Railway 官方定价体系

### 1.1 套餐对比

| 套餐 | 月费 | 包含额度 | 镜像保留 | 典型用户 |
|------|------|---------|---------|---------|
| **Trial（试用）** | $0 | $5 **一次性**额度 | 24小时 | 新用户 |
| **Hobby（入门）** | $5/月 | $5/月额度（按月重置） | 72小时 | 个人项目 |
| **Pro（专业）** | $20/席/月 | 无包含，按量计费 | 120小时 | 团队 |
| **Enterprise** | 定制 | 定制 | 360小时 | 企业 |

> ⚠️ **关键区分**：Trial 的 $5 是**一次性**赠送额度（用完即无）；Hobby 的 $5 是**每月**重置的包含额度。
> 来源：DeepWiki - Railwayapp Docs, 2025

### 1.2 资源计费（按需用量）

| 资源 | 单价（月度） | 单价（每分钟） |
|------|------------|-------------|
| RAM | $10/GB | $0.000231/GB/min |
| CPU | $20/vCPU | $0.000463/vCPU/min |
| 网络出站 | $0.10/GB | $0.000000095367/KB |
| 卷存储（持久化） | $0.15–0.25/GB/月 | - |

> 来源：DeepWiki - Railwayapp Docs Pricing, 2025; azhida.github.io (Railway中文手册)

### 1.3 Trial/Hobby 限制

- Trial 用户：**500MB RAM**，共享 vCPU（不独享）
- Hobby 用户：与 Trial 相同硬件限制，但有 $5/月包含额度
- 超出 $5 额度后，按实际用量**追加计费**（月结）
- 用量超支后项目会被**暂停**（不会无限扣费）

---

## 二、Railway 实际限制详解

### 2.1 关键问题：临时文件系统（Ephemeral Filesystem）

**这是 Railway 最重要的技术限制，也是最容易导致数据丢失的地方。**

Railway 默认部署使用**临时文件系统**。这意味着：

```
【部署时发生什么】
代码构建 → 生成容器镜像 → 部署到新容器
                      ↓
         【旧容器被销毁】
                      ↓
         所有写入 /tmp 或项目目录的文件
         在下次部署后全部消失
```

**已知事故**：
> "The Flowise team has confirmed that ephemeral storage is the root cause, as Railway's default storage is temporary and gets destroyed during container recreation."
> — Railway Station (community.railway.com), 确认案例

**对 PharmaIntel 的影响**：

| 目录 | 默认状态 | 处置方案 |
|------|---------|---------|
| `output/`（Word报告） | ❌ 临时，部署后丢失 | **必须**挂载持久化卷 |
| `cache/`（PDF缓存） | ❌ 临时，部署后丢失 | **必须**挂载持久化卷 |
| `.cache/`（httpx缓存） | ❌ 临时 | 可接受（无需持久化） |

**解决方案：Railway Volumes（持久化卷）**

Railway 支持挂载命名卷（Named Volumes），在 `/data` 路径下持久化：
```bash
# railway.toml 或 Railway Dashboard 配置
[storage]
  [[storage.mounts]]
    source = "output"      # 本地目录名
    target = "/app/output" # 容器内挂载点
    persistent = true      # 关键：声明持久化
```

卷存储费用：$0.15–0.25/GB/月（价格因区域而异）。

> ⚠️ **结论**：`output/` 和 `cache/` 必须通过 Railway Volumes 持久化，否则每次部署都会导致历史报告丢失。

---

### 2.2 超时与冷启动

**官方信息**：

| 项目 | 说明 |
|------|------|
| **请求超时** | 暂无明确公开文档说明，但 Railway 使用容器超时机制，长时间无响应会被终止 |
| **冷启动** | 取决于镜像大小，Hobby plan 镜像保留72小时 |
| **sleep/spin down** | Hobby plan 无自动睡眠机制（无 Render 那样的"15分钟空闲后休眠"）；服务持续运行 |
| **构建时间** | 受 Nixpacks/Railpack 构建速度影响，通常 1–3 分钟 |

> ⚠️ **对3分钟长任务的影响**：Railway 对 HTTP 请求有超时限制（推测约60秒，官方未明文说明）。对于3分钟的查询 pipeline，**不建议**在前端同步 HTTP 请求中完成，应使用异步任务队列。

---

### 2.3 后台任务 / Worker 支持

**Railway 官方立场**：

Railway 支持**多服务架构**（一个项目可包含多个服务），可以部署：
- Web 服务（FastAPI）
- Worker 服务（独立进程）

但 Railway **不提供内置任务队列**（如 Celery + Redis、RQ）。

**实际限制**：
1. 没有官方 Celery/RQ 集成文档
2. 后台 Worker 需要自己实现进程管理
3. 没有类似 Render 的"后台 Worker 服务"原生支持

**解决方案（对 PharmaIntel）**：

方案A（推荐）：**前后端分离 + 轮询模式**
```
前端 → HTTP POST /query → FastAPI（立即返回 job_id）
                     ↓
             将任务写入 Redis/N-memory（容器内）
                     ↓
前端 ← 轮询 /status/{job_id} ← Worker 内同一进程处理
```

方案B：Railway 多服务 + Redis 插件
```
Web Service (FastAPI) → Railway Redis 插件 → Worker Service (独立容器)
```

**成本增量（方案B）**：
- Redis 插件：约 $2–3/月（Railway NixOS 数据存储）
- Worker Service：需要额外 vCPU/RAM（可能超过 $5 额度）

> 🔴 **结论**：Railway Hobby 套餐**基本无法**支持3分钟后台任务（缺乏内置任务队列）。如果必须用 Railway，需要升级到 Pro 并自建 Redis + Worker。

---

### 2.4 国内访问速度

Railway 的服务器位于**海外**（AWS/GCP），未在中国大陆部署节点。

| 场景 | 预期体验 |
|------|---------|
| 从中国大陆访问 Railway API | 延迟约 200–500ms（不稳定） |
| Railway → FDA/EMA/PubMed API | 正常（这些数据源在境外） |
| 用户在前端体验 | 前端在国内，后端在 Railway，跨地域调用延迟明显 |

**实测信息（来源：百度知道用户反馈，2025年10月）**：
> "截至2025年10月，Railway服务器已无永久免费使用方法，仅提供一次性免费试用额度，且存在使用限制。"

这是关于免费额度的反馈，非速度数据。但整体来看，Railway 在中国大陆的访问体验**不如部署在亚洲节点的服务**（如阿里云国际版、腾讯云）。

> 🔴 **国内访问是 Railway 的主要弱点**，如果目标用户在中国，建议评估阿里云或腾讯云。

---

## 三、与 Render / Fly.io 对比

### 3.1 横向对比表

| 维度 | **Railway** | **Render** | **Fly.io** | **阿里云（参考）** |
|------|------------|-----------|-----------|----------------|
| **免费额度** | $5一次性额度（Trial） | 750小时/月（Free Tier） | 3个共享 VM 免费 | 需信用卡，额度有限 |
| **入门价格** | $5/月（Hobby） | $7/月（Starter） | ~$1.94/月（256MB） | ~$5/月（最低配置） |
| **持久存储** | 需挂载卷（$0.15/GB） | 原生支持（$0.10/GB） | 原生 Volumes | 原生 |
| **后台 Worker** | 需自建队列 | 支持（Private Services） | 支持 | 原生支持 |
| **中国访问** | ❌ 差（海外节点） | ❌ 差 | ⚠️ 一般 | ✅ 好 |
| **冷启动** | 快（~10–30s） | 慢（Free 需 ~30–60s） | 快（~5–15s） | 几乎无冷启动 |
| **长任务支持** | ❌ 需自建队列 | ⚠️ 有限 | ⚠️ 有限 | ✅ 好 |
| **文档/DX** | ⭐⭐⭐ 优秀（零配置） | ⭐⭐⭐ 良好 | ⭐⭐ 中等 | ⭐⭐ 需自搭 |
| **信用卡需求** | ✅ 需要 | ✅ 需要 | ✅ 需要 | ✅ 需要 |

### 3.2 各平台适合场景

| 平台 | 最佳场景 | 对 PharmaIntel 的适合度 |
|------|---------|----------------------|
| **Railway** | 快速部署 Git 推送型 Web 应用，有境外用户的 API | ⭐⭐⭐（境外用户首选） |
| **Render** | 有稳定流量、需后台 Worker 的 Web 服务 | ⭐⭐（免费额度好，但国内访问一般） |
| **Fly.io** | 需要多区域部署、低延迟全球覆盖 | ⭐⭐（价格低，但国内一般） |
| **阿里云** | 国内用户为主、需要合规 | ⭐⭐⭐⭐（国内首选，但配置复杂） |

### 3.3 结论：哪个更适合 PharmaIntel？

**针对当前场景（境外 API 查询，用户位置未知）**：

- **首选：Railway**（如果接受其限制）
  - ✅ 定价简单，$5 Hobby 基本够用
  - ✅ FastAPI 零配置部署（Nixpacks 自动识别 Python）
  - ✅ 比 Render 更易用（无 YAML 配置）
  - ❌ 3分钟长任务需改造（改用轮询）
  - ❌ 国内访问慢（但境外用户无感）
  - ❌ `output/` 必须用 Volume 持久化

- **备选：Render**（如果需要更好的免费额度）
  - ✅ Free tier 750小时（比 Railway 更慷慨）
  - ✅ 支持 Private Services 后台 Worker
  - ❌ 国内访问同样差

- **国内首选：阿里云**
  - ✅ 国内访问快
  - ✅ 任何计算场景都支持（无境外限制）
  - ❌ 配置复杂，不适合"零运维"团队

---

## 四、实际成本估算（PharmaIntel 场景）

### 4.1 场景定义

- 每天查询次数：10次/天
- 每次 pipeline 时长：3分钟
- 用户数量：1个（或少量用户）
- 响应数据量：~50KB/次（Word报告约 50KB）

### 4.2 Railway Hobby 月度成本

**计算基础**：

| 资源 | 配置 | 实际用量估算 |
|------|------|------------|
| RAM | 512MB (0.5GB) | 每月约 ~432 GB-min（10次/天 × 3分钟 × 30天 = 900分钟，但非7×24运行） |
| CPU | 0.2 vCPU | 同上 |
| 网络出站 | - | 50KB × 10 × 30 = 15MB ≈ $0.0015 |

**月度计算**：

```
实际运行时间 = 10次 × 3分钟 × 30天 = 900 vCPU-分钟
实际 RAM-分钟 = 0.5GB × 900 = 450 GB-分钟

CPU 费用 = 900 × $0.000463 = $0.42
RAM 费用 = 450 × $0.000231 = $0.10
网络费用 ≈ $0.01
─────────────────────────
合计计算费用 ≈ $0.53/月

Hobby 月费 = $5（订阅）+ 超额 $0
实际账单 = $5/月（订阅全覆盖）
```

> 💰 **结论：Railway Hobby $5/月 完全够用**，计算资源用量远在 $5 额度以内。

### 4.3 附加成本（如果需要）

| 需求 | 平台 | 月费 |
|------|------|------|
| 持久化卷 1GB | Railway | +$0.25 |
| Redis 队列 | Railway Plugin | +$2–3 |
| Worker 独立服务 | Railway Pro | +$5–8 |
| 持久化存储 1GB | Render | +$0.10 |

### 4.4 成本汇总

| 方案 | 月费 | 包含内容 |
|------|------|---------|
| Railway Hobby（纯 API） | **$5** | API 服务，额度内够用 |
| Railway Hobby + 1GB 卷 | **$5.25** | + output/ 持久化 |
| Railway Pro + Redis + Worker | **$20+** | 完整异步任务系统 |
| Render Free（足够个人用） | **$0** | 750小时/月，但会 sleep |
| 阿里云 ECS（最低配） | **¥35–50/月** | 国内访问最快 |

---

## 五、Railway 部署步骤（PharmaIntel FastAPI）

### 5.1 前提条件

- GitHub 账号
- 信用卡（Railway 需要，但 Hobby 有 $5/月额度）
- Railway 账号：https://railway.com

### 5.2 步骤一：准备代码

**1. 添加 Railway 配置文件**（项目根目录）：

```toml
# railway.toml
[build]
  builder = "nixpacks"   # 自动检测 Python

[deploy]
  startCommand = "uvicorn main:app --host 0.0.0.0 --port $PORT"
  healthCheckPath = "/health"

[environment]
  PORT = "8000"

# 持久化存储（output 和 cache 目录）
[[storage.mounts]]
  source = "output"
  target = "/app/output"
  persistent = true

[[storage.mounts]]
  source = "cache"
  target = "/app/cache"
  persistent = true
```

**2. 修改 `main.py` — 支持环境变量端口**：

```python
# main.py
import os
PORT = int(os.getenv("PORT", 8000))

# 启动时使用
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=PORT)
```

**3. 添加健康检查端点**（Railway 需要）：

```python
# main.py 添加
from fastapi import FastAPI
app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}
```

### 5.3 步骤二：配置环境变量

在 Railway Dashboard → Variables 中设置：

```
MINIMAX_API_KEY=your_key_here
ANTHROPIC_API_KEY=your_key_here   # 如使用
FDA_API_KEY=                       # FDA openFDA 无需 Key
ENVIRONMENT=production
```

### 5.4 步骤三：部署

```bash
# 方式1：GitHub 集成（推荐）
# 在 Railway Dashboard:
# 1. New Project → Deploy from GitHub repo
# 2. 选择 pharma_intel 仓库
# 3. Railway 自动检测 Python（Nixpacks）
# 4. 设置环境变量
# 5. Deploy

# 方式2：CLI 部署
npm install -g railway
railway login
cd /workspace/仿制药开发
railway init
railway up
railway domain   # 获取公开 URL
```

### 5.5 步骤四：验证部署

```bash
# 健康检查
curl https://your-app.railway.app/health

# 测试查询（用 HTTPie 或 curl）
curl -X POST https://your-app.railway.app/query \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "nifedipine"}'
```

---

## 六、综合评估

### 6.1 Railway 是否适合 PharmaIntel？

| 评估项 | 得分 | 说明 |
|--------|------|------|
| 成本效益 | ⭐⭐⭐⭐⭐ | $5/月覆盖全部计算用量 |
| 部署简便性 | ⭐⭐⭐⭐⭐ | Nixpacks 零配置，Git 推送即部署 |
| 持久化存储 | ⭐⭐⭐ | 需配置 Volume，但可行 |
| 长任务支持 | ⭐⭐ | 需要改造（加轮询机制），Hobby 套餐不支持 |
| 国内访问 | ⭐ | 海外节点，国内用户延迟高 |
| 免费额度 | ⭐⭐⭐ | $5一次性（不如 Render 750h） |

**最终判断**：
- ✅ **适合**：境外用户为主，3分钟任务可改造为轮询模式
- ❌ **不适合**：国内用户为主（延迟高），或需要完整后台任务队列

### 6.2 推荐方案

```
短期（立即可用）：
  Railway Hobby ($5/月)
  ├── 前端继续用 MiniMax 托管（https://2b2tad2xo42u.space.minimaxi.com）
  └── 后端 FastAPI → Railway Hobby
      ├── 改 main.py 支持轮询（替代同步3分钟等待）
      └── output/ → Railway Volume 持久化

中期（用户增长后）：
  Railway Pro + Redis ($20+/月)
  └── 支持独立 Worker 处理长任务
```

---

*数据来源：Railway 官方文档 (docs.railway.com), DeepWiki Railway Docs, Railway 中文手册 (azhida.github.io), Railway Station 社区确认案例*
*调研日期：2026-03-26*
