# PharmaIntel RESTful API 接口规范

> **版本**: v1.0.0  
> **最后更新**: 2026-04-06  
> **适用版本**: PharmaIntel v0.2.0+  
> **维护者**: 后端开发团队

---

## 目录

1. [概述](#1-概述)
2. [通用规范](#2-通用规范)
3. [API端点总览](#3-api端点总览)
4. [药品查询相关](#4-药品查询相关)
5. [药品搜索与建议](#5-药品搜索与建议)
6. [数据源管理](#6-数据源管理)
7. [报告生成与下载](#7-报告生成与下载)
8. [系统管理与监控](#8-系统管理与监控)
9. [健康检查与监控](#9-健康检查与监控)
10. [数据模型定义](#10-数据模型定义)
11. [错误处理](#11-错误处理)
12. [前后端联调指南](#12-前后端联调指南)
13. [版本兼容性](#13-版本兼容性)

---

## 1. 概述

### 1.1 基本信息

| 项目 | 说明 |
|------|------|
| **基础URL** | `http://localhost:18765` |
| **API前缀** | `/api/v1` (部分旧端点无前缀) |
| **认证方式** | API Key (Header: `X-API-Key`) |
| **数据格式** | JSON (`Content-Type: application/json`) |
| **字符编码** | UTF-8 |
| **API文档** | `/docs` (Swagger UI) |
| **OpenAPI Spec** | `/openapi.json` |

### 1.2 技术栈

- **后端框架**: Python FastAPI
- **前端框架**: React + TypeScript + Vite
- **数据库**: SQLite (tasks.db, pharmaintel.db)
- **缓存**: 内存缓存 + 文件缓存
- **异步处理**: ThreadPoolExecutor + asyncio

### 1.3 设计原则

- ✅ **RESTful风格**: 使用标准HTTP方法(GET/POST/PUT/DELETE)
- ✅ **统一响应格式**: 所有端点返回标准化JSON结构
- ✅ **错误码体系**: 结构化错误信息，便于前端处理
- ✅ **异步优先**: 长时间操作采用异步任务模式
- ✅ **安全第一**: HMAC签名、速率限制、输入校验
- ✅ **可观测性**: 完整的日志、指标、审计追踪

---

## 2. 通用规范

### 2.1 HTTP方法语义

| 方法 | 用途 | 幂等性 | 示例 |
|------|------|--------|------|
| GET | 获取资源 | ✅ 是 | `GET /tasks/{id}` |
| POST | 创建资源/触发操作 | ❌ 否 | `POST /query` |
| PUT | 更新资源 | ✅ 是 | `PUT /admin/config` |
| DELETE | 删除资源 | ✅ 是 | `DELETE /admin/api-keys/{id}` |

### 2.2 统一响应格式

#### 成功响应 (2xx)

```json
{
  "success": true,
  "data": { ... },
  "meta": {
    "request_id": "uuid",
    "timestamp": "2026-04-06T10:30:00Z",
    "duration_ms": 123
  }
}
```

#### 错误响应 (4xx/5xx)

```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "人类可读的错误描述",
    "details": { ... }
  },
  "meta": {
    "request_id": "uuid",
    "timestamp": "2026-04-06T10:30:00Z"
  }
}
```

### 2.3 分页参数

通用分页查询参数:

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `limit` | int | 20 | 返回数量上限 (1-100) |
| `offset` | int | 0 | 偏移量 |

示例:
```
GET /tasks?limit=50&offset=0
```

### 2.4 请求头

| Header | 必填 | 说明 |
|--------|------|------|
| `Content-Type` | POST必填 | `application/json` |
| `X-API-Key` | 可选 | API密钥(认证启用时) |
| `Accept` | 可选 | 响应格式偏好 |

---

## 3. API端点总览

### 3.1 端点统计

| 模块 | 文件 | 端点数 | 说明 |
|------|------|--------|------|
| 药品查询 | routes/query.py | 12 | 任务提交、状态查询、批量操作 |
| 药品搜索 | routes/drugs.py | 5 | INN搜索、智能匹配、建议 |
| 数据源 | routes/sources.py | 13 | 数据源列表、直接查询、健康检查 |
| 报告 | routes/reports.py | 6 | 异步生成、安全下载、审计 |
| 管理 | routes/admin.py | 15 | 配置、用户、API Key、告警 |
| 健康 | routes/health.py | 8 | 探针、指标、详细检查 |
| **总计** | **7个模块** | **59个端点** | |

### 3.2 端点分类图

```
PharmaIntel API
├── 📋 查询模块 (/query, /tasks)
│   ├── POST   /query              # 提交查询任务
│   ├── POST   /query/advanced     # 高级查询(含剂型)
│   ├── POST   /query/batch        # 批量查询
│   ├── GET    /tasks              # 列出所有任务
│   ├── GET    /tasks/recent       # 最近任务
│   ├── GET    /tasks/{id}         # 任务详情
│   └── GET    /tasks/{id}/report  # 下载报告
│
├── 🔍 搜索模块 (/api/drugs)
│   ├── GET    /api/drugs/search       # 模糊搜索
│   ├── GET    /api/drugs/search/inn   # INN标准化
│   ├── GET    /api/drugs/suggestions  # 自动补全
│   └── GET    /api/drugs/stats        # 数据库统计
│
├── 📊 数据源模块 (/sources, /api/*)
│   ├── GET    /sources                # 数据源列表
│   ├── GET    /sources/{name}         # 直接查询
│   ├── POST   /sources/batch          # 批量查询
│   ├── GET    /api/sources/status     # 连接状态
│   ├── GET    /api/fda/{drug}         # FDA快捷查询
│   ├── GET    /api/ema/{drug}         # EMA快捷查询
│   ├── ... (其他8个快捷查询)
│   └── GET    /api/datasources        # 启用的数据源
│
├── 📄 报告模块 (/api/reports)
│   ├── POST   /api/reports/generate      # 创建生成任务
│   ├── GET    /api/reports/status/{id}   # 查询进度
│   ├── GET    /api/reports/download/{id} # 安全下载
│   ├── GET    /api/reports/tasks         # 任务列表
│   └── GET    /api/reports/audit-log     # 审计日志
│
├── ⚙️ 管理模块 (/admin)
│   ├── GET    /admin/stats           # 系统统计
│   ├── GET    /admin/config          # 当前配置
│   ├── POST   /admin/config/update  # 更新配置
│   ├── GET    /admin/cache/status    # 缓存状态
│   ├── POST   /admin/cache/clear     # 清除缓存
│   ├── GET    /admin/users           # 用户列表
│   ├── POST   /admin/users           # 创建用户
│   ├── GET    /admin/api-keys        # Key列表
│   ├── POST   /admin/api-keys        # 创建Key
│   ├── DELETE /admin/api-keys/{id}   # 废弃Key
│   ├── GET    /admin/audit-log       # 审计日志
│   ├── GET    /admin/alerts          # 告警列表
│   ├── POST   /admin/alerts/test     # 测试告警
│   ├── GET    /admin/version         # 版本信息
│   └── GET    /admin/info            # 系统详细信息
│
└── ❤️  健康模块 (/health, /metrics)
    ├── GET    /                    # 根路径
    ├── GET    /health              # 基础健康检查
    ├── GET    /health/detailed     # 详细检查
    ├── GET    /health/ready        # K8s就绪探针
    ├── GET    /health/live         # K8s存活探针
    ├── GET    /health/sources      # 数据源健康
    ├── GET    /metrics             # Prometheus格式
    └── GET    /api/metrics/summary # 监控摘要
```

---

## 4. 药品查询相关

> **源文件**: [routes/query.py](../routes/query.py)

### 4.1 提交药品查询任务

**POST** `/query`

提交一个药品查询任务，系统将异步查询多个数据源并生成综合报告。

#### 请求体

```typescript
interface QueryRequest {
  /** 药品通用名（INN），必填，1-200字符 */
  drug_name: string;
  
  /** 剂型，可选，最大100字符 */
  dosage_form?: string;
  
  /** 规格，可选，最大100字符 */
  specification?: string;
  
  /** 选中的数据源ID列表，可选 */
  selected_datasources?: string[];
}
```

#### 请求示例

```bash
curl -X POST http://localhost:18765/query \
  -H "Content-Type: application/json" \
  -d '{
    "drug_name": "metformin",
    "dosage_form": "tablet",
    "specification": "500mg",
    "selected_datasources": ["fda_drugs", "ema", "pmda"]
  }'
```

#### 响应示例

**成功响应 (200)**:
```json
{
  "task_id": "a1b2c3d4",
  "status": "PENDING",
  "message": "任务 a1b2c3d4 已创建，药品 metformin，请在 /tasks/a1b2c3d4 查询结果"
}
```

**错误响应 (400)**:
```json
{
  "detail": {
    "code": "INVALID_DRUG_NAME",
    "message": "药名不能为空"
  }
}
```

#### 错误码

| HTTP Status | Error Code | 说明 |
|-------------|------------|------|
| 400 | INVALID_DRUG_NAME | 药品名称为空或过长 |
| 400 | VALIDATION_ERROR | 参数校验失败 |
| 500 | PIPELINE_ERROR | Pipeline执行异常 |

#### 业务逻辑

1. 输入校验：drug_name不能为空，长度≤200字符
2. 生成UUID作为task_id（取前8位）
3. 创建任务记录到PersistentTaskQueue
4. 提交到ThreadPoolExecutor异步执行
5. Pipeline超时时间：默认180秒（可通过环境变量`PIPELINE_MAX_TIMEOUT`配置）

#### 前端调用示例

```typescript
// pharmaintel-ui/src/lib/api.ts
export async function submitQuery(
  drugName: string, 
  selectedDatasources?: string[]
): Promise<{ task_id: string }> {
  const body = { drug_name: drugName };
  if (selectedDatasources?.length > 0) {
    body.selected_datasources = selectedDatasources;
  }
  
  const res = await fetch(`${API_BASE}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  
  if (!res.ok) throw new Error(`提交失败: ${res.status}`);
  return res.json();
}
```

---

### 4.2 高级查询（含剂型规格）

**POST** `/query/advanced`

支持指定剂型和规格的增强查询。

#### 请求体

与[4.1 提交药品查询任务](#41-提交药品查询任务)相同。

#### 特殊处理

- 将`drug_name|dosage_form|specification`组合作为查询标识
- 用于需要精确匹配特定制剂的场景

#### 响应格式

同[4.1](#41-提交药品查询任务)，message字段包含剂型规格信息：
```json
{
  "task_id": "e5f6g7h8",
  "status": "PENDING",
  "message": "任务 e5f6g7h8 已创建，药品：metformin（tablet，500mg）"
}
```

---

### 4.3 批量查询

**POST** `/query/batch`

一次性提交多个药品的查询请求。

#### 请求体

```typescript
interface AdvancedQueryRequest {
  queries: QueryRequest[];  // 1-10个查询
}
```

#### 请求示例

```bash
curl -X POST http://localhost:18765/query/batch \
  -H "Content-Type: application/json" \
  -d '{
    "queries": [
      {"drug_name": "metformin"},
      {"drug_name": "omeprazole"},
      {"drug_name": "aspirin"}
    ]
  }'
```

#### 响应示例

```json
{
  "results": [
    {"task_id": "abc123", "status": "PENDING", "message": "..."},
    {"task_id": "def456", "status": "PENDING", "message": "..."},
    {"error": "药名不能为空"}  // 单个查询失败的错误信息
  ]
}
```

#### 限制

- 最大批量数量：**10个**
- 并发执行：每个查询独立线程
- 失败隔离：单个查询失败不影响其他查询

---

### 4.4 查询任务状态

**GET** `/tasks/{task_id}`

轮询查询任务的执行状态和结果。

#### 路径参数

| 参数 | 类型 | 说明 |
|------|------|------|
| task_id | string | 任务ID（8位UUID） |

#### 响应示例

**进行中 (200)**:
```json
{
  "task_id": "a1b2c3d4",
  "status": "RUNNING",
  "message": "正在查询 FDA Drugs...",
  "drug_name": "metformin",
  "done": false,
  "sources_progress": [
    {
      "id": "fda_drugs",
      "name": "FDA (openFDA)",
      "status": "success",
      "message": "完成 (1.2s)",
      "elapsed": 1.2
    },
    {
      "id": "ema",
      "name": "EMA",
      "status": "running",
      "message": "查询中..."
    }
  ]
}
```

**已完成 (200)**:
```json
{
  "task_id": "a1b2c3d4",
  "status": "DONE",
  "message": "查询完成",
  "drug_name": "metformin",
  "done": true,
  "result": {
    "fda_drugs": { ... },
    "ema": { ... },
    "pmda": { ... },
    "report_path": "/output/metformin_report_20260406.docx",
    "llm_status": "completed",
    "total_time": 15.3,
    "datasource_count": 10
  }
}
```

**错误 (404)**:
```json
{
  "detail": {
    "code": "TASK_NOT_FOUND",
    "message": "任务不存在或已过期"
  }
}
```

#### TaskStatus枚举

| 状态 | 说明 | 可用操作 |
|------|------|----------|
| PENDING | 已排队等待 | 等待/取消 |
| RUNNING | 正在执行 | 轮询状态 |
| DONE | 执行完成 | 下载报告 |
| ERROR | 执行失败 | 查看错误信息 |
| CANCELLED | 已取消 | 重新提交 |

#### 前端轮询策略

```typescript
// 推荐轮询间隔：初始2s，逐渐增加到5s
async function pollWithBackoff(taskId: string) {
  let delay = 2000; // 初始2秒
  const maxDelay = 5000; // 最大5秒
  
  while (true) {
    const status = await pollTask(taskId);
    
    if (status.done || status.status === 'ERROR') {
      return status; // 完成
    }
    
    await sleep(delay);
    delay = Math.min(delay * 1.2, maxDelay); // 指数退避
  }
}
```

---

### 4.5 下载报告文件

**GET** `/tasks/{task_id}/report`

下载已完成的查询报告文件（DOCX格式）。

#### 响应

**成功 (200)**:
- Content-Type: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
- Content-Disposition: `attachment; filename="metformin_report.docx"`
- 二进制文件流

**错误 (404)**:
```json
{
  "detail": {
    "code": "REPORT_NOT_FOUND",
    "message": "报告文件不存在"
  }
}
```

#### 注意事项

- 仅在任务状态为DONE时可用
- 报告文件存储在`output/`目录
- 文件保留时间：7天（TTL）

---

### 4.6 列出所有任务

**GET** `/tasks`

获取当前系统中所有任务的基本信息。

#### 响应示例

```json
{
  "count": 42,
  "tasks": [
    {"task_id": "a1b2c3d4", "status": "DONE", "drug": "metformin"},
    {"task_id": "e5f6g7h8", "status": "RUNNING", "drug": "omeprazole"},
    ...
  ]
}
```

---

### 4.7 获取最近任务列表

**GET** `/tasks/recent`

按创建时间倒序返回最近的任务。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| limit | int | 20 | 返回数量 (1-100) |

#### 请求示例

```
GET /tasks/recent?limit=10
```

#### 响应示例

```json
[
  {
    "task_id": "a1b2c3d4",
    "status": "DONE",
    "drug": "metformin",
    "created_at": 1743946200.123
  },
  ...
]
```

---

### 4.8 验证查询参数

**GET** `/api/validate`

在提交查询前验证参数合法性（前端表单预校验）。

#### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| drug_name | string | ✅ | 药品名称 |
| dosage_form | string | ❌ | 剂型 |
| specification | string | ❌ | 规格 |

#### 响应示例

```json
{
  "valid": true,
  "errors": [],
  "warnings": [
    "剂型名称较长，可能影响匹配精度"
  ],
  "normalized": {
    "drug_name": "metformin",
    "dosage_form": "tablet",
    "specification": "500mg"
  }
}
```

#### 校验规则

| 字段 | 规则 | 错误提示 |
|------|------|----------|
| drug_name | 非空，≤200字符 | "药名不能为空" / "药名过长" |
| dosage_form | ≤50字符 | 警告："剂型名称较长..." |
| specification | ≤30字符 | 警告："规格字符串较长..." |

---

### 4.9 获取剂型选项

**GET** `/api/dosage-forms`

返回支持的药品剂型下拉选项。

#### 响应示例

```json
{
  "options": [
    {"value": "tablet", "label": "片剂 (Tablet)"},
    {"value": "capsule", "label": "胶囊 (Capsule)"},
    {"value": "injection", "label": "注射剂 (Injection)"},
    ...
  ]
}
```

---

### 4.10 获取规格选项

**GET** `/api/specifications`

根据剂型返回常用规格选项。

#### 查询参数

| 参数 | 类型 | 说明 |
|------|------|------|
| dosage_form | string | 剂型（用于过滤） |

#### 响应示例

```
GET /api/specifications?dosage_form=tablet
```

```json
{
  "options": [
    {"value": "10mg", "label": "10mg"},
    {"value": "20mg", "label": "20mg"},
    {"value": "500mg", "label": "500mg"},
    ...
  ]
}
```

---

### 4.11 获取表单配置

**GET** `/api/form-config`

返回完整的查询表单配置（用于动态渲染表单）。

#### 响应示例

```json
{
  "fields": [
    {
      "name": "drug_name",
      "type": "text",
      "label": "药品名称",
      "required": true,
      "placeholder": "请输入INN/中文名/品牌名...",
      "validation": {
        "minLength": 1,
        "maxLength": 200
      }
    },
    ...
  ],
  "datasources": [...],
  "dosage_forms": [...]
}
```

---

### 4.12 获取启用的数据源列表

**GET** `/api/datasources`

返回当前配置中已启用的数据源及其属性。

#### 响应示例

```json
{
  "datasources": [
    {
      "id": "fda_drugs",
      "name": "FDA openFDA",
      "name_en": "FDA (openFDA)",
      "icon": "🇺🇸",
      "enabled": true,
      "timeout": 30,
      "order": 1,
      "estimated_duration": 30
    },
    ...
  ],
  "total": 12,
  "enabled_count": 11
}
```

#### DatasourceConfig字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| id | string | 数据源唯一标识 |
| name | string | 中文名称 |
| name_en | string | 英文名称 |
| icon | string | 图标emoji |
| enabled | boolean | 是否启用 |
| timeout | int | 超时时间(秒) |
| order | int | 显示顺序 |
| estimated_duration | int | 预估耗时(秒) |

#### 前端集成

```typescript
// pharmaintel-ui/src/lib/api.ts
export async function fetchDatasources(
  retries: number = 2
): Promise<DatasourcesResponse> {
  const delays = [1000, 2000];
  
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(`${API_BASE}/api/datasources`);
      if (!res.ok) throw new Error(`获取失败: ${res.status}`);
      return await res.json();
    } catch (err) {
      if (attempt < retries) {
        await sleep(delays[attempt]);
      } else {
        throw err; // 最终失败
      }
    }
  }
}
```

---

## 5. 药品搜索与建议

> **源文件**: [routes/drugs.py](../routes/drugs.py)

### 5.1 药品模糊搜索

**GET** `/api/drugs/search`

根据关键词搜索药品，支持中英文、拼音、品牌名等多种输入格式。

#### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| q | string | ✅ | 搜索关键词 (1-100字符) |
| limit | int | ❌ | 返回数量 (1-50，默认10) |
| include_external | bool | ❌ | 是否包含外部数据源 (默认false) |

#### 请求示例

```
GET /api/drugs/search?q=metformin&limit=5&include_external=false
GET /api/drugs/search?q=%E5%A5%A5%E7%BE%8E%E6%8B%89%E5%94%91  # URL编码中文
```

#### 响应示例

```json
{
  "query": "metformin",
  "total": 3,
  "results": [
    {
      "id": "inn_metformin",
      "nameZh": "二甲双胍",
      "nameEn": "Metformin",
      "inn": "metformin",
      "category": "",
      "therapeuticClass": "",
      "aliasesZh": [],
      "aliasesEn": [],
      "source": "inn",
      "confidence": 1.0
    },
    {
      "id": "matcher_metformin",
      "nameZh": "二甲双胍",
      "nameEn": "Metformin",
      "inn": "metformin",
      "source": "matcher",
      "confidence": 0.95
    }
  ],
  "sources_used": ["inn", "matcher"],
  "normalized_query": "metformin"
}
```

#### 搜索策略（三层架构）

```
Layer 1: INN数据库 (<10ms)
  ├─ 精确匹配 (confidence: 1.0)
  ├─ 品牌名映射 (confidence: 0.95)
  ├─ 前缀匹配 (confidence: 0.85-0.9)
  ├─ 包含匹配 (confidence: 0.8)
  └─ 品牌包含 (confidence: 0.75)

Layer 2: DrugMatcher五级匹配 (<50ms)
  └─ 智能匹配算法 (confidence: level/5.0)

Layer 3: 外部数据源 (<2s, 可选)
  ├─ FDA Drugs@FDA (confidence: 0.7)
  └─ EMA欧洲药品管理局 (confidence: 0.7)
```

#### DrugSearchResult结构

```typescript
interface DrugSearchResult {
  id: string;              // 唯一标识
  nameZh: string;          // 中文名
  nameEn: string;          // 英文名/INN
  inn: string;             // 标准化INN
  category: string;        // 分类
  therapeuticClass: string;// 治疗类别
  aliasesZh: string[];     // 中文别名
  aliasesEn: string[];     // 英文别名
  source: string;          // 数据来源
  confidence: number;      // 置信度 (0-1)
}
```

---

### 5.2 INN精确匹配（标准化）

**GET** `/api/drugs/search/inn`

将任意格式的药品名称转换为标准INN（国际非专利名称）。

#### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | ✅ | 待标准化的药品名称 |

#### 请求示例

```
GET /api/drugs/search/inn?name=Prilosec
GET /api/drugs/search/inn?name=%E5%A5%A5%E7%BE%8E%E6%8B%89%E5%94%91
```

#### 响应示例

```json
{
  "original": "Prilosec",
  "normalized": "omeprazole",
  "name_cn": "奥美拉唑",
  "match_level": 4,
  "is_combination": false,
  "is_extended_release": false,
  "dosage_form": "",
  "confidence": 0.8
}
```

#### Match Level说明

| Level | 含义 | 示例 |
|-------|------|------|
| 5 | 完全匹配（INN→INN） | omeprazole → omeprazole |
| 4 | 品牌名→INN | Prilosec → omeprazole |
| 3 | 中文名→INN | 奥美拉唑 → omeprazole |
| 2 | 前缀匹配 | Ome → omeprazole |
| 1 | 包含匹配 | prazol → omeprazole |
| 0 | 未匹配 | xyz → null |

#### 使用场景

✅ **推荐做法**：所有药品查询前先调用此接口标准化
```typescript
// 正确流程
const normalized = await searchDrugINN(userInput);
const result = await submitQuery(normalized.normalized);
```

---

### 5.3 获取药品建议列表

**GET** `/api/drugs/suggestions`

提供自动补全功能的热门药品列表。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| category | string | "" | 治疗类别筛选 |
| limit | int | 20 | 返回数量 (1-100) |
| popular_only | bool | true | 只返回热门药品 |

#### 响应示例

```json
{
  "total": 100,
  "category": "all",
  "results": [
    {
      "id": "inn_metformin",
      "nameZh": "二甲双胍",
      "nameEn": "Metformin",
      "inn": "metformin",
      "source": "inn_popular",
      "confidence": 1.0
    },
    ...
  ]
}
```

---

### 5.4 获取药品数据库统计信息

**GET** `/api/drugs/stats`

返回INN数据库的统计信息（调试/监控用途）。

#### 响应示例

```json
{
  "database": {
    "total_inn": 150,
    "total_brands": 80,
    "total_cn_names": 145,
    "categories": {
      "其他": 150
    }
  },
  "matcher": {
    "available": true,
    "levels": 5,
    "supports_fuzzy_matching": true,
    "supports_combination_drugs": true,
    "supports_brand_mapping": true
  },
  "version": "2.0.0"
}
```

---

## 6. 数据源管理

> **源文件**: [routes/sources.py](../routes/sources.py)

### 6.1 获取可用数据源列表

**GET** `/sources`

返回所有已知的数据源基本信息。

#### 响应示例

```json
{
  "count": 10,
  "sources": [
    {
      "name": "fda_drugs",
      "display_name": "FDA Drugs",
      "description": "美国FDA药品数据库（openFDA API）"
    },
    {
      "name": "ema",
      "display_name": "EMA",
      "description": "欧洲药品管理局（EMA）"
    },
    {
      "name": "pubmed",
      "display_name": "PubMed",
      "description": "生物医学文献数据库"
    },
    ...
  ]
}
```

#### 支持的数据源ID

| ID | 名称 | 数据类型 | 更新频率 |
|----|------|----------|----------|
| fda_drugs | FDA Drugs | JSON/API | 实时 |
| fda_review | FDA Review | PDF | 季度 |
| fda_guidance | FDA Guidance | PDF | 年度 |
| ema | EMA | PDF+JSON | 月度 |
| pmda | PMDA | JSON | 月度 |
| nmpa | NMPA | JSON | 月度 |
| pubmed | PubMed | JSON/API | 实时 |
| cde_reflisted | CDE参比制剂 | JSON | 周度 |
| cde_trials | CDE临床试验 | JSON | 周度 |
| dailymed | DailyMed | XML | 月度 |
| ich_m13a | ICH M13A | PDF | 年度 |

---

### 6.2 直接查询指定数据源

**GET** `/sources/{source_name}`

绕过Pipeline，直接查询单个数据源（调试/测试用途）。

#### 路径参数

| 参数 | 类型 | 说明 |
|------|------|------|
| source_name | string | 数据源ID（见6.1） |

#### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| drug_name | string | ✅ | 药品名称 |

#### 请求示例

```
GET /sources/fda_drugs?drug_name=metformin
GET /sources/ema?drug_name=omeprazole
```

#### 响应示例

```json
{
  "source": "fda_drugs",
  "drug_name": "metformin",
  "result": {
    "generic_name": "Metformin Hydrochloride",
    "brand_names": ["Glucophage", "Fortamet"],
    ...
  },
  "elapsed_seconds": 1.23
}
```

#### 错误响应 (404)

```json
{
  "detail": "未知数据源: unknown_source"
}
```

---

### 6.3 批量查询数据源

**POST** `/sources/batch`

并行查询多个数据源（性能测试/对比分析）。

#### 查询参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| drug_name | string | ✅ | 药品名称 |
| sources | string | ❌ | 逗号分隔的数据源列表（默认4个核心源） |

#### 请求示例

```
POST /sources/batch?drug_name=metformin&sources=fda_drugs,ema,pubmed,cde_reflisted
```

#### 响应示例

```json
{
  "drug_name": "metformin",
  "total_requested": 4,
  "successful": 3,
  "failed": 1,
  "results": [
    {"source": "fda_drugs", "result": {...}, "elapsed_seconds": 1.2},
    {"source": "ema", "result": {...}, "elapsed_seconds": 2.3},
    {"source": "pubmed", "result": {...}, "elapsed_seconds": 0.8}
  ],
  "errors": [
    {"source": "cde_reflisted", "error": "Connection timeout"}
  ]
}
```

#### 性能特性

- **并发执行**: 使用`asyncio.gather()`并行查询
- **容错处理**: 单个数据源失败不影响其他
- **错误限制**: 最多返回5个错误详情

---

### 6.4 各数据源连接状态

**GET** `/api/sources/status`

检查各外部数据源的连接健康状况。

#### 响应示例

```json
{
  "fda_drugs": {
    "status": "healthy",
    "response_time_ms": 120,
    "last_check": "2026-04-06T10:00:00Z",
    "message": "OK"
  },
  "ema": {
    "status": "healthy",
    "response_time_ms": 230,
    "last_check": "2026-04-06T10:00:00Z",
    "message": "OK"
  },
  "pubmed": {
    "status": "error",
    "response_time_ms": null,
    "message": "Connection refused"
  },
  "llm": {
    "status": "not_configured",
    "message": "LLM service not configured"
  }
}
```

#### Status枚举

| 状态 | 说明 | 建议 |
|------|------|------|
| healthy | 正常可用 | ✅ 可以查询 |
| degraded | 性能下降 | ⚠️ 可能较慢 |
| error | 不可用 | ❌ 避免查询 |
| not_configured | 未配置 | ℹ️ 功能不可用 |
| unknown | 检查失败 | 🔍 手动验证 |

---

### 6.5 快捷查询接口系列

以下是一组便捷的单数据源查询端点，适用于前端快速展示：

#### 6.5.1 FDA快速查询

**GET** `/api/fda/{drug}`

```bash
curl http://localhost:18765/api/fda/metformin
```

响应:
```json
{"source": "fda_drugs", "data": {...}}
```

#### 6.5.2 EMA快速查询

**GET** `/api/ema/{drug}`

#### 6.5.3 PubMed文献查询

**GET** `/api/pubmed/{drug}`

#### 6.5.4 CDE参比制剂查询

**GET** `/api/cde/{drug}`

#### 6.5.5 PMDA日本药品查询

**GET** `/api/pmda/{drug}`

#### 6.5.6 NMPA中国药监局查询

**GET** `/api/nmpa/{drug}`

#### 6.5.7 ICH M13A指南查询

**GET** `/api/ich/{drug}`

#### 6.5.8 DailyMed标签查询

**GET** `/api/dailymed/{drug}`

> **注意**: 这些快捷接口在出错时返回`{"error": "...", "source": "..."}`而非HTTP错误，便于前端统一处理。

---

### 6.6 快捷药品信息查询

**GET** `/api/drug/{drug_name}`

返回药品的中文名称映射（轻量级接口）。

#### 响应示例

```json
{
  "query": "metformin",
  "chinese_name": "二甲双胍",
  "normalized": "metformin",
  "has_chinese_mapping": true
}
```

---

## 7. 报告生成与下载

> **源文件**: [routes/reports.py](../routes/reports.py)

⚠️ **重要**: 此模块实现了完整的安全机制，包括HMAC签名、速率限制、单次下载等。

### 7.1 创建异步报告生成任务

**POST** `/api/reports/generate`

提交报告生成请求，后台异步执行完整流程：查询数据源 → LLM分析 → 生成文件。

#### 请求体

```typescript
interface ReportGenerateRequest {
  /** 药品名称，必填，1-200字符 */
  drug_name: string;
  
  /** 输出格式，默认docx */
  format?: "docx" | "pdf" | "markdown" | "zip";
  
  /** 是否包含字段映射报告，默认true */
  include_mapping_report?: boolean;
  
  /** 是否包含LLM分析报告，默认true */
  include_llm_report?: boolean;
}
```

#### 请求示例

```bash
curl -X POST http://localhost:18765/api/reports/generate \
  -H "Content-Type: application/json" \
  -d '{
    "drug_name": "metformin",
    "format": "docx",
    "include_mapping_report": true,
    "include_llm_report": true
  }'
```

#### 响应示例 (200)

```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "processing",
  "created_at": "2026-04-06T10:30:00Z",
  "estimated_time_seconds": 30
}
```

#### 限流规则

| 维度 | 限制 | 说明 |
|------|------|------|
| 频率 | 每 IP 每10分钟5次 | 防止滥用 |
| 并发 | 最大4个工作线程 | 资源保护 |
| 文件大小 | 50MB上限 | 存储保护 |

#### 错误响应

**400 - 格式不支持**:
```json
{
  "detail": {
    "code": "INVALID_FORMAT",
    "message": "不支持的格式: txt，可选值: docx, pdf, markdown, zip"
  }
}
```

**429 - 频率限制**:
```json
{
  "detail": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "报告生成频率超限，每 10 分钟最多 5 次",
    "retry_after": 300
  }
}
```

#### 报告生成流程

```
提交请求 (POST /generate)
    ↓
创建任务 → 记录审计日志
    ↓
后台线程池执行:
  1. querying_sources (10%)   ← 查询12个数据源
  2. parsing_data (40%)        ← 解析原始数据
  3. generating_llm_report (60%) ← LLM分析（可选）
  4. generating_file (80%)     ← 生成最终文件
  5. completed (100%)          ✓ 生成下载链接
    ↓
返回 download_url (含HMAC签名)
```

---

### 7.2 轮询报告生成进度

**GET** `/api/reports/status/{task_id}`

查询异步报告生成任务的当前状态。

#### 路径参数

| 参数 | 类型 | 说明 |
|------|------|------|
| task_id | string | UUID格式的任务ID |

#### 响应示例

**处理中 (200)**:
```json
{
  "task_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "processing",
  "progress": 65,
  "phase": "generating_llm_report",
  "message": "正在生成 LLM 分析报告...",
  "download_url": null,
  "error": null
}
```

**已完成 (200)**:
```json
{
  "task_id": "550e8400-...",
  "status": "completed",
  "progress": 100,
  "phase": "completed",
  "message": "报告生成完成",
  "download_url": "/api/reports/download/550e8400-...?sig=abc123&exp=1743948000",
  "error": null
}
```

**失败 (200)**:
```json
{
  "task_id": "550e8400-...",
  "status": "failed",
  "progress": 45,
  "phase": "error",
  "message": "报告生成失败: ConnectionError",
  "download_url": null,
  "error": "ConnectionError: ..."
}
```

**任务不存在 (404)**:
```json
{
  "detail": {
    "code": "TASK_NOT_FOUND",
    "message": "任务不存在或已过期被清理"
  }
}
```

#### Status枚举与Phase说明

| status | phase | 说明 | 进度范围 |
|--------|-------|------|----------|
| pending | queued | 排队等待 | 0% |
| processing | initializing | 初始化 | 5% |
| processing | querying_sources | 查询数据源 | 10-35% |
| processing | parsing_data | 解析数据 | 40% |
| processing | generating_llm_report | LLM分析 | 60% |
| processing | generating_file | 生成文件 | 80% |
| completed | completed | 完成 | 100% |
| failed | error | 失败 | 最后进度 |

---

### 7.3 一次性安全下载报告

**GET** `/api/reports/download/{file_uuid}`

通过HMAC-SHA256签名验证的安全下载接口。

#### 路径参数

| 参数 | 类型 | 说明 |
|------|------|------|
| file_uuid | string | 报告任务ID |

#### 必需查询参数

| 参数 | 类型 | 说明 |
|------|------|------|
| sig | string | HMAC-SHA256签名 |
| exp | float | 过期时间戳(Unix秒) |

#### 完整下载URL示例

```
GET /api/reports/download/550e8400-e29b-41d4-a716-446655440000?sig=a1b2c3d4e5f6...&exp=1743948000
```

#### 响应

**成功 (200)**:
- 对应格式的文件流
- Content-Type取决于format:
  - docx: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
  - pdf: `application/pdf`
  - markdown: `text/markdown; charset=utf-8`
  - zip: `application/zip`
- Headers:
  ```
  Content-Disposition: attachment; filename="metformin_report.docx"
  Cache-Control: no-store, no-cache, must-revalidate
  X-Content-Type-Options: nosniff
  ```

#### 安全机制详解

```
1. 签名验证 (HMAC-SHA256)
   └─ algorithm: HMAC(secret, "{file_uuid}:{exp}")
   └─ 防止URL篡改和伪造

2. 过期检查
   └─ 默认30分钟有效期 (REPORT_DOWNLOAD_EXPIRE_SECONDS)
   └─ 超过过期时间返回 410 Gone

3. 单次下载限制
   └─ 下载后立即失效 (download_count >= 1)
   └─ 再次访问返回 410 Gone

4. 文件大小限制
   └─ 最大50MB (MAX_FILE_SIZE_BYTES)
   └─ 超限返回 413 Payload Too Large

5. 文件路径随机化
   └─ 使用token_hex(4)防止路径猜测
```

#### 错误响应

| HTTP Status | Code | 场景 |
|-------------|------|------|
| 400 | MISSING_SIGNATURE | 缺少sig/exp参数 |
| 400 | INVALID_EXPIRATION | exp格式错误 |
| 403 | INVALID_SIGNATURE | 签名不匹配 |
| 404 | FILE_NOT_FOUND | 文件不存在 |
| 404 | REPORT_NOT_READY | 报告未生成完成 |
| 410 | LINK_EXPIRED | 链接已过期 |
| 410 | LINK_USED | 链接已使用过 |
| 413 | FILE_TOO_LARGE | 文件超过50MB |

#### 前端下载实现

```typescript
async function downloadReportSecure(downloadUrl: string): Promise<Blob> {
  const response = await fetch(downloadUrl);
  
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    switch (response.status) {
      case 410:
        throw new Error("下载链接已过期或已使用");
      case 403:
        throw new Error("下载链接无效");
      default:
        throw new Error(error.detail?.message || "下载失败");
    }
  }
  
  return await response.blob();
}

// 触发浏览器下载
function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
```

---

### 7.4 列出报告任务

**GET** `/api/reports/tasks`

管理接口：查看所有报告生成任务的状态。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| limit | int | 20 | 返回数量 (1-100) |

#### 响应示例

```json
{
  "count": 15,
  "tasks": [
    {
      "task_id": "550e8400-...",
      "drug_name": "metformin",
      "status": "completed",
      "progress": 100,
      "phase": "completed",
      "format": "docx",
      "created_at": 1743946200.123
    },
    ...
  ]
}
```

---

### 7.5 报告操作审计日志

**GET** `/api/reports/audit-log`

查看报告生成和下载的操作记录（安全审计）。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| operation | string | null | 筛选操作类型 |
| limit | int | 50 | 返回数量 (1-500) |

#### operation类型

| 值 | 说明 |
|----|------|
| report_generate | 报告生成 |
| report_download | 报告下载 |

#### 响应示例

```json
{
  "count": 100,
  "logs": [
    {
      "timestamp": "2026-04-06T10:30:00Z",
      "operation": "report_generate",
      "ip": "192.168.1.100",
      "drug_name": "metformin",
      "status": "completed",
      "file_name": "metformin_report.docx",
      "file_size": 2457600,
      "details": {
        "task_id": "550e8400-...",
        "format": "docx"
      }
    },
    ...
  ]
}
```

---

## 8. 系统管理与监控

> **源文件**: [routes/admin.py](../routes/admin.py)

⚠️ **权限要求**: 大部分管理接口需要管理员权限（当AUTH_ENABLED=true时）。

### 8.1 系统统计信息

**GET** `/admin/stats`

获取任务队列、存储、最近活动等统计数据。

#### 响应示例

```json
{
  "tasks": {
    "total": 150,
    "pending": 5,
    "running": 3,
    "completed": 140,
    "failed": 2
  },
  "storage": {
    "output_dir": "d:/agent/0.PharmaIntel/output",
    "output_size_bytes": 104857600,
    "output_size_mb": 100.0
  },
  "recent_drugs": [
    {"task_id": "abc123", "drug_name": "metformin", "status": "DONE", "created_at": 1743946200}
  ],
  "server_time": 1743946800.456,
  "server_info": {
    "python_version": "3.12.0",
    "platform": "Windows-10-10.0.19045",
    "pid": 12345,
    "uptime": 86400.5
  }
}
```

---

### 8.2 获取当前配置

**GET** `/admin/config`

返回运行时配置（脱敏处理，不含敏感信息）。

#### 响应示例

```json
{
  "environment": "development",
  "debug": false,
  "auth_enabled": false,
  "log_level": "INFO",
  "max_query_length": 200,
  "version": "0.2.0"
}
```

> ⚠️ **安全**: 不返回数据库密码、API密钥等敏感配置项

---

### 8.3 更新运行时配置

**POST** `/admin/config/update`

动态修改部分配置项（无需重启服务）。

#### 请求体

```typescript
interface ConfigUpdateRequest {
  key: string;   // 配置项名称
  value: string; // 新值
}
```

#### 允许修改的配置项

| key | type | 说明 |
|-----|------|------|
| LOG_LEVEL | string | 日志级别 (DEBUG/INFO/WARNING/ERROR) |
| DEBUG | bool | 调试模式开关 |

#### 请求示例

```bash
curl -X POST http://localhost:18765/admin/config/update \
  -H "Content-Type: application/json" \
  -d '{"key": "LOG_LEVEL", "value": "DEBUG"}'
```

#### 响应示例

```json
{
  "key": "LOG_LEVEL",
  "old_value": "INFO",
  "new_value": "DEBUG",
  "updated_at": 1743946800.789
}
```

#### 错误 (400)

```json
{"detail": "不允许修改配置项: DATABASE_URL"}
```

---

### 8.4 缓存状态

**GET** `/admin/cache/status`

查看内存缓存的统计信息。

#### 响应示例

```json
{
  "cache_hits": 1250,
  "cache_misses": 350,
  "hit_rate": 0.78,
  "size_mb": 45.6,
  "entries_count": 890,
  "oldest_entry_age_seconds": 3600
}
```

---

### 8.5 清除缓存

**POST** `/admin/cache/clear**

清空所有内存缓存（谨慎操作）。

#### 响应示例

```json
{
  "cleared": 890,
  "timestamp": 1743946800.123
}
```

> ⚠️ **影响**: 清除后首次查询会变慢（冷启动），但不会丢失持久化数据

---

### 8.6 用户管理

#### 8.6.1 用户列表

**GET** `/admin/users`

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| limit | int | 50 | 返回数量 (1-200) |

#### 响应示例

```json
{
  "users": [
    {
      "user_id": "usr_001",
      "username": "admin",
      "role": "ADMIN",
      "created_at": "2026-01-01T00:00:00Z",
      "last_login": "2026-04-06T10:00:00Z"
    }
  ],
  "total": 1
}
```

#### 8.6.2 创建用户

**POST** `/admin/users`

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| username | string | ✅ | 用户名 |
| role | string | "user" | 角色 (user/admin/service) |

---

### 8.7 API Key管理

#### 8.7.1 API Key列表

**GET** `/admin/api-keys`

#### 响应示例

```json
{
  "keys": [
    {
      "key_id": "key_abc123",
      "name": "Production API",
      "role": "SERVICE",
      "created_at": "2026-01-01T00:00:00Z",
      "expires_at": "2027-01-01T00:00:00Z",
      "last_used_at": "2026-04-06T10:00:00Z"
    }
  ],
  "total": 1
}
```

> ⚠️ **安全**: 不返回Key的明文值（仅显示key_id）

#### 8.7.2 创建API Key

**POST** /admin/api-keys**

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| name | string | ✅ | Key名称/用途描述 |
| role | string | "service" | 角色 |
| expires_in | int | null | 有效期(秒)，null=永不过期 |

#### 响应示例

```json
{
  "key": "pharma_live_sk_abc123def456...",  // ⚠️ 仅此一次显示明文！
  "key_id": "key_xyz789",
  "role": "SERVICE",
  "expires_at": "2027-04-06T00:00:00Z",
  "warning": "请妥善保存此Key，之后将无法再次查看明文"
}
```

> 🔴 **重要**: 务必立即保存返回的key值，系统不会再次显示！

#### 8.7.3 废弃API Key

**DELETE** `/admin/api-keys/{key_id}`

#### 响应示例 (200)

```json
{"revoked": true, "key_id": "key_xyz789"}
```

#### 错误 (404)

```json
{"detail": "Key不存在或已废弃"}
```

---

### 8.8 审计日志

**GET** `/admin/audit-log`

查看系统操作的审计追踪记录。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| limit | int | 100 | 返回数量 (1-1000) |
| operation | string | null | 操作类型筛选 |

#### 响应示例

```json
{
  "logs": [
    {
      "log_id": "log_001",
      "timestamp": "2026-04-06T10:30:00Z",
      "user_id": "usr_001",
      "operation": "API_KEY_CREATED",
      "resource_type": "api_key",
      "resource_id": "key_xyz789",
      "ip_address": "192.168.1.100",
      "details": {"name": "Production API"},
      "success": true
    }
  ],
  "total": 500
}
```

---

### 8.9 告警管理

#### 8.9.1 告警列表

**GET** `/admin/alerts`

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| level | string | null | 告警级别筛选 (info/warning/error/critical) |

#### 响应示例

```json
{
  "alerts": [
    {
      "alert_id": "alt_001",
      "level": "warning",
      "title": "FDA API延迟升高",
      "message": "FDA openFDA API响应时间 > 5s",
      "created_at": "2026-04-06T10:25:00Z",
      "acknowledged": false,
      "resolved": false
    }
  ],
  "total": 3
}
```

#### 8.9.2 测试告警通道

**POST** `/admin/alerts/test`

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| channel | string | "log" | 通知渠道 (log/email/webhook/slack) |

#### 响应示例

```json
{"success": true, "channel": "log"}
```

---

### 8.10 版本信息

**GET** `/admin/version`

#### 响应示例

```json
{
  "version": "0.2.0",
  "phase": "3",
  "build_time": "2026-04-06 14:30:00",
  "git_commit": "phase3-mvp"
}
```

---

### 8.11 系统详细信息

**GET** `/admin/info`

返回详细的系统和进程信息（运维排障用）。

#### 响应示例

```json
{
  "system": {
    "platform": "Windows-10-10.0.19045",
    "python": "3.12.0",
    "hostname": "DESKTOP-ABC123"
  },
  "process": {
    "pid": 12345,
    "memory_mb": 256.8,
    "cpu_percent": 15.3,
    "threads": 12,
    "create_time": 1743860400.0
  },
  "paths": {
    "base_dir": "d:/agent/0.PharmaIntel",
    "output_dir": "d:/agent/0.PharmaIntel/output",
    "data_dir": "d:/agent/0.PharmaIntel/data"
  }
}
```

---

## 9. 健康检查与监控

> **源文件**: [routes/health.py](../routes/health.py)

### 9.1 基础健康检查

**GET** `/health`

轻量级健康检查端点，适合负载均衡器高频探测。

#### 响应示例 (200)

```json
{
  "status": "ok",
  "version": "0.2.0",
  "uptime": 86400,
  "timestamp": "2026-04-06T10:30:00Z"
}
```

#### 使用场景

- Kubernetes liveness probe
- 负载均衡器健康检查
- 监控系统基础探测
- Docker HEALTHCHECK

#### 探测频率建议

| 环境 | 频率 | 超时 |
|------|------|------|
| 生产 | 10s | 2s |
| 预发布 | 30s | 5s |
| 开发 | 60s | 10s |

---

### 9.2 详细健康检查

**GET** `/health/detailed`

全面的系统健康诊断报告。

#### 查询参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| include_external | bool | true | 是否检查外部API |
| include_system | bool | true | 是否检查系统资源 |

#### 响应示例

```json
{
  "status": "healthy",
  "checks": {
    "database": {
      "status": "healthy",
      "response_time_ms": 5,
      "message": "SQLite connection OK"
    },
    "cache": {
      "status": "healthy",
      "response_time_ms": 1,
      "message": "Memory cache OK"
    },
    "disk_space": {
      "status": "healthy",
      "usage_percent": 45.2,
      "message": "Disk space OK (45.2% used)"
    },
    "memory": {
      "status": "degraded",
      "usage_percent": 82.5,
      "message": "Memory usage high (82.5%)"
    },
    "external_apis": {
      "fda_openfda": {
        "status": "healthy",
        "response_time_ms": 120
      },
      "ema_epar": {
        "status": "healthy",
        "response_time_ms": 230
      },
      "pubmed_eutils": {
        "status": "error",
        "message": "Connection timeout"
      },
      "llm_service": {
        "status": "not_configured"
      }
    }
  },
  "timestamp": "2026-04-06T10:30:00Z",
  "overall_status": "degraded"
}
```

#### 检查项目清单

| 检查项 | 类型 | 耗时 | 说明 |
|--------|------|------|------|
| database | 内部 | <10ms | SQLite连接测试 |
| cache | 内部 | <1ms | 内存缓存读写测试 |
| disk_space | 系统 | <5ms | 磁盘空间检查 |
| memory | 系统 | <2ms | 内存使用率 |
| fda_openfda | 外部 | <2s | FDA API连通性 |
| ema_epar | 外部 | <3s | EMA网站可达性 |
| pubmed_eutils | 外部 | <2s | PubMed API |
| llm_service | 外部 | <1s | LLM服务状态 |

---

### 9.3 Kubernetes就绪探针

**GET** `/health/ready`

判断服务是否准备好接收流量。

#### 响应示例

**就绪 (200)**:
```json
{
  "ready": true,
  "checks": {
    "database": true,
    "cache": true
  }
}
```

**未就绪 (503)**:
```json
{
  "ready": false,
  "checks": {
    "database": false,
    "cache": true
  },
  "reason": "Database connection failed"
}
```

#### K8s配置示例

```yaml
readinessProbe:
  httpGet:
    path: /health/ready
    port: 18765
  initialDelaySeconds: 10
  periodSeconds: 10
  failureThreshold: 3
```

---

### 9.4 Kubernetes存活探针

**GET** `/health/live`

判断容器是否需要重启。

#### 响应示例 (200)

```json
{
  "alive": true,
  "pid": 12345,
  "uptime_seconds": 86400
}
```

#### K8s配置示例

```yaml
livenessProbe:
  httpGet:
    path: /health/live
    port: 18765
  initialDelaySeconds: 30
  periodSeconds: 30
  failureThreshold: 3
```

---

### 9.5 数据源健康检查

**GET** `/health/sources`

专门检查各数据源的连接质量。

#### 响应示例

```json
{
  "checked_at": 1743946800.123,
  "sources": [
    {
      "id": "fda_drugs",
      "name": "FDA openFDA",
      "status": "healthy",
      "response_time_ms": 120,
      "last_success": "2026-04-06T10:29:58Z",
      "consecutive_failures": 0
    },
    {
      "id": "pubmed",
      "name": "PubMed",
      "status": "unhealthy",
      "response_time_ms": null,
      "last_error": "Connection timeout after 5000ms",
      "consecutive_failures": 3
    }
  ],
  "summary": {
    "total": 4,
    "healthy": 3,
    "degraded": 0,
    "unhealthy": 1
  }
}
```

---

### 9.6 Prometheus指标端点

**GET** `/metrics`

返回Prometheus格式的监控指标。

#### 格式

```
# TYPE pharma_requests_total counter
pharma_requests_total{method="POST",endpoint="/query"} 1500.0

# TYPE pharma_request_duration_seconds histogram
pharma_request_duration_seconds_bucket{method="POST",endpoint="/query",le="0.1"} 100.0
pharma_request_duration_seconds_bucket{method="POST",endpoint="/query",le="0.5"} 800.0
pharma_request_duration_seconds_bucket{method="POST",endpoint="/query",le="1.0"} 1200.0
pharma_request_duration_seconds_bucket{method="POST",endpoint="/query",le="+Inf"} 1500.0
pharma_request_duration_seconds_sum 850.5
pharma_request_duration_seconds_count 1500.0

# TYPE pharma_active_tasks gauge
pharma_active_tasks 5.0

# TYPE pharma_cache_hit_rate gauge
pharma_cache_hit_rate 0.78
```

#### 关键指标

| 指标名 | 类型 | 说明 |
|--------|------|------|
| pharma_requests_total | Counter | 总请求数(按方法+端点) |
| pharma_request_duration_seconds | Histogram | 请求耗时分布 |
| pharma_active_tasks | Gauge | 当前活跃任务数 |
| pharma_tasks_total | Counter | 任务总数 |
| pharma_task_duration_seconds | Histogram | 任务执行耗时 |
| pharma_cache_hit_rate | Gauge | 缓存命中率 |
| pharma_errors_total | Counter | 错误计数(按错误码) |
| pharma_datasource_queries_total | Counter | 数据源查询次数 |
| pharma_datasource_query_duration | Histogram | 数据源查询耗时 |

---

### 9.7 监控指标摘要

**GET** `/api/metrics/summary`

返回人类可读的监控摘要（仪表盘用）。

#### 响应示例

```json
{
  "requests": {
    "total_24h": 15000,
    "success_rate": 0.98,
    "avg_latency_ms": 250,
    "p50_latency_ms": 180,
    "p99_latency_ms": 1200
  },
  "tasks": {
    "active": 5,
    "completed_24h": 1200,
    "failed_24h": 25,
    "avg_execution_time_s": 18.5
  },
  "datasources": {
    "fda_drugs": {
      "queries_24h": 3000,
      "success_rate": 0.99,
      "avg_response_time_ms": 120
    },
    "ema": {
      "queries_24h": 2800,
      "success_rate": 0.97,
      "avg_response_time_ms": 230
    }
  },
  "system": {
    "uptime_hours": 720,
    "memory_usage_percent": 65.2,
    "cpu_usage_percent": 25.8,
    "disk_usage_percent": 45.0
  },
  "timestamp": "2026-04-06T10:30:00Z"
}
```

---

## 10. 数据模型定义

> **源文件**: [models/query_request.py](../models/query_request.py)

### 10.1 枚举类型

#### DataSourceType (数据源类型)

```typescript
enum DataSourceType {
  CDE_REF_LISTED = "cde_reflisted"    // CDE参比制剂
  FDA_DRUGS = "fda_drugs"              // FDA药品库
  FDA_GUIDANCE = "fda_guidance"        // FDA指南
  EMA = "ema"                          // 欧洲药品局
  PMDA = "pmda"                        // 日本PMDA
  NMPA = "nmpa"                        // 中国NMPA
  PUBMED = "pubmed"                   // PubMed文献
  DAILYMED = "dailymed"               // DailyMed标签
  ICH_M13A = "ich_m13a"              // ICH M13A指南
  FDA_REVIEW = "fda_review"           // FDA审评报告
  CDE_TRIALS = "cde_trials"           // CDE临床试验
  CDE_YZXpj = "cde_yzxpj"            // CDE一致性评价
}
```

#### LanguageCode (语言代码)

```typescript
enum LanguageCode {
  ZH = "zh"  // 中文
  EN = "en"  // English
  JA = "ja"  // 日本語
}
```

#### QueryStatus (查询状态)

```typescript
enum QueryStatus {
  PENDING = "pending"      // 等待执行
  RUNNING = "running"      // 执行中
  COMPLETED = "completed"  // 成功完成
  FAILED = "failed"        // 执行失败
  PARTIAL = "partial"      // 部分完成
}
```

---

### 10.2 QueryRequest (查询请求模型)

```typescript
interface QueryRequest {
  // === 必填字段 ===
  drug_name: string;  // 主要药品名称 (1-200字符)
  
  // === 可选字段 ===
  aliases?: string[];              // 别名列表 (用于多名称匹配)
  language?: LanguageCode;         // 输出语言 (默认ZH)
  data_sources?: DataSourceType[]; // 指定数据源 (空=全部)
  
  enable_cache?: boolean;              // 是否启用缓存 (默认true)
  timeout_seconds?: number;            // 单源超时时间 (默认30s)
  max_results_per_source?: number;     // 每源最大结果数 (默认10)
  require_full_text?: boolean;         // 要求全文/PDF (默认false)
  min_data_quality_score?: number;     // 最低质量分数 (0-1, 默认0.7)
  
  // === 自动生成字段 ===
  query_id: string;      // 唯一标识符 (自动生成)
  created_at: DateTime;  // 创建时间 (自动生成)
}
```

#### 校验规则

| 字段 | 规则 | 错误提示 |
|------|------|----------|
| drug_name | 非空 | "drug_name 不能为空" |
| min_data_quality_score | 0 ≤ x ≤ 1 | "必须在 0-1 范围内" |
| timeout_seconds | x > 0 | "必须大于 0" |

#### 序列化示例

```python
from models.query_request import QueryRequest, LanguageCode, DataSourceType

req = QueryRequest(
    drug_name="奥司他韦",
    aliases=["Oseltamivir", "达菲"],
    language=LanguageCode.ZH,
    timeout_seconds=25
)

print(req.to_json())
# {
#   "drug_name": "奥司他韦",
#   "aliases": ["Oseltamivir", "达菲"],
#   "language": "zh",
#   "data_sources": [],
#   "enable_cache": true,
#   "timeout_seconds": 25,
#   "query_id": "a1b2c3d4",
#   "created_at": "2026-04-06T10:30:00"
# }

# 反序列化
req2 = QueryRequest.from_json(req.to_json())
assert req2.drug_name == "奥司他韦"
```

---

### 10.3 QueryResult (单源查询结果)

```typescript
interface QueryResult {
  // === 标识字段 ===
  query_id: string;           // 关联的查询ID
  datasource_id: string;      // 数据源标识
  datasource_name: string;    // 数据源显示名称
  
  // === 结果字段 ===
  status: QueryStatus;        // 查询状态
  data: any;                  // 查询结果数据 (dict/list/null)
  quality_score: number;      // 质量评分 (0-1)
  error_message: string;      // 错误信息 (如有)
  
  // === 元数据 ===
  execution_time_ms: number;  // 执行耗时 (毫秒)
  timestamp: DateTime;        // 结果生成时间
  metadata: Record<string, any>;  // 额外元数据
}
```

#### 属性方法

```python
result = QueryResult(
    query_id="abc123",
    datasource_id="fda_drugs",
    datasource_name="FDA Drugs",
    status=QueryStatus.COMPLETED,
    data={"generic_name": "Metformin"},
    quality_score=0.95,
    execution_time_ms=1200
)

result.is_success      # True
result.has_data        # True
result.to_dict()       # 序列化为字典
result.to_json()       # 序列化为JSON字符串
```

---

### 10.4 StandardizedQueryResponse (聚合响应)

```typescript
interface StandardizedQueryResponse {
  query_request: QueryRequest;      // 原始查询请求
  results: QueryResult[];           // 各数据源的结果列表
  
  overall_status: QueryStatus;      // 整体状态
  total_sources: number;            // 总数据源数
  success_count: number;            // 成功数
  failed_count: number;             // 失败数
  
  start_time: DateTime;             // 查询开始时间
  end_time: DateTime | null;        // 查询结束时间
  total_execution_time_ms: number;  // 总执行时间 (毫秒)
}
```

#### 状态计算逻辑

```
if success_count == total_sources:
    overall_status = COMPLETED
elif failed_count == total_sources:
    overall_status = FAILED
elif success_count > 0:
    overall_status = PARTIAL
else:
    overall_status = RUNNING
```

#### 使用示例

```python
response = StandardizedQueryResponse(
    query_request=req,
    results=[result1, result2, result3]
)

response.add_result(result4)           # 添加结果
response.finalize()                     # 完成查询
response.get_result_by_datasource("fda_drugs")  # 按数据源查找
response.get_successful_results()       # 获取成功结果
response.get_failed_results()           # 获取失败结果
response.to_json()                      # 序列化
```

---

## 11. 错误处理

### 11.1 标准错误码体系

| 错误码 | HTTP状态 | 类别 | 说明 | 建议处理 |
|--------|----------|------|------|----------|
| VALIDATION_ERROR | 400 | 客户端 | 请求参数校验失败 | 检查参数格式 |
| INVALID_DRUG_NAME | 400 | 客户端 | 药品名称无效 | 提示用户重新输入 |
| EMPTY_QUERY | 400 | 客户端 | 搜索关键词为空 | 必填字段提示 |
| EMPTY_NAME | 400 | 客户端 | 药品名称为空 | 必填字段提示 |
| INVALID_FORMAT | 400 | 客户端 | 不支持的文件格式 | 展示可选格式列表 |
| UNAUTHORIZED | 401 | 认证 | 未提供或无效API Key | 引导登录/申请Key |
| FORBIDDEN | 403 | 权限 | 无权限访问该资源 | 提示联系管理员 |
| TASK_NOT_FOUND | 404 | 资源 | 任务不存在或已过期 | 提示重新提交 |
| REPORT_NOT_FOUND | 404 | 资源 | 报告文件不存在 | 重新生成报告 |
| FILE_NOT_FOUND | 404 | 资源 | 下载文件不存在 | 重新生成 |
| METHOD_NOT_ALLOWED | 405 | 协议 | 不支持的HTTP方法 | 检查HTTP方法 |
| RATE_LIMIT_EXCEEDED | 429 | 限流 | 请求频率超限 | 显示retry_after |
| MISSING_SIGNATURE | 400 | 安全 | 缺少签名参数 | 检查URL完整性 |
| INVALID_SIGNATURE | 403 | 安全 | 签名验证失败 | 重新获取下载链接 |
| LINK_EXPIRED | 410 | 安全 | 下载链接已过期 | 重新生成报告 |
| LINK_USED | 410 | 安全 | 链接已使用过 | 重新生成报告 |
| FILE_TOO_LARGE | 413 | 资源 | 文件过大 | 联系管理员 |
| INTERNAL_ERROR | 500 | 服务端 | 服务器内部错误 | 重试或联系技术支持 |
| PIPELINE_ERROR | 500 | 服务端 | Pipeline执行异常 | 查看任务错误详情 |
| DATASOURCE_ERROR | 500 | 服务端 | 数据源查询失败 | 检查数据源状态 |
| SERVICE_UNAVAILABLE | 503 | 服务 | 服务暂时不可用 | 稍后重试 |

### 11.2 错误响应结构

```typescript
interface ErrorResponse {
  detail: {
    code: string;           // 机器可读的错误码
    message: string;        // 人类可读的错误描述
    details?: {             // 可选的详细错误信息
      field?: string;       // 出错字段
      value?: any;          // 导致错误的值
      constraints?: string; // 约束条件
      retry_after?: number; // 重试等待时间(秒)
    };
  };
}
```

#### 错误响应示例

```json
// 400 参数校验错误
{
  "detail": {
    "code": "VALIDATION_ERROR",
    "message": "药名过长（250/200）",
    "details": {
      "field": "drug_name",
      "value": "非常非常长的药品名称...",
      "constraints": "maxLength: 200"
    }
  }
}

// 429 频率限制
{
  "detail": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "报告生成频率超限，每 10 分钟最多 5 次",
    "details": {
      "retry_after": 300
    }
  }
}

// 500 内部错误
{
  "detail": {
    "code": "PIPELINE_ERROR",
    "message": "Pipeline执行异常: ConnectionError",
    "details": {
      "original_error": "ConnectionError: Connection refused"
    }
  }
}
```

### 11.3 前端错误处理最佳实践

```typescript
// 统一的API错误处理函数
async function handleApiError(response: Response): Promise<never> {
  let errorData: ErrorResponse['detail'];
  
  try {
    errorData = await response.json();
  } catch {
    errorData = {
      code: 'PARSE_ERROR',
      message: `服务器返回异常 (${response.status})`
    };
  }
  
  switch (response.status) {
    case 400:
      throw new ValidationError(errorData.message, errorData.details);
      
    case 401:
      throw new AuthError('未授权，请重新登录');
      
    case 404:
      throw new NotFoundError(errorData.message || '资源不存在');
      
    case 429:
      const retryAfter = errorData.details?.retry_after ?? 60;
      throw new RateLimitError(errorData.message, retryAfter);
      
    case 500:
    case 502:
    case 503:
      throw new ServerError('服务器错误，请稍后重试', errorData.code);
      
    default:
      throw new ApiError(errorData.message, response.status, errorData.code);
  }
}

// 使用示例
try {
  const result = await submitQuery(drugName);
} catch (error) {
  if (error instanceof RateLimitError) {
    showWarning(`请求过于频繁，请在${error.retryAfter}秒后重试`);
  } else if (error instanceof ValidationError) {
    showFieldError(error.details?.field, error.message);
  } else {
    showError('未知错误，请联系技术支持');
  }
}
```

### 11.4 常见错误场景与解决方案

| 场景 | 错误码 | HTTP | 解决方案 |
|------|--------|------|----------|
| 用户输入空药名 | INVALID_DRUG_NAME | 400 | 前端表单校验 + required属性 |
| 药名超过200字符 | VALIDATION_ERROR | 400 | maxlength限制 + 字符计数器 |
| 任务ID不存在 | TASK_NOT_FOUND | 404 | 引导重新提交查询 |
| 任务已过期(>7天) | TASK_NOT_FOUND | 404 | 清理本地缓存的任务列表 |
| 报告文件被清理 | REPORT_NOT_FOUND | 404 | 重新生成报告 |
| 下载链接过期 | LINK_EXPIRED | 410 | 重新获取download_url |
| 重复使用下载链接 | LINK_USED | 410 | 一次性设计，需重新生成 |
| 查询超时(>180s) | TIMEOUT | 200* | 返回部分结果 + warning消息 |
| FDA API宕机 | DATASOURCE_ERROR | 500 | 降级处理，返回其他数据源结果 |
| LLM服务不可用 | INTERNAL_ERROR | 500 | 使用降级模板报告 |
| 并发超限(>10线程) | RATE_LIMITED | 429 | 排队等待 + 进度提示 |

> *注：超时情况在业务层面返回200，但result中包含`_timeout: true`标记

---

## 12. 前后端联调指南

### 12.1 开发环境配置

#### 后端启动

```bash
cd d:\agent\0.PharmaIntel
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python server.py
# 服务将在 http://localhost:18765 启动
```

#### 前端启动

```bash
cd pharmaintel-ui
pnpm install
pnpm dev
# 前端开发服务器将在 http://localhost:5173 启动
# 自动代理API请求到后端
```

#### 代理配置 (vite.config.ts)

```typescript
export default defineConfig({
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/query': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/tasks': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/sources': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/admin': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
      '/metrics': {
        target: 'http://localhost:18765',
        changeOrigin: true,
      },
    }
  }
});
```

---

### 12.2 核心交互流程

#### 流程1: 标准药品查询

```
┌─────────────┐     1.输入药名      ┌─────────────┐
│   前端UI    │ ──────────────────▶ │  INN标准化  │
│             │ ◀────────────────── │ /drugs/search/inn
└─────────────┘     2.标准化INN     └─────────────┘
       │
       │ 3.POST /query
       ▼
┌─────────────┐     4.返回task_id   ┌─────────────┐
│  提交查询   │ ◀────────────────── │  后端API    │
│             │ ──────────────────▶ │  创建任务    │
└─────────────┘                     └─────────────┘
       │
       │ 5.开始轮询 (每2-5s)
       ▼
┌─────────────┐     6.GET /tasks/id  ┌─────────────┐
│  进度展示   │ ◀────────────────── │  任务状态    │
│             │ ──────────────────▶ │  (异步执行)  │
└─────────────┘                     └─────────────┘
       │
       │ 7.状态=DONE
       ▼
┌─────────────┐     8.下载报告      ┌─────────────┐
│  展示结果   │ ◀────────────────── │  /tasks/id/  │
│             │ ──────────────────▶ │  report      │
└─────────────┘                     └─────────────┘
```

#### 流程2: 报告生成与安全下载

```
┌──────────┐  1.POST /api/reports/generate  ┌──────────────┐
│  前端UI  │ ──────────────────────────────▶│  创建报告任务 │
│          │ ◀──────────────────────────────│  返回task_id │
└──────────┘                                └──────────────┘
     │
     │ 2.轮询 /api/reports/status/{id}
     ▼
┌──────────┐  3.status=completed            ┌──────────────┐
│  获取到  │ ◀──────────────────────────────│  download_url │
│ 下载链接 │  (含HMAC签名+过期时间)          │  (一次性)    │
└──────────┘                                └──────────────┘
     │
     │ 4.GET /api/reports/download/{id}?sig=xxx&exp=yyy
     ▼
┌──────────┐  5.返回文件流                  ┌──────────────┐
│  浏览器  │ ◀──────────────────────────────│  验证签名    │
│  下载    │                                 │  检查过期    │
│  文件    │                                 │  单次限制    │
└──────────┘                                └──────────────┘
```

---

### 12.3 TypeScript类型定义对照表

后端Python模型 ↔ 前端TypeScript接口

| 后端模型 (Pydantic/dataclass) | 前端TypeScript接口 | 文件位置 |
|-------------------------------|---------------------|----------|
| QueryRequest | QueryRequest (自定义) | api.ts |
| TaskResponse | `{task_id, status, message}` | api.ts |
| DrugSearchResult | DrugSearchResult | api.ts |
| DatasourceConfig | DatasourceConfig | api.ts |
| ReportGenerateRequest | GenerateReportRequest | api.ts |
| ReportGenerateResponse | GenerateReportResponse | api.ts |
| ReportStatusResponse | ReportStatusResponse | api.ts |
| TaskStatus | TaskStatus | api.ts |
| QueryResult | QueryResult | api.ts |
| SystemStats | SystemStats | api.ts |
| SystemConfig | SystemConfig | api.ts |

---

### 12.4 推荐的前端集成模式

#### API客户端封装

```typescript
// lib/pharmaintel-api.ts
class PharmaIntelAPI {
  private baseURL: string;
  
  constructor(baseURL: string = import.meta.env.VITE_API_URL || '') {
    this.baseURL = baseURL;
  }
  
  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseURL}${endpoint}`;
    const response = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
      ...options,
    });
    
    if (!response.ok) {
      await handleApiError(response);
    }
    
    return response.json();
  }
  
  // 查询相关
  async submitQuery(drugName: string, sources?: string[]) {
    return this.request<{task_id: string}>('/query', {
      method: 'POST',
      body: JSON.stringify({ drug_name: drugName, selected_datasources: sources }),
    });
  }
  
  async getTaskStatus(taskId: string) {
    return this.request<TaskStatus>(`/tasks/${taskId}`);
  }
  
  async downloadReport(taskId: string): Promise<Blob> {
    const response = await fetch(`${this.baseURL}/tasks/${taskId}/report`);
    if (!response.ok) throw new Error('Download failed');
    return response.blob();
  }
  
  // 搜索相关
  async searchDrugs(query: string, limit = 10) {
    return this.request<{query, total, results}>(
      `/api/drugs/search?q=${encodeURIComponent(query)}&limit=${limit}`
    );
  }
  
  async normalizeDrugName(name: string) {
    return this.request(`/api/drugs/search/inn?name=${encodeURIComponent(name)}`);
  }
  
  // 数据源相关
  async getDatasources() {
    return this.request<DatasourcesResponse>('/api/datasources');
  }
  
  // 报告相关
  async generateReport(params: GenerateReportRequest) {
    return this.request<GenerateReportResponse>('/api/reports/generate', {
      method: 'POST',
      body: JSON.stringify(params),
    });
  }
  
  async getReportStatus(taskId: string) {
    return this.request<ReportStatusResponse>(`/api/reports/status/${taskId}`);
  }
  
  async downloadReportSecure(downloadUrl: string): Promise<Blob> {
    const response = await fetch(`${this.baseURL}${downloadUrl}`);
    if (!response.ok) await handleApiError(response);
    return response.blob();
  }
  
  // 健康检查
  async healthCheck(): Promise<boolean> {
    try {
      const response = await fetch(`${this.baseURL}/health`);
      return response.ok;
    } catch {
      return false;
    }
  }
}

export const api = new PharmaIntelAPI();
export default api;
```

---

### 12.5 测试用例清单

#### 单元测试 (前端)

```typescript
describe('PharmaIntel API Client', () => {
  test('submitQuery - 成功提交', async () => {
    const result = await api.submitQuery('metformin');
    expect(result.task_id).toMatch(/^[a-f0-9]{8}$/);
  });
  
  test('submitQuery - 空药名报错', async () => {
    await expect(api.submitQuery(''))
      .rejects.toThrow('INVALID_DRUG_NAME');
  });
  
  test('searchDrugs - 返回结果', async () => {
    const result = await api.searchDrugs('metformin');
    expect(result.total).toBeGreaterThan(0);
    expect(result.results[0].inn).toBe('metformin');
  });
  
  test('normalizeDrugName - 品牌转INN', async () => {
    const result = await api.normalizeDrugName('Prilosec');
    expect(result.normalized).toBe('omeprazole');
    expect(result.confidence).toBeGreaterThan(0.7);
  });
  
  test('getDatasources - 返回配置', async () => {
    const result = await api.getDatasources();
    expect(result.datasources.length).toBeGreaterThan(0);
    expect(result.datasources[0]).toHaveProperty('id');
    expect(result.datasources[0]).toHaveProperty('enabled');
  });
});
```

#### 集成测试 (E2E)

```typescript
describe('完整查询流程 E2E', () => {
  test('从输入到下载完整流程', async () => {
    // 1. 标准化药名
    const normalized = await api.normalizeDrugName('Glucophage');
    expect(normalized.normalized).toBe('metformin');
    
    // 2. 提交查询
    const {task_id} = await api.submitQuery(normalized.normalized);
    expect(task_id).toBeDefined();
    
    // 3. 轮询直到完成
    let status = await api.getTaskStatus(task_id);
    let attempts = 0;
    while (!status.done && attempts < 30) {
      await sleep(2000);
      status = await api.getTaskStatus(task_id);
      attempts++;
    }
    expect(status.done).toBe(true);
    expect(status.status).toBe('DONE');
    
    // 4. 下载报告
    const blob = await api.downloadReport(task_id);
    expect(blob.size).toBeGreaterThan(0);
    expect(blob.type).toContain('wordprocessingml');
  }, 120000); // 2分钟超时
});
```

---

### 12.6 性能优化建议

#### 前端优化

1. **请求去抖动 (Debounce)**
   - 搜索输入框：300ms防抖
   - 表单验证：200ms防抖

2. **智能缓存**
   - 数据源配置：localStorage缓存1小时
   - 搜索结果：sessionStorage缓存会话期间
   - INN映射：内存缓存（应用生命周期）

3. **并发控制**
   - 同时最多3个活跃查询
   - 使用AbortController取消过期请求

4. **渐进式加载**
   - 先显示骨架屏
   - 数据源逐个完成后即时更新UI
   - LLM报告最后加载（可标记为beta功能）

#### 后端优化

1. **连接池复用**
   - HTTP客户端池（httpx.AsyncClient）
   - 数据库连接池

2. **缓存策略**
   - 热门药品查询结果：缓存1小时
   - 数据源配置：缓存10分钟
   - INN数据库：应用启动时加载到内存

3. **超时控制**
   - 单数据源：30s
   - 整体Pipeline：180s
   - LLM调用：60s

---

## 13. 版本兼容性

### 13.1 API版本策略

当前采用**无版本号前缀**策略（向后兼容）：

```
当前: /query, /api/drugs/search, /api/reports/generate
未来: 保持相同路径，通过OpenAPI spec标注deprecated
```

#### 版本演进计划

| 时间 | 版本 | 变更类型 | 说明 |
|------|------|----------|------|
| 2026-Q1 | v0.2.0 | Initial | 当前版本，59个端点 |
| 2026-Q2 | v0.3.0 | Minor | 新增批量导出、Webhook通知 |
| 2026-Q3 | v1.0.0 | Major | 引入API版本前缀 /api/v1/ |
| 2027+ | v2.0.0 | Breaking | 移除 deprecated 端点 |

---

### 13.2 Deprecated端点清单

以下端点将在v2.0.0移除，请迁移到替代方案：

| 旧端点 | 替代方案 | 移除版本 |
|--------|----------|----------|
| GET /api/sources | GET /api/datasources | v2.0.0 |
| GET /api/stats | GET /admin/stats | v2.0.0 |
| GET /api/config | GET /admin/config | v2.0.0 |
| GET /api/tasks/recent | GET /tasks/recent | v2.0.0 |
| GET /api/reports/{id} | GET /api/reports/status/{id} | v2.0.0 |

---

### 13.3 Breaking Changes预警

#### 即将发生的变更 (v0.3.0)

1. **报告下载机制升级**
   - 当前: `GET /tasks/{id}/report` (简单下载)
   - 未来: 仅保留 `GET /api/reports/download/{id}?sig=&exp=` (安全下载)
   - 影响: 前端需适配新的HMAC签名流程

2. **响应格式标准化**
   - 当前: 部分端点返回扁平结构
   - 未来: 全部统一为 `{success, data/meta, error}` 包装
   - 影响: 前端需调整响应解析逻辑

3. **错误码规范化**
   - 当前: 部分端点使用 `detail.message` 格式
   - 未来: 统一使用 `{code, message, details}` 结构
   - 影响: 错误处理代码需更新

#### 迁移指南

```typescript
// 旧代码 (v0.2.x)
const res = await fetch(`/tasks/${taskId}/report`);
const blob = await res.blob();

// 新代码 (v0.3.x+)
const statusRes = await api.getReportStatus(taskId);
if (statusRes.download_url) {
  const blob = await api.downloadReportSecure(statusRes.download_url);
}
```

---

### 13.4 环境变量配置

| 变量名 | 默认值 | 说明 | 影响范围 |
|--------|--------|------|----------|
| `PIPELINE_MAX_TIMEOUT` | 180 | Pipeline全局超时(秒) | 查询模块 |
| `REPORT_DOWNLOAD_EXPIRE_SECONDS` | 1800 | 下载链接有效期(秒) | 报告模块 |
| `REPORT_GENERATE_RATE_LIMIT` | 5 | 报告生成频率限制(次/窗口) | 报告模块 |
| `REPORT_RATE_LIMIT_WINDOW` | 600 | 频率限制时间窗口(秒) | 报告模块 |
| `REPORT_HMAC_SECRET` | auto | HMAC签名密钥 | 报告模块 |
| `REPORT_AUDIT_MAX_ENTRIES` | 5000 | 审计日志最大条数 | 报告模块 |
| `MAX_QUERY_LENGTH` | 200 | 药品名最大长度 | 查询模块 |
| `LOG_LEVEL` | INFO | 日志级别 | 全局 |
| `DEBUG` | false | 调试模式 | 全局 |
| `AUTH_ENABLED` | false | 认证开关 | 管理模块 |

---

### 13.5 兼容性矩阵

| 前端版本 | 后端版本 | 兼容性 | 备注 |
|----------|----------|--------|------|
| UI v0.1.x | API v0.2.0 | ✅ 完全兼容 | 当前生产环境 |
| UI v0.2.x | API v0.2.0 | ✅ 完全兼容 | 推荐搭配 |
| UI v0.3.x | API v0.3.0 | ✅ 完全兼容 | 需同步升级 |
| UI v0.1.x | API v0.3.0 | ⚠️ 部分兼容 | 报告下载需适配 |
| UI v1.0.x | API v1.0.0 | ✅ 完全兼容 | 新版正式发布 |

---

## 附录

### A. 快速参考卡片

#### 最常用的5个端点

| 用途 | 方法 | 端点 | 说明 |
|------|------|------|------|
| 提交查询 | POST | `/query` | 开始药品情报检索 |
| 查询状态 | GET | `/tasks/{id}` | 轮询任务进度 |
| 药品搜索 | GET | `/api/drugs/search?q=` | INN模糊匹配 |
| 数据源列表 | GET | `/api/datasources` | 获取可用数据源 |
| 健康检查 | GET | `/health` | 服务可用性探测 |

#### 最常用的3个前端函数

```typescript
import { submitQuery, pollTask, fetchDatasources } from './lib/api';

// 1. 提交查询
const {task_id} = await submitQuery('metformin');

// 2. 轮询状态
const status = await pollTask(task_id);

// 3. 获取数据源
const {datasources} = await fetchDatasources();
```

### B. HTTP状态码速查

| 状态码 | 含义 | 常见场景 |
|--------|------|----------|
| 200 | OK | 成功响应 |
| 201 | Created | 资源创建成功 |
| 400 | Bad Request | 参数错误 |
| 401 | Unauthorized | 未认证 |
| 403 | Forbidden | 无权限 |
| 404 | Not Found | 资源不存在 |
| 410 | Gone | 资源已删除/过期 |
| 413 | Payload Too Large | 文件过大 |
| 429 | Too Many Requests | 频率限制 |
| 500 | Internal Server Error | 服务器错误 |
| 503 | Service Unavailable | 服务不可用 |

### C. 故障排查清单

#### 前端无法连接后端

- [ ] 后端是否启动？访问 `http://localhost:18765/health`
- [ ] CORS是否配置？检查Access-Control-Allow-Origin
- [ ] 代理是否生效？查看vite.config.ts的proxy设置
- [ ] 防火墙是否阻止？检查18765端口

#### 查询一直处于PENDING

- [ ] 检查ThreadPoolExecutor是否有空闲线程
- [ ] 查看后端日志 `[Query-Submit]` 和 `[Pipeline]`
- [ ] 检查任务队列 PersistentTaskQueue 状态
- [ ] 确认没有未捕获的异常导致线程崩溃

#### 报告生成失败

- [ ] 检查 `/api/reports/status/{id}` 的error字段
- [ ] 确认LLM服务配置正确（.env中的API Key）
- [ ] 查看磁盘空间是否充足（需要临时文件）
- [ ] 检查审计日志 `/api/reports/audit-log`

#### 下载链接无效

- [ ] 确认链接完整（包含sig和exp参数）
- [ ] 检查是否已过30分钟有效期
- [ ] 确认未被使用过（单次限制）
- [ ] 重新调用status接口获取新的download_url

---

## 文档修订历史

| 版本 | 日期 | 作者 | 变更内容 |
|------|------|------|----------|
| v1.0.0 | 2026-04-06 | Backend Team | 初始版本，覆盖59个端点 |

---

## 反馈与贡献

- **问题反馈**: GitHub Issues
- **API讨论**: 技术群组
- **文档改进**: Pull Request to `docs/API_SPECIFICATION.md`

---

> 📖 **提示**: 本文档与代码保持同步，如有疑问以实际API行为为准。建议结合 Swagger UI (`/docs`) 进行交互式测试。
