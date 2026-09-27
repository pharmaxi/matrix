"""
PharmaIntel 测试运行脚本
=========================

运行所有测试并生成覆盖率报告。

测试类型：
1. 单元测试 (tests/unit/)
2. 集成测试 (tests/integration/)
3. 端到端测试 (tests/e2e/)

用法：
    python scripts/run_all_tests.py
    python scripts/run_all_tests.py --unit-only
    python scripts/run_all_tests.py --coverage
"""

import sys
import os
import io

if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
import subprocess
import time
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class TestType(Enum):
    UNIT = "unit"
    INTEGRATION = "integration"
    E2E = "e2e"
    PERFORMANCE = "performance"
    LEGACY = "legacy"


@dataclass
class TestResult:
    test_type: TestType
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    duration: float = 0.0
    output: str = ""
    success: bool = True


@dataclass
class TestReport:
    timestamp: str = ""
    total_passed: int = 0
    total_failed: int = 0
    total_skipped: int = 0
    total_errors: int = 0
    total_duration: float = 0.0
    results: List[TestResult] = field(default_factory=list)
    coverage_percent: Optional[float] = None
    
    @property
    def total_tests(self) -> int:
        return self.total_passed + self.total_failed + self.total_skipped
    
    @property
    def success_rate(self) -> float:
        if self.total_tests == 0:
            return 0.0
        return (self.total_passed / self.total_tests) * 100


