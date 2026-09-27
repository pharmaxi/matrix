# PharmaIntel 报告系统 v5.0 升级设计

> **文档版本**: 1.0
> **日期**: 2026-05-26
> **状态**: 设计确认
> **方案**: 渐进式升级（方案A）

---

## 一、背景与目标

### 1.1 当前问题

| 问题 | 影响 | 严重度 |
|------|------|--------|
| 两套报告生成器并存（8章节 vs 7章节） | 结构不统一，维护成本高 | 高 |
| 版本号混乱（v2.3/v2.7/v2.0） | 无法追踪实际版本 | 中 |
| 无PDF输出 | 监管提交需要PDF格式 | 高 |
| 来源标注仅有URL | 无法精确定位到页码/表格/图表 | 高 |
| PK图表无法提取嵌入 | 审评报告核心价值缺失 | 高 |
| 内存任务队列 | 进程重启丢失任务 | 中 |
| 本地文件存储 | 不支持分布式部署 | 低 |

### 1.2 升级目标

1. **统一报告结构**：合并两套生成器，升级为v5.0九章节结构
2. **精确来源标注**：URL + PDF文件名 + 页码 + 表格编号 + 图编号
3. **PDF双格式输出**：Word + PDF 同步生成
4. **MinerU图表提取**：自动提取PDF中的PK参数表格和药时曲线图
5. **Celery + Redis**：持久化异步任务队列
6. **MinIO对象存储**：S3兼容存储，支持分布式部署
7. **Docker Compose编排**：一键启动所有服务

### 1.3 升级策略

**渐进式升级（方案A）**，分两个阶段：

- **Phase 1（报告质量）**：统一报告生成器 → 九章节结构 → 精确来源标注 → PDF双格式输出 → MinerU图表提取
- **Phase 2（基础设施）**：Celery + Redis → MinIO对象存储 → Docker Compose编排

每个阶段可独立交付和验证。

### 1.4 环境约束

- 运行环境：本地Windows开发机
- Docker Desktop：可用（MinerU + Redis + MinIO 均容器化运行）
- Python：3.11+

---

## 二、Phase 1 — 报告质量升级

### 2.1 九章节报告结构

#### 2.1.1 章节定义

| # | 章节 | 核心内容 | 数据源 | 必填 |
|---|------|---------|--------|------|
| 1 | 执行摘要 | 核心发现 + BE关键考量 | 综合 | 是 |
| 2 | NMPA参比制剂解析 | 通用名、商品名、剂型、规格、持证商 | NMPA/CDE参比 | 是 |
| 3 | CDE BE设计 × FDA PSG交叉验证 | 空腹/餐后要求、试验设计、样本量 | CDE + FDA PSG | 是 |
| 4 | 全球获批情况 | 美国/欧盟/日本/中国上市状态 | FDA + EMA + PMDA + NMPA | 是 |
| 5 | 原研说明书深度解析 | 完整摘录，所有章节 | DailyMed + SmPC + IF | 是 |
| 6 | 临床药理审评报告解析 | PK参数表 + 图表 | FDA Review + EPAR + PMDA | 是 |
| 7 | PubMed文献证据矩阵 | CVintra数据 + BE案例 | PubMed | 否 |
| 8 | 中国BE试验登记汇总 | CTR表格（完整字段） | CDE | 否 |
| 9 | 多源对比与数据来源附录 | PK三方对比表 + 安全性对比 + 所有URL | 综合 | 是 |

#### 2.1.2 数据模型

```python
class ChapterType(Enum):
    EXECUTIVE_SUMMARY = "执行摘要"
    REFERENCE_DRUG = "NMPA参比制剂解析"
    BE_DESIGN_VALIDATION = "CDE BE设计 × FDA PSG交叉验证"
    GLOBAL_APPROVAL = "全球获批情况"
    LABEL_DEEP_ANALYSIS = "原研说明书深度解析"
    CLINICAL_PHARM_REVIEW = "临床药理审评报告解析"
    LITERATURE_EVIDENCE = "PubMed文献证据矩阵"
    BE_TRIAL_REGISTRY = "中国BE试验登记汇总"
    CROSS_SOURCE_APPENDIX = "多源对比与数据来源附录"

@dataclass
class Chapter:
    number: int
    title: str
    chapter_type: ChapterType
    data_sources: list[str]
    required: bool
    sub_chapters: Optional[list["Chapter"]] = None
    required_fields: Optional[list[str]] = None
    citation_required: bool = True
```

