"""
Integration tests for cache system

Test coverage:
- Cache initialization
- Cache with API requests
- Cache invalidation
- Cache statistics
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestCacheInitialization:
    @pytest.mark.integration
    def test_cache_initializes_on_app_create(self):
        from server import create_app
        from cache_manager import get_cache_manager
        
        app = create_app()
        
        cache = get_cache_manager()
        assert cache is not None

    @pytest.mark.integration
    def test_cache_stats_available(self):
        from server import create_app
        from cache_manager import get_cache_stats
        
        app = create_app()
        
        stats = get_cache_stats()
        assert "enabled" in stats


class TestCacheWithAPI:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_query_caching(self):
        from server import create_app
        from cache_manager import get_cache_manager, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response1 = await client.post(
                "/query",
                json={"drug_name": "test_cache_drug"}
            )
            
            assert response1.status_code == 200
            task_id1 = response1.json()["task_id"]
            
            response2 = await client.post(
                "/query",
                json={"drug_name": "test_cache_drug"}
            )
            
            assert response2.status_code == 200
            task_id2 = response2.json()["task_id"]
            
            assert task_id1 != task_id2

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cache_clear_endpoint(self):
        from server import create_app
        from cache_manager import get_cache_manager, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        app = create_app()
        cache = get_cache_manager()
        
        cache.set("test_key", "test_value")
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post("/api/cache/clear")
            
            assert response.status_code == 200
            assert response.json()["status"] == "success"
        
        value, found = cache.get("test_key")
        assert not found

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cache_stats_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/cache/stats")
            
            assert response.status_code == 200
            data = response.json()
            assert "enabled" in data
            assert "config" in data
            assert "stats" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cache_cleanup_endpoint(self):
        from server import create_app
        from cache_manager import get_cache_manager, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        app = create_app()
        cache = get_cache_manager()
        
        cache.set("expire_key", "value", ttl=0.1)
        time.sleep(0.15)
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post("/api/cache/cleanup")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert "cleaned_count" in data


class TestCacheInvalidation:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_invalidate_by_tag(self):
        from server import create_app
        from cache_manager import get_cache_manager, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        app = create_app()
        cache = get_cache_manager()
        
        cache.set("key1", "value1", tags=["test_tag"])
        cache.set("key2", "value2", tags=["test_tag"])
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.delete("/api/cache/tag/test_tag")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert data["invalidated_count"] == 2
        
        value1, found1 = cache.get("key1")
        value2, found2 = cache.get("key2")
        assert not found1
        assert not found2


class TestCachePerformance:
    @pytest.mark.integration
    def test_cache_hit_rate_tracking(self):
        from cache_manager import MemoryCache
        
        cache = MemoryCache()
        
        cache.set("key1", "value1")
        cache.get("key1")
        cache.get("key1")
        cache.get("nonexistent")
        
        stats = cache.get_stats()
        assert stats["hits"] == 2
        assert stats["misses"] == 1
        assert stats["hit_rate"] == pytest.approx(2/3, 0.01)

    @pytest.mark.integration
    def test_cache_eviction_tracking(self):
        from cache_manager import MemoryCache
        
        cache = MemoryCache(max_size=3)
        
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.set("key3", "value3")
        cache.set("key4", "value4")
        
        stats = cache.get_stats()
        assert stats["evictions"] == 1

    @pytest.mark.integration
    def test_cache_size_tracking(self):
        from cache_manager import MemoryCache
        
        cache = MemoryCache(max_size=100)
        
        for i in range(50):
            cache.set(f"key_{i}", f"value_{i}")
        
        stats = cache.get_stats()
        assert stats["size"] == 50


class TestCacheConcurrency:
    @pytest.mark.integration
    def test_concurrent_cache_access(self):
        from cache_manager import MemoryCache
        
        cache = MemoryCache()
        errors = []
        
        def writer(thread_id):
            try:
                for i in range(100):
                    cache.set(f"key_{thread_id}_{i}", f"value_{thread_id}_{i}")
            except Exception as e:
                errors.append(e)
        
        def reader(thread_id):
            try:
                for i in range(100):
                    cache.get(f"key_{thread_id}_{i}")
            except Exception as e:
                errors.append(e)
        
        import threading
        threads = []
        
        for i in range(5):
            threads.append(threading.Thread(target=writer, args=(i,)))
            threads.append(threading.Thread(target=reader, args=(i,)))
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        assert len(errors) == 0


class TestCacheWithDecorators:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cached_async_decorator(self):
        from cache_manager import cached_async, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        
        call_count = 0
        
        @cached_async(ttl=60)
        async def expensive_async_operation(x):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.01)
            return x * 2
        
        result1 = await expensive_async_operation(5)
        result2 = await expensive_async_operation(5)
        
        assert result1 == 10
        assert result2 == 10
        assert call_count == 1

    @pytest.mark.integration
    def test_cached_decorator(self):
        from cache_manager import cached, init_cache
        
        init_cache(enabled=True, cache_type="memory")
        
        call_count = 0
        
        @cached(ttl=60)
        def expensive_operation(x):
            nonlocal call_count
            call_count += 1
            return x * 2
        
        result1 = expensive_operation(5)
        result2 = expensive_operation(5)
        
        assert result1 == 10
        assert result2 == 10
        assert call_count == 1


class TestCacheIntegrationWithHealthCheck:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cache_health_check(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health/detailed")
            
            assert response.status_code == 200
            data = response.json()
            
            cache_check = None
            for check in data["checks"]:
                if check["name"] == "Cache":
                    cache_check = check
                    break
            
            assert cache_check is not None
            assert cache_check["status"] in ("healthy", "not_configured")
