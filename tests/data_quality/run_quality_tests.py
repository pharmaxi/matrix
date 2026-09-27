"""
tests/data_quality/run_quality_tests.py
==================== 【数据质量测试执行入口】====================
提供测试套件编排和执行功能，包括：
  - 连接测试套件
  - 抽取测试套件
  - 转换测试套件
  - 加载测试套件
  - 质量检测测试套件

【设计原则】
  ✅ 支持命令行参数配置
  ✅ 支持选择性执行测试套件
  ✅ 自动生成多格式报告
  ✅ 支持作为模块导入调用
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from tests.data_quality.report_generator import QualityReportGenerator
from tests.data_quality.quality_metrics import DataQualityAssessor


def run_connection_tests(verbose: bool = False) -> Dict[str, Any]:
    """
    运行所有连接测试。

    Args:
        verbose: 是否启用详细输出

    Returns:
        测试结果字典
    """
    pytest_args = [
        "tests/data_quality/test_connection_api.py",
        "tests/data_quality/test_connection_web.py",
        "tests/data_quality/test_connection_pdf.py",
        "-v" if verbose else "-q",
        "--tb=short",
        "-m", "connection",
    ]

    start_time = datetime.now()
    exit_code = pytest.main(pytest_args)
    end_time = datetime.now()

    return {
        "suite": "connection",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": (end_time - start_time).total_seconds(),
    }


def run_extraction_tests(verbose: bool = False) -> Dict[str, Any]:
    """
    运行所有抽取测试。

    Args:
        verbose: 是否启用详细输出

    Returns:
        测试结果字典
    """
    pytest_args = [
        "tests/data_quality/test_extraction_fda.py",
        "tests/data_quality/test_extraction_ema.py",
        "tests/data_quality/test_extraction_cde.py",
        "tests/data_quality/test_extraction_others.py",
        "-v" if verbose else "-q",
        "--tb=short",
        "-m", "extraction",
    ]

    start_time = datetime.now()
    exit_code = pytest.main(pytest_args)
    end_time = datetime.now()

    return {
        "suite": "extraction",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": (end_time - start_time).total_seconds(),
    }


def run_transformation_tests(verbose: bool = False) -> Dict[str, Any]:
    """
    运行所有转换测试。

    Args:
        verbose: 是否启用详细输出

    Returns:
        测试结果字典
    """
    pytest_args = [
        "tests/data_quality/test_transformation.py",
        "-v" if verbose else "-q",
        "--tb=short",
        "-m", "transformation",
    ]

    start_time = datetime.now()
    exit_code = pytest.main(pytest_args)
    end_time = datetime.now()

    return {
        "suite": "transformation",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": (end_time - start_time).total_seconds(),
    }


def run_loading_tests(verbose: bool = False) -> Dict[str, Any]:
    """
    运行所有加载测试。

    Args:
        verbose: 是否启用详细输出

    Returns:
        测试结果字典
    """
    pytest_args = [
        "tests/data_quality/test_loading.py",
        "-v" if verbose else "-q",
        "--tb=short",
        "-m", "loading",
    ]

    start_time = datetime.now()
    exit_code = pytest.main(pytest_args)
    end_time = datetime.now()

    return {
        "suite": "loading",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": (end_time - start_time).total_seconds(),
    }


def run_quality_tests(verbose: bool = False) -> Dict[str, Any]:
    """
    运行所有质量检测测试。

    Args:
        verbose: 是否启用详细输出

    Returns:
        测试结果字典
    """
    pytest_args = [
        "tests/data_quality/test_missing_detection.py",
        "tests/data_quality/test_anomaly_detection.py",
        "tests/data_quality/test_timeliness.py",
        "-v" if verbose else "-q",
        "--tb=short",
        "-m", "quality",
    ]

    start_time = datetime.now()
    exit_code = pytest.main(pytest_args)
    end_time = datetime.now()

    return {
        "suite": "quality",
        "status": "passed" if exit_code == 0 else "failed",
        "exit_code": exit_code,
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": (end_time - start_time).total_seconds(),
    }


def aggregate_results(results_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    汇总所有测试结果。

    Args:
        results_list: 测试结果列表

    Returns:
        汇总后的结果字典
    """
    total_suites = len(results_list)
    passed_suites = sum(1 for r in results_list if r.get("status") == "passed")
    failed_suites = total_suites - passed_suites

    total_duration = sum(r.get("duration_seconds", 0) for r in results_list)

    return {
        "total_suites": total_suites,
        "passed_suites": passed_suites,
        "failed_suites": failed_suites,
        "total_duration_seconds": round(total_duration, 2),
        "suite_results": results_list,
        "overall_status": "passed" if failed_suites == 0 else "failed",
    }


