"""
Performance test configuration and utilities
"""

import json
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from datetime import datetime


@dataclass
class PerformanceThresholds:
    """Performance thresholds for different endpoints"""
    
    health_check_max_ms: float = 100.0
    api_endpoint_max_ms: float = 500.0
    query_submit_max_ms: float = 1000.0
    validation_max_ms: float = 200.0
    
    error_rate_max_percent: float = 1.0
    p50_max_ms: float = 200.0
    p95_max_ms: float = 1000.0
    p99_max_ms: float = 2000.0


@dataclass
class LoadTestConfig:
    """Load test configuration"""
    
    spawn_rate: int = 10
    num_users: int = 100
    run_time: str = "5m"
    host: str = "http://localhost:18765"
    
    thresholds: PerformanceThresholds = field(default_factory=PerformanceThresholds)


@dataclass
class StressTestConfig:
    """Stress test configuration"""
    
    spawn_rate: int = 50
    num_users: int = 500
    run_time: str = "10m"
    host: str = "http://localhost:18765"
    
    thresholds: PerformanceThresholds = field(default_factory=PerformanceThresholds)


class PerformanceReport:
    """Performance test report generator"""
    
    def __init__(self):
        self.results: Dict[str, Any] = {
            "start_time": None,
            "end_time": None,
            "total_requests": 0,
            "total_failures": 0,
            "endpoints": {},
        }
    
    def start(self):
        """Mark test start"""
        self.results["start_time"] = datetime.now().isoformat()
    
    def end(self):
        """Mark test end"""
        self.results["end_time"] = datetime.now().isoformat()
    
    def add_endpoint_stats(
        self,
        name: str,
        num_requests: int,
        num_failures: int,
        avg_response_time: float,
        min_response_time: float,
        max_response_time: float,
        p50: float,
        p95: float,
        p99: float,
    ):
        """Add endpoint statistics"""
        self.results["total_requests"] += num_requests
        self.results["total_failures"] += num_failures
        
        self.results["endpoints"][name] = {
            "num_requests": num_requests,
            "num_failures": num_failures,
            "failure_rate": (num_failures / num_requests * 100) if num_requests > 0 else 0,
            "avg_response_time_ms": round(avg_response_time, 2),
            "min_response_time_ms": round(min_response_time, 2),
            "max_response_time_ms": round(max_response_time, 2),
            "p50_ms": round(p50, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return self.results
    
    def to_json(self) -> str:
        """Convert to JSON string"""
        return json.dumps(self.results, indent=2, ensure_ascii=False)
    
    def save(self, filepath: str):
        """Save report to file"""
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(self.to_json())


def check_thresholds(
    report: PerformanceReport,
    thresholds: PerformanceThresholds
) -> List[str]:
    """Check if performance meets thresholds"""
    violations = []
    
    for endpoint, stats in report.results["endpoints"].items():
        if stats["failure_rate"] > thresholds.error_rate_max_percent:
            violations.append(
                f"{endpoint}: Failure rate {stats['failure_rate']:.2f}% exceeds "
                f"threshold {thresholds.error_rate_max_percent}%"
            )
        
        if stats["p95_ms"] > thresholds.p95_max_ms:
            violations.append(
                f"{endpoint}: P95 {stats['p95_ms']:.0f}ms exceeds "
                f"threshold {thresholds.p95_max_ms}ms"
            )
        
        if stats["p99_ms"] > thresholds.p99_max_ms:
            violations.append(
                f"{endpoint}: P99 {stats['p99_ms']:.0f}ms exceeds "
                f"threshold {thresholds.p99_max_ms}ms"
            )
    
    return violations


LOCUST_CONFIG = {
    "load_test": LoadTestConfig(),
    "stress_test": StressTestConfig(),
}


def get_locust_command(
    test_type: str = "load_test",
    host: Optional[str] = None,
    users: Optional[int] = None,
    run_time: Optional[str] = None,
) -> str:
    """Generate Locust command"""
    config = LOCUST_CONFIG.get(test_type, LoadTestConfig())
    
    host = host or config.host
    users = users or config.num_users
    run_time = run_time or config.run_time
    
    return (
        f"locust -f tests/performance/locustfile.py "
        f"--host={host} "
        f"--users={users} "
        f"--spawn-rate={config.spawn_rate} "
        f"--run-time={run_time} "
        f"--headless "
        f"--html=tests/performance/report.html "
        f"--csv=tests/performance/results"
    )


if __name__ == "__main__":
    print("PharmaIntel Performance Test Configuration")
    print("=" * 60)
    
    print("\nLoad Test Configuration:")
    config = LOCUST_CONFIG["load_test"]
    print(f"  Users: {config.num_users}")
    print(f"  Spawn Rate: {config.spawn_rate}")
    print(f"  Run Time: {config.run_time}")
    print(f"  Host: {config.host}")
    
    print("\nStress Test Configuration:")
    config = LOCUST_CONFIG["stress_test"]
    print(f"  Users: {config.num_users}")
    print(f"  Spawn Rate: {config.spawn_rate}")
    print(f"  Run Time: {config.run_time}")
    print(f"  Host: {config.host}")
    
    print("\nPerformance Thresholds:")
    thresholds = config.thresholds
    print(f"  Health Check Max: {thresholds.health_check_max_ms}ms")
    print(f"  API Endpoint Max: {thresholds.api_endpoint_max_ms}ms")
    print(f"  Error Rate Max: {thresholds.error_rate_max_percent}%")
    print(f"  P95 Max: {thresholds.p95_max_ms}ms")
    print(f"  P99 Max: {thresholds.p99_max_ms}ms")
    
    print("\n" + "=" * 60)
    print("Run Commands:")
    print("\nLoad Test:")
    print(f"  {get_locust_command('load_test')}")
    print("\nStress Test:")
    print(f"  {get_locust_command('stress_test')}")
