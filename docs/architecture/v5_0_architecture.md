---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 30460221008ce3c9a5a314c281d062c6a8f42122c1b49962014addea59b6d276c950a7d738022100d85719b30604360663246e09d16ca9b84fab5752d994cafc0fcb9a24581949ba
    ReservedCode2: 304402204b1e047d658fc4d5a4410feed6176e7d32d8563e0ab5c8af6f6ac44d60e0ee3002204936f5dfe171e10d1df5ea3adb01e6d2bec944694cd7972af8b16f63867a5f74
---

# PharmaIntel v5.0 架构设计

> **文档版本**：5.0.0
> **更新日期**：2026-03-26
> **状态**：目标架构（基于 P0 原型验证后的深度复盘）
> **维护者**：PharmaIntel 项目组

---

## 一、设计背景与演进历程

### 版本演进

| 版本 | 核心特征 | 状态 |
|------|---------|------|
| **v0.1** | 单体 Python，串行查询 | ✅ 已完成 |
| **v1.0** | asyncio 并行查询，FastAPI 接口 | ✅ 已完成 |
| **v2.0** | React 前端 + FastAPI 分离部署 | ✅ 已完成 |
| **v3.0** | 前端部署上线（https://2b2tad2xo42u.space.minimaxi.com）| ✅ 已完成 |
| **v4.0** | 阿里云/腾讯云/Railway 调研完成，部署方案确认 | ✅ 已完成 |
| **v5.0** | 本文档：完整监管情报 + MinerU + PDF解析 + 全格式报告 | 🔜 下一版本 |

### v4.0 核心结论（来自深度复盘，2026-03-26）

经过对腾讯云、阿里云、华为云的全面调研，得出以下关键结论：

**云函数计算（均不适用）：**
- 腾讯云 SCF：仅支持 Python 3.6，**致命限制**
- 华为云 FunctionGraph：文档缺失，SDK 有争议（2026-02 GitHub Issues 关闭事件）
- 阿里云函数计算：同步调用超时上限 60s，**无法覆盖 3 分钟长任务**

**最终推荐部署方案：**
- **首选**：腾讯云轻量应用服务器 2核2G · ¥99/年（2026年最新价）
- **备选**：阿里云轻量应用服务器 2核2G · ¥68/年
- **境外**：Railway Hobby · $5/月

> NAS 部署（公司资产，不适用于本项目，不纳入可选方案）

---

## 二、目标定位

### 核心使命

全面获取和整合全球药品监管信息，系统性收集并深度解析各监管机构的公开数据文档，每个数据点均附带来源链接和精确页码/段落的结构化情报报告。

### 目标用户

- 临床试验项目经理（BE 研究设计）
- 仿制药注册专员
- 医药情报分析师

### 与 v4.0（P0 原型）的核心差异

| 维度 | v4.0（P0） | v5.0（目标） |
|------|------------|--------------|
| 数据源 | FDA + PubMed + EMA | FDA + EMA + PMDA + NMPA + CDE + PubMed（全量）|
| PDF 解析 | 简单正则提取 | MinerU 智能解析（含图表识别）|
| 报告格式 | Markdown + Word | **Word + PDF 双格式** |
| 审评报告 | 文字提取 | **PK 图表自动提取并插入报告** |
| 来源标注 | URL 链接 | **精确到页码 + 表格编号 + 图编号** |
| 用户交互 | 单次查询 | **多步确认工作流（剂型/规格/信息来源选择）** |
| 后台任务 | 内存 dict | **持久化任务队列（Redis）** |
| 部署 | 单 VM | **容器化（Docker）+ K8s 备选** |

---

## 三、系统架构

### 3.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户浏览器                               │
│            https://pharmaintel.example.com                      │
│                  React 18 + Tailwind CSS                        │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTPS REST API
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                     负载均衡层（Nginx）                          │
│                   SSL 终止 + 请求分发                            │
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  Web Pod 1   │   │  Web Pod 2   │   │  Web Pod N   │
│  (React SSG) │   │  (React SSG) │   │  (React SSG) │
└──────────────┘   └──────────────┘   └──────────────┘
        │                   │                   │
        └───────────────────┼───────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                     API Gateway（Kong / NGINX）                   │
