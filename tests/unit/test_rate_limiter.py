"""
Unit tests for rate_limiter.py

Test coverage:
- RateLimitStrategy enum
- RateLimitConfig dataclass
- TokenBucket implementation
- SlidingWindow implementation
- FixedWindow implementation
- RateLimitResult dataclass
- RateLimiter class
- AsyncRateLimiter class
- Global functions
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch

from rate_limiter import (
    RateLimitStrategy,
    RateLimitConfig,
    TokenBucket,
    SlidingWindow,
    FixedWindow,
    RateLimitResult,
    RateLimiter,
    AsyncRateLimiter,
    init_rate_limiter,
    get_rate_limiter,
)


class TestRateLimitStrategy:
    def test_enum_values(self):
        assert RateLimitStrategy.TOKEN_BUCKET.value == "token_bucket"
        assert RateLimitStrategy.SLIDING_WINDOW.value == "sliding_window"
        assert RateLimitStrategy.FIXED_WINDOW.value == "fixed_window"


class TestRateLimitConfig:
    def test_default_values(self):
        config = RateLimitConfig()
        assert config.requests_per_minute == 60
        assert config.requests_per_hour == 1000
        assert config.burst_size == 0
        assert config.effective_burst_size == 60
        assert config.strategy == RateLimitStrategy.TOKEN_BUCKET
        assert config.enabled is True

    def test_custom_values(self):
        config = RateLimitConfig(
            requests_per_minute=100,
            requests_per_hour=2000,
            burst_size=20,
            enabled=False
        )
        assert config.requests_per_minute == 100
        assert config.requests_per_hour == 2000
        assert config.burst_size == 20
        assert config.enabled is False


class TestTokenBucket:
    def test_init(self):
        bucket = TokenBucket(
            tokens=10,
            last_update=time.time(),
            capacity=10,
            refill_rate=1.0
        )
        assert bucket.tokens == 10
        assert bucket.capacity == 10

    def test_consume_success(self):
        bucket = TokenBucket(
            tokens=10,
            last_update=time.time(),
            capacity=10,
            refill_rate=1.0
        )
        
        result = bucket.consume(1)
        assert result is True
        assert bucket.tokens == 9

    def test_consume_failure(self):
        bucket = TokenBucket(
            tokens=0,
            last_update=time.time(),
            capacity=10,
            refill_rate=1.0
        )
        
        result = bucket.consume(1)
        assert result is False

    def test_refill(self):
        bucket = TokenBucket(
            tokens=0,
            last_update=time.time() - 5,
            capacity=10,
            refill_rate=2.0
        )
        
        result = bucket.consume(1)
        assert result is True
        assert bucket.tokens >= 9

    def test_refill_cap(self):
        bucket = TokenBucket(
            tokens=10,
            last_update=time.time() - 100,
            capacity=10,
            refill_rate=1.0
        )
        
        bucket.consume(0)
        assert bucket.tokens == 10

    def test_get_wait_time(self):
        bucket = TokenBucket(
            tokens=0,
            last_update=time.time(),
            capacity=10,
            refill_rate=1.0
        )
        
        wait_time = bucket.get_wait_time(5)
        assert wait_time == 5.0

    def test_get_wait_time_has_tokens(self):
        bucket = TokenBucket(
            tokens=10,
            last_update=time.time(),
            capacity=10,
            refill_rate=1.0
        )
        
        wait_time = bucket.get_wait_time(5)
        assert wait_time == 0.0


class TestSlidingWindow:
    def test_init(self):
        window = SlidingWindow(window_size=60.0, max_requests=60)
        assert window.window_size == 60.0
        assert window.max_requests == 60

    def test_is_allowed(self):
        window = SlidingWindow(window_size=60.0, max_requests=10)
        
        for _ in range(10):
            assert window.is_allowed()
        
        assert not window.is_allowed()

    def test_window_expiry(self):
        window = SlidingWindow(window_size=0.1, max_requests=1)
        
        assert window.is_allowed()
        assert not window.is_allowed()
        
        time.sleep(0.15)
        assert window.is_allowed()

    def test_get_wait_time(self):
        window = SlidingWindow(window_size=60.0, max_requests=1)
        window.is_allowed()
        
        wait_time = window.get_wait_time()
        assert 0 < wait_time <= 60


class TestFixedWindow:
    def test_init(self):
        window = FixedWindow(window_size=60.0, max_requests=60)
        assert window.window_size == 60.0
        assert window.max_requests == 60

    def test_is_allowed(self):
        window = FixedWindow(window_size=60.0, max_requests=10)
        
        for _ in range(10):
            assert window.is_allowed()
        
        assert not window.is_allowed()

    def test_window_reset(self):
        window = FixedWindow(window_size=0.1, max_requests=1)
        
        assert window.is_allowed()
        assert not window.is_allowed()
        
        time.sleep(0.15)
        assert window.is_allowed()

    def test_get_wait_time(self):
        window = FixedWindow(window_size=60.0, max_requests=10)
        window.is_allowed()
        
        wait_time = window.get_wait_time()
        assert 0 < wait_time <= 60


class TestRateLimitResult:
    def test_to_headers(self):
        result = RateLimitResult(
            allowed=True,
            limit=60,
            remaining=55,
            reset_time=time.time() + 60
        )
        
        headers = result.to_headers()
        assert "X-RateLimit-Limit" in headers
        assert "X-RateLimit-Remaining" in headers
        assert "X-RateLimit-Reset" in headers
        assert "Retry-After" not in headers

    def test_to_headers_with_retry(self):
        result = RateLimitResult(
            allowed=False,
            limit=60,
            remaining=0,
            reset_time=time.time() + 60,
            retry_after=30
        )
        
        headers = result.to_headers()
        assert "Retry-After" in headers
        assert headers["Retry-After"] == "30"


class TestRateLimiter:
    def test_init(self):
        limiter = RateLimiter()
        assert limiter.config.enabled is True

    def test_check_rate_limit_allowed(self):
        config = RateLimitConfig(requests_per_minute=10)
        limiter = RateLimiter(config)
        
        result = limiter.check_rate_limit("192.168.1.1")
        assert result.allowed
        assert result.remaining >= 0

    def test_check_rate_limit_exceeded(self):
        config = RateLimitConfig(requests_per_minute=2)
        limiter = RateLimiter(config)
        
        limiter.check_rate_limit("192.168.1.1")
        limiter.check_rate_limit("192.168.1.1")
        result = limiter.check_rate_limit("192.168.1.1")
        
        assert not result.allowed

    def test_check_rate_limit_disabled(self):
        config = RateLimitConfig(enabled=False)
        limiter = RateLimiter(config)
        
        for _ in range(100):
            result = limiter.check_rate_limit("192.168.1.1")
            assert result.allowed

    def test_whitelist(self):
        config = RateLimitConfig(
            requests_per_minute=1,
            whitelist_ips=["192.168.1.100"]
        )
        limiter = RateLimiter(config)
        
        for _ in range(10):
            result = limiter.check_rate_limit("192.168.1.100")
            assert result.allowed

    def test_blacklist(self):
        config = RateLimitConfig(
            requests_per_minute=100,
            blacklist_ips=["192.168.1.200"]
        )
        limiter = RateLimiter(config)
        
        result = limiter.check_rate_limit("192.168.1.200")
        assert not result.allowed

    def test_different_ips(self):
        config = RateLimitConfig(requests_per_minute=2)
        limiter = RateLimiter(config)
        
        limiter.check_rate_limit("192.168.1.1")
        limiter.check_rate_limit("192.168.1.1")
        
        result = limiter.check_rate_limit("192.168.1.2")
        assert result.allowed

    def test_user_rate_limit(self):
        config = RateLimitConfig(
            requests_per_minute=10,
            user_rate_multiplier=0.5
        )
        limiter = RateLimiter(config)
        
        for _ in range(5):
            limiter.check_rate_limit("192.168.1.1", user_id="user1")
        
        result = limiter.check_rate_limit("192.168.1.1", user_id="user1")
        assert not result.allowed

    def test_get_stats(self):
        limiter = RateLimiter()
        stats = limiter.get_stats()
        
        assert "enabled" in stats
        assert "strategy" in stats
        assert "requests_per_minute" in stats

    def test_reset(self):
        config = RateLimitConfig(requests_per_minute=1)
        limiter = RateLimiter(config)
        
        limiter.check_rate_limit("192.168.1.1")
        result = limiter.check_rate_limit("192.168.1.1")
        assert not result.allowed
        
        limiter.reset(ip="192.168.1.1")
        result = limiter.check_rate_limit("192.168.1.1")
        assert result.allowed

    def test_add_to_whitelist(self):
        config = RateLimitConfig(requests_per_minute=1)
        limiter = RateLimiter(config)
        
        limiter.add_to_whitelist("192.168.1.1")
        
        for _ in range(5):
            result = limiter.check_rate_limit("192.168.1.1")
            assert result.allowed

    def test_add_to_blacklist(self):
        config = RateLimitConfig(requests_per_minute=100)
        limiter = RateLimiter(config)
        
        limiter.add_to_blacklist("192.168.1.1")
        
        result = limiter.check_rate_limit("192.168.1.1")
        assert not result.allowed

    def test_sliding_window_strategy(self):
        config = RateLimitConfig(
            requests_per_minute=5,
            strategy=RateLimitStrategy.SLIDING_WINDOW
        )
        limiter = RateLimiter(config)
        
        for _ in range(5):
            result = limiter.check_rate_limit("192.168.1.1")
            assert result.allowed
        
        result = limiter.check_rate_limit("192.168.1.1")
        assert not result.allowed

    def test_fixed_window_strategy(self):
        config = RateLimitConfig(
            requests_per_minute=5,
            strategy=RateLimitStrategy.FIXED_WINDOW
        )
        limiter = RateLimiter(config)
        
        for _ in range(5):
            result = limiter.check_rate_limit("192.168.1.1")
            assert result.allowed
        
        result = limiter.check_rate_limit("192.168.1.1")
        assert not result.allowed


class TestAsyncRateLimiter:
    @pytest.mark.asyncio
    async def test_check_rate_limit(self):
        limiter = AsyncRateLimiter()
        
        result = await limiter.check_rate_limit("192.168.1.1")
        assert result.allowed

    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(self):
        config = RateLimitConfig(requests_per_minute=2)
        limiter = AsyncRateLimiter(config)
        
        await limiter.check_rate_limit("192.168.1.1")
        await limiter.check_rate_limit("192.168.1.1")
        result = await limiter.check_rate_limit("192.168.1.1")
        
        assert not result.allowed

    @pytest.mark.asyncio
    async def test_get_stats(self):
        limiter = AsyncRateLimiter()
        stats = limiter.get_stats()
        
        assert "enabled" in stats

    @pytest.mark.asyncio
    async def test_reset(self):
        config = RateLimitConfig(requests_per_minute=1)
        limiter = AsyncRateLimiter(config)
        
        await limiter.check_rate_limit("192.168.1.1")
        result = await limiter.check_rate_limit("192.168.1.1")
        assert not result.allowed
        
        await limiter.reset(ip="192.168.1.1")
        result = await limiter.check_rate_limit("192.168.1.1")
        assert result.allowed


class TestGlobalFunctions:
    def test_init_rate_limiter(self):
        limiter = init_rate_limiter()
        assert limiter is not None
        assert get_rate_limiter() is not None

    def test_get_rate_limiter_none(self):
        import rate_limiter
        rate_limiter._global_rate_limiter = None
        
        result = get_rate_limiter()
        assert result is None
        
        init_rate_limiter()


class TestConcurrency:
    def test_concurrent_requests(self):
        config = RateLimitConfig(requests_per_minute=100)
        limiter = RateLimiter(config)
        results = []
        
        def make_request():
            result = limiter.check_rate_limit("192.168.1.1")
            results.append(result.allowed)
        
        import threading
        threads = [threading.Thread(target=make_request) for _ in range(50)]
        
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        assert len(results) == 50
