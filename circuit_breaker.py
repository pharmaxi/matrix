"""
circuit_breaker.py - 熔断器模块

实现熔断器模式，防止级联故障，保护系统稳定性。

特性：
- 熔断器状态机（关闭/打开/半开）
- 失败计数和恢复机制
- 熔断器装饰器（同步/异步）
- 熔断状态监控
- 可配置的失败阈值和恢复时间
"""

import time
import asyncio
import logging
import functools
from typing import Optional, Dict, Any, Callable, List
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from datetime import datetime

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerConfig:
    failure_threshold: int = 5
    success_threshold: int = 3
    timeout: float = 60.0
    half_open_max_calls: int = 3
    enabled: bool = True
    excluded_exceptions: List[type] = field(default_factory=list)


@dataclass
class CircuitStats:
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0
    last_failure_time: Optional[float] = None
    last_success_time: Optional[float] = None
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    state_changes: List[Dict[str, Any]] = field(default_factory=list)


class CircuitBreakerError(Exception):
    pass


class CircuitOpenError(CircuitBreakerError):
    def __init__(self, circuit_name: str, retry_after: float):
        self.circuit_name = circuit_name
        self.retry_after = retry_after
        super().__init__(
            f"Circuit '{circuit_name}' is open. Retry after {retry_after:.1f} seconds."
        )


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None
    ):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._state = CircuitState.CLOSED
        self._stats = CircuitStats()
        self._lock = Lock()
        self._last_state_change_time = time.time()
        self._half_open_calls = 0

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._state

    @property
    def stats(self) -> CircuitStats:
        with self._lock:
            return CircuitStats(
                total_calls=self._stats.total_calls,
                successful_calls=self._stats.successful_calls,
                failed_calls=self._stats.failed_calls,
                rejected_calls=self._stats.rejected_calls,
                last_failure_time=self._stats.last_failure_time,
                last_success_time=self._stats.last_success_time,
                consecutive_failures=self._stats.consecutive_failures,
                consecutive_successes=self._stats.consecutive_successes,
                state_changes=list(self._stats.state_changes)
            )

    def _record_state_change(self, from_state: CircuitState, to_state: CircuitState):
        self._stats.state_changes.append({
            "from": from_state.value,
            "to": to_state.value,
            "time": datetime.now().isoformat(),
            "timestamp": time.time()
        })
        if len(self._stats.state_changes) > 100:
            self._stats.state_changes = self._stats.state_changes[-100:]

    def _transition_to(self, new_state: CircuitState):
        if self._state != new_state:
            old_state = self._state
            self._state = new_state
            self._last_state_change_time = time.time()
            self._record_state_change(old_state, new_state)
            logger.info(
                f"Circuit '{self.name}' state changed",
                extra={
                    "circuit": self.name,
                    "from_state": old_state.value,
                    "to_state": new_state.value
                }
            )

    def _should_allow_request(self) -> bool:
        if not self.config.enabled:
            return True

        if self._state == CircuitState.CLOSED:
            return True

        if self._state == CircuitState.OPEN:
            elapsed = time.time() - self._last_state_change_time
            if elapsed >= self.config.timeout:
                self._transition_to(CircuitState.HALF_OPEN)
                self._half_open_calls = 0
                return True
            return False

        if self._state == CircuitState.HALF_OPEN:
            if self._half_open_calls < self.config.half_open_max_calls:
                self._half_open_calls += 1
                return True
            return False

        return False

    def _record_success(self):
        with self._lock:
            self._stats.total_calls += 1
            self._stats.successful_calls += 1
            self._stats.last_success_time = time.time()
            self._stats.consecutive_successes += 1
            self._stats.consecutive_failures = 0

            if self._state == CircuitState.HALF_OPEN:
                if self._stats.consecutive_successes >= self.config.success_threshold:
                    self._transition_to(CircuitState.CLOSED)
                    self._half_open_calls = 0
                    self._stats.consecutive_successes = 0

    def _record_failure(self, exception: Exception):
        with self._lock:
            if not self.config.enabled:
                return

            for exc_type in self.config.excluded_exceptions:
                if isinstance(exception, exc_type):
                    return

            self._stats.total_calls += 1
            self._stats.failed_calls += 1
            self._stats.last_failure_time = time.time()
            self._stats.consecutive_failures += 1
            self._stats.consecutive_successes = 0

            if self._state == CircuitState.CLOSED:
                if self._stats.consecutive_failures >= self.config.failure_threshold:
                    self._transition_to(CircuitState.OPEN)

            elif self._state == CircuitState.HALF_OPEN:
                self._transition_to(CircuitState.OPEN)
                self._stats.consecutive_failures = 0

    def _record_rejection(self):
        with self._lock:
            self._stats.rejected_calls += 1

    def can_execute(self) -> bool:
        with self._lock:
            return self._should_allow_request()

    def _compute_retry_after(self) -> float:
        if self._state == CircuitState.OPEN:
            elapsed = time.time() - self._last_state_change_time
            return max(0, self.config.timeout - elapsed)
        return 0

    def get_retry_after(self) -> float:
        with self._lock:
            return self._compute_retry_after()

    def call(self, func: Callable, *args, **kwargs) -> Any:
        if not self.can_execute():
            self._record_rejection()
            raise CircuitOpenError(self.name, self.get_retry_after())

        try:
            result = func(*args, **kwargs)
            self._record_success()
            return result
        except Exception as e:
            self._record_failure(e)
            raise

    async def call_async(self, func: Callable, *args, **kwargs) -> Any:
        if not self.can_execute():
            self._record_rejection()
            raise CircuitOpenError(self.name, self.get_retry_after())

        try:
            result = await func(*args, **kwargs)
            self._record_success()
            return result
        except Exception as e:
            self._record_failure(e)
            raise

    def reset(self):
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self._stats = CircuitStats()
            self._half_open_calls = 0

    def force_open(self):
        with self._lock:
            self._transition_to(CircuitState.OPEN)

    def force_close(self):
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self._stats.consecutive_failures = 0

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            current_state = self._state.value
            retry_after = self._compute_retry_after() if self._state == CircuitState.OPEN else None

            stats_data = {
                "total_calls": self._stats.total_calls,
                "successful_calls": self._stats.successful_calls,
                "failed_calls": self._stats.failed_calls,
                "rejected_calls": self._stats.rejected_calls,
                "consecutive_failures": self._stats.consecutive_failures,
                "consecutive_successes": self._stats.consecutive_successes,
                "last_failure_time": self._stats.last_failure_time,
                "last_success_time": self._stats.last_success_time,
            }

        return {
            "name": self.name,
            "state": current_state,
            "enabled": self.config.enabled,
            "failure_threshold": self.config.failure_threshold,
            "success_threshold": self.config.success_threshold,
            "timeout": self.config.timeout,
            "stats": stats_data,
            "retry_after": retry_after,
        }


