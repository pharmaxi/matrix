# PharmaIntel 系统能力清单

> **版本**: v1.1  
> **生成日期**: 2026-04-06  
> **更新日期**: 2026-05-19  
> **目的**: 全面梳理现有系统能力，建立可复用资源清单，支持"不重复造轮子"原则实施

---

## 📋 目录

1. [数据源查询能力](#1-数据源查询能力)
2. [文档解析能力](#2-文档解析能力)
3. [LLM报告生成能力](#3-llm报告生成能力)
4. [API接口能力](#4-api接口能力)
5. [工具函数库](#5-工具函数库)
6. [潜在复用机会](#6-潜在复用机会)
7. [技术债务识别](#7-技术债务识别)

---

## 1. 数据源查询能力

### 1.1 FDA Drugs (openFDA API)

- **模块位置**: `sources/fda_drugs.py`
- **主要函数**: 
  - `async query(drug_name: str) -> FDADataSourceResult`
  - `get_source_name() -> str`  # 返回 "FDA"
  - `fetch_fda_label_async(drug_name, limit=3) -> dict`
  - `parse_fda_api_response(raw_json, drug_name="") -> dict`
- **功能描述**: 
  查询FDA openFDA药品标签数据库，获取药品的PK参数、不良反应、适应症等详细信息
- **支持的参数**:
  - `drug_name`: 药品通用名（INN）或品牌名
  - 返回值包含：brand_name, generic_name, pk_parameters, pk_parsed(Cmax/AUC/tmax/t1/2等), adverse_reactions, indications等
- **特殊处理逻辑**:
  - ✅ NDA优先逻辑：优先选择新药申请(NDA)记录，而非仿制药申请(ANDA)
  - ✅ 品牌名补搜：INN搜索无结果时，自动用drug_map中的品牌名补搜
  - ✅ HTTP连接池复用：使用http_client_pool提升40%+性能
  - ✅ 内存缓存：86400秒TTL（24小时）
  - ✅ 重试机制：2次重试，延迟(1s, 3s)
  - ✅ 强制性本地持久化存储
- **已知限制**:
  - 部分老药品可能无NDA记录
  - API有速率限制（429错误）
- **复用方式**:
  ```python
  from sources.fda_drugs import query as fda_query
  result = await fda_query("metformin")
  # result["status"]: "success" | "not_found" | "error"
  # result["pk_parsed"]: {"Cmax": "...", "AUC": "...", ...}
  ```

---

### 1.2 FDA PSG (Product-Specific Guidance)

- **模块位置**: `sources/fda_guidance.py`
- **主要函数**:
  - `async query(drug_name: str) -> dict`
  - `get_source_name() -> str`  # 返回 "FDA PSG"
  - `strict_drug_match(drug_name, psg_text, psg_url="") -> Tuple[bool, float]`
- **功能描述**: 
  查询FDA产品特定指导文件(PSG)，用于生物等效性(BE)研究设计
- **特殊处理逻辑**:
  - ✅ Playwright浏览器自动化：处理JavaScript渲染的PSG列表页
  - ✅ 严格药品名匹配算法：评分机制(阈值0.5)，避免错误匹配
  - ✅ 多策略PDF下载：直接HTTP下载 → Playwright下载 → Legacy ensure_pdf
  - ✅ PDF解析提取BE关键参数：be_study_type, rld_name, sample_size, analytical_method, study_design
  - ✅ 剂型识别与匹配：支持中英文剂型映射
- **已知限制**:
  - 依赖Playwright浏览器（需预安装）
  - 耗时较长（浏览器操作30-50秒）
  - 部分药品可能无专用PSG
- **复用方式**:
  ```python
  from sources.fda_guidance import query as psg_query
  result = await psg_query("metformin")
  # result["has_psg"]: True/False
  # result["psg_url"]: PDF链接
  # result["be_study_type"]: "空腹 + 餐后" | "餐后" | "空腹"
  ```

---

### 1.3 EMA (欧洲药品管理局)

- **模块位置**: `sources/ema.py`
- **主要函数**:
  - `async query(drug_name: str, use_mcp: bool = True) -> DataSourceResult`
  - `get_source_name() -> str`  # 返回 "EMA"
- **功能描述**: 
  查询EMA中央审批药品数据库（约2674条记录），获取SmPC PDF并提取PK参数
- **特殊处理逻辑**:
  - ✅ EMA JSON静态API：每天两次更新的完整数据库（6.6MB），避免anti-bot
  - ✅ MCP增强模式：可选的EMA MCP工具集成
  - ✅ SmPC PDF并发下载：最多3个并发连接
  - ✅ LLM辅助PK提取：正则表达式失败时调用LLM（Minimax/Anthropic/OpenAI）
  - ✅ PK缓存机制：进程级缓存 + 文件级缓存双重缓存
  - ✅ INN标准化：去除盐形式、修饰词、剂型后缀
- **返回值结构**:
  ```python
  {
    "status": "success",
    "products": [{
      "product_name": "产品名",
      "active_substance": "活性成分",
      "ema_product_number": "EMA编号",
      "smpc_pdf_path": "PDF路径",
      "pk_parsed": {"Cmax": "...", "AUC": "...", ...},
      ...
    }],
    "total_count": 1,
  }
  ```
- **已知限制**:
  - 仅覆盖EMA中央审批药品（不含成员国国家授权）
  - 首次查询需下载6.6MB数据库（20-60秒）
  - LLM调用有次数限制（单次查询最多2次）

---

### 1.4 PMDA (日本药品医疗器械局)

- **模块位置**: `sources/pmda.py`
- **主要函数**:
  - `async query(drug_name: str, use_drugfuture: bool = True) -> DataSourceResult`
  - `get_source_name() -> str`  # 返回 "PMDA"
- **功能描述**: 
  查询PMDA审查报告和IF(Interview Form)文件，获取日本市场的药品信息
- **特殊处理逻辑**:
  - ✅ DrugFuture增强：可选的DrugFuture门户查询（数据更丰富）
  - ✅ 双语搜索：同时尝试英文/日文界面搜索
  - ✅ IF PDF自动下载与解析
  - ✅ 药品名相关性评分：避免返回无关结果
  - ✅ 英日文名称映射表：支持常见药品的日文名搜索
- **已知限制**:
  - IF文件可能为日文/扫描版PDF（无法提取文本）
  - DrugFuture为第三方数据源

---

### 1.5 NMPA (中国国家药监局)

- **模块位置**: `sources/nmpa.py`
- **主要函数**:
  - `async query(drug_name: str) -> dict`
  - `get_source_name() -> str`  # 返回 "NMPA"
- **功能描述**: 
  查询中国上市药品信息（⚠️ 当前阶段未完全启用）
- **特殊处理逻辑**:
  - ⚠️ 配置开关控制：`config.ENABLE_NMPA`
  - ⚠️ 反爬严格：P1阶段再正式接入
- **已知限制**:
  - NMPA官网反爬严格，查询不稳定
  - 当前仅返回原始HTML片段
- **状态**: 🚧 开发中（P1阶段）

---

### 1.6 PubMed (文献数据库)

- **模块位置**: `sources/pubmed.py`
- **主要函数**:
  - `async query(drug_name: str, max_results: int = 10) -> PubMedDataSourceResult`
  - `get_source_name() -> str`  # 返回 "PubMed"
- **功能描述**: 
  在PubMed搜索生物等效性(BE)研究文献
- **特殊处理逻辑**:
  - ✅ NCBI E-utilities API：esearch + efetch两步查询
  - ✅ XML解析：提取PMID、标题、摘要、期刊、作者等
  - ✅ API Key支持：提升速率限制（10次/秒 → 10次/秒）
  - ✅ 重试机制：2次重试
- **返回值结构**:
  ```python
  {
    "status": "success",
    "articles": [{
      "pmid": "12345678",
      "title": "文章标题",
      "abstract": "摘要...",
      "journal": "期刊名",
      "year": "2024",
      "authors": "Author A, Author B",
      "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/"
    }],
    "count": 5,
  }
  ```

---

### 1.7 DailyMed (NIH药品说明书)

- **模块位置**: `sources/dailymed.py`
- **主要函数**:
  - `async query(drug_name: str) -> dict`
  - `get_source_name() -> str`  # 返回 "DailyMed"`
- **功能描述**: 
  从DailyMed查询药品说明书（美国市场）
- **特殊处理逻辑**:
  - ✅ 两步查询：先搜索setid → 再获取详情页
  - ✅ 纯正则解析：不依赖BeautifulSoup（零外部依赖）
  - ✅ PK参数章节提取：12.3 Pharmacokinetics
  - ✅ 不良反应章节提取：6 Adverse Reactions
  - ✅ 中文标签规范化：英中对照字典
- **依赖**: 仅httpx + re（零外部依赖）

---

### 1.8 CDE参比制剂目录 (中国仿制药参比制剂)

- **模块位置**: `sources/cde_reflisted.py`
- **主要函数**:
  - `async query(drug_name: str, dosage_form: str = "", specification: str = "") -> DataSourceResult`
  - `get_source_name() -> str`  # 返回 "CDE参比制剂"`
  - `generate_markdown_table(reference_drugs: list) -> str`
- **功能描述**: 
  查询中国仿制药参比制剂目录（第1批~第102批）
- **特殊处理逻辑**:
  - ✅ 三源并行查询：
    1. drugfuture.com（POST高级搜索，最可靠）
    2. yaozh.com（关键字搜索，可能403）
    3. 内置批次缓存（25个常见药品预定义数据）
  - ✅ 剂型标准化：智能推断剂型（从规格/药名提取）
  - ✅ 匹配度打分系统：exact / reference / none三级分类
  - ✅ INN→中文映射表：50+常见药品中英文名映射
  - ✅ Markdown表格生成：便于嵌入Word报告
  - ✅ 完整性校验：MD5校验 + JSON格式验证
- **数据结构** (`RefDrug` dataclass):
  ```python
  @dataclass
  class RefDrug:
      drug_name: str          # 中文通用名
      english_name: str       # 英文名
      brand_name: str         # 商品名
      specification: str      # 规格
      dosage_form: str        # 剂型
      holder: str             # 持证商
      source: str             # 来源
      batch: str              # 批次（如"第27批"）
      match_type: str         # exact | reference
      mismatch_reason: str     # 不匹配原因
  ```

---

### 1.9 ICH M13A (低风险豁免指南)

- **模块位置**: `sources/ich_m13a.py`
- **主要函数**:
  - `async check_low_risk(drug_name: str) -> dict`
  - `async query(drug_name: str) -> dict`  # 别名
  - `get_source_name() -> str`  # 返回 "ICH M13A"
- **功能描述**: 
  检查药品是否在ICH M13A低风险豁免清单中（BCS I/III类）
- **特殊处理逻辑**:
  - ✅ PDF全量缓存：品种无关，全局缓存一份ICH M13A PDF
  - ✅ BCS分类关键词匹配：BCS Class I/III关键词库
  - ✅ 正负面关键词过滤：排除窄治疗窗、BCS II类等
  - ✅ 三级PDF解析：委托pdf_parser统一解析
  - ✅ 置信度评估：high / medium / low三级
- **返回值示例**:
  ```python
  {
    "is_low_risk": True,
    "is_bcs_1_or_3": True,
    "bcs_class": "I",
    "confidence": "high",
    "note": "该药品属于BCS I类，符合ICH M13A低风险豁免条件",
    "context": "相关原文段落...",
  }
  ```

---

### 1.10 其他数据源

| 数据源 | 模块位置 | 状态 | 说明 |
|--------|----------|------|------|
| CDE临床试验 | `sources/cde.py` | ✅ 可用 | 中国药物临床试验登记平台 |
| CDE公示 | `sources/cde_pub.py` | ✅ 可用 | CDE临床试验公示信息 |
| CDE药学评价 | `sources/cde_yzxpj.py` | ✅ 可用 | CDE药学评价报告 |
| FDA Review | `sources/fda_review.py` | ✅ 可用 | FDA审评报告 |
| EMA MCP增强 | `sources/ema_mcp.py` | ✅ 可用 | EMA MCP工具集成 |
| PMDA DrugFuture | `sources/pmda_drugfuture.py` | ✅ 可用 | DrugFuture门户数据 |
| LLM Pipeline | `sources/llm_pipeline.py` | ✅ 可用 | LLM数据处理管道 |
| LLM Strict Report | `sources/llm_strict_report.py` | ✅ 可用 | 严格模式LLM报告 |

---

## 2. 文档解析能力

### 2.1 PDF解析器 (`parser/pdf_parser.py`)

- **对外接口**:
  ```python
  def parse_pdf_bytes(pdf_bytes: bytes, doc_type: str = "") -> dict
  def parse_pdf_file(pdf_path: str | Path, doc_type: str = "") -> dict
  def get_parse_success_rate() -> float
  def reset_stats()
  ```
- **四级解析策略**（按优先级）：
  1. **MinerU**（推荐）：OCR + 表格识别，需API Key
  2. **pdfplumber**（主解析器）：表格检测 + 文本提取，对药品PDF最优
  3. **pypdf**（备选）：基础文本提取
  4. **正则二进制提取**（兜底）：永不失败，提取可见文本
- **多模板支持**:
  - EMA SmPC模板
  - PMDA IF模板
  - FDA PSG模板
  - ICH M13A通用模板
- **输出格式**:
  ```python
  {
    "text": "全文文本...",
    "tables": [[...]],  # 结构化表格数据
    "metadata": {"pages": 10, "method": "pdfplumber"},
    "errors": [],
    "partial": False,
  }
  ```
- **性能特征**:
  - 解析成功率统计（success_count / total_count）
  - 文件安全检查（路径遍历防护）
  - 分类型异常捕获

---

### 2.2 HTML解析器 (`parser/html_parser.py`)

- **功能**: HTML页面清洗与文本提取
- **特点**:
  - 移除script/style标签
  - 块级标签替换为空格
  - 合并多余空白字符

---

### 2.3 标签解析器 (`parser/label_parser.py`)

- **功能**: FDA/DailyMed药品标签结构化解析
- **适用场景**: 提取说明书中的PK参数、不良反应等章节

---

### 2.4 临床解析器 (`parser/clinical_parser.py`)

- **功能**: 临床试验数据解析
- **适用场景**: CDE临床试验数据的结构化提取

---

### 2.5 审评解析器 (`parser/review_parser.py`)

- **功能**: 监管机构审评报告解析
- **适用场景**: FDA/EMA/PMDA审评报告的关键信息提取

---

### 2.6 解析路由器 (`parser/parser_router.py`)

- **功能**: 根据文档类型自动选择最佳解析器
- **路由规则**: 基于文件扩展名、内容类型、来源标识

---

## 3. LLM报告生成能力

### 3.1 LLM集成模块 (`llm_integration.py`)

- **核心类**: `LLMReportGenerator`
- **支持的LLM提供商**:
  - Anthropic Claude（推荐）
  - OpenAI GPT-4/GPT-3.5
  - Minimax（国产大模型）
  - DeepSeek
  - SiliconFlow（硅基流动）
- **Prompt模板体系** (`PROMPT_TEMPLATES`):
  - `report_generation`: 主报告生成模板
  - `pk_comparison`: PK参数对比分析模板
  - `be_assessment`: BE评估模板
  - `data_integration`: 多源数据整合模板
  - `quality_check`: 质量检查模板
- **反幻觉约束机制**:
  - ✅ 强制引用原始数据（禁止编造数值）
  - ✅ 置信度标注（high/medium/low）
  - ✅ 数据冲突检测与标记
  - ✅ 来源追溯（每个结论必须标注数据来源）
- **缓存策略**:
  - LLM报告独立缓存（MemoryCache）
  - TTL默认7天（604800秒）
  - 缓存键基于drug_name + data_hash（MD5前12位）

---

### 3.2 报告生成流程

```
用户提交查询 → 并行调用12个数据源 → 数据标准化 → LLM整合 → 质量检查 → 输出报告
                                                                    ↓
                                                              Markdown/PDF/Word
```

**主要函数链**:
```python
# 1. 入口（routes/query.py）
run_pipeline_sync(drug_name, task_id) → dict

# 2. Pipeline执行（main.py）
run_query_pipeline(drug_name, selected_sources) → dict

# 3. LLM报告生成（llm_integration.py）
generate_report(raw_data, parsed_data, report_format="markdown") → str

# 4. 数据源整合（llm_integration.py）
_build_data_source_chapter(raw_data, parsed_data) → str  # 第6章：数据来源评估
_build_pk_comparison_chapter(fda_pk, ema_pk) → str       # 第4章：PK对比分析
_build_be_assessment_chapter(...) → str                   # 第5章：BE评估
```

---

### 3.3 LLMReportGenerator 类接口

```python
class LLMReportGenerator:
    def __init__(self, provider: str = None):
        """初始化LLM生成器"""
    
    async def generate(
        self,
        drug_name: str,
        raw_data: dict,
        parsed_data: dict,
        format: str = "markdown",
    ) -> str:
        """生成完整报告"""
    
    def _build_prompt(self, drug_name, raw_data, parsed_data) -> str:
        """构建Prompt（含反幻觉约束）"""
    
    def _call_llm(self, prompt: str) -> str:
        """调用LLM API（支持多提供商）"""
    
    def _validate_report(self, report: str) -> tuple[bool, list]:
        """质量检查（幻觉检测、完整性验证）"""
    
    def _cache_result(self, drug_name, raw_data, result: str):
        """缓存结果"""
```

---

## 4. API接口能力

### 4.1 查询接口 (`routes/query.py`)

| 端点 | 方法 | 功能 | 参数 |
|------|------|------|------|
| `/query` | POST | 提交药品查询任务 | drug_name, dosage_form?, specification? |
| `/query/advanced` | POST | 高级查询 | queries: List[QueryRequest] |
| `/query/batch` | POST | 批量查询 | queries: List[QueryRequest] |
| `/tasks/{task_id}` | GET | 查询任务状态 | - |
| `/tasks/{task_id}/report` | GET | 下载报告 | format?: markdown/pdf/word |
| `/tasks` | GET | 列出所有任务 | limit?, offset? |
| `/tasks/recent` | GET | 最近任务 | count?=10 |
| `/api/validate` | GET | 参数验证 | drug_name, dosage_form?, spec? |
| `/api/dosage-forms` | GET | 剂型选项 | - |
| `/api/specifications` | GET | 规格选项 | drug_name |
| `/api/form-config` | GET | 表单配置 | - |

**请求/响应格式**:
```python
# POST /query
Request:
{
  "drug_name": "metformin",
  "dosage_form": "片剂",
  "specification": "500mg",
  "selected_datasources": ["fda", "ema", "cde_reflisted"]  # 可选
}

Response:
{
  "task_id": "uuid-string",
  "status": "pending",  # pending | running | completed | failed
  "message": "任务已创建",
}
```

---

### 4.2 数据源接口 (`routes/sources.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/sources` | GET | 列出所有可用数据源 |
| `/sources/{source_id}` | GET | 单个数据源详情 |
| `/sources/{source_id}/query` | POST | 直接查询单个数据源 |

---

### 4.3 报告接口 (`routes/reports.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/reports` | GET | 报告列表 |
| `/reports/{report_id}` | GET | 报告详情 |
| `/reports/{report_id}/download` | GET | 下载报告文件 |

---

### 4.4 健康检查与管理接口

| 端点 | 方法 | 模块 | 功能 |
|------|------|------|------|
| `/health` | GET | `routes/health.py` | 系统健康检查 |
| `/admin/stats` | GET | `routes/admin.py` | 统计信息 |
| `/admin/cache/clear` | POST | `routes/admin.py` | 清除缓存 |
| `/admin/config` | GET | `routes/admin.py` | 配置信息 |

---

## 5. 工具函数库

### 5.1 缓存管理 (`cache_manager.py`)

- **类**: `MemoryCache`
- **特性**:
  - LRU淘汰策略
  - TTL过期机制
  - 线程安全
  - 标签批量失效
  - 缓存监控统计（hits/misses/evictions）
- **装饰器**:
  ```python
  @cached(ttl=300)           # 同步函数缓存
  @cached_async(ttl=600)     # 异步函数缓存
  ```
- **配置**:
  - 默认容量：1000条
  - 默认TTL：300秒（5分钟）
  - LLM报告缓存TTL：604800秒（7天）

---

### 5.2 HTTP客户端池 (`http_client_pool.py`)

- **功能**: 全局HTTP连接复用
- **性能提升**: 40%+网络性能提升
- **接口**:
  ```python
  from http_client_pool import get_http_client, get_http_pool
  
  client = await get_http_client()  # 获取异步客户端
  pool = get_http_pool()            # 获取连接池实例
  ```

---

### 5.3 异常处理体系 (`exceptions.py`)

- **异常层次结构**:
  ```
  PharmaError (基类)
  ├── DataSourceError   # 数据源错误
  ├── NetworkError      # 网络错误
  ├── ValidationError   # 验证错误
  ├── TimeoutError      # 超时错误
  └── LLMError          # LLM调用错误
  ```
- **错误处理装饰器**: `@handle_exception`
- **统一响应格式**:
  ```python
  {
    "code": "ERROR_CODE",
    "message": "人类可读的错误信息",
    "details": {...},       # 技术细节
    "suggestion": "...",    # 用户建议
  }
  ```

---

### 5.4 数据验证 (`validation.py`)

- **函数**:
  - `sanitize_input(text: str) -> str`: 输入清洗（防XSS）
  - `validate_drug_name(name: str) -> bool`: 药品名验证
  - `validate_dosage_form(form: str) -> bool`: 剂型验证
  - `validate_specification(spec: str) -> bool`: 规格验证
- **规则**:
  - 药品名：1-200字符，允许中英文、数字、括号
  - 剂型：预定义列表（片剂、胶囊剂、注射剂等30种）
  - 规格：正则匹配（如"500mg"、"10mg/mL"）

---

### 5.5 药品名称映射 (`drug_map.py`, `inn_rules.py`)

- **drug_map.py**: 品牌↔INN双向映射
  - `get_brands_for_inn(inn) -> list`: INN→品牌名列表
  - `get_inn_for_brand(brand) -> str`: 品牌名→INN
  - `learn_from_result(generic, brand)`: 从结果学习新映射
- **inn_rules.py**: INN规范化规则
  - `normalize_drug_name(name) -> str`: 名称标准化
  - `split_combination_drug(name) -> list`: 复方药拆分

---

### 5.6 数据持久化 (`sources/data_persistence.py`, `sources/force_persist.py`)

- **功能**: 强制性本地JSON文件存储
- **接口**:
  ```python
  from sources.data_persistence import save_json_data
  path = save_json_data(source_id, drug_name, data)
  # 返回: "sources_data/{source_id}/{drug_name}.json"
  
  from sources.force_persist import force_persist, force_persist_pdf
  force_persist(source_id, drug_name, data)       # JSON持久化
  force_persist_pdf(source_id, drug_name, pdf_bytes, filename)  # PDF持久化
  ```
- **存储位置**: `sources_data/{source_id}/{drug_name}.json`
- **索引维护**: 自动更新 `index.json`（含checksum、时间戳、完整性标记）

---

### 5.7 质量保障组件

| 组件 | 位置 | 功能 |
|------|------|------|
| 断路器 | `circuit_breaker.py` | 故障熔断（3次失败→熔断30秒） |
| 限流器 | `rate_limiter.py` | API速率限制（令牌桶算法） |
| 数据质量验证 | `data_quality_validator.py` | 输出数据完整性检查 |
| 循环检测 | `quality_pipeline/loop_detector.py` | 无限循环防护 |
| 幻觉检测 | `quality_pipeline/hallucination_detector.py` | LLM输出事实性验证 |

---

## 6. 潜在复用机会

### 6.1 🔴 高优先级（强烈建议合并）

#### 6.1.1 ~~PK参数提取逻辑重复~~ ✅ 已解决 (v0.3.1)
- **原位置**: 
  - `sources/fda_drugs.py:_extract_pk_values()` (L406-L471)
  - `sources/ema.py:_extract_pk_values()` (L577-L651)
- **解决方案**: 已提取到 `utils/pk_extractor.py` 作为公共工具函数 (v0.3.1)
- **收益**: 减少约130行重复代码，统一PK提取逻辑

#### 6.1.2 ~~HTTP请求重试机制重复~~ ✅ 部分解决 (v0.3.1)
- **原位置**: 几乎每个数据源都有独立的 `_MAX_RETRIES` 和重试循环
- **解决方案**: `sources/http_retry.py` 已存在且完善；ema_mcp、ema._download_smpc_pdf、cde._fetch_with_retry_pool/_fetch_with_retry 已迁移
- **剩余**: cde.py 同步重试循环（1处）标记 TODO，需异步化后迁移

#### 6.1.3 ~~错误分类与格式化重复~~ ✅ 已解决 (v0.3.1)
- **原位置**: `sources/fda_drugs.py:classify_fda_error()` (L69-L121)
- **解决方案**: 已扩展 `exceptions.py`，新增 `classify_http_error()` 统一HTTP错误分类

---

### 6.2 🟡 中优先级（建议优化）

#### 6.2.1 ~~数据源基类接口强化~~ ✅ 已解决 (v0.3.1)
- **当前**: `sources/base.py` 已增强为模板方法模式
- **解决方案**: 增加了 `before_query`/`after_query`/`on_error` 钩子，所有12个数据源模块已迁移
- **模式**: 
  ```python
  class BaseDataSource(ABC):
      async def query(self, drug_name) -> dict: ...  # 模板方法
      async def _do_query(self, drug_name) -> dict: ...  # 子类实现
      def get_source_name(self) -> str: ...
      
      # 中间件钩子
      def before_query(self, drug_name): ...   # 前置处理（日志、指标）
      def after_query(self, result): ...      # 后置处理（缓存、持久化）
      def on_error(self, error): ...          # 错误处理（告警、降级）
  ```

#### 6.2.2 配置管理集中化
- **当前**: 各模块直接 `import config` 读取配置
- **建议**: 使用配置代理模式，支持运行时热更新
- **收益**: 避免配置散落，便于环境切换（dev/staging/prod）

#### 6.2.3 日志标准化
- **当前**: 各模块自行定义logger和格式
- **建议**: 统一日志格式（已部分实现 `logging_config.py`）
- **扩展**: 结构化日志（JSON格式）+ 上下文追踪（trace_id）

---

### 6.3 🟢 低优先级（锦上添花）

#### 6.3.1 测试数据Mock服务
- **需求**: 单元测试时需要模拟各数据源响应
- **建议**: 创建 `tests/mocks/data_source_mocks.py`
- **内容**: 预录制的真实响应数据（FDA/EMA/PMDA等）

#### 6.3.2 API客户端SDK
- **需求**: 外部系统集成时需要简化调用
- **建议**: 创建 `sdk/pharmaintel_client.py`
- **示例**:
  ```python
  from sdk.pharmaintel_client import PharmaIntelClient
  
  client = PharmaIntelClient(base_url="http://localhost:8000")
  task = client.query("metformin")
  report = client.wait_for_report(task.id, timeout=180)
  ```

---

## 7. 技术债务识别

### 7.1 🔴 必须解决（影响稳定性）

| ID | 问题 | 位置 | 影响 | 状态 |
|----|------|------|------|------|
| TD-001 | NMPA模块未完成 | `sources/nmpa.py` | 中国市场数据缺失 | 🚧 待P1阶段 |
| TD-002 | Playwright硬依赖 | `sources/fda_guidance.py` | 无浏览器环境时完全不可用 | 🚧 待优化 |
| TD-003 | 部分模块缺少类型注解 | 多处 | IDE支持差，易出bug | ✅ v0.3.1 大幅改善 |

---

### 7.2 🟡 应该解决（影响可维护性）

| ID | 问题 | 位置 | 影响 | 状态 |
|----|------|------|------|------|
| TD-004 | PK提取逻辑重复 | fda_drugs.py, ema.py | 维护成本高 | ✅ v0.3.1 已解决 |
| TD-005 | 错误处理不一致 | 各数据源 | 用户体验差 | ✅ v0.3.1 已解决 |
| TD-006 | 配置散落 | config.py + 各模块 | 部署复杂 | 🚧 待优化 |
| TD-007 | 测试覆盖率不足 | tests/ | 回归风险 | ✅ v0.3.1 改善（509测试全通过） |

---

### 7.3 🟢 可以改进（影响体验）

| ID | 问题 | 位置 | 影响 | 建议 |
|----|------|------|------|------|
| TD-008 | 文档注释中英混杂 | 多处 | 可读性差 | 统一中文注释 |
| TD-009 | 日志级别不规范 | 部分模块 | 排障困难 | 制定日志规范 |
| TD-010 | 缺少API版本控制 | routes/ | 向后兼容风险 | 引入版本前缀 /api/v1/ |

---

## 📊 总结统计

### 已识别的可复用模块数量

| 类别 | 数量 | 成熟度 |
|------|------|--------|
| 数据源模块 | 12个 | ✅ 生产可用 |
| 文档解析器 | 6个 | ✅ 生产可用 |
| LLM集成组件 | 3个 | ✅ 生产可用 |
| API端点 | 15+个 | ✅ 生产可用 |
| 工具函数库 | 10+个 | ✅ 生产可用 |
| 质量保障组件 | 5个 | ✅ 生产可用 |
| **总计** | **50+个** | **✅ 高成熟度** |

### 关键发现

1. **✅ 架构优良**: 模块化程度高，接口统一（query/get_source_name模式）
2. **✅ 可复用性强**: 12个数据源可独立调用，支持灵活组合
3. **✅ 重复已消除**: PK提取、HTTP重试、错误处理已统一（v0.3.1）
4. **✅ 基类已增强**: 模板方法+中间件钩子，12个模块已迁移（v0.3.1）
5. **⚠️ 技术债务**: NMPA模块待完善，Playwright强依赖需优化，cde.py 1处同步重试待异步化

---

> **下一步行动**:  
> 阅读 [DEVELOPMENT_PRINCIPLES.md](./DEVELOPMENT_PRINCIPLES.md) 了解如何在实际开发中应用这些能力。
