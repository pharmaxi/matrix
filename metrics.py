"""
metrics.py - PharmaIntel Prometheus 监控指标模块

提供系统监控指标，包括：
- 请求计数器
- 响应时间直方图
- 活跃请求计数
- 缓存命中率
- 数据库连接池状态
- 数据源查询状态
"""

import time
from typing import Optional
from contextlib import contextmanager
from dataclasses import dataclass

try:
    from prometheus_client import (
        Counter,
        Histogram,
        Gauge,
        Info,
        CollectorRegistry,
        generate_latest,
        CONTENT_TYPE_LATEST,
        REGISTRY,
    )
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    Counter = None
    Histogram = None
    Gauge = None
    Info = None
    CollectorRegistry = None
    REGISTRY = None


@dataclass
class MetricsConfig:
    enabled: bool = True
    prefix: str = "pharmaintel"
    enable_default_metrics: bool = True


metrics_config = MetricsConfig()


class MetricsRegistry:
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if MetricsRegistry._initialized:
            return
        MetricsRegistry._initialized = True

        if not PROMETHEUS_AVAILABLE:
            self._metrics = {}
            return

        prefix = metrics_config.prefix

        self.http_requests_total = Counter(
            f"{prefix}_http_requests_total",
            "Total HTTP requests",
            ["method", "endpoint", "status_code"],
        )

        self.http_request_duration_seconds = Histogram(
            f"{prefix}_http_request_duration_seconds",
            "HTTP request duration in seconds",
            ["method", "endpoint"],
            buckets=[0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0, 30.0, 60.0],
        )

        self.active_requests = Gauge(
            f"{prefix}_active_requests",
            "Number of active HTTP requests",
            ["endpoint"],
        )

        self.cache_requests_total = Counter(
            f"{prefix}_cache_requests_total",
            "Total cache requests",
            ["result"],
        )

        self.cache_size_bytes = Gauge(
            f"{prefix}_cache_size_bytes",
            "Current cache size in bytes",
        )

        self.cache_entries = Gauge(
            f"{prefix}_cache_entries",
            "Number of cache entries",
        )

        self.datasource_queries_total = Counter(
            f"{prefix}_datasource_queries_total",
            "Total data source queries",
            ["source", "status"],
        )

        self.datasource_query_duration_seconds = Histogram(
            f"{prefix}_datasource_query_duration_seconds",
            "Data source query duration in seconds",
            ["source"],
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 15.0, 30.0, 45.0, 60.0],
        )

        self.datasource_active_queries = Gauge(
            f"{prefix}_datasource_active_queries",
            "Number of active data source queries",
            ["source"],
        )

        self.tasks_total = Counter(
            f"{prefix}_tasks_total",
            "Total tasks created",
            ["status"],
        )

        self.tasks_active = Gauge(
            f"{prefix}_tasks_active",
            "Number of active tasks",
            ["status"],
        )

        self.llm_requests_total = Counter(
            f"{prefix}_llm_requests_total",
            "Total LLM API requests",
            ["provider", "status"],
        )

        self.llm_request_duration_seconds = Histogram(
            f"{prefix}_llm_request_duration_seconds",
            "LLM request duration in seconds",
            ["provider"],
            buckets=[1.0, 5.0, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0],
        )

        self.llm_tokens_total = Counter(
            f"{prefix}_llm_tokens_total",
            "Total LLM tokens used",
            ["provider", "type"],
        )

        self.db_connections_active = Gauge(
            f"{prefix}_db_connections_active",
            "Number of active database connections",
        )

        self.db_connections_pool_size = Gauge(
            f"{prefix}_db_connections_pool_size",
            "Size of database connection pool",
        )

        self.db_query_duration_seconds = Histogram(
            f"{prefix}_db_query_duration_seconds",
            "Database query duration in seconds",
            ["operation"],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
        )

        self.reports_generated_total = Counter(
            f"{prefix}_reports_generated_total",
            "Total reports generated",
            ["format", "status"],
        )

        self.reports_generation_duration_seconds = Histogram(
            f"{prefix}_reports_generation_duration_seconds",
            "Report generation duration in seconds",
            ["format"],
            buckets=[0.5, 1.0, 2.5, 5.0, 10.0, 15.0, 30.0, 60.0],
        )

        self.app_info = Info(
            f"{prefix}_app",
            "Application information",
        )
        self.app_info.info({
            "version": getattr(__import__('config', fromlist=['cfg']).cfg, 'VERSION', '0.2.0') if hasattr(__import__('config', fromlist=['cfg']), 'cfg') else '0.2.0',
            "service": "pharmaintel-api",
        })

        self._metrics = {
            "http_requests_total": self.http_requests_total,
            "http_request_duration_seconds": self.http_request_duration_seconds,
            "active_requests": self.active_requests,
            "cache_requests_total": self.cache_requests_total,
            "cache_size_bytes": self.cache_size_bytes,
            "cache_entries": self.cache_entries,
            "datasource_queries_total": self.datasource_queries_total,
            "datasource_query_duration_seconds": self.datasource_query_duration_seconds,
            "datasource_active_queries": self.datasource_active_queries,
            "tasks_total": self.tasks_total,
            "tasks_active": self.tasks_active,
            "llm_requests_total": self.llm_requests_total,
            "llm_request_duration_seconds": self.llm_request_duration_seconds,
            "llm_tokens_total": self.llm_tokens_total,
            "db_connections_active": self.db_connections_active,
            "db_connections_pool_size": self.db_connections_pool_size,
            "db_query_duration_seconds": self.db_query_duration_seconds,
            "reports_generated_total": self.reports_generated_total,
            "reports_generation_duration_seconds": self.reports_generation_duration_seconds,
        }

    def get_metric(self, name: str):
        return self._metrics.get(name)

    def get_all_metrics(self) -> dict:
        return self._metrics.copy()


