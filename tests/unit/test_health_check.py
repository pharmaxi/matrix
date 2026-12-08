"""
Unit tests for health_check.py

Test coverage:
- HealthStatus enum
- HealthCheckResult dataclass
- SystemHealthReport dataclass
- HealthChecker class
- Global functions
"""

import pytest
import asyncio
import time
from unittest.mock import MagicMock, patch, AsyncMock
from datetime import datetime

from health_check import (
    HealthStatus,
    HealthCheckResult,
    SystemHealthReport,
    get_uptime,
    HealthChecker,
    get_health_checker,
    quick_health_check,
    detailed_health_check,
    readiness_check,
    liveness_check,
)


class TestHealthStatus:
    def test_enum_values(self):
        assert HealthStatus.HEALTHY.value == "healthy"
        assert HealthStatus.DEGRADED.value == "degraded"
        assert HealthStatus.UNHEALTHY.value == "unhealthy"
        assert HealthStatus.UNKNOWN.value == "unknown"
        assert HealthStatus.NOT_CONFIGURED.value == "not_configured"


class TestHealthCheckResult:
    def test_default_values(self):
        result = HealthCheckResult(
            name="test",
            status=HealthStatus.HEALTHY,
            message="OK"
        )
        assert result.name == "test"
        assert result.status == HealthStatus.HEALTHY
        assert result.response_time_ms is None

    def test_to_dict(self):
        result = HealthCheckResult(
            name="Database",
            status=HealthStatus.HEALTHY,
            message="Connected",
            response_time_ms=10.5,
            details={"connections": 5}
        )
        data = result.to_dict()
        
        assert data["name"] == "Database"
        assert data["status"] == "healthy"
        assert data["message"] == "Connected"
        assert data["response_time_ms"] == 10.5
        assert data["details"]["connections"] == 5


class TestSystemHealthReport:
    def test_creation(self):
        checks = [
            HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            HealthCheckResult("cache", HealthStatus.HEALTHY, "OK"),
        ]
        report = SystemHealthReport(
            status=HealthStatus.HEALTHY,
            version="1.0.0",
            uptime_seconds=100.0,
            checks=checks,
            summary={"healthy": 2, "unhealthy": 0}
        )
        
        assert report.status == HealthStatus.HEALTHY
        assert report.version == "1.0.0"
        assert len(report.checks) == 2

    def test_to_dict(self):
        report = SystemHealthReport(
            status=HealthStatus.HEALTHY,
            version="1.0.0",
            uptime_seconds=100.0,
            checks=[],
            summary={"healthy": 0}
        )
        data = report.to_dict()
        
        assert data["status"] == "healthy"
        assert data["version"] == "1.0.0"
        assert "timestamp" in data


class TestGetUptime:
    def test_uptime_positive(self):
        uptime = get_uptime()
        assert uptime > 0

    def test_uptime_increases(self):
        uptime1 = get_uptime()
        time.sleep(0.1)
        uptime2 = get_uptime()
        assert uptime2 > uptime1


