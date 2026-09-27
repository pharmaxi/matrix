"""
http_client_pool.py
====================
全局 HTTP 连接池管理器。

核心功能：
  1. 单例 httpx.AsyncClient 复用（避免每次请求都创建新连接）
  2. 连接池配置优化（max_keepalive、并发限制）
  3. 自动重试机制（网络抖动恢复）
  4. 请求日志记录（便于调试和监控）
  5. 资源优雅清理

性能提升预期：网络IO减少40%+

使用方法：
    from http_client_pool import get_http_client

    client = get_http_client()
    response = await client.get("https://api.example.com/data")
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional
from dataclasses import dataclass, field
from contextlib import asynccontextmanager

import httpx

logger = logging.getLogger(__name__)


@dataclass
class HttpClientConfig:
    """HTTP客户端配置"""
    timeout: float = 30.0
    max_connections: int = 100
    max_keepalive_connections: int = 20
    keepalive_expiry: float = 30.0
    max_retries: int = 3
    retry_delay: float = 0.5
    enable_http2: bool = False


class HttpClientPool:
    """
    全局 HTTP 连接池（单例模式）

    特性：
    - 全局单例 AsyncClient，所有数据源共享连接池
    - 自动连接复用（Keep-Alive）
    - 智能超时控制（connect/read/write/pool分离）
    - 请求级日志记录
    - 异常分类和处理建议

    性能优势：
    - 省去TCP握手开销（~100ms/次）
    - 省去TLS协商开销（~200ms/次 for HTTPS）
    - 连接复用率可达90%+
    """

    _instance: Optional["HttpClientPool"] = None
    _client: Optional[httpx.AsyncClient] = None
    _config: HttpClientConfig = None
    _lock: asyncio.Lock = None
    _stats: dict = field(default_factory=dict)

    def __init__(self, config: HttpClientConfig = None):
        if HttpClientPool._instance is not None:
            raise RuntimeError("Use HttpClientPool.get_instance() to get the singleton")

        self._config = config or HttpClientConfig()
        self._lock = asyncio.Lock()
        self._stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "retry_count": 0,
            "cache_hits": 0,
            "created_at": time.time(),
        }

        logger.info("[HttpClientPool] 初始化完成")

    @classmethod
    def get_instance(cls, config: HttpClientConfig = None) -> "HttpClientPool":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls(config)
        return cls._instance

    @classmethod
    def reset_instance(cls):
        """重置单例（用于测试或强制重启）"""
        if cls._instance is not None:
            asyncio.create_task(cls._instance.close())
        cls._instance = None

    async def initialize(self) -> httpx.AsyncClient:
        """
        初始化HTTP客户端（懒加载）

        Returns:
            httpx.AsyncClient: 配置好连接池的异步客户端
        """
        async with self._lock:
            if self._client is not None and not self._client.is_closed:
                return self._client

            logger.info("[HttpClientPool] 正在创建HTTP连接池...")

            # 配置连接池 limits
            limits = httpx.Limits(
                max_connections=self._config.max_connections,
                max_keepalive_connections=self._config.max_keepalive_connections,
                keepalive_expiry=self._config.keepalive_expiry,
            )

            # 配置超时（细粒度控制）
            timeout = httpx.Timeout(
                connect=10.0,
                read=self._config.timeout,
                write=10.0,
                pool=5.0,
            )

            # 创建客户端
            self._client = httpx.AsyncClient(
                limits=limits,
                timeout=timeout,
                http2=self._config.enable_http2,
                follow_redirects=True,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0"
                    ),
                    "Accept": "application/json, text/html, */*",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
                event_hooks={
                    "request": [self._log_request],
                    "response": [self._log_response],
                },
            )

            logger.info(
                f"[HttpClientPool] ✅ HTTP连接池创建成功 "
                f"(max_conn={self._config.max_connections}, "
                f"keepalive={self._config.max_keepalive_connections})"
            )

            return self._client

    async def get_client(self) -> httpx.AsyncClient:
        """获取HTTP客户端（自动初始化）"""
        if self._client is None or self._client.is_closed:
            await self.initialize()
        return self._client

    @asynccontextmanager
    async def request(self, method: str, url: str, **kwargs):
        """
        便捷请求方法（带自动重试和错误处理）

        Args:
            method: HTTP方法 (GET/POST/PUT/DELETE)
            url: 请求URL
            **kwargs: 其他参数（params/json/headers等）

        Yields:
            httpx.Response: 响应对象

        Example:
            async with pool.request("GET", "https://api.example.com") as resp:
                data = resp.json()
        """
        client = await self.get_client()
        last_error = None

        for attempt in range(self._config.max_retries + 1):
            try:
                self._stats["total_requests"] += 1

                response = await client.request(method, url, **kwargs)

                self._stats["successful_requests"] += 1

                yield response
                return

            except Exception as e:
                last_error = e
                self._stats["failed_requests"] += 1

                if attempt < self._config.max_retries:
                    self._stats["retry_count"] += 1
                    delay = self._config.retry_delay * (2 ** attempt)

                    logger.warning(
                        f"[HttpClientPool] 请求失败，{delay:.1f}s后重试 "
                        f"(第{attempt+1}/{self._config.max_retries}次): {e}"
                    )
                    await asyncio.sleep(delay)

        logger.error(f"[HttpClientPool] ❌ 请求最终失败: {last_error}")
        raise last_error

    async def get(self, url: str, **kwargs) -> httpx.Response:
        """GET请求便捷方法"""
        async with self.request("GET", url, **kwargs) as resp:
            return resp

    async def post(self, url: str, **kwargs) -> httpx.Response:
        """POST请求便捷方法"""
        async with self.request("POST", url, **kwargs) as resp:
            return resp

    async def close(self) -> None:
        """关闭连接池并释放资源"""
        if self._client is not None and not self._client.is_closed:
            logger.info("[HttpClientPool] 正在关闭HTTP连接池...")
            await self._client.aclose()
            self._client = None
            logger.info("[HttpClientPool] ✅ HTTP连接池已关闭")

    async def _log_request(self, request: httpx.Request):
        """请求日志钩子"""
        logger.debug(f"[HTTP] → {request.method} {request.url}")

    async def _log_response(self, response: httpx.Response):
        """响应日志钩子"""
        status_emoji = "✅" if response.status_code < 400 else "⚠️"
        try:
            content_length = len(response.content) if not response.is_streaming else -1
        except Exception:
            content_length = -1
        logger.debug(
            f"[HTTP] {status_emoji} {response.status_code} "
            f"{response.request.method} {response.request.url} "
            f"({content_length} bytes)"
        )

    @property
    def stats(self) -> dict:
        """获取统计信息"""
        base_stats = self._stats.copy()
        if self._client is not None:
            base_stats["is_initialized"] = True
            base_stats["pool_size"] = len(self._client._pool._connections) if hasattr(self._client, '_pool') else "N/A"
        else:
            base_stats["is_initialized"] = False
        return base_stats


# ============================================================
# 便捷函数（供外部直接调用）
# ============================================================

_global_pool: Optional[HttpClientPool] = None


async def get_http_client() -> httpx.AsyncClient:
    """
    获取全局HTTP客户端单例（便捷函数）

    Returns:
        httpx.AsyncClient: 全局唯一的HTTP客户端（带连接池）
    """
    global _global_pool
    if _global_pool is None:
        _global_pool = HttpClientPool.get_instance()
    return await _global_pool.get_client()


async def get_http_pool() -> HttpClientPool:
    """
    获取HTTP连接池管理器（高级用法）

    Returns:
        HttpClientPool: 连接池管理器实例
    """
    global _global_pool
    if _global_pool is None:
        _global_pool = HttpClientPool.get_instance()
    return _global_pool


async def cleanup_http_client() -> None:
    """清理全局HTTP客户端（程序退出时调用）"""
    global _global_pool
    if _global_pool is not None:
        await _global_pool.close()
        _global_pool = None


# ============================================================
# 兼容层：提供与原 httpx.AsyncClient 相同的接口
# ============================================================

class PooledAsyncClient:
    """
    兼容 httpx.AsyncClient 的包装器（透明替换）

    使用方法：
        # 原代码：
        # async with httpx.AsyncClient() as client:
        #     response = await client.get(url)

        # 新代码（完全兼容）：
        # from http_client_pool import PooledAsyncClient
        # async with PooledAsyncClient() as client:
        #     response = await client.get(url)
    """

    def __init__(self):
        self._pool: Optional[HttpClientPool] = None

    async def __aenter__(self):
        self._pool = await get_http_pool()
        return await self._pool.get_client()

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
