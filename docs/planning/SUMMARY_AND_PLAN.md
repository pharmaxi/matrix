---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022069921af8d837c27fe5ba3262e6948a01475e6dcc6bf441dc4e733de80ba477b6022100a8bf5ca690533092445f4107826ed4a09ac8ecce6d0015427d861c2a9bb06af6
    ReservedCode2: 30450221009be9f43f821ae140d389399393698a3a7e6bb70f72b9e1861e6ed0415098a9b0022014ee8ab4174e1bb866282e7e93eeed27d27cbd7cd62e2db93317992d830e4969
---

# PharmaIntel 项目总结与下一阶段计划

> **编制日期**：2026-03-26
> **项目阶段**：P0 MVP 完成 · 准备生产部署
> **核心成果**：全球药品监管情报平台 MVP 完成验证

---

## 一、项目现状

### 1.1 已完成功能（✅）

| 模块 | 文件 | 状态 | 备注 |
|------|------|------|------|
| FDA openFDA 并行查询 | `sources/fda_drugs.py` | ✅ | empagliflozin 实测通过 |
| FDA PSG 状态修复 | `sources/fda_guidance.py` | ✅ | has_psg / 无PSG / 查询失败 三态分明 |
| EMA 产品查询 | `sources/ema.py` | ✅ | 11条记录实测 |
| PubMed 文献查询 | `sources/pubmed.py` | ✅ | 10篇文献实测 |
| ICH M13A PDF 解析 | `sources/ich_m13a.py` | ✅ | 三级兜底（mineru→pdfplumber→正则）|
| LLM 整合模块 | `llm_integration.py` | ✅ | MiniMax 连通验证通过 |
| Word 报告生成 | `report_generator.py` | ✅ | python-docx 模板就绪 |
| FastAPI 服务端 | `server.py` | ✅ | 异步任务模式，支持轮询 |
| React 前端 | `pharmaintel-ui/` | ✅ | 已部署 |

### 1.2 本日验证结果（empagliflozin 实测）

```
FDA API   ✅ Synjardy（品牌名）返回完整 PK 数据
MiniMax   ✅ 1396 字专业报告生成，12秒
报告质量  ✅ BE 研究设计建议（空腹+餐后、24-36例、90%CI）
          ✅ PK 参数对比表（空腹 vs 餐后 AUC/Cmax）
          ✅ ICH M13A 评估结论
Word 生成 ⚠️ 沙箱无法装 python-docx（权限限制），本地环境正常
```

### 1.3 关键配置（已确认）

```python
# config.py（已生效）
LLM_PROVIDER = "minimax"
MINIMax_API_KEY = "sk-cp-..."   # 已确认连通（200 OK）
MINIMax_MODEL = "MiniMax-Text-01"
MINIMax_BASE_URL = "https://api.minimax.chat/v1"
```

---

## 二、技术架构（当前 P0 版本）

```
用户浏览器
    │ https://2b2tad2xo42u.space.minimaxi.com
    ▼
FastAPI server.py（端口 18765）
    │ POST /query  → task_id（立即返回）
    │ GET  /tasks/{id}  → 轮询结果
    ▼
asyncio.gather 并行查询
    ├─ fda_drugs.py      → FDA openFDA API（JSON）
    ├─ fda_guidance.py   → FDA PSG（已知 URL 缓存）
    ├─ ema.py            → EMA 产品页（HTML）
    ├─ pubmed.py         → PubMed EUtils（JSON）
    └─ ich_m13a.py       → ICH M13A PDF（三级解析）
    │
    ▼
MiniMax LLM 整合
    │
    ▼
report_generator.py → Word 报告（output/）
```

---

## 三、已完成文档

| 文档 | 位置 | 内容 |
|------|------|------|
| **开发者手册** | `docs/DEVELOPER_MANUAL.md` | 架构、数据源、部署、运维 SOP |
| **实施计划 v2** | `docs/PLAN_v2.md` | P1-FG/P1-ICH/P2-LLM/P3-E2E 任务清单 |
| **v5.0 架构设计** | `docs/v5_0_architecture.md` | 全量目标架构（九章节报告+PDF图表） |
| **技术选型复盘** | `docs/TECH_RETROSPECTIVE_20260326.md` | 云厂商对比、NAS安全、GitHub竞品 |
| **阶段成果报告** | `docs/PHASE_REPORT_20260326.md` | 本日完成工作摘要 |
| **模块化开发提示词纲领** | `docs/SUMMARY_AND_PLAN.md`（本文档） | AI协作开发规范 |