class TestHealthChecker:
    def test_init(self):
        checker = HealthChecker()
        assert checker.timeout == 10.0
        assert checker.cache_ttl == 60

    def test_init_custom(self):
        checker = HealthChecker(timeout=5.0, cache_ttl=30)
        assert checker.timeout == 5.0
        assert checker.cache_ttl == 30

    def test_register_checker(self):
        checker = HealthChecker()
        
        async def custom_check():
            return HealthCheckResult("custom", HealthStatus.HEALTHY, "OK")
        
        checker.register_checker("custom", custom_check)
        assert "custom" in checker._checkers

    @pytest.mark.asyncio
    async def test_check_database_success(self):
        checker = HealthChecker()
        
        with patch("db.get_database") as mock_db:
            mock_db_instance = MagicMock()
            mock_db_instance.get_stats.return_value = {
                "total_queries": 10,
                "total_products": 5,
                "unique_drugs": 3,
                "db_size_mb": 1.0,
                "active_connections": 1,
            }
            mock_db.return_value = mock_db_instance
            
            result = await checker.check_database()
            
            assert result.status == HealthStatus.HEALTHY
            assert "Database" in result.name

    @pytest.mark.asyncio
    async def test_check_database_failure(self):
        checker = HealthChecker()
        
        with patch("db.get_database") as mock_db:
            mock_db.side_effect = Exception("Connection failed")
            
            result = await checker.check_database()
            
            assert result.status == HealthStatus.UNHEALTHY

    @pytest.mark.asyncio
    async def test_check_cache_enabled(self):
        checker = HealthChecker()
        
        with patch("cache_manager.get_cache_manager") as mock_cm:
            with patch("cache_manager.get_cache_stats") as mock_stats:
                mock_cm.return_value = MagicMock()
                mock_stats.return_value = {
                    "enabled": True,
                    "memory": {"hit_rate": 0.8, "size": 10}
                }
                
                result = await checker.check_cache()
                
                assert result.status == HealthStatus.HEALTHY

    @pytest.mark.asyncio
    async def test_check_cache_disabled(self):
        checker = HealthChecker()
        
        with patch("cache_manager.get_cache_manager") as mock_cm:
            with patch("cache_manager.get_cache_stats") as mock_stats:
                mock_cm.return_value = None
                mock_stats.return_value = {"enabled": False}
                
                result = await checker.check_cache()
                
                assert result.status == HealthStatus.NOT_CONFIGURED

    @pytest.mark.asyncio
    async def test_check_external_api_success(self):
        checker = HealthChecker()
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            
            mock_context = AsyncMock()
            mock_context.get.return_value = mock_response
            mock_context.__aenter__.return_value = mock_context
            mock_context.__aexit__.return_value = None
            mock_client.return_value = mock_context
            
            result = await checker.check_external_api(
                "TestAPI", "https://api.example.com/health"
            )
            
            assert result.status == HealthStatus.HEALTHY

    @pytest.mark.asyncio
    async def test_check_external_api_timeout(self):
        checker = HealthChecker(timeout=0.1)
        
        with patch("httpx.AsyncClient") as mock_client:
            mock_context = AsyncMock()
            mock_context.get.side_effect = asyncio.TimeoutError()
            mock_context.__aenter__.return_value = mock_context
            mock_context.__aexit__.return_value = None
            mock_client.return_value = mock_context
            
            result = await checker.check_external_api(
                "TestAPI", "https://api.example.com/health"
            )
            
            assert result.status == HealthStatus.UNHEALTHY
            assert "超时" in result.message

    @pytest.mark.asyncio
    async def test_check_llm_api_not_configured(self):
        checker = HealthChecker()
        
        with patch("health_check.config") as mock_config:
            mock_config.LLM_PROVIDER = None
            
            result = await checker.check_llm_api()
            
            assert result.status == HealthStatus.NOT_CONFIGURED

    @pytest.mark.asyncio
    async def test_check_redis_not_configured(self):
        checker = HealthChecker()
        
        with patch("health_check.config") as mock_config:
            mock_config.REDIS_URL = None
            
            result = await checker.check_redis()
            
            assert result.status == HealthStatus.NOT_CONFIGURED

    @pytest.mark.asyncio
    async def test_check_disk_space(self):
        checker = HealthChecker()
        result = await checker.check_disk_space()
        
        assert result.status in (
            HealthStatus.HEALTHY,
            HealthStatus.DEGRADED,
            HealthStatus.UNHEALTHY,
            HealthStatus.UNKNOWN
        )
        assert "total_gb" in result.details or result.error

    @pytest.mark.asyncio
    async def test_check_memory(self):
        checker = HealthChecker()
        result = await checker.check_memory()
        
        assert result.status in (
            HealthStatus.HEALTHY,
            HealthStatus.DEGRADED,
            HealthStatus.UNHEALTHY,
            HealthStatus.UNKNOWN
        )

    @pytest.mark.asyncio
    async def test_run_all_checks(self):
        checker = HealthChecker()
        
        with patch.object(checker, "check_database") as mock_db:
            with patch.object(checker, "check_cache") as mock_cache:
                with patch.object(checker, "check_llm_api") as mock_llm:
                    mock_db.return_value = HealthCheckResult(
                        "Database", HealthStatus.HEALTHY, "OK"
                    )
                    mock_cache.return_value = HealthCheckResult(
                        "Cache", HealthStatus.HEALTHY, "OK"
                    )
                    mock_llm.return_value = HealthCheckResult(
                        "LLM", HealthStatus.NOT_CONFIGURED, "Not configured"
                    )
                    
                    checks = await checker.run_all_checks(
                        include_external=False,
                        include_system=False
                    )
                    
                    assert len(checks) >= 2

    def test_calculate_overall_status_healthy(self):
        checker = HealthChecker()
        checks = [
            HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            HealthCheckResult("cache", HealthStatus.HEALTHY, "OK"),
        ]
        
        status = checker.calculate_overall_status(checks)
        assert status == HealthStatus.HEALTHY

    def test_calculate_overall_status_degraded(self):
        checker = HealthChecker()
        checks = [
            HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            HealthCheckResult("api", HealthStatus.DEGRADED, "Slow"),
        ]
        
        status = checker.calculate_overall_status(checks)
        assert status == HealthStatus.DEGRADED

    def test_calculate_overall_status_unhealthy(self):
        checker = HealthChecker()
        checks = [
            HealthCheckResult("Database (SQLite)", HealthStatus.UNHEALTHY, "Failed"),
        ]
        
        status = checker.calculate_overall_status(checks)
        assert status == HealthStatus.UNHEALTHY

    def test_get_summary(self):
        checker = HealthChecker()
        checks = [
            HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            HealthCheckResult("api", HealthStatus.DEGRADED, "Slow"),
            HealthCheckResult("cache", HealthStatus.HEALTHY, "OK"),
        ]
        
        summary = checker.get_summary(checks)
        
        assert summary["total"] == 3
        assert summary["healthy"] == 2
        assert summary["degraded"] == 1

    @pytest.mark.asyncio
    async def test_get_health_report(self):
        checker = HealthChecker()
        
        with patch.object(checker, "run_all_checks") as mock_run:
            mock_run.return_value = [
                HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            ]
            
            report = await checker.get_health_report(
                include_external=False,
                include_system=False
            )
            
            assert report.status in (HealthStatus.HEALTHY, HealthStatus.DEGRADED)
            assert report.version == "0.2.0"

    @pytest.mark.asyncio
    async def test_is_ready(self):
        checker = HealthChecker()
        
        with patch.object(checker, "check_database") as mock_db:
            with patch.object(checker, "check_cache") as mock_cache:
                mock_db.return_value = HealthCheckResult(
                    "Database", HealthStatus.HEALTHY, "OK"
                )
                mock_cache.return_value = HealthCheckResult(
                    "Cache", HealthStatus.HEALTHY, "OK"
                )
                
                is_ready = await checker.is_ready()
                assert is_ready

    @pytest.mark.asyncio
    async def test_is_ready_unhealthy(self):
        checker = HealthChecker()
        
        with patch.object(checker, "check_database") as mock_db:
            with patch.object(checker, "check_cache") as mock_cache:
                mock_db.return_value = HealthCheckResult(
                    "Database", HealthStatus.UNHEALTHY, "Failed"
                )
                mock_cache.return_value = HealthCheckResult(
                    "Cache", HealthStatus.HEALTHY, "OK"
                )
                
                is_ready = await checker.is_ready()
                assert not is_ready

    @pytest.mark.asyncio
    async def test_is_live(self):
        checker = HealthChecker()
        is_live = await checker.is_live()
        assert is_live

    def test_cache_functionality(self):
        checker = HealthChecker(cache_ttl=1)
        
        result = HealthCheckResult("test", HealthStatus.HEALTHY, "OK")
        checker._set_cache("test_key", result)
        
        cached = checker._get_cached("test_key")
        assert cached is not None
        assert cached.name == "test"

    def test_cache_expiry(self):
        checker = HealthChecker(cache_ttl=0.1)
        
        result = HealthCheckResult("test", HealthStatus.HEALTHY, "OK")
        checker._set_cache("test_key", result)
        
        time.sleep(0.15)
        
        cached = checker._get_cached("test_key")
        assert cached is None