│              认证 + 限流 + 请求路由                            │
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  API Pod 1   │   │  API Pod 2   │   │  Worker Pod  │
│  FastAPI     │   │  FastAPI     │   │  Celery+Redis│
│  (同步查询)  │   │  (同步查询)  │   │  (异步任务)  │
└──────────────┘   └──────────────┘   └──────┬───────┘
        │                   │                 │
        └───────────────────┼─────────────────┘
                            ▼
              ┌─────────────────────────┐
              │    Redis（任务队列+缓存） │
              │   result:backend=redis  │
              └────────────┬─────────────┘
                           │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ FDA openFDA  │  │  EMA SmPC    │  │  PMDA IF    │
│ API (JSON)  │  │  (PDF+HTML)  │  │  (PDF+HTML) │
└──────────────┘  └──────────────┘  └──────────────┘
        │                │                │
        ▼                ▼                ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ PubMed EUtils│  │ CDE临床试验  │  │ MinerU PDF   │
│  (JSON API) │  │  (HTML+POST) │  │  解析集群   │
└──────────────┘  └──────────────┘  └──────────────┘
        │                │                │
        └────────────────┼────────────────┘
                         ▼
              ┌─────────────────────────┐
              │    LLM 整合层           │
              │  （MiniMax / GPT-4o）  │
              │  多源数据交叉验证        │
              └────────────┬────────────┘
                           │
                           ▼
              ┌─────────────────────────┐
              │    报告生成层            │
              │  python-docx → Word    │
              │  WeasyPrint → PDF      │
              └────────────┬────────────┘
                           │
                           ▼
              ┌─────────────────────────┐
              │    对象存储（MinIO/S3）  │
              │  报告 PDF/DOCX 永久存储  │
              │  过期策略：30天         │
              └─────────────────────────┘
```

### 3.2 核心组件职责

| 组件 | 技术选型 | 职责 |
|------|---------|------|
| **前端** | React 18 + Vite + Tailwind | 用户交互，多步确认工作流 |
| **API 网关** | Kong / NGINX | 认证、限流（10 req/min）、SSL |
| **API 服务** | FastAPI + Uvicorn | 同步查询接口（/query 等）|
| **Worker** | Celery + Redis | 异步任务执行（3 分钟长查询）|
| **缓存/队列** | Redis | 任务队列 + 数据缓存 |
| **PDF 解析** | MinerU（Docker 部署）| 图表识别 + 表格提取 + 文本提取 |
| **LLM 整合** | MiniMax API | 多源数据交叉验证 + 报告生成 |
| **对象存储** | MinIO（S3 兼容）| 报告文件永久存储 |
| **监控** | Prometheus + Grafana | 任务成功率、API 延迟 |

### 3.3 异步任务流程（Celery + Redis）

```
用户提交查询
     │
     ▼
POST /api/v1/query
     │
     ▼
API 服务：
  1. 创建 task_id（UUID）
  2. 写入 Redis 队列
  3. 立即返回 {task_id, status: "PENDING"}
     │
     ▼
Celery Worker（后台）：
  Step 1：并行查询各数据源（asyncio，60s）
  Step 2：下载 PDF → 写入 MinIO → 获取 URL
  Step 3：MinerU 解析 PDF（图表/表格，60s）
  Step 4：LLM 整合 + 生成报告（60s）
  Step 5：生成 Word + PDF → 上传 MinIO
  Step 6：更新 Redis {status: "DONE", report_url}
     │
     ▼
用户轮询：GET /api/v1/tasks/{task_id}
     │
     ▼
