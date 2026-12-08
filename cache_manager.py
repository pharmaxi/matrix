"""
PharmaIntel 缓存管理器
多级缓存策略实现

特性：
- 内存缓存（LRU Cache）
- Redis 分布式缓存（可选）
- 缓存装饰器（同步/异步）
- 缓存键生成策略
- 缓存失效机制
- 缓存监控统计

使用方法：
    from cache_manager import cached, cached_async, cache_manager

    @cached(ttl=300)
    def get_data(key):
        return expensive_operation(key)

    @cached_async(ttl=600)
    async def get_async_data(key):
        return await async_operation(key)
"""

import asyncio
import functools
import hashlib
import json
import logging
import pickle
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class CacheStats:
    """缓存统计信息"""
    hits: int = 0
    misses: int = 0
    sets: int = 0
    deletes: int = 0
    evictions: int = 0
    errors: int = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "sets": self.sets,
            "deletes": self.deletes,
            "evictions": self.evictions,
            "errors": self.errors,
            "hit_rate": round(self.hit_rate, 4),
        }


@dataclass
class CacheEntry:
    """缓存条目"""
    value: Any
    created_at: float
    ttl: float
    tags: List[str] = field(default_factory=list)

    @property
    def expired(self) -> bool:
        if self.ttl <= 0:
            return False
        return time.time() - self.created_at > self.ttl

    @property
    def remaining_ttl(self) -> float:
        if self.ttl <= 0:
            return float('inf')
        return max(0, self.ttl - (time.time() - self.created_at))


class MemoryCache:
    """
    内存缓存实现（LRU 策略）

    特性：
    - LRU 淘汰策略
    - TTL 过期机制
    - 线程安全
    - 标签批量失效
    """

    def __init__(self, max_size: int = 1000, default_ttl: float = 300):
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._lock = threading.RLock()
        self._stats = CacheStats()
        self._tag_index: Dict[str, set] = {}

    def _generate_key(self, *args, **kwargs) -> str:
        """生成缓存键"""
        key_parts = []
        for arg in args:
            if isinstance(arg, (str, int, float, bool)):
                key_parts.append(str(arg))
            else:
                key_parts.append(hashlib.md5(pickle.dumps(arg)).hexdigest()[:8])
        for k, v in sorted(kwargs.items()):
            if isinstance(v, (str, int, float, bool)):
                key_parts.append(f"{k}={v}")
            else:
                key_parts.append(f"{k}={hashlib.md5(pickle.dumps(v)).hexdigest()[:8]}")
        return ":".join(key_parts)

    def get(self, key: str) -> Tuple[Optional[Any], bool]:
        """获取缓存值"""
        with self._lock:
            if key not in self._cache:
                self._stats.misses += 1
                return None, False

            entry = self._cache[key]
            if entry.expired:
                self._delete_entry(key)
                self._stats.misses += 1
                self._stats.evictions += 1
                return None, False

            self._cache.move_to_end(key)
            self._stats.hits += 1
            return entry.value, True

    def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[float] = None,
        tags: Optional[List[str]] = None
    ) -> bool:
        """设置缓存值"""
        with self._lock:
            if key in self._cache:
                self._delete_entry(key)

            if len(self._cache) >= self._max_size:
                self._evict_lru()

            entry = CacheEntry(
                value=value,
                created_at=time.time(),
                ttl=ttl if ttl is not None else self._default_ttl,
                tags=tags or []
            )

            self._cache[key] = entry
            for tag in entry.tags:
                if tag not in self._tag_index:
                    self._tag_index[tag] = set()
                self._tag_index[tag].add(key)

            self._stats.sets += 1
            return True

    def delete(self, key: str) -> bool:
        """删除缓存"""
        with self._lock:
            if key not in self._cache:
                return False
            self._delete_entry(key)
            self._stats.deletes += 1
            return True

    def _delete_entry(self, key: str):
        """内部删除方法（不加锁）"""
        entry = self._cache.pop(key, None)
        if entry:
            for tag in entry.tags:
                if tag in self._tag_index:
                    self._tag_index[tag].discard(key)
                    if not self._tag_index[tag]:
                        del self._tag_index[tag]

    def _evict_lru(self):
        """淘汰最少使用的条目"""
        if not self._cache:
            return
        oldest_key = next(iter(self._cache))
        self._delete_entry(oldest_key)
        self._stats.evictions += 1

    def clear(self):
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._tag_index.clear()

    def invalidate_tag(self, tag: str) -> int:
        """根据标签失效缓存"""
        with self._lock:
            if tag not in self._tag_index:
                return 0
            keys_to_delete = list(self._tag_index[tag])
            for key in keys_to_delete:
                self._delete_entry(key)
                self._stats.deletes += 1
            return len(keys_to_delete)

    def cleanup_expired(self) -> int:
        """清理过期条目"""
        with self._lock:
            expired_keys = [
                key for key, entry in self._cache.items()
                if entry.expired
            ]
            for key in expired_keys:
                self._delete_entry(key)
                self._stats.evictions += 1
            return len(expired_keys)

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self._lock:
            stats = self._stats.to_dict()
            stats.update({
                "size": len(self._cache),
                "max_size": self._max_size,
                "tags_count": len(self._tag_index),
            })
            return stats

    def get_size_bytes(self) -> int:
        """获取缓存大小（字节）"""
        with self._lock:
            try:
                return len(pickle.dumps(self._cache))
            except Exception:
                return 0