def circuit_breaker(
    name: str,
    config: Optional[CircuitBreakerConfig] = None,
    fallback: Optional[Callable] = None
):
    cb = CircuitBreaker(name, config)

    def decorator(func):
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            try:
                return cb.call(func, *args, **kwargs)
            except CircuitOpenError as e:
                if fallback:
                    return fallback(*args, **kwargs)
                raise

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                return await cb.call_async(func, *args, **kwargs)
            except CircuitOpenError as e:
                if fallback:
                    if asyncio.iscoroutinefunction(fallback):
                        return await fallback(*args, **kwargs)
                    return fallback(*args, **kwargs)
                raise

        if asyncio.iscoroutinefunction(func):
            async_wrapper.circuit_breaker = cb
            return async_wrapper
        else:
            sync_wrapper.circuit_breaker = cb
            return sync_wrapper

    return decorator


class CircuitBreakerRegistry:
    _instance = None
    _lock = Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._circuit_breakers: Dict[str, CircuitBreaker] = {}
        return cls._instance

    def register(self, circuit_breaker: CircuitBreaker):
        with self._lock:
            self._circuit_breakers[circuit_breaker.name] = circuit_breaker

    def get(self, name: str) -> Optional[CircuitBreaker]:
        with self._lock:
            return self._circuit_breakers.get(name)

    def get_or_create(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None
    ) -> CircuitBreaker:
        with self._lock:
            if name not in self._circuit_breakers:
                self._circuit_breakers[name] = CircuitBreaker(name, config)
            return self._circuit_breakers[name]

    def get_all_status(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {
                name: cb.get_status()
                for name, cb in self._circuit_breakers.items()
            }

    def reset_all(self):
        with self._lock:
            for cb in self._circuit_breakers.values():
                cb.reset()

    def get_all_stats(self) -> Dict[str, Any]:
        with self._lock:
            total_calls = 0
            total_success = 0
            total_failures = 0
            total_rejected = 0
            open_circuits = []
            half_open_circuits = []

            for name, cb in self._circuit_breakers.items():
                stats = cb.stats
                total_calls += stats.total_calls
                total_success += stats.successful_calls
                total_failures += stats.failed_calls
                total_rejected += stats.rejected_calls

                if cb.state == CircuitState.OPEN:
                    open_circuits.append(name)
                elif cb.state == CircuitState.HALF_OPEN:
                    half_open_circuits.append(name)

            return {
                "total_circuits": len(self._circuit_breakers),
                "total_calls": total_calls,
                "total_success": total_success,
                "total_failures": total_failures,
                "total_rejected": total_rejected,
                "open_circuits": open_circuits,
                "half_open_circuits": half_open_circuits,
                "success_rate": (total_success / total_calls * 100) if total_calls > 0 else 0,
            }


def get_circuit_breaker_registry() -> CircuitBreakerRegistry:
    return CircuitBreakerRegistry()


def protect_external_call(
    service_name: str,
    failure_threshold: int = 5,
    timeout: float = 60.0,
    fallback: Optional[Callable] = None
):
    config = CircuitBreakerConfig(
        failure_threshold=failure_threshold,
        timeout=timeout
    )
    registry = get_circuit_breaker_registry()
    cb = registry.get_or_create(service_name, config)

    def decorator(func):
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            try:
                return cb.call(func, *args, **kwargs)
            except CircuitOpenError as e:
                if fallback:
                    return fallback(*args, **kwargs)
                raise

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                return await cb.call_async(func, *args, **kwargs)
            except CircuitOpenError as e:
                if fallback:
                    if asyncio.iscoroutinefunction(fallback):
                        return await fallback(*args, **kwargs)
                    return fallback(*args, **kwargs)
                raise

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator
