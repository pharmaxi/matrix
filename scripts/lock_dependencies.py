"""
PharmaIntel 依赖锁定脚本
=========================

管理依赖版本锁定和安全检查。

功能：
1. 生成 requirements.lock 文件
2. 验证依赖版本一致性
3. 检查依赖安全漏洞
4. 检查过期依赖

用法：
    python scripts/lock_dependencies.py [--check] [--security] [--outdated]
"""

import sys
import os
import subprocess
import json
import argparse
import time
import re
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime


class CheckStatus(Enum):
    OK = "ok"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class DependencyInfo:
    name: str
    required_version: str
    installed_version: Optional[str] = None
    latest_version: Optional[str] = None
    is_outdated: bool = False
    vulnerabilities: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class CheckResult:
    status: CheckStatus
    message: str
    details: Dict[str, Any] = field(default_factory=dict)


class DependencyLocker:
    """依赖锁定和检查工具"""
    
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.requirements_file = base_dir / "requirements.txt"
        self.lock_file = base_dir / "requirements.lock"
        self.dependencies: Dict[str, DependencyInfo] = {}
        self.results: List[CheckResult] = []
    
    def add_result(self, result: CheckResult):
        self.results.append(result)
    
    def parse_requirements(self) -> Dict[str, str]:
        """解析 requirements.txt 文件"""
        if not self.requirements_file.exists():
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message="requirements.txt 文件不存在",
                details={"path": str(self.requirements_file)}
            ))
            return {}
        
        requirements = {}
        
        with open(self.requirements_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                if ">=" in line:
                    name, version = line.split(">=")
                    name = name.strip()
                    version = f">={version.strip()}"
                elif "==" in line:
                    name, version = line.split("==")
                    name = name.strip()
                    version = f"=={version.strip()}"
                elif "<" in line and ">" not in line:
                    name, version = line.split("<")
                    name = name.strip()
                    version = f"<{version.strip()}"
                else:
                    name = line.split("[")[0].strip()
                    version = "*"
                
                requirements[name.lower().replace("-", "_")] = version
        
        return requirements
    
    def get_installed_packages(self) -> Dict[str, str]:
        """获取已安装的包及其版本"""
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "list", "--format=json"],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode == 0:
                packages = json.loads(result.stdout)
                return {pkg["name"].lower().replace("-", "_"): pkg["version"] for pkg in packages}
            else:
                self.add_result(CheckResult(
                    status=CheckStatus.ERROR,
                    message="无法获取已安装的包列表",
                    details={"error": result.stderr}
                ))
                return {}
        except subprocess.TimeoutExpired:
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message="获取已安装包超时",
                details={}
            ))
            return {}
        except json.JSONDecodeError as e:
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message=f"解析 pip list 输出失败: {e}",
                details={}
            ))
            return {}
    
    def generate_lock_file(self) -> bool:
        """生成 requirements.lock 文件"""
        print("\n[生成依赖锁定文件]")
        print("-" * 50)
        
        requirements = self.parse_requirements()
        installed = self.get_installed_packages()
        
        if not requirements:
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message="无法解析 requirements.txt",
                details={}
            ))
            return False
        
        lock_data = {
            "generated_at": datetime.now().isoformat(),
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "platform": sys.platform,
            "packages": []
        }
        
        missing_packages = []
        
        for name, required_version in requirements.items():
            installed_version = installed.get(name)
            
            if installed_version:
                lock_data["packages"].append({
                    "name": name,
                    "required_version": required_version,
                    "installed_version": installed_version,
                    "locked": f"{name}=={installed_version}"
                })
            else:
                missing_packages.append(name)
        
        if missing_packages:
            self.add_result(CheckResult(
                status=CheckStatus.WARNING,
                message=f"有 {len(missing_packages)} 个依赖未安装",
                details={"missing": missing_packages}
            ))
        
        lock_data["packages"].sort(key=lambda x: x["name"])
        
        with open(self.lock_file, "w", encoding="utf-8") as f:
            json.dump(lock_data, f, ensure_ascii=False, indent=2)
        
        self.add_result(CheckResult(
            status=CheckStatus.OK,
            message=f"已生成 {self.lock_file.name}，包含 {len(lock_data['packages'])} 个依赖",
            details={"path": str(self.lock_file), "count": len(lock_data["packages"])}
        ))
        
        with open(self.lock_file.with_suffix(".txt"), "w", encoding="utf-8") as f:
            f.write(f"# PharmaIntel 依赖锁定文件\n")
            f.write(f"# 生成时间: {lock_data['generated_at']}\n")
            f.write(f"# Python 版本: {lock_data['python_version']}\n")
            f.write(f"# 平台: {lock_data['platform']}\n\n")
            
            for pkg in lock_data["packages"]:
                f.write(f"{pkg['locked']}\n")
        
        print(f"  ✅ 已生成: {self.lock_file}")
        print(f"  ✅ 已生成: {self.lock_file.with_suffix('.txt')}")
        
        return True
    
    def check_version_consistency(self) -> bool:
        """检查依赖版本一致性"""
        print("\n[检查依赖版本一致性]")
        print("-" * 50)
        
        requirements = self.parse_requirements()
        installed = self.get_installed_packages()
        
        if not self.lock_file.exists():
            self.add_result(CheckResult(
                status=CheckStatus.WARNING,
                message="requirements.lock 不存在，请先运行生成命令",
                details={}
            ))
            print("  ⚠️ requirements.lock 不存在")
            return False
        
        try:
            with open(self.lock_file, "r", encoding="utf-8") as f:
                lock_data = json.load(f)
        except json.JSONDecodeError:
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message="requirements.lock 格式无效",
                details={}
            ))
            return False
        
        locked_packages = {pkg["name"]: pkg["installed_version"] for pkg in lock_data.get("packages", [])}
        
        mismatches = []
        missing = []
        extra = []
        
        for name, required_version in requirements.items():
            installed_version = installed.get(name)
            locked_version = locked_packages.get(name)
            
            if not installed_version:
                missing.append(name)
            elif locked_version and installed_version != locked_version:
                mismatches.append({
                    "name": name,
                    "locked": locked_version,
                    "installed": installed_version
                })
        
        for name in installed:
            if name not in requirements:
                extra.append(name)
        
        if missing:
            self.add_result(CheckResult(
                status=CheckStatus.ERROR,
                message=f"有 {len(missing)} 个依赖未安装",
                details={"missing": missing}
            ))
            print(f"  ❌ 未安装依赖: {', '.join(missing[:5])}{'...' if len(missing) > 5 else ''}")
        
        if mismatches:
            self.add_result(CheckResult(
                status=CheckStatus.WARNING,
                message=f"有 {len(mismatches)} 个依赖版本与锁定文件不一致",
                details={"mismatches": mismatches}
            ))
            print(f"  ⚠️ 版本不一致:")
            for m in mismatches[:5]:
                print(f"      - {m['name']}: 锁定 {m['locked']} vs 安装 {m['installed']}")
        
        if not missing and not mismatches:
            self.add_result(CheckResult(
                status=CheckStatus.OK,
                message="所有依赖版本一致",
                details={}
            ))
            print(f"  ✅ 所有依赖版本一致")
        
        return len(missing) == 0 and len(mismatches) == 0
    
    def check_security_vulnerabilities(self) -> bool:
        """检查依赖安全漏洞"""
        print("\n[检查依赖安全漏洞]")
        print("-" * 50)
        
        vulnerabilities = []
        
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip_audit", "--format=json"],
                capture_output=True,
                text=True,
                timeout=120
            )
            
            if result.returncode == 0 and result.stdout:
                try:
                    audit_data = json.loads(result.stdout)
                    for pkg in audit_data.get("packages", []):
                        for vuln in pkg.get("vulns", []):
                            vulnerabilities.append({
                                "package": pkg.get("name"),
                                "version": pkg.get("version"),
                                "id": vuln.get("id"),
                                "description": vuln.get("description", "")[:100],
                                "severity": vuln.get("severity", "unknown"),
                                "fix_versions": vuln.get("fix_versions", [])
                            })
                except json.JSONDecodeError:
                    pass
        except FileNotFoundError:
            print("  ⚠️ pip-audit 未安装，跳过安全检查")
            self.add_result(CheckResult(
                status=CheckStatus.WARNING,
                message="pip-audit 未安装",
                details={"hint": "请运行: pip install pip-audit"}
            ))
            return True
        except subprocess.TimeoutExpired:
            print("  ⚠️ 安全检查超时")
            self.add_result(CheckResult(
                status=CheckStatus.WARNING,
                message="安全检查超时",
                details={}
            ))
            return True
        
        if vulnerabilities:
            critical = [v for v in vulnerabilities if v.get("severity") == "critical"]
            high = [v for v in vulnerabilities if v.get("severity") == "high"]
            medium = [v for v in vulnerabilities if v.get("severity") == "medium"]
            low = [v for v in vulnerabilities if v.get("severity") in ["low", "unknown"]]
            
            if critical:
                self.add_result(CheckResult(
                    status=CheckStatus.ERROR,
                    message=f"发现 {len(critical)} 个严重安全漏洞",
                    details={"vulnerabilities": critical}
                ))
                print(f"  ❌ 严重漏洞: {len(critical)} 个")
            
            if high:
                self.add_result(CheckResult(
                    status=CheckStatus.ERROR,
                    message=f"发现 {len(high)} 个高危安全漏洞",
                    details={"vulnerabilities": high}
                ))
                print(f"  ❌ 高危漏洞: {len(high)} 个")
            
            if medium:
                self.add_result(CheckResult(
                    status=CheckStatus.WARNING,
                    message=f"发现 {len(medium)} 个中危安全漏洞",
                    details={"vulnerabilities": medium}
                ))
                print(f"  ⚠️ 中危漏洞: {len(medium)} 个")
            
            if low:
                self.add_result(CheckResult(
                    status=CheckStatus.WARNING,
                    message=f"发现 {len(low)} 个低危安全漏洞",
                    details={"vulnerabilities": low}
                ))
                print(f"  ⚠️ 低危漏洞: {len(low)} 个")
            
            print(f"\n  总计发现 {len(vulnerabilities)} 个安全漏洞")
            
            for v in vulnerabilities[:5]:
                print(f"      - {v['package']} {v['version']}: {v['id']} ({v['severity']})")
            
            return len(critical) == 0 and len(high) == 0
        else:
            self.add_result(CheckResult(
                status=CheckStatus.OK,
                message="未发现已知安全漏洞",
                details={}
            ))
            print("  ✅ 未发现已知安全漏洞")
            return True
    
    def check_outdated_dependencies(self) -> bool:
        """检查过期依赖"""
        print("\n[检查过期依赖]")
        print("-" * 50)
        
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "list", "--outdated", "--format=json"],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode != 0:
                print("  ⚠️ 无法检查过期依赖")
                return True
            
            outdated = json.loads(result.stdout) if result.stdout else []
            
            if outdated:
                major_updates = []
                minor_updates = []
                
                for pkg in outdated:
                    current = pkg.get("version", "")
                    latest = pkg.get("latest_version", "")
                    
                    try:
                        current_parts = [int(x) for x in current.split(".")[:2]]
                        latest_parts = [int(x) for x in latest.split(".")[:2]]
                        
                        if latest_parts[0] > current_parts[0]:
                            major_updates.append(pkg)
                        else:
                            minor_updates.append(pkg)
                    except (ValueError, IndexError):
                        minor_updates.append(pkg)
                
                if major_updates:
                    self.add_result(CheckResult(
                        status=CheckStatus.WARNING,
                        message=f"有 {len(major_updates)} 个依赖有主要版本更新",
                        details={"packages": major_updates}
                    ))
                    print(f"  ⚠️ 主要版本更新: {len(major_updates)} 个")
                    for pkg in major_updates[:5]:
                        print(f"      - {pkg['name']}: {pkg['version']} → {pkg['latest_version']}")
                
                if minor_updates:
                    self.add_result(CheckResult(
                        status=CheckStatus.OK,
                        message=f"有 {len(minor_updates)} 个依赖有次要版本更新",
                        details={"packages": minor_updates}
                    ))
                    print(f"  ℹ️ 次要版本更新: {len(minor_updates)} 个")
                
                print(f"\n  总计 {len(outdated)} 个依赖可更新")
            else:
                self.add_result(CheckResult(
                    status=CheckStatus.OK,
                    message="所有依赖都是最新版本",
                    details={}
                ))
                print("  ✅ 所有依赖都是最新版本")
            
            return True
        except subprocess.TimeoutExpired:
            print("  ⚠️ 检查过期依赖超时")
            return True
        except json.JSONDecodeError:
            print("  ⚠️ 解析过期依赖信息失败")
            return True
    
    def check_node_dependencies(self) -> bool:
        """检查 Node.js 依赖"""
        print("\n[检查 Node.js 依赖]")
        print("-" * 50)
        
        package_json = self.base_dir / "pharmaintel-ui" / "package.json"
        package_lock = self.base_dir / "pharmaintel-ui" / "package-lock.json"
        pnpm_lock = self.base_dir / "pharmaintel-ui" / "pnpm-lock.yaml"
        
        if not package_json.exists():
            print("  ⚠️ 前端项目不存在，跳过检查")
            return True
        
        try:
            with open(package_json, "r", encoding="utf-8") as f:
                package_data = json.load(f)
            
            deps = {**package_data.get("dependencies", {}), **package_data.get("devDependencies", {})}
            
            if package_lock.exists():
                print(f"  ✅ package-lock.json 存在")
            elif pnpm_lock.exists():
                print(f"  ✅ pnpm-lock.yaml 存在")
            else:
                self.add_result(CheckResult(
                    status=CheckStatus.WARNING,
                    message="缺少锁定文件 (package-lock.json 或 pnpm-lock.yaml)",
                    details={}
                ))
                print("  ⚠️ 缺少锁定文件")
            
            print(f"  ℹ️ 共 {len(deps)} 个依赖")
            
            return True
        except Exception as e:
            print(f"  ⚠️ 检查 Node.js 依赖失败: {e}")
            return True
    
    def run_all_checks(self, generate: bool = True, check: bool = True, 
                       security: bool = True, outdated: bool = True) -> bool:
        """运行所有检查"""
        print("=" * 70)
        print("  PharmaIntel 依赖锁定与检查")
        print("=" * 70)
        
        all_passed = True
        
        if generate:
            if not self.generate_lock_file():
                all_passed = False
        
        if check:
            if not self.check_version_consistency():
                all_passed = False
        
        if security:
            if not self.check_security_vulnerabilities():
                all_passed = False
        
        if outdated:
            self.check_outdated_dependencies()
        
        self.check_node_dependencies()
        
        print("\n" + "=" * 70)
        print("  检查结果汇总")
        print("=" * 70)
        
        errors = sum(1 for r in self.results if r.status == CheckStatus.ERROR)
        warnings = sum(1 for r in self.results if r.status == CheckStatus.WARNING)
        ok = sum(1 for r in self.results if r.status == CheckStatus.OK)
        
        print(f"\n  ❌ 错误: {errors}")
        print(f"  ⚠️ 警告: {warnings}")
        print(f"  ✅ 通过: {ok}")
        
        if errors == 0:
            print("\n  🎉 依赖检查通过！")
        else:
            print(f"\n  ⚠️ 发现 {errors} 个错误，请修复后重试。")
        
        return errors == 0
    
    def generate_report(self) -> Dict[str, Any]:
        """生成报告"""
        return {
            "timestamp": datetime.now().isoformat(),
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "summary": {
                "errors": sum(1 for r in self.results if r.status == CheckStatus.ERROR),
                "warnings": sum(1 for r in self.results if r.status == CheckStatus.WARNING),
                "ok": sum(1 for r in self.results if r.status == CheckStatus.OK),
            },
            "results": [
                {
                    "status": r.status.value,
                    "message": r.message,
                    "details": r.details
                }
                for r in self.results
            ]
        }


def main():
    parser = argparse.ArgumentParser(description="PharmaIntel 依赖锁定工具")
    parser.add_argument(
        "--generate",
        action="store_true",
        default=True,
        help="生成 requirements.lock 文件"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        default=True,
        help="检查依赖版本一致性"
    )
    parser.add_argument(
        "--security",
        action="store_true",
        default=True,
        help="检查依赖安全漏洞"
    )
    parser.add_argument(
        "--outdated",
        action="store_true",
        default=True,
        help="检查过期依赖"
    )
    parser.add_argument(
        "--json",
        type=str,
        default=None,
        help="输出 JSON 报告到指定文件"
    )
    parser.add_argument(
        "--no-generate",
        action="store_true",
        help="跳过生成锁定文件"
    )
    
    args = parser.parse_args()
    
    base_dir = Path(__file__).parent.parent
    locker = DependencyLocker(base_dir)
    
    generate = args.generate and not args.no_generate
    
    passed = locker.run_all_checks(
        generate=generate,
        check=args.check,
        security=args.security,
        outdated=args.outdated
    )
    
    if args.json:
        report = locker.generate_report()
        output_path = Path(args.json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\n  📄 报告已保存: {output_path}")
    
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
