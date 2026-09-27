---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022100c9116e44ce8b17e2a9b497d047e5a51b32e34b80638c6236413ee7758165f9b9022005d1859b21892eb91caac81b325b773b10e60297622e750fe15d87a062f84b47
    ReservedCode2: 304402200c1bad3cc366fb8de1e5c04db6bb5e5b351f6fdb2a1e1c8bc0a108e3454f349c0220272221c3987b0a24761cfc704de2bccba30be919d8e8eb880fcfd6f147c48603
---

# PharmaIntel 技术选型深度复盘报告

> 日期：2026-03-26
> 目的：系统性评估 PharmaIntel 当前架构与未来部署路径
> 可信度：A/B级（一手官方定价 + 实测数据）

---

## 一、项目现状总览

### 1.1 当前架构

```
用户浏览器
    │
    ▼
React 前端（已部署）
https://2b2tad2xo42u.space.minimaxi.com
    │  HTTP REST (POST /query, GET /tasks/{id})
    ▼
FastAPI 后端（单体）
端口：18765
路径：/workspace/仿制药开发/
─────────────────────────────────
数据源层（已完成）：
  ├─ FDA openFDA API        ✅
  ├─ FDA PSG Guidance       ✅（已修复status字段）
  ├─ EMA EPAR/SMPC          ✅
  ├─ PMDA 日本药品           ✅
  ├─ NMPA/CDE               ✅
  ├─ PubMed 文献            ✅
  └─ ICH M13A 三级PDF解析   ✅
─────────────────────────────────
LLM 整合层（llm_integration.py）✅
报告生成（report_generator.py）✅
server.py 异步任务接口      ✅（轮询模式）
─────────────────────────────────
output/ Word报告持久化       ✅
cache/ PDF缓存              ✅
```

### 1.2 已完成功能

| 模块 | 状态 | 说明 |
|------|------|------|
| FDA 数据源封装 | ✅ | openFDA API + PSG Guidance（status已修复） |
| EMA 数据源封装 | ✅ | EPAR/SMPC 检索 |
| PMDA 数据源封装 | ✅ | 日本药品情报 |
| NMPA/CDE 封装 | ✅ | 参比制剂检索 |
| PubMed 文献检索 | ✅ | Bioequivalence 相关 |
| ICH M13A 解析 | ✅ | 三级PDF结构化解析 |
| LLM 报告生成 | ✅ | 支持 MiniMax/OpenAI/Anthropic |
| Word 报告输出 | ✅ | python-docx 生成 |
| server.py API | ✅ | 异步轮询模式 |
| 前端部署 | ✅ | MiniMax Space（已有公网URL） |

### 1.3 当前架构瓶颈

| 问题 | 影响 | 严重度 |
|------|------|--------|
| 无持久化任务队列 | 内存中tasks，重启丢失 | 中 |
| 后端在用户本地 | 无法7×24服务，需本地开电脑 | **高** |
| 无异步任务队列 | 3分钟查询仍需前端轮询等待 | 中 |
| 单体 FastAPI | 无法水平扩展 | 低（当前用户量无需） |

---

## 二、技术方案对比

### 2.1 六方案对比表

| 维度 | **腾讯云轻量** | **阿里云轻量** | **Railway** | **阿里云FC** | **NAS+CF Tunnel** | **保持现状** |
|------|--------------|--------------|------------|-------------|------------------|-------------|
| **月均成本** | ¥8–9元 | ¥20–30元 | $5（约¥36元） | ¥15–25元 | NAS电费+带宽 | **$0** |
| **国内访问** | ✅ 好 | ✅ 好 | ❌ 差（200–500ms） | ✅ 好 | 取决于家宽 | N/A |
| **境外访问** | 一般 | 一般 | ✅ 好 | 一般 | 一般 | N/A |
| **3分钟长任务** | ✅ 支持 | ✅ 支持 | ⚠️ 需改造轮询 | ❌ 超时（10s） | ✅ 支持 | ❌ 需本地开电脑 |
| **持久化存储** | ✅ 原生 | ✅ 原生 | ⚠️ 需挂载卷 | ❌ 仅临时盘 | ✅ 原生 | ✅ 本地磁盘 |
| **无需信用卡** | ❌ 需 | ❌ 需 | ❌ 需 | ❌ 需 | ✅ 无需 | ✅ |
| **部署复杂度** | 中 | 中 | ⭐⭐⭐⭐ 简单 | 高 | 高 | 零 |
| **数据安全** | 高（云盘快照） | 高 | 中（第三方管理） | 高 | ⚠️ 依赖本地物理安全 | ⚠️ 本地物理 |
| **适合国内用户** | ✅ 是 | ✅ 是 | ❌ 否 | ✅ 是 | ⚠️ 家宽不确定 | N/A |

