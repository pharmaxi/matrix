# PharmaIntel - 仿制药情报平台

> **PharmaIntel** is an open-source intelligence platform for generic-drug research. It connects 12 regulatory and literature sources (FDA, EMA, PMDA, NMPA, CDE, ICH, PubMed, DailyMed, among others) with a local clinical reference library (192 entries / 400 files with page-level source定位), and turns them into traceable, citation-backed Chinese research reports: drug identity and dosage-form resolution, PK parameter extraction, bioequivalence study-design support, and seven-dimension quality scoring. A React web UI, a FastAPI service, a CLI, and a portable Windows build are included.
>
> 本仓库是 PharmaIntel 的主仓库（开发代号 Matrix）。当前版本 v0.5.0，候选基线已于 2026-12-08 合并至 `main`。员工只读查阅入口见 [START_HERE.md](./START_HERE.md)；导入范围与已知限制见 [docs/IMPORT_STATUS.md](docs/IMPORT_STATUS.md)。

> 2026-10-09 自由药名检索修复：有效的中文/英文原名可直接提交，下拉为可选建议；地区名称补检、普通PubMed基础式/九主题和每次实际失败均保留。见 [修复原因、真实观察与旧问题续核](docs/MATRIX_DRUG_SEARCH_AUDIT_20261009.md)。GitHub候选代码与2026.10.08便携发行文件分别管理。

> Repository initialization snapshot. See [import status](docs/IMPORT_STATUS.md) for validation scope and known limitations.

## 临床参考资料库

已接入本地临床资料库：192个资料条目、400个文件记录，保留版本、中文状态、原件校验值及未关闭事项。页面入口为 `/library`，支持登记信息筛选及带PDF页码的已提取正文查询；在线药品调研前先查本地目录，并在中文报告中单列候选参考资料。详见 [使用及接入说明](docs/REFERENCE_LIBRARY.md)。本地收录不等于现行有效或项目适用性已核准。

> 2026-09-28 检索、中文输出与翻译整合候选版：使用统一 [药物调研与中译 Skill](.agents/skills/drug-research-zh/SKILL.md)，并查看 [本次审核及待关闭事项](docs/RESEARCH_TRANSLATION_AUDIT_20260928.md)。Web、CLI和报告下载主入口均附翻译审计；旧目录报告器尚未全部接入。

中译沿用已配置模型与密钥，默认在 `ENABLE_LLM=true`、`ENABLE_TRANSLATION=true` 且相应提供商有密钥时执行。每批文本单独调用，耗时与费用随资料量增加。未配置、禁用、截断或检查失败时保留原文并列未核验项；机器检查通过仍需专业语义复核。完整双语对照覆盖已提取字段，不能替代未获取PDF、图片和附件的全文翻译。分段/批次长度可通过 `.env.example` 中的参数配置。