class TestRunner:
    def __init__(self):
        self.base_dir = Path(__file__).parent.parent
        self.tests_dir = self.base_dir / "tests"
        self.report = TestReport()
        self.report.timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        
    def run_pytest(
        self,
        test_path: str,
        extra_args: List[str] = None,
        coverage: bool = False
    ) -> TestResult:
        cmd = [
            sys.executable, "-m", "pytest",
            test_path,
            "-v",
            "--tb=short",
            "--timeout=60",
        ]
        
        if extra_args:
            cmd.extend(extra_args)
        
        if coverage:
            cmd.extend([
                "--cov=.",
                "--cov-report=term-missing",
                "--cov-report=json:coverage.json",
            ])
        
        start_time = time.time()
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
                cwd=str(self.base_dir)
            )
            
            duration = time.time() - start_time
            output = result.stdout + result.stderr
            
            passed, failed, skipped, errors = self._parse_pytest_output(output)
            
            return TestResult(
                test_type=TestType.UNIT,
                passed=passed,
                failed=failed,
                skipped=skipped,
                errors=errors,
                duration=duration,
                output=output,
                success=result.returncode == 0
            )
        except subprocess.TimeoutExpired:
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                duration=600,
                output="测试超时（600秒）",
                success=False
            )
        except Exception as e:
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                duration=0,
                output=str(e),
                success=False
            )
    
    def _parse_pytest_output(self, output: str) -> tuple:
        passed = 0
        failed = 0
        skipped = 0
        errors = 0
        
        for line in output.split("\n"):
            line = line.strip()
            if " passed" in line:
                try:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part == "passed":
                            passed = int(parts[i-1])
                        elif part == "failed":
                            failed = int(parts[i-1])
                        elif part == "skipped":
                            skipped = int(parts[i-1])
                        elif part == "error" or part == "errors":
                            errors = int(parts[i-1])
                except (ValueError, IndexError):
                    pass
                break
        
        return passed, failed, skipped, errors
    
    def run_unit_tests(self, coverage: bool = False) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行单元测试")
        print("=" * 60)
        
        unit_dir = self.tests_dir / "unit"
        if not unit_dir.exists():
            print("  ⚠️ 单元测试目录不存在")
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                output="单元测试目录不存在"
            )
        
        result = self.run_pytest(
            str(unit_dir),
            extra_args=["-x", "--ignore=tests/legacy"],
            coverage=coverage
        )
        result.test_type = TestType.UNIT
        
        print(f"  ✅ 通过: {result.passed}")
        print(f"  ❌ 失败: {result.failed}")
        print(f"  ⏭️ 跳过: {result.skipped}")
        print(f"  ⏱️ 耗时: {result.duration:.2f}秒")
        
        return result
    
    def run_integration_tests(self, coverage: bool = False) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行集成测试")
        print("=" * 60)
        
        integration_dir = self.tests_dir / "integration"
        if not integration_dir.exists():
            print("  ⚠️ 集成测试目录不存在")
            return TestResult(
                test_type=TestType.INTEGRATION,
                errors=1,
                output="集成测试目录不存在"
            )
        
        result = self.run_pytest(
            str(integration_dir),
            extra_args=["--ignore=tests/legacy"],
            coverage=coverage
        )
        result.test_type = TestType.INTEGRATION
        
        print(f"  ✅ 通过: {result.passed}")
        print(f"  ❌ 失败: {result.failed}")
        print(f"  ⏭️ 跳过: {result.skipped}")
        print(f"  ⏱️ 耗时: {result.duration:.2f}秒")
        
        return result
    
    def run_e2e_tests(self, coverage: bool = False) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行端到端测试")
        print("=" * 60)
        
        e2e_dir = self.tests_dir / "e2e"
        if not e2e_dir.exists():
            print("  ⚠️ E2E测试目录不存在")
            return TestResult(
                test_type=TestType.E2E,
                errors=1,
                output="E2E测试目录不存在"
            )
        
        result = self.run_pytest(
            str(e2e_dir),
            extra_args=["--ignore=tests/legacy"],
            coverage=coverage
        )
        result.test_type = TestType.E2E
        
        print(f"  ✅ 通过: {result.passed}")
        print(f"  ❌ 失败: {result.failed}")
        print(f"  ⏭️ 跳过: {result.skipped}")
        print(f"  ⏱️ 耗时: {result.duration:.2f}秒")
        
        return result
    
    def run_api_tests(self, coverage: bool = False) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行 API 测试")
        print("=" * 60)
        
        api_dir = self.tests_dir / "api"
        if not api_dir.exists():
            print("  ⚠️ API测试目录不存在")
            return TestResult(
                test_type=TestType.INTEGRATION,
                errors=1,
                output="API测试目录不存在"
            )
        
        result = self.run_pytest(
            str(api_dir),
            extra_args=["--ignore=tests/legacy"],
            coverage=coverage
        )
        result.test_type = TestType.INTEGRATION
        
        print(f"  ✅ 通过: {result.passed}")
        print(f"  ❌ 失败: {result.failed}")
        print(f"  ⏭️ 跳过: {result.skipped}")
        print(f"  ⏱️ 耗时: {result.duration:.2f}秒")
        
        return result
    
    def run_source_tests(self, coverage: bool = False) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行数据源测试")
        print("=" * 60)
        
        sources_dir = self.tests_dir / "sources"
        if not sources_dir.exists():
            print("  ⚠️ 数据源测试目录不存在")
            return TestResult(
                test_type=TestType.INTEGRATION,
                errors=1,
                output="数据源测试目录不存在"
            )
        
        result = self.run_pytest(
            str(sources_dir),
            extra_args=["--ignore=tests/legacy", "-m", "not slow"],
            coverage=coverage
        )
        result.test_type = TestType.INTEGRATION
        
        print(f"  ✅ 通过: {result.passed}")
        print(f"  ❌ 失败: {result.failed}")
        print(f"  ⏭️ 跳过: {result.skipped}")
        print(f"  ⏱️ 耗时: {result.duration:.2f}秒")
        
        return result
    
    def run_frontend_tests(self) -> TestResult:
        print("\n" + "=" * 60)
        print("  运行前端测试")
        print("=" * 60)
        
        frontend_dir = self.base_dir / "pharmaintel-ui"
        if not frontend_dir.exists():
            print("  ⚠️ 前端项目不存在")
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                output="前端项目不存在"
            )
        
        start_time = time.time()
        
        try:
            result = subprocess.run(
                ["npm", "run", "test:run"],
                capture_output=True,
                text=True,
                timeout=300,
                cwd=str(frontend_dir)
            )
            
            duration = time.time() - start_time
            output = result.stdout + result.stderr
            
            passed, failed, skipped, errors = self._parse_vitest_output(output)
            
            print(f"  ✅ 通过: {passed}")
            print(f"  ❌ 失败: {failed}")
            print(f"  ⏭️ 跳过: {skipped}")
            print(f"  ⏱️ 耗时: {duration:.2f}秒")
            
            return TestResult(
                test_type=TestType.UNIT,
                passed=passed,
                failed=failed,
                skipped=skipped,
                errors=errors,
                duration=duration,
                output=output,
                success=result.returncode == 0
            )
        except subprocess.TimeoutExpired:
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                duration=300,
                output="前端测试超时（300秒）",
                success=False
            )
        except FileNotFoundError:
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                output="npm 未安装或前端依赖未安装",
                success=False
            )
        except Exception as e:
            return TestResult(
                test_type=TestType.UNIT,
                errors=1,
                output=str(e),
                success=False
            )
    
    def _parse_vitest_output(self, output: str) -> tuple:
        passed = 0
        failed = 0
        skipped = 0
        errors = 0
        
        for line in output.split("\n"):
            line = line.strip()
            if "Tests" in line or "passed" in line:
                try:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if "passed" in part:
                            passed = int(parts[i-1].replace("(", ""))
                        elif "failed" in part:
                            failed = int(parts[i-1].replace("(", ""))
                        elif "skipped" in part:
                            skipped = int(parts[i-1].replace("(", ""))
                except (ValueError, IndexError):
                    pass
        
        return passed, failed, skipped, errors
    
    def generate_coverage_report(self) -> Optional[float]:
        print("\n" + "=" * 60)
        print("  生成覆盖率报告")
        print("=" * 60)
        
        coverage_file = self.base_dir / "coverage.json"
        
        if coverage_file.exists():
            try:
                with open(coverage_file, "r") as f:
                    data = json.load(f)
                
                totals = data.get("totals", {})
                percent = totals.get("percent_covered", 0)
                
                print(f"  📊 代码覆盖率: {percent:.2f}%")
                print(f"  📄 覆盖行数: {totals.get('covered_lines', 0)}/{totals.get('num_statements', 0)}")
                
                return percent
            except Exception as e:
                print(f"  ⚠️ 解析覆盖率报告失败: {e}")
                return None
        else:
            print("  ⚠️ 覆盖率报告文件不存在")
            return None
    
    def run_all_tests(
        self,
        include_unit: bool = True,
        include_integration: bool = True,
        include_e2e: bool = True,
        include_frontend: bool = True,
        coverage: bool = True
    ) -> int:
        print("=" * 60)
        print("  PharmaIntel 测试套件")
        print("=" * 60)
        print(f"  开始时间: {self.report.timestamp}")
        
        start_time = time.time()
        
        if include_unit:
            result = self.run_unit_tests(coverage=coverage)
            self.report.results.append(result)
            self.report.total_passed += result.passed
            self.report.total_failed += result.failed
            self.report.total_skipped += result.skipped
            self.report.total_errors += result.errors
        
        if include_integration:
            result = self.run_integration_tests(coverage=False)
            self.report.results.append(result)
            self.report.total_passed += result.passed
            self.report.total_failed += result.failed
            self.report.total_skipped += result.skipped
            self.report.total_errors += result.errors
        
        if include_e2e:
            result = self.run_e2e_tests(coverage=False)
            self.report.results.append(result)
            self.report.total_passed += result.passed
            self.report.total_failed += result.failed
            self.report.total_skipped += result.skipped
            self.report.total_errors += result.errors
        
        result = self.run_api_tests(coverage=False)
        self.report.results.append(result)
        self.report.total_passed += result.passed
        self.report.total_failed += result.failed
        self.report.total_skipped += result.skipped
        self.report.total_errors += result.errors
        
        result = self.run_source_tests(coverage=False)
        self.report.results.append(result)
        self.report.total_passed += result.passed
        self.report.total_failed += result.failed
        self.report.total_skipped += result.skipped
        self.report.total_errors += result.errors
        
        if include_frontend:
            result = self.run_frontend_tests()
            self.report.results.append(result)
            self.report.total_passed += result.passed
            self.report.total_failed += result.failed
            self.report.total_skipped += result.skipped
            self.report.total_errors += result.errors
        
        if coverage:
            self.report.coverage_percent = self.generate_coverage_report()
        
        self.report.total_duration = time.time() - start_time
        
        self._print_summary()
        self._save_report()
        
        if self.report.total_failed > 0 or self.report.total_errors > 0:
            return 1
        return 0
    
    def _print_summary(self):
        print("\n" + "=" * 60)
        print("  测试结果汇总")
        print("=" * 60)
        
        print(f"\n  📊 测试统计:")
        print(f"     ✅ 通过: {self.report.total_passed}")
        print(f"     ❌ 失败: {self.report.total_failed}")
        print(f"     ⏭️ 跳过: {self.report.total_skipped}")
        print(f"     ⚠️ 错误: {self.report.total_errors}")
        print(f"     📝 总计: {self.report.total_tests}")
        print(f"     📈 成功率: {self.report.success_rate:.1f}%")
        
        if self.report.coverage_percent is not None:
            print(f"     📊 覆盖率: {self.report.coverage_percent:.1f}%")
        
        print(f"\n  ⏱️ 总耗时: {self.report.total_duration:.2f}秒")
        
        if self.report.total_failed == 0 and self.report.total_errors == 0:
            print("\n  🎉 所有测试通过！")
        else:
            print(f"\n  ⚠️ 有 {self.report.total_failed} 个测试失败，{self.report.total_errors} 个错误")
    
    def _save_report(self):
        report_path = self.base_dir / "output" / "test_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        
        report_data = {
            "timestamp": self.report.timestamp,
            "summary": {
                "total_passed": self.report.total_passed,
                "total_failed": self.report.total_failed,
                "total_skipped": self.report.total_skipped,
                "total_errors": self.report.total_errors,
                "total_tests": self.report.total_tests,
                "success_rate": self.report.success_rate,
                "total_duration": self.report.total_duration,
                "coverage_percent": self.report.coverage_percent
            },
            "results": [
                {
                    "test_type": r.test_type.value,
                    "passed": r.passed,
                    "failed": r.failed,
                    "skipped": r.skipped,
                    "errors": r.errors,
                    "duration": r.duration,
                    "success": r.success
                }
                for r in self.report.results
            ]
        }
        
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        print(f"\n  📄 测试报告已保存: {report_path}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="PharmaIntel 测试运行脚本")
    parser.add_argument("--unit-only", action="store_true", help="只运行单元测试")
    parser.add_argument("--no-coverage", action="store_true", help="不生成覆盖率报告")
    parser.add_argument("--no-frontend", action="store_true", help="不运行前端测试")
    parser.add_argument("--no-e2e", action="store_true", help="不运行E2E测试")
    
    args = parser.parse_args()
    
    runner = TestRunner()
    
    if args.unit_only:
        exit_code = runner.run_all_tests(
            include_integration=False,
            include_e2e=False,
            include_frontend=False,
            coverage=not args.no_coverage
        )
    else:
        exit_code = runner.run_all_tests(
            include_e2e=not args.no_e2e,
            include_frontend=not args.no_frontend,
            coverage=not args.no_coverage
        )
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