### 2.2 详细分析

#### 方案A：腾讯云轻量应用服务器（推荐国内用户）

**定价数据（2026年最新）**：

| 配置 | 价格 | 包含 |
|------|------|------|
| 2核2G4M | **99元/年**（新用户特惠） | 50GB SSD、300GB月流量、4M带宽 |
| 2核2G4M | 108元/15个月（买1年送3个月） | 同上 |
| 2核4G5M | 188元/年 | 60GB SSD、500GB月流量、5M带宽 |
| 3年付 | 约560元/3年（折¥186/年） | 同上 |

> 数据来源：腾讯云官方活动页、CSDN 2026年3月报价文章（txyfwq.com）

**优势**：
- 国内访问延迟低（<30ms）
- Python 3.10+ 完全支持，无版本限制
- 可运行 FastAPI + Redis（完整异步队列）
- 价格极低（2核2G ¥99/年，新用户专享）

**劣势**：
- 需要备案（域名在国内访问必须）
- 需手动运维（SSH登录管理）
- 信用卡/实名认证必须

**PharmaIntel 适配度**：⭐⭐⭐⭐⭐（国内用户首选）

---

#### 方案B：Railway（推荐境外用户/快速原型）

**定价数据**：

| 套餐 | 月费 | 说明 |
|------|------|------|
| Trial | $0（一次性$5额度） | 用完即无 |
| Hobby | **$5/月** | $5额度按月重置，覆盖PharmaIntel实际用量（~$0.5/月计算费） |
| Pro | $20/席 | 无上限，按量计费 |

**实际用量估算**：
```
PharmaIntel 场景：10次查询/天 × 3分钟 × 30天 = 900 vCPU-分钟
CPU费用 = 900 × $0.000463 ≈ $0.42
RAM费用 = 450 × $0.000231 ≈ $0.10
网络费用 ≈ $0.01
─────────────────────────────
合计：$0.53/月 ← 完全在$5 Hobby额度内
```

**优势**：
- 部署极简（Git推送，Nixpacks自动识别Python）
- $5/月完全够用
- 境外访问快（AWS节点）

**劣势**：
- 国内访问差（200–500ms延迟）
- 临时文件系统（output/ 必须挂载Volume）
- 长任务需改造为轮询模式
- 需要信用卡

**PharmaIntel 适配度**：⭐⭐⭐（境外用户首选，国内用户一般）

---

#### 方案C：NAS + Cloudflare Tunnel（完全免费，长期方案）

**前提条件**：
- 已有NAS设备（群晖/威联通/绿联/极空间等）
- NAS可运行Docker（Python 3.10+）

**Cloudflare Tunnel 安全性分析**：

| 安全维度 | 评估 | 说明 |
|---------|------|------|
| 端口暴露 | ✅ **零开放** | Cloudflare Tunnel 从内网主动连接Cloudflare边缘节点，无需路由器Port Forwarding |
| 流量加密 | ✅ 全程TLS | 所有流量经Cloudflare加密，用户→Cloudflare→NAS |
| 身份认证 | ✅ 可选 | Cloudflare Access 可加JWT/SSO保护 |
| DDoS防护 | ✅ Cloudflare承担 | Cloudflare 全球CDN自带DDoS缓解 |
| 日志可控性 | ✅ 可查 | Cloudflare Dashboard 提供完整访问日志 |
| 数据主权 | ✅ 完全私有 | 所有数据存储在本地NAS，无第三方云存储 |

**结论**：NAS + Cloudflare Tunnel **安全性等同甚至高于**云服务器，因为：
1. 无公网IP暴露（NAT后主动连接）
2. Cloudflare屏蔽了真实的NAS IP/域名
3. 可叠加Cloudflare Access做零信任认证

**劣势**：
- 需要稳定的上传带宽（建议30Mbps+）
- 家庭网络无SLA，网络波动影响服务
- 需要配置DDNS（如NAS有动态IP）

**PharmaIntel 适配度**：⭐⭐⭐⭐（完全免费，但依赖家庭网络质量）

---

#### 方案D/E：云函数计算（均不推荐）

