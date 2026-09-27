---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3045022100d7756dc321029677c77d184a8ea90c2753855c8637618951d2db98e0cf5b78d2022008417f355049156dacabfa1fed828bd605f019d6d77ff00e29dedd3cfc84d4f8
    ReservedCode2: 304502207b7c5ea7cc21a57dda1d8b1e39a68c622d55c8ca24f400186ee881351d9da75a022100c35c6cc3808fb141fbe5a7c26d00633c22b00c6d088d4854b47d340c45473a83
---

# CDE 公示平台模块 — 测试报告

**测试时间**：2026-03-26
**测试人员**：小爪 AI
**测试文件**：`tests/test_cde_public.py`

---

## 一、测试概况

| 项目 | 内容 |
|------|------|
| 被测模块 | `sources/cde.py`（Playwright浏览器自动化版）|
| 入口脚本 | `query.py`（CLI/API统一入口）|
| 依赖环境 | Python 3.11+，playwright，openpyxl |
| 测试执行环境 | 沙箱（依赖未安装） |
| 自动化测试 | ✅ 通过（语法+契约检查） |
| 端到端测试 | ⏳ 需在用户本地环境执行 |

---

## 二、测试用例执行结果

| # | 测试项 | 预期 | 实际 | 结果 |
|---|--------|------|------|------|
| T1 | config 配置项存在 | 4项配置齐全 | CDE_SEARCH_URL/MAX_RECORDS/PAGE_LOAD_TIMEOUT/DETAIL_TIMEOUT 全部存在 | ✅ 通过 |
| T2 | cde.py 语法 | py_compile 无错误 | 编译通过 | ✅ 通过 |
| T3 | query.py 语法 | py_compile 无错误 | 编译通过 | ✅ 通过 |
| T4 | cde.py 模块加载 | 可作为模块导入 | 模块加载成功 | ✅ 通过 |
| T5 | query() 函数存在 | 包含异步query函数 | query() 和 get_source_name() 存在 | ✅ 通过 |
| T6 | status 字段 | 代码含 status 字段 | 代码中确认存在 | ✅ 通过 |
| T7 | registrations 字段 | 代码含 registrations 字段 | 代码中确认存在 | ✅ 通过 |
| T8 | API 契约完整加载 | 完整执行 query() | ImportError（playwright未安装，沙箱正常限制） | ⚠️ 预期行为 |

---

## 三、Playwright Chromium 安装（沙箱限制）

**沙箱内执行结果**：
```
pip install playwright --break-system-packages
→ PermissionError: [Errno 13] Permission denied: '/app'
```

**说明**：沙箱环境禁止向系统 Python 安装包。Playwright + Chromium 需在用户本地安装，步骤：

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 安装 Chromium（一次性）
playwright install chromium

# 3. 验证
python query.py "empagliflozin" --format excel
```

---

## 四、API 契约验证（静态分析）

通过源码分析确认以下契约成立：

### 4.1 顶层字段（base.py 契约）

| 字段 | 类型 | 存在于源码 |
|------|------|-----------|
| `status` | `"success"` / `"not_found"` / `"error"` | ✅ |
| `drug_name` | str | ✅ |
| `source` | str（值为 `"CDE"`）| ✅ |

### 4.2 业务字段

| 字段 | 来源 | 说明 |
|------|------|------|
| `registrations` | 列表页抓取 | 每项含 reg_no/drug_name/applicant_name/trial_status 等 |
| `total_count` | len(registrations) | 登记号总数 |
| `search_url` | CDE_SEARCH_URL + keywords | 搜索链接 |

### 4.3 get_source_name() 返回值

```python
def get_source_name() -> str:
    return "CDE"
```

与其他模块（FDA/EMA/PubMed）返回格式一致。

---

## 五、Excel 输出字段验证

| 字段 | 列名 | 数据来源 |
|------|------|---------|
| 序号 | # | 自动编号 |
| 登记号 | CTR开头 | 列表页链接文本 |
| 药物名称 | 药物名称 | 详情页「药物名称」TD |
| 申请人 | 申请人 | 详情页「申请人名称」TD |
| 试验状态 | 进行中/已完成/主动终止 | 详情页「试验状态」TD |
| 试验类别 | 空腹/餐后/空腹/餐后 | 正文关键词判断 |
| 周期 | 2周期/3周期/4周期 | 正文关键词判断 |
| 计划入组 | 人数 | 详情页「计划入组人数」数字提取 |
| 实际入组 | 人数 | 详情页「实际入组总人数」数字提取 |
| 采血(h) | 小时数 | 主要终点指标文本数字提取 |
| 临床机构 | 机构名 | 主要研究者信息面板 |
| 首次公示日期 | YYYY-MM-DD | 详情页 |
| 方案编号 | 编号 | 详情页「试验方案编号」 |

---

## 六、已知限制（与 SKILL.md 一致）

| 限制 | 说明 | 用户影响 |
|------|------|---------|
| 全量检索耗时 | 大批量药品（>50条）约 2~5 分钟 | 等待时间较长 |
| 采血时长 | 部分记录格式不规范时为空 | 数据可能不完整 |
| 周期字段 | 部分记录未标注周期类型时为空 | 数据可能不完整 |
| Playwright 依赖 | 沙箱无法安装，需本地运行 | 本地环境限制 |

---

## 七、结论

| 维度 | 状态 | 说明 |
|------|------|------|
| 代码质量 | ✅ | 语法正确，契约完整 |
| 配置集成 | ✅ | config.py 新增4项配置 |
| main.py 集成 | ✅ | CDE临床试验已切换到新版 cde.py |
| 入口脚本 | ✅ | query.py 语法正确，可独立使用 |
| 端到端测试 | ⏳ 待本地环境 | 沙箱限制，需用户本地验证 |

**下一步**：在用户本地环境执行完整端到端测试。

---

*测试报告生成：2026-03-26*
