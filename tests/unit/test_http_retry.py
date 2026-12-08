"""
tests/unit/test_http_retry.py
sources/http_retry.py 的单元测试
"""

import asyncio
import pytest
import httpx

from sources.http_retry import (
    retry_http_request,
    http_retry_decorator,
    RetryConfig,
    STANDARD_RETRY_CONFIG,
    AGGRESSIVE_RETRY_CONFIG,
    CONSERVATIVE_RETRY_CONFIG,
    DEFAULT_MAX_RETRIES,
    DEFAULT_RETRY_DELAYS,
    DEFAULT_TIMEOUT,
    RETRYABLE_EXCEPTIONS,
)


@pytest.mark.asyncio
async def test_retry_success_on_first_attempt():
    """第一次请求成功，不需要重试"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        return {"data": "ok"}

    result = await retry_http_request(request_func)

    assert result == {"data": "ok"}
    assert call_count == 1


@pytest.mark.asyncio
async def test_retry_success_after_failure():
    """第一次失败，第二次成功"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.ConnectError("connection failed")
        return {"data": "ok"}

    result = await retry_http_request(
        request_func,
        max_retries=2,
        retry_delays=(0,),
    )

    assert result == {"data": "ok"}
    assert call_count == 2


@pytest.mark.asyncio
async def test_retry_all_attempts_fail():
    """所有重试都失败，抛出最后一次异常"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        raise httpx.TimeoutException("timeout")

    with pytest.raises(httpx.TimeoutException, match="timeout"):
        await retry_http_request(
            request_func,
            max_retries=3,
            retry_delays=(0, 0),
        )

    assert call_count == 3


@pytest.mark.asyncio
async def test_retry_non_retryable_exception_reraises():
    """不可重试的异常直接抛出，不进行重试"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        raise ValueError("bad input")

    with pytest.raises(ValueError, match="bad input"):
        await retry_http_request(
            request_func,
            retryable_exceptions=(httpx.TimeoutException,),
        )

    assert call_count == 1


@pytest.mark.asyncio
async def test_retry_on_retry_callback():
    """重试回调函数被正确调用"""
    retry_calls = []
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise httpx.ConnectError("connection failed")
        return "ok"

    def on_retry(attempt, error):
        retry_calls.append((attempt, type(error).__name__))

    result = await retry_http_request(
        request_func,
        max_retries=3,
        retry_delays=(0, 0),
        on_retry=on_retry,
    )

    assert result == "ok"
    assert len(retry_calls) == 2
    assert retry_calls[0] == (1, "ConnectError")
    assert retry_calls[1] == (2, "ConnectError")


@pytest.mark.asyncio
async def test_retry_delays_exhausted():
    """重试延迟列表用尽时使用最后一个延迟值"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count <= 3:
            raise httpx.ConnectError("connection failed")
        return "ok"

    result = await retry_http_request(
        request_func,
        max_retries=4,
        retry_delays=(0,),
    )

    assert result == "ok"
    assert call_count == 4


@pytest.mark.asyncio
async def test_retry_http_status_error():
    """HTTP 状态错误（5xx）触发重试"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.HTTPStatusError(
                "Server Error",
                request=httpx.Request("GET", "https://example.com"),
                response=httpx.Response(500),
            )
        return {"status": "ok"}

    result = await retry_http_request(
        request_func,
        max_retries=2,
        retry_delays=(0,),
    )

    assert result == {"status": "ok"}
    assert call_count == 2


@pytest.mark.asyncio
async def test_retry_decorator():
    """装饰器模式正常工作"""
    call_count = 0

    @http_retry_decorator(max_retries=2, retry_delays=(0,))
    async def fetch_data():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.ConnectError("connection failed")
        return "ok"

    result = await fetch_data()

    assert result == "ok"
    assert call_count == 2


@pytest.mark.asyncio
async def test_retry_decorator_all_fail():
    """装饰器模式所有重试都失败"""
    @http_retry_decorator(max_retries=2, retry_delays=(0,))
    async def fetch_data():
        raise httpx.TimeoutException("timeout")

    with pytest.raises(httpx.TimeoutException):
        await fetch_data()


def test_retry_config_defaults():
    """RetryConfig 默认值正确"""
    config = RetryConfig()

    assert config.max_retries == DEFAULT_MAX_RETRIES
    assert config.retry_delays == DEFAULT_RETRY_DELAYS
    assert config.timeout == DEFAULT_TIMEOUT


def test_standard_retry_config():
    """标准重试配置正确"""
    assert STANDARD_RETRY_CONFIG.max_retries == 2
    assert STANDARD_RETRY_CONFIG.retry_delays == (2, 5)


def test_aggressive_retry_config():
    """激进重试配置正确"""
    assert AGGRESSIVE_RETRY_CONFIG.max_retries == 3
    assert AGGRESSIVE_RETRY_CONFIG.retry_delays == (1, 2, 4)


def test_conservative_retry_config():
    """保守重试配置正确"""
    assert CONSERVATIVE_RETRY_CONFIG.max_retries == 1
    assert CONSERVATIVE_RETRY_CONFIG.retry_delays == (3,)


def test_retry_config_from_env(monkeypatch):
    """从环境变量创建配置"""
    monkeypatch.setenv("HTTP_MAX_RETRIES", "5")
    monkeypatch.setenv("HTTP_RETRY_DELAYS", "1,2,4,8")
    monkeypatch.setenv("HTTP_TIMEOUT_SECONDS", "30")

    config = RetryConfig.from_env()

    assert config.max_retries == 5
    assert config.retry_delays == (1, 2, 4, 8)
    assert config.timeout == httpx.Timeout(30, connect=15)


def test_retry_config_from_env_defaults(monkeypatch):
    """环境变量未设置时使用默认值"""
    monkeypatch.delenv("HTTP_MAX_RETRIES", raising=False)
    monkeypatch.delenv("HTTP_RETRY_DELAYS", raising=False)
    monkeypatch.delenv("HTTP_TIMEOUT_SECONDS", raising=False)

    config = RetryConfig.from_env()

    assert config.max_retries == DEFAULT_MAX_RETRIES
    assert config.retry_delays == DEFAULT_RETRY_DELAYS


@pytest.mark.asyncio
async def test_retry_with_single_attempt():
    """max_retries=1 时只执行一次，失败后直接抛出异常"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        raise httpx.ConnectError("connection failed")

    with pytest.raises(httpx.ConnectError):
        await retry_http_request(
            request_func,
            max_retries=1,
            retry_delays=(0,),
        )

    assert call_count == 1


@pytest.mark.asyncio
async def test_retry_preserves_return_value():
    """重试成功时正确保留返回值"""
    async def request_func():
        return {"key": "value", "nested": {"a": 1}}

    result = await retry_http_request(request_func)

    assert result == {"key": "value", "nested": {"a": 1}}


@pytest.mark.asyncio
async def test_retry_network_error_is_retryable():
    """NetworkError 是可重试的异常"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.NetworkError("network error")
        return "ok"

    result = await retry_http_request(
        request_func,
        max_retries=2,
        retry_delays=(0,),
    )

    assert result == "ok"
    assert call_count == 2


@pytest.mark.asyncio
async def test_retry_http_error_base_is_retryable():
    """HTTPError 基类是可重试的异常"""
    call_count = 0

    async def request_func():
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.HTTPError("http error")
        return "ok"

    result = await retry_http_request(
        request_func,
        max_retries=2,
        retry_delays=(0,),
    )

    assert result == "ok"
    assert call_count == 2
