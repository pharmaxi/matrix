"""
http_client_pool.py
====================
HTTP 连接池管理器，每个事件循环独立持有异步客户端。

核心功能：
  1. 同一事件循环内复用 httpx.AsyncClient
  2. 连接池配置优化（max_keepalive、并发限制）
  3. 自动重试机制（网络抖动恢复）
  4. 请求日志记录（便于调试和监控）
  5. 资源优雅清理

使用方法：
    from http_client_pool import get_http_client

    client = await get_http_client()
    response = await client.get("https://api.example.com/data")
"""

from __future__ import annotations

import asyncio
import logging
import time
import threading
from typing import Optional
from dataclasses import dataclass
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


@dataclass
class _LoopResources:
    """The lock and client are used only by the loop that owns this record."""
    lock: asyncio.Lock
    client: Optional[httpx.AsyncClient] = None
    retired: bool = False


class HttpClientPool:
    """
    全局管理器、按事件循环分开的 HTTP 连接池

    特性：
    - 同一事件循环的数据源共享 AsyncClient
    - 不同线程/asyncio.run 任务不共享异步客户端或异步锁
    - 自动连接复用（Keep-Alive）
    - 智能超时控制（connect/read/write/pool分离）
    - 请求级日志记录
    - 异常分类和处理建议

    资源必须在所属事件循环关闭之前调用 close() 清理。
    """

    _instance: Optional["HttpClientPool"] = None
    _instance_lock = threading.RLock()

    def __init__(self, config: HttpClientConfig = None):
        if HttpClientPool._instance is not None:
            raise RuntimeError("Use HttpClientPool.get_instance() to get the singleton")

        self._config = config or HttpClientConfig()
        self._registry_lock = threading.RLock()
        self._loop_resources: dict[asyncio.AbstractEventLoop, _LoopResources] = {}
        self._discarded_closed_loop_pools = 0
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
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(config)
            return cls._instance

    @classmethod
    def reset_instance(cls):
        """Reset an idle manager; never switch away from another live loop.

        Owners with an initialized client must await cleanup_http_client() first.
        This synchronous test/restart API cannot safely close another loop's I/O.
        """
        global _global_pool
        with cls._instance_lock:
            if cls._instance is not None:
                with cls._instance._registry_lock:
                    cls._instance._discard_closed_loops()
                    if any(not state.retired for state in cls._instance._loop_resources.values()):
                        raise RuntimeError("Await cleanup_http_client() in each owner loop before resetting the pool")
            cls._instance = None
            _global_pool = None

    def _discard_closed_loops(self) -> None:
        """Drop obsolete registry records, without touching another loop's I/O.

        Called under the registry lock. A client left after its owner has already
        closed cannot safely be aclosed from a different loop; normal owners must
        clean up before asyncio.run returns.
        """
        for loop in tuple(self._loop_resources):
            if loop.is_closed():
                state = self._loop_resources.pop(loop)
                self._discarded_closed_loop_pools += 1
                if state.client is not None and not state.client.is_closed:
                    logger.warning("[HttpClientPool] owner loop closed before cleanup; discarded obsolete registration")

    def _resources_for_current_loop(self) -> _LoopResources:
        loop = asyncio.get_running_loop()
        with self._registry_lock:
            self._discard_closed_loops()
            if loop not in self._loop_resources:
                self._loop_resources[loop] = _LoopResources(lock=asyncio.Lock())
            return self._loop_resources[loop]

    async def initialize(self) -> httpx.AsyncClient:
        """
        初始化HTTP客户端（懒加载）

        Returns:
            httpx.AsyncClient: 配置好连接池的异步客户端
        """
        while True:
            state = self._resources_for_current_loop()
            async with state.lock:
                if state.retired:
                    # A waiter may have obtained this record before close().
                    # Retry against the new record instead of orphaning a client.
                    continue
                if state.client is not None and not state.client.is_closed:
                    return state.client

                logger.info("[HttpClientPool] 正在为当前事件循环创建HTTP连接池...")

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
                state.client = httpx.AsyncClient(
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

                return state.client

    async def get_client(self) -> httpx.AsyncClient:
        """获取HTTP客户端（自动初始化）"""
        return await self.initialize()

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
                with self._registry_lock:
                    self._stats["total_requests"] += 1

                response = await client.request(method, url, **kwargs)

                with self._registry_lock:
                    self._stats["successful_requests"] += 1

                yield response
                return

            except Exception as e:
                last_error = e
                with self._registry_lock:
                    self._stats["failed_requests"] += 1

                if attempt < self._config.max_retries:
                    with self._registry_lock:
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
        """Close only resources owned by the currently running event loop."""
        loop = asyncio.get_running_loop()
        with self._registry_lock:
            self._discard_closed_loops()
            state = self._loop_resources.get(loop)
        if state is None:
            return
        async with state.lock:
            state.retired = True
            try:
                if state.client is not None and not state.client.is_closed:
                    logger.info("[HttpClientPool] 正在关闭当前事件循环HTTP连接池...")
                    await state.client.aclose()
            finally:
                with self._registry_lock:
                    if self._loop_resources.get(loop) is state:
                        self._loop_resources.pop(loop)
                logger.info("[HttpClientPool] 当前事件循环HTTP连接池记录已清理")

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
        """Keep cumulative counters and disclose the current loop's pool state."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        with self._registry_lock:
            self._discard_closed_loops()
            base_stats = self._stats.copy()
            active = [state for state in self._loop_resources.values()
                      if not state.retired and state.client is not None and not state.client.is_closed]
            current = self._loop_resources.get(loop)
            client = current.client if current is not None and not current.retired else None
            base_stats["active_loop_pools"] = len(active)
            base_stats["discarded_closed_loop_pools"] = self._discarded_closed_loop_pools
        if client is not None and not client.is_closed:
            base_stats["is_initialized"] = True
            transport_pool = getattr(getattr(client, "_transport", None), "_pool", None)
            connections = getattr(transport_pool, "_connections", None)
            base_stats["pool_size"] = len(connections) if connections is not None else "N/A"
        else:
            base_stats["is_initialized"] = bool(active) if loop is None else False
        return base_stats


# ============================================================
# 便捷函数（供外部直接调用）
# ============================================================

_global_pool: Optional[HttpClientPool] = None


async def get_http_client() -> httpx.AsyncClient:
    """
    获取当前事件循环的HTTP客户端（便捷函数）

    Returns:
        httpx.AsyncClient: 当前事件循环复用的HTTP客户端（带连接池）
    """
    global _global_pool
    with HttpClientPool._instance_lock:
        pool = HttpClientPool.get_instance()
        _global_pool = pool
    return await pool.get_client()


async def get_http_pool() -> HttpClientPool:
    """
    获取HTTP连接池管理器（高级用法）

    Returns:
        HttpClientPool: 连接池管理器实例
    """
    global _global_pool
    with HttpClientPool._instance_lock:
        pool = HttpClientPool.get_instance()
        _global_pool = pool
    return pool


async def cleanup_http_client() -> None:
    """Await in the owner loop before it closes; other loop clients are kept."""
    with HttpClientPool._instance_lock:
        pool = _global_pool or HttpClientPool._instance
    if pool is not None:
        await pool.close()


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
