# PharmaIntel API 错误码文档

本文档定义了 PharmaIntel API 的标准错误码格式和所有可能的错误码。

## 错误响应格式

所有 API 错误响应遵循统一的 JSON 格式：

```json
{
  "code": "ERROR_CODE",
  "message": "人类可读的错误描述",
  "details": {
    "field": "字段名",
    "reason": "具体原因"
  }
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `code` | string | 错误码，用于程序识别 |
| `message` | string | 人类可读的错误描述 |
| `details` | object | 可选，包含更多错误详情 |

---

## HTTP 状态码

| 状态码 | 含义 | 说明 |
|--------|------|------|
| 200 | OK | 请求成功 |
| 400 | Bad Request | 请求参数错误 |
| 404 | Not Found | 资源不存在 |
| 422 | Unprocessable Entity | 请求格式正确但语义错误 |
| 429 | Too Many Requests | 请求频率超限 |
| 500 | Internal Server Error | 服务器内部错误 |
| 503 | Service Unavailable | 服务暂时不可用 |

---

## 错误码分类

### 1. 参数验证错误 (1xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `INVALID_DRUG_NAME` | 400 | 药品名称无效或为空 | 提供有效的药品通用名（INN） |
| `MISSING_DOSAGE_FORM` | 400 | 缺少剂型参数 | 提供剂型参数 |
| `INVALID_DOSAGE_FORM` | 400 | 剂型值无效 | 使用 `/api/dosage-forms` 获取有效值 |
| `INVALID_SPECIFICATION` | 400 | 规格格式无效 | 格式示例：500mg, 10ml |
| `VALIDATION_ERROR` | 400 | 参数验证失败 | 查看 `details.errors` 获取具体错误 |

**示例响应：**

```json
{
  "code": "VALIDATION_ERROR",
  "message": "参数验证失败",
  "details": {
    "errors": [
      "药品名称不能为空",
      "剂型格式不正确"
    ]
  }
}
```

---

### 2. 任务相关错误 (2xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `TASK_NOT_FOUND` | 404 | 任务不存在或已过期 | 检查 task_id 是否正确 |
| `TASK_EXPIRED` | 404 | 任务已过期 | 重新提交查询任务 |
| `TASK_FAILED` | 500 | 任务执行失败 | 查看服务器日志，重试任务 |
| `TASK_TIMEOUT` | 503 | 任务执行超时 | 稍后重试或减少查询数据源 |

**示例响应：**

```json
{
  "code": "TASK_NOT_FOUND",
  "message": "任务不存在或已过期",
  "details": {
    "task_id": "abc12345"
  }
}
```

---

### 3. 报告相关错误 (3xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `REPORT_NOT_FOUND` | 404 | 报告文件不存在 | 确认任务已完成 |
| `REPORT_GENERATION_FAILED` | 500 | 报告生成失败 | 检查 LLM 配置，重试任务 |
| `REPORT_DOWNLOAD_ERROR` | 500 | 报告下载失败 | 稍后重试 |

**示例响应：**

```json
{
  "code": "REPORT_NOT_FOUND",
  "message": "报告文件不存在",
  "details": {
    "task_id": "abc12345",
    "status": "RUNNING"
  }
}
```

---

### 4. 数据源错误 (4xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `SOURCE_UNAVAILABLE` | 503 | 数据源不可用 | 稍后重试 |
| `SOURCE_TIMEOUT` | 503 | 数据源查询超时 | 稍后重试 |
| `SOURCE_RATE_LIMITED` | 429 | 数据源请求频率受限 | 等待后重试 |
| `SOURCE_AUTH_ERROR` | 500 | 数据源认证失败 | 检查 API Key 配置 |

**示例响应：**

```json
{
  "code": "SOURCE_TIMEOUT",
  "message": "数据源查询超时",
  "details": {
    "source": "FDA",
    "timeout_seconds": 45
  }
}
```

---

### 5. 系统错误 (5xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `INTERNAL_ERROR` | 500 | 服务器内部错误 | 联系技术支持 |
| `SERVICE_UNAVAILABLE` | 503 | 服务暂时不可用 | 稍后重试 |
| `CONFIGURATION_ERROR` | 500 | 系统配置错误 | 检查配置文件 |
| `STORAGE_ERROR` | 500 | 存储操作失败 | 检查磁盘空间 |

**示例响应：**

```json
{
  "code": "INTERNAL_ERROR",
  "message": "服务器内部错误",
  "details": {
    "request_id": "req-abc123",
    "timestamp": "2026-03-31T12:00:00Z"
  }
}
```

---

### 6. 限流错误 (6xxx)

| 错误码 | HTTP 状态码 | 说明 | 解决方案 |
|--------|-------------|------|----------|
| `RATE_LIMIT_EXCEEDED` | 429 | 请求频率超限 | 等待 `Retry-After` 秒后重试 |
| `CONCURRENT_LIMIT_EXCEEDED` | 429 | 并发请求超限 | 等待当前请求完成 |

**示例响应：**

```json
{
  "code": "RATE_LIMIT_EXCEEDED",
  "message": "请求频率超限",
  "details": {
    "limit": 10,
    "window": "1 minute",
    "retry_after": 30
  }
}
```

---

## 错误处理最佳实践

### 1. 客户端错误处理

```python
import httpx

