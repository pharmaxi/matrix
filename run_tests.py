"""
PharmaIntel 测试执行脚本

功能:
1. 运行所有测试并收集结果
2. 生成 HTML 测试报告
3. 列出所有发现的缺陷
4. 生成覆盖率报告

使用方法:
    python run_tests.py                    # 运行所有测试
    python run_tests.py --unit             # 仅运行单元测试
    python run_tests.py --integration      # 仅运行集成测试
    python run_tests.py --e2e              # 仅运行E2E测试
    python run_tests.py --coverage         # 生成覆盖率报告
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


class TestRunner:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.results_dir = project_root / "test_results"
        self.results_dir.mkdir(exist_ok=True)
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.defects: List[Dict] = []
        self.test_results: Dict = {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "errors": 0,
            "duration": 0,
        }

    def run_tests(
        self,
        test_type: str = "all",
        coverage: bool = False,
        verbose: bool = True,
    ) -> Dict:
        test_commands = {
            "all": ["tests/"],
            "unit": ["tests/unit/"],
            "integration": ["tests/integration/", "tests/api/", "tests/sources/"],
            "e2e": ["tests/e2e/"],
            "api": ["tests/api/"],
            "sources": ["tests/sources/"],
            "performance": ["tests/performance/"],
        }

        test_paths = test_commands.get(test_type, test_commands["all"])

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            *test_paths,
            "-v" if verbose else "",
            "--tb=short",
            f"--json-report --json-report-file={self.results_dir / 'test_results.json'}",
        ]

        cmd = [c for c in cmd if c]

        if coverage:
            cmd.extend([
                f"--cov=.",
                f"--cov-report=html:{self.results_dir / 'coverage_html'}",
                f"--cov-report=json:{self.results_dir / 'coverage.json'}",
            ])

        print(f"\n{'='*60}")
        print(f"Running {test_type} tests...")
        print(f"Command: {' '.join(cmd)}")
        print(f"{'='*60}\n")

        start_time = datetime.now()

        try:
            result = subprocess.run(
                cmd,
                cwd=self.project_root,
                capture_output=True,
                text=True,
                timeout=3600,
            )
            return_code = result.returncode
            stdout = result.stdout
            stderr = result.stderr
        except subprocess.TimeoutExpired:
            return_code = -1
            stdout = ""
            stderr = "Test execution timed out after 1 hour"
        except Exception as e:
            return_code = -1
            stdout = ""
            stderr = str(e)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        self.test_results["duration"] = duration

        self._parse_test_output(stdout, stderr, return_code)

        return {
            "return_code": return_code,
            "stdout": stdout,
            "stderr": stderr,
            "duration": duration,
        }

    def _parse_test_output(self, stdout: str, stderr: str, return_code: int):
        results_file = self.results_dir / "test_results.json"
        if results_file.exists():
            try:
                with open(results_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    summary = data.get("summary", {})
                    self.test_results["total"] = summary.get("total", 0)
                    self.test_results["passed"] = summary.get("passed", 0)
                    self.test_results["failed"] = summary.get("failed", 0)
                    self.test_results["skipped"] = summary.get("skipped", 0)

                for test in data.get("tests", []):
                    if test.get("outcome") == "failed":
                        self.defects.append({
                            "test_name": test.get("nodeid", "unknown"),
                            "error": test.get("call", {}).get("crash", {}).get("message", ""),
                            "details": test.get("call", {}).get("traceback", ""),
                        })
            except Exception as e:
                print(f"Warning: Could not parse test results JSON: {e}")

        if "FAILED" in stdout or return_code != 0:
            lines = stdout.split("\n")
            for line in lines:
                if "FAILED" in line:
                    self._extract_defect_from_line(line)

    def _extract_defect_from_line(self, line: str):
        parts = line.split()
        for part in parts:
            if "FAILED" in part:
                test_name = part.replace("FAILED", "").strip()
                if test_name and test_name not in [d["test_name"] for d in self.defects]:
                    self.defects.append({
                        "test_name": test_name,
                        "error": "Test failed",
                        "details": "",
                    })

    def generate_html_report(self) -> Path:
        report_path = self.results_dir / f"test_report_{self.timestamp}.html"

        pass_rate = (
            self.test_results["passed"] / self.test_results["total"] * 100
            if self.test_results["total"] > 0
            else 0
        )

        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PharmaIntel 测试报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        .header {{
            text-align: center;
            color: white;
            padding: 30px 0;
        }}
        .header h1 {{
            font-size: 2.5em;
            margin-bottom: 10px;
        }}
        .header .timestamp {{
            opacity: 0.8;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }}
        .stat-card {{
            text-align: center;
            padding: 20px;
            border-radius: 12px;
            background: #f8f9fa;
        }}
        .stat-card.passed {{ background: #d4edda; }}
        .stat-card.failed {{ background: #f8d7da; }}
        .stat-card.skipped {{ background: #fff3cd; }}
        .stat-card.total {{ background: #cce5ff; }}
        .stat-value {{
            font-size: 2.5em;
            font-weight: bold;
            color: #333;
        }}
        .stat-label {{
            color: #666;
            margin-top: 5px;
        }}
        .progress-bar {{
            height: 30px;
            background: #e9ecef;
            border-radius: 15px;
            overflow: hidden;
            margin: 20px 0;
        }}
        .progress-fill {{
            height: 100%;
            background: linear-gradient(90deg, #28a745, #20c997);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
            transition: width 0.5s ease;
        }}
        .section-title {{
            font-size: 1.5em;
            color: #333;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid #667eea;
        }}
        .defect-list {{
            list-style: none;
        }}
        .defect-item {{
            background: #fff5f5;
            border-left: 4px solid #dc3545;
            padding: 15px;
            margin-bottom: 10px;
            border-radius: 0 8px 8px 0;
        }}
        .defect-name {{
            font-weight: bold;
            color: #dc3545;
            margin-bottom: 5px;
        }}
        .defect-error {{
            color: #666;
            font-family: monospace;
            font-size: 0.9em;
        }}
        .no-defects {{
            text-align: center;
            padding: 40px;
            color: #28a745;
            font-size: 1.2em;
        }}
        .summary-table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
        }}
        .summary-table th,
        .summary-table td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #e9ecef;
        }}
        .summary-table th {{
            background: #f8f9fa;
            font-weight: 600;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.85em;
            font-weight: 500;
        }}
        .badge-success {{ background: #d4edda; color: #155724; }}
        .badge-danger {{ background: #f8d7da; color: #721c24; }}
        .badge-warning {{ background: #fff3cd; color: #856404; }}
        .footer {{
            text-align: center;
            color: white;
            opacity: 0.8;
            padding: 20px 0;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🧪 PharmaIntel 测试报告</h1>
            <p class="timestamp">生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
        </div>

        <div class="card">
            <h2 class="section-title">📊 测试概览</h2>
            <div class="stats-grid">
                <div class="stat-card total">
                    <div class="stat-value">{self.test_results['total']}</div>
                    <div class="stat-label">总用例数</div>
                </div>
                <div class="stat-card passed">
                    <div class="stat-value">{self.test_results['passed']}</div>
                    <div class="stat-label">通过</div>
                </div>
                <div class="stat-card failed">
                    <div class="stat-value">{self.test_results['failed']}</div>
                    <div class="stat-label">失败</div>
                </div>
                <div class="stat-card skipped">
                    <div class="stat-value">{self.test_results['skipped']}</div>
                    <div class="stat-label">跳过</div>
                </div>
            </div>
            <div class="progress-bar">
                <div class="progress-fill" style="width: {pass_rate}%;">
                    通过率: {pass_rate:.1f}%
                </div>
            </div>
            <table class="summary-table">
                <tr>
                    <th>执行时间</th>
                    <td>{self.test_results['duration']:.2f} 秒</td>
                </tr>
                <tr>
                    <th>测试状态</th>
                    <td>
                        <span class="badge {'badge-success' if self.test_results['failed'] == 0 else 'badge-danger'}">
                            {'✅ 全部通过' if self.test_results['failed'] == 0 else '❌ 存在失败'}
                        </span>
                    </td>
                </tr>
            </table>
        </div>

        <div class="card">
            <h2 class="section-title">🐛 缺陷列表</h2>
            {self._generate_defects_html()}
        </div>

        <div class="card">
            <h2 class="section-title">📋 测试详情</h2>
            <p>详细的测试结果请查看: <code>test_results/test_results.json</code></p>
            <p>覆盖率报告请查看: <code>test_results/coverage_html/index.html</code></p>
        </div>

        <div class="footer">
            <p>PharmaIntel 测试团队 | 自动化测试报告</p>
        </div>
    </div>
</body>
</html>"""

        with open(report_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        return report_path

    def _generate_defects_html(self) -> str:
        if not self.defects:
            return '<div class="no-defects">🎉 没有发现缺陷！所有测试均已通过。</div>'

        html = '<ul class="defect-list">'
        for i, defect in enumerate(self.defects, 1):
            html += f"""
                <li class="defect-item">
                    <div class="defect-name">缺陷 #{i}: {defect['test_name']}</div>
                    <div class="defect-error">{defect['error']}</div>
                </li>
            """
        html += "</ul>"
        return html

    def generate_defect_report(self) -> Path:
        report_path = self.results_dir / f"defects_{self.timestamp}.json"

        defect_data = {
            "generated_at": datetime.now().isoformat(),
            "total_defects": len(self.defects),
            "defects": self.defects,
        }

        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(defect_data, f, indent=2, ensure_ascii=False)

        return report_path

    def print_summary(self):
        print("\n" + "=" * 60)
        print("📊 测试执行摘要")
        print("=" * 60)
        print(f"总用例数: {self.test_results['total']}")
        print(f"通过: {self.test_results['passed']}")
        print(f"失败: {self.test_results['failed']}")
        print(f"跳过: {self.test_results['skipped']}")
        print(f"执行时间: {self.test_results['duration']:.2f} 秒")

        if self.test_results["total"] > 0:
            pass_rate = self.test_results["passed"] / self.test_results["total"] * 100
            print(f"通过率: {pass_rate:.1f}%")

        if self.defects:
            print(f"\n🐛 发现 {len(self.defects)} 个缺陷:")
            for i, defect in enumerate(self.defects, 1):
                print(f"  {i}. {defect['test_name']}")
        else:
            print("\n✅ 没有发现缺陷！")

        print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="PharmaIntel 测试执行脚本")
    parser.add_argument(
        "--type",
        choices=["all", "unit", "integration", "e2e", "api", "sources", "performance"],
        default="all",
        help="测试类型 (default: all)",
    )
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="生成覆盖率报告",
    )
    parser.add_argument(
        "--no-verbose",
        action="store_true",
        help="减少输出",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="test_results",
        help="输出目录",
    )

    args = parser.parse_args()

    project_root = Path(__file__).parent

    runner = TestRunner(project_root)

    runner.run_tests(
        test_type=args.type,
        coverage=args.coverage,
        verbose=not args.no_verbose,
    )

    report_path = runner.generate_html_report()
    defect_path = runner.generate_defect_report()

    runner.print_summary()

    print(f"\n📄 HTML 报告: {report_path}")
    print(f"📄 缺陷报告: {defect_path}")

    if args.coverage:
        coverage_path = project_root / "test_results" / "coverage_html" / "index.html"
        print(f"📄 覆盖率报告: {coverage_path}")

    return 0 if runner.test_results["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