class TestGlobalFunctions:
    def test_get_health_checker_singleton(self):
        checker1 = get_health_checker()
        checker2 = get_health_checker()
        assert checker1 is checker2

    @pytest.mark.asyncio
    async def test_quick_health_check(self):
        result = await quick_health_check()
        
        assert result["status"] == "ok"
        assert "version" in result
        assert "uptime" in result

    @pytest.mark.asyncio
    async def test_detailed_health_check(self):
        with patch.object(HealthChecker, "run_all_checks") as mock_run:
            mock_run.return_value = [
                HealthCheckResult("db", HealthStatus.HEALTHY, "OK"),
            ]
            
            result = await detailed_health_check(
                include_external=False,
                include_system=False
            )
            
            assert "status" in result
            assert "checks" in result

    @pytest.mark.asyncio
    async def test_readiness_check(self):
        with patch.object(HealthChecker, "is_ready") as mock_ready:
            with patch.object(HealthChecker, "check_database") as mock_db:
                with patch.object(HealthChecker, "check_cache") as mock_cache:
                    mock_ready.return_value = True
                    mock_db.return_value = HealthCheckResult(
                        "Database", HealthStatus.HEALTHY, "OK"
                    )
                    mock_cache.return_value = HealthCheckResult(
                        "Cache", HealthStatus.HEALTHY, "OK"
                    )
                    
                    result = await readiness_check()
                    
                    assert "ready" in result
                    assert "checks" in result

    @pytest.mark.asyncio
    async def test_liveness_check(self):
        result = await liveness_check()
        
        assert result["alive"] is True
        assert "uptime" in result