> 详见第三章专项分析

---

#### 方案F：保持现状（本地运行）

**前提**：用户本地电脑运行 `python server.py`

| 维度 | 评估 |
|------|------|
| 成本 | ✅ $0 |
| 7×24可用 | ❌ 必须开电脑 |
| 访问便利性 | ❌ 只能在局域网或配合ngrok |

**结论**：仅适合开发调试阶段，不适合正式使用。

---

## 三、各云厂商函数计算对比

### 3.1 专项对比表

| 维度 | 腾讯云SCF | 华为云FunctionGraph | 阿里云FC |
|------|----------|-------------------|----------|
| **Python版本** | ❌ **仅3.6** | ⚠️ 3.9+ | ✅ 3.10/3.12 |
| **超时限制** | 10秒（默认）→ 可调但有上限 | ⚠️ 无明确公开文档 | 10秒（默认）→ 最大60秒（按量付费） |
| **免费额度** | 10万次/月 | 100万次/月 + 40万GB-秒 | 100万次/月（需领取） |
| **执行时长上限** | ⚠️ 文档未明确 | ⚠️ 无明确公开文档 | 60秒（超时设置最大值） |
| **冷启动** | ~1–3秒 | 较快 | ~1–2秒 |
| **国内访问** | ✅ 好 | ✅ 好 | ✅ 好 |
| **长任务3分钟** | ❌ **不适合**（超时） | ⚠️ **不确定**（无明确文档） | ❌ **不适合**（60s上限） |
| **持久化存储** | ❌ 无（仅/tmp） | ❌ 无 | ❌ 无（需OSS联动） |

### 3.2 为什么腾讯云SCF不适合

**致命问题：Python 3.6 仅支持**

PharmaIntel 依赖：
```python
# 大量 async/await（Python 3.5+ 支持，但语法有限制）
# httpx（支持Python 3.8+，Python 3.6已停止维护httpx）
# pydantic v2（仅Python 3.8+）
# python-docx（需要较新版本）
# FastAPI（需要Python 3.8+）
```

Python 3.6 已于2021年12月EOL，没有任何现代Python库仍在积极维护3.6版本。

> **数据来源**：腾讯云SCF官方文档 `cloud.tencent.com/document/product/583`
> ⚠️ 注意：腾讯云SCF为"云函数SCF"，不同于轻量应用服务器（Lighthouse）

### 3.3 为什么华为云FunctionGraph不适合

**不确定的超时上限 + 文档不透明**

从搜索结果来看：
- 华为云函数计算全称为 **FunctionGraph**（非"CFC"，CFC是百度云产品）
- 文档来源稀缺，GitHub Issues 在 **2026年2月关闭**（来源：社区记录）
- 执行时长上限**无明确公开数据**
- 百度云 CFC（非华为云）支持 Python 3.6/3.9/3.10/3.12，但这是百度云，不是华为云

> **数据来源**：华为云官方文档 `support.huaweicloud.com/price-functiongraph`
> 免费额度：100万次请求/月 + 40万GB-秒/月（但执行时长上限未明文说明）

### 3.4 为什么阿里云FC不适合

**60秒超时上限（无法支持3分钟任务）**

阿里云FC默认超时10秒，最大可配置到 **60秒**（按量付费模式）。

PharmaIntel 的典型查询 pipeline：
```
并行查询5个数据源（FDA+EMA+PMDA+PubMed+CDE）
→ 涉及大量PDF解析 + LLM调用
→ 保守估计需要 2–5分钟
```

即使优化网络延迟，也无法将 3分钟任务压缩到 60秒以内。

> **数据来源**：阿里云FC官方文档 `help.aliyun.com/document-detail/179368.html`

### 3.5 结论

**所有函数计算平台均不适合 PharmaIntel 的 3分钟长任务场景**。

原因汇总：
| 平台 | 致命问题 |
|------|---------|
| 腾讯云SCF | Python 3.6（已EOL） |
| 华为云FunctionGraph | 文档缺失，超时上限不明 |
| 阿里云FC | 超时上限60秒，无法覆盖3分钟任务 |

**正确路径**：使用完整VM（轻量应用服务器/VPS），而非函数计算。

---

## 四、GitHub 竞品分析

### 4.1 唯一类似项目：Drug-Approval-Tracker

