"""
PharmaIntel 生产环境验证脚本
==============================

执行生产环境部署前的全面验证，确保系统满足生产要求。

验证项目：
1. 预生产环境部署验证
2. 功能冒烟测试
3. 性能基准测试
4. 监控告警验证
5. 生成验证报告

用法：
    python scripts/production_validation.py [--skip-performance] [--skip-monitoring]
"""

import sys
import io

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import json
import time
import asyncio
import argparse
import subprocess
import sqlite3
import threading
import concurrent.futures
from pathlib import Path
from typing import Tuple, List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime


class ValidationStatus(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"


@dataclass
class ValidationResult:
    category: str
    name: str
    status: ValidationStatus
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    duration_ms: Optional[float] = None
    threshold: Optional[str] = None
    actual_value: Optional[str] = None


@dataclass
class ValidationReport:
    timestamp: str
    environment: str
    results: List[ValidationResult]
    summary: Dict[str, int]
    passed: bool
    duration_seconds: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "environment": self.environment,
            "summary": self.summary,
            "passed": self.passed,
            "duration_seconds": round(self.duration_seconds, 2),
            "results": [
                {
                    "category": r.category,
                    "name": r.name,
                    "status": r.status.value,
                    "message": r.message,
                    "details": r.details,
                    "duration_ms": r.duration_ms,
                    "threshold": r.threshold,
                    "actual_value": r.actual_value,
                }
                for r in self.results
            ],
        }