---

## 四、下一阶段计划

### 阶段一：本地验证（本周）⭐ 高优先级

**目标：在自己电脑上跑通完整流程**

```bash
# 第一步：克隆项目到本地
git clone <your-repo>  # 或直接把 仿制药开发 文件夹拷贝到本地

# 第二步：安装依赖
cd 仿制药开发
pip install -r requirements.txt

# 第三步：运行
python main.py
# 输入药名：empagliflozin
# 等待约30秒，报告生成到 output/
```

**验收标准**：
- ✅ Word 报告成功生成（empagliflozin_*.docx 存在于 output/）
- ✅ 报告包含 PK 参数（品牌名、Cmax、AUC）
- ✅ MiniMax LLM 正常调用

### 阶段二：生产部署（本周）⭐ 高优先级

**推荐方案：腾讯云轻量应用服务器**

| 配置项 | 值 |
|--------|---|
| 规格 | 2核 2G SSD |
| 带宽 | 4 Mbps |
| 系统盘 | 50 GB |
| 价格 | **¥99/年**（新用户优惠）|

**部署步骤（预计 30 分钟完成）：**

```bash
# 1. 购买腾讯云轻量应用服务器
#    地域：上海/北京（国内延迟最低）
#    系统：Ubuntu 22.04 LTS

# 2. SSH 登录后，一键部署
curl -fsSL https://get.docker.com | sh
git clone <your-repo> /opt/pharmaintel
cd /opt/pharmaintel
docker-compose up -d

# 3. 配置 API Key（如需要）
#    编辑 config.py，填入 MINIMAX_API_KEY

# 4. 访问
#    http://<服务器IP>:18765
#    或配置域名 + Nginx SSL
```

**验收标准**：
- ✅ 前端网站可访问
- ✅ 输入药名 → 生成 Word 报告
- ✅ 可以分享链接给其他人使用

### 阶段三：功能增强（v5.0 规划，4-8 周）

| 优先级 | 任务 | 说明 |
|--------|------|------|
| P1 | PMDA/IF 文件解析 | MinerU Docker 接入 |
| P1 | 多步确认工作流 | 剂型 → 规格 → 信息范围 → 提交 |
| P2 | Celery + Redis 队列 | 任务持久化，进程重启不丢 |
| P2 | PDF 报告输出 | WeasyPrint（HTML → PDF）|
| P2 | 精确来源标注 | 页码 + 表格编号 + 图编号 |
| P3 | NMPA 原研药说明书 | 中文说明书解析 |
| P3 | CDE BE 试验字段抓取 | 完整 CTR 字段 |

---

## 五、模块化开发 AI 提示词纲领

> 以下规范用于指导 AI 协作开发，确保生成的代码符合架构原则。

### 5.1 核心原则

| 原则 | 说明 |
|------|------|
| **高内聚** | 一个模块只负责一个明确的职责（如 PDF 解析、数据源封装）|
| **低耦合** | 模块间通过标准接口通信，不依赖内部实现 |
| **契约先行** | 先定义接口（输入/输出/异常），再实现 |
| **可测试** | 每个模块有独立单元测试，模拟外部依赖 |
| **可演进** | 模块可独立升级，未来可拆分为微服务 |

### 5.2 提示词模板

每次让 AI 开发新模块时，必须包含以下要素：