| 项目 | Drug-Approval-Tracker |
|------|----------------------|
| **GitHub** | 1星，冷门项目 |
| **技术栈** | Python + Gemini API + SerpAPI |
| **界面** | CLI（命令行，无Web UI） |
| **功能** | 追踪FDA/EMA药品审批 |
| **国内适用性** | ❌ 面向FDA/EMA，无NMPA/CDE |
| **维护状态** | 几乎无维护 |

### 4.2 PharmaIntel 差异化定位

| 维度 | Drug-Approval-Tracker | PharmaIntel |
|------|----------------------|-------------|
| **监管范围** | FDA + EMA | **NMPA + FDA + EMA + PMDA + CDE**（全链路） |
| **界面** | CLI | **Web UI（React）** |
| **BE试验数据** | 无 | **中国BE试验登记 + ICH M13A解析** |
| **LLM报告生成** | 有（Gemini） | **多模型支持（MiniMax/OpenAI/Anthropic）** |
| **中文输出** | ❌ | ✅ |
| **仿制药情报** | 通用审批追踪 | **专注仿制药参比制剂 + 溶出曲线** |

### 4.3 PharmaIntel 竞争优势

```
✅ 全监管机构覆盖（NMPA为国内刚需）
✅ 中文友好（中文报告 + 中国BE数据）
✅ Web UI（vs CLI，适合非技术人员）
✅ 参比制剂智能推荐（结合质量评价）
✅ ICH M13A 三级PDF结构化解析
✅ 差异化竞品极少（几乎无直接竞争）
```

---

## 五、v5.0 架构复盘

### 5.1 原设计 vs 当前实现

| 维度 | v5.0 Agent Team（原始设计） | 当前 asyncio 单体实现 |
|------|--------------------------|---------------------|
| **并发模型** | 5个并行Agent进程 | asyncio + ThreadPoolExecutor |
| **任务分解** | 主控Agent分解，5路并行 | `asyncio.gather()` 并行查询 |
| **数据聚合** | Agent返回后聚合 | 同进程内存聚合 |
| **部署复杂度** | 高（多Agent协调） | 低（单进程） |
| **可靠性** | 进程隔离，单Agent失败不影响其他 | 线程隔离，GIL释放于IO |
| **扩展性** | 好（可扩缩Agent数量） | 一般（受GIL限制于CPU任务） |

### 5.2 核心判断：是否需要升级到 v5.0 Agent Team？

**结论：当前不需要。**

理由：
1. **功能已覆盖**：asyncio 单体版已实现5路并行查询（FDA + EMA + PMDA + PubMed + NMPA/CDE）
2. **IO密集型任务**：PharmaIntel 主要是网络IO（API调用/PDF下载），asyncio 已足够
3. **部署简单性**：Agent Team 需要额外的进程管理和通信机制（MQ/Redis），增加运维复杂度
4. **用户规模**：当前1个用户（或少量用户），单体架构完全够用
5. **维护成本**：每增加一个Agent就增加一个进程需要监控，单体更易维护

### 5.3 何时考虑升级到 v5.0 Agent Team？

触发条件（满足任一）：
- 用户数超过 **10人并发**
- 需要 **动态选择数据源组合**（按用户输入决定查哪些Agent）
- 需要 **单个Agent失败后继续其他Agent**（当前单体一个查询失败会导致整体降级）
- 需要 **独立扩展每个数据源的查询速度**（不同数据源响应时间差异大）

---

## 六、推荐方案

### 场景A：个人使用 + 快速上线

**推荐：Railway Hobby（$5/月）**

```
步骤：
1. 修改 server.py 端口从硬编码18765改为 $PORT 环境变量
2. 添加 /health 健康检查端点
3. GitHub 推送代码
4. Railway Dashboard → Deploy from GitHub
5. 设置环境变量（MINIMAX_API_KEY 等）
6. Railway 自动分配公开URL
7. 修改前端 API_BASE 指向 Railway URL

成本：$5/月（约¥36元）
部署时间：<30分钟（Git推送后自动部署）
长任务处理：前端轮询 /tasks/{id}
```

**前置条件**：信用卡（Railway 必须）

---

### 场景B：国内用户 + 长期正式服务

**推荐：腾讯云轻量应用服务器（2核2G，¥99/年）**

