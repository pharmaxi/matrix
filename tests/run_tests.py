"""
Test runner script for PharmaIntel

Usage:
    python tests/run_tests.py                    # Run all tests
    python tests/run_tests.py --unit             # Run only unit tests
    python tests/run_tests.py --integration      # Run only integration tests
    python tests/run_tests.py --coverage         # Run with coverage report
    python tests/run_tests.py --fast             # Skip slow tests
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def run_command(cmd: list, cwd: str = None) -> int:
    """Run a command and return exit code."""
    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=cwd)
    return result.returncode


def run_tests(
    test_type: str = "all",
    coverage: bool = False,
    verbose: bool = True,
    failfast: bool = False,
    markers: str = None,
    extra_args: list = None,
) -> int:
    """Run pytest with specified options."""
    
    base_dir = Path(__file__).parent.parent
    
    cmd = ["pytest", str(base_dir / "tests")]
    
    if verbose:
        cmd.append("-v")
    
    if failfast:
        cmd.append("-x")
    
    if coverage:
        cmd.extend([
            "--cov=.",
            "--cov-report=term-missing",
            "--cov-report=html:htmlcov",
            "--cov-report=xml:coverage.xml",
        ])
    
    if markers:
        cmd.extend(["-m", markers])
    elif test_type == "unit":
        cmd.extend(["-m", "unit"])
    elif test_type == "integration":
        cmd.extend(["-m", "integration"])
    elif test_type == "fast":
        cmd.extend(["-m", "not slow"])
    elif test_type == "security":
        cmd.extend(["-m", "security"])
    
    if extra_args:
        cmd.extend(extra_args)
    
    return run_command(cmd, str(base_dir))


def run_performance_tests(host: str = "http://localhost:18765") -> int:
    """Run Locust performance tests."""
    base_dir = Path(__file__).parent.parent
    
    cmd = [
        "locust",
        "-f", str(base_dir / "tests" / "performance" / "locustfile.py"),
        "--host", host,
        "--headless",
        "--users", "10",
        "--spawn-rate", "5",
        "--run-time", "1m",
        "--html", str(base_dir / "tests" / "performance" / "report.html"),
    ]
    
    return run_command(cmd, str(base_dir))


def main():
    parser = argparse.ArgumentParser(
        description="PharmaIntel Test Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python tests/run_tests.py                    # Run all tests
    python tests/run_tests.py --unit             # Run only unit tests
    python tests/run_tests.py --integration      # Run only integration tests
    python tests/run_tests.py --coverage         # Run with coverage report
    python tests/run_tests.py --fast             # Skip slow tests
    python tests/run_tests.py -k "cache"         # Run tests matching "cache"
    python tests/run_tests.py --performance      # Run performance tests
        """
    )
    
    parser.add_argument(
        "--unit",
        action="store_true",
        help="Run only unit tests"
    )
    
    parser.add_argument(
        "--integration",
        action="store_true",
        help="Run only integration tests"
    )
    
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip slow tests"
    )
    
    parser.add_argument(
        "--security",
        action="store_true",
        help="Run only security tests"
    )
    
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Generate coverage report"
    )
    
    parser.add_argument(
        "--performance",
        action="store_true",
        help="Run performance tests (requires running server)"
    )
    
    parser.add_argument(
        "--host",
        default="http://localhost:18765",
        help="Host for performance tests"
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose output"
    )
    
    parser.add_argument(
        "-x", "--failfast",
        action="store_true",
        help="Stop on first failure"
    )
    
    parser.add_argument(
        "-k", "--keyword",
        help="Run tests matching keyword"
    )
    
    parser.add_argument(
        "-m", "--marker",
        help="Run tests with marker"
    )
    
    parser.add_argument(
        "extra_args",
        nargs="*",
        help="Extra arguments to pass to pytest"
    )
    
    args = parser.parse_args()
    
    if args.performance:
        return run_performance_tests(args.host)
    
    test_type = "all"
    if args.unit:
        test_type = "unit"
    elif args.integration:
        test_type = "integration"
    elif args.fast:
        test_type = "fast"
    elif args.security:
        test_type = "security"
    
    markers = args.marker
    if args.keyword:
        if markers:
            markers = f"{markers} and {args.keyword}"
        else:
            extra = ["-k", args.keyword]
            if args.extra_args:
                args.extra_args.extend(extra)
            else:
                args.extra_args = extra
    
    return run_tests(
        test_type=test_type,
        coverage=args.coverage,
        verbose=args.verbose,
        failfast=args.failfast,
        markers=markers,
        extra_args=args.extra_args,
    )


if __name__ == "__main__":
    sys.exit(main())