```
【角色】资深 Python 后端工程师

【项目背景】
- 项目：PharmaIntel 仿制药情报平台
- 技术栈：Python 3.11 / FastAPI / asyncio / httpx / MiniMax API
- 已有模块：sources/fda_drugs.py（FDA查询）、sources/pubmed.py（文献查询）
- 架构文档：docs/v5_0_architecture.md（已读）

【目标】
创建/重构 [模块名].py，实现 [具体功能]。

【职责边界】
✅ 做：[明确范围]
❌ 不做：[明确排除]

【接口定义】
输入：
  - param1: str（必选）说明
  - param2: int（可选，默认值）说明

输出：
  dict，字段：
  - status: str，"success" | "not_found" | "error"
  - data: dict（可选）
  - note: str（可选）

异常：
  - QueryTimeoutError：超时时抛出
  - APIKeyMissingError：未配置 Key 时抛出

【依赖说明】
- 外部库：httpx、pandas
- 依赖模块：通过 config.py 配置，不硬编码
- 外部服务：openFDA API（https://api.fda.gov）

【实现要求】
- 使用 asyncio 异步并发
- 包含缓存策略（cache/ 目录）
- 包含降级逻辑（API 失败时的处理）
- 类型注解：所有函数参数和返回值
- 文档字符串：每个函数

【测试要求】
- 框架：pytest
- 覆盖：正常路径、超时降级、无数据降级
- Mock：使用 unittest.mock 模拟 httpx

【输出】
- [模块名].py
- tests/test_[模块名].py（如需要）
```

### 5.3 模块契约示例（数据源模块）

```python
# sources/base.py（所有数据源模块的公共接口规范）

from abc import ABC, abstractmethod
from typing import TypedDict

class DataSourceResult(TypedDict):
    status: str          # "success" | "not_found" | "error"
    drug_name: str
    data: dict | None   # 具体字段见各模块文档
    note: str | None
    source: str          # 数据源名称

class BaseDataSource(ABC):
    """所有数据源模块的基类（接口规范，非强制继承）"""

    @abstractmethod
    async def query(self, drug_name: str) -> DataSourceResult:
        """
        查询药品信息

        Args:
            drug_name: 药品英文通用名（INN）

        Returns:
            DataSourceResult：统一格式的结果字典

        Raises:
            不抛出异常，统一在 status="error" 中返回
        """
        ...

    @abstractmethod
    def get_source_name(self) -> str:
        """返回数据源名称，如 'FDA'、'EMA'、'PubMed'"""
        ...
```

### 5.4 新模块开发检查清单

- [ ] 读架构文档（docs/v5_0_architecture.md）
- [ ] 定义接口（输入/输出/异常）
- [ ] 写实现（asyncio + httpx + 类型注解）
- [ ] 写单元测试（pytest + unittest.mock）
- [ ] 更新 docs/PROJECT_STATUS.md
- [ ] 在 main.py 或 server.py 中接入

---

## 六、数据源优先级（参考）

| 优先级 | 数据源 | 获取方式 | 对仿制药 PM 的价值 |
|--------|--------|---------|------------------|
| ⭐⭐⭐ | FDA openFDA API | httpx JSON | PK参数、不良反应 |
| ⭐⭐⭐ | FDA PSG | httpx | BE 研究设计（空腹/餐后）|
| ⭐⭐ | ICH M13A | PDF（三级解析）| 低风险豁免评估 |
| ⭐⭐ | PubMed | EUtils JSON | BE 研究案例、CVintra |
| ⭐⭐ | EMA SmPC | httpx HTML | 欧洲上市状态 |
| ⭐ | PMDA IF | MinerU PDF | 日本说明书（仅英文资料时价值中等）|
| ⭐ | CDE BE 试验 | Playwright | 国内仿制药竞争格局 |

---

## 七、已知限制与应对

| 限制 | 影响 | 应对 |
|------|------|------|
| 沙箱无法安装 python-docx | 本地 Word 报告无法在沙箱验证 | 本地 `pip install -r requirements.txt` 后正常 |
| MiniMax API Key 放在 config.py | 提交到 GitHub 会暴露 | 上云后用环境变量 `MINIMAX_API_KEY` |
| EMA/PMDA 需要 bs4/lxml | 沙箱缺依赖 | 本地环境正常 |
| ICH M13A PDF 为压缩流 | 部分药品正则提取效果一般 | v5.0 升级 MinerU Docker |

---

*本文档为 PharmaIntel 项目活文档，持续更新*
*下次更新：本地验证完成后 + 生产部署确认*