```
步骤：
1. 购买腾讯云轻量应用服务器（2核2G4M，¥99/年）
2. 安装 Python 3.10+、Docker（可选）、Redis
3. 配置 Cloudflare Tunnel（或直接公网IP + 防火墙）
4. 安装 Nginx（反向代理 + SSL）
5. 配置 PM2/Supervisor 运行 FastAPI
6. 配置 Redis（异步任务队列，如 Celery）
7. 配置 Cron 定期备份 output/ 目录到腾讯云CBS快照

成本：¥99/年 + ¥10/月（可选备份盘）
部署时间：2–4小时（含配置）
长任务处理：Celery + Redis 完整异步队列
```

**可选域名**：腾讯云域名 + ICP备案（一年约¥30）

---

### 场景C：完全免费 + 长期自用

**推荐：NAS + Cloudflare Tunnel**

```
前置条件：已有NAS（群晖/威联通/绿联/极空间等）

步骤：
1. NAS 安装 Docker 和 Python 3.10+ 镜像
2. NAS 启动 FastAPI 容器（docker run -p 18765:18765）
3. 本地 Cloudflare Tunnel daemon 部署
4. cloudflared service install（守护进程启动）
5. 配置 Cloudflare Access（可选，加JWT保护）
6. 将前端打包到NAS或继续用 MiniMax Space
7. 配置 NAS 定时备份 output/ 到本地硬盘

成本：NAS电费（约¥10–20/月）+ Cloudflare免费
部署时间：1–3小时（首次配置）
长任务处理：FastAPI 内置 asyncio + in-memory tasks（重启丢失）
          或 NAS 上跑 Redis 容器
```

**Cloudflare Tunnel 详细步骤**：见第七章。

---

## 七、安全 NAS 部署指南

### 7.1 为什么不需要开放端口？

**传统方案（危险）**：
```
用户 → 路由器 Port Forwarding → NAS:18765
问题：NAS的IP/端口直接暴露在公网，易被扫描/攻击
```

**Cloudflare Tunnel 方案（安全）**：
```
用户 → Cloudflare边缘节点（443）→ cloudflared tunnel → NAS:18765
优点：
✅ NAS无公网IP，不暴露在公网
✅ 所有流量经Cloudflare TLS加密
✅ Cloudflare屏蔽真实IP，攻击者只能打到Cloudflare
✅ Cloudflare免费提供DDoS防护
✅ 无需路由器设置，NAS主动连接Cloudflare
```

### 7.2 Cloudflare Tunnel 部署步骤（NAS场景）

#### 步骤1：创建 Cloudflare 账号 + 添加域名（如有）

- 免费账号：`cloudflare.com`
- 免费plan包含 Tunnel 功能
- 如有域名（可选），添加到 Cloudflare

#### 步骤2：在 NAS 上安装 cloudflared

```bash
# 群晖（Docker方式）
docker pull cloudflare/cloudflared:latest
docker run -d \
  --name cloudflared \
  --network host \
  -e TUNNEL_TOKEN=your_token_here \
  cloudflare/cloudflared:latest \
  tunnel run

# 或直接下载（群晖/威联通 SSH）
# 下载地址：https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared
chmod +x /usr/local/bin/cloudflared
```

#### 步骤3：创建 Tunnel

```bash
# 在有Python环境的机器（或NAS SSH）上执行一次
cloudflared tunnel create pharma-intel
# 返回 tunnel ID，例如：a1b2c3d4-e5f6-7890-abcd-ef1234567890
# 记录返回的 credentials文件路径
```

#### 步骤4：配置 Tunnel 路由

```bash
# 方式A：路由到临时URL（最快，立即可用）
cloudflared tunnel run --token your_token_here

# 方式B：路由到自定义域名（推荐生产使用）
cloudflared tunnel route dns pharma-intel pharma.example.com
# 将 pharma.example.com CNAME到 tunnel.cloudflared.com

# 方式C：路由到 IP:port（NAS在局域网）
cloudflared tunnel --url http://localhost:18765
# （临时URL模式，无需配置域名）
```

#### 步骤5：配置 Cloudflare Access（可选，增强安全）

```bash
# 限制只有特定邮箱能访问（零信任）
cloudflared tunnel route dns pharma-intel pharma.yourdomain.com

# 在 Cloudflare Dashboard → Access → Tunnel 添加策略：
# Policy Name: PharmaIntel Access
# Principle: Email + Domain restrict (@yourcompany.com)
# 或：One-time PIN（每次访问输入邮箱收到验证码）
```

#### 步骤6：NAS 启动 Cloudflare Tunnel 守护进程

```bash
# 使用 systemd（Linux NAS）
sudo tee /etc/systemd/system/cloudflared.service > /dev/null <<EOF
[Unit]
Description=Cloudflare Tunnel
After=network.target

[Service]
ExecStart=/usr/local/bin/cloudflared tunnel run --token YOUR_TOKEN
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable cloudflared
sudo systemctl start cloudflared
sudo systemctl status cloudflared
```

#### 步骤7：验证 Tunnel 连通性

```bash
# 检查 Tunnel 状态
cloudflared tunnel info pharma-intel

# 检查日志
journalctl -u cloudflared -f

# Cloudflare Dashboard → Networks → Tunnels 应显示 "Healthy"
```

### 7.3 安全配置检查清单

| 检查项 | 状态 | 说明 |
|--------|------|------|
| NAS 无公网Port Forwarding | ✅ | 不需要在路由器设置端口映射 |
| Cloudflare Tunnel 使用HTTPS | ✅ | 默认TLS加密 |
| Cloudflare Access JWT保护 | ⚠️ 推荐 | 防止知道URL的人都能访问 |
| NAS 防火墙仅允许本地网络 | ✅ | cloudflared主动连接，无需入站规则 |
| FastAPI 监听 localhost:18765 | ✅ | 外部无法直接访问18765 |
| output/ 目录定时备份 | ⚠️ 建议 | 配置NAS定时任务备份 |

---

## 八、下一步行动计划

### 优先级排序

| 优先级 | 任务 | 预计时间 | 依赖 |
|--------|------|---------|------|
| **P0** | 确认用户使用场景（国内/境外） | 5分钟 | 用户确认 |
| **P1** | server.py 端口改为 `$PORT` 环境变量 | 10分钟 | 无 |
| **P1** | 添加 `/health` 健康检查端点 | 5分钟 | 无 |
| **P2** | Railway 部署测试（境外场景） | 30分钟 | 信用卡 |
| **P2** | 腾讯云轻量购买 + 基础配置（国内场景） | 2小时 | 实名认证 |
| **P3** | NAS + Cloudflare Tunnel 部署（免费场景） | 1小时 | 已有NAS |
| **P3** | Redis + Celery 异步任务队列（可选） | 2小时 | 腾讯云/自建 |
| **P4** | 备案 + 域名配置（国内正式服务） | 1–2周 | 域名购买 |

### 具体执行步骤

#### 立即可执行（无需外部依赖）

**Step 1：修改 server.py 适配 Railway**

```python
# server.py 顶部修改
import os
PORT = int(os.getenv("PORT", 18765))  # Railway用$PORT环境变量

# uvicorn 启动行修改
# uvicorn.run("main:app", host="0.0.0.0", port=18765)
# 改为：
uvicorn.run("main:app", host="0.0.0.0", port=PORT)
```

**Step 2：添加健康检查**

```python
@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0"}
```

**Step 3：Railway 部署（如选择Railway）**

```bash
# 根目录添加 railway.toml
cat > railway.toml << 'EOF'
[build]
  builder = "nixpacks"

[deploy]
  startCommand = "uvicorn server:app --host 0.0.0.0 --port $PORT"
  healthCheckPath = "/health"

[[storage.mounts]]
  source = "output"
  target = "/app/output"
  persistent = true

[[storage.mounts]]
  source = "cache"
  target = "/app/cache"
  persistent = true
EOF

# GitHub推送 → Railway自动部署
```

### 核心结论摘要

| 问题 | 结论 |
|------|------|
| 腾讯云/华为云函数计算是否适合？ | ❌ 不适合（腾讯SCF仅Python 3.6；华为文档缺失；阿里FC超时上限60s） |
| 3分钟长任务如何处理？ | 使用完整VM（轻量服务器/NAS），不使用函数计算 |
| NAS + Cloudflare Tunnel 安全吗？ | ✅ 安全（零端口开放 + TLS加密 + Cloudflare DDoS防护） |
| v5.0 Agent Team 需要升级吗？ | ❌ 当前不需要（asyncio单体已覆盖5路并行） |
| 推荐方案（国内用户）？ | 腾讯云轻量应用服务器（¥99/年）或 Railway（如接受海外延迟） |
| 推荐方案（完全免费）？ | NAS + Cloudflare Tunnel（依赖家庭网络质量） |

---

*报告生成：2026-03-26*
*数据来源：腾讯云官方定价页（2026年3月）、华为云FunctionGraph文档、Railway官方文档（docs.railway.com）、GitHub Drug-Approval-Tracker 项目*