class RedisCache:
    """
    Redis 分布式缓存实现

    特性：
    - 分布式缓存
    - 持久化
    - 集群支持
    """

    def __init__(self, redis_url: str, prefix: str = "pharmaintel:"):
        self._redis_url = redis_url
        self._prefix = prefix
        self._client = None
        self._stats = CacheStats()
        self._connected = False

    async def _get_client(self):
        if self._client is not None:
            try:
                await self._client.ping()
                return self._client
            except Exception:
                self._client = None
                self._connected = False

        try:
            import redis.asyncio as aioredis
            self._client = await aioredis.from_url(
                self._redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            await self._client.ping()
            self._connected = True
            logger.info(f"Redis 连接成功: {self._redis_url}")
            return self._client
        except ImportError:
            logger.warning("redis 库未安装，Redis 缓存不可用")
            self._connected = False
            return None
        except Exception as e:
            logger.error(f"Redis 连接失败: {e}")
            self._client = None
            self._connected = False
            return None

    def _make_key(self, key: str) -> str:
        """生成带前缀的键"""
        return f"{self._prefix}{key}"

    async def get(self, key: str) -> Tuple[Optional[Any], bool]:
        """获取缓存值"""
        try:
            client = await self._get_client()
            if client is None:
                self._stats.misses += 1
                return None, False

            full_key = self._make_key(key)
            data = await client.get(full_key)

            if data is None:
                self._stats.misses += 1
                return None, False

            value = json.loads(data)
            self._stats.hits += 1
            return value, True
        except Exception as e:
            logger.error(f"Redis get 错误: {e}")
            self._stats.errors += 1
            self._stats.misses += 1
            return None, False

    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[float] = None,
        tags: Optional[List[str]] = None
    ) -> bool:
        """设置缓存值"""
        try:
            client = await self._get_client()
            if client is None:
                return False

            full_key = self._make_key(key)
            data = json.dumps(value, ensure_ascii=False, default=str)

            if ttl and ttl > 0:
                await client.setex(full_key, int(ttl), data)
            else:
                await client.set(full_key, data)

            if tags:
                for tag in tags:
                    tag_key = self._make_key(f"tag:{tag}")
                    await client.sadd(tag_key, full_key)

            self._stats.sets += 1
            return True
        except Exception as e:
            logger.error(f"Redis set 错误: {e}")
            self._stats.errors += 1
            return False

    async def delete(self, key: str) -> bool:
        """删除缓存"""
        try:
            client = await self._get_client()
            if client is None:
                return False

            full_key = self._make_key(key)
            await client.delete(full_key)
            self._stats.deletes += 1
            return True
        except Exception as e:
            logger.error(f"Redis delete 错误: {e}")
            self._stats.errors += 1
            return False

    async def invalidate_tag(self, tag: str) -> int:
        """根据标签失效缓存"""
        try:
            client = await self._get_client()
            if client is None:
                return 0

            tag_key = self._make_key(f"tag:{tag}")
            keys = await client.smembers(tag_key)

            if keys:
                await client.delete(*keys)
                await client.delete(tag_key)
                self._stats.deletes += len(keys)
                return len(keys)
            return 0
        except Exception as e:
            logger.error(f"Redis invalidate_tag 错误: {e}")
            self._stats.errors += 1
            return 0

    async def clear(self):
        """清空缓存"""
        try:
            client = await self._get_client()
            if client is None:
                return

            keys = await client.keys(f"{self._prefix}*")
            if keys:
                await client.delete(*keys)
        except Exception as e:
            logger.error(f"Redis clear 错误: {e}")
            self._stats.errors += 1

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = self._stats.to_dict()
        stats["connected"] = self._connected
        return stats

    @property
    def is_connected(self) -> bool:
        return self._connected