#### 2.1.3 生成器统一

**合并策略**：
- `report_generator.py`（根目录）作为唯一对外报告生成入口
- `sources/report_generator.py` 保留为LLM管道内部使用，重命名为 `sources/llm_report_builder.py`
- 版本号统一从 `config.VERSION` 读取

**统一入口函数**：

```python
def generate_report(
    drug_name: str,
    raw_data: dict,
    parsed_data: dict,
    markdown_content: str,
    formats: list[str] = ["docx", "pdf"],
    excel_path: str = None,
) -> ReportOutput:
    """
    统一报告生成入口
    
    Args:
        drug_name: 药品名称
        raw_data: 原始数据字典
        parsed_data: 解析后结构化数据
        markdown_content: LLM生成的Markdown内容
        formats: 输出格式列表 ["docx", "pdf"]
        excel_path: CDE Excel文件路径
        
    Returns:
        ReportOutput 包含所有生成的文件路径
    """
```

### 2.2 精确来源标注系统

#### 2.2.1 SourceCitation 数据模型

```python
@dataclass
class SourceCitation:
    source_name: str
    url: str
    pdf_file: Optional[str] = None
    page: Optional[int] = None
    table_id: Optional[str] = None
    figure_id: Optional[str] = None
    paragraph: Optional[str] = None
    confidence: str = "medium"  # "high" | "medium" | "low"

    def to_markdown(self) -> str:
        parts = [f"来源：{self.source_name}"]
        if self.pdf_file:
            parts.append(f"📄 {self.pdf_file}")
        if self.page:
            parts.append(f"第{self.page}页")
        if self.table_id:
            parts.append(self.table_id)
        if self.figure_id:
            parts.append(self.figure_id)
        if self.paragraph:
            parts.append(self.paragraph)
        if self.url:
            parts.append(f"🔗 {self.url}")
        return "，".join(parts)

    def to_docx_paragraph(self, doc: Document) -> None:
        p = doc.add_paragraph()
        run = p.add_run(self.to_markdown())
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(128, 128, 128)
        run.italic = True
```

#### 2.2.2 标注格式

**Markdown格式**：
```markdown
Cmax = 114 ng/mL
*来源：FDA NDA 020198 Clinical Pharmacology Review，📄 clinpharmr.pdf，第12页，Table 2.7.2，🔗 https://www.accessdata.fda.gov/drugsatfda_docs/nda/...*
```

**Word格式**：
- 8pt 灰色斜体段落
- 包含完整来源链

**PDF格式**：
- 同Word，通过HTML渲染

#### 2.2.3 来源标注集成点

1. **数据源解析器**：各 `sources/*.py` 在提取数据时，构建 `SourceCitation` 对象
2. **LLM Prompt**：要求模型输出时附带来源标注标记
3. **报告生成器**：将 `SourceCitation` 渲染为标准格式
4. **质量评分**：增加"来源可追溯性"维度（权重10%）

### 2.3 PDF双格式输出

#### 2.3.1 渲染管线

```
报告数据（统一数据模型）
     │
     ├──→ Markdown中间格式
     │       │
     │       ├──→ Word渲染器（python-docx）→ .docx
     │       │
     │       └──→ HTML渲染器 → WeasyPrint → .pdf
     │
     └──→ sources.zip（原始资料包）
```

#### 2.3.2 HTML渲染器

```python
class HTMLReportRenderer:
    def render(self, report_data: dict, citations: list[SourceCitation]) -> str:
        """将报告数据渲染为HTML"""
        
    def to_pdf(self, html_content: str, output_path: Path) -> Path:
        """WeasyPrint HTML → PDF"""
```

#### 2.3.3 样式系统

- Word样式：沿用现有 `_set_document_styles()`，升级为中文字体优化
- PDF样式：CSS样式表，与Word视觉一致
- 共享颜色/字号常量

### 2.4 MinerU图表提取

#### 2.4.1 MinerU客户端

