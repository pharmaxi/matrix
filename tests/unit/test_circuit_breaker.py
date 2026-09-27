"""
Unit tests for circuit_breaker.py

Test coverage:
- CircuitState enum
- CircuitBreakerConfig dataclass
- CircuitStats dataclass
- CircuitBreakerError exceptions
- CircuitBreaker class
- circuit_breaker decorator
- CircuitBreakerRegistry
- Global functions
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch

from circuit_breaker import (
    CircuitState,
    CircuitBreakerConfig,
    CircuitStats,
    CircuitBreakerError,
    CircuitOpenError,
    CircuitBreaker,
    circuit_breaker,
    CircuitBreakerRegistry,
    get_circuit_breaker_registry,
    protect_external_call,
)


class TestCircuitState:
    def test_enum_values(self):
        assert CircuitState.CLOSED.value == "closed"
        assert CircuitState.OPEN.value == "open"
        assert CircuitState.HALF_OPEN.value == "half_open"


class TestCircuitBreakerConfig:
    def test_default_values(self):
        config = CircuitBreakerConfig()
        assert config.failure_threshold == 5
        assert config.success_threshold == 3
        assert config.timeout == 60.0
        assert config.half_open_max_calls == 3
        assert config.enabled is True

    def test_custom_values(self):
        config = CircuitBreakerConfig(
            failure_threshold=10,
            success_threshold=5,
            timeout=30.0,
            enabled=False
        )
        assert config.failure_threshold == 10
        assert config.success_threshold == 5
        assert config.timeout == 30.0
        assert config.enabled is False


class TestCircuitStats:
    def test_default_values(self):
        stats = CircuitStats()
        assert stats.total_calls == 0
        assert stats.successful_calls == 0
        assert stats.failed_calls == 0
        assert stats.rejected_calls == 0
        assert stats.consecutive_failures == 0
        assert stats.consecutive_successes == 0


class TestCircuitBreakerError:
    def test_base_error(self):
        error = CircuitBreakerError("Test error")
        assert str(error) == "Test error"

    def test_circuit_open_error(self):
        error = CircuitOpenError("test_circuit", 30.0)
        assert error.circuit_name == "test_circuit"
        assert error.retry_after == 30.0
        assert "test_circuit" in str(error)
        assert "30.0" in str(error)


class TestCircuitBreaker:
    def test_init(self):
        cb = CircuitBreaker("test")
        assert cb.name == "test"
        assert cb.state == CircuitState.CLOSED

    def test_initial_state_closed(self):
        cb = CircuitBreaker("test")
        assert cb.state == CircuitState.CLOSED

    def test_call_success(self):
        cb = CircuitBreaker("test")
        
        def success_func():
            return "success"
        
        result = cb.call(success_func)
        assert result == "success"
        assert cb.stats.successful_calls == 1

    def test_call_failure(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2))
        
        def failing_func():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            cb.call(failing_func)
        
        assert cb.stats.failed_calls == 1
        assert cb.stats.consecutive_failures == 1

    def test_open_after_threshold(self):
        config = CircuitBreakerConfig(failure_threshold=3)
        cb = CircuitBreaker("test", config)
        
        def failing_func():
            raise ValueError("Test error")
        
        for _ in range(3):
            with pytest.raises(ValueError):
                cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN

    def test_reject_when_open(self):
        config = CircuitBreakerConfig(failure_threshold=1, timeout=10.0)
        cb = CircuitBreaker("test", config)
        
        def failing_func():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
        
        with pytest.raises(CircuitOpenError):
            cb.call(lambda: "success")

    def test_transition_to_half_open(self):
        config = CircuitBreakerConfig(failure_threshold=1, timeout=0.1)
        cb = CircuitBreaker("test", config)
        
        def failing_func():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            cb.call(failing_func)
        
        assert cb.state == CircuitState.OPEN
        
        time.sleep(0.15)
        
        assert cb.can_execute()
        assert cb.state == CircuitState.HALF_OPEN

    def test_close_after_success_threshold(self):
        config = CircuitBreakerConfig(
            failure_threshold=1,
            success_threshold=2,
            timeout=0.1
        )
        cb = CircuitBreaker("test", config)
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        time.sleep(0.15)
        
        cb.call(lambda: "success")
        assert cb.state == CircuitState.HALF_OPEN
        
        cb.call(lambda: "success")
        assert cb.state == CircuitState.CLOSED

    def test_open_on_failure_in_half_open(self):
        config = CircuitBreakerConfig(
            failure_threshold=1,
            timeout=0.1
        )
        cb = CircuitBreaker("test", config)
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        time.sleep(0.15)
        
        cb.can_execute()
        assert cb.state == CircuitState.HALF_OPEN
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        assert cb.state == CircuitState.OPEN

    def test_reset(self):
        config = CircuitBreakerConfig(failure_threshold=1)
        cb = CircuitBreaker("test", config)
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        assert cb.state == CircuitState.OPEN
        
        cb.reset()
        
        assert cb.state == CircuitState.CLOSED
        assert cb.stats.total_calls == 0

    def test_force_open(self):
        cb = CircuitBreaker("test")
        cb.force_open()
        
        assert cb.state == CircuitState.OPEN

    def test_force_close(self):
        config = CircuitBreakerConfig(failure_threshold=1)
        cb = CircuitBreaker("test", config)
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        cb.force_close()
        
        assert cb.state == CircuitState.CLOSED

    def test_get_status(self):
        cb = CircuitBreaker("test")
        status = cb.get_status()
        
        assert status["name"] == "test"
        assert status["state"] == "closed"
        assert "stats" in status

    def test_disabled(self):
        config = CircuitBreakerConfig(enabled=False, failure_threshold=1)
        cb = CircuitBreaker("test", config)
        
        for _ in range(10):
            with pytest.raises(ValueError):
                cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        assert cb.state == CircuitState.CLOSED

    def test_excluded_exceptions(self):
        config = CircuitBreakerConfig(
            failure_threshold=1,
            excluded_exceptions=[ValueError]
        )
        cb = CircuitBreaker("test", config)
        
        for _ in range(5):
            with pytest.raises(ValueError):
                cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        assert cb.state == CircuitState.CLOSED

    def test_get_retry_after(self):
        config = CircuitBreakerConfig(failure_threshold=1, timeout=30.0)
        cb = CircuitBreaker("test", config)
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        retry_after = cb.get_retry_after()
        assert 0 < retry_after <= 30

    @pytest.mark.asyncio
    async def test_call_async_success(self):
        cb = CircuitBreaker("test")
        
        async def async_success():
            return "success"
        
        result = await cb.call_async(async_success)
        assert result == "success"

    @pytest.mark.asyncio
    async def test_call_async_failure(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=1))
        
        async def async_failure():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            await cb.call_async(async_failure)
        
        assert cb.stats.failed_calls == 1


class TestCircuitBreakerDecorator:
    def test_decorator_sync(self):
        @circuit_breaker("test_decorator")
        def sync_func():
            return "success"
        
        result = sync_func()
        assert result == "success"

    def test_decorator_with_failure(self):
        call_count = 0
        
        @circuit_breaker("test_fail", CircuitBreakerConfig(failure_threshold=2))
        def failing_func():
            nonlocal call_count
            call_count += 1
            raise ValueError("Test error")
        
        for _ in range(2):
            with pytest.raises(ValueError):
                failing_func()
        
        with pytest.raises(CircuitOpenError):
            failing_func()

    def test_decorator_with_fallback(self):
        def fallback_func():
            return "fallback"
        
        @circuit_breaker(
            "test_fallback",
            CircuitBreakerConfig(failure_threshold=1),
            fallback=fallback_func
        )
        def failing_func():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            failing_func()
        
        result = failing_func()
        assert result == "fallback"

    @pytest.mark.asyncio
    async def test_decorator_async(self):
        @circuit_breaker("test_async")
        async def async_func():
            return "async_success"
        
        result = await async_func()
        assert result == "async_success"

    @pytest.mark.asyncio
    async def test_decorator_async_with_fallback(self):
        async def async_fallback():
            return "async_fallback"
        
        @circuit_breaker(
            "test_async_fallback",
            CircuitBreakerConfig(failure_threshold=1),
            fallback=async_fallback
        )
        async def async_failing():
            raise ValueError("Test error")
        
        with pytest.raises(ValueError):
            await async_failing()
        
        result = await async_failing()
        assert result == "async_fallback"


class TestCircuitBreakerRegistry:
    def test_singleton(self):
        registry1 = CircuitBreakerRegistry()
        registry2 = CircuitBreakerRegistry()
        
        assert registry1 is registry2

    def test_register_and_get(self):
        registry = CircuitBreakerRegistry()
        cb = CircuitBreaker("test_registry")
        
        registry.register(cb)
        
        result = registry.get("test_registry")
        assert result is cb

    def test_get_or_create(self):
        registry = CircuitBreakerRegistry()
        
        cb1 = registry.get_or_create("new_circuit")
        cb2 = registry.get_or_create("new_circuit")
        
        assert cb1 is cb2

    def test_get_all_status(self):
        registry = CircuitBreakerRegistry()
        registry.get_or_create("circuit1")
        registry.get_or_create("circuit2")
        
        status = registry.get_all_status()
        
        assert "circuit1" in status
        assert "circuit2" in status

    def test_reset_all(self):
        registry = CircuitBreakerRegistry()
        cb = registry.get_or_create("reset_test", CircuitBreakerConfig(failure_threshold=1))
        
        with pytest.raises(ValueError):
            cb.call(lambda: (_ for _ in ()).throw(ValueError("Test error")))
        
        assert cb.state == CircuitState.OPEN
        
        registry.reset_all()
        
        assert cb.state == CircuitState.CLOSED

    def test_get_all_stats(self):
        registry = CircuitBreakerRegistry()
        cb = registry.get_or_create("stats_test")
        
        cb.call(lambda: "success")
        
        stats = registry.get_all_stats()
        
        assert stats["total_circuits"] >= 1
        assert stats["total_calls"] >= 1


class TestProtectExternalCall:
    def test_protect_sync(self):
        @protect_external_call("test_service")
        def external_call():
            return "success"
        
        result = external_call()
        assert result == "success"

    def test_protect_with_failure(self):
        @protect_external_call(
            "test_service_fail",
            failure_threshold=1,
            timeout=10.0
        )
        def failing_external():
            raise ValueError("Connection failed")
        
        with pytest.raises(ValueError):
            failing_external()
        
        with pytest.raises(CircuitOpenError):
            failing_external()

    @pytest.mark.asyncio
    async def test_protect_async(self):
        @protect_external_call("test_async_service")
        async def async_external():
            return "async_success"
        
        result = await async_external()
        assert result == "async_success"


class TestGetCircuitBreakerRegistry:
    def test_returns_singleton(self):
        registry1 = get_circuit_breaker_registry()
        registry2 = get_circuit_breaker_registry()
        
        assert registry1 is registry2