class ProductionValidator:
    def __init__(self, base_url: str = "http://localhost:18765"):
        self.base_url = base_url
        self.results: List[ValidationResult] = []
        self.base_dir = Path(__file__).parent.parent
        self.passed_count = 0
        self.failed_count = 0
        self.warn_count = 0
        self.skip_count = 0
        self.start_time = time.time()
        self.http_client = None

    def add_result(self, result: ValidationResult):
        self.results.append(result)
        if result.status == ValidationStatus.PASS:
            self.passed_count += 1
        elif result.status == ValidationStatus.FAIL:
            self.failed_count += 1
        elif result.status == ValidationStatus.WARN:
            self.warn_count += 1
        else:
            self.skip_count += 1

    def _get_http_client(self):
        if self.http_client is None:
            try:
                import httpx
                self.http_client = httpx.Client(timeout=30.0)
            except ImportError:
                pass
        return self.http_client

    def _close_http_client(self):
        if self.http_client:
            self.http_client.close()
            self.http_client = None

    def _make_request(self, method: str, endpoint: str, **kwargs) -> Tuple[bool, Any, float]:
        client = self._get_http_client()
        if not client:
            return False, {"error": "httpx not installed"}, 0

        url = f"{self.base_url}{endpoint}"
        start = time.time()
        try:
            if method.upper() == "GET":
                response = client.get(url, **kwargs)
            elif method.upper() == "POST":
                response = client.post(url, **kwargs)
            else:
                response = client.request(method, url, **kwargs)
            duration = (time.time() - start) * 1000
            return response.status_code < 500, response.json() if response.content else {}, duration
        except Exception as e:
            duration = (time.time() - start) * 1000
            return False, {"error": str(e)}, duration

    def validate_deployment_environment(self) -> List[ValidationResult]:
        results = []
        print("\n[预生产环境部署验证]")
        print("-" * 50)

        checks = [
            ("Python 版本", self._check_python_version),
            ("环境变量配置", self._check_env_config),
            ("数据库状态", self._check_database),
            ("缓存服务", self._check_cache),
            ("日志目录", self._check_log_directory),
            ("输出目录", self._check_output_directory),
            ("安全配置", self._check_security_config),
            ("依赖完整性", self._check_dependencies),
        ]

        for name, check_func in checks:
            start = time.time()
            try:
                result = check_func()
                result.duration_ms = (time.time() - start) * 1000
                results.append(result)
                self._print_result(result)
            except Exception as e:
                result = ValidationResult(
                    category="部署环境",
                    name=name,
                    status=ValidationStatus.FAIL,
                    message=f"检查异常: {str(e)}",
                    duration_ms=(time.time() - start) * 1000,
                )
                results.append(result)
                self._print_result(result)

        return results

    def _check_python_version(self) -> ValidationResult:
        version = sys.version_info
        version_str = f"{version.major}.{version.minor}.{version.micro}"

        if version.major >= 3 and version.minor >= 11:
            return ValidationResult(
                category="部署环境",
                name="Python 版本",
                status=ValidationStatus.PASS,
                message=f"Python {version_str} 满足要求 (>= 3.11)",
                details={"version": version_str},
            )
        else:
            return ValidationResult(
                category="部署环境",
                name="Python 版本",
                status=ValidationStatus.FAIL,
                message=f"Python {version_str} 不满足要求 (需要 >= 3.11)",
                details={"version": version_str, "required": "3.11+"},
            )

    def _check_env_config(self) -> ValidationResult:
        env_file = self.base_dir / ".env"
        env_production = self.base_dir / ".env.production"

        env_files = []
        if env_file.exists():
            env_files.append(".env")
        if env_production.exists():
            env_files.append(".env.production")

        if env_files:
            return ValidationResult(
                category="部署环境",
                name="环境变量配置",
                status=ValidationStatus.PASS,
                message=f"环境配置文件存在: {', '.join(env_files)}",
                details={"files": env_files},
            )
        else:
            return ValidationResult(
                category="部署环境",
                name="环境变量配置",
                status=ValidationStatus.WARN,
                message="未找到生产环境配置文件",
                details={},
            )

    def _check_database(self) -> ValidationResult:
        db_path = self.base_dir / "data" / "pharmaintel.db"

        if not db_path.exists():
            return ValidationResult(
                category="部署环境",
                name="数据库状态",
                status=ValidationStatus.WARN,
                message="数据库文件不存在（首次运行时会自动创建）",
                details={"path": str(db_path)},
            )

        try:
            size_mb = db_path.stat().st_size / (1024 * 1024)
            conn = sqlite3.connect(str(db_path), timeout=5)
            cursor = conn.cursor()
            cursor.execute("PRAGMA integrity_check")
            integrity = cursor.fetchone()[0]
            conn.close()

            if integrity == "ok":
                return ValidationResult(
                    category="部署环境",
                    name="数据库状态",
                    status=ValidationStatus.PASS,
                    message=f"数据库正常，大小 {size_mb:.2f} MB",
                    details={"size_mb": round(size_mb, 2), "integrity": integrity},
                )
            else:
                return ValidationResult(
                    category="部署环境",
                    name="数据库状态",
                    status=ValidationStatus.FAIL,
                    message=f"数据库完整性检查失败: {integrity}",
                    details={"integrity": integrity},
                )
        except Exception as e:
            return ValidationResult(
                category="部署环境",
                name="数据库状态",
                status=ValidationStatus.FAIL,
                message=f"数据库检查失败: {str(e)}",
                details={"error": str(e)},
            )

    def _check_cache(self) -> ValidationResult:
        sys.path.insert(0, str(self.base_dir))
        try:
            from cache_manager import get_cache_stats
            stats = get_cache_stats()

            if stats.get("enabled"):
                return ValidationResult(
                    category="部署环境",
                    name="缓存服务",
                    status=ValidationStatus.PASS,
                    message=f"缓存已启用，类型: {stats.get('type', 'memory')}",
                    details=stats,
                )
            else:
                return ValidationResult(
                    category="部署环境",
                    name="缓存服务",
                    status=ValidationStatus.WARN,
                    message="缓存未启用",
                    details=stats,
                )
        except ImportError as e:
            return ValidationResult(
                category="部署环境",
                name="缓存服务",
                status=ValidationStatus.WARN,
                message=f"缓存模块导入失败: {str(e)}",
                details={},
            )

    def _check_log_directory(self) -> ValidationResult:
        log_dir = self.base_dir / "logs"

        if not log_dir.exists():
            try:
                log_dir.mkdir(parents=True, exist_ok=True)
                return ValidationResult(
                    category="部署环境",
                    name="日志目录",
                    status=ValidationStatus.PASS,
                    message="日志目录已创建",
                    details={"path": str(log_dir)},
                )
            except Exception as e:
                return ValidationResult(
                    category="部署环境",
                    name="日志目录",
                    status=ValidationStatus.FAIL,
                    message=f"无法创建日志目录: {str(e)}",
                    details={},
                )

        log_files = list(log_dir.glob("*.log"))
        total_size = sum(f.stat().st_size for f in log_files if f.exists()) / (1024 * 1024)

        return ValidationResult(
            category="部署环境",
            name="日志目录",
            status=ValidationStatus.PASS,
            message=f"日志目录存在，{len(log_files)} 个文件，共 {total_size:.2f} MB",
            details={"files": len(log_files), "total_size_mb": round(total_size, 2)},
        )

    def _check_output_directory(self) -> ValidationResult:
        output_dir = self.base_dir / "output"

        if not output_dir.exists():
            try:
                output_dir.mkdir(parents=True, exist_ok=True)
                return ValidationResult(
                    category="部署环境",
                    name="输出目录",
                    status=ValidationStatus.PASS,
                    message="输出目录已创建",
                    details={"path": str(output_dir)},
                )
            except Exception as e:
                return ValidationResult(
                    category="部署环境",
                    name="输出目录",
                    status=ValidationStatus.FAIL,
                    message=f"无法创建输出目录: {str(e)}",
                    details={},
                )

        return ValidationResult(
            category="部署环境",
            name="输出目录",
            status=ValidationStatus.PASS,
            message="输出目录存在",
            details={"path": str(output_dir)},
        )

    def _check_security_config(self) -> ValidationResult:
        sys.path.insert(0, str(self.base_dir))
        try:
            import config
            issues = []

            environment = getattr(config, 'ENVIRONMENT', 'development')
            debug_mode = getattr(config, 'DEBUG_MODE', False)
            force_https = getattr(config, 'FORCE_HTTPS', False)
            rate_limit_enabled = getattr(config, 'RATE_LIMIT_ENABLED', True)

            if environment == 'production':
                if debug_mode:
                    issues.append("生产环境启用了 DEBUG_MODE")
                if not force_https:
                    issues.append("生产环境未启用 FORCE_HTTPS")
                if not rate_limit_enabled:
                    issues.append("生产环境未启用速率限制")

            if issues:
                return ValidationResult(
                    category="部署环境",
                    name="安全配置",
                    status=ValidationStatus.FAIL,
                    message=f"发现 {len(issues)} 个安全问题",
                    details={"issues": issues},
                )
            else:
                return ValidationResult(
                    category="部署环境",
                    name="安全配置",
                    status=ValidationStatus.PASS,
                    message="安全配置检查通过",
                    details={"environment": environment},
                )
        except ImportError as e:
            return ValidationResult(
                category="部署环境",
                name="安全配置",
                status=ValidationStatus.WARN,
                message=f"无法检查安全配置: {str(e)}",
                details={},
            )

    def _check_dependencies(self) -> ValidationResult:
        requirements_file = self.base_dir / "requirements.txt"

        if not requirements_file.exists():
            return ValidationResult(
                category="部署环境",
                name="依赖完整性",
                status=ValidationStatus.WARN,
                message="requirements.txt 不存在",
                details={},
            )

        missing = []
        with open(requirements_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                package = line.split("<")[0].split(">")[0].split("=")[0].split("[")[0].strip()
                try:
                    __import__(package.replace("-", "_"))
                except ImportError:
                    missing.append(package)

        if missing:
            return ValidationResult(
                category="部署环境",
                name="依赖完整性",
                status=ValidationStatus.FAIL,
                message=f"缺少 {len(missing)} 个依赖包",
                details={"missing": missing[:10]},
            )
        else:
            return ValidationResult(
                category="部署环境",
                name="依赖完整性",
                status=ValidationStatus.PASS,
                message="所有依赖包已安装",
                details={},
            )

    def run_smoke_tests(self) -> List[ValidationResult]:
        results = []
        print("\n[功能冒烟测试]")
        print("-" * 50)

        checks = [
            ("健康检查端点", self._test_health_endpoint),
            ("详细健康检查", self._test_health_detailed),
            ("就绪探针", self._test_readiness),
            ("存活探针", self._test_liveness),
            ("数据源状态", self._test_sources_status),
            ("API 配置", self._test_api_config),
            ("剂型选项", self._test_dosage_forms),
            ("规格选项", self._test_specifications),
            ("参数验证", self._test_validation),
            ("缓存统计", self._test_cache_stats),
        ]

        for name, check_func in checks:
            start = time.time()
            try:
                result = check_func()
                result.duration_ms = (time.time() - start) * 1000
                results.append(result)
                self._print_result(result)
            except Exception as e:
                result = ValidationResult(
                    category="冒烟测试",
                    name=name,
                    status=ValidationStatus.FAIL,
                    message=f"测试异常: {str(e)}",
                    duration_ms=(time.time() - start) * 1000,
                )
                results.append(result)
                self._print_result(result)

        return results

    def _test_health_endpoint(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/health")

        if success and data.get("status") == "ok":
            return ValidationResult(
                category="冒烟测试",
                name="健康检查端点",
                status=ValidationStatus.PASS,
                message="健康检查端点正常",
                details=data,
                duration_ms=duration,
                threshold="< 100ms",
                actual_value=f"{duration:.2f}ms",
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="健康检查端点",
                status=ValidationStatus.FAIL,
                message=f"健康检查失败: {data.get('error', 'Unknown')}",
                details=data,
                duration_ms=duration,
            )

    def _test_health_detailed(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/health/detailed")

        if success and data.get("status") in ["healthy", "degraded"]:
            summary = data.get("summary", {})
            return ValidationResult(
                category="冒烟测试",
                name="详细健康检查",
                status=ValidationStatus.PASS,
                message=f"系统状态: {data.get('status')}, 健康: {summary.get('healthy', 0)}",
                details={"status": data.get("status"), "summary": summary},
                duration_ms=duration,
                threshold="< 500ms",
                actual_value=f"{duration:.2f}ms",
            )
        elif success and data.get("status") == "unhealthy":
            return ValidationResult(
                category="冒烟测试",
                name="详细健康检查",
                status=ValidationStatus.WARN,
                message=f"系统状态: unhealthy",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="详细健康检查",
                status=ValidationStatus.FAIL,
                message=f"详细健康检查失败: {data.get('error', 'Unknown')}",
                details=data,
                duration_ms=duration,
            )

    def _test_readiness(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/health/ready")

        if success and data.get("ready"):
            return ValidationResult(
                category="冒烟测试",
                name="就绪探针",
                status=ValidationStatus.PASS,
                message="服务就绪",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="就绪探针",
                status=ValidationStatus.FAIL,
                message="服务未就绪",
                details=data,
                duration_ms=duration,
            )

    def _test_liveness(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/health/live")

        if success and data.get("alive"):
            return ValidationResult(
                category="冒烟测试",
                name="存活探针",
                status=ValidationStatus.PASS,
                message="服务存活",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="存活探针",
                status=ValidationStatus.FAIL,
                message="服务不存活",
                details=data,
                duration_ms=duration,
            )

    def _test_sources_status(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/sources")

        if success and "sources" in data:
            sources = data.get("sources", [])
            enabled_count = sum(1 for s in sources if s.get("enabled"))
            return ValidationResult(
                category="冒烟测试",
                name="数据源状态",
                status=ValidationStatus.PASS,
                message=f"{enabled_count}/{len(sources)} 个数据源已启用",
                details={"enabled": enabled_count, "total": len(sources)},
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="数据源状态",
                status=ValidationStatus.FAIL,
                message="无法获取数据源状态",
                details=data,
                duration_ms=duration,
            )

    def _test_api_config(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/config")

        if success:
            llm_configured = data.get("llm_configured", False)
            return ValidationResult(
                category="冒烟测试",
                name="API 配置",
                status=ValidationStatus.PASS if llm_configured else ValidationStatus.WARN,
                message=f"LLM 配置: {'已配置' if llm_configured else '未配置'}",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="API 配置",
                status=ValidationStatus.FAIL,
                message="无法获取 API 配置",
                details=data,
                duration_ms=duration,
            )

    def _test_dosage_forms(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/dosage-forms")

        if success and data.get("status") == "success":
            forms = data.get("data", [])
            return ValidationResult(
                category="冒烟测试",
                name="剂型选项",
                status=ValidationStatus.PASS,
                message=f"返回 {len(forms)} 个剂型分类",
                details={"categories": len(forms)},
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="剂型选项",
                status=ValidationStatus.FAIL,
                message="无法获取剂型选项",
                details=data,
                duration_ms=duration,
            )

    def _test_specifications(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/specifications?dosage_form=tablet")

        if success and data.get("status") == "success":
            specs = data.get("data", [])
            return ValidationResult(
                category="冒烟测试",
                name="规格选项",
                status=ValidationStatus.PASS,
                message=f"返回 {len(specs)} 个规格选项",
                details={"specifications": len(specs)},
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="规格选项",
                status=ValidationStatus.FAIL,
                message="无法获取规格选项",
                details=data,
                duration_ms=duration,
            )

    def _test_validation(self) -> ValidationResult:
        success, data, duration = self._make_request(
            "POST",
            "/api/validate",
            json={"drug_name": "metformin", "dosage_form": "tablet", "specification": "500mg"}
        )

        if success and data.get("is_valid"):
            return ValidationResult(
                category="冒烟测试",
                name="参数验证",
                status=ValidationStatus.PASS,
                message="参数验证正常",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="参数验证",
                status=ValidationStatus.WARN,
                message=f"参数验证返回: {data}",
                details=data,
                duration_ms=duration,
            )

    def _test_cache_stats(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/cache/stats")

        if success:
            enabled = data.get("enabled", False)
            return ValidationResult(
                category="冒烟测试",
                name="缓存统计",
                status=ValidationStatus.PASS if enabled else ValidationStatus.WARN,
                message=f"缓存: {'已启用' if enabled else '未启用'}",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="冒烟测试",
                name="缓存统计",
                status=ValidationStatus.FAIL,
                message="无法获取缓存统计",
                details=data,
                duration_ms=duration,
            )

    def run_performance_tests(self) -> List[ValidationResult]:
        results = []
        print("\n[性能基准测试]")
        print("-" * 50)

        tests = [
            ("API 响应时间", self._test_api_response_time),
            ("并发处理能力", self._test_concurrent_requests),
            ("缓存命中率", self._test_cache_hit_rate),
            ("数据库查询性能", self._test_database_performance),
            ("健康检查性能", self._test_health_check_performance),
        ]

        for name, test_func in tests:
            start = time.time()
            try:
                result = test_func()
                result.duration_ms = (time.time() - start) * 1000
                results.append(result)
                self._print_result(result)
            except Exception as e:
                result = ValidationResult(
                    category="性能测试",
                    name=name,
                    status=ValidationStatus.FAIL,
                    message=f"测试异常: {str(e)}",
                    duration_ms=(time.time() - start) * 1000,
                )
                results.append(result)
                self._print_result(result)

        return results

    def _test_api_response_time(self) -> ValidationResult:
        endpoints = [
            "/health",
            "/api/sources",
            "/api/config",
            "/api/dosage-forms",
        ]

        response_times = []
        for endpoint in endpoints:
            _, _, duration = self._make_request("GET", endpoint)
            response_times.append({"endpoint": endpoint, "duration_ms": round(duration, 2)})

        avg_time = sum(r["duration_ms"] for r in response_times) / len(response_times)
        max_time = max(r["duration_ms"] for r in response_times)

        if avg_time < 100 and max_time < 500:
            status = ValidationStatus.PASS
        elif avg_time < 200 and max_time < 1000:
            status = ValidationStatus.WARN
        else:
            status = ValidationStatus.FAIL

        return ValidationResult(
            category="性能测试",
            name="API 响应时间",
            status=status,
            message=f"平均响应时间: {avg_time:.2f}ms, 最大: {max_time:.2f}ms",
            details={"endpoints": response_times, "avg_ms": round(avg_time, 2), "max_ms": round(max_time, 2)},
            threshold="平均 < 100ms, 最大 < 500ms",
            actual_value=f"平均 {avg_time:.2f}ms, 最大 {max_time:.2f}ms",
        )

    def _test_concurrent_requests(self) -> ValidationResult:
        concurrent_count = 10
        endpoint = "/health"

        def make_request():
            _, _, duration = self._make_request("GET", endpoint)
            return duration

        start = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrent_count) as executor:
            futures = [executor.submit(make_request) for _ in range(concurrent_count)]
            durations = [f.result() for f in concurrent.futures.as_completed(futures)]
        total_time = (time.time() - start) * 1000

        avg_duration = sum(durations) / len(durations)
        max_duration = max(durations)

        if total_time < 1000 and avg_duration < 200:
            status = ValidationStatus.PASS
        elif total_time < 2000 and avg_duration < 500:
            status = ValidationStatus.WARN
        else:
            status = ValidationStatus.FAIL

        return ValidationResult(
            category="性能测试",
            name="并发处理能力",
            status=status,
            message=f"{concurrent_count} 个并发请求完成，总耗时: {total_time:.2f}ms",
            details={
                "concurrent_count": concurrent_count,
                "total_time_ms": round(total_time, 2),
                "avg_duration_ms": round(avg_duration, 2),
                "max_duration_ms": round(max_duration, 2),
            },
            threshold="总耗时 < 1000ms",
            actual_value=f"{total_time:.2f}ms",
        )

    def _test_cache_hit_rate(self) -> ValidationResult:
        success, data, _ = self._make_request("GET", "/api/cache/stats")

        if not success:
            return ValidationResult(
                category="性能测试",
                name="缓存命中率",
                status=ValidationStatus.SKIP,
                message="无法获取缓存统计",
                details=data,
            )

        stats = data.get("stats", {})
        memory_stats = stats.get("memory", {})
        hit_rate = memory_stats.get("hit_rate", 0)

        if hit_rate >= 0.8:
            status = ValidationStatus.PASS
        elif hit_rate >= 0.5:
            status = ValidationStatus.WARN
        else:
            status = ValidationStatus.FAIL

        return ValidationResult(
            category="性能测试",
            name="缓存命中率",
            status=status,
            message=f"缓存命中率: {hit_rate:.2%}",
            details={"hit_rate": hit_rate, "hits": memory_stats.get("hits", 0), "misses": memory_stats.get("misses", 0)},
            threshold=">= 80%",
            actual_value=f"{hit_rate:.2%}",
        )

    def _test_database_performance(self) -> ValidationResult:
        db_path = self.base_dir / "data" / "pharmaintel.db"

        if not db_path.exists():
            return ValidationResult(
                category="性能测试",
                name="数据库查询性能",
                status=ValidationStatus.SKIP,
                message="数据库文件不存在",
                details={},
            )

        start = time.time()
        try:
            conn = sqlite3.connect(str(db_path))
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) FROM queries")
            cursor.execute("SELECT COUNT(*) FROM products")
            cursor.execute("SELECT * FROM queries LIMIT 10")

            conn.close()
            duration = (time.time() - start) * 1000

            if duration < 50:
                status = ValidationStatus.PASS
            elif duration < 100:
                status = ValidationStatus.WARN
            else:
                status = ValidationStatus.FAIL

            return ValidationResult(
                category="性能测试",
                name="数据库查询性能",
                status=status,
                message=f"数据库查询耗时: {duration:.2f}ms",
                details={"duration_ms": round(duration, 2)},
                threshold="< 50ms",
                actual_value=f"{duration:.2f}ms",
            )
        except Exception as e:
            return ValidationResult(
                category="性能测试",
                name="数据库查询性能",
                status=ValidationStatus.FAIL,
                message=f"数据库查询失败: {str(e)}",
                details={"error": str(e)},
            )

    def _test_health_check_performance(self) -> ValidationResult:
        durations = []
        for _ in range(5):
            _, _, duration = self._make_request("GET", "/health/detailed?include_external=false&include_system=false")
            durations.append(duration)

        avg_duration = sum(durations) / len(durations)
        max_duration = max(durations)

        if avg_duration < 200:
            status = ValidationStatus.PASS
        elif avg_duration < 500:
            status = ValidationStatus.WARN
        else:
            status = ValidationStatus.FAIL

        return ValidationResult(
            category="性能测试",
            name="健康检查性能",
            status=status,
            message=f"健康检查平均耗时: {avg_duration:.2f}ms",
            details={"avg_ms": round(avg_duration, 2), "max_ms": round(max_duration, 2)},
            threshold="< 200ms",
            actual_value=f"{avg_duration:.2f}ms",
        )

    def run_monitoring_tests(self) -> List[ValidationResult]:
        results = []
        print("\n[监控告警验证]")
        print("-" * 50)

        tests = [
            ("Prometheus 指标端点", self._test_prometheus_metrics),
            ("指标摘要", self._test_metrics_summary),
            ("告警系统状态", self._test_alert_system),
            ("告警规则配置", self._test_alert_rules),
            ("熔断器状态", self._test_circuit_breakers),
            ("限流器状态", self._test_rate_limiter),
            ("性能统计", self._test_performance_stats),
        ]

        for name, test_func in tests:
            start = time.time()
            try:
                result = test_func()
                result.duration_ms = (time.time() - start) * 1000
                results.append(result)
                self._print_result(result)
            except Exception as e:
                result = ValidationResult(
                    category="监控验证",
                    name=name,
                    status=ValidationStatus.FAIL,
                    message=f"测试异常: {str(e)}",
                    duration_ms=(time.time() - start) * 1000,
                )
                results.append(result)
                self._print_result(result)

        return results

    def _test_prometheus_metrics(self) -> ValidationResult:
        client = self._get_http_client()
        if not client:
            return ValidationResult(
                category="监控验证",
                name="Prometheus 指标端点",
                status=ValidationStatus.SKIP,
                message="httpx 未安装",
                details={},
            )

        try:
            response = client.get(f"{self.base_url}/metrics")
            if response.status_code == 200:
                content = response.text
                metrics_count = content.count("\n") - content.count("#")
                return ValidationResult(
                    category="监控验证",
                    name="Prometheus 指标端点",
                    status=ValidationStatus.PASS,
                    message=f"指标端点正常，约 {metrics_count} 个指标",
                    details={"metrics_count": metrics_count},
                )
            else:
                return ValidationResult(
                    category="监控验证",
                    name="Prometheus 指标端点",
                    status=ValidationStatus.FAIL,
                    message=f"指标端点返回状态码: {response.status_code}",
                    details={"status_code": response.status_code},
                )
        except Exception as e:
            return ValidationResult(
                category="监控验证",
                name="Prometheus 指标端点",
                status=ValidationStatus.FAIL,
                message=f"无法访问指标端点: {str(e)}",
                details={"error": str(e)},
            )

    def _test_metrics_summary(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/metrics/summary")

        if success and data.get("enabled"):
            metrics = data.get("available_metrics", [])
            return ValidationResult(
                category="监控验证",
                name="指标摘要",
                status=ValidationStatus.PASS,
                message=f"监控已启用，{len(metrics)} 个指标可用",
                details={"metrics_count": len(metrics)},
                duration_ms=duration,
            )
        elif success:
            return ValidationResult(
                category="监控验证",
                name="指标摘要",
                status=ValidationStatus.WARN,
                message="监控未启用",
                details=data,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="指标摘要",
                status=ValidationStatus.FAIL,
                message="无法获取指标摘要",
                details=data,
                duration_ms=duration,
            )

    def _test_alert_system(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/alerts/stats")

        if success:
            stats = data.get("stats", {})
            enabled = stats.get("enabled", False)
            return ValidationResult(
                category="监控验证",
                name="告警系统状态",
                status=ValidationStatus.PASS if enabled else ValidationStatus.WARN,
                message=f"告警系统: {'已启用' if enabled else '未启用'}",
                details=stats,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="告警系统状态",
                status=ValidationStatus.FAIL,
                message="无法获取告警系统状态",
                details=data,
                duration_ms=duration,
            )

    def _test_alert_rules(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/alerts/rules")

        if success:
            rules = data.get("rules", [])
            return ValidationResult(
                category="监控验证",
                name="告警规则配置",
                status=ValidationStatus.PASS if len(rules) > 0 else ValidationStatus.WARN,
                message=f"已配置 {len(rules)} 条告警规则",
                details={"rules_count": len(rules)},
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="告警规则配置",
                status=ValidationStatus.FAIL,
                message="无法获取告警规则",
                details=data,
                duration_ms=duration,
            )

    def _test_circuit_breakers(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/performance/circuit-breakers")

        if success:
            summary = data.get("summary", {})
            total = summary.get("total", 0)
            open_count = summary.get("open", 0)

            if open_count > 0:
                status = ValidationStatus.WARN
            else:
                status = ValidationStatus.PASS

            return ValidationResult(
                category="监控验证",
                name="熔断器状态",
                status=status,
                message=f"{total} 个熔断器，{open_count} 个打开",
                details=summary,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="熔断器状态",
                status=ValidationStatus.FAIL,
                message="无法获取熔断器状态",
                details=data,
                duration_ms=duration,
            )

    def _test_rate_limiter(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/performance/rate-limit")

        if success:
            stats = data.get("stats", {})
            enabled = stats.get("enabled", False)
            return ValidationResult(
                category="监控验证",
                name="限流器状态",
                status=ValidationStatus.PASS if enabled else ValidationStatus.WARN,
                message=f"限流器: {'已启用' if enabled else '未启用'}",
                details=stats,
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="限流器状态",
                status=ValidationStatus.FAIL,
                message="无法获取限流器状态",
                details=data,
                duration_ms=duration,
            )

    def _test_performance_stats(self) -> ValidationResult:
        success, data, duration = self._make_request("GET", "/api/performance/stats")

        if success:
            tasks = data.get("tasks", {})
            return ValidationResult(
                category="监控验证",
                name="性能统计",
                status=ValidationStatus.PASS,
                message=f"任务统计: {tasks.get('total', 0)} 总计",
                details={"tasks": tasks},
                duration_ms=duration,
            )
        else:
            return ValidationResult(
                category="监控验证",
                name="性能统计",
                status=ValidationStatus.FAIL,
                message="无法获取性能统计",
                details=data,
                duration_ms=duration,
            )

    def _print_result(self, result: ValidationResult):
        status_icons = {
            ValidationStatus.PASS: "✅",
            ValidationStatus.FAIL: "❌",
            ValidationStatus.WARN: "⚠️",
            ValidationStatus.SKIP: "⏭️",
        }
        icon = status_icons[result.status]
        duration_str = f" ({result.duration_ms:.2f}ms)" if result.duration_ms else ""
        print(f"  {icon} {result.name}{duration_str}")
        print(f"      {result.message}")
        if result.threshold and result.actual_value:
            print(f"      阈值: {result.threshold}, 实际: {result.actual_value}")

    def run_all_validations(
        self,
        skip_performance: bool = False,
        skip_monitoring: bool = False,
    ) -> ValidationReport:
        print("=" * 70)
        print("  PharmaIntel 生产环境验证")
        print("=" * 70)
        print(f"  目标服务: {self.base_url}")
        print(f"  开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)

        all_results = []

        all_results.extend(self.validate_deployment_environment())
        all_results.extend(self.run_smoke_tests())

        if not skip_performance:
            all_results.extend(self.run_performance_tests())

        if not skip_monitoring:
            all_results.extend(self.run_monitoring_tests())

        for result in all_results:
            self.add_result(result)

        duration = time.time() - self.start_time

        print("\n" + "=" * 70)
        print("  验证结果汇总")
        print("=" * 70)
        print(f"\n  ✅ 通过: {self.passed_count}")
        print(f"  ❌ 失败: {self.failed_count}")
        print(f"  ⚠️ 警告: {self.warn_count}")
        print(f"  ⏭️ 跳过: {self.skip_count}")
        print(f"  📊 总计: {len(self.results)}")
        print(f"  ⏱️ 耗时: {duration:.2f} 秒")

        passed = self.failed_count == 0

        if passed:
            print("\n  🎉 所有验证通过，可以部署到生产环境！")
        else:
            print(f"\n  ⚠️ 有 {self.failed_count} 项验证失败，请修复后重试。")

        self._close_http_client()

        return ValidationReport(
            timestamp=datetime.now().isoformat(),
            environment=os.getenv("ENVIRONMENT", "production"),
            results=all_results,
            summary={
                "passed": self.passed_count,
                "failed": self.failed_count,
                "warnings": self.warn_count,
                "skipped": self.skip_count,
                "total": len(self.results),
            },
            passed=passed,
            duration_seconds=duration,
        )

    def save_report(self, report: ValidationReport, output_path: Optional[Path] = None):
        if output_path is None:
            output_path = self.base_dir / "output" / "production_validation_report.json"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)

        print(f"\n  📄 验证报告已保存: {output_path}")

        md_path = output_path.with_suffix(".md")
        self._generate_markdown_report(report, md_path)

    def _generate_markdown_report(self, report: ValidationReport, output_path: Path):
        lines = [
            "# PharmaIntel 生产环境验证报告",
            "",
            f"**验证时间**: {report.timestamp}",
            f"**环境**: {report.environment}",
            f"**总耗时**: {report.duration_seconds:.2f} 秒",
            f"**验证结果**: {'✅ 通过' if report.passed else '❌ 失败'}",
            "",
            "## 汇总统计",
            "",
            f"| 状态 | 数量 |",
            f"|------|------|",
            f"| ✅ 通过 | {report.summary['passed']} |",
            f"| ❌ 失败 | {report.summary['failed']} |",
            f"| ⚠️ 警告 | {report.summary['warnings']} |",
            f"| ⏭️ 跳过 | {report.summary['skipped']} |",
            f"| 📊 总计 | {report.summary['total']} |",
            "",
            "## 详细结果",
            "",
        ]

        categories = {}
        for r in report.results:
            if r.category not in categories:
                categories[r.category] = []
            categories[r.category].append(r)

        for category, results in categories.items():
            lines.append(f"### {category}")
            lines.append("")
            lines.append("| 检查项 | 状态 | 消息 | 耗时 |")
            lines.append("|--------|------|------|------|")

            for r in results:
                status_icon = {
                    "PASS": "✅",
                    "FAIL": "❌",
                    "WARN": "⚠️",
                    "SKIP": "⏭️",
                }.get(r.status.value, "❓")
                duration = f"{r.duration_ms:.2f}ms" if r.duration_ms else "-"
                lines.append(f"| {r.name} | {status_icon} | {r.message} | {duration} |")

            lines.append("")

        lines.extend([
            "## 结论",
            "",
            f"验证{'通过' if report.passed else '失败'}，系统{'可以' if report.passed else '不可以'}部署到生产环境。",
            "",
            "---",
            f"*报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
        ])

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        print(f"  📄 Markdown 报告已保存: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="PharmaIntel 生产环境验证脚本")
    parser.add_argument(
        "--url",
        default="http://localhost:18765",
        help="API 服务地址 (默认: http://localhost:18765)",
    )
    parser.add_argument(
        "--skip-performance",
        action="store_true",
        help="跳过性能基准测试",
    )
    parser.add_argument(
        "--skip-monitoring",
        action="store_true",
        help="跳过监控告警验证",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="报告输出路径",
    )

    args = parser.parse_args()

    validator = ProductionValidator(base_url=args.url)

    report = validator.run_all_validations(
        skip_performance=args.skip_performance,
        skip_monitoring=args.skip_monitoring,
    )

    output_path = Path(args.output) if args.output else None
    validator.save_report(report, output_path)

    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
