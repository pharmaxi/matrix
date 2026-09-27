"""
rate_limiter.py - API 请求限流模块

实现令牌桶限流算法，支持基于 IP 和用户的限流策略。

特性：
- 令牌桶算法实现
- 支持基于 IP 地址限流
- 支持基于用户 ID 限流
- 可配置的限流策略
- 限流响应头（X-RateLimit-*）
- 异步安全
"""

import time
import asyncio
import logging
from typing import Optional, Dict, Callable, Any
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
from threading import Lock

logger = logging.getLogger(__name__)


class RateLimitStrategy(Enum):
    TOKEN_BUCKET = "token_bucket"
    SLIDING_WINDOW = "sliding_window"
    FIXED_WINDOW = "fixed_window"


@dataclass
class RateLimitConfig:
    requests_per_minute: int = 60
    requests_per_hour: int = 1000
    burst_size: int = 0
    strategy: RateLimitStrategy = RateLimitStrategy.TOKEN_BUCKET
    enabled: bool = True
    whitelist_ips: list = field(default_factory=list)
    blacklist_ips: list = field(default_factory=list)
    user_rate_multiplier: float = 1.0

    @property
    def effective_burst_size(self) -> int:
        return self.burst_size if self.burst_size > 0 else self.requests_per_minute


@dataclass
class TokenBucket:
    tokens: float
    last_update: float
    capacity: float
    refill_rate: float

    def consume(self, tokens: float = 1.0) -> bool:
        now = time.time()
        elapsed = now - self.last_update
        self.tokens = min(
            self.capacity,
            self.tokens + elapsed * self.refill_rate
        )
        self.last_update = now

        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    def get_wait_time(self, tokens: float = 1.0) -> float:
        if self.tokens >= tokens:
            return 0.0
        needed = tokens - self.tokens
        return needed / self.refill_rate


@dataclass
class SlidingWindow:
    timestamps: list = field(default_factory=list)
    window_size: float = 60.0
    max_requests: int = 60

    def is_allowed(self) -> bool:
        now = time.time()
        cutoff = now - self.window_size
        self.timestamps = [ts for ts in self.timestamps if ts > cutoff]

        if len(self.timestamps) < self.max_requests:
            self.timestamps.append(now)
            return True
        return False

    def get_wait_time(self) -> float:
        if not self.timestamps:
            return 0.0
        oldest = min(self.timestamps)
        return max(0, oldest + self.window_size - time.time())


@dataclass
class FixedWindow:
    count: int = 0
    window_start: float = 0.0
    window_size: float = 60.0
    max_requests: int = 60

    def is_allowed(self) -> bool:
        now = time.time()
        if now - self.window_start >= self.window_size:
            self.count = 0
            self.window_start = now

        if self.count < self.max_requests:
            self.count += 1
            return True
        return False

    def get_wait_time(self) -> float:
        elapsed = time.time() - self.window_start
        return max(0, self.window_size - elapsed)


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_time: float
    retry_after: Optional[int] = None

    def to_headers(self) -> Dict[str, str]:
        headers = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(self.remaining),
            "X-RateLimit-Reset": str(int(self.reset_time)),
        }
        if self.retry_after:
            headers["Retry-After"] = str(self.retry_after)
        return headers


