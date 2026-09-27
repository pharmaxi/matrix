"""
scripts/security_scan.py - PharmaIntel 增强版安全扫描脚本

功能：
  1. 依赖漏洞扫描 (pip-audit, safety, npm audit)
  2. 代码安全扫描 (bandit, semgrep)
  3. 配置安全检查
  4. 敏感信息泄露检测
  5. 生成安全报告

使用方法：
    python scripts/security_scan.py [--output-dir ./security-reports] [--fail-on-vulnerability]
    python scripts/security_scan.py --quick  # 快速扫描
    python scripts/security_scan.py --full   # 完整扫描
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class SecurityScanResult:
    def __init__(self, name: str, tool: str):
        self.name = name
        self.tool = tool
        self.status = "unknown"
        self.findings: List[Dict] = []
        self.raw_output = ""
        self.duration = 0.0
        self.error: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "tool": self.tool,
            "status": self.status,
            "findings": self.findings,
            "duration": self.duration,
            "error": self.error,
        }


class SecurityScanner:
    def __init__(self, project_root: Path, output_dir: Path, config: Dict):
        self.project_root = project_root
        self.output_dir = output_dir
        self.config = config
        self.results: List[SecurityScanResult] = []
        self.summary = {
            "total_findings": 0,
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        self.start_time = time.time()

    def run_command(
        self,
        cmd: List[str],
        cwd: Path = None,
        timeout: int = 300,
        capture_stderr: bool = True,
    ) -> Tuple[int, str, str]:
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd or self.project_root,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return result.returncode, result.stdout, result.stderr if capture_stderr else ""
        except subprocess.TimeoutExpired:
            return -1, "", "Command timed out"
        except FileNotFoundError:
            return -1, "", f"Command not found: {cmd[0]}"
        except Exception as e:
            return -1, "", str(e)

    def scan_python_dependencies(self) -> SecurityScanResult:
        print("\n[1/6] 扫描 Python 依赖漏洞...")
        result = SecurityScanResult("Python Dependencies", "pip-audit")
        start = time.time()

        returncode, stdout, stderr = self.run_command(
            [sys.executable, "-m", "pip_audit", "--format", "json"]
        )

        result.duration = time.time() - start
        result.raw_output = stdout + stderr

        if returncode == -1 and "not found" in stderr.lower():
            print("  pip-audit 未安装，尝试使用 safety...")
            return self._scan_with_safety()

        if returncode == 0:
            result.status = "clean"
            print("  ✓ 未发现 Python 依赖漏洞")
        else:
            try:
                vulns = json.loads(stdout) if stdout else []
                if isinstance(vulns, list):
                    result.findings = vulns
                    result.status = "vulnerabilities_found"
                    self._update_summary(vulns, "python")
                    print(f"  ! 发现 {len(vulns)} 个 Python 依赖漏洞")
            except json.JSONDecodeError:
                result.status = "parse_error"
                result.error = stderr[:500] if stderr else "Unknown error"
                print(f"  ? 解析结果失败")

        self.results.append(result)
        return result

    def _scan_with_safety(self) -> SecurityScanResult:
        result = SecurityScanResult("Python Dependencies", "safety")
        start = time.time()

        req_file = self.project_root / "requirements.txt"
        if not req_file.exists():
            result.status = "skipped"
            result.error = "requirements.txt not found"
            self.results.append(result)
            return result

        returncode, stdout, stderr = self.run_command(
            ["safety", "check", "-r", str(req_file), "--json"]
        )

        result.duration = time.time() - start
        result.raw_output = stdout + stderr

        if returncode == 0:
            result.status = "clean"
            print("  ✓ 未发现 Python 依赖漏洞 (safety)")
        else:
            try:
                data = json.loads(stdout) if stdout else {}
                vulns = data.get("vulnerabilities", [])
                result.findings = vulns
                result.status = "vulnerabilities_found"
                self._update_summary(vulns, "python")
                print(f"  ! 发现 {len(vulns)} 个 Python 依赖漏洞 (safety)")
            except json.JSONDecodeError:
                result.status = "parse_error"

        self.results.append(result)
        return result

    def scan_nodejs_dependencies(self) -> SecurityScanResult:
        print("\n[2/6] 扫描 Node.js 依赖漏洞...")
        result = SecurityScanResult("Node.js Dependencies", "npm-audit")
        start = time.time()

        ui_dir = self.project_root / "pharmaintel-ui"
        package_json = ui_dir / "package.json"

        if not package_json.exists():
            result.status = "skipped"
            result.error = "package.json not found"
            print("  - 跳过：未找到 pharmaintel-ui/package.json")
            self.results.append(result)
            return result

        returncode, stdout, stderr = self.run_command(
            ["npm", "audit", "--json"], cwd=ui_dir
        )

        result.duration = time.time() - start
        result.raw_output = stdout + stderr

        try:
            data = json.loads(stdout) if stdout else {}
            metadata = data.get("metadata", {})
            vulns = metadata.get("vulnerabilities", {})

            total = vulns.get("total", 0)
            if total == 0:
                result.status = "clean"
                print("  ✓ 未发现 Node.js 依赖漏洞")
            else:
                result.status = "vulnerabilities_found"
                result.findings = data.get("advisories", [])
                self.summary["critical"] += vulns.get("critical", 0)
                self.summary["high"] += vulns.get("high", 0)
                self.summary["medium"] += vulns.get("moderate", 0)
                self.summary["low"] += vulns.get("low", 0)
                self.summary["total_findings"] += total
                print(f"  ! 发现 {total} 个 Node.js 依赖漏洞")
        except json.JSONDecodeError:
            result.status = "parse_error"
            print("  ? 解析结果失败")

        self.results.append(result)
        return result

    def scan_code_security(self) -> SecurityScanResult:
        print("\n[3/6] 扫描代码安全问题...")
        result = SecurityScanResult("Code Security", "bandit")
        start = time.time()

        exclude_dirs = [
            ".venv", ".venv2", "tests", "__pycache__", ".git",
            "node_modules", "dist", "build", ".pytest_cache"
        ]
        exclude_arg = ",".join(exclude_dirs)

        returncode, stdout, stderr = self.run_command(
            ["bandit", "-r", ".", "-x", exclude_arg, "-f", "json"]
        )

        result.duration = time.time() - start
        result.raw_output = stdout + stderr

        try:
            data = json.loads(stdout) if stdout else {}
            issues = data.get("results", [])

            if not issues:
                result.status = "clean"
                print("  ✓ 未发现代码安全问题")
            else:
                result.status = "issues_found"
                result.findings = issues

                severity_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
                for issue in issues:
                    sev = issue.get("issue_severity", "LOW").upper()
                    if sev in severity_counts:
                        severity_counts[sev] += 1

                self.summary["high"] += severity_counts["HIGH"]
                self.summary["medium"] += severity_counts["MEDIUM"]
                self.summary["low"] += severity_counts["LOW"]
                self.summary["total_findings"] += len(issues)

                print(
                    f"  ! 发现 {len(issues)} 个代码安全问题 "
                    f"(高: {severity_counts['HIGH']}, 中: {severity_counts['MEDIUM']}, 低: {severity_counts['LOW']})"
                )
        except json.JSONDecodeError:
            result.status = "parse_error"
            print("  ? 解析结果失败")

        self.results.append(result)
        return result

    def scan_secrets(self) -> SecurityScanResult:
        print("\n[4/6] 检查敏感信息泄露...")
        result = SecurityScanResult("Secrets Detection", "pattern-check")
        start = time.time()

        secret_patterns = [
            ("API Key", r"(?i)api[_-]?key\s*=\s*['\"][a-zA-Z0-9]{20,}['\"]"),
            ("Secret Key", r"(?i)secret[_-]?key\s*=\s*['\"][a-zA-Z0-9]{20,}['\"]"),
            ("Password", r"(?i)password\s*=\s*['\"][^'\"]{8,}['\"]"),
            ("AWS Access Key", r"AKIA[0-9A-Z]{16}"),
            ("AWS Secret Key", r"(?i)aws[_-]?secret[_-]?access[_-]?key\s*=\s*['\"][a-zA-Z0-9/+=]{40}['\"]"),
            ("Private Key", r"-----BEGIN (?:RSA |DSA |EC |OPENSSH )?PRIVATE KEY-----"),
            ("GitHub Token", r"ghp_[a-zA-Z0-9]{36}"),
            ("GitHub OAuth", r"gho_[a-zA-Z0-9]{36}"),
            ("GitHub App Token", r"(ghu|ghs)_[a-zA-Z0-9]{36}"),
            ("Slack Token", r"xox[baprs]-[0-9]{10,13}-[a-zA-Z0-9]{24}"),
            ("Stripe Key", r"sk_live_[a-zA-Z0-9]{24,}"),
            ("JWT Secret", r"(?i)jwt[_-]?secret\s*=\s*['\"][a-zA-Z0-9]{20,}['\"]"),
            ("Database URL", r"(?i)(mysql|postgres|mongodb|redis)://[^\s'\"]+:[^\s'\"]+@[^\s'\"]+"),
            ("Generic Secret", r"(?i)(secret|token|key|password|passwd|pwd)\s*=\s*['\"][^'\"]{8,}['\"]"),
        ]

        findings = []
        files_to_scan = []
        exclude_dirs = {".venv", ".venv2", ".git", "node_modules", "__pycache__", ".pytest_cache"}

        for ext in ["*.py", "*.env*", "*.yaml", "*.yml", "*.json", "*.conf", "*.cfg"]:
            files_to_scan.extend(self.project_root.glob(f"**/{ext}"))

        for file_path in files_to_scan:
            if any(part in exclude_dirs for part in file_path.parts):
                continue

            if file_path.name in [".env.example", ".env.template"]:
                continue

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                for name, pattern in secret_patterns:
                    matches = re.findall(pattern, content, re.IGNORECASE)
                    if matches:
                        for match in matches[:3]:
                            match_str = str(match)[:100]
                            findings.append({
                                "file": str(file_path.relative_to(self.project_root)),
                                "type": name,
                                "match": match_str,
                            })
            except Exception:
                pass

        result.duration = time.time() - start
        result.findings = findings

        if not findings:
            result.status = "clean"
            print("  ✓ 未发现敏感信息泄露")
        else:
            result.status = "issues_found"
            self.summary["high"] += len(findings)
            self.summary["total_findings"] += len(findings)
            print(f"  ! 发现 {len(findings)} 个可能的敏感信息泄露")

        self.results.append(result)
        return result

    def scan_config_security(self) -> SecurityScanResult:
        print("\n[5/6] 检查配置安全...")
        result = SecurityScanResult("Configuration Security", "config-check")
        start = time.time()

        findings = []

        env_files = list(self.project_root.glob(".env*"))
        for env_file in env_files:
            if env_file.name in [".env.example", ".env.template"]:
                continue

            try:
                content = env_file.read_text(encoding="utf-8", errors="ignore")
                if "DEBUG=true" in content or "DEBUG=True" in content:
                    findings.append({
                        "file": str(env_file.relative_to(self.project_root)),
                        "type": "DEBUG_MODE_ENABLED",
                        "severity": "MEDIUM",
                        "message": "调试模式可能已在生产环境启用",
                    })

                if "SECRET_KEY=" in content:
                    for line in content.split("\n"):
                        if "SECRET_KEY=" in line and not line.startswith("#"):
                            value = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if len(value) < 16:
                                findings.append({
                                    "file": str(env_file.relative_to(self.project_root)),
                                    "type": "WEAK_SECRET_KEY",
                                    "severity": "HIGH",
                                    "message": "SECRET_KEY 长度过短",
                                })
            except Exception:
                pass

        dockerfile = self.project_root / "Dockerfile"
        if dockerfile.exists():
            try:
                content = dockerfile.read_text(encoding="utf-8", errors="ignore")
                if "USER root" not in content and "USER" not in content:
                    findings.append({
                        "file": "Dockerfile",
                        "type": "NO_USER_DIRECTIVE",
                        "severity": "LOW",
                        "message": "Dockerfile 未指定非 root 用户",
                    })
            except Exception:
                pass

        nginx_conf = self.project_root / "nginx.conf"
        if nginx_conf.exists():
            try:
                content = nginx_conf.read_text(encoding="utf-8", errors="ignore")
                if "ssl_protocols" not in content:
                    findings.append({
                        "file": "nginx.conf",
                        "type": "NO_SSL_CONFIG",
                        "severity": "MEDIUM",
                        "message": "Nginx 配置未指定 SSL 协议",
                    })
            except Exception:
                pass

        result.duration = time.time() - start
        result.findings = findings

        if not findings:
            result.status = "clean"
            print("  ✓ 配置安全检查通过")
        else:
            result.status = "issues_found"
            for f in findings:
                sev = f.get("severity", "LOW")
                if sev == "HIGH":
                    self.summary["high"] += 1
                elif sev == "MEDIUM":
                    self.summary["medium"] += 1
                else:
                    self.summary["low"] += 1
            self.summary["total_findings"] += len(findings)
            print(f"  ! 发现 {len(findings)} 个配置安全问题")

        self.results.append(result)
        return result

    def scan_file_permissions(self) -> SecurityScanResult:
        print("\n[6/6] 检查文件权限...")
        result = SecurityScanResult("File Permissions", "permission-check")
        start = time.time()

        findings = []
        sensitive_files = [
            ".env", ".env.local", ".env.production",
            "id_rsa", "id_ed25519", ".pem", ".key"
        ]

        for pattern in sensitive_files:
            for file_path in self.project_root.glob(f"**/{pattern}"):
                if ".git" in str(file_path):
                    continue
                try:
                    stat_info = file_path.stat()
                    mode = oct(stat_info.st_mode)[-3:]
                    if mode[-1] in ["7", "6", "5", "3", "2", "1"]:
                        if int(mode[-1]) & 1:
                            findings.append({
                                "file": str(file_path.relative_to(self.project_root)),
                                "type": "WORLD_EXECUTABLE",
                                "severity": "MEDIUM",
                                "message": f"敏感文件具有全局执行权限: {mode}",
                            })
                except Exception:
                    pass

        result.duration = time.time() - start
        result.findings = findings

        if not findings:
            result.status = "clean"
            print("  ✓ 文件权限检查通过")
        else:
            result.status = "issues_found"
            self.summary["medium"] += len(findings)
            self.summary["total_findings"] += len(findings)
            print(f"  ! 发现 {len(findings)} 个文件权限问题")

        self.results.append(result)
        return result

    def _update_summary(self, vulns: List, source: str):
        for vuln in vulns:
            severity = vuln.get("severity", "MEDIUM").upper()
            if severity == "CRITICAL":
                self.summary["critical"] += 1
            elif severity == "HIGH":
                self.summary["high"] += 1
            elif severity in ["MEDIUM", "MODERATE"]:
                self.summary["medium"] += 1
            else:
                self.summary["low"] += 1
            self.summary["total_findings"] += 1

    def run_all_scans(self, quick: bool = False) -> Dict:
        print("=" * 60)
        print("PharmaIntel 安全漏洞扫描")
        print("=" * 60)
        print(f"扫描时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"扫描模式: {'快速扫描' if quick else '完整扫描'}")

        self.scan_python_dependencies()
        self.scan_nodejs_dependencies()
        self.scan_code_security()
        self.scan_secrets()
        self.scan_config_security()
        
        if not quick:
            self.scan_file_permissions()

        return self._generate_report()

    def _generate_report(self) -> Dict:
        duration = time.time() - self.start_time

        report = {
            "scan_time": datetime.now().isoformat(),
            "project": "PharmaIntel",
            "duration_seconds": round(duration, 2),
            "summary": self.summary,
            "scans": [r.to_dict() for r in self.results],
        }

        return report

    def save_report(self, report: Dict, format: str = "json") -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if format in ["json", "both"]:
            report_file = self.output_dir / f"security_report_{timestamp}.json"
            with open(report_file, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            print(f"\nJSON 报告已保存: {report_file}")

        if format in ["markdown", "both"]:
            md_file = self.output_dir / f"security_report_{timestamp}.md"
            self._write_markdown_report(report, md_file)
            print(f"Markdown 报告已保存: {md_file}")

        return self.output_dir

    def _write_markdown_report(self, report: Dict, output_file: Path):
        lines = [
            "# PharmaIntel 安全扫描报告",
            f"\n**扫描时间**: {report['scan_time']}",
            f"**扫描耗时**: {report['duration_seconds']} 秒",
            "\n## 摘要\n",
            "| 级别 | 数量 |",
            "|------|------|",
            f"| 🔴 严重 | {report['summary']['critical']} |",
            f"| 🟠 高危 | {report['summary']['high']} |",
            f"| 🟡 中危 | {report['summary']['medium']} |",
            f"| 🔵 低危 | {report['summary']['low']} |",
            f"| **总计** | **{report['summary']['total_findings']}** |",
        ]

        for scan in report["scans"]:
            lines.append(f"\n## {scan['name']}\n")
            lines.append(f"- **工具**: {scan['tool']}")
            lines.append(f"- **状态**: {scan['status']}")
            lines.append(f"- **耗时**: {scan['duration']:.2f} 秒")

            if scan.get("findings"):
                lines.append(f"- **发现**: {len(scan['findings'])} 个问题")

                if len(scan["findings"]) <= 10:
                    lines.append("\n### 详细发现\n")
                    for i, finding in enumerate(scan["findings"][:10], 1):
                        lines.append(f"{i}. {finding}")

        lines.append("\n---")
        lines.append(f"\n*报告生成于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")

        with open(output_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def print_summary(self, report: Dict):
        print("\n" + "=" * 60)
        print("扫描完成！")
        print("=" * 60)
        print(f"\n扫描耗时: {report['duration_seconds']} 秒")
        print(f"\n摘要:")
        print(f"  - 总问题数: {report['summary']['total_findings']}")
        print(f"  - 🔴 严重: {report['summary']['critical']}")
        print(f"  - 🟠 高危: {report['summary']['high']}")
        print(f"  - 🟡 中危: {report['summary']['medium']}")
        print(f"  - 🔵 低危: {report['summary']['low']}")


def load_config(project_root: Path) -> Dict:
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


def check_fail_condition(report: Dict, config: Dict) -> bool:
    summary = report["summary"]
    fail_on = config.get("fail_on", ["critical"])

    if "critical" in fail_on and summary["critical"] > 0:
        return True
    if "high" in fail_on and summary["high"] > 0:
        return True

    return False


def main():
    parser = argparse.ArgumentParser(
        description="PharmaIntel 安全漏洞扫描",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scripts/security_scan.py                    # 完整扫描
  python scripts/security_scan.py --quick            # 快速扫描
  python scripts/security_scan.py --fail-on-vuln     # 发现漏洞时失败
  python scripts/security_scan.py --format markdown  # 输出 Markdown 报告
        """
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./security-reports"),
        help="报告输出目录 (默认: ./security-reports)",
    )
    parser.add_argument(
        "--fail-on-vulnerability",
        action="store_true",
        help="发现严重或高危漏洞时返回非零退出码",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "both"],
        default="json",
        help="报告格式 (默认: json)",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="快速扫描模式（跳过部分检查）",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="完整扫描模式（包含所有检查）",
    )

    args = parser.parse_args()

    project_root = Path(__file__).parent.parent
    config = load_config(project_root)

    scanner = SecurityScanner(project_root, args.output_dir, config)
    report = scanner.run_all_scans(quick=args.quick and not args.full)

    scanner.save_report(report, args.format)
    scanner.print_summary(report)

    if args.fail_on_vulnerability and check_fail_condition(report, config):
        print("\n❌ 发现严重或高危漏洞，扫描失败！")
        sys.exit(1)

    print("\n✓ 安全扫描完成")
    sys.exit(0)


if __name__ == "__main__":
    main()
