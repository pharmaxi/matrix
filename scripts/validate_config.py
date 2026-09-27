"""
PharmaIntel 配置验证脚本
=========================

验证配置文件的正确性和安全性。

检查项目：
1. 配置文件格式验证
2. 必需配置项检查
3. 配置值范围验证
4. 敏感配置安全检查

用法：
    python scripts/validate_config.py [--env production] [--strict]
"""

import sys
import os
import re
import json
import argparse
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum


class ValidationLevel(Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass
class ValidationResult:
    level: ValidationLevel
    category: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    fix_suggestion: Optional[str] = None


class ConfigValidator:
    """配置验证器"""
    
    SENSITIVE_KEYS: Set[str] = {
        "MINIMAX_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY_THIRD",
        "PUBMED_API_KEY",
        "MINERU_API_KEY",
        "ALERT_EMAIL_SMTP_PASSWORD",
        "ALERT_DINGTALK_SECRET",
        "ALERT_SLACK_WEBHOOK",
        "ALERT_WEBHOOK_URL",
        "REDIS_URL",
    }
    
    REQUIRED_CONFIGS: Dict[str, Dict[str, Any]] = {
        "ENVIRONMENT": {
            "type": "string",
            "valid_values": ["development", "staging", "production"],
            "description": "运行环境标识",
        },
        "LLM_PROVIDER": {
            "type": "string",
            "valid_values": ["minimax", "openai", "anthropic", "deepseek", "siliconflow"],
            "description": "LLM 提供商",
        },
    }
    
    RECOMMENDED_CONFIGS: Dict[str, Dict[str, Any]] = {
        "PORT": {
            "type": "integer",
            "min": 1,
            "max": 65535,
            "default": 18765,
            "description": "服务端口",
        },
        "HOST": {
            "type": "string",
            "default": "0.0.0.0",
            "description": "服务主机",
        },
        "DEBUG_MODE": {
            "type": "boolean",
            "default": False,
            "description": "调试模式",
        },
        "LOG_LEVEL": {
            "type": "string",
            "valid_values": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
            "default": "INFO",
            "description": "日志级别",
        },
    }
    
    RANGE_CONFIGS: Dict[str, Dict[str, Any]] = {
        "PORT": {"min": 1, "max": 65535},
        "MAX_CONCURRENT_REQUESTS": {"min": 1, "max": 100},
        "REQUEST_TIMEOUT_SECONDS": {"min": 1, "max": 300},
        "CACHE_TTL_DAYS": {"min": 1, "max": 365},
        "CACHE_TTL": {"min": 1, "max": 86400},
        "CACHE_MAX_SIZE": {"min": 1, "max": 100000},
        "MAX_PDF_SIZE_MB": {"min": 1, "max": 500},
        "RATE_LIMIT_REQUESTS_PER_MINUTE": {"min": 1, "max": 10000},
        "RATE_LIMIT_REQUESTS_PER_HOUR": {"min": 1, "max": 100000},
        "RATE_LIMIT_BURST_SIZE": {"min": 1, "max": 1000},
        "CIRCUIT_BREAKER_FAILURE_THRESHOLD": {"min": 1, "max": 100},
        "CIRCUIT_BREAKER_SUCCESS_THRESHOLD": {"min": 1, "max": 100},
        "CIRCUIT_BREAKER_TIMEOUT": {"min": 1, "max": 3600},
        "HSTS_MAX_AGE": {"min": 0, "max": 63072000},
        "API_RATE_LIMIT": {"min": 1, "max": 1000},
        "API_BURST": {"min": 1, "max": 2000},
        "GENERAL_RATE_LIMIT": {"min": 1, "max": 1000},
        "GENERAL_BURST": {"min": 1, "max": 2000},
        "CONNECTION_LIMIT": {"min": 1, "max": 1000},
    }
    
    SECURITY_PATTERNS: Dict[str, re.Pattern] = {
        "api_key_placeholder": re.compile(r'^(your-|placeholder|xxx|test|demo)', re.IGNORECASE),
        "weak_password": re.compile(r'^(password|123456|admin|qwerty)', re.IGNORECASE),
        "localhost_url": re.compile(r'https?://localhost'),
        "http_url": re.compile(r'^http://'),
    }
    
    def __init__(self, base_dir: Path, strict: bool = False):
        self.base_dir = base_dir
        self.strict = strict
        self.results: List[ValidationResult] = []
        self.config: Dict[str, str] = {}
        self.env_files: List[Path] = []
    
    def add_result(self, result: ValidationResult):
        self.results.append(result)
    
    def load_env_files(self, environment: Optional[str] = None) -> bool:
        """加载环境配置文件"""
        env_files_to_load = [
            self.base_dir / ".env",
            self.base_dir / ".env.local",
        ]
        
        if environment:
            env_files_to_load.extend([
                self.base_dir / f".env.{environment}",
                self.base_dir / f".env.{environment}.local",
            ])
        else:
            for env_type in ["development", "staging", "production"]:
                env_files_to_load.extend([
                    self.base_dir / f".env.{env_type}",
                    self.base_dir / f".env.{env_type}.local",
                ])
        
        loaded_any = False
        for env_file in env_files_to_load:
            if env_file.exists():
                self.env_files.append(env_file)
                loaded_any = True
                self._parse_env_file(env_file)
        
        for key, value in os.environ.items():
            if key not in self.config:
                self.config[key] = value
        
        return loaded_any
    
    def _parse_env_file(self, env_file: Path):
        """解析 .env 文件"""
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    
                    if "=" in line:
                        key, _, value = line.partition("=")
                        key = key.strip()
                        value = value.strip()
                        
                        if value.startswith('"') and value.endswith('"'):
                            value = value[1:-1]
                        elif value.startswith("'") and value.endswith("'"):
                            value = value[1:-1]
                        
                        self.config[key] = value
        except Exception as e:
            self.add_result(ValidationResult(
                level=ValidationLevel.ERROR,
                category="配置文件格式",
                message=f"无法解析文件 {env_file.name}: {e}",
                details={"file": str(env_file), "error": str(e)},
                fix_suggestion="请检查文件编码和格式"
            ))
    
    def validate_env_file_format(self) -> None:
        """验证环境配置文件格式"""
        if not self.env_files:
            self.add_result(ValidationResult(
                level=ValidationLevel.WARNING,
                category="配置文件格式",
                message="未找到任何环境配置文件",
                details={},
                fix_suggestion="建议复制 .env.example 为 .env.local 并配置"
            ))
            return
        
        for env_file in self.env_files:
            self._validate_single_env_file(env_file)
    
    def _validate_single_env_file(self, env_file: Path) -> None:
        """验证单个环境配置文件"""
        issues = []
        
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            for line_num, line in enumerate(lines, 1):
                stripped = line.strip()
                
                if not stripped or stripped.startswith("#"):
                    continue
                
                if "=" not in stripped:
                    issues.append(f"第 {line_num} 行: 缺少等号")
                    continue
                
                key, _, value = stripped.partition("=")
                key = key.strip()
                value = value.strip()
                
                if not key:
                    issues.append(f"第 {line_num} 行: 配置项名称为空")
                    continue
                
                if not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', key):
                    issues.append(f"第 {line_num} 行: 配置项名称 '{key}' 格式无效")
                
                if " " in key:
                    issues.append(f"第 {line_num} 行: 配置项名称 '{key}' 包含空格")
                
                if value and not value.startswith('"') and not value.startswith("'"):
                    if " " in value and not value.startswith("#"):
                        pass
            
            if issues:
                self.add_result(ValidationResult(
                    level=ValidationLevel.WARNING,
                    category="配置文件格式",
                    message=f"{env_file.name} 有格式问题",
                    details={"issues": issues[:5]},
                    fix_suggestion="请检查配置文件格式"
                ))
            else:
                self.add_result(ValidationResult(
                    level=ValidationLevel.INFO,
                    category="配置文件格式",
                    message=f"{env_file.name} 格式正确",
                    details={"file": str(env_file)}
                ))
        except Exception as e:
            self.add_result(ValidationResult(
                level=ValidationLevel.ERROR,
                category="配置文件格式",
                message=f"无法读取文件 {env_file.name}: {e}",
                details={"file": str(env_file)}
            ))
    
    def validate_required_configs(self) -> None:
        """验证必需配置项"""
        missing = []
        invalid = []
        
        for key, spec in self.REQUIRED_CONFIGS.items():
            value = self.config.get(key)
            
            if not value:
                missing.append(key)
                continue
            
            if "valid_values" in spec:
                if value.lower() not in [v.lower() for v in spec["valid_values"]]:
                    invalid.append({
                        "key": key,
                        "value": value,
                        "valid": spec["valid_values"]
                    })
        
        if missing:
            self.add_result(ValidationResult(
                level=ValidationLevel.ERROR,
                category="必需配置项",
                message=f"缺少必需配置项: {', '.join(missing)}",
                details={"missing": missing},
                fix_suggestion="请在配置文件中添加缺失的配置项"
            ))
        
        if invalid:
            for item in invalid:
                self.add_result(ValidationResult(
                    level=ValidationLevel.ERROR,
                    category="必需配置项",
                    message=f"配置项 {item['key']} 值无效: {item['value']}",
                    details={"valid_values": item["valid"]},
                    fix_suggestion=f"有效值为: {', '.join(item['valid'])}"
                ))
        
        if not missing and not invalid:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="必需配置项",
                message="所有必需配置项已正确配置",
                details={}
            ))
    
    def validate_recommended_configs(self) -> None:
        """验证推荐配置项"""
        missing = []
        using_default = []
        
        for key, spec in self.RECOMMENDED_CONFIGS.items():
            value = self.config.get(key)
            
            if not value:
                if "default" in spec:
                    using_default.append({
                        "key": key,
                        "default": spec["default"],
                        "description": spec.get("description", "")
                    })
                else:
                    missing.append(key)
        
        if missing:
            self.add_result(ValidationResult(
                level=ValidationLevel.WARNING,
                category="推荐配置项",
                message=f"缺少推荐配置项: {', '.join(missing)}",
                details={"missing": missing},
                fix_suggestion="建议配置这些项目以获得更好的体验"
            ))
        
        if using_default:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="推荐配置项",
                message=f"有 {len(using_default)} 个配置项使用默认值",
                details={"using_default": using_default}
            ))
        
        if not missing and not using_default:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="推荐配置项",
                message="所有推荐配置项已配置",
                details={}
            ))
    
    def validate_config_ranges(self) -> None:
        """验证配置值范围"""
        out_of_range = []
        
        for key, spec in self.RANGE_CONFIGS.items():
            value_str = self.config.get(key)
            if not value_str:
                continue
            
            try:
                value = int(value_str)
                min_val = spec.get("min")
                max_val = spec.get("max")
                
                if min_val is not None and value < min_val:
                    out_of_range.append({
                        "key": key,
                        "value": value,
                        "issue": f"小于最小值 {min_val}"
                    })
                elif max_val is not None and value > max_val:
                    out_of_range.append({
                        "key": key,
                        "value": value,
                        "issue": f"大于最大值 {max_val}"
                    })
            except ValueError:
                out_of_range.append({
                    "key": key,
                    "value": value_str,
                    "issue": "不是有效的整数"
                })
        
        if out_of_range:
            for item in out_of_range:
                self.add_result(ValidationResult(
                    level=ValidationLevel.ERROR if self.strict else ValidationLevel.WARNING,
                    category="配置值范围",
                    message=f"配置项 {item['key']} 值无效: {item['value']} ({item['issue']})",
                    details={"key": item["key"], "value": item["value"], "issue": item["issue"]},
                    fix_suggestion="请调整配置值到有效范围内"
                ))
        else:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="配置值范围",
                message="所有配置值在有效范围内",
                details={}
            ))
    
    def validate_sensitive_configs(self) -> None:
        """验证敏感配置安全性"""
        issues = []
        
        for key in self.SENSITIVE_KEYS:
            value = self.config.get(key)
            if not value:
                continue
            
            if self.SECURITY_PATTERNS["api_key_placeholder"].match(value):
                issues.append({
                    "key": key,
                    "issue": "使用占位符值",
                    "severity": "high"
                })
            
            if key.endswith("_PASSWORD") or key.endswith("_SECRET"):
                if self.SECURITY_PATTERNS["weak_password"].match(value):
                    issues.append({
                        "key": key,
                        "issue": "使用弱密码",
                        "severity": "critical"
                    })
            
            if key.endswith("_URL"):
                if self.SECURITY_PATTERNS["localhost_url"].search(value):
                    issues.append({
                        "key": key,
                        "issue": "使用 localhost URL（生产环境不推荐）",
                        "severity": "medium"
                    })
                
                if self.SECURITY_PATTERNS["http_url"].match(value) and "localhost" not in value:
                    issues.append({
                        "key": key,
                        "issue": "使用不安全的 HTTP 连接",
                        "severity": "high"
                    })
        
        critical_issues = [i for i in issues if i["severity"] == "critical"]
        high_issues = [i for i in issues if i["severity"] == "high"]
        medium_issues = [i for i in issues if i["severity"] == "medium"]
        
        if critical_issues:
            self.add_result(ValidationResult(
                level=ValidationLevel.ERROR,
                category="敏感配置安全",
                message=f"发现 {len(critical_issues)} 个严重安全问题",
                details={"issues": critical_issues},
                fix_suggestion="请立即修复这些安全问题"
            ))
        
        if high_issues:
            self.add_result(ValidationResult(
                level=ValidationLevel.ERROR if self.strict else ValidationLevel.WARNING,
                category="敏感配置安全",
                message=f"发现 {len(high_issues)} 个高风险安全问题",
                details={"issues": high_issues},
                fix_suggestion="建议修复这些安全问题"
            ))
        
        if medium_issues:
            self.add_result(ValidationResult(
                level=ValidationLevel.WARNING,
                category="敏感配置安全",
                message=f"发现 {len(medium_issues)} 个中等风险安全问题",
                details={"issues": medium_issues}
            ))
        
        if not issues:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="敏感配置安全",
                message="敏感配置安全检查通过",
                details={}
            ))
    
    def validate_llm_config(self) -> None:
        """验证 LLM 配置"""
        llm_provider = self.config.get("LLM_PROVIDER", "minimax").lower()
        
        provider_key_map = {
            "minimax": ["MINIMAX_API_KEY", "MINIMAX_BASE_URL", "MINIMAX_MODEL"],
            "openai": ["OPENAI_API_KEY", "OPENAI_MODEL"],
            "anthropic": ["ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"],
            "deepseek": ["OPENAI_API_KEY_THIRD", "OPENAI_BASE_URL"],
            "siliconflow": ["OPENAI_API_KEY_THIRD", "OPENAI_BASE_URL"],
        }
        
        required_keys = provider_key_map.get(llm_provider, [])
        api_key = required_keys[0] if required_keys else None
        
        if api_key:
            key_value = self.config.get(api_key)
            if not key_value:
                self.add_result(ValidationResult(
                    level=ValidationLevel.ERROR,
                    category="LLM 配置",
                    message=f"LLM 提供商 {llm_provider} 需要配置 {api_key}",
                    details={"provider": llm_provider, "required_key": api_key},
                    fix_suggestion=f"请配置 {api_key}"
                ))
            elif self.SECURITY_PATTERNS["api_key_placeholder"].match(key_value):
                self.add_result(ValidationResult(
                    level=ValidationLevel.ERROR,
                    category="LLM 配置",
                    message=f"{api_key} 使用占位符值",
                    details={"key": api_key},
                    fix_suggestion="请配置真实的 API Key"
                ))
            else:
                self.add_result(ValidationResult(
                    level=ValidationLevel.INFO,
                    category="LLM 配置",
                    message=f"LLM 提供商 {llm_provider} 已正确配置",
                    details={"provider": llm_provider, "key": api_key}
                ))
    
    def validate_security_headers(self) -> None:
        """验证安全头配置"""
        environment = self.config.get("ENVIRONMENT", "development")
        issues = []
        
        if environment == "production":
            if not self.config.get("CORS_ALLOWED_ORIGINS"):
                issues.append("生产环境未配置 CORS_ALLOWED_ORIGINS")
            
            if self.config.get("FORCE_HTTPS", "false").lower() != "true":
                issues.append("生产环境未启用 FORCE_HTTPS")
            
            if self.config.get("DEBUG_MODE", "false").lower() == "true":
                issues.append("生产环境启用了 DEBUG_MODE")
            
            hsts_max_age = int(self.config.get("HSTS_MAX_AGE", "0"))
            if hsts_max_age < 31536000:
                issues.append(f"HSTS_MAX_AGE 值 {hsts_max_age} 小于推荐值 31536000")
        
        x_frame_options = self.config.get("X_FRAME_OPTIONS", "DENY")
        if x_frame_options not in ["DENY", "SAMEORIGIN"]:
            issues.append(f"X_FRAME_OPTIONS 值 '{x_frame_options}' 不安全")
        
        if issues:
            self.add_result(ValidationResult(
                level=ValidationLevel.WARNING if environment != "production" else ValidationLevel.ERROR,
                category="安全头配置",
                message=f"发现 {len(issues)} 个安全配置问题",
                details={"issues": issues},
                fix_suggestion="请修复安全配置问题"
            ))
        else:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="安全头配置",
                message="安全头配置检查通过",
                details={"environment": environment}
            ))
    
    def validate_datasource_config(self) -> None:
        """验证数据源配置"""
        datasource_configs = {
            "FDA Drugs": "ENABLE_FDA_DRUGS",
            "FDA Guidance": "ENABLE_FDA_GUIDANCE",
            "FDA Review": "ENABLE_FDA_REVIEW",
            "EMA": "ENABLE_EMA",
            "PMDA": "ENABLE_PMDA",
            "NMPA": "ENABLE_NMPA",
            "CDE 参比制剂": "ENABLE_CDE_REF_LISTED",
            "CDE 公示": "ENABLE_CDE_PUB",
            "PubMed": "ENABLE_PUBMED",
            "ICH M13A": "ENABLE_ICH_M13A",
        }
        
        enabled = []
        disabled = []
        
        for name, key in datasource_configs.items():
            value = self.config.get(key, "true").lower()
            if value in ["true", "1", "yes", "on"]:
                enabled.append(name)
            else:
                disabled.append(name)
        
        if not enabled:
            self.add_result(ValidationResult(
                level=ValidationLevel.WARNING,
                category="数据源配置",
                message="所有数据源都已禁用",
                details={"disabled": disabled},
                fix_suggestion="请至少启用一个数据源"
            ))
        else:
            self.add_result(ValidationResult(
                level=ValidationLevel.INFO,
                category="数据源配置",
                message=f"已启用 {len(enabled)} 个数据源，禁用 {len(disabled)} 个",
                details={"enabled": enabled, "disabled": disabled}
            ))
    
    def run_all_validations(self) -> Tuple[int, int, int]:
        """运行所有验证"""
        self.validate_env_file_format()
        self.validate_required_configs()
        self.validate_recommended_configs()
        self.validate_config_ranges()
        self.validate_sensitive_configs()
        self.validate_llm_config()
        self.validate_security_headers()
        self.validate_datasource_config()
        
        errors = sum(1 for r in self.results if r.level == ValidationLevel.ERROR)
        warnings = sum(1 for r in self.results if r.level == ValidationLevel.WARNING)
        infos = sum(1 for r in self.results if r.level == ValidationLevel.INFO)
        
        return errors, warnings, infos
    
    def print_results(self) -> None:
        """打印验证结果"""
        print("=" * 70)
        print("  PharmaIntel 配置验证报告")
        print("=" * 70)
        
        current_category = None
        for result in self.results:
            if result.category != current_category:
                current_category = result.category
                print(f"\n[{result.category}]")
                print("-" * 50)
            
            level_icons = {
                ValidationLevel.ERROR: "❌",
                ValidationLevel.WARNING: "⚠️",
                ValidationLevel.INFO: "✅"
            }
            icon = level_icons[result.level]
            
            print(f"  {icon} {result.message}")
            
            if result.fix_suggestion and result.level in [ValidationLevel.ERROR, ValidationLevel.WARNING]:
                print(f"      → 建议: {result.fix_suggestion}")
        
        errors, warnings, infos = self.run_all_validations()
        
        print("\n" + "=" * 70)
        print("  验证结果汇总")
        print("=" * 70)
        print(f"\n  ❌ 错误: {errors}")
        print(f"  ⚠️ 警告: {warnings}")
        print(f"  ✅ 信息: {infos}")
        
        if errors == 0:
            print("\n  🎉 配置验证通过！")
        else:
            print(f"\n  ⚠️ 发现 {errors} 个错误，请修复后重试。")
    
    def generate_report(self) -> Dict[str, Any]:
        """生成验证报告"""
        errors, warnings, infos = self.run_all_validations()
        
        return {
            "timestamp": self._get_timestamp(),
            "summary": {
                "errors": errors,
                "warnings": warnings,
                "infos": infos,
                "valid": errors == 0
            },
            "env_files": [str(f) for f in self.env_files],
            "config_keys": list(self.config.keys()),
            "results": [
                {
                    "level": r.level.value,
                    "category": r.category,
                    "message": r.message,
                    "details": r.details,
                    "fix_suggestion": r.fix_suggestion
                }
                for r in self.results
            ]
        }
    
    def _get_timestamp(self) -> str:
        import time
        return time.strftime("%Y-%m-%d %H:%M:%S")


def main():
    parser = argparse.ArgumentParser(description="PharmaIntel 配置验证工具")
    parser.add_argument(
        "--env",
        type=str,
        default=None,
        help="指定环境 (development/staging/production)"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="严格模式（警告视为错误）"
    )
    parser.add_argument(
        "--json",
        type=str,
        default=None,
        help="输出 JSON 报告到指定文件"
    )
    
    args = parser.parse_args()
    
    base_dir = Path(__file__).parent.parent
    validator = ConfigValidator(base_dir, strict=args.strict)
    
    validator.load_env_files(args.env)
    validator.run_all_validations()
    validator.print_results()
    
    if args.json:
        report = validator.generate_report()
        output_path = Path(args.json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"\n  📄 报告已保存: {output_path}")
    
    errors = sum(1 for r in validator.results if r.level == ValidationLevel.ERROR)
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