class RateLimiter:
    def __init__(self, config: Optional[RateLimitConfig] = None):
        self.config = config or RateLimitConfig()
        self._ip_buckets: Dict[str, Any] = {}
        self._user_buckets: Dict[str, Any] = {}
        self._lock = Lock()
        self._cleanup_interval = 300
        self._last_cleanup = time.time()

    def _get_bucket(self, key: str, buckets: Dict, capacity: float, refill_rate: float) -> Any:
        if key not in buckets:
            if self.config.strategy == RateLimitStrategy.TOKEN_BUCKET:
                buckets[key] = TokenBucket(
                    tokens=capacity,
                    last_update=time.time(),
                    capacity=capacity,
                    refill_rate=refill_rate
                )
            elif self.config.strategy == RateLimitStrategy.SLIDING_WINDOW:
                buckets[key] = SlidingWindow(
                    window_size=60.0,
                    max_requests=int(capacity)
                )
            else:
                buckets[key] = FixedWindow(
                    window_size=60.0,
                    max_requests=int(capacity)
                )
        return buckets[key]

    def _cleanup_if_needed(self):
        now = time.time()
        if now - self._last_cleanup > self._cleanup_interval:
            self._last_cleanup = now
            cutoff = now - 3600

            keys_to_remove = []
            for key, bucket in self._ip_buckets.items():
                if hasattr(bucket, 'last_update') and bucket.last_update < cutoff:
                    keys_to_remove.append(key)
                elif hasattr(bucket, 'timestamps') and not bucket.timestamps:
                    keys_to_remove.append(key)
            for key in keys_to_remove:
                del self._ip_buckets[key]

            keys_to_remove = []
            for key, bucket in self._user_buckets.items():
                if hasattr(bucket, 'last_update') and bucket.last_update < cutoff:
                    keys_to_remove.append(key)
                elif hasattr(bucket, 'timestamps') and not bucket.timestamps:
                    keys_to_remove.append(key)
            for key in keys_to_remove:
                del self._user_buckets[key]

    def check_rate_limit(
        self,
        ip: str,
        user_id: Optional[str] = None,
        tokens: float = 1.0
    ) -> RateLimitResult:
        if not self.config.enabled:
            return RateLimitResult(
                allowed=True,
                limit=self.config.requests_per_minute,
                remaining=self.config.requests_per_minute,
                reset_time=time.time() + 60
            )

        if ip in self.config.whitelist_ips:
            return RateLimitResult(
                allowed=True,
                limit=self.config.requests_per_minute,
                remaining=self.config.requests_per_minute,
                reset_time=time.time() + 60
            )

        if ip in self.config.blacklist_ips:
            return RateLimitResult(
                allowed=False,
                limit=0,
                remaining=0,
                reset_time=time.time() + 3600,
                retry_after=3600
            )

        with self._lock:
            self._cleanup_if_needed()

            capacity = float(self.config.effective_burst_size)
            refill_rate = float(self.config.requests_per_minute) / 60.0

            ip_bucket = self._get_bucket(ip, self._ip_buckets, capacity, refill_rate)

            if self.config.strategy == RateLimitStrategy.TOKEN_BUCKET:
                allowed = ip_bucket.consume(tokens)
                remaining = int(ip_bucket.tokens)
                wait_time = ip_bucket.get_wait_time(tokens) if not allowed else 0
            elif self.config.strategy == RateLimitStrategy.SLIDING_WINDOW:
                allowed = ip_bucket.is_allowed()
                remaining = ip_bucket.max_requests - len(ip_bucket.timestamps)
                wait_time = ip_bucket.get_wait_time() if not allowed else 0
            else:
                allowed = ip_bucket.is_allowed()
                remaining = ip_bucket.max_requests - ip_bucket.count
                wait_time = ip_bucket.get_wait_time() if not allowed else 0

            if user_id:
                user_capacity = capacity * self.config.user_rate_multiplier
                user_refill_rate = user_refill_rate = float(self.config.requests_per_minute) * self.config.user_rate_multiplier / 60.0
                user_bucket = self._get_bucket(
                    user_id, self._user_buckets, user_capacity, user_refill_rate
                )

                if self.config.strategy == RateLimitStrategy.TOKEN_BUCKET:
                    user_allowed = user_bucket.consume(tokens)
                    if not user_allowed:
                        allowed = False
                        remaining = min(remaining, int(user_bucket.tokens))
                        wait_time = max(wait_time, user_bucket.get_wait_time(tokens))
                elif self.config.strategy == RateLimitStrategy.SLIDING_WINDOW:
                    user_allowed = user_bucket.is_allowed()
                    if not user_allowed:
                        allowed = False
                        remaining = min(remaining, user_bucket.max_requests - len(user_bucket.timestamps))
                        wait_time = max(wait_time, user_bucket.get_wait_time())

            reset_time = time.time() + 60

            return RateLimitResult(
                allowed=allowed,
                limit=self.config.requests_per_minute,
                remaining=max(0, remaining),
                reset_time=reset_time,
                retry_after=int(wait_time) + 1 if not allowed else None
            )

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": self.config.enabled,
                "strategy": self.config.strategy.value,
                "requests_per_minute": self.config.requests_per_minute,
                "burst_size": self.config.burst_size,
                "active_ip_buckets": len(self._ip_buckets),
                "active_user_buckets": len(self._user_buckets),
                "whitelist_count": len(self.config.whitelist_ips),
                "blacklist_count": len(self.config.blacklist_ips),
            }

    def reset(self, ip: Optional[str] = None, user_id: Optional[str] = None):
        with self._lock:
            if ip and ip in self._ip_buckets:
                del self._ip_buckets[ip]
            if user_id and user_id in self._user_buckets:
                del self._user_buckets[user_id]

    def add_to_whitelist(self, ip: str):
        with self._lock:
            if ip not in self.config.whitelist_ips:
                self.config.whitelist_ips.append(ip)

    def add_to_blacklist(self, ip: str):
        with self._lock:
            if ip not in self.config.blacklist_ips:
                self.config.blacklist_ips.append(ip)
            if ip in self._ip_buckets:
                del self._ip_buckets[ip]

    def remove_from_whitelist(self, ip: str):
        with self._lock:
            if ip in self.config.whitelist_ips:
                self.config.whitelist_ips.remove(ip)

    def remove_from_blacklist(self, ip: str):
        with self._lock:
            if ip in self.config.blacklist_ips:
                self.config.blacklist_ips.remove(ip)


