"""
security-scan.py - PharmaIntel 安全漏洞扫描脚本

功能：
- Python 依赖漏洞扫描 (pip-audit)
- Node.js 依赖漏洞扫描 (npm audit)
- 代码安全扫描 (bandit)
- 生成安全报告

使用方法：
    python security-scan.py [--output-dir ./security-reports] [--fail-on-vulnerability]
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


class SecurityScanner:
    def __init__(self, project_root: Path, output_dir: Path, config: dict):
        self.project_root = project_root
        self.output_dir = output_dir
        self.config = config
        self.results = {
            "scan_time": datetime.now().isoformat(),
            "project": "PharmaIntel",
            "scans": {},
            "summary": {
                "total_vulnerabilities": 0,
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
            },
        }

    def run_command(
        self, cmd: list[str], cwd: Path = None, timeout: int = 300
    ) -> tuple[int, str, str]:
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd or self.project_root,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "Command timed out"
        except FileNotFoundError:
            return -1, "", f"Command not found: {cmd[0]}"
        except Exception as e:
            return -1, "", str(e)

    def scan_python_dependencies(self) -> dict:
        print("\n[1/4] 扫描 Python 依赖漏洞...")
        scan_result = {
            "tool": "pip-audit",
            "status": "unknown",
            "vulnerabilities": [],
            "raw_output": "",
        }

        returncode, stdout, stderr = self.run_command(
            [sys.executable, "-m", "pip_audit", "--format", "json"]
        )

        if returncode == -1 and "not found" in stderr.lower():
            print("  pip-audit 未安装，尝试使用 safety...")
            return self._scan_with_safety()

        scan_result["raw_output"] = stdout + stderr

        if returncode == 0:
            scan_result["status"] = "clean"
            print("  ✓ 未发现 Python 依赖漏洞")
        else:
            try:
                vulns = json.loads(stdout) if stdout else []
                if isinstance(vulns, list):
                    scan_result["vulnerabilities"] = vulns
                    scan_result["status"] = "vulnerabilities_found"
                    self._update_summary(vulns, "python")
                    print(f"  ! 发现 {len(vulns)} 个 Python 依赖漏洞")
            except json.JSONDecodeError:
                scan_result["status"] = "parse_error"
                print(f"  ? 解析结果失败: {stderr[:200]}")

        return scan_result

    def _scan_with_safety(self) -> dict:
        scan_result = {
            "tool": "safety",
            "status": "unknown",
            "vulnerabilities": [],
            "raw_output": "",
        }

        req_file = self.project_root / "requirements.txt"
        if not req_file.exists():
            scan_result["status"] = "skipped"
            scan_result["raw_output"] = "requirements.txt not found"
            return scan_result

        returncode, stdout, stderr = self.run_command(
            ["safety", "check", "-r", str(req_file), "--json"]
        )

        scan_result["raw_output"] = stdout + stderr

        if returncode == 0:
            scan_result["status"] = "clean"
            print("  ✓ 未发现 Python 依赖漏洞 (safety)")
        else:
            try:
                data = json.loads(stdout) if stdout else {}
                vulns = data.get("vulnerabilities", [])
                scan_result["vulnerabilities"] = vulns
                scan_result["status"] = "vulnerabilities_found"
                self._update_summary(vulns, "python")
                print(f"  ! 发现 {len(vulns)} 个 Python 依赖漏洞 (safety)")
            except json.JSONDecodeError:
                scan_result["status"] = "parse_error"

        return scan_result

    def scan_nodejs_dependencies(self) -> dict:
        print("\n[2/4] 扫描 Node.js 依赖漏洞...")
        scan_result = {
            "tool": "npm-audit",
            "status": "unknown",
            "vulnerabilities": [],
            "raw_output": "",
        }

        ui_dir = self.project_root / "pharmaintel-ui"
        package_json = ui_dir / "package.json"

        if not package_json.exists():
            scan_result["status"] = "skipped"
            scan_result["raw_output"] = "package.json not found in pharmaintel-ui"
            print("  - 跳过：未找到 pharmaintel-ui/package.json")
            return scan_result

        returncode, stdout, stderr = self.run_command(
            ["npm", "audit", "--json"], cwd=ui_dir
        )

        scan_result["raw_output"] = stdout + stderr

        try:
            data = json.loads(stdout) if stdout else {}
            metadata = data.get("metadata", {})
            vulns = metadata.get("vulnerabilities", {})

            total = vulns.get("total", 0)
            if total == 0:
                scan_result["status"] = "clean"
                print("  ✓ 未发现 Node.js 依赖漏洞")
            else:
                scan_result["status"] = "vulnerabilities_found"
                scan_result["vulnerabilities"] = data.get("advisories", [])
                self.results["summary"]["critical"] += vulns.get("critical", 0)
                self.results["summary"]["high"] += vulns.get("high", 0)
                self.results["summary"]["medium"] += vulns.get("moderate", 0)
                self.results["summary"]["low"] += vulns.get("low", 0)
                self.results["summary"]["total_vulnerabilities"] += total
                print(f"  ! 发现 {total} 个 Node.js 依赖漏洞")
        except json.JSONDecodeError:
            scan_result["status"] = "parse_error"
            print(f"  ? 解析结果失败")

        return scan_result

    def scan_code_security(self) -> dict:
        print("\n[3/4] 扫描代码安全问题...")
        scan_result = {
            "tool": "bandit",
            "status": "unknown",
            "issues": [],
            "raw_output": "",
        }

        exclude_dirs = [
            ".venv",
            ".venv2",
            "tests",
            "__pycache__",
            ".git",
            "node_modules",
            "dist",
            "build",
        ]
        exclude_arg = ",".join(exclude_dirs)

        returncode, stdout, stderr = self.run_command(
            ["bandit", "-r", ".", "-x", exclude_arg, "-f", "json"]
        )

        scan_result["raw_output"] = stdout + stderr

        try:
            data = json.loads(stdout) if stdout else {}
            issues = data.get("results", [])

            if not issues:
                scan_result["status"] = "clean"
                print("  ✓ 未发现代码安全问题")
            else:
                scan_result["status"] = "issues_found"
                scan_result["issues"] = issues

                severity_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
                for issue in issues:
                    sev = issue.get("issue_severity", "LOW").upper()
                    if sev in severity_counts:
                        severity_counts[sev] += 1

                self.results["summary"]["high"] += severity_counts["HIGH"]
                self.results["summary"]["medium"] += severity_counts["MEDIUM"]
                self.results["summary"]["low"] += severity_counts["LOW"]
                self.results["summary"]["total_vulnerabilities"] += len(issues)

                print(
                    f"  ! 发现 {len(issues)} 个代码安全问题 "
                    f"(高: {severity_counts['HIGH']}, 中: {severity_counts['MEDIUM']}, 低: {severity_counts['LOW']})"
                )
        except json.JSONDecodeError:
            scan_result["status"] = "parse_error"
            print(f"  ? 解析结果失败")

        return scan_result

    def check_secrets(self) -> dict:
        print("\n[4/4] 检查敏感信息泄露...")
        scan_result = {
            "tool": "pattern-check",
            "status": "unknown",
            "findings": [],
        }

        secret_patterns = [
            ("API Key", r"api[_-]?key\s*=\s*['\"][a-zA-Z0-9]{20,}['\"]"),
            ("Secret Key", r"secret[_-]?key\s*=\s*['\"][a-zA-Z0-9]{20,}['\"]"),
            ("Password", r"password\s*=\s*['\"][^'\"]+['\"]"),
            ("AWS Key", r"AKIA[0-9A-Z]{16}"),
            ("Private Key", r"-----BEGIN (?:RSA |DSA |EC |OPENSSH )?PRIVATE KEY-----"),
        ]

        findings = []
        py_files = list(self.project_root.glob("**/*.py")) + list(
            self.project_root.glob("**/*.env*")
        )
        exclude_dirs = {".venv", ".venv2", ".git", "node_modules", "__pycache__"}

        import re

        for py_file in py_files:
            if any(part in exclude_dirs for part in py_file.parts):
                continue

            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                for name, pattern in secret_patterns:
                    matches = re.findall(pattern, content, re.IGNORECASE)
                    if matches:
                        for match in matches[:3]:
                            findings.append(
                                {
                                    "file": str(py_file.relative_to(self.project_root)),
                                    "type": name,
                                    "match": match[:50] + "..." if len(match) > 50 else match,
                                }
                            )
            except Exception:
                pass

        scan_result["findings"] = findings

        if not findings:
            scan_result["status"] = "clean"
            print("  ✓ 未发现敏感信息泄露")
        else:
            scan_result["status"] = "issues_found"
            print(f"  ! 发现 {len(findings)} 个可能的敏感信息泄露")

        return scan_result

    def _update_summary(self, vulns: list, source: str):
        for vuln in vulns:
            severity = vuln.get("severity", "MEDIUM").upper()
            if severity == "CRITICAL":
                self.results["summary"]["critical"] += 1
            elif severity == "HIGH":
                self.results["summary"]["high"] += 1
            elif severity == "MEDIUM" or severity == "MODERATE":
                self.results["summary"]["medium"] += 1
            else:
                self.results["summary"]["low"] += 1
            self.results["summary"]["total_vulnerabilities"] += 1

    def run_all_scans(self) -> dict:
        print("=" * 60)
        print("PharmaIntel 安全漏洞扫描")
        print("=" * 60)

        self.results["scans"]["python_dependencies"] = self.scan_python_dependencies()
        self.results["scans"]["nodejs_dependencies"] = self.scan_nodejs_dependencies()
        self.results["scans"]["code_security"] = self.scan_code_security()
        self.results["scans"]["secrets_check"] = self.check_secrets()

        return self.results

    def generate_report(self, results: dict) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = self.output_dir / f"security_report_{timestamp}.json"

        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        print(f"\n{'=' * 60}")
        print("扫描完成！")
        print(f"{'=' * 60}")
        print(f"\n报告已保存: {report_file}")
        print(f"\n摘要:")
        print(f"  - 总漏洞数: {results['summary']['total_vulnerabilities']}")
        print(f"  - 严重: {results['summary']['critical']}")
        print(f"  - 高危: {results['summary']['high']}")
        print(f"  - 中危: {results['summary']['medium']}")
        print(f"  - 低危: {results['summary']['low']}")

        return report_file

    def print_markdown_report(self, results: dict):
        print(f"\n{'=' * 60}")
        print("安全扫描报告 (Markdown)")
        print("=" * 60)

        md_lines = [
            "# PharmaIntel 安全扫描报告",
            f"\n**扫描时间**: {results['scan_time']}",
            "\n## 摘要\n",
            "| 级别 | 数量 |",
            "|------|------|",
            f"| 严重 | {results['summary']['critical']} |",
            f"| 高危 | {results['summary']['high']} |",
            f"| 中危 | {results['summary']['medium']} |",
            f"| 低危 | {results['summary']['low']} |",
            f"| **总计** | **{results['summary']['total_vulnerabilities']}** |",
        ]

        for scan_name, scan_data in results["scans"].items():
            md_lines.append(f"\n## {scan_name.replace('_', ' ').title()}\n")
            md_lines.append(f"- **工具**: {scan_data.get('tool', 'N/A')}")
            md_lines.append(f"- **状态**: {scan_data.get('status', 'N/A')}")

            vulns = scan_data.get("vulnerabilities", []) or scan_data.get("issues", []) or scan_data.get("findings", [])
            if vulns:
                md_lines.append(f"- **发现**: {len(vulns)} 个问题")

        print("\n".join(md_lines))


def load_config(project_root: Path) -> dict:
    config_file = project_root / ".security.yml"
    default_config = {
        "ignore": {"cve": [], "severity": []},
        "thresholds": {"max_critical": 0, "max_high": 5, "max_medium": 10},
        "fail_on": ["critical", "high"],
    }

    if not config_file.exists():
        return default_config

    try:
        import yaml

        with open(config_file, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
            return {**default_config, **config}
    except ImportError:
        print("警告: PyYAML 未安装，使用默认配置")
        return default_config
    except Exception as e:
        print(f"警告: 无法加载配置文件: {e}")
        return default_config


def check_fail_condition(results: dict, config: dict) -> bool:
    summary = results["summary"]
    fail_on = config.get("fail_on", ["critical"])

    if "critical" in fail_on and summary["critical"] > 0:
        return True
    if "high" in fail_on and summary["high"] > 0:
        return True

    return False


def main():
    parser = argparse.ArgumentParser(description="PharmaIntel 安全漏洞扫描")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./security-reports"),
        help="报告输出目录",
    )
    parser.add_argument(
        "--fail-on-vulnerability",
        action="store_true",
        help="发现漏洞时返回非零退出码",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "both"],
        default="json",
        help="报告格式",
    )

    args = parser.parse_args()

    project_root = Path(__file__).parent
    config = load_config(project_root)

    scanner = SecurityScanner(project_root, args.output_dir, config)
    results = scanner.run_all_scans()

    if args.format in ["json", "both"]:
        scanner.generate_report(results)

    if args.format in ["markdown", "both"]:
        scanner.print_markdown_report(results)

    if args.fail_on_vulnerability and check_fail_condition(results, config):
        print("\n❌ 发现严重或高危漏洞，扫描失败！")
        sys.exit(1)

    print("\n✓ 安全扫描完成")
    sys.exit(0)


if __name__ == "__main__":
    main()
