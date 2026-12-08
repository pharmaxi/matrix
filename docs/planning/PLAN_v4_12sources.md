---
AIGC:
    ContentProducer: Minimax Agent AI
    ContentPropagator: Minimax Agent AI
    Label: AIGC
    ProduceID: "00000000000000000000000000000000"
    PropagateID: "00000000000000000000000000000000"
    ReservedCode1: 304502210092ee1ee9712195642809c617d0e19f16c16891176f3c78fd7fd3560eb816d9e002203da2b58edc45c0b4ee519888419418cdb5dc897966d3a14a009fc260d08181ca
    ReservedCode2: 3045022100993877e5caf15c6ed177c1e60a89f8c8c7b75b8dbebc4349fc81579041c80b0e022068e36592505e7d96463fe7488771f584c20af5fb029a5c3c60e02668067da52f
---

# PharmaIntel 12数据源 4步开发计划 v4.0

> 整理日期：2026-03-26  
> 数据源探针完成，基于实际 URL 确认

---

## 一、12个数据源总览

```
Step 1  仿制药参比制剂目录
         → cde_reflisted.py（⭐ NEW）

Step 2  多国药监局数据（并行）
         ├─ fda_drugs.py      → FDA Label API（NDA优先+品牌名补搜 ✅）
         ├─ fda_guidance.py   → FDA PSG ✅
         ├─ cde_pub.py        → chinadrugtrials.org.cn（⭐ NEW）
         ├─ ema.py            → EMA ✅
         ├─ pmda.py            → PMDA ✅
         └─ nmpa.py            → NMPA ✅

Step 3  药审数据（并行）
         ├─ fda_review.py     → FDA Clinical Pharmacology API ✅
         └─ cde_yzxpj.py      → cde.org.cn/yzxpj（⭐ 重写）

Step 4  文献/说明（并行）
         ├─ pubmed.py         → PubMed EUtils ✅
         ├─ ich_m13a.py        → ICH M13A PDF ✅
         └─ dailymed.py        → DailyMed ✅
```

---

## 二、各数据源详情

### Step 1：仿制药参比制剂目录（cde_reflisted.py）

**数据源**：NMPA 官网通告附件（Word/PDF）

| 信息 | 说明 |
|------|------|
| URL | `https://www.nmpa.gov.cn/yaopin/ypggtg/ypqtggtg/` + 每批通告 |
| 最新批次 | 第102批（2025年，腾讯新闻确认） |
| 附件格式 | Word (.docx)，列：序号/药品通用名/英文名/商品名/规格/剂型/持证商/备注 |
| 更新频率 | 不定期（NMPA 通告） |

**字段结构**：

| 字段 | 说明 |
|------|------|
| `drug_name` | 药品通用名称（中/英文） |
| `english_name` | 英文名称 |
| `brand_name` | 商品名 |
| `specification` | 规格 |
| `dosage_form` | 剂型（片剂/注射剂/胶囊剂等） |
| `marketing_holder` | 持证商（原研进口/原研地产） |
| `notes` | 备注（原研进口/增补/调出等） |
| `batch` | 批次（第一批/第二批/...） |
| `nmpa_url` | NMPA 通告原文 URL |
| `is_reference` | 是否为参比制剂（是） |

**接口设计**：

```python
async def query(drug_name: str) -> DataSourceResult:
    """
    搜索仿制药参比制剂目录。

    策略：
      1. 内存缓存（已加载的批次数据）
      2. 药品名称关键词匹配（支持中/英文）
      3. 返回：参比制剂列表 + 所在批次 + NMPA URL
    """
```

**实现说明**：
- 启动时加载本地缓存的参比制剂数据（`data/reflisted_cache.json`）
- 支持按药品名搜索，返回所有匹配批次
- 字段：`status` / `drug_name` / `source: "NMPA参比制剂目录"` / `products[]`

---

### Step 2：新增 cde_pub.py（中国临 床试验公示平台）

**数据源**：`https://www.chinadrugtrials.org.cn`

| 信息 | 说明 |
|------|------|
| 入口 | 首页 → "试验登记" 或 "备案平台" |
| 搜索字段 | 药品名称（模糊）/ 申办方 / 试验机构 |
| 返回 | 试验题目 / 药品名 / 适应症 / 申办方 / 试验状态 |

**接口设计**：

```python
async def query(drug_name: str) -> DataSourceResult:
    """
    查询中国临床试验登记与信息公示平台（chinadrugtrials）。

    搜索方式：POST 表单
      https://www.chinadrugtrials.org.cn/clinicaltrials.prosearch.dhtml
      参数：drug_name=药品名

    返回字段：
      status: "success" | "not_found" | "error"
      trials: [{"title": "", "drug": "", "indication": "", "sponsor": "", "status": ""}]
    """
```