def handle_api_error(response):
    if response.status_code == 200:
        return response.json()
    
    error = response.json()
    code = error.get("code", "UNKNOWN_ERROR")
    
    if code == "TASK_NOT_FOUND":
        print(f"任务不存在: {error.get('message')}")
    elif code == "VALIDATION_ERROR":
        errors = error.get("details", {}).get("errors", [])
        print(f"参数错误: {', '.join(errors)}")
    elif code == "RATE_LIMIT_EXCEEDED":
        retry_after = error.get("details", {}).get("retry_after", 60)
        print(f"请求受限，{retry_after}秒后重试")
    else:
        print(f"未知错误: {error}")
    
    return None
```

### 2. 重试策略

```python
import time
import httpx

def query_with_retry(drug_name, max_retries=3):
    for attempt in range(max_retries):
        try:
            response = httpx.post(
                "http://localhost:18765/query",
                json={"drug_name": drug_name}
            )
            
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 429:
                error = response.json()
                retry_after = error.get("details", {}).get("retry_after", 60)
                time.sleep(retry_after)
                continue
            else:
                return None
                
        except httpx.RequestError as e:
            print(f"请求失败: {e}")
            time.sleep(2 ** attempt)
    
    return None
```

### 3. 错误日志记录

```javascript
async function handleApiError(error) {
  const errorLog = {
    timestamp: new Date().toISOString(),
    code: error.code || 'UNKNOWN',
    message: error.message,
    details: error.details || {},
    stack: error.stack
  };
  
  console.error('API Error:', JSON.stringify(errorLog, null, 2));
  
  if (error.code === 'TASK_NOT_FOUND') {
    return { type: 'retry', message: '请重新提交任务' };
  } else if (error.code === 'RATE_LIMIT_EXCEEDED') {
    return { type: 'wait', seconds: error.details.retry_after };
  } else {
    return { type: 'fatal', message: '请联系技术支持' };
  }
}
```

---

## 错误码速查表

| 错误码 | 类别 | HTTP 状态码 | 简要说明 |
|--------|------|-------------|----------|
| `INVALID_DRUG_NAME` | 参数 | 400 | 药品名称无效 |
| `MISSING_DOSAGE_FORM` | 参数 | 400 | 缺少剂型 |
| `INVALID_DOSAGE_FORM` | 参数 | 400 | 剂型无效 |
| `INVALID_SPECIFICATION` | 参数 | 400 | 规格无效 |
| `VALIDATION_ERROR` | 参数 | 400 | 验证失败 |
| `TASK_NOT_FOUND` | 任务 | 404 | 任务不存在 |
| `TASK_EXPIRED` | 任务 | 404 | 任务过期 |
| `TASK_FAILED` | 任务 | 500 | 任务失败 |
| `TASK_TIMEOUT` | 任务 | 503 | 任务超时 |
| `REPORT_NOT_FOUND` | 报告 | 404 | 报告不存在 |
| `REPORT_GENERATION_FAILED` | 报告 | 500 | 报告生成失败 |
| `SOURCE_UNAVAILABLE` | 数据源 | 503 | 数据源不可用 |
| `SOURCE_TIMEOUT` | 数据源 | 503 | 数据源超时 |
| `SOURCE_RATE_LIMITED` | 数据源 | 429 | 数据源限流 |
| `INTERNAL_ERROR` | 系统 | 500 | 内部错误 |
| `SERVICE_UNAVAILABLE` | 系统 | 503 | 服务不可用 |
| `RATE_LIMIT_EXCEEDED` | 限流 | 429 | 请求超限 |

---

## 联系支持

如果遇到文档中未列出的错误，请提供以下信息联系技术支持：

1. 错误码和错误信息
2. 请求的端点和参数
3. 请求时间戳
4. 请求 ID（如有）

技术支持邮箱：support@pharmaintel.example.com
