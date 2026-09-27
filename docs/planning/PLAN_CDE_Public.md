---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 3046022100cf91b43b791c57c40846d0690f473fdd927e69450d26f2d6ffa5ebc17530b91b022100aaedc7f42601138e823ca4a34a5a42158b7832edb4ad5de809a03d9387397934
    ReservedCode2: 304602210089f48f894d4f44ad6cec6165860b81fd03e1514c469db144c25018580a2901dd022100d6c57d2fb3150e2fc3e3196a869c2442800e37fb8d7066a152e262ffbccf6e78
---

# CDE 公示平台查询模块 — 开发计划

**编制时间**：2026-03-26
**阶段**：Phase CDE-Pub

---

## 一、目标

将用户提供的 `public-disclosure-query` 包（Playwright 浏览器自动化版 CDE 临床试验抓取）集成到 PharmaIntel 项目，替换原有的 `cde_pub.py`（httpx 降级版），实现：

1. **全量抓取** CDE 药物临床试验公示平台的 BE 试验登记信息（CTR号、试验状态、空腹/餐后、入组人数、采血时长等）
2. **Excel/CSV/JSON/Markdown** 四种输出格式
3. **CLI + API 双入口**
4. 集成到现有 `main.py` 12源并行查询流程

---

## 二、预期效果

### 2.1 功能预期

| 功能 | 预期 | 验收标准 |
|------|------|---------|
| CTR登记号全量抓取 | 输入药品名 → 返回全部CTR编号 | 列表页所有CTR链接被抓取 |
| 详情页字段解析 | 试验类别/周期/入组/采血等字段正确提取 | 与CDE网站数据对比一致 |
| 多格式输出 | Excel（默认）/CSV/JSON/Markdown | 四个文件都能生成且内容完整 |
| Excel样式 | 深蓝表头、冻结首行、隔行淡蓝、进行中绿色 | 打开文件验证样式 |
| CLI入口 | `python query.py "药品名"` 直接生成文件 | 命令执行成功，文件存在 |
| API入口 | `await cde.query(drug_name)` 返回dict | status/drug_name/source三顶层字段存在 |
| 飞书上传 | `--feishu` 参数上传云盘并返回链接 | 返回feishu_file_token非空 |
| 并行集成 | 加入main.py的asyncio.gather | 不因CDE拖累其他源 |

### 2.2 字段解析预期

| 字段 | 解析来源 | 预期 |
|------|---------|------|
| reg_no | 列表页链接文本 | CTR开头，全数字 |
| drug_name | 详情页「药物名称」TD | 原始药品名，可能含曾用名 |
| applicant_name | 详情页「申请人名称」 | 申办方公司名 |
| trial_status | 详情页「试验状态」 | 进行中/已完成/主动终止 |
| trial_category | 正文关键词判断 | 空腹/餐后/空腹/餐后 |
| period | 正文关键词判断 | 2周期/3周期/4周期 |
| planned_enrollment | 「计划入组人数」数字提取 | 纯数字字符串 |
| actual_enrollment | 「实际入组总人数」数字提取 | 纯数字字符串 |
| blood_sampling_duration | 主要终点指标文本中提取 | 纯数字（小时） |
| clinical_institution | 主要研究者信息面板 | "；"分隔的多个机构名 |
| first_public_date | 「首次公示信息日期」 | YYYY-MM-DD格式 |
| protocol_no | 「试验方案编号」 | 原始编号字符串 |

---

## 三、工作分解

### Step 1：合并配置文件
- 文件：`config.py`
- 读取包内的 `pharma_intel/config.py`，将新增配置项合并到项目 `config.py`
- 新增项：
  - `CDE_SEARCH_URL`
  - `CDE_MAX_RECORDS`（默认None=全量）
  - `CDE_PAGE_LOAD_TIMEOUT`（默认20000ms）
  - `CDE_DETAIL_TIMEOUT`（默认20000ms）

### Step 2：替换/部署核心模块
- 覆盖：`sources/cde.py`（全新Playwright版）
- 保留：`sources/cde_pub.py` → 备份到 `_backup_20260326/sources/cde_pub.py` 后再覆盖
- 保留：`sources/cde_yzxpj.py`（不变）
- 保留：`sources/cde_reflisted.py`（不变）

### Step 3：安装依赖
- 读取包内 `requirements.txt`，合并到项目 `requirements.txt`
- 新增依赖：`playwright`、`openpyxl`
- 执行安装（沙箱环境）：`pip install playwright openpyxl`

### Step 4：部署入口脚本
- 新文件：`/workspace/仿制药开发/query.py`（CLI/API统一入口，对应包内 `query.py`）
- 路径调整：去掉 `scripts/` 前缀层，直接放在项目根目录
- 输出目录沿用已有的 `output/`