class AsyncRateLimiter:
    def __init__(self, config: Optional[RateLimitConfig] = None):
        self._sync_limiter = RateLimiter(config)
        self._async_lock = asyncio.Lock()

    async def check_rate_limit(
        self,
        ip: str,
        user_id: Optional[str] = None,
        tokens: float = 1.0
    ) -> RateLimitResult:
        async with self._async_lock:
            return self._sync_limiter.check_rate_limit(ip, user_id, tokens)

    def get_stats(self) -> Dict[str, Any]:
        return self._sync_limiter.get_stats()

    async def reset(self, ip: Optional[str] = None, user_id: Optional[str] = None):
        async with self._async_lock:
            self._sync_limiter.reset(ip, user_id)

    def add_to_whitelist(self, ip: str):
        self._sync_limiter.add_to_whitelist(ip)

    def add_to_blacklist(self, ip: str):
        self._sync_limiter.add_to_blacklist(ip)


_global_rate_limiter: Optional[AsyncRateLimiter] = None


def init_rate_limiter(config: Optional[RateLimitConfig] = None) -> AsyncRateLimiter:
    global _global_rate_limiter
    _global_rate_limiter = AsyncRateLimiter(config)
    return _global_rate_limiter


def get_rate_limiter() -> Optional[AsyncRateLimiter]:
    return _global_rate_limiter


def create_rate_limit_middleware(
    rate_limiter: AsyncRateLimiter,
    get_user_id: Optional[Callable] = None,
    exempt_paths: Optional[list] = None
):
    from starlette.responses import JSONResponse

    exempt_paths = exempt_paths or ["/health", "/docs", "/redoc", "/openapi.json"]

    async def rate_limit_middleware(request, call_next):
        if request.url.path in exempt_paths:
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        user_id = None
        if get_user_id:
            user_id = await get_user_id(request)

        result = await rate_limiter.check_rate_limit(ip, user_id)

        if not result.allowed:
            logger.warning(
                f"Rate limit exceeded",
                extra={"ip": ip, "user_id": user_id, "path": request.url.path}
            )
            response = JSONResponse(
                status_code=429,
                content={
                    "detail": "Too many requests",
                    "code": "RATE_LIMIT_EXCEEDED",
                    "retry_after": result.retry_after
                }
            )
            for key, value in result.to_headers().items():
                response.headers[key] = value
            return response

        response = await call_next(request)

        for key, value in result.to_headers().items():
            response.headers[key] = value

        return response

    return rate_limit_middleware
