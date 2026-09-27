"""
连续失败熔断机制

功能：
1. 三态熔断器：CLOSED(正常) → OPEN(熔断) → HALF_OPEN(半开/试探恢复)
2. 连续失败达到阈值自动触发熔断
3. 冷却期后进入半开状态，允许少量探测请求
4. 支持同步和异步函数调用
5. 熔断触发时生成诊断告警

状态转换图：
    CLOSED ──[连续失败>=阈值]──▶ OPEN
      ▲                              │
      │                         [冷却时间到期]
      │                              ▼
    ◄── HALF_OPEN ──[探测成功]──────┘
              │
              └──[探测失败]──▶ OPEN (重新计时)
"""

import asyncio
from datetime import datetime
from enum import Enum
from typing import Any, Callable

from logging_config import get_logger

logger = get_logger(__name__)


class CircuitState(Enum):
    """熔断器状态枚举"""
    CLOSED = "closed"          # 正常状态，允许所有请求通过
    OPEN = "open"              # 熔断状态，拒绝所有请求
    HALF_OPEN = "half_open"    # 半开状态，允许少量测试请求用于探测恢复


class CircuitOpenError(Exception):
    """
    熔断器开启时抛出的异常

    当熔断器处于OPEN状态且冷却期未过时，
    任何通过call()发起的请求都会抛出此异常。
    """

    def __init__(self, message: str, breaker_name: str = "", state: CircuitState = CircuitState.OPEN):
        super().__init__(message)
        self.message = message
        self.breaker_name = breaker_name
        self.state = state
        self.timestamp = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "error_type": "CircuitOpenError",
            "message": self.message,
            "breaker_name": self.breaker_name,
            "state": self.state.value,
            "timestamp": self.timestamp,
        }


