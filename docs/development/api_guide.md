# PharmaIntel API 使用指南

本文档提供 PharmaIntel REST API 的完整使用指南，包括认证、请求格式、分页、过滤和错误处理最佳实践。

## 目录

- [快速开始](#快速开始)
- [基础配置](#基础配置)
- [认证说明](#认证说明)
- [通用请求格式](#通用请求格式)
- [API 端点详解](#api-端点详解)
- [分页和过滤](#分页和过滤)
- [错误处理最佳实践](#错误处理最佳实践)
- [代码示例](#代码示例)
- [常见问题](#常见问题)

---

## 快速开始

### 1. 启动服务

```bash
python server.py
```

服务将在 `http://localhost:18765` 启动。

### 2. 访问 API 文档

- Swagger UI: `http://localhost:18765/docs`
- ReDoc: `http://localhost:18765/redoc`

### 3. 第一个请求

```bash
curl -X POST http://localhost:18765/query \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "metformin"}'
```

---

## 基础配置

### Base URL

| 环境 | URL |
|------|-----|
| 开发环境 | `http://localhost:18765` |
| 生产环境 | `https://your-domain.com` |

### 请求头

| 头字段 | 值 | 说明 |
|--------|-----|------|
| `Content-Type` | `application/json` | 请求体格式 |
| `Accept` | `application/json` | 响应格式 |

### 响应格式

所有响应均为 JSON 格式：

```json
{
  "status": "success",
  "data": { ... },
  "message": "操作成功"
}
```

---

## 认证说明

### 当前状态

当前版本 API 不需要认证即可使用。

### 生产环境建议

生产环境建议添加以下认证方式：

#### JWT 认证（推荐）

```python
from fastapi import Depends, HTTPException, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer()

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    if not validate_jwt(token):
        raise HTTPException(status_code=401, detail="Invalid token")
    return decode_jwt(token)
```

#### API Key 认证

```python
async def verify_api_key(api_key: str = Header(..., alias="X-API-Key")):
    if not validate_api_key(api_key):
        raise HTTPException(status_code=401, detail="Invalid API Key")
    return api_key
```

---

## 通用请求格式

### 请求体结构

```json
{
  "drug_name": "string",
  "dosage_form": "string | null",
  "specification": "string | null",
  "sources": {
    "fda": true,
    "ema": true,
    "pubmed": true
  }
}
```

### 字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `drug_name` | string | 是 | 药品通用名（INN），如 metformin, atorvastatin |
| `dosage_form` | string | 否 | 剂型，如 tablet, capsule, injection |
| `specification` | string | 否 | 规格，如 500mg, 10ml |
| `sources` | object | 否 | 指定查询的数据源 |

### 药品名称规范

推荐使用国际非专利名称（INN）：

| 正确示例 | 错误示例 |
|----------|----------|
| `metformin` | `Metformin` (大小写不敏感) |
| `atorvastatin` | `Lipitor` (品牌名) |
| `omeprazole` | `奥美拉唑` (中文名) |

### 剂型代码

| 代码 | 中文名 | 英文名 |
|------|--------|--------|
| `tablet` | 片剂 | Tablet |
| `capsule` | 胶囊剂 | Capsule |
| `injection` | 注射剂 | Injection |
| `syrup` | 糖浆剂 | Syrup |
| `ointment` | 软膏剂 | Ointment |
| `suppository` | 栓剂 | Suppository |

完整列表请参考 `/api/dosage-forms` 接口。

---

## API 端点详解

### 查询流程

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  验证参数   │ ──► │  提交任务   │ ──► │  轮询状态   │
│ /api/validate│     │ /query      │     │ /tasks/{id} │
└─────────────┘     └─────────────┘     └─────────────┘
                                               │
                                               ▼
                                        ┌─────────────┐
                                        │  下载报告   │
                                        │ /tasks/{id}/report │
                                        └─────────────┘
```

### 1. 参数验证

**POST /api/validate**

在提交查询前验证参数，避免无效请求。

```bash
curl -X POST http://localhost:18765/api/validate \
  -H "Content-Type: application/json" \
  -d '{
    "drug_name": "metformin",
    "dosage_form": "tablet",
    "specification": "500mg"
  }'
```

**响应：**

```json
{
  "is_valid": true,
  "errors": [],
  "normalized_data": {
    "drug_name": "metformin",
    "dosage_form": "tablet",
    "specification": "500mg"
  }
}
```

### 2. 提交查询任务

**POST /query**

提交药品查询任务，返回任务 ID。

```bash
curl -X POST http://localhost:18765/query \
  -H "Content-Type: application/json" \
  -d '{
    "drug_name": "metformin",
    "dosage_form": "tablet",
    "specification": "500mg"
  }'
```

**响应：**

```json
{
  "task_id": "abc12345",
  "status": "PENDING",
  "message": "任务 abc12345 已创建，药品 metformin，请在 /tasks/abc12345 查询结果"
}
```

### 3. 查询任务状态

**GET /tasks/{task_id}**

轮询任务状态直到完成。

```bash
curl http://localhost:18765/tasks/abc12345
```

**响应：**

```json
{
  "task_id": "abc12345",
  "status": "DONE",
  "message": "查询完成",
  "drug_name": "metformin",
  "done": true,
  "result": {
    "task_id": "abc12345",
    "drug_name": "metformin",
    "status": "DONE",
    "llm_status": "完成",
    "report_path": "/app/output/metformin_20260331/report.docx",
    "report_text": "# Metformin BE Report...",
    "data": {
      "fda": { ... },
      "ema": { ... },
      "pubmed": { ... }
    }
  }
}
```

### 4. 下载报告

**GET /tasks/{task_id}/report**

下载生成的 Word 报告。

```bash
curl -O http://localhost:18765/tasks/abc12345/report
```

---

## 分页和过滤

### 分页参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `limit` | int | 20 | 每页数量，最大 100 |
| `offset` | int | 0 | 偏移量 |

**示例：**

```bash
curl "http://localhost:18765/api/tasks/recent?limit=10"
```

### 过滤参数

目前支持以下过滤：

| 端点 | 参数 | 说明 |
|------|------|------|
| `/api/specifications` | `dosage_form` | 按剂型过滤规格 |
| `/api/validate/specification` | `dosage_form` | 验证规格时指定剂型 |

---

## 错误处理最佳实践

### 1. 统一错误处理

```python
class PharmaIntelAPI:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.client = httpx.Client(base_url=base_url, timeout=60.0)
    
    def handle_response(self, response: httpx.Response) -> dict:
        if response.status_code == 200:
            return response.json()
        
        error = response.json()
        error_code = error.get("code", "UNKNOWN_ERROR")
        
        error_handlers = {
            "TASK_NOT_FOUND": self._handle_task_not_found,
            "VALIDATION_ERROR": self._handle_validation_error,
            "RATE_LIMIT_EXCEEDED": self._handle_rate_limit,
        }
        
        handler = error_handlers.get(error_code, self._handle_unknown_error)
        return handler(error)
    
    def _handle_task_not_found(self, error: dict):
        return {"type": "retry", "message": "任务不存在，请重新提交"}
    
    def _handle_validation_error(self, error: dict):
        errors = error.get("details", {}).get("errors", [])
        return {"type": "fix", "errors": errors}
    
    def _handle_rate_limit(self, error: dict):
        retry_after = error.get("details", {}).get("retry_after", 60)
        return {"type": "wait", "seconds": retry_after}
    
    def _handle_unknown_error(self, error: dict):
        return {"type": "contact_support", "error": error}
```

### 2. 重试机制

```python
import time
from functools import wraps

def retry_on_failure(max_retries: int = 3, backoff: float = 2.0):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 429:
                        retry_after = int(e.response.headers.get("Retry-After", 60))
                        time.sleep(retry_after)
                    elif e.response.status_code >= 500:
                        time.sleep(backoff ** attempt)
                    else:
                        raise
            raise Exception(f"Failed after {max_retries} retries")
        return wrapper
    return decorator

@retry_on_failure(max_retries=3)
def submit_query(drug_name: str):
    return api.query(drug_name)
```

### 3. 超时处理

```python
def poll_task_result(task_id: str, timeout: int = 300, interval: int = 5):
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        response = api.get_task(task_id)
        
        if response["status"] == "DONE":
            return response["result"]
        elif response["status"] == "FAILED":
            raise Exception("Task failed")
        
        time.sleep(interval)
    
    raise TimeoutError(f"Task {task_id} did not complete within {timeout} seconds")
```

---

## 代码示例

### Python 完整示例

```python
import httpx
import time
from typing import Optional

class PharmaIntelClient:
    def __init__(self, base_url: str = "http://localhost:18765"):
        self.base_url = base_url
        self.client = httpx.Client(base_url=base_url, timeout=120.0)
    
    def validate(self, drug_name: str, dosage_form: str = None, specification: str = None) -> dict:
        response = self.client.post("/api/validate", json={
            "drug_name": drug_name,
            "dosage_form": dosage_form,
            "specification": specification
        })
        return response.json()
    
    def submit_query(self, drug_name: str, dosage_form: str = None, specification: str = None) -> str:
        response = self.client.post("/query", json={
            "drug_name": drug_name,
            "dosage_form": dosage_form,
            "specification": specification
        })
        response.raise_for_status()
        return response.json()["task_id"]
    
    def get_task_status(self, task_id: str) -> dict:
        response = self.client.get(f"/tasks/{task_id}")
        response.raise_for_status()
        return response.json()
    
    def wait_for_result(self, task_id: str, timeout: int = 300, interval: int = 5) -> dict:
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            status = self.get_task_status(task_id)
            
            if status["status"] == "DONE":
                return status.get("result", {})
            elif status["status"] == "FAILED":
                raise Exception("Task failed")
            
            time.sleep(interval)
        
        raise TimeoutError(f"Task did not complete within {timeout} seconds")
    
    def download_report(self, task_id: str, output_path: str) -> str:
        response = self.client.get(f"/tasks/{task_id}/report")
        response.raise_for_status()
        
        with open(output_path, "wb") as f:
            f.write(response.content)
        
        return output_path
    
    def query_drug(self, drug_name: str, dosage_form: str = None, specification: str = None) -> dict:
        validation = self.validate(drug_name, dosage_form, specification)
        
        if not validation["is_valid"]:
            raise ValueError(f"Validation failed: {validation['errors']}")
        
        task_id = self.submit_query(drug_name, dosage_form, specification)
        print(f"Task submitted: {task_id}")
        
        result = self.wait_for_result(task_id)
        print(f"Task completed: {result.get('llm_status')}")
        
        report_path = self.download_report(task_id, f"{drug_name}_report.docx")
        print(f"Report saved: {report_path}")
        
        return result

if __name__ == "__main__":
    client = PharmaIntelClient()
    result = client.query_drug("metformin", "tablet", "500mg")
    print(result["report_text"][:500])
```

### JavaScript 完整示例

```javascript
class PharmaIntelClient {
  constructor(baseUrl = 'http://localhost:18765') {
    this.baseUrl = baseUrl;
  }

  async validate(drugName, dosageForm = null, specification = null) {
    const response = await fetch(`${this.baseUrl}/api/validate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        drug_name: drugName,
        dosage_form: dosageForm,
        specification: specification
      })
    });
    return response.json();
  }

  async submitQuery(drugName, dosageForm = null, specification = null) {
    const response = await fetch(`${this.baseUrl}/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        drug_name: drugName,
        dosage_form: dosageForm,
        specification: specification
      })
    });
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const data = await response.json();
    return data.task_id;
  }

  async getTaskStatus(taskId) {
    const response = await fetch(`${this.baseUrl}/tasks/${taskId}`);
    return response.json();
  }

  async waitForResult(taskId, timeout = 300000, interval = 5000) {
    const startTime = Date.now();
    
    while (Date.now() - startTime < timeout) {
      const status = await this.getTaskStatus(taskId);
      
      if (status.status === 'DONE') {
        return status.result;
      } else if (status.status === 'FAILED') {
        throw new Error('Task failed');
      }
      
      await new Promise(resolve => setTimeout(resolve, interval));
    }
    
    throw new Error(`Task did not complete within ${timeout}ms`);
  }

  async downloadReport(taskId) {
    const response = await fetch(`${this.baseUrl}/tasks/${taskId}/report`);
    return response.blob();
  }

  async queryDrug(drugName, dosageForm = null, specification = null) {
    const validation = await this.validate(drugName, dosageForm, specification);
    
    if (!validation.is_valid) {
      throw new Error(`Validation failed: ${validation.errors.join(', ')}`);
    }
    
    const taskId = await this.submitQuery(drugName, dosageForm, specification);
    console.log(`Task submitted: ${taskId}`);
    
    const result = await this.waitForResult(taskId);
    console.log(`Task completed: ${result.llm_status}`);
    
    const reportBlob = await this.downloadReport(taskId);
    
    return {
      result,
      reportBlob
    };
  }
}

// 使用示例
async function main() {
  const client = new PharmaIntelClient();
  
  try {
    const { result, reportBlob } = await client.queryDrug('metformin', 'tablet', '500mg');
    console.log('Report text:', result.report_text.substring(0, 500));
    
    // 下载报告
    const url = URL.createObjectURL(reportBlob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'metformin_report.docx';
    a.click();
  } catch (error) {
    console.error('Error:', error);
  }
}

main();
```

### cURL 示例集合

```bash
#!/bin/bash
BASE_URL="http://localhost:18765"

# 健康检查
curl "$BASE_URL/health"

# 获取剂型列表
curl "$BASE_URL/api/dosage-forms"

# 获取规格列表
curl "$BASE_URL/api/specifications?dosage_form=tablet"

# 验证参数
curl -X POST "$BASE_URL/api/validate" \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "metformin", "dosage_form": "tablet", "specification": "500mg"}'

# 提交查询
TASK_ID=$(curl -s -X POST "$BASE_URL/query" \
  -H "Content-Type: application/json" \
  -d '{"drug_name": "metformin"}' | jq -r '.task_id')

echo "Task ID: $TASK_ID"

# 轮询状态
while true; do
  STATUS=$(curl -s "$BASE_URL/tasks/$TASK_ID" | jq -r '.status')
  echo "Status: $STATUS"
  
  if [ "$STATUS" = "DONE" ]; then
    break
  fi
  
  sleep 5
done

# 下载报告
curl -O "$BASE_URL/tasks/$TASK_ID/report"
```

---

## 常见问题

### Q1: 任务执行需要多长时间？

通常需要 30-60 秒，具体取决于：
- 数据源响应速度
- LLM API 响应时间
- 网络状况

### Q2: 任务结果会保存多久？

任务结果存储在内存中，服务重启后会丢失。建议：
- 及时下载报告
- 生产环境使用持久化存储

### Q3: 如何处理超时？

```python
try:
    result = client.wait_for_result(task_id, timeout=300)
except TimeoutError:
    # 检查任务状态
    status = client.get_task_status(task_id)
    if status["status"] == "RUNNING":
        # 继续等待或取消
        pass
```

### Q4: 支持哪些药品名称格式？

支持以下格式：
- INN 名称（推荐）：`metformin`, `atorvastatin`
- 品牌名（部分支持）：`Lipitor`
- 中文名（部分支持）：`二甲双胍`

建议使用 INN 名称以获得最佳匹配结果。

### Q5: 如何批量查询？

```python
import concurrent.futures

def batch_query(drug_names: list[str]) -> list[dict]:
    results = []
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = {
            executor.submit(client.query_drug, name): name 
            for name in drug_names
        }
        
        for future in concurrent.futures.as_completed(futures):
            drug_name = futures[future]
            try:
                result = future.result()
                results.append({"drug": drug_name, "result": result})
            except Exception as e:
                results.append({"drug": drug_name, "error": str(e)})
    
    return results
```

---

## 相关文档

- [API 错误码文档](./API_ERROR_CODES.md)
- [开发者手册](./DEVELOPER_MANUAL.md)
- [部署指南](./deployment.md)

---

## 更新日志

| 版本 | 日期 | 更新内容 |
|------|------|----------|
| 2.7.0 | 2026-03-31 | 添加完整的 API 文档和错误码 |
| 2.5.0 | 2026-03-28 | 添加剂型和规格验证接口 |
| 2.0.0 | 2026-03-20 | 重构 API 结构，添加标签分组 |