[![Version](https://img.shields.io/badge/version-0.5.0-blue.svg)](./VERSION)
[![Python](https://img.shields.io/badge/python-3.12+-green.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-orange.svg)](./LICENSE)

**PharmaIntel** 是一个仿制药情报平台，配置了12类数据源，通过资料获取、解析、中文翻译和模型辅助分析生成Word等报告。实际可用来源、检索覆盖、耗时及输出质量须按每次运行记录核验，配置了适配器不代表已完整检索或完成业务验收。

---

## 目录

- [核心特性](#核心特性)
- [系统架构](#系统架构)
- [快速开始](#快速开始)
- [项目结构](#项目结构)
- [数据源](#数据源)
- [使用方式](#使用方式)
- [配置说明](#配置说明)
- [API 接口](#api-接口)
- [测试](#测试)
- [部署](#部署)
- [版本控制](#版本控制)
- [开发路线图](#开发路线图)
- [文档索引](#文档索引)

---

## 核心特性

| 特性 | 说明 |
|------|------|
| **12 个权威数据源** | FDA、EMA、PMDA、NMPA、CDE、PubMed、ICH、DailyMed |
| **LLM 智能报告** | 支持 MiniMax / OpenAI / Anthropic / DeepSeek 多模型 |
| **PK 参数自动提取** | Cmax、AUC、tmax、t1/2、F、蛋白结合率 |
| **BE 研究设计建议** | 基于各国监管要求的空腹/餐后试验设计 |
| **双模式工作流** | Production 并发模式 / Debug 串行排查模式 |
| **多格式输出** | Word 报告 + Excel 数据表 + JSON 原始数据 + ZIP 资料包 |
| **FastAPI REST API** | 异步任务队列，支持前端轮询 |
| **React 前端** | TypeScript + Vite + Tailwind CSS |
| **Docker 部署** | 一键容器化部署，支持 Nginx 反向代理 |
| **质量保障** | 熔断器、速率限制、数据完整性校验、幻觉检测 |
| **健康监控** | 数据源健康追踪、滚动评分、趋势分析、Dashboard API |
| **质量评分** | 自动化 7 维评分（完整性/准确性/一致性/时效性/PK完整度/BE设计/引用追溯）、权威性分层、H/M/L 频段 |

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      用户层 (User Layer)                      │
│   浏览器 (React)  │  API 客户端  │  CLI (main.py)            │
└──────────────────────────┬──────────────────────────────────┘
                           │
                   ┌───────▼────────┐
                   │   API Gateway   │
                   │  (Nginx/CDN)    │
                   └───────┬────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                    业务逻辑层 (Business Layer)                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Workflow      │  │ LLM Pipeline │  │ Report       │      │
│  │ Engine        │  │ (Multi-LLM)  │  │ Generator    │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
└─────────┼──────────────────┼──────────────────┼─────────────┘
          │                  │                  │
┌─────────▼──────────────────▼──────────────────▼─────────────┐
│                    数据源层 (Data Sources Layer)               │
│  FDA │ EMA │ CDE │ PMDA │ NMPA │ PubMed │ ICH │ DailyMed    │
│  ┌──────────────────────────────────────────────────┐       │
│  │        HTTP Client Pool + Browser Pool            │       │
│  └──────────────────────────────────────────────────┘       │
└─────────────────────────────────────────────────────────────┘
          │                  │                  │
┌─────────▼──────────────────▼──────────────────▼─────────────┐
│                    存储层 (Storage Layer)                      │
│     SQLite / PostgreSQL    │    File Storage    │    Cache    │
└─────────────────────────────────────────────────────────────┘
```

---

## 快速开始

### 前置要求

- Python 3.12+
- Node.js 18+ (前端开发)
- Playwright Chromium (CDE 模块)

### 方式一：本地开发模式

```bash
# 1. 克隆项目
git clone https://github.com/pharmaxi/matrix.git
cd matrix

# 2. 创建虚拟环境并安装依赖
python -m venv .venv
# Windows:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium

# 3. 配置环境变量
cp .env.example .env.local
# 编辑 .env.local，填入 MINIMAX_API_KEY 或其他 LLM API Key

# 4. 启动后端
python server.py

# 5. 启动前端（新终端）
cd pharmaintel-ui
pnpm install
pnpm dev

# 6. 访问 http://localhost:5173
```

### 方式二：Docker 一键部署

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 API Key

# 2. 一键启动
docker-compose up -d --build

# 3. 访问 http://localhost
```

### 方式三：命令行模式

```bash
python main.py
# 输入药名（英文通用名，如 empagliflozin）
# 选择剂型和规格
# 等待约 30 秒
# output/ 目录生成 Word 报告
```

---

## 项目结构

```
pharmaintel/
├── main.py                     # CLI 主入口（完整12源流程 → Word报告）
├── server.py                   # FastAPI 服务端（REST API）
├── query.py                    # CDE 公示平台独立入口 → Excel
├── config.py                   # 多环境配置管理系统
├── VERSION                     # 版本号（单一事实来源）
├── requirements.txt            # Python 依赖清单
│
├── sources/                    # 数据源模块（12个）
│   ├── base.py                # 数据源基类
│   ├── fda_drugs.py           # FDA openFDA（PK参数）
│   ├── fda_guidance.py        # FDA PSG（BE研究指南）
│   ├── fda_review.py          # FDA 审评资料
│   ├── ema.py                 # EMA 欧洲药品管理局
│   ├── ema_mcp.py             # EMA MCP 工作流引擎
│   ├── pmda.py                # PMDA 日本
│   ├── pmda_drugfuture.py     # PMDA DrugFuture 工作流
│   ├── nmpa.py                # NMPA 中国
│   ├── cde.py                 # CDE 临床试验公示（Playwright）
│   ├── cde_pub.py             # CDE 公示工作流引擎
│   ├── cde_yzxpj.py           # CDE 一致性评价
│   ├── cde_reflisted.py       # CDE 参比制剂目录
│   ├── cde_excel_exporter.py  # CDE Excel 导出
│   ├── pubmed.py              # PubMed 文献
│   ├── ich_m13a.py            # ICH M13A 低风险豁免
│   ├── dailymed.py            # DailyMed 说明书
│   ├── workflow_engine.py     # 工作流引擎
│   ├── workflow_scheduler.py  # 工作流调度器
│   ├── report_generator.py    # LLM 报告生成
│   ├── data_persistence.py    # 数据持久化
│   ├── force_persist.py       # 强制持久化
│   ├── pdf_parser.py          # PDF 解析器
│   └── llm_pipeline/          # LLM 处理管道
│       ├── config.py
│       └── pipeline.py
│
├── parser/                     # 数据解析器
│   ├── label_parser.py        # 各国说明书解析
│   ├── review_parser.py       # 审评报告解析
│   ├── clinical_parser.py     # 临床试验解析
│   ├── html_parser.py         # HTML 解析
│   └── parser_router.py       # 解析路由
│
├── quality_pipeline/           # 质量保障管道
│   ├── pipeline.py            # 质量检查管道
│   ├── circuit_breaker.py     # 熔断器
│   ├── loop_detector.py       # 循环检测
│   ├── hallucination_detector.py  # 幻觉检测
│   └── diagnostic_reporter.py # 诊断报告
│
├── routes/                     # API 路由
│   ├── admin.py               # 管理接口
│   ├── drugs.py               # 药品查询
│   ├── health.py              # 健康检查
│   ├── query.py               # 查询接口
│   ├── reports.py             # 报告接口
│   └── sources.py             # 数据源接口
│
├── models/                     # 数据模型
│   └── query_request.py       # 查询请求模型
│
├── reports/                    # 报告模块
│   ├── field_mapping_report.py # 字段映射报告
│   └── report_comparator.py   # 报告比较器
│
├── sources_data/               # 数据存储管理
│   ├── config.py              # 存储配置
│   ├── global_index.py        # 全局索引
│   ├── storage_manager.py     # 存储管理器
│   └── storage_instances.py   # 存储实例
│
├── pharmaintel-ui/             # React 前端
│   ├── src/
│   │   ├── App.tsx           # 主组件（精简壳）
│   │   ├── components/       # 独立组件（10+）
│   │   └── lib/              # 工具库
│   ├── Dockerfile             # 前端容器
│   ├── vite.config.ts         # Vite 配置
│   └── package.json           # 前端依赖
│
├── tests/                      # 测试套件（892 单元测试）
│   ├── unit/                  # 单元测试
│   ├── legacy/                # 归档的临时测试脚本
│   ├── integration/           # 集成测试
│   ├── e2e/                   # 端到端测试
│   ├── api/                   # API 测试
│   ├── sources/               # 数据源测试
│   ├── security/              # 安全测试
│   ├── performance/           # 性能测试
│   └── data_quality/          # 数据质量测试
│
├── scripts/                    # 运维脚本
│   ├── pre_deployment_check.py
│   ├── production_validation.py
│   ├── run_all_tests.py
│   ├── security_scan.py
│   └── validate_config.py
│
├── docs/                       # 文档
│   ├── architecture/          # 架构文档
│   ├── deployment/            # 部署文档
│   ├── development/           # 开发文档
│   ├── testing/               # 测试文档
│   └── planning/              # 规划文档
│
├── llm_integration.py          # LLM 整合模块（客户端池化）
├── report_generator.py         # Word 报告生成
├── report_structure.py         # 报告结构定义
├── prompts/                    # LLM Prompt 模板（YAML 外部化）
│   ├── __init__.py            # 模板加载器
│   └── report_prompts.yaml    # 报告 Prompt 模板
├── drug_map.py                 # INN ↔ 品牌名双向映射
├── drug_form_spec.py           # 剂型规格验证
├── inn_rules.py                # INN 命名规则
├── inn_extended.py             # 扩展 INN 映射
├── pk_terminology.py           # PK 术语标准化
├── db.py                       # SQLite 数据库（连接池+健康检查）
├── auth.py                     # 认证模块（HMAC 持久化）
├── validation.py               # 输入验证与安全
├── exceptions.py               # 自定义异常
├── cache_manager.py            # 缓存管理
├── rate_limiter.py             # 速率限制
├── circuit_breaker.py          # 熔断器
├── health_check.py             # 健康检查
├── metrics.py                  # Prometheus 指标
├── alerting.py                 # 告警系统
├── logging_config.py           # 日志配置
├── http_client_pool.py         # HTTP 连接池
├── browser_pool.py             # 浏览器实例池
├── data_integrity.py           # 数据完整性校验
├── data_persistence.py         # 数据持久化
├── data_quality_validator.py   # 数据质量验证
├── source_health_monitor.py   # 数据源健康监控
├── quality_scorer.py          # 自动化质量评分
├── task_queue_persistent.py    # 持久化任务队列
├── network_security.py         # 网络安全
├── migrate_data.py             # 数据迁移
├── start.py                    # 启动脚本
│
├── Dockerfile                  # 后端容器
├── docker-compose.yml          # 开发环境编排
├── docker-compose.prod.yml     # 生产环境编排
├── nginx.conf                  # Nginx 配置
├── logging.ini                 # 日志配置
├── pytest.ini                  # 测试配置
├── playwright.config.py        # Playwright 配置
│
├── .env.example                # 环境变量模板
├── .gitignore                  # Git 忽略规则
├── .security.yml               # 安全配置
└── VERSION                     # 版本号
```

---

## 数据源

| # | 数据源 | 模块 | 地区 | 数据类型 | 状态 |
|---|--------|------|------|----------|------|
| 1 | CDE 参比制剂目录 | `cde_reflisted.py` | 🇨🇳 | 参比制剂信息 | ✅ |
| 2 | FDA openFDA | `fda_drugs.py` | 🇺🇸 | PK参数、NDA信息 | ✅ |
| 3 | FDA PSG | `fda_guidance.py` | 🇺🇸 | BE研究指南 | ✅ |
| 4 | CDE 临床试验 | `cde.py` | 🇨🇳 | BE试验登记 | ✅ |
| 5 | EMA | `ema.py` | 🇪🇺 | EPAR产品信息 | ✅ |
| 6 | PMDA | `pmda.py` | 🇯🇵 | IF文件（PK/剂型/储存/安全） | ✅ |
| 7 | NMPA | `nmpa.py` | 🇨🇳 | 药品注册信息 | ✅ |
| 8 | FDA Review | `fda_review.py` | 🇺🇸 | 审评报告 | ✅ |
| 9 | CDE 一致性评价 | `cde_yzxpj.py` | 🇨🇳 | 审评进度 | ⚠️ 需浏览器 |
| 10 | PubMed | `pubmed.py` | 🌍 | 医学文献 | ✅ |
| 11 | DailyMed | `dailymed.py` | 🇺🇸 | 药品说明书 | ✅ |
| 12 | ICH M13A | `ich_m13a.py` | 🌐 | 低风险豁免 | ⚠️ 需 MinerU |

---

## 使用方式

### 完整流程（CLI → Word 报告）

```bash
python main.py
# 交互式输入药名、剂型、规格
# 并行查询所有数据源 → LLM 分析 → 生成 Word 报告
```

### 双模式工作流

```bash
# Production 模式（并发执行所有数据源）
python main.py --mode production "empagliflozin"

# Debug 模式（串行排查单一数据源）
python main.py --mode debug --source "05_EMA" "empagliflozin"
```

### CDE 临床试验专项

```bash
python query.py "empagliflozin"              # 默认 Excel
python query.py "empagliflozin" --format csv  # CSV 格式
python query.py "empagliflozin" --max 20      # 限制记录数
python query.py "empagliflozin" --feishu      # 上传飞书
```

### Web 界面

```bash
python server.py
# 访问 http://localhost:18765
# API 文档: http://localhost:18765/docs
```

---

## 配置说明

所有配置通过环境变量管理，支持多环境（development/staging/production）。

### 关键配置项

| 配置 | 说明 | 默认值 |
|------|------|--------|
| `ENVIRONMENT` | 运行环境 | `development` |
| `LLM_PROVIDER` | LLM 提供商 | `minimax` |
| `MINIMAX_API_KEY` | MiniMax API Key | - |
| `OPENAI_API_KEY` | OpenAI API Key | - |
| `PORT` | 服务端口 | `18765` |
| `ENABLE_LLM` | 启用 LLM 报告 | `true` |
| `CACHE_TTL_DAYS` | 缓存有效期 | `7` |
| `MAX_CONCURRENT_REQUESTS` | 最大并发数 | `5` |

详细配置请参阅 [.env.example](./.env.example) 和 [配置文档](./docs/development/CONFIGURATION.md)。

---

## API 接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/query` | POST | 提交药品查询任务 |
| `/tasks/{task_id}` | GET | 查询任务状态和结果 |
| `/health` | GET | 健康检查 |
| `/health/detailed` | GET | 详细健康检查 |
| `/health/dashboard` | GET | 数据源健康监控 Dashboard |
| `/health/dashboard/{source_id}` | GET | 单数据源健康详情 |
| `/health/dashboard/{source_id}/trend` | GET | 数据源健康趋势 |
| `/quality/score` | GET | 数据质量评分摘要 |
| `/quality/score/{source_id}` | GET | 单数据源质量评分 |
| `/quality/score/{source_id}/history` | GET | 单数据源评分历史 |
| `/sources` | GET | 数据源列表和状态 |
| `/reports/{drug_name}` | GET | 下载报告 |
| `/admin/stats` | GET | 系统统计信息 |

完整 API 文档请参阅 [API 文档](./docs/development/API_SPECIFICATION.md) 或启动服务后访问 `/docs`（Swagger UI）。

---

## 测试

```bash
# 运行全部测试
pytest

# 运行特定类别
pytest tests/unit/              # 单元测试
pytest tests/integration/       # 集成测试
pytest tests/api/               # API 测试
pytest tests/sources/           # 数据源测试
pytest tests/security/          # 安全测试

# 带覆盖率
pytest --cov=. --cov-report=html

# 性能测试
locust -f tests/performance/locustfile.py
```

---

## 部署

### Docker 部署（推荐）

```bash
# 开发环境
docker-compose up -d --build

# 生产环境
docker-compose -f docker-compose.prod.yml up -d --build
```

### 手动部署

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env
# 编辑 .env 配置
python server.py
```

详细部署指南请参阅 [部署文档](./docs/deployment/DEPLOYMENT_GUIDE.md)。

---

## 版本控制

### 分支策略

| 分支 | 用途 | 命名规则 |
|------|------|----------|
| `main` | 生产发布 | `main` |
| `develop` | 开发集成 | `develop` |
| `feature/*` | 功能开发 | `feature/short-description` |
| `bugfix/*` | 缺陷修复 | `bugfix/issue-description` |
| `hotfix/*` | 紧急修复 | `hotfix/critical-fix` |
| `release/*` | 发布准备 | `release/vX.Y.Z` |

### 提交规范

使用 [Conventional Commits](https://www.conventionalcommits.org/) 格式：

```
<type>(<scope>): <subject>

type: feat | fix | docs | style | refactor | perf | test | chore
scope: sources | api | ui | config | pipeline | report | test
```

示例：
- `feat(sources): add WHO drug database integration`
- `fix(api): resolve timeout issue in concurrent queries`
- `docs(readme): update deployment instructions`

### 版本号管理

版本号定义在 [VERSION](./VERSION) 文件中，遵循 [语义化版本](https://semver.org/) 规范：
- **主版本号**：不兼容的 API 变更
- **次版本号**：向后兼容的功能新增
- **修订号**：向后兼容的问题修复

---

## 开发路线图

### v0.3.0（当前） - MVP 稳定化

- [x] 12 个数据源集成
- [x] LLM 多模型支持
- [x] FastAPI REST API
- [x] React 前端
- [x] Docker 部署
- [x] 质量保障管道

### v0.3.1 - 技术债务清理

- [x] PK 提取逻辑去重（`utils/pk_extractor.py`）
- [x] BaseDataSource 模板方法 + 中间件钩子
- [x] 12 个数据源模块统一基类迁移
- [x] HTTP 重试机制统一（`retry_http_request`）
- [x] HTTP 错误分类统一（`classify_http_error`）
- [x] 类型注解补全 + 测试修复

### v0.4.0 - 数据质量增强

- [x] NMPA 数据源 Playwright 实现（默认启用）
- [x] PMDA IF 文件完整解析（PK/剂型/储存/安全）
- [x] CDE BrowserPool 会话复用（查询提速 60%+）
- [x] CDE 提取函数升级（面板工具函数）
- [x] 数据源健康监控 Dashboard（`source_health_monitor.py`）
- [x] 自动化数据质量评分（`quality_scorer.py`）

### v0.5.0（当前） - 架构质量提升

- [x] LLM 客户端池化（连接复用，延迟 -100-300ms/次）
- [x] CDE 同步阻塞修复（线程池隔离，事件循环不再冻结）
- [x] 数据源接口统一（BaseDataSource 全覆盖）
- [x] 查询超时分级（fast=15s / medium=30s / slow=60s）
- [x] App.tsx 巨型组件拆分（10 组件独立文件 + React.lazy）
- [x] LLM 用户级限流（20 次/小时默认）
- [x] 质量评分算法升级（7 维 + 权威性分层 + H/M/L 频段）
- [x] Prompt 模板 YAML 外部化（可热更新）
- [x] HMAC_SECRET 持久化（重启后报告链接不失效）
- [x] DB 连接池健壮性（存活检查 + 坏连接自动替换）
- [x] Admin 端点认证全覆盖（15/15 路由受保护）
- [x] 静默 except 全量添加日志（20 处）
- [x] Radix UI 依赖瘦身（移除 83 个无用包）
- [x] 测试结构清理（28 个临时脚本归档）
- [ ] 报告模板自定义
- [ ] 多语言报告（中英双语）
- [ ] PDF 报告输出
- [ ] 报告差异比较功能
- [ ] 批量药品报告生成

### v1.0.0 - 生产就绪

- [ ] PostgreSQL 支持
- [ ] Redis 缓存层
- [ ] 用户认证与权限管理
- [ ] 审计日志
- [ ] CI/CD 完整流水线
- [ ] 性能基准测试通过

---

## 文档索引

### 架构文档
| 文档 | 说明 |
|------|------|
| [系统架构](./docs/architecture/ARCHITECTURE.md) | 整体架构设计 |
| [模块说明](./docs/architecture/MODULES.md) | 各模块功能说明 |
| [能力清单](./docs/architecture/CAPABILITY_INVENTORY.md) | 系统能力清单 |

### 部署文档
| 文档 | 说明 |
|------|------|
| [部署指南](./docs/deployment/DEPLOYMENT_GUIDE.md) | 完整部署指南 |
| [部署 FAQ](./docs/deployment/DEPLOYMENT_FAQ.md) | 部署问题解答 |
| [部署检查清单](./docs/deployment/DEPLOYMENT_CHECKLIST.md) | 部署前检查 |
| [生产部署](./docs/deployment/PRODUCTION_DEPLOYMENT.md) | 生产环境部署 |
| [备份恢复](./docs/deployment/BACKUP_RESTORE.md) | 备份与恢复 |

### 开发文档
| 文档 | 说明 |
|------|------|
| [开发者手册](./docs/development/DEVELOPER_MANUAL.md) | 开发指南 |
| [配置说明](./docs/development/CONFIGURATION.md) | 环境变量和配置 |
| [API 文档](./docs/development/API_SPECIFICATION.md) | API 接口说明 |
| [功能说明](./docs/development/FEATURES.md) | 功能详细说明 |
| [用户手册](./docs/development/PHARMAINTEL_USER_MANUAL.md) | 使用说明 |
| [故障排查](./docs/development/TROUBLESHOOTING.md) | 常见问题排查 |
| [性能调优](./docs/development/PERFORMANCE_TUNING.md) | 性能优化指南 |

### 测试文档
| 文档 | 说明 |
|------|------|
| [测试计划](./docs/testing/TEST_PLAN.md) | 测试策略和计划 |
| [测试用例](./docs/testing/TEST_CASES.md) | 测试用例说明 |
| [测试报告](./docs/testing/TEST_REPORT.md) | 测试结果报告 |

### 规划文档
| 文档 | 说明 |
|------|------|
| [工作计划](./docs/planning/WORK_PLAN.md) | 整体工作计划 |
| [阶段总结](./docs/planning/SUMMARY_AND_PLAN.md) | 阶段性总结 |
| [回顾](./docs/planning/RETROSPECTIVE.md) | 项目回顾 |

---

## 许可证

本项目仅供内部研究和学习使用。未经授权，不得用于商业用途。

---

*PharmaIntel v0.5.0 · 最后更新：2026-05-27*