class CacheManager:
    """
    多级缓存管理器

    支持内存缓存 + Redis 缓存的二级缓存架构
    """

    def __init__(
        self,
        memory_cache: Optional[MemoryCache] = None,
        redis_cache: Optional[RedisCache] = None,
        default_ttl: float = 300
    ):
        self._memory = memory_cache
        self._redis = redis_cache
        self._default_ttl = default_ttl
        self._key_prefix = "cache"

    def set_key_prefix(self, prefix: str):
        """设置缓存键前缀"""
        self._key_prefix = prefix

    def generate_key(
        self,
        func_name: str,
        *args,
        **kwargs
    ) -> str:
        """生成缓存键"""
        key_parts = [self._key_prefix, func_name]

        for arg in args:
            if isinstance(arg, (str, int, float, bool)):
                key_parts.append(str(arg))
            elif isinstance(arg, (list, dict, tuple)):
                key_parts.append(hashlib.md5(
                    json.dumps(arg, sort_keys=True, default=str).encode()
                ).hexdigest()[:8])
            else:
                key_parts.append(hashlib.md5(
                    pickle.dumps(arg)
                ).hexdigest()[:8])

        for k, v in sorted(kwargs.items()):
            if isinstance(v, (str, int, float, bool)):
                key_parts.append(f"{k}={v}")
            elif isinstance(v, (list, dict, tuple)):
                key_parts.append(f"{k}={hashlib.md5(json.dumps(v, sort_keys=True, default=str).encode()).hexdigest()[:8]}")
            else:
                key_parts.append(f"{k}={hashlib.md5(pickle.dumps(v)).hexdigest()[:8]}")

        return ":".join(key_parts)

    def get(self, key: str) -> Tuple[Optional[Any], bool]:
        """从缓存获取值（先查内存，再查 Redis）"""
        if self._memory:
            value, found = self._memory.get(key)
            if found:
                return value, True

        return None, False

    async def get_async(self, key: str) -> Tuple[Optional[Any], bool]:
        if self._memory:
            value, found = self._memory.get(key)
            if found:
                return value, True

        if self._redis:
            value, found = await self._redis.get(key)
            if found and self._memory:
                remaining_ttl = self._default_ttl
                self._memory.set(key, value, remaining_ttl)
            return value, found

        return None, False

    def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[float] = None,
        tags: Optional[List[str]] = None
    ):
        """设置缓存值"""
        actual_ttl = ttl if ttl is not None else self._default_ttl

        if self._memory:
            self._memory.set(key, value, actual_ttl, tags)

    async def set_async(
        self,
        key: str,
        value: Any,
        ttl: Optional[float] = None,
        tags: Optional[List[str]] = None
    ):
        """异步设置缓存值"""
        actual_ttl = ttl if ttl is not None else self._default_ttl

        if self._memory:
            self._memory.set(key, value, actual_ttl, tags)

        if self._redis:
            await self._redis.set(key, value, actual_ttl, tags)

    def delete(self, key: str):
        """删除缓存"""
        if self._memory:
            self._memory.delete(key)

    async def delete_async(self, key: str):
        """异步删除缓存"""
        if self._memory:
            self._memory.delete(key)
        if self._redis:
            await self._redis.delete(key)

    def invalidate_tag(self, tag: str) -> int:
        """根据标签失效缓存"""
        count = 0
        if self._memory:
            count += self._memory.invalidate_tag(tag)
        return count

    async def invalidate_tag_async(self, tag: str) -> int:
        """异步根据标签失效缓存"""
        count = 0
        if self._memory:
            count += self._memory.invalidate_tag(tag)
        if self._redis:
            count += await self._redis.invalidate_tag(tag)
        return count

    def clear(self):
        """清空缓存"""
        if self._memory:
            self._memory.clear()

    async def clear_async(self):
        """异步清空缓存"""
        if self._memory:
            self._memory.clear()
        if self._redis:
            await self._redis.clear()

    def cleanup(self) -> int:
        """清理过期缓存"""
        if self._memory:
            return self._memory.cleanup_expired()
        return 0

    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        stats = {
            "memory": self._memory.get_stats() if self._memory else None,
            "redis": self._redis.get_stats() if self._redis else None,
        }
        return stats

    def get_memory_size(self) -> int:
        """获取内存缓存大小（字节）"""
        if self._memory:
            return self._memory.get_size_bytes()
        return 0