def calculate_pass_rate(results: Dict[str, Any]) -> float:
    """
    计算通过率。

    Args:
        results: 汇总后的测试结果

    Returns:
        通过率（0.0 - 1.0）
    """
    total = results.get("total_suites", 0)
    passed = results.get("passed_suites", 0)

    if total == 0:
        return 0.0

    return round(passed / total, 4)


def identify_issues(results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    识别问题。

    Args:
        results: 汇总后的测试结果

    Returns:
        问题列表
    """
    issues = []

    for suite_result in results.get("suite_results", []):
        if suite_result.get("status") == "failed":
            issues.append({
                "type": "测试套件失败",
                "suite": suite_result.get("suite", "未知"),
                "description": f"测试套件 '{suite_result.get('suite')}' 执行失败，退出码: {suite_result.get('exit_code')}",
                "severity": "high",
                "duration": suite_result.get("duration_seconds", 0),
            })

    return issues


def calculate_quality_scores(results: Dict[str, Any]) -> Dict[str, float]:
    """
    计算各维度质量得分。

    Args:
        results: 汇总后的测试结果

    Returns:
        各维度质量得分字典
    """
    scores = {}

    suite_mapping = {
        "connection": "连接性",
        "extraction": "抽取能力",
        "transformation": "转换能力",
        "loading": "加载能力",
        "quality": "数据质量",
    }

    for suite_result in results.get("suite_results", []):
        suite_name = suite_result.get("suite", "")
        dimension_name = suite_mapping.get(suite_name, suite_name)

        if suite_result.get("status") == "passed":
            scores[dimension_name] = 1.0
        else:
            exit_code = suite_result.get("exit_code", 1)
            scores[dimension_name] = max(0.0, 1.0 - (exit_code * 0.1))

    return scores


def calculate_overall_quality_score(scores: Dict[str, float]) -> float:
    """
    计算综合质量得分。

    Args:
        scores: 各维度质量得分

    Returns:
        综合质量得分（0.0 - 1.0）
    """
    if not scores:
        return 0.0

    weights = {
        "连接性": 0.15,
        "抽取能力": 0.25,
        "转换能力": 0.20,
        "加载能力": 0.15,
        "数据质量": 0.25,
    }

    total_weight = 0.0
    weighted_sum = 0.0

    for dimension, score in scores.items():
        weight = weights.get(dimension, 0.1)
        weighted_sum += score * weight
        total_weight += weight

    if total_weight == 0:
        return 0.0

    return round(weighted_sum / total_weight, 4)


def run_all_tests(
    verbose: bool = False,
    skip_connection: bool = False,
    skip_extraction: bool = False,
    skip_transformation: bool = False,
    skip_loading: bool = False,
    skip_quality: bool = False,
) -> Dict[str, Any]:
    """
    运行所有测试套件（供外部调用）。

    Args:
        verbose: 是否启用详细输出
        skip_connection: 是否跳过连接测试
        skip_extraction: 是否跳过抽取测试
        skip_transformation: 是否跳过转换测试
        skip_loading: 是否跳过加载测试
        skip_quality: 是否跳过质量检测测试

    Returns:
        完整的测试结果字典
    """
    results_list: List[Dict[str, Any]] = []

    if not skip_connection:
        print("正在运行连接测试...")
        results_list.append(run_connection_tests(verbose))

    if not skip_extraction:
        print("正在运行抽取测试...")
        results_list.append(run_extraction_tests(verbose))

    if not skip_transformation:
        print("正在运行转换测试...")
        results_list.append(run_transformation_tests(verbose))

    if not skip_loading:
        print("正在运行加载测试...")
        results_list.append(run_loading_tests(verbose))

    if not skip_quality:
        print("正在运行质量检测测试...")
        results_list.append(run_quality_tests(verbose))

    aggregated = aggregate_results(results_list)
    pass_rate = calculate_pass_rate(aggregated)
    issues = identify_issues(aggregated)
    scores = calculate_quality_scores(aggregated)
    overall_score = calculate_overall_quality_score(scores)

    return {
        "summary": {
            "total_tests": aggregated["total_suites"],
            "passed": aggregated["passed_suites"],
            "failed": aggregated["failed_suites"],
            "pass_rate": pass_rate,
            "total_duration_seconds": aggregated["total_duration_seconds"],
        },
        "scores": scores,
        "overall_score": overall_score,
        "issues": issues,
        "details": aggregated["suite_results"],
        "executed_at": datetime.now().isoformat(),
    }


def print_summary(results: Dict[str, Any]) -> None:
    """
    打印测试摘要。

    Args:
        results: 测试结果字典
    """
    summary = results.get("summary", {})
    scores = results.get("scores", {})
    issues = results.get("issues", [])

    print("\n" + "=" * 60)
    print("📊 数据质量测试报告摘要")
    print("=" * 60)

    print(f"\n📈 测试统计:")
    print(f"   总测试套件: {summary.get('total_tests', 0)}")
    print(f"   通过: {summary.get('passed', 0)}")
    print(f"   失败: {summary.get('failed', 0)}")
    print(f"   通过率: {summary.get('pass_rate', 0):.1%}")
    print(f"   总耗时: {summary.get('total_duration_seconds', 0):.2f} 秒")

    print(f"\n🎯 质量评分:")
    for dimension, score in scores.items():
        status = "✅" if score >= 0.9 else "❌"
        print(f"   {status} {dimension}: {score:.1%}")

    print(f"\n📊 综合得分: {results.get('overall_score', 0):.1%}")

    if issues:
        print(f"\n⚠️ 发现问题 ({len(issues)} 个):")
        for issue in issues:
            print(f"   - [{issue.get('severity', 'unknown').upper()}] {issue.get('description', '')}")
    else:
        print(f"\n✅ 无问题发现")

    print("\n" + "=" * 60)


def main() -> int:
    """
    主函数入口。

    Returns:
        退出码（0 表示成功，非 0 表示失败）
    """
    parser = argparse.ArgumentParser(
        description="数据质量测试执行入口",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m tests.data_quality.run_quality_tests
  python -m tests.data_quality.run_quality_tests --verbose
  python -m tests.data_quality.run_quality_tests --skip-connection --format json
  python -m tests.data_quality.run_quality_tests --output-dir ./reports --format all
        """
    )

    parser.add_argument(
        "--output-dir",
        type=str,
        default="output/data_quality_reports",
        help="报告输出目录 (默认: output/data_quality_reports)"
    )

    parser.add_argument(
        "--format",
        type=str,
        choices=["json", "html", "md", "all"],
        default="all",
        help="报告格式: json, html, md, all (默认: all)"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="启用详细输出"
    )

    parser.add_argument(
        "--skip-connection",
        action="store_true",
        help="跳过连接测试"
    )

    parser.add_argument(
        "--skip-extraction",
        action="store_true",
        help="跳过抽取测试"
    )

    parser.add_argument(
        "--skip-transformation",
        action="store_true",
        help="跳过转换测试"
    )

    parser.add_argument(
        "--skip-loading",
        action="store_true",
        help="跳过加载测试"
    )

    parser.add_argument(
        "--skip-quality",
        action="store_true",
        help="跳过质量检测测试"
    )

    args = parser.parse_args()

    print("=" * 60)
    print("🚀 开始执行数据质量测试")
    print("=" * 60)
    print(f"输出目录: {args.output_dir}")
    print(f"报告格式: {args.format}")
    print(f"详细模式: {'是' if args.verbose else '否'}")
    print()

    results = run_all_tests(
        verbose=args.verbose,
        skip_connection=args.skip_connection,
        skip_extraction=args.skip_extraction,
        skip_transformation=args.skip_transformation,
        skip_loading=args.skip_loading,
        skip_quality=args.skip_quality,
    )

    output_dir = Path(args.output_dir)
    report_generator = QualityReportGenerator(output_dir)

    print("\n📝 生成测试报告...")

    if args.format == "json":
        report_path = report_generator.generate_json_report(results)
        print(f"   JSON 报告: {report_path}")
    elif args.format == "html":
        report_path = report_generator.generate_html_report(results)
        print(f"   HTML 报告: {report_path}")
    elif args.format == "md":
        report_path = report_generator.generate_markdown_report(results)
        print(f"   Markdown 报告: {report_path}")
    else:
        report_paths = report_generator.generate_all_formats(results)
        for fmt, path in report_paths.items():
            print(f"   {fmt.upper()} 报告: {path}")

    print_summary(results)

    exit_code = 0 if results.get("overall_score", 0) >= 0.9 else 1

    if exit_code == 0:
        print("✅ 测试全部通过！")
    else:
        print("❌ 测试存在失败，请检查报告详情。")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