状态显示：PENDING → RUNNING（%）→ DONE
```

---

## 四、数据源覆盖矩阵

### 4.1 完整数据源列表

| 优先级 | 数据源 | 获取方式 | 核心内容 | 状态（P0） |
|--------|--------|---------|---------|-----------|
| P0 | **FDA openFDA API** | httpx → JSON | PK 参数、不良反应、Label | ✅ 已完成 |
| P0 | **PubMed EUtils API** | httpx → JSON | 文献摘要、CVintra | ✅ 已完成 |
| P0 | **FDA PSG** | httpx + MinerU | BE 研究设计 | ✅ 已完成（status 修复）|
| P0 | **EMA 产品页** | httpx + BeautifulSoup | 上市状态、SmPC | ✅ 已完成 |
| P1 | **ICH M13A PDF** | httpx + MinerU/pdfplumber | BCS 分类、低风险豁免 | ✅ 已完成（三级解析）|
| P1 | **PMDA 审查报告** | httpx + MinerU | PK 参数图表 | 🔜 v5.0 |
| P1 | **PMDA IF 文件** | httpx + MinerU | 日文说明书 | 🔜 v5.0 |
| P2 | **NMPA 说明书** | httpx + MinerU | 中文原研药说明书 | 🔜 v5.0 |
| P2 | **CDE BE 试验登记** | httpx + Playwright | 国内 BE 试验详情 | 🔜 v5.0 |
| P2 | **FDA Clinical Pharm Review** | httpx + MinerU | PK 原始数据表 | 🔜 v5.0 |
| P3 | **EMA EPAR** | httpx + MinerU | 科学讨论报告 | 🔜 v5.0 |

### 4.2 各数据源 API/URL 汇总

```
FDA openFDA：      https://api.fda.gov/drug/label.json
FDA PSG PDF：       https://www.accessdata.fda.gov/drugsatfda_docs/psg/{DrugName}_{Form}_{ApplNo}_{Vers}.pdf
EMA 产品搜索：      https://www.ema.europa.eu/en/search/search?search_api_fulltext={drug}
EMA SmPC PDF：     https://www.ema.europa.eu/en/documents/product/{product}_epar-product-information_{lang}.pdf
PMDA 英文搜索：    https://www.pmda.go.jp/english/searchij/search?search={drug}
PMDA 审查报告：    https://www.pmda.go.jp/english/review-services/reviews/approved-applications/{id}/000{nnn}.html
NMPA 参比制剂：    https://www.nmpa.gov.cn
CDE BE 登记：      https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml
PubMed E-utilities：https://eutils.ncbi.nlm.nih.gov/entrez/eutils/
ICH M13A PDF：      https://www.fda.gov/media/175305/download
```

---

## 五、MinerU PDF 解析集群设计

### 5.1 为什么需要独立解析服务

MinerU 无法在沙箱环境安装（/app 权限限制），但其 Docker 镜像可以独立部署。v5.0 将 MinerU 封装为独立微服务，通过 HTTP 调用。

### 5.2 MinerU 服务接口

```python
# MinerU 解析服务（独立 Docker 部署）
# 端口：18766

POST /parse-pdf
Body: {
  "pdf_url": "https://xxx.pdf",    # 或 pdf_base64
  "extract_modes": ["text", "table", "chart"],
  "page_range": "1-20"             # 可选，默认全文
}

Response: {
  "status": "success",
  "text_blocks": [...],            # 文本段落（含坐标）
  "tables": [
    {
      "page": 5,
      "bbox": [x1, y1, x2, y2],
      "csv": "Cmax,114 ng/mL\nAUC,3240 ng·h/mL",
      "caption": "Table 2: PK Parameters"
    }
  ],
  "charts": [
    {
      "page": 7,
      "image_base64": "...",
      "type": "line_chart",
      "caption": "Figure 3: Mean Plasma Concentration-Time Curve"
    }
  ],
  "metadata": {
    "total_pages": 45,
    "title": "Clinical Pharmacology Review"
  }
}
```

### 5.3 解析策略（分级）

| 文档类型 | 策略 | 工具 |
|---------|------|------|
| FDA Label（结构化文本）| 直接 httpx + 正则 | Python re |
| EMA SmPC（PDF文本）| pdfplumber（备选） | pdfplumber |
| PSG 指导原则（PDF）| MinerU 图表识别 | MinerU Docker |
| PMDA IF 文件（PDF）| MinerU 日文 OCR | MinerU + 日文字体 |
| EMA EPAR（PDF）| MinerU 表格提取 | MinerU Docker |
| FDA Clinical Pharm Review | MinerU 图表 + 表格 | MinerU Docker |

---

## 六、用户交互工作流（多步确认）

### 6.1 完整查询流程

```
Step 0：药品名输入
  ↓
Step 1：【剂型确认】
  用户选择：片剂 / 胶囊剂 / 口崩片 / 缓释片 / 颗粒剂 / 注射剂
  ↓
Step 2：【规格确认】（如有多个规格）
  从 NMPA 参比制剂目录返回规格列表，用户勾选
  ↓
Step 3：【信息来源范围】
  多选：
  □ 原研说明书（FDA DailyMed + EMA SmPC + PMDA IF）
  □ FDA PSG（BE 研究设计）
  □ 审评报告（FDA + EMA + PMDA）
  □ 中国 BE 试验（CDE 登记）
  □ 学术文献（PubMed）
  □ 全选
  ↓
Step 4：【输出格式】
  □ Word 报告（.docx）
  □ PDF 报告（.pdf）
  □ 双格式
  ↓
Step 5：确认并提交
  → 异步任务启动
  ↓
Step 6：轮询等待（实时进度：查询中 → 解析中 → 生成中）
  ↓
Step 7：报告生成完毕
  → 下载链接（7天有效期）
  → 邮件/微信推送（可选）
```

### 6.2 进度实时反馈

```
PENDING（已提交）  →  0%
RUNNING:query      →  10-40%（并行查询各数据源）
RUNNING:parse      →  40-70%（PDF 解析）
RUNNING:llm        →  70-85%（LLM 整合）
RUNNING:report     →  85-95%（报告生成）
DONE               →  100%（报告可下载）
ERROR:xxx          →  失败（显示原因 + 重试按钮）
```

---

## 七、报告规范（v5.0 最终目标）

### 7.1 报告格式：Word + PDF 双输出

**强制三要求：**
1. **图表引用最大化**：每个 PK 参数配药时曲线图，每个不良反应值标注来源页码
2. **精确来源标注**：URL + PDF 文件名 + 页码 + 表格编号 + 图编号
3. **说明书全文挖掘**：完整摘录，不省略、不概括

### 7.2 报告九章节结构

| # | 章节 | 核心内容 | 来源 |
|---|------|---------|------|
| 1 | 执行摘要 | 核心发现 + BE 关键考量 | — |
| 2 | NMPA 参比制剂解析 | 通用名、商品名、剂型、规格、持证商 | NMPA 目录 |
| 3 | CDE BE设计 × FDA PSG 交叉验证 | 空腹/餐后要求、试验设计、样本量 | CDE + FDA PSG |
| 4 | 全球获批情况 | 美国/欧盟/日本/中国上市状态 | FDA + EMA + PMDA + NMPA |
| 5 | 原研说明书深度解析 | **完整摘录**，所有章节 | DailyMed + SmPC + IF |
| 6 | 临床药理审评报告解析 | PK 参数表 + **图表**（均值曲线、剂量比例）| FDA clinpharmr + EPAR + PMDA |
| 7 | PubMed 文献证据矩阵 | CVintra 数据 + BE 案例 | PubMed |
| 8 | 中国 BE 试验登记汇总 | CTR 表格（完整字段）| CDE |
| 9 | 多源对比与数据来源附录 | PK 三方对比表 + 安全性对比 + 所有 URL | — |

### 7.3 来源标注示例

```
Cmax = 114 ng/mL
来源：FDA NDA 020198 Clinical Pharmacology Review，pdf="clinpharmr.pdf"，
第 12 页，表 2.7.2；空腹状态下健康志愿者均值数据
URL：https://www.accessdata.fda.gov/drugsatfda_docs/nda/...

t½ = 7.1 h（±1.2）
来源：EMA Xeljanz EPAR，pdf="epar_product_information_en.pdf"，
第 8 页，图 5.1；健康志愿者第 1 次给药后
URL：https://www.ema.europa.eu/en/documents/...
```

---

## 八、技术栈汇总

### 8.1 技术选型（v5.0 最终）

| 层次 | 技术 | 版本 | 备注 |
|------|------|------|------|
| 前端框架 | React 18 + Vite | 18.x | TypeScript |
| UI 样式 | Tailwind CSS | 3.x | — |
| 状态管理 | Zustand | 4.x | 轻量 |
| HTTP 客户端 | Axios | 1.x | 请求拦截 |
| API 框架 | FastAPI | 0.110+ | Python 3.11+ |
| 异步任务 | Celery | 5.x | Redis backend |
| 消息队列 | Redis | 7.x | — |
| PDF 解析 | MinerU | 1.x | Docker 独立部署 |
| PDF 备选 | pdfplumber | 0.11+ | 降级用 |
| LLM | MiniMax / GPT-4o | — | 双供应商 |
| Word 生成 | python-docx | 1.x | — |
| PDF 生成 | WeasyPrint | 53.x | HTML → PDF |
| 对象存储 | MinIO | — | S3 兼容，本地部署 |
| 容器化 | Docker | 25.x | Docker Compose 编排 |
| 监控 | Prometheus + Grafana | — | 可选，v5.1 |

### 8.2 依赖说明

```txt
# 核心运行时（腾讯云轻量 VM）
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
httpx>=0.27.0
beautifulsoup4>=4.12.0
lxml>=4.9.0
pandas>=2.0.0
python-docx>=1.0.0
openai>=1.12.0
celery>=5.3.0
redis>=5.0.0
minio>=7.0.0
weasyprint>=53.0
pdfplumber>=0.11.0

# MinerU（独立 Docker 容器，不在主 VM 内）
# 镜像：ghcr.io/opendatalab/mineru:latest
```

---

## 九、部署架构（v5.0）

### 9.1 推荐部署方案

**首选：腾讯云轻量应用服务器**

```
规格：2 核 2G SSD
带宽：4 Mbps（峰值）
系统盘：50 GB SSD
价格：¥99/年（新用户）
系统：Ubuntu 22.04 LTS
```

**Docker Compose 启动（10 分钟完成部署）：**

```bash
# 1. 安装 Docker
curl -fsSL get.docker.com | sh

# 2. 一键启动所有服务
wget https://pharmaintel.example.com/docker-compose.yml
docker-compose up -d

# 3. 服务自动启动
# - API: http://your-ip:18765
# - MinerU: http://your-ip:18766
# - Redis: localhost:6379
# - MinIO: http://your-ip:9000
```

### 9.2 进程列表

| 进程 | 端口 | 说明 |
|------|------|------|
| Nginx | 80/443 | 反向代理 + SSL |
| FastAPI (uvicorn) | 18765 | API 服务 × 2（gunicorn）|
| Celery worker | — | 后台任务执行器 |
| Celery beat | — | 定时任务调度器 |
| Redis | 6379 | 消息队列 + 缓存 |
| MinIO | 9000/9001 | 对象存储 + 控制台 |
| MinerU Docker | 18766 | PDF 解析服务（独立容器）|

---

## 十、版本规划

### v5.0（下一版本，4-6 周）

**目标**：实现完整的九章节报告 + PDF 图表提取

- [ ] PMDA 审查报告 + IF 文件解析（MinerU）
- [ ] 多步确认用户交互界面
- [ ] Celery + Redis 异步任务队列
- [ ] Word + PDF 双格式报告
- [ ] MinIO 对象存储
- [ ] 来源页码精确标注
- [ ] 腾讯云轻量服务器部署文档

### v5.1（6-8 周）

- [ ] NMPA 原研药说明书解析
- [ ] CDE BE 试验详细字段抓取
- [ ] Prometheus 监控 + Grafana 看板
- [ ] 邮件/微信结果推送

### v6.0（3-6 月）

- [ ] 多租户 + 用户系统
- [ ] 报告版本管理
- [ ] API 开放平台（供第三方调用）
- [ ] Kubernetes 容器编排（可选）

---

## 十一、与 v4.0（P0）的关键差异总结

| 设计决策 | v4.0（P0）| v5.0（目标）| 决策理由 |
|---------|-----------|------------|---------|
| 部署架构 | 单 VM + 内存队列 | VM + Docker Compose + Redis | 生产级稳定性 |
| PDF 解析 | 正则兜底 | MinerU 为主 + pdfplumber 备选 | 图表识别是核心需求 |
| 报告格式 | Word 为主 | **Word + PDF 双格式** | PDF 是监管提交标准 |
| 来源标注 | URL 链接 | **精确到页码+表号+图号** | 监管报告必须可核查 |
| 用户交互 | 一步查询 | 多步确认工作流 | 药品剂型/规格必须精确 |
| 任务队列 | 内存 dict | Celery + Redis | 进程重启不丢任务 |
| 对象存储 | 本地文件 | MinIO（S3 兼容）| 支持分布式部署 |

---

*本文件状态：活跃更新中*
*下次审查：v5.0 核心功能完成后（预计 2026-Q2）*
