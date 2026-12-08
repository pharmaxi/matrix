#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PharmaIntel 预部署检查脚本

在生产环境部署前运行此脚本，验证系统配置和环境是否满足生产要求。

用法:
    python scripts/pre_deployment_check.py [--env production|staging|development]

退出码:
    0 = 全部通过 (PASS)
    1 = 有警告 (WARN) - 可部署但建议修复
    2 = 有错误 (ERROR) - 阻塞部署

示例:
    python scripts/pre_deployment_check.py --env production
"""

import sys
import os
import io

# 设置标准输出为 UTF-8 编码（解决 Windows GBK 编码问题）
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Dict

# 添加项目根目录到路径
BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

# 加载 .env 文件（必须在其他导入之前）
try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass  # python-dotenv 未安装，使用系统环境变量


class PreDeploymentChecker:
    """预部署检查器"""
    
    def __init__(self, environment: str = "production"):
        self.environment = environment.lower()
        self.results: List[Dict] = []
        self.pass_count = 0
        self.warn_count = 0
        self.error_count = 0
        
    def add_result(self, check_name: str, status: str, message: str):
        """添加检查结果"""
        self.results.append({
            "name": check_name,
            "status": status,  # PASS, WARN, ERROR
            "message": message,
            "timestamp": datetime.now().isoformat()
        })
        if status == "PASS":
            self.pass_count += 1
        elif status == "WARN":
            self.warn_count += 1
        else:
            self.error_count += 1
    
    def print_result(self, check_name: str, status: str, message: str):
        """打印彩色结果"""
        icons = {"PASS": "✅", "WARN": "⚠️ ", "ERROR": "❌"}
        colors = {
            "PASS": "\033[92m",   # 绿色
            "WARN": "\033[93m",   # 黄色
            "ERROR": "\033[91m"   # 红色
        }
        reset = "\033[0m"
        icon = icons.get(status, "?")
        color = colors.get(status, "")
        print(f"{color}{icon} [{status}] {check_name}: {message}{reset}")
        
        self.add_result(check_name, status, message)
    
    # ── 检查方法 ──────────────────────────────
    
    def check_python_version(self):
        """检查 Python 版本"""
        version = sys.version_info
        if version.major == 3 and version.minor >= 10:
            self.print_result(
                "Python 版本",
                "PASS",
                f"Python {version.major}.{version.minor}.{version.micro}"
            )
        else:
            self.print_result(
                "Python 版本",
                "ERROR",
                f"需要 Python 3.10+，当前 {version.major}.{version.minor}.{version.micro}"
            )
    
    def check_environment_variable(self):
        """检查 ENVIRONMENT 变量"""
        env = os.getenv("ENVIRONMENT", "")
        if env:
            self.print_result("ENVIRONMENT 变量", "PASS", f"={env}")
        else:
            status = "ERROR" if self.environment == "production" else "WARN"
            self.print_result("ENVIRONMENT 变量", status, "未设置")
    
    def check_debug_mode(self):
        """检查 DEBUG_MODE（生产环境必须关闭）"""
        debug = os.getenv("DEBUG_MODE", "").lower()
        if self.environment == "production":
            if debug in ("false", "0", "", "no"):
                self.print_result("DEBUG_MODE", "PASS", "已关闭 (生产环境)")
            elif debug in ("true", "1", "yes"):
                self.print_result("DEBUG_MODE", "ERROR", "❌ 生产环境不应启用 DEBUG_MODE")
            else:
                self.print_result("DEBUG_MODE", "WARN", f"值异常: {debug}")
        else:
            self.print_result("DEBUG_MODE", "PASS", f"={debug} (开发环境)")
    
    def check_api_keys(self):
        """检查必需的 API Key 是否已配置"""
        required_keys = [
            ("MINIMAX_API_KEY", "Minimax API"),
            ("JWT_SECRET", "JWT 密钥"),
        ]
        
        for key, name in required_keys:
            value = os.getenv(key, "")
            
            # 检查是否是占位符
            placeholders = [
                "your-", "change-me", "xxx", "replace",
                "api-key-here", "secret-here", "todo"
            ]
            is_placeholder = any(p in value.lower() for p in placeholders)
            
            if value and not is_placeholder and len(value) > 10:
                masked = value[:6] + "..." + value[-4:]
                self.print_result(f"{name} API Key", "PASS", f"已配置 ({masked})")
            elif is_placeholder:
                status = "ERROR" if self.environment == "production" else "WARN"
                self.print_result(f"{name} API Key", status, "仍是占位符值")
            else:
                status = "ERROR" if key == "JWT_SECRET" and self.environment == "production" else "WARN"
                self.print_result(f"{name} API Key", status, "未配置或太短")
    
    def check_database(self):
        """检查数据库文件"""
        db_path = BASE_DIR / "data" / "pharmaintel.db"
        if db_path.exists():
            size_mb = db_path.stat().st_size / (1024 * 1024)
            if db_path.parent.exists() and os.access(db_path.parent, os.W_OK):
                self.print_result("数据库文件", "PASS", f"存在 ({size_mb:.2f} MB)，可写")
            else:
                self.print_result("数据库文件", "WARN", "存在但不可写")
        else:
            if db_path.parent.exists():
                self.print_result("数据库文件", "WARN", "不存在（首次运行将自动创建）")
            else:
                self.print_result("数据库目录", "ERROR", "data/ 目录不存在")
    
    def check_directories(self):
        """检查必要目录是否存在且可写"""
        directories = [
            ("output/", "输出目录"),
            ("logs/", "日志目录"),
            ("cache/", "缓存目录"),
            ("archive/", "归档目录"),
        ]
        
        for dir_name, display_name in directories:
            dir_path = BASE_DIR / dir_name
            if dir_path.exists():
                if os.access(dir_path, os.W_OK):
                    self.print_result(display_name, "PASS", "存在且可写")
                else:
                    self.print_result(display_name, "ERROR", "存在但不可写")
            else:
                try:
                    dir_path.mkdir(parents=True, exist_ok=True)
                    self.print_result(display_name, "PASS", "已自动创建")
                except Exception as e:
                    self.print_result(display_name, "ERROR", f"无法创建: {e}")
    
    def check_cors_config(self):
        """检查 CORS 配置"""
        cors_origins = os.getenv("CORS_ORIGINS", "")
        if self.environment == "production":
            if not cors_origins or cors_origins == "*":
                self.print_result("CORS 配置", "ERROR", "生产环境不应使用 '*' 或空值")
            elif "localhost" in cors_origins or "127.0.0.1" in cors_origins:
                self.print_result("CORS 配置", "WARN", "包含 localhost（测试用？）")
            else:
                self.print_result("CORS 配置", "PASS", f"={cors_origins}")
        else:
            self.print_result("CORS 配置", "PASS", f"={cors_origins or '*'} (开发环境)")
    
    def check_disk_space(self):
        """检查磁盘空间"""
        try:
            usage = disk_usage(BASE_DIR)
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
            percent = (usage.used / usage.total) * 100
            
            if free_gb >= 1:  # 至少 1GB
                self.print_result("磁盘空间", "PASS", f"剩余 {free_gb:.1f} GB / 总计 {total_gb:.1f} GB ({percent:.1f}% 使用)")
            elif free_gb >= 0.1:  # 至少 100MB
                self.print_result("磁盘空间", "WARN", f"剩余 {free_gb:.2f} GB（偏低）")
            else:
                self.print_result("磁盘空间", "ERROR", f"仅剩 {free_gb:.2f} GB（不足）")
        except Exception as e:
            self.print_result("磁盘空间", "WARN", f"无法检测: {e}")
    
    def check_sensitive_files(self):
        """检查敏感文件是否暴露在代码仓库中"""
        sensitive_files = [
            ".env",
            ".env.local",
            ".env.production",
            "*.key",
            "*.pem",
            "id_rsa",
        ]
        
        gitignore_path = BASE_DIR / ".gitignore"
        if not gitignore_path.exists():
            self.print_result(".gitignore", "WARN", "文件不存在")
            return
        
        with open(gitignore_path, 'r', encoding='utf-8') as f:
            gitignore_content = f.read()
        
        issues = []
        for pattern in sensitive_files:
            if pattern not in gitignore_content and pattern.replace("*", "") not in gitignore_content:
                issues.append(pattern)
        
        if not issues:
            self.print_result("敏感文件保护", "PASS", ".gitignore 配置正确")
        else:
            self.print_result("敏感文件保护", "WARN", f"可能未忽略: {', '.join(issues[:3])}")
    
    def check_log_level(self):
        """检查日志级别"""
        log_level = os.getenv("LOG_LEVEL", "").upper()
        if self.environment == "production":
            if log_level in ("INFO", "WARNING", "ERROR", "CRITICAL"):
                self.print_result("日志级别", "PASS", f"={log_level} (生产环境合适)")
            elif log_level == "DEBUG":
                self.print_result("日志级别", "ERROR", "生产环境不应使用 DEBUG 级别")
            else:
                self.print_result("日志级别", "WARN", f"未设置或无效: {log_level}")
        else:
            self.print_result("日志级别", "PASS", f"={log_level or 'NOT SET'} (开发环境)")
    
    def check_dependencies(self):
        """检查关键依赖包"""
        try:
            import fastapi
            import uvicorn
            import sqlalchemy
            
            versions = [
                (f"FastAPI {fastapi.__version__}", True),
                (f"Uvicorn {uvicorn.__version__}", True),
                (f"SQLAlchemy {sqlalchemy.__version__}", True),
            ]
            
            for name, installed in versions:
                if installed:
                    self.print_result(f"依赖: {name}", "PASS", "已安装")
                else:
                    self.print_result(f"依赖: {name}", "ERROR", "未安装")
                    
        except ImportError as e:
            self.print_result("依赖检查", "ERROR", f"导入失败: {e}")
    
    def run_all_checks(self):
        """运行所有检查"""
        print("\n" + "="*70)
        print(f"🔍 PharmaIntel 预部署检查")
        print(f"📅 时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"🌍 环境: {self.environment.upper()}")
        print("="*70 + "\n")
        
        checks = [
            ("Python 环境", [
                self.check_python_version,
                self.check_dependencies,
            ]),
            ("配置检查", [
                self.check_environment_variable,
                self.check_debug_mode,
                self.check_api_keys,
                self.check_log_level,
                self.check_cors_config,
            ]),
            ("资源检查", [
                self.check_database,
                self.check_directories,
                self.check_disk_space,
            ]),
            ("安全检查", [
                self.check_sensitive_files,
            ]),
        ]
        
        for category, category_checks in checks:
            print(f"\n{'─'*40}")
            print(f"📋 {category}")
            print(f"{'─'*40}\n")
            
            for check in category_checks:
                try:
                    check()
                except Exception as e:
                    self.print_result(
                        check.__name__,
                        "ERROR",
                        f"检查执行失败: {e}"
                    )
    
    def print_summary(self):
        """打印汇总报告"""
        total = self.pass_count + self.warn_count + self.error_count
        pass_rate = (self.pass_count / total * 100) if total > 0 else 0
        
        print("\n" + "="*70)
        print("📊 检查结果汇总")
        print("="*70)
        print(f"\n  ✅ 通过: {self.pass_count}/{total} ({pass_rate:.1f}%)")
        print(f"  ⚠️  警告: {self.warn_count}")
        print(f"  ❌ 错误: {self.error_count}")
        print()
        
        if self.error_count == 0:
            if self.warn_count == 0:
                print("🎉 所有检查通过！系统可以部署到生产环境。")
                exit_code = 0
            else:
                print("⚠️  有警告项，建议修复后部署（不阻塞）。")
                exit_code = 1
        else:
            print("❌ 存在错误项，请修复后重新运行此脚本。")
            exit_code = 2
        
        print("="*70 + "\n")
        
        return exit_code


def disk_usage(path: Path):
    """获取磁盘使用情况（跨平台）"""
    import shutil
    return shutil.disk_usage(path)


def main():
    parser = argparse.ArgumentParser(
        description="PharmaIntel 预部署检查脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python scripts/pre_deployment_check.py --env production
  python scripts/pre_deployment_check.py --env staging
  python scripts/pre_deployment_check.py          # 默认 development
        """
    )
    parser.add_argument(
        "--env",
        choices=["production", "staging", "development"],
        default="development",
        help="目标环境 (默认: development)"
    )
    
    args = parser.parse_args()
    
    checker = PreDeploymentChecker(environment=args.env)
    checker.run_all_checks()
    exit_code = checker.print_summary()
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