**注意**：
- chinadrugtrials 是动态页面（可能需要浏览器渲染）
- 先测试 httpx 能否获取搜索结果（JSON API 或需 JS 渲染）
- 如需浏览器渲染：用 `extract_content_from_websites`（沙箱可用）

---

### Step 2（重写）：cde_yzxpj.py（一致性评价公示）

**数据源**：`https://www.cde.org.cn/yzxpj/listpage/baccb6ea4350170164a8141548c32f2e`

| 信息 | 说明 |
|------|------|
| 专栏 | 仿制药质量与疗效一致性评价 → 通过一致性评价信息 |
| 搜索表单 | 受理号 + 药品名称 |
| 返回 | 受理号 / 药品名称 / 进入中心时间 / 各专业审评状态 |

**返回字段**：

```python
{
    "status": "success",
    "drug_name": "药品名",
    "source": "CDE一致性评价",
    "records": [
        {
            "acceptance_no": "CYZ...",   # 受理号
            "drug_name": "药品名",
            "enter_date": "2022-01-01", # 进入中心时间
            "review_status": {           # 各专业审评状态
                "药理毒理": "完成",
                "临床": "进行中",
                "药学": "完成",
            }
        }
    ],
    "source_url": "https://www.cde.org.cn/yzxpj/listpage/baccb6ea4350170164a8141548c32f2e"
}
```

---

### Step 3（重写）：一致性评价（cde_yzxpj.py）

原来 `cde.py` 是什么内容需要确认（临床试验还是一致性评价）？

**需要确认**：现有 `cde.py` 当前是哪个功能（临床试验 / 参比制剂 / 混合）？

---

## 三、执行顺序

```
Step 1  cde_reflisted.py（仿制药参比制剂目录）
         → 解析本地缓存数据 or 下载最新批次附件
         → 实现 query(drug_name)

Step 2  cde_pub.py（临床试验公示）
         → 测试 chinadrugtrials.org.cn 搜索接口
         → 实现 query()

Step 2  cde_yzxpj.py（一致性评价）
         → 测试 cde.org.cn 搜索表单
         → 实现 query()

Step 3  fda_review / dailymed / pubmed / ich_m13a（Step 4 完善）
         → 按原计划推进

Step 4  main.py asyncio.gather 重构
         → Step 1 → Step 2 → Step 3 → Step 4 串行
         → 每 Step 内部并行
```

---

## 四、关键确认（Step 1-3 先行）

| 问题 | 确认 |
|------|------|
| 参比制剂目录：本地缓存 vs 实时下载？ | 本地缓存（NMPA附件不常更新） |
| 临床试验公示平台：搜索接口格式？ | 待 httpx 测试 POST 参数 |
| cde_yzxpj：一致性评价搜索接口？ | 待 httpx 测试 POST 参数 |
| 现有 cde.py 内容？ | 需要确认后决定是重写还是改名 |

---

## 五、Step 1 详细计划

### cde_reflisted.py 实现方案

**数据来源**：
1. 最新批次公告（NMPA 网站）
2. 历史批次合并（药智数据/Yaozh.com 有整理好的数据库，作为备用）

**字段映射**：

```python
@dataclass
class ReferenceListedDrug:
    seq_no: str          # 序号
    drug_name_cn: str    # 药品通用名称（中文）
    drug_name_en: str    # 英文名称
    brand_name: str      # 商品名
    specification: str   # 规格
    dosage_form: str     # 剂型
    holder: str          # 持证商
    notes: str           # 备注1/备注2
    batch: str           # 批次（第X批）
    nmpa_url: str        # 通告原文URL
```

**实现步骤**：

```
Step 1.1  确认数据来源
          → 下载最新批次 NMPA 通告附件（.docx）
          → 或使用 Yaozh.com 参考数据作为初始缓存

Step 1.2  解析模块
          → python-docx 解析 .docx 附件
          → 提取：drug_name_cn / brand_name / specification / holder / batch

Step 1.3  query() 实现
          → 内存 dict 搜索
          → 支持中英文名模糊匹配
          → 返回：匹配到的所有批次记录

Step 1.4  缓存机制
          → data/reflisted_cache.json（启动时加载）
          → 每次查询返回缓存结果
          → 手动刷新（不自动爬取NMPA）

Step 1.5  接口契约
          → 返回 DataSourceResult
          → 字段：status / drug_name / source / records[] / source_url
```

---

## 六、风险与降级

| 风险 | 影响 | 应对 |
|------|------|------|
| NMPA 附件格式不一致（多版本） | 解析失败 | 分批次独立解析，失败则跳过该批次 |
| chinadrugtrials 需要 JS 渲染 | httpx 取不到数据 | 降级为 `extract_content_from_websites`（沙箱） |
| cde.org.cn 搜索需登录 | 数据取不到 | 降级：返回"需要登录"提示 |
| 一致性评价接口参数未知 | POST 失败 | 先探针，再开发 |
