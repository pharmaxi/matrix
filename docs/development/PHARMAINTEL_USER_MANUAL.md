# PharmaIntel 仿制药情报平台 — 用户操作手册

> **版本**：v2.7
> **日期**：2026-03-31
> **对象**：仿制药研发人员、临床项目经理

---

## 目录

1. [系统概述](#一系统概述)
2. [快速开始指南](#二快速开始指南)
3. [功能模块说明](#三功能模块说明)
4. [操作步骤详解](#四操作步骤详解)
5. [输出报告说明](#五输出报告说明)
6. [常见问题](#六常见问题)

---

## 一、系统概述

### 1.1 平台简介

PharmaIntel 是一个专业的仿制药情报查询平台，整合了全球 12 个权威药品数据源，为仿制药研发提供全面的药品信息查询和分析服务。

**核心价值**：

| 传统方式 | PharmaIntel |
|---------|-------------|
| 手动查询 7+ 个网站 | 一键查询 12 个数据源 |
| 耗时 3-7 天 | 约 2 分钟完成 |
| 数据分散难整理 | 自动生成 Word 报告 |
| 来源追溯困难 | 所有数据附 URL 可追溯 |

### 1.2 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      【前端界面】                            │
│              输入药名 → 查看结果 → 下载报告                   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                      【后端服务】                            │
│                                                             │
│   ┌─────────────────────────────────────────────────┐      │
│   │         数据获取层（12个数据源并行）              │      │
│   │                                                  │      │
│   │   FDA openFDA ──▶ PK参数、批准信息              │      │
│   │   FDA PSG ──────▶ BE研究指南                    │      │
│   │   CDE临床试验 ──▶ 国内竞争试验数量              │      │
│   │   CDE参比制剂 ──▶ 原研规格、持证商              │      │
│   │   EMA ─────────▶ 欧洲上市信息                   │      │
│   │   PubMed ──────▶ 最新文献                       │      │
│   │   ICH M13A ────▶ BCS低风险豁免评估             │      │
│   │   PMDA ────────▶ 日本药品信息                   │      │
│   │   DailyMed ────▶ 药品说明书                     │      │
│   │   FDA Review ──▶ 审评报告                       │      │
│   │   NMPA ────────▶ 中国药监局数据                 │      │
│   │   CDE一致性评价 ─▶ 审评进度                     │      │
│   └─────────────────────────────────────────────────┘      │
│                         │                                   │
│                         ▼                                   │
│                   【LLM整合层】                              │
│                   合成连贯报告                               │
│                         │                                   │
│                         ▼                                   │
│                   【报告生成层】                             │
│                   Word报告 + 原始数据包                      │
└─────────────────────────────────────────────────────────────┘
```

### 1.3 功能边界

**能做**：
- 12 个数据源并行查询
- 自动生成专业 Word 报告
- PDF 文档自动解析
- 剂型和规格智能验证
- INN 名称自动映射
- Excel 格式数据导出

**不能做**：
- 实时监控告警
- 中文药品名自动翻译
- CDE 网站结构变化时自动适应
- 国内网络无法访问 CDE 时的替代方案

---

## 二、快速开始指南

### 2.1 环境要求

| 要求 | 说明 | 检查方法 |
|------|------|----------|
| Python | 3.11 或更高 | `python --version` |
| pip | 最新版本 | `pip --version` |
| 网络 | 能访问外网 | 能打开 api.fda.gov |
| 硬盘 | 2GB 空余 | - |

### 2.2 安装步骤

**步骤 1：进入项目目录**

```bash
cd d:\agent\0.PharmaIntel
```

**步骤 2：安装依赖**

```bash
pip install -r requirements.txt
```

**步骤 3：安装浏览器（CDE 模块需要）**

```bash
playwright install chromium
```

**步骤 4：配置 API Key**

编辑 `.env` 文件，填入 LLM API Key：

```env
MINIMAX_API_KEY=your_api_key_here
# 或
OPENAI_API_KEY=your_api_key_here
```

**步骤 5：验证安装**

```bash
python query.py "metformin" --format excel
```

看到「Excel 已保存」即表示安装成功。

### 2.3 三种使用方式

#### 方式一：Web 界面（推荐）

```bash
# 启动后端服务
python server.py

# 访问 http://localhost:18765
```

#### 方式二：命令行

```bash
# 完整流程，生成 Word 报告
python main.py
# → 输入药名：metformin
# → 等待 2-3 分钟
# → output/ 目录查看报告

# 仅查询 CDE，生成 Excel
python query.py "metformin" --format excel
```

#### 方式三：Docker 部署

```bash
# 配置环境变量
cp .env.example .env

# 一键启动
docker-compose up -d --build

# 访问 http://localhost
```

---

## 三、功能模块说明

### 3.1 数据源一览

| # | 数据源 | 功能 | 状态 | 临床价值 |
|---|--------|------|------|----------|
| 1 | FDA openFDA | PK 参数、批准信息 | ✅ | ★★★★★ |
| 2 | FDA PSG | BE 研究指南 | ✅ | ★★★★★ |
| 3 | CDE 临床试验 | 国内竞争试验 | ✅ | ★★★★☆ |
| 4 | CDE 参比制剂 | 原研规格、持证商 | ✅ | ★★★★☆ |
| 5 | EMA | 欧洲上市信息 | ✅ | ★★★☆☆ |
| 6 | PubMed | 最新文献 | ✅ | ★★★☆☆ |
| 7 | ICH M13A | BCS 低风险豁免 | ✅ | ★★★★☆ |
| 8 | PMDA | 日本药品信息 | ⚠️ | ★★☆☆☆ |
| 9 | NMPA | 中国药监局 | ⚠️ | ★★☆☆☆ |
| 10 | FDA Review | 审评报告 | ✅ | ★★★☆☆ |
| 11 | DailyMed | 药品说明书 | ✅ | ★★★☆☆ |
| 12 | CDE 一致性评价 | 审评进度 | ⚠️ | ★★★☆☆ |

> ✅ = 完全可用 | ⚠️ = 可用但有限制

### 3.2 核心模块详解

#### 3.2.1 FDA openFDA（最核心）

**功能**：获取 FDA 上市药品的 PK 参数

**返回字段**：
- 品牌名（Brand Name）
- 通用名（Generic Name）
- 申请方（Manufacturer）
- NDA 号码
- PK 参数：Cmax、AUC、tmax、t½、生物利用度、蛋白结合率

**示例**：查询 `empagliflozin`
- 品牌名：JARDIANCE
- NDA：NDA202293
- Cmax：687 ng/mL
- tmax：1.5h
- t½：7h
- 生物利用度：84%

#### 3.2.2 FDA PSG（BE 设计核心）

**功能**：获取 FDA 发布的仿制药 BE 研究指南

**返回字段**：
- 是否有 PSG 记录
- PSG PDF 下载链接
- BE 研究建议（空腹/餐后、周期数、入组人数）

**重要性**：做仿制药必须参考 FDA PSG，监管机构认可此指南。

#### 3.2.3 CDE 临床试验（竞争分析）

**功能**：查询中国正在进行的 BE 试验

**返回字段**：
- 登记号（CTR 号）
- 药物名称
- 申办方
- 试验状态（进行中/已完成/主动终止）
- 试验类型（空腹/餐后/空腹+餐后）
- 周期数
- 计划入组人数
- 临床试验机构

**输出格式**：Excel（推荐）、CSV、JSON、Markdown

#### 3.2.4 CDE 参比制剂

**功能**：查询 NMPA 发布的仿制药参比制剂目录

**三源架构**：
- drugfuture.com — 美国橙皮书/国际公认同种药品
- db.yaozh.com — 中国参比制剂目录
- 内置缓存 — 已知品种备份

**返回字段**：
- 药品名称（中英文）
- 规格
- 剂型
- 持证商（原研厂家）
- 审批状态
- 获批批次

#### 3.2.5 EMA（欧洲药品）

**功能**：获取 EMA 欧洲药品管理局 EPAR 产品信息

**返回字段**：
- 产品名称
- INN 名称
- 持证商
- 适应症
- SmPC PDF 下载链接
- PK 参数（PDF 解析后）

#### 3.2.6 PubMed 文献

**功能**：检索 BE 相关最新文献

**返回字段**：
- 文献标题
- 发表年份
- 期刊名称
- PMID
- DOI

### 3.3 剂型与规格验证

系统支持 26 种标准化剂型：

| 类别 | 剂型 |
|------|------|
| 口服固体制剂 | 片剂、薄膜衣片、缓释片、控释片、肠溶片、分散片、口崩片、胶囊剂、缓释胶囊、颗粒剂、散剂 |
| 口服液体制剂 | 糖浆剂、口服溶液、口服混悬液 |
| 注射剂 | 注射剂、注射用冻干粉、注射液 |
| 外用制剂 | 软膏剂、乳膏剂、凝胶剂、贴剂、滴眼剂、眼膏剂 |
| 吸入制剂 | 鼻喷剂、吸入剂、雾化吸入溶液 |
| 其他 | 栓剂 |

**规格格式**：数值 + 单位（如 30mg、10ml、5mg/ml）

---

## 四、操作步骤详解

### 4.1 Web 界面操作

#### 步骤 1：启动服务

```bash
python server.py
```

看到以下输出表示启动成功：

```
╔══════════════════════════════════════════════════════╗
║  PharmaIntel HTTP API                               ║
║  本地访问：http://localhost:18765                    ║
╚══════════════════════════════════════════════════════╝
```

#### 步骤 2：访问界面

打开浏览器，访问 `http://localhost:18765`

#### 步骤 3：输入查询信息

1. **药品名称**：输入药品通用名（INN），如 `metformin`、`empagliflozin`
2. **剂型**：选择或输入剂型，如 `片剂`、`缓释片`
3. **规格**：输入规格，如 `500mg`、`30mg`

#### 步骤 4：提交查询

点击「查询」按钮，系统开始并行查询 12 个数据源。

#### 步骤 5：查看结果

- 实时显示各数据源查询进度
- 查询完成后显示报告预览
- 点击「下载报告」获取 Word 文件

### 4.2 命令行操作

#### 完整查询流程

```bash
python main.py
```

按提示输入药品名称，等待 2-3 分钟，报告自动保存到 `output/` 目录。

#### 仅查询 CDE

```bash
# 默认 Excel 格式
python query.py "metformin"

# 指定格式
python query.py "metformin" --format csv
python query.py "metformin" --format json
python query.py "metformin" --format markdown

# 限制记录数（调试用）
python query.py "metformin" --max 20
```

### 4.3 API 接口调用

#### 提交查询任务

```bash
curl -X POST http://localhost:18765/query \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "metformin"}'
```

返回：

```json
{
  "task_id": "abc12345",
  "status": "PENDING",
  "message": "任务已创建"
}
```

#### 查询任务状态

```bash
curl http://localhost:18765/tasks/abc12345
```

#### 下载报告

```bash
curl http://localhost:18765/tasks/abc12345/report -o report.docx
```

---

## 五、输出报告说明

### 5.1 报告结构

生成的 Word 报告采用八章节标准结构：

```
1. 参比制剂及各国上市情况
   ├── 基本信息
   ├── CDE 参比制剂信息
   └── 各国上市状态

2. 原研说明书信息
   ├── 适应症
   ├── 用法用量
   └── 药代动力学参数

3. 中国 BE 试验信息汇总
   └── CDE 公示平台数据

4. 指导原则
   └── FDA PSG 信息

5. 原研审评资料
   ├── FDA Review
   ├── EMA SmPC EPAR
   └── PMDA IF 文件

6. 文献数据
   ├── BCS 分类评估
   └── PubMed 文献

7. 安全性信息
   ├── 黑框警告
   ├── 禁忌症
   ├── 药物相互作用
   └── 不良反应

8. 参考文献
   └── 数据来源汇总
```

### 5.2 输出文件说明

每次查询生成一个独立目录：`output/{药品名}_{时间戳}/`

| 文件 | 说明 |
|------|------|
| `report.docx` | Word 报告（人阅读版） |
| `sources.zip` | 所有原始资料压缩包 |
| `README.txt` | 文件说明 |

**sources.zip 内容**：

| 文件 | 说明 |
|------|------|
| `fda_drugs.json` | FDA openFDA API 原始响应 |
| `fda_guidance.json` | FDA PSG 响应 |
| `ema.json` | EMA EPAR 响应 |
| `pubmed.json` | PubMed 文献响应 |
| `cde_trials.json` | CDE 临床试验数据 |
| `ich_m13a.json` | ICH M13A 响应 |
| `*.pdf` | 各数据源 PDF 文件 |
| `sources.json` | URL 与本地路径对照表 |

### 5.3 PK 参数对比表

报告中的 PK 参数表格式：

| PK 参数 | FDA Label（美国） | EMA SmPC（欧洲） | 数据来源 | 置信度 |
|---------|-------------------|------------------|----------|--------|
| Cmax | 687 ng/mL | 687 ng/mL | FDA + EMA | ✅ 高（一致） |
| AUC | — | — | — | ❌ 无数据 |
| tmax | 1.5 h | 1.5 h | FDA + EMA | ✅ 高（一致） |
| t½ | 7 h | 7 h | FDA + EMA | ✅ 高（一致） |

**置信度说明**：
- ✅ 高：官方说明书原文
- ⚠️ 中：Review/文献数据
- ❌ 低：需人工核实

---

## 六、常见问题

### 6.1 安装问题

**Q: `pip install -r requirements.txt` 报错？**

A: 尝试以下步骤：
1. 升级 pip：`pip install --upgrade pip`
2. 使用国内镜像：`pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`

**Q: `playwright install chromium` 失败？**

A: CDE 模块需要 Chromium 浏览器。如果安装失败，可以：
1. 手动下载 Chromium
2. 或使用 `--format csv` 替代 Excel 输出

### 6.2 查询问题

**Q: 查询超时怎么办？**

A: 可能原因：
1. 网络问题 — 检查是否能访问 api.fda.gov
2. CDE 网站响应慢 — 正常情况，CDE 查询需要 2-5 分钟
3. 并发查询过多 — 等待片刻后重试

**Q: 某些数据源返回「未找到」？**

A: 正常情况，可能原因：
1. 该药品在该数据源确实没有记录
2. 药品名称拼写问题 — 尝试使用 INN 名称
3. EMA 仅包含集中审批药品

### 6.3 报告问题

**Q: 报告打开是乱码？**

A: Windows 系统需要安装中文字体：
1. 下载并安装「微软雅黑」字体
2. 或使用 WPS Office 打开

**Q: PDF 解析失败？**

A: 可能原因：
1. PDF 为扫描版（无文本层）
2. 网络问题导致下载失败
3. PDF 格式特殊

解决方法：手动下载 PDF 并查阅。

---

## 附录：术语解释

| 术语 | 解释 |
|------|------|
| BE | 生物等效性（Bioequivalence），仿制药必须证明与原研药等效 |
| PK 参数 | 药代动力学参数：Cmax、AUC、t½ 等 |
| PSG | Product-Specific Guidance，FDA 发布的仿制药 BE 研究指南 |
| CTR 号 | Clinical Trial Registry，临床试验登记号 |
| NDA | New Drug Application，FDA 新药批准文号 |
| ANDA | Abbreviated NDA，仿制药申请 |
| BCS | Biopharmaceutics Classification System，药物分类系统 |
| INN | International Nonproprietary Name，国际通用名 |
| EPAR | European Public Assessment Report，欧洲公众评估报告 |
| SmPC | Summary of Product Characteristics，产品特性概要 |

---

*手册版本：v2.7 | 最后更新：2026-03-31*
*维护者：PharmaIntel 项目组*
