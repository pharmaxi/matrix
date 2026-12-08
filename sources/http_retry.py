"""
sources/http_retry.py
统一的 HTTP 重试机制
为所有数据源提供一致的重试策略和错误处理

用法：
    from .http_retry import retry_http_request, RetryConfig, STANDARD_RETRY_CONFIG

    async def fetch_data():
        # ... HTTP 请求逻辑 ...
        return response

    data = await retry_http_request(
        fetch_data,
        max_retries=STANDARD_RETRY_CONFIG.max_retries,
        retry_delays=STANDARD_RETRY_CONFIG.retry_delays,
    )
"""

import asyncio
import logging
from typing import Callable, Optional, Type, Tuple, Any
from functools import wraps

import httpx

logger = logging.getLogger(__name__)

DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_DELAYS = (2, 5)
DEFAULT_TIMEOUT = httpx.Timeout(60.0, connect=30.0)

RETRYABLE_EXCEPTIONS = (
    httpx.HTTPError,
    httpx.TimeoutException,
    httpx.ConnectError,
    httpx.NetworkError,
    httpx.HTTPStatusError,
)


async def retry_http_request(
    request_func: Callable,
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delays: Tuple[int, ...] = DEFAULT_RETRY_DELAYS,
    retryable_exceptions: Tuple[Type[Exception], ...] = RETRYABLE_EXCEPTIONS,
    on_retry: Optional[Callable[[int, Exception], None]] = None,
) -> Any:
    """
    带重试机制的 HTTP 请求包装器

    Args:
        request_func: 异步请求函数
        max_retries: 最大重试次数
        retry_delays: 重试延迟时间（秒）
        retryable_exceptions: 可重试的异常类型
        on_retry: 重试回调函数

    Returns:
        请求函数的返回值

    Raises:
        最后一次重试失败的异常
    """
    last_error = None

    for attempt in range(max_retries):
        try:
            return await request_func()
        except retryable_exceptions as e:
            last_error = e

            if attempt < max_retries - 1:
                delay = retry_delays[attempt] if attempt < len(retry_delays) else retry_delays[-1]

                logger.warning(
                    "[HTTP重试] 第 %d/%d 次请求失败，%d秒后重试: %s: %s",
                    attempt + 1, max_retries, delay,
                    type(e).__name__, e,
                )

                if on_retry:
                    on_retry(attempt + 1, e)

                await asyncio.sleep(delay)
            else:
                logger.error(
                    "[HTTP重试] 所有 %d 次尝试均失败: %s: %s",
                    max_retries, type(e).__name__, e,
                )
        except Exception as e:
            logger.error(
                "[HTTP重试] 不可重试的异常: %s: %s",
                type(e).__name__, e,
            )
            raise

    if last_error:
        raise last_error


def http_retry_decorator(
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delays: Tuple[int, ...] = DEFAULT_RETRY_DELAYS,
):
    """
    HTTP 重试装饰器

    Args:
        max_retries: 最大重试次数
        retry_delays: 重试延迟时间（秒）

    Returns:
        装饰器函数
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            async def request_func():
                return await func(*args, **kwargs)

            return await retry_http_request(
                request_func,
                max_retries=max_retries,
                retry_delays=retry_delays,
            )
        return wrapper
    return decorator


class RetryConfig:
    """重试配置类"""

    def __init__(
        self,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_delays: Tuple[int, ...] = DEFAULT_RETRY_DELAYS,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
    ):
        self.max_retries = max_retries
        self.retry_delays = retry_delays
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> 'RetryConfig':
        """从环境变量创建配置"""
        import os

        max_retries = int(os.getenv('HTTP_MAX_RETRIES', str(DEFAULT_MAX_RETRIES)))
        delays_str = os.getenv('HTTP_RETRY_DELAYS', ','.join(map(str, DEFAULT_RETRY_DELAYS)))
        retry_delays = tuple(map(int, delays_str.split(',')))

        timeout_seconds = int(os.getenv('HTTP_TIMEOUT_SECONDS', '60'))
        timeout = httpx.Timeout(timeout_seconds, connect=timeout_seconds / 2)

        return cls(max_retries=max_retries, retry_delays=retry_delays, timeout=timeout)


STANDARD_RETRY_CONFIG = RetryConfig()
AGGRESSIVE_RETRY_CONFIG = RetryConfig(max_retries=3, retry_delays=(1, 2, 4))
CONSERVATIVE_RETRY_CONFIG = RetryConfig(max_retries=1, retry_delays=(3,))