metrics_registry = MetricsRegistry()


def init_metrics(enabled: bool = True, prefix: str = "pharmaintel"):
    metrics_config.enabled = enabled and PROMETHEUS_AVAILABLE
    metrics_config.prefix = prefix


def is_metrics_enabled() -> bool:
    return metrics_config.enabled and PROMETHEUS_AVAILABLE


def get_metrics_response():
    if not PROMETHEUS_AVAILABLE:
        return b"# Prometheus client not available\n", "text/plain; charset=utf-8"
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


class HTTPMetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if not is_metrics_enabled():
            await self.app(scope, receive, send)
            return

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        path = scope["path"]

        if path == "/metrics":
            await self.app(scope, receive, send)
            return

        endpoint = self._normalize_path(path)

        metrics_registry.active_requests.labels(endpoint=endpoint).inc()

        start_time = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - start_time

            metrics_registry.active_requests.labels(endpoint=endpoint).dec()
            metrics_registry.http_requests_total.labels(
                method=method,
                endpoint=endpoint,
                status_code=str(status_code),
            ).inc()
            metrics_registry.http_request_duration_seconds.labels(
                method=method,
                endpoint=endpoint,
            ).observe(duration)

    def _normalize_path(self, path: str) -> str:
        parts = path.rstrip("/").split("/")
        normalized = []
        for part in parts:
            if part and self._is_dynamic_segment(part):
                normalized.append("<id>")
            else:
                normalized.append(part)
        return "/".join(normalized) or "/"

    def _is_dynamic_segment(self, segment: str) -> bool:
        if segment.isdigit():
            return True
        if len(segment) == 8 and segment.isalnum():
            return True
        return False


@contextmanager
def track_datasource_query(source: str):
    if not is_metrics_enabled():
        yield
        return

    metrics_registry.datasource_active_queries.labels(source=source).inc()
    start_time = time.perf_counter()
    status = "success"

    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start_time
        metrics_registry.datasource_active_queries.labels(source=source).dec()
        metrics_registry.datasource_queries_total.labels(
            source=source,
            status=status,
        ).inc()
        metrics_registry.datasource_query_duration_seconds.labels(
            source=source,
        ).observe(duration)


@contextmanager
def track_llm_request(provider: str):
    if not is_metrics_enabled():
        yield
        return

    start_time = time.perf_counter()
    status = "success"

    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start_time
        metrics_registry.llm_requests_total.labels(
            provider=provider,
            status=status,
        ).inc()
        metrics_registry.llm_request_duration_seconds.labels(
            provider=provider,
        ).observe(duration)


@contextmanager
def track_db_query(operation: str):
    if not is_metrics_enabled():
        yield
        return

    start_time = time.perf_counter()

    try:
        yield
    finally:
        duration = time.perf_counter() - start_time
        metrics_registry.db_query_duration_seconds.labels(
            operation=operation,
        ).observe(duration)


@contextmanager
def track_report_generation(format_type: str):
    if not is_metrics_enabled():
        yield
        return

    start_time = time.perf_counter()
    status = "success"

    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        duration = time.perf_counter() - start_time
        metrics_registry.reports_generated_total.labels(
            format=format_type,
            status=status,
        ).inc()
        metrics_registry.reports_generation_duration_seconds.labels(
            format=format_type,
        ).observe(duration)


def record_cache_hit():
    if is_metrics_enabled():
        metrics_registry.cache_requests_total.labels(result="hit").inc()


def record_cache_miss():
    if is_metrics_enabled():
        metrics_registry.cache_requests_total.labels(result="miss").inc()


def update_cache_metrics(size_bytes: int, entries: int):
    if is_metrics_enabled():
        metrics_registry.cache_size_bytes.set(size_bytes)
        metrics_registry.cache_entries.set(entries)


def update_db_pool_metrics(active: int, pool_size: int):
    if is_metrics_enabled():
        metrics_registry.db_connections_active.set(active)
        metrics_registry.db_connections_pool_size.set(pool_size)


def record_task_created():
    if is_metrics_enabled():
        metrics_registry.tasks_total.labels(status="created").inc()


def record_task_completed(status: str = "completed"):
    if is_metrics_enabled():
        metrics_registry.tasks_total.labels(status=status).inc()


def update_active_tasks(count: int, status: str = "running"):
    if is_metrics_enabled():
        metrics_registry.tasks_active.labels(status=status).set(count)


def record_llm_tokens(provider: str, prompt_tokens: int, completion_tokens: int):
    if is_metrics_enabled():
        metrics_registry.llm_tokens_total.labels(provider=provider, type="prompt").inc(prompt_tokens)
        metrics_registry.llm_tokens_total.labels(provider=provider, type="completion").inc(completion_tokens)


def get_metrics_summary() -> dict:
    if not PROMETHEUS_AVAILABLE:
        return {"enabled": False, "reason": "prometheus_client not installed"}

    return {
        "enabled": is_metrics_enabled(),
        "prefix": metrics_config.prefix,
        "available_metrics": list(metrics_registry.get_all_metrics().keys()),
    }
