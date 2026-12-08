# -*- coding: utf-8 -*-
"""
性能采集装饰器

提供:
  - @measure_time: 记录函数执行时间并写入performance_metrics
  - @measure_memory: 记录内存占用峰值
"""
import time
import functools
import tracemalloc
from typing import Any, Callable, Optional, TypeVar

from tests.integration.comprehensive_e2e.logger_setup import get_framework_logger

logger = get_framework_logger()

F = TypeVar("F", bound=Callable)


def measure_time(metric_key: Optional[str] = None, instance_attr: str = "performance_metrics"):
    """
    记录被装饰函数的执行时间

    Args:
        metric_key: 性能指标键名，默认使用函数名
        instance_attr: 目标对象上存储指标的属性名（默认 performance_metrics）

    Usage:
        class MyTest(BaseE2ETestCase):
            @measure_time("api_query_duration")
            async def query_api(self): ...
    """

    def decorator(func: F) -> F:
        key = metric_key or f"{func.__qualname__}_duration_ms"

        @functools.wraps(func)
        async def async_wrapper(self, *args, **kwargs):
            t0 = time.perf_counter()
            try:
                result = await func(self, *args, **kwargs)
            finally:
                elapsed_ms = (time.perf_counter() - t0) * 1000
                metrics = getattr(self, instance_attr, None)
                if isinstance(metrics, dict):
                    metrics[key] = round(elapsed_ms, 2)
                    logger.debug("[measure_time] %s = %.2fms", key, elapsed_ms)
                else:
                    logger.warning("[measure_time] 对象缺少属性 '%s'，无法记录指标", instance_attr)
            return result

        @functools.wraps(func)
        def sync_wrapper(self, *args, **kwargs):
            t0 = time.perf_counter()
            try:
                result = func(self, *args, **kwargs)
            finally:
                elapsed_ms = (time.perf_counter() - t0) * 1000
                metrics = getattr(self, instance_attr, None)
                if isinstance(metrics, dict):
                    metrics[key] = round(elapsed_ms, 2)
                    logger.debug("[measure_time] %s = %.2fms", key, elapsed_ms)
                else:
                    logger.warning("[measure_time] 对象缺少属性 '%s'，无法记录指标", instance_attr)
            return result

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def measure_memory(metric_key_peak: Optional[str] = None, metric_key_current: Optional[str] = None,
                   instance_attr: str = "performance_metrics"):
    """
    记录被装饰函数执行期间的内存占用峰值和当前值

    Args:
        metric_key_peak: 内存峰值键名
        metric_key_current: 当前内存键名
        instance_attr: 目标对象上存储指标的属性名

    Usage:
        class MyTest(BaseE2ETestCase):
            @measure_memory("peak_memory_mb", "current_memory_mb")
            def process_large_data(self, data): ...
    """

    def decorator(func: F) -> F:
        peak_key = metric_key_peak or f"{func.__qualname__}_peak_mem_mb"
        curr_key = metric_key_current or f"{func.__qualname__}_current_mem_mb"

        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            tracemalloc.start()
            try:
                result = func(self, *args, **kwargs)
            finally:
                current, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                metrics = getattr(self, instance_attr, None)
                if isinstance(metrics, dict):
                    metrics[peak_key] = round(peak / (1024 * 1024), 2)
                    metrics[curr_key] = round(current / (1024 * 1024), 2)
                    logger.debug("[measure_memory] peak=%.2fMB current=%.2fMB (%s)",
                                 peak / (1024 * 1024), current / (1024 * 1024), peak_key)
            return result

        return wrapper

    return decorator
