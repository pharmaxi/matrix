"""
PharmaIntel 健康检查模块
提供详细的健康检查功能，包括依赖服务检查、数据源连接状态监控和 LLM API 可用性监控

特性：
- 健康检查结果模型
- 依赖服务检查接口
- 数据源连接检查
- LLM API 可用性检查
- 缓存结果（避免频繁检查）
"""

import asyncio
import time
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from functools import lru_cache

import config
from logging_config import get_logger

logger = get_logger(__name__)


class HealthStatus(str, Enum):
    """健康状态枚举"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"
    NOT_CONFIGURED = "not_configured"


@dataclass
class HealthCheckResult:
    """单个健康检查结果"""
    name: str
    status: HealthStatus
    message: str
    response_time_ms: Optional[float] = None
    details: Dict[str, Any] = field(default_factory=dict)
    last_check: str = field(default_factory=lambda: datetime.now().isoformat())
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "response_time_ms": self.response_time_ms,
            "details": self.details,
            "last_check": self.last_check,
            "error": self.error,
        }


@dataclass
class SystemHealthReport:
    """系统健康报告"""
    status: HealthStatus
    version: str
    uptime_seconds: float
    checks: List[HealthCheckResult]
    summary: Dict[str, int]
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "version": self.version,
            "uptime_seconds": round(self.uptime_seconds, 2),
            "checks": [c.to_dict() for c in self.checks],
            "summary": self.summary,
            "timestamp": self.timestamp,
        }


_start_time = time.time()


def get_uptime() -> float:
    """获取服务运行时间（秒）"""
    return time.time() - _start_time


class HealthChecker:
    """健康检查器"""

    def __init__(
        self,
        timeout: float = 10.0,
        cache_ttl: int = 60,
    ):
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, tuple] = {}
        self._checkers: Dict[str, Callable] = {}

    def register_checker(self, name: str, checker: Callable):
        """注册健康检查器"""
        self._checkers[name] = checker

    def _get_cached(self, key: str) -> Optional[HealthCheckResult]:
        """获取缓存结果"""
        if key in self._cache:
            result, timestamp = self._cache[key]
            if time.time() - timestamp < self.cache_ttl:
                return result
        return None

    def _set_cache(self, key: str, result: HealthCheckResult):
        """设置缓存结果"""
        self._cache[key] = (result, time.time())

    async def check_database(self) -> HealthCheckResult:
        """检查数据库连接"""
        cache_key = "database"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        try:
            from db import get_database
            db = get_database()
            stats = db.get_stats()
            elapsed = (time.time() - start_time) * 1000

            result = HealthCheckResult(
                name="Database (SQLite)",
                status=HealthStatus.HEALTHY,
                message=f"数据库连接正常，共 {stats.get('total_queries', 0)} 条查询记录",
                response_time_ms=elapsed,
                details={
                    "type": "SQLite",
                    "total_queries": stats.get("total_queries", 0),
                    "total_products": stats.get("total_products", 0),
                    "unique_drugs": stats.get("unique_drugs", 0),
                    "db_size_mb": stats.get("db_size_mb", 0),
                    "active_connections": stats.get("active_connections", 0),
                }
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name="Database (SQLite)",
                status=HealthStatus.UNHEALTHY,
                message="数据库连接失败",
                response_time_ms=elapsed,
                error=str(e),
            )

        self._set_cache(cache_key, result)
        return result

    async def check_cache(self) -> HealthCheckResult:
        """检查缓存服务"""
        cache_key = "cache"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        try:
            from cache_manager import get_cache_manager, get_cache_stats
            cache_manager = get_cache_manager()
            stats = get_cache_stats()
            elapsed = (time.time() - start_time) * 1000

            if cache_manager is None:
                result = HealthCheckResult(
                    name="Cache",
                    status=HealthStatus.NOT_CONFIGURED,
                    message="缓存未启用",
                    response_time_ms=elapsed,
                    details={"enabled": False},
                )
            else:
                memory_stats = stats.get("memory", {})
                result = HealthCheckResult(
                    name="Cache",
                    status=HealthStatus.HEALTHY,
                    message=f"缓存运行正常，命中率 {memory_stats.get('hit_rate', 0):.2%}",
                    response_time_ms=elapsed,
                    details={
                        "enabled": stats.get("enabled", False),
                        "type": config.CACHE_TYPE,
                        "memory_size": memory_stats.get("size", 0),
                        "max_size": memory_stats.get("max_size", 0),
                        "hit_rate": memory_stats.get("hit_rate", 0),
                        "hits": memory_stats.get("hits", 0),
                        "misses": memory_stats.get("misses", 0),
                    },
                )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name="Cache",
                status=HealthStatus.UNHEALTHY,
                message="缓存检查失败",
                response_time_ms=elapsed,
                error=str(e),
            )

        self._set_cache(cache_key, result)
        return result

    async def check_external_api(
        self,
        name: str,
        url: str,
        timeout: float = 10.0,
        expected_status: int = 200,
    ) -> HealthCheckResult:
        """检查外部 API 连接"""
        cache_key = f"api:{name}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        try:
            import httpx
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(url)
                elapsed = (time.time() - start_time) * 1000

                if response.status_code == expected_status:
                    result = HealthCheckResult(
                        name=name,
                        status=HealthStatus.HEALTHY,
                        message="连接正常",
                        response_time_ms=elapsed,
                        details={
                            "url": url,
                            "status_code": response.status_code,
                        },
                    )
                else:
                    result = HealthCheckResult(
                        name=name,
                        status=HealthStatus.DEGRADED,
                        message=f"返回状态码 {response.status_code}",
                        response_time_ms=elapsed,
                        details={
                            "url": url,
                            "status_code": response.status_code,
                        },
                    )
        except asyncio.TimeoutError:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message="连接超时",
                response_time_ms=elapsed,
                error="Timeout",
                details={"url": url, "timeout": timeout},
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            error_str = str(e)
            is_timeout = "timeout" in error_str.lower() or "timed out" in error_str.lower()
            result = HealthCheckResult(
                name=name,
                status=HealthStatus.UNHEALTHY if is_timeout else HealthStatus.DEGRADED,
                message="连接超时" if is_timeout else "连接失败",
                response_time_ms=elapsed,
                error=error_str,
                details={"url": url},
            )

        self._set_cache(cache_key, result)
        return result

    async def check_fda_api(self) -> HealthCheckResult:
        """检查 FDA API 连接"""
        return await self.check_external_api(
            name="FDA API",
            url="https://api.fda.gov/drug/label.json?limit=1",
            timeout=self.timeout,
        )

    async def check_ema_website(self) -> HealthCheckResult:
        """检查 EMA 网站连接"""
        return await self.check_external_api(
            name="EMA Website",
            url="https://www.ema.europa.eu/en/medicines",
            timeout=self.timeout,
        )

    async def check_pubmed_api(self) -> HealthCheckResult:
        """检查 PubMed API 连接"""
        return await self.check_external_api(
            name="PubMed API",
            url="https://pubmed.ncbi.nlm.nih.gov/",
            timeout=self.timeout,
        )

    async def check_llm_api(self) -> HealthCheckResult:
        """检查 LLM API 可用性"""
        cache_key = "llm_api"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        llm_provider = getattr(config, 'LLM_PROVIDER', None)
        
        provider_key_map = {
            "minimax": ("MINIMAX_API_KEY", "https://api.minimax.chat/v1"),
            "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
            "anthropic": ("ANTHROPIC_API_KEY", "https://api.anthropic.com/v1"),
            "deepseek": ("OPENAI_API_KEY_THIRD", getattr(config, 'OPENAI_BASE_URL', 'https://api.deepseek.com/v1')),
            "siliconflow": ("OPENAI_API_KEY_THIRD", getattr(config, 'OPENAI_BASE_URL', 'https://api.siliconflow.cn/v1')),
        }

        if not llm_provider:
            result = HealthCheckResult(
                name="LLM API",
                status=HealthStatus.NOT_CONFIGURED,
                message="未配置 LLM 提供商",
                details={"provider": None},
            )
            self._set_cache(cache_key, result)
            return result

        key_name, base_url = provider_key_map.get(llm_provider, (None, None))
        api_key = getattr(config, key_name, None) if key_name else None

        if not api_key:
            result = HealthCheckResult(
                name="LLM API",
                status=HealthStatus.NOT_CONFIGURED,
                message=f"{llm_provider} API Key 未配置",
                details={
                    "provider": llm_provider,
                    "api_key_configured": False,
                },
            )
            self._set_cache(cache_key, result)
            return result

        try:
            import httpx
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                if llm_provider == "minimax":
                    check_url = f"{base_url}/chat/completions"
                    headers = {"Authorization": f"Bearer {api_key}"}
                    response = await client.get(base_url, headers=headers)
                else:
                    check_url = f"{base_url}/models"
                    headers = {"Authorization": f"Bearer {api_key}"}
                    response = await client.get(check_url, headers=headers)

                elapsed = (time.time() - start_time) * 1000

                if response.status_code in (200, 401, 403):
                    result = HealthCheckResult(
                        name=f"LLM API ({llm_provider})",
                        status=HealthStatus.HEALTHY,
                        message="API Key 已配置，服务可达",
                        response_time_ms=elapsed,
                        details={
                            "provider": llm_provider,
                            "base_url": base_url,
                            "api_key_configured": True,
                            "status_code": response.status_code,
                        },
                    )
                else:
                    result = HealthCheckResult(
                        name=f"LLM API ({llm_provider})",
                        status=HealthStatus.DEGRADED,
                        message=f"API 返回状态码 {response.status_code}",
                        response_time_ms=elapsed,
                        details={
                            "provider": llm_provider,
                            "base_url": base_url,
                            "status_code": response.status_code,
                        },
                    )
        except asyncio.TimeoutError:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name=f"LLM API ({llm_provider})",
                status=HealthStatus.UNHEALTHY,
                message="API 连接超时",
                response_time_ms=elapsed,
                error="Timeout",
                details={"provider": llm_provider, "base_url": base_url},
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name=f"LLM API ({llm_provider})",
                status=HealthStatus.DEGRADED,
                message="API Key 已配置，但无法验证连接",
                response_time_ms=elapsed,
                error=str(e),
                details={
                    "provider": llm_provider,
                    "api_key_configured": True,
                },
            )

        self._set_cache(cache_key, result)
        return result

    async def check_redis(self) -> HealthCheckResult:
        """检查 Redis 连接（如果配置）"""
        cache_key = "redis"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        redis_url = getattr(config, 'REDIS_URL', None)

        if not redis_url:
            result = HealthCheckResult(
                name="Redis",
                status=HealthStatus.NOT_CONFIGURED,
                message="Redis 未配置",
                details={"configured": False},
            )
            self._set_cache(cache_key, result)
            return result

        try:
            import redis.asyncio as aioredis
            client = await aioredis.from_url(redis_url)
            try:
                await client.ping()
                elapsed = (time.time() - start_time) * 1000

                result = HealthCheckResult(
                    name="Redis",
                    status=HealthStatus.HEALTHY,
                    message="Redis 连接正常",
                    response_time_ms=elapsed,
                    details={
                        "configured": True,
                        "url": redis_url.split('@')[-1] if '@' in redis_url else redis_url,
                    },
                )
            finally:
                await client.close()
        except ImportError:
            result = HealthCheckResult(
                name="Redis",
                status=HealthStatus.NOT_CONFIGURED,
                message="Redis 库未安装",
                error="redis package not installed",
                details={"configured": True, "url": redis_url},
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name="Redis",
                status=HealthStatus.UNHEALTHY,
                message="Redis 连接失败",
                response_time_ms=elapsed,
                error=str(e),
                details={"configured": True},
            )

        self._set_cache(cache_key, result)
        return result

    async def check_disk_space(self) -> HealthCheckResult:
        """检查磁盘空间"""
        cache_key = "disk_space"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        try:
            import shutil
            from pathlib import Path
            
            base_dir = Path(__file__).parent
            total, used, free = shutil.disk_usage(base_dir)
            elapsed = (time.time() - start_time) * 1000

            free_gb = free / (1024 ** 3)
            used_percent = (used / total) * 100

            if free_gb < 1:
                status = HealthStatus.UNHEALTHY
                message = f"磁盘空间不足，仅剩 {free_gb:.2f} GB"
            elif free_gb < 5:
                status = HealthStatus.DEGRADED
                message = f"磁盘空间较低，剩余 {free_gb:.2f} GB"
            else:
                status = HealthStatus.HEALTHY
                message = f"磁盘空间充足，剩余 {free_gb:.2f} GB"

            result = HealthCheckResult(
                name="Disk Space",
                status=status,
                message=message,
                response_time_ms=elapsed,
                details={
                    "total_gb": round(total / (1024 ** 3), 2),
                    "used_gb": round(used / (1024 ** 3), 2),
                    "free_gb": round(free_gb, 2),
                    "used_percent": round(used_percent, 2),
                },
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name="Disk Space",
                status=HealthStatus.UNKNOWN,
                message="无法检查磁盘空间",
                response_time_ms=elapsed,
                error=str(e),
            )

        self._set_cache(cache_key, result)
        return result

    async def check_memory(self) -> HealthCheckResult:
        """检查内存使用"""
        cache_key = "memory"
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        start_time = time.time()
        try:
            import psutil
            memory = psutil.virtual_memory()
            elapsed = (time.time() - start_time) * 1000

            available_gb = memory.available / (1024 ** 3)
            used_percent = memory.percent

            if used_percent > 90:
                status = HealthStatus.UNHEALTHY
                message = f"内存使用过高 ({used_percent}%)"
            elif used_percent > 80:
                status = HealthStatus.DEGRADED
                message = f"内存使用较高 ({used_percent}%)"
            else:
                status = HealthStatus.HEALTHY
                message = f"内存使用正常 ({used_percent}%)"

            result = HealthCheckResult(
                name="Memory",
                status=status,
                message=message,
                response_time_ms=elapsed,
                details={
                    "total_gb": round(memory.total / (1024 ** 3), 2),
                    "available_gb": round(available_gb, 2),
                    "used_percent": round(used_percent, 2),
                },
            )
        except ImportError:
            result = HealthCheckResult(
                name="Memory",
                status=HealthStatus.UNKNOWN,
                message="psutil 未安装，无法检查内存",
                error="psutil not installed",
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            result = HealthCheckResult(
                name="Memory",
                status=HealthStatus.UNKNOWN,
                message="无法检查内存使用",
                response_time_ms=elapsed,
                error=str(e),
            )

        self._set_cache(cache_key, result)
        return result

    async def run_all_checks(
        self,
        include_external: bool = True,
        include_system: bool = True,
    ) -> List[HealthCheckResult]:
        """运行所有健康检查"""
        checks = []

        checks.append(await self.check_database())
        checks.append(await self.check_cache())

        if include_external:
            checks.append(await self.check_fda_api())
            checks.append(await self.check_ema_website())
            checks.append(await self.check_pubmed_api())

        checks.append(await self.check_llm_api())
        checks.append(await self.check_redis())

        if include_system:
            checks.append(await self.check_disk_space())
            checks.append(await self.check_memory())

        for name, checker in self._checkers.items():
            try:
                result = await checker()
                checks.append(result)
            except Exception as e:
                checks.append(HealthCheckResult(
                    name=name,
                    status=HealthStatus.UNHEALTHY,
                    message="自定义检查失败",
                    error=str(e),
                ))

        return checks

    def calculate_overall_status(self, checks: List[HealthCheckResult]) -> HealthStatus:
        """计算整体健康状态"""
        if not checks:
            return HealthStatus.UNKNOWN

        statuses = [c.status for c in checks]
        
        if any(s == HealthStatus.UNHEALTHY for s in statuses):
            critical_services = ["Database (SQLite)", "Cache"]
            for check in checks:
                if check.name in critical_services and check.status == HealthStatus.UNHEALTHY:
                    return HealthStatus.UNHEALTHY
            return HealthStatus.DEGRADED

        if any(s == HealthStatus.DEGRADED for s in statuses):
            return HealthStatus.DEGRADED

        if all(s in (HealthStatus.HEALTHY, HealthStatus.NOT_CONFIGURED) for s in statuses):
            healthy_count = sum(1 for s in statuses if s == HealthStatus.HEALTHY)
            if healthy_count > 0:
                return HealthStatus.HEALTHY

        return HealthStatus.UNKNOWN

    def get_summary(self, checks: List[HealthCheckResult]) -> Dict[str, int]:
        """获取检查结果摘要"""
        summary = {
            "total": len(checks),
            "healthy": 0,
            "degraded": 0,
            "unhealthy": 0,
            "unknown": 0,
            "not_configured": 0,
        }

        for check in checks:
            if check.status == HealthStatus.HEALTHY:
                summary["healthy"] += 1
            elif check.status == HealthStatus.DEGRADED:
                summary["degraded"] += 1
            elif check.status == HealthStatus.UNHEALTHY:
                summary["unhealthy"] += 1
            elif check.status == HealthStatus.NOT_CONFIGURED:
                summary["not_configured"] += 1
            else:
                summary["unknown"] += 1

        return summary

    async def get_health_report(
        self,
        include_external: bool = True,
        include_system: bool = True,
        version: str = None,
    ) -> SystemHealthReport:
        """获取完整健康报告"""
        if version is None:
            try:
                from config import cfg
                version = getattr(cfg, 'VERSION', '0.2.0')
            except Exception:
                version = '0.2.0'
        checks = await self.run_all_checks(include_external, include_system)
        overall_status = self.calculate_overall_status(checks)
        summary = self.get_summary(checks)

        return SystemHealthReport(
            status=overall_status,
            version=version,
            uptime_seconds=get_uptime(),
            checks=checks,
            summary=summary,
        )

    async def is_ready(self) -> bool:
        """检查服务是否就绪"""
        checks = [
            await self.check_database(),
            await self.check_cache(),
        ]

        return all(c.status in (HealthStatus.HEALTHY, HealthStatus.NOT_CONFIGURED) for c in checks)

    async def is_live(self) -> bool:
        """检查服务是否存活"""
        return True


_health_checker: Optional[HealthChecker] = None
_health_checker_lock = threading.Lock()


def get_health_checker() -> HealthChecker:
    global _health_checker
    if _health_checker is None:
        with _health_checker_lock:
            if _health_checker is None:
                _health_checker = HealthChecker(
                    timeout=getattr(config, 'HEALTH_CHECK_TIMEOUT', 10.0),
                    cache_ttl=getattr(config, 'HEALTH_CHECK_CACHE_TTL', 60),
                )
    return _health_checker


async def quick_health_check() -> Dict[str, Any]:
    """快速健康检查（用于 /health 端点）"""
    return {
        "status": "ok",
        "version": "2.8.0",
        "uptime": round(get_uptime(), 2),
    }


async def detailed_health_check(
    include_external: bool = True,
    include_system: bool = True,
) -> Dict[str, Any]:
    """详细健康检查"""
    checker = get_health_checker()
    report = await checker.get_health_report(
        include_external=include_external,
        include_system=include_system,
    )
    return report.to_dict()


async def readiness_check() -> Dict[str, Any]:
    """就绪探针检查"""
    checker = get_health_checker()
    is_ready = await checker.is_ready()
    
    return {
        "ready": is_ready,
        "checks": {
            "database": (await checker.check_database()).status.value,
            "cache": (await checker.check_cache()).status.value,
        },
    }


async def liveness_check() -> Dict[str, Any]:
    """存活探针检查"""
    checker = get_health_checker()
    is_live = await checker.is_live()
    
    return {
        "alive": is_live,
        "uptime": round(get_uptime(), 2),
    }