class CircuitBreaker:
    """
    连续失败熔断机制

    核心设计：
    - CLOSED状态：正常执行请求，记录失败次数
    - OPEN状态：拒绝请求，等待冷却期结束
    - HALF_OPEN状态：允许1次探测请求，成功则恢复CLOSED，失败则回到OPEN

    使用示例：
        async def risky_operation():
            # 可能失败的操作
            ...

        breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=300, name="fda_api")

        try:
            result = await breaker.call(risky_operation)
        except CircuitOpenError as e:
            print(f"服务暂时不可用: {e}")
        except Exception as e:
            # 其他异常已被breaker内部处理（计数+1）
            raise
    """

    def __init__(
        self,
        failure_threshold: int = 2,
        recovery_timeout: int = 300,
        name: str = "default",
    ):
        """
        初始化熔断器

        Args:
            failure_threshold: 连续失败触发熔断的阈值（默认2次）
            recovery_timeout: 冷却时间，单位秒（默认300秒=5分钟）
            name: 熔断器标识名称（用于日志和诊断区分不同熔断器）
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.name = name

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: datetime | None = None
        self._success_count = 0
        self._total_calls = 0
        self._total_failures = 0
        self._total_successes = 0
        self._last_state_change: datetime | None = None
        self._diagnostic_callback: Callable | None = None

        logger.info(
            f"熔断器 [{self.name}] 初始化完成",
            extra={
                "breaker_name": self.name,
                "failure_threshold": failure_threshold,
                "recovery_timeout_seconds": recovery_timeout,
                "initial_state": self._state.value,
            }
        )

    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        通过熔断器包装调用函数

        根据当前状态决定是否允许请求：
        - CLOSED: 正常执行
        - OPEN: 检查冷却期，到期则转为HALF_OPEN，否则抛出CircuitOpenError
        - HALF_OPEN: 允许探测请求，根据结果决定恢复或重新熔断

        Args:
            func: 要调用的函数（支持同步和异步函数）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            函数的返回值

        Raises:
            CircuitOpenError: 熔断器处于OPEN状态且冷却期未过
            Exception: 被调用函数本身抛出的异常（已计入失败计数）
        """
        self._total_calls += 1

        if self._state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._state = CircuitState.HALF_OPEN
                self._success_count = 0
                logger.info(
                    f"熔断器 [{self.name}] 进入半开状态，尝试恢复",
                    extra={
                        "breaker_name": self.name,
                        "open_duration_seconds": (
                            (datetime.now() - self._last_failure_time).total_seconds()
                            if self._last_failure_time else 0
                        ),
                    }
                )
            else:
                remaining = self._remaining_cooldown()
                logger.warning(
                    f"熔断器 [{self.name}] 处于开启状态，拒绝请求",
                    extra={
                        "breaker_name": self.name,
                        "remaining_cooldown_seconds": remaining,
                        "failure_count": self._failure_count,
                    }
                )
                raise CircuitOpenError(
                    f"熔断器 [{self.name}] 处于开启状态，"
                    f"拒绝请求 (剩余冷却: {remaining:.0f}秒)",
                    breaker_name=self.name,
                    state=self._state,
                )

        try:
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)

            self._on_success()
            return result

        except CircuitOpenError:
            raise
        except Exception as e:
            self._on_failure(e)
            raise

    def _on_success(self):
        """请求成功回调"""
        self._total_successes += 1
        self._last_state_change = datetime.now()

        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= 1:
                old_state = self._state
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                self._success_count = 0
                logger.info(
                    f"熔断器 [{self.name}] 已恢复正常 (从{old_state.value}→closed)",
                    extra={"breaker_name": self.name, "recovery_method": "half_open_probe"}
                )
        else:
            self._failure_count = 0

    def _on_failure(self, error: Exception):
        """请求失败回调"""
        self._failure_count += 1
        self._total_failures += 1
        self._last_failure_time = datetime.now()
        self._last_state_change = datetime.now()

        if self._failure_count >= self.failure_threshold:
            old_state = self._state
            self._state = CircuitState.OPEN

            logger.error(
                f"熔断器 [{self.name}] 触发! "
                f"连续失败 {self._failure_count} 次, "
                f"最后错误: {type(error).__name__}: {str(error)[:200]}, "
                f"冷却时间: {self.recovery_timeout}秒",
                extra={
                    "breaker_name": self.name,
                    "failure_count": self._failure_count,
                    "threshold": self.failure_threshold,
                    "error_type": type(error).__name__,
                    "error_message": str(error)[:200],
                    "previous_state": old_state.value,
                }
            )

            if old_state != CircuitState.OPEN:
                self._generate_diagnostic_alert(error)

    def _should_attempt_reset(self) -> bool:
        """检查是否应该尝试重置（冷却期是否已过）"""
        if self._last_failure_time is None:
            return True
        elapsed = (datetime.now() - self._last_failure_time).total_seconds()
        return elapsed >= self.recovery_timeout

    def _remaining_cooldown(self) -> float:
        """计算剩余冷却时间（秒）"""
        if self._last_failure_time is None:
            return 0.0
        elapsed = (datetime.now() - self._last_failure_time).total_seconds()
        remaining = self.recovery_timeout - elapsed
        return max(0.0, remaining)

    def _generate_diagnostic_alert(self, error: Exception):
        """生成诊断告警信息"""
        alert = {
            "alert_type": "circuit_breaker_tripped",
            "breaker_name": self.name,
            "timestamp": datetime.now().isoformat(),
            "state": self._state.value,
            "failure_count": self._failure_count,
            "failure_threshold": self.failure_threshold,
            "error": {
                "type": type(error).__name__,
                "message": str(error)[:500],
            },
            "recovery_timeout_seconds": self.recovery_timeout,
            "estimated_recovery_time": (
                (self._last_failure_time.__add__(__import__('datetime').timedelta(seconds=self.recovery_timeout)).isoformat())
                if self._last_failure_time else None
            ),
            "statistics": {
                "total_calls": self._total_calls,
                "total_successes": self._total_successes,
                "total_failures": self._total_failures,
                "success_rate": (
                    round(self._total_successes / max(self._total_calls, 1) * 100, 2)
                    if self._total_calls > 0 else 0
                ),
            },
        }

        logger.warning(
            f"熔断器诊断告警已生成: [{self.name}]",
            extra={"diagnostic_alert": alert}
        )

        if self._diagnostic_callback:
            try:
                self._diagnostic_callback(alert)
            except Exception as cb_err:
                logger.error(f"诊断回调执行失败: {cb_err}")

    def set_diagnostic_callback(self, callback: Callable):
        """
        设置诊断告警回调函数

        当熔断器被触发时会调用此回调，传入告警信息字典。

        Args:
            callback: 接收单个dict参数的可调用对象
        """
        self._diagnostic_callback = callback

    def reset(self):
        """手动重置熔断器到初始状态"""
        old_state = self._state
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = None
        self._success_count = 0
        self._last_state_change = datetime.now()

        logger.info(
            f"熔断器 [{self.name}] 已手动重置 ({old_state.value} → closed)",
            extra={"breaker_name": self.name, "previous_state": old_state.value}
        )

    @property
    def state(self) -> CircuitState:
        """当前熔断器状态"""
        if self._state == CircuitState.OPEN and self._should_attempt_reset():
            self._state = CircuitState.HALF_OPEN
            self._success_count = 0
        return self._state

    @property
    def stats(self) -> dict:
        """
        获取熔断器完整统计信息

        Returns:
            包含状态、计数、成功率等统计数据的字典
        """
        return {
            "name": self.name,
            "current_state": self.state.value,
            "failure_count": self._failure_count,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout_seconds": self.recovery_timeout,
            "remaining_cooldown_seconds": round(self._remaining_cooldown(), 1),
            "total_calls": self._total_calls,
            "total_successes": self._total_successes,
            "total_failures": self._total_failures,
            "success_rate_percent": round(
                self._total_successes / max(self._total_calls, 1) * 100, 2
            ) if self._total_calls > 0 else 0,
            "last_failure_time": (
                self._last_failure_time.isoformat() if self._last_failure_time else None
            ),
            "last_state_change": (
                self._last_state_change.isoformat() if self._last_state_change else None
            ),
            "is_available": self.state != CircuitState.OPEN,
        }
