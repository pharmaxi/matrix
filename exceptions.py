"""
exceptions.py
=============
PharmaIntel 自定义异常体系

设计原则：
1. 层次化异常类（Base → Domain → Specific）
2. 结构化错误信息（code + message + details + context）
3. 可序列化（支持JSON输出和日志记录）
4. 可恢复性标识（retryable / fatal）
5. 错误码标准化（便于前端和API文档对齐）

使用方法：
    from exceptions import (
        PharmaError,
        DataSourceError,
        NetworkError,
        ValidationError,
        handle_exception,
    )

    # 抛出结构化异常
    raise DataSourceError(
        source_id="fda",
        message="FDA API返回503",
        original_error=response,
        retryable=True,
        context={"url": url, "timeout": 30}
    )

    # 统一捕获和处理
    try:
        await fetch_data()
    except PharmaError as e:
        response = handle_exception(e, request_id="abc123")
        return JSONResponse(response, status_code=e.http_status)
"""

from __future__ import annotations

import traceback
import logging
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Optional, Dict, List

logger = logging.getLogger(__name__)


# ============================================================
# 错误码定义（与OpenAPI文档对齐）
# ============================================================

class ErrorCode:
    """标准化错误码常量"""

    # 通用错误 (1000-1999)
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"
    TIMEOUT_ERROR = "TIMEOUT_ERROR"

    # 验证错误 (2000-2999)
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_PARAMETER = "MISSING_PARAMETER"

    # 数据源错误 (3000-3999)
    DATA_SOURCE_ERROR = "DATA_SOURCE_ERROR"
    DATA_SOURCE_UNAVAILABLE = "DATA_SOURCE_UNAVAILABLE"
    DATA_SOURCE_TIMEOUT = "DATA_SOURCE_TIMEOUT"
    DATA_SOURCE_RATE_LIMITED = "DATA_SOURCE_RATE_LIMITED"
    DATA_PARSE_ERROR = "DATA_PARSE_ERROR"
    DATA_NOT_FOUND = "DATA_NOT_FOUND"

    # 网络错误 (4000-4999)
    NETWORK_ERROR = "NETWORK_ERROR"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    HTTP_ERROR = "HTTP_ERROR"
    SSL_ERROR = "SSL_ERROR"

    # 认证/授权错误 (5000-5999)
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    AUTHORIZATION_ERROR = "AUTHORIZATION_ERROR"
    TOKEN_EXPIRED = "TOKEN_EXPIRED"
    INVALID_API_KEY = "INVALID_API_KEY"

    # LLM/AI错误 (6000-6999)
    LLM_ERROR = "LLM_ERROR"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    LLM_QUOTA_EXCEEDED = "LLM_QUOTA_EXCEEDED"
    LLM_CONTENT_FILTER = "LLM_CONTENT_FILTER"

    # 文件/存储错误 (7000-7999)
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    STORAGE_ERROR = "STORAGE_ERROR"
    DISK_SPACE_EXHAUSTED = "DISK_SPACE_EXHAUSTED"

    # 浏览器自动化错误 (8000-8999)
    BROWSER_ERROR = "BROWSER_ERROR"
    BROWSER_LAUNCH_FAILED = "BROWSER_LAUNCH_FAILED"
    BROWSER_CRASHED = "BROWSER_CRASHED"


@dataclass
class ErrorContext:
    """
    错误上下文信息（用于调试和追踪）

    Attributes:
        request_id: 请求唯一标识
        user_id: 用户ID（如有）
        operation: 正在执行的操作
        source_file: 异常发生的源文件
        source_line: 异常发生的行号
        additional: 额外的上下文数据
    """
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    operation: Optional[str] = None
    source_file: Optional[str] = None
    source_line: Optional[int] = None
    additional: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 基础异常类
# ============================================================