### Step 5：安装 Playwright Chromium
- 执行：`playwright install chromium`
- 沙箱可能权限受限，失败则记录并提供手动安装说明

### Step 6：更新 main.py 集成
- 在 `main.py` 的 Step1（数据获取）中加入 CDE 源的并行调用
- `asyncio.gather` 增加 `sources.cde.query(drug)`
- CDE 排在最后（耗时最长），设置较短超时避免阻塞整体

### Step 7：更新 sources/__init__.py
- 确认 `cde` 模块被正确导出
- 不影响其他已有模块的导出状态

---

## 四、测试计划

### 4.1 测试药品（3个，覆盖不同规模）

| 药品 | 预期登记号规模 | 测试目的 |
|------|--------------|---------|
| empagliflozin（恩格列净） | 少量（5~20条） | 快速验证基本流程 |
| metformin（二甲双胍） | 中量（20~80条） | 验证翻页和并发详情抓取 |
| 艾拉莫德片 | 大量（50~100条） | 验证大批量稳定性和超时控制 |

### 4.2 测试场景

| 场景 | 执行方式 | 验收标准 |
|------|---------|---------|
| CLI全量Excel | `python query.py "empagliflozin"` | 文件生成、内容>0行、字段完整 |
| CLI指定CSV | `python query.py "empagliflozin" --format csv` | 文件生成、字段名含中文表头 |
| CLI最大记录数 | `python query.py "empagliflozin" --max 5` | 输出≤5条 |
| API调用 | `await sources.cde.query("empagliflozin")` | 返回dict含三顶层字段 |
| 列表页翻页 | 药品>10条登记号 | 能翻到第2页并继续抓取 |
| 详情页字段 | 每条记录的字段 | drug_name、applicant_name非空 |
| 浏览器异常降级 | 沙箱chromium安装失败 | 优雅报错，status="error" |
| main.py集成 | 执行main.py输入 empagliflozin | CDE模块返回结果汇入最终报告 |

### 4.3 测试执行

```bash
# 1. CLI基础验证（empagliflozin，预期少量，快速）
python query.py "empagliflozin" --format excel

# 2. CSV格式验证
python query.py "empagliflozin" --format csv

# 3. 最大记录数验证
python query.py "empagliflozin" --format excel --max 3

# 4. API契约验证（Python交互）
python -c "
import asyncio
import sys
sys.path.insert(0, '/workspace/仿制药开发')
from sources import cde
async def test():
    r = await cde.query('empagliflozin')
    print('status:', r.get('status'))
    print('drug_name:', r.get('drug_name'))
    print('source:', r.get('source'))
    print('keys:', list(r.keys()))
asyncio.run(test())
"

# 5. 字段完整性验证
python -c "
import asyncio, sys
sys.path.insert(0, '/workspace/仿制药开发')
from sources import cde
async def test():
    r = await cde.query('empagliflozin')
    regs = r.get('registrations', [])
    if regs:
        print('字段:', list(regs[0].keys()))
asyncio.run(test())
"

# 6. main.py集成验证（输入 empagliflozin，检查输出）
# （main.py交互式，需记录式执行）
```

---

## 五、验收标准

### 必须通过（Must Pass）

- [ ] `python query.py "empagliflozin" --format excel` 执行成功，文件生成
- [ ] Excel文件打开后有数据（>0行），表头与字段一致
- [ ] API调用 `cde.query()` 返回结果含 `status`、`drug_name`、`source` 三个顶层字段
- [ ] `cde.py` 的 `source` 返回值为 `"CDE"`（与其他模块一致）
- [ ] Playwright Chromium 启动无崩溃（即便权限报错也为预期降级）
- [ ] `main.py` 并行流程不因CDE模块而整体失败

### 期望通过（Should Pass）

- [ ] CSV/Markdown/JSON格式均正常生成
- [ ] `trial_category`（空腹/餐后）能正确识别
- [ ] `period`（周期）能正确识别
- [ ] `--max` 参数生效，输出条数不超过设定值

---

## 六、输出文件清单

| 文件 | 操作 |
|------|------|
| `config.py` | 合并新增配置项 |
| `sources/cde.py` | 覆盖部署新模块 |
| `sources/cde_pub.py` | 备份到 `_backup_20260326/` 后覆盖 |
| `query.py` | 新增（项目根目录） |
| `requirements.txt` | 合并新增依赖 |
| `main.py` | 更新集成代码 |
| `sources/__init__.py` | 确认导出正确 |

---

*计划版本：v1.0 | 编制：2026-03-26*
