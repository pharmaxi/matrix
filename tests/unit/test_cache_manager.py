"""
Unit tests for cache_manager.py

Test coverage:
- CacheStats dataclass
- CacheEntry dataclass
- MemoryCache operations
- CacheManager operations
- Decorators (cached, cached_async)
- Global functions
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch, AsyncMock

from cache_manager import (
    CacheStats,
    CacheEntry,
    MemoryCache,
    RedisCache,
    CacheManager,
    cached,
    cached_async,
    init_cache,
    get_cache_manager,
    get_cache_stats,
    clear_cache,
    cleanup_cache,
)


class TestCacheStats:
    def test_default_values(self):
        stats = CacheStats()
        assert stats.hits == 0
        assert stats.misses == 0
        assert stats.sets == 0
        assert stats.deletes == 0
        assert stats.evictions == 0
        assert stats.errors == 0

    def test_hit_rate_zero(self):
        stats = CacheStats()
        assert stats.hit_rate == 0.0

    def test_hit_rate_calculation(self):
        stats = CacheStats(hits=80, misses=20)
        assert stats.hit_rate == 0.8

    def test_hit_rate_no_requests(self):
        stats = CacheStats()
        assert stats.hit_rate == 0.0

    def test_to_dict(self):
        stats = CacheStats(hits=50, misses=10, sets=30, deletes=5, evictions=2, errors=1)
        result = stats.to_dict()
        
        assert result["hits"] == 50
        assert result["misses"] == 10
        assert result["sets"] == 30
        assert result["deletes"] == 5
        assert result["evictions"] == 2
        assert result["errors"] == 1
        assert result["hit_rate"] == pytest.approx(50/60, 0.01)


class TestCacheEntry:
    def test_not_expired(self):
        entry = CacheEntry(
            value="test",
            created_at=time.time(),
            ttl=300
        )
        assert not entry.expired

    def test_expired(self):
        entry = CacheEntry(
            value="test",
            created_at=time.time() - 400,
            ttl=300
        )
        assert entry.expired

    def test_no_expiry(self):
        entry = CacheEntry(
            value="test",
            created_at=time.time() - 1000,
            ttl=0
        )
        assert not entry.expired

    def test_remaining_ttl(self):
        entry = CacheEntry(
            value="test",
            created_at=time.time() - 100,
            ttl=300
        )
        assert 190 < entry.remaining_ttl < 210

    def test_remaining_ttl_infinite(self):
        entry = CacheEntry(
            value="test",
            created_at=time.time(),
            ttl=0
        )
        assert entry.remaining_ttl == float('inf')


class TestMemoryCache:
    def test_init(self):
        cache = MemoryCache(max_size=100, default_ttl=60)
        assert cache._max_size == 100
        assert cache._default_ttl == 60

    def test_set_and_get(self):
        cache = MemoryCache()
        cache.set("key1", "value1")
        
        value, found = cache.get("key1")
        assert found
        assert value == "value1"

    def test_get_not_found(self):
        cache = MemoryCache()
        value, found = cache.get("nonexistent")
        assert not found
        assert value is None

    def test_delete(self):
        cache = MemoryCache()
        cache.set("key1", "value1")
        
        result = cache.delete("key1")
        assert result
        
        value, found = cache.get("key1")
        assert not found

    def test_delete_nonexistent(self):
        cache = MemoryCache()
        result = cache.delete("nonexistent")
        assert not result

    def test_clear(self):
        cache = MemoryCache()
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        
        cache.clear()
        
        assert len(cache._cache) == 0

    def test_lru_eviction(self):
        cache = MemoryCache(max_size=3)
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.set("key3", "value3")
        cache.set("key4", "value4")
        
        value, found = cache.get("key1")
        assert not found
        
        value, found = cache.get("key4")
        assert found

    def test_lru_access_order(self):
        cache = MemoryCache(max_size=3)
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.set("key3", "value3")
        
        cache.get("key1")
        cache.set("key4", "value4")
        
        value, found = cache.get("key1")
        assert found
        
        value, found = cache.get("key2")
        assert not found

    def test_ttl_expiry(self):
        cache = MemoryCache(default_ttl=0.1)
        cache.set("key1", "value1", ttl=0.1)
        
        time.sleep(0.15)
        
        value, found = cache.get("key1")
        assert not found

    def test_tags(self):
        cache = MemoryCache()
        cache.set("key1", "value1", tags=["tag1", "tag2"])
        cache.set("key2", "value2", tags=["tag1"])
        
        count = cache.invalidate_tag("tag1")
        assert count == 2
        
        value, found = cache.get("key1")
        assert not found
        value, found = cache.get("key2")
        assert not found

    def test_invalidate_tag_partial(self):
        cache = MemoryCache()
        cache.set("key1", "value1", tags=["tag1"])
        cache.set("key2", "value2", tags=["tag2"])
        
        count = cache.invalidate_tag("tag1")
        assert count == 1
        
        value, found = cache.get("key1")
        assert not found
        value, found = cache.get("key2")
        assert found

    def test_cleanup_expired(self):
        cache = MemoryCache()
        cache.set("key1", "value1", ttl=0.1)
        cache.set("key2", "value2", ttl=100)
        
        time.sleep(0.15)
        
        count = cache.cleanup_expired()
        assert count == 1
        
        value, found = cache.get("key2")
        assert found

    def test_get_stats(self):
        cache = MemoryCache()
        cache.set("key1", "value1")
        cache.get("key1")
        cache.get("nonexistent")
        
        stats = cache.get_stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["sets"] == 1
        assert stats["size"] == 1


class TestCacheManager:
    def test_init(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        assert manager._memory is not None

    def test_set_and_get(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        manager.set("key1", "value1")
        value, found = manager.get("key1")
        
        assert found
        assert value == "value1"

    def test_delete(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        manager.set("key1", "value1")
        manager.delete("key1")
        
        value, found = manager.get("key1")
        assert not found

    def test_clear(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        manager.set("key1", "value1")
        manager.clear()
        
        assert len(memory_cache._cache) == 0

    def test_generate_key(self):
        manager = CacheManager()
        
        key = manager.generate_key("func_name", "arg1", "arg2", kwarg1="value1")
        assert "func_name" in key
        assert "arg1" in key
        assert "arg2" in key

    def test_generate_key_with_dict(self):
        manager = CacheManager()
        
        key = manager.generate_key("func_name", {"nested": "data"})
        assert "func_name" in key

    def test_invalidate_tag(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        manager.set("key1", "value1", tags=["tag1"])
        count = manager.invalidate_tag("tag1")
        
        assert count == 1

    def test_get_stats(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        stats = manager.get_stats()
        assert "memory" in stats
        assert stats["memory"] is not None

    def test_get_memory_size(self):
        memory_cache = MemoryCache()
        manager = CacheManager(memory_cache=memory_cache)
        
        manager.set("key1", "value1")
        size = manager.get_memory_size()
        assert size > 0


class TestCachedDecorator:
    def test_cached_basic(self):
        call_count = 0
        
        @cached(ttl=60)
        def expensive_function(x):
            nonlocal call_count
            call_count += 1
            return x * 2
        
        init_cache(enabled=True, cache_type="memory")
        
        result1 = expensive_function(5)
        result2 = expensive_function(5)
        
        assert result1 == 10
        assert result2 == 10
        assert call_count == 1

    def test_cached_different_args(self):
        call_count = 0
        
        @cached(ttl=60)
        def expensive_function(x):
            nonlocal call_count
            call_count += 1
            return x * 2
        
        init_cache(enabled=True, cache_type="memory")
        
        result1 = expensive_function(5)
        result2 = expensive_function(10)
        
        assert result1 == 10
        assert result2 == 20
        assert call_count == 2

    def test_cached_disabled(self):
        call_count = 0
        
        @cached(ttl=60)
        def expensive_function(x):
            nonlocal call_count
            call_count += 1
            return x * 2
        
        init_cache(enabled=False)
        
        result1 = expensive_function(5)
        result2 = expensive_function(5)
        
        assert result1 == 10
        assert result2 == 10
        assert call_count == 2


class TestCachedAsyncDecorator:
    @pytest.mark.asyncio
    async def test_cached_async_basic(self):
        call_count = 0
        
        @cached_async(ttl=60)
        async def async_function(x):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.01)
            return x * 2
        
        init_cache(enabled=True, cache_type="memory")
        
        result1 = await async_function(5)
        result2 = await async_function(5)
        
        assert result1 == 10
        assert result2 == 10
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_cached_async_different_args(self):
        call_count = 0
        
        @cached_async(ttl=60)
        async def async_function(x):
            nonlocal call_count
            call_count += 1
            return x * 2
        
        init_cache(enabled=True, cache_type="memory")
        
        result1 = await async_function(5)
        result2 = await async_function(10)
        
        assert result1 == 10
        assert result2 == 20
        assert call_count == 2


class TestGlobalFunctions:
    def test_init_cache_memory(self):
        manager = init_cache(enabled=True, cache_type="memory", max_size=100)
        assert manager is not None
        assert get_cache_manager() is not None

    def test_init_cache_disabled(self):
        manager = init_cache(enabled=False)
        assert manager is None

    def test_get_cache_stats(self):
        init_cache(enabled=True, cache_type="memory")
        stats = get_cache_stats()
        
        assert "enabled" in stats
        assert stats["enabled"] is True

    def test_get_cache_stats_disabled(self):
        init_cache(enabled=False)
        stats = get_cache_stats()
        
        assert stats["enabled"] is False

    def test_clear_cache(self):
        init_cache(enabled=True, cache_type="memory")
        manager = get_cache_manager()
        manager.set("key1", "value1")
        
        clear_cache()
        
        value, found = manager.get("key1")
        assert not found

    def test_cleanup_cache(self):
        init_cache(enabled=True, cache_type="memory")
        manager = get_cache_manager()
        manager.set("key1", "value1", ttl=0.1)
        
        time.sleep(0.15)
        count = cleanup_cache()
        
        assert count == 1


class TestConcurrency:
    def test_concurrent_access(self):
        cache = MemoryCache()
        errors = []
        
        def writer(start, count):
            try:
                for i in range(count):
                    cache.set(f"key_{start}_{i}", f"value_{start}_{i}")
            except Exception as e:
                errors.append(e)
        
        import threading
        threads = [
            threading.Thread(target=writer, args=(i, 100))
            for i in range(5)
        ]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        assert len(errors) == 0