class PharmaError(Exception):
    """
    PharmaIntel 所有自定义异常的基类

    特性：
    - 标准化错误码（与API文档对齐）
    - 结构化错误信息（message + details + context）
    - HTTP状态码映射
    - 可恢复性标识
    - 支持链式异常（__cause__）

    Args:
        code: 标准化错误码（见ErrorCode常量）
        message: 用户友好的错误描述
        http_status: 对应的HTTP状态码
        details: 详细技术信息（用于调试）
        retryable: 是否可重试
        context: 错误上下文
        original_error: 原始异常对象
    """

    def __init__(
        self,
        code: str = ErrorCode.UNKNOWN_ERROR,
        message: str = "发生未知错误",
        http_status: int = 500,
        details: Optional[str] = None,
        retryable: bool = False,
        context: Optional[Dict[str, Any]] = None,
        original_error: Optional[Exception] = None,
    ):
        super().__init__(message)

        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or ""
        self.retryable = retryable
        self.context = ErrorContext(**(context or {}))
        self.original_error = original_error
        self.timestamp = datetime.utcnow()
        self.error_id = str(uuid.uuid4())[:8]

        if original_error:
            self.__cause__ = original_error

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"code={self.code}, "
            f"message={self.message!r}, "
            f"http_status={self.http_status})"
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于API响应）"""
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
            "error_id": self.error_id,
            "timestamp": self.timestamp.isoformat(),
            "retryable": self.retryable,
            "context": self.context.to_dict(),
        }

    def to_api_response(self, request_id: Optional[str] = None) -> Dict[str, Any]:
        """生成标准化的API错误响应"""
        response = {
            "code": self.code,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "request_id": request_id or self.context.request_id,
        }

        if self.details and __debug__:  # 仅在开发环境显示详细信息
            response["details"] = self.details

        return response

    def log(self, level: int = logging.ERROR) -> None:
        """记录异常到日志系统"""
        extra = {
            "error_id": self.error_id,
            "error_code": self.code,
            "http_status": self.http_status,
            "retryable": self.retryable,
            **self.context.additional,
        }

        logger.log(
            level,
            f"[{self.error_id}] {self.code}: {self.message}",
            extra=extra,
            exc_info=self.original_error is not None,
        )


# ============================================================
# 领域异常类
# ============================================================

class DataSourceError(PharmaError):
    """数据源相关错误"""

    def __init__(
        self,
        source_id: str,
        message: str = "数据源查询失败",
        *,
        status_code: Optional[int] = None,
        retryable: bool = True,
        **kwargs,
    ):
        self.source_id = source_id
        self.status_code = status_code

        super().__init__(
            code=ErrorCode.DATA_SOURCE_ERROR,
            message=f"[{source_id}] {message}",
            http_status=status_code or 502,
            retryable=retryable,
            context={
                "operation": f"data_source_query:{source_id}",
                "additional": {"source_id": source_id},
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class NetworkError(PharmaError):
    """网络相关错误"""

    def __init__(
        self,
        url: str,
        message: str = "网络请求失败",
        *,
        timeout: Optional[float] = None,
        retryable: bool = True,
        **kwargs,
    ):
        self.url = url
        self.timeout = timeout

        super().__init__(
            code=ErrorCode.NETWORK_ERROR,
            message=message,
            http_status=503,
            retryable=retryable,
            context={
                "operation": "http_request",
                "additional": {"url": url, "timeout": timeout},
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class ValidationError(PharmaError):
    """输入验证错误"""

    def __init__(
        self,
        field: str,
        message: str = "输入验证失败",
        *,
        value: Optional[Any] = None,
        constraint: Optional[str] = None,
        **kwargs,
    ):
        self.field = field
        self.value = value
        self.constraint = constraint

        super().__init__(
            code=ErrorCode.VALIDATION_ERROR,
            message=message,
            http_status=400,
            retryable=False,
            details=f"Field: {field}, Value: {value}, Constraint: {constraint}",
            context={
                "operation": "input_validation",
                "additional": {
                    "field": field,
                    "constraint": constraint,
                },
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class TimeoutError(PharmaError):
    """超时错误"""

    def __init__(
        self,
        operation: str,
        timeout: float,
        message: Optional[str] = None,
        **kwargs,
    ):
        self.operation = operation
        self.timeout = timeout

        super().__init__(
            code=ErrorCode.TIMEOUT_ERROR,
            message=message or f"操作 '{operation}' 超时 ({timeout}s)",
            http_status=408,
            retryable=True,
            context={
                "operation": operation,
                "additional": {"timeout_seconds": timeout},
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class LLMError(PharmaError):
    """LLM/AI相关错误"""

    def __init__(
        self,
        provider: str,
        message: str = "AI服务调用失败",
        *,
        quota_exceeded: bool = False,
        content_filtered: bool = False,
        **kwargs,
    ):
        self.provider = provider
        self.quota_exceeded = quota_exceeded
        self.content_filtered = content_filtered

        code = ErrorCode.LLM_QUOTA_EXCEEDED if quota_exceeded else (
            ErrorCode.LLM_CONTENT_FILTER if content_filtered else ErrorCode.LLM_ERROR
        )

        super().__init__(
            code=code,
            message=f"[{provider}] {message}",
            http_status=502,
            retryable=True,
            context={
                "operation": "llm_call",
                "additional": {
                    "provider": provider,
                    "quota_exceeded": quota_exceeded,
                    "content_filtered": content_filtered,
                },
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class BrowserError(PharmaError):
    """浏览器自动化相关错误"""

    def __init__(
        self,
        message: str = "浏览器操作失败",
        *,
        crash_detected: bool = False,
        **kwargs,
    ):
        self.crash_detected = crash_detected

        super().__init__(
            code=(
                ErrorCode.BROWSER_CRASHED if crash_detected
                else ErrorCode.BROWSER_ERROR
            ),
            message=message,
            http_status=503,
            retryable=True,
            context={
                "operation": "browser_automation",
                "additional": {"crash_detected": crash_detected},
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


class StorageError(PharmaError):
    """文件/存储相关错误"""

    def __init__(
        self,
        path: str,
        message: str = "文件操作失败",
        *,
        disk_full: bool = False,
        **kwargs,
    ):
        self.path = path
        self.disk_full = disk_full

        super().__init__(
            code=(
                ErrorCode.DISK_SPACE_EXHAUSTED if disk_full
                else ErrorCode.STORAGE_ERROR
            ),
            message=message,
            http_status=500,
            retryable=False,
            context={
                "operation": "file_operation",
                "additional": {"path": path, "disk_full": disk_full},
                **(kwargs.get("context") or {}),
            },
            **kwargs,
        )


# ============================================================
# 异常处理器
# ============================================================

def handle_exception(
    error: Exception,
    request_id: Optional[str] = None,
    include_traceback: bool = False,
) -> Dict[str, Any]:
    """
    统一异常处理函数

    将任意异常转换为标准化的响应格式。

    Args:
        error: 捕获到的异常对象
        request_id: 请求ID（用于日志关联）
        include_traceback: 是否包含堆栈跟踪（仅开发环境）

    Returns:
        Dict: 标准化的错误响应字典

    Example:
        try:
            result = await risky_operation()
        except Exception as e:
            return JSONResponse(handle_exception(e), status_code=500)
    """
    if isinstance(error, PharmaError):
        error.context.request_id = request_id
        response = error.to_api_response(request_id)

        if include_traceback and error.original_error:
            response["traceback"] = "".join(
                traceback.format_exception(type(error), error, error.__traceback__)
            )

        error.log()
        return response

    # 处理非PharmaError异常（第三方库异常等）
    logger.exception(f"[Unhandled Exception] {type(error).__name__}: {error}")

    return {
        "code": ErrorCode.INTERNAL_ERROR,
        message: "服务器内部错误，请稍后重试",
        "details": str(error) if __debug__ else None,
        "timestamp": datetime.utcnow().isoformat(),
        "request_id": request_id,
        "traceback": traceback.format_exc() if include_traceback else None,
    }


def classify_exception(error: Exception) -> type[PharmaError]:
    """
    自动分类普通异常为PharmaError

    用于将第三方库异常映射到我们的异常体系中。

    Args:
        error: 原始异常

    Returns:
        type: 对应的PharmaError子类
    """
    error_type = type(error).__name__
    error_module = type(error).__module__

    # httpx 异常
    if "httpx" in error_module:
        import httpx
        if isinstance(error, httpx.TimeoutException):
            return TimeoutError
        elif isinstance(error, httpx.HTTPStatusError):
            return NetworkError
        elif isinstance(error, httpx.ConnectError):
            return NetworkError
        else:
            return NetworkError

    # Playwright 异常
    if "playwright" in error_module:
        return BrowserError

    # asyncio 异常
    if error is asyncio.TimeoutError:
        return TimeoutError

    # JSON 解析异常
    if isinstance(error, (ValueError, json.JSONDecodeError)):
        return DataSourceError

    # 文件操作异常
    if isinstance(error, (FileNotFoundError, PermissionError)):
        return StorageError

    # 默认
    return PharmaError


async def safe_execute(
    func,
    *args,
    fallback=None,
    reraise: bool = False,
    error_context: Optional[Dict] = None,
    **kwargs,
):
    """
    安全执行函数（自动异常包装）

    在不改变原有代码逻辑的前提下，
    将原始异常自动包装为PharmaError。

    Args:
        func: 要执行的函数
        *args: 位置参数
        fallback: 执行失败时的默认返回值
        reraise: 是否重新抛出异常
        error_context: 额外的错误上下文
        **kwargs: 关键字参数

    Returns:
        函数执行结果或fallback值

    Example:
        # 替代原来的：
        # try:
        #     data = fetch_data()
        # except Exception:
        #     data = []

        # 使用新的安全执行方式：
        data = await safe_execute(fetch_data, fallback=[])
    """
    try:
        if asyncio.iscoroutinefunction(func):
            return await func(*args, **kwargs)
        else:
            return func(*args, **kwargs)
    except PharmaError:
        raise
    except Exception as e:
        pharma_error_class = classify_exception(e)
        pharma_error = pharma_error_class(
            message=str(e),
            original_error=e,
            context=error_context or {},
        )

        if reraise:
            raise pharma_error

        logger.warning(
            f"[safe_execute] 操作失败（已静默处理）: "
            f"{pharma_error.code}: {e}"
        )

        return fallback


import json
import asyncio


def make_error_response(error_type: str, error_message: str, suggestion: str) -> dict:
    return {
        "status": "error",
        "error_type": error_type,
        "error_message": error_message,
        "suggestion": suggestion,
    }


def classify_http_error(status_code: int, source: str) -> dict:
    if 200 <= status_code < 300:
        return {"category": "success", "retryable": False, "source": source, "suggestion": ""}
    if status_code == 429:
        return {"category": "rate_limit", "retryable": True, "source": source, "suggestion": "等待后重试"}
    if status_code in (500, 502, 503):
        return {"category": "server_error", "retryable": True, "source": source, "suggestion": "服务端临时故障，稍后重试"}
    if status_code == 404:
        return {"category": "not_found", "retryable": False, "source": source, "suggestion": "资源不存在"}
    if status_code in (401, 403):
        return {"category": "auth_error", "retryable": False, "source": source, "suggestion": "检查 API Key 或权限"}
    if status_code == 408:
        return {"category": "timeout", "retryable": True, "source": source, "suggestion": "请求超时，稍后重试"}
    if status_code == 422:
        return {"category": "validation_error", "retryable": False, "source": source, "suggestion": "请求参数有误"}
    return {"category": "unknown", "retryable": False, "source": source, "suggestion": f"未知HTTP错误: {status_code}"}