```python
class MinerUClient:
    BASE_URL = "http://localhost:18766"
    
    async def parse_pdf(
        self, 
        pdf_path: str, 
        modes: list[str] = ["text", "table", "chart"],
        page_range: Optional[str] = None,
    ) -> MinerUParseResult:
        """调用MinerU Docker服务解析PDF"""
        
    async def extract_pk_tables(self, pdf_path: str) -> list[PKTable]:
        """从审评报告中提取PK参数表格"""
        
    async def extract_pk_charts(self, pdf_path: str) -> list[PKChart]:
        """从审评报告中提取药时曲线图"""
```

#### 2.4.2 解析策略分级

| 文档类型 | 主策略 | 降级策略 | 图表支持 |
|---------|--------|---------|---------|
| FDA Label（结构化文本） | httpx + 正则 | — | 不需要 |
| EMA SmPC PDF | MinerU | pdfplumber | 表格 |
| FDA PSG PDF | MinerU | pdfplumber | 表格+图表 |
| PMDA IF PDF | MinerU | pdfplumber | 表格+图表 |
| FDA Review PDF | MinerU | pdfplumber | 表格+图表 |
| EMA EPAR PDF | MinerU | pdfplumber | 表格+图表 |

#### 2.4.3 降级机制

```python
class PDFParserRouter:
    async def parse(self, pdf_path: str, doc_type: str) -> ParseResult:
        try:
            return await self.mineru_client.parse_pdf(pdf_path)
        except (ConnectionError, TimeoutError):
            logger.warning(f"MinerU不可用，降级为pdfplumber: {pdf_path}")
            return await self.fallback_parse(pdf_path)
```

#### 2.4.4 图表嵌入

- Word：`doc.add_picture(image_bytes, width=Inches(5))`
- PDF：HTML `<img src="data:image/png;base64,...">`
- 每个图表附带 `SourceCitation`

### 2.5 质量评分升级

现有评分维度扩展：

| 维度 | 权重 | 说明 |
|------|------|------|
| 完整性 | 25% | 有效数据源占比 |
| 准确性 | 20% | 核心数据源有效性 |
| 一致性 | 15% | 字段完整度 |
| 时效性 | 5% | 数据新鲜度 |
| PK完整度 | 15% | PK参数覆盖 |
| BE设计 | 10% | BE研究设计信息 |
| 来源可追溯性 | 10% | SourceCitation覆盖率和精确度 |

---

## 三、Phase 2 — 基础设施升级

### 3.1 Celery + Redis 异步任务队列

#### 3.1.1 架构

```
用户提交查询 → API服务 → Celery队列 → Worker执行 → Redis状态更新
                                  ↓
                            MinerU解析
                            LLM整合
                            报告生成
                            MinIO上传
```

#### 3.1.2 关键文件

| 文件 | 职责 |
|------|------|
| `celery_app.py` | Celery配置和初始化 |
| `tasks/report_tasks.py` | 报告生成Celery任务定义 |
| `routes/reports.py` | API路由，提交任务到Celery |

#### 3.1.3 任务定义

```python
@celery_app.task(bind=True, max_retries=2)
def generate_report_task(self, task_id: str, drug_name: str, fmt: str, ...):
    """Celery报告生成任务"""
    # Step 1: 查询数据源
    # Step 2: MinerU解析PDF
    # Step 3: LLM整合
    # Step 4: 生成报告
    # Step 5: 上传MinIO
    # Step 6: 更新Redis状态
```

#### 3.1.4 迁移策略

- `routes/reports.py` 的 `ThreadPoolExecutor` 替换为 `celery_app.send_task()`
- `task_queue_persistent.py` 废弃，功能由Celery接管
- 保持API接口不变，仅内部实现切换

### 3.2 MinIO对象存储

#### 3.2.1 存储抽象层

```python
class StorageBackend(Protocol):
    async def upload_file(self, local_path: Path, remote_key: str) -> str: ...
    async def download_file(self, remote_key: str, local_path: Path) -> Path: ...
    async def get_presigned_url(self, remote_key: str, expires: int = 3600) -> str: ...
    async def delete_file(self, remote_key: str) -> bool: ...

class LocalStorageBackend(StorageBackend):
    """本地文件系统存储（开发环境默认）"""

class MinIOStorageBackend(StorageBackend):
    """MinIO S3兼容存储（生产环境）"""
```

#### 3.2.2 配置切换

```python
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")  # "local" | "minio"
```

### 3.3 Docker Compose编排

```yaml
version: "3.8"

services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 5

  mineru:
    image: ghcr.io/opendatalab/mineru:latest
    ports:
      - "18766:18766"
    volumes:
      - mineru_tmp:/tmp/mineru
    deploy:
      resources:
        limits:
          memory: 4G

  minio:
    image: minio/minio:latest
    ports:
      - "9000:9000"
      - "9001:9001"
    environment:
      MINIO_ROOT_USER: pharmaintel
      MINIO_ROOT_PASSWORD: pharmaintel123
    volumes:
      - minio_data:/data
    command: server /data --console-address ":9001"

  api:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "18765:18765"
    environment:
      CELERY_BROKER_URL: redis://redis:6379/0
      CELERY_RESULT_BACKEND: redis://redis:6379/1
      MINERU_URL: http://mineru:18766
      STORAGE_BACKEND: minio
      MINIO_ENDPOINT: minio:9000
    depends_on:
      redis:
        condition: service_healthy

  celery-worker:
    build:
      context: .
      dockerfile: Dockerfile
    command: celery -A celery_app worker --loglevel=info --concurrency=2
    environment:
      CELERY_BROKER_URL: redis://redis:6379/0
      CELERY_RESULT_BACKEND: redis://redis:6379/1
      MINERU_URL: http://mineru:18766
      STORAGE_BACKEND: minio
      MINIO_ENDPOINT: minio:9000
    depends_on:
      redis:
        condition: service_healthy

volumes:
  redis_data:
  mineru_tmp:
  minio_data:
```

---

## 四、文件变更清单

### Phase 1 变更

| 操作 | 文件 | 说明 |
|------|------|------|
| 重写 | `report_structure.py` | 九章节结构定义 + SourceCitation |
| 重写 | `report_generator.py` | 统一报告生成入口 + PDF输出 |
| 新增 | `report_renderer_html.py` | HTML渲染器 + WeasyPrint |
| 新增 | `mineru_client.py` | MinerU Docker服务客户端 |
| 新增 | `pdf_parser_router.py` | PDF解析策略路由 |
| 重命名 | `sources/report_generator.py` → `sources/llm_report_builder.py` | 避免命名冲突 |
| 修改 | `routes/reports.py` | 适配新报告生成器接口 |
| 修改 | `llm_integration.py` | SourceCitation集成 |
| 修改 | `quality_scorer.py` | 新增来源可追溯性维度 |
| 修改 | 各 `sources/*.py` | 构建SourceCitation对象 |

### Phase 2 变更

| 操作 | 文件 | 说明 |
|------|------|------|
| 新增 | `celery_app.py` | Celery配置 |
| 新增 | `tasks/report_tasks.py` | Celery任务定义 |
| 新增 | `storage_backend.py` | 存储抽象层 |
| 修改 | `routes/reports.py` | ThreadPoolExecutor → Celery |
| 废弃 | `task_queue_persistent.py` | 由Celery替代 |
| 新增 | `docker-compose.yml` | 完整服务编排 |

---

## 五、依赖新增

### Phase 1

```
weasyprint>=53.0
pdfplumber>=0.11.0
Pillow>=10.0.0
```

### Phase 2

```
celery>=5.3.0
redis>=5.0.0
minio>=7.0.0
```

---

## 六、验收标准

### Phase 1

- [ ] 报告输出为九章节结构
- [ ] 每个数据点附带 SourceCitation（至少包含source_name + url）
- [ ] 同时生成 .docx 和 .pdf 文件
- [ ] MinerU可提取PDF中的表格和图表
- [ ] 图表可嵌入Word和PDF报告
- [ ] MinerU不可用时自动降级为pdfplumber
- [ ] 质量评分包含来源可追溯性维度
- [ ] 版本号统一从 config.VERSION 读取
- [ ] 现有API接口保持兼容

### Phase 2

- [ ] Celery Worker可正常执行报告生成任务
- [ ] Redis存储任务状态，进程重启不丢失
- [ ] MinIO可上传/下载报告文件
- [ ] 本地开发可使用LocalStorageBackend
- [ ] docker-compose up 一键启动所有服务
- [ ] API接口行为与Phase 1一致