def cached(
    ttl: Optional[float] = None,
    key_func: Optional[Callable] = None,
    tags: Optional[List[str]] = None,
    cache_none: bool = True
):
    """
    同步函数缓存装饰器

    Args:
        ttl: 缓存时间（秒），None 表示使用默认值
        key_func: 自定义缓存键生成函数
        tags: 缓存标签，用于批量失效
        cache_none: 是否缓存 None 值

    Returns:
        装饰器函数

    Example:
        @cached(ttl=300, tags=["drug_info"])
        def get_drug_info(drug_name: str):
            return fetch_from_database(drug_name)
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            cache = get_cache_manager()
            if cache is None:
                return func(*args, **kwargs)

            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = cache.generate_key(func.__name__, *args, **kwargs)

            value, found = cache.get(cache_key)
            if found:
                logger.debug(f"缓存命中: {cache_key}")
                return value

            logger.debug(f"缓存未命中: {cache_key}")
            result = func(*args, **kwargs)

            if result is not None or cache_none:
                cache.set(cache_key, result, ttl, tags)

            return result

        wrapper.cache_clear = lambda: get_cache_manager().delete(
            get_cache_manager().generate_key(func.__name__)
        )
        return wrapper
    return decorator


def cached_async(
    ttl: Optional[float] = None,
    key_func: Optional[Callable] = None,
    tags: Optional[List[str]] = None,
    cache_none: bool = True
):
    """
    异步函数缓存装饰器

    Args:
        ttl: 缓存时间（秒），None 表示使用默认值
        key_func: 自定义缓存键生成函数
        tags: 缓存标签，用于批量失效
        cache_none: 是否缓存 None 值

    Returns:
        装饰器函数

    Example:
        @cached_async(ttl=600, tags=["api_data"])
        async def fetch_api_data(endpoint: str):
            async with httpx.AsyncClient() as client:
                response = await client.get(endpoint)
                return response.json()
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            cache = get_cache_manager()
            if cache is None:
                return await func(*args, **kwargs)

            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = cache.generate_key(func.__name__, *args, **kwargs)

            value, found = await cache.get_async(cache_key)
            if found:
                logger.debug(f"缓存命中: {cache_key}")
                return value

            logger.debug(f"缓存未命中: {cache_key}")
            result = await func(*args, **kwargs)

            if result is not None or cache_none:
                await cache.set_async(cache_key, result, ttl, tags)

            return result

        wrapper.cache_clear = lambda: get_cache_manager().delete(
            get_cache_manager().generate_key(func.__name__)
        )
        return wrapper
    return decorator


_cache_manager: Optional[CacheManager] = None
_cache_lock = threading.Lock()


def init_cache(
    enabled: bool = True,
    cache_type: str = "memory",
    max_size: int = 1000,
    default_ttl: float = 300,
    redis_url: Optional[str] = None
) -> CacheManager:
    """
    初始化缓存管理器

    Args:
        enabled: 是否启用缓存
        cache_type: 缓存类型（memory/redis/both）
        max_size: 内存缓存最大条目数
        default_ttl: 默认缓存时间（秒）
        redis_url: Redis 连接 URL

    Returns:
        CacheManager 实例
    """
    global _cache_manager

    with _cache_lock:
        if not enabled:
            _cache_manager = None
            logger.info("缓存已禁用")
            return None

        memory_cache = None
        redis_cache = None

        if cache_type in ("memory", "both"):
            memory_cache = MemoryCache(max_size=max_size, default_ttl=default_ttl)
            logger.info(f"内存缓存已初始化: max_size={max_size}, default_ttl={default_ttl}s")

        if cache_type in ("redis", "both") and redis_url:
            redis_cache = RedisCache(redis_url)
            logger.info(f"Redis 缓存已配置: {redis_url}")

        _cache_manager = CacheManager(
            memory_cache=memory_cache,
            redis_cache=redis_cache,
            default_ttl=default_ttl
        )

        return _cache_manager


def get_cache_manager() -> Optional[CacheManager]:
    """获取缓存管理器实例"""
    return _cache_manager


def get_cache_stats() -> Dict[str, Any]:
    """获取缓存统计信息"""
    if _cache_manager is None:
        return {"enabled": False}
    return {
        "enabled": True,
        **_cache_manager.get_stats()
    }


def clear_cache():
    """清空所有缓存"""
    if _cache_manager:
        _cache_manager.clear()
        logger.info("缓存已清空")


def cleanup_cache() -> int:
    """清理过期缓存"""
    if _cache_manager:
        count = _cache_manager.cleanup()
        logger.info(f"已清理 {count} 个过期缓存条目")
        return count
    return 0
