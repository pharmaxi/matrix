"""
PharmaIntel 仿制药情报平台
配置文件 —— 多环境配置管理系统

特性：
- 支持多环境配置（development/staging/production）
- 配置验证器（启动时检查必需配置）
- 敏感配置不允许默认值
- 配置摘要输出（脱敏）

使用方法：
1. 复制 .env.example 为 .env.{environment}
2. 填入实际配置值
3. 设置 ENVIRONMENT 环境变量或默认使用 development
"""

import os
import sys
import json
import logging
import importlib
from pathlib import Path
from typing import Any, Optional, List, Dict, Set, Callable

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent


def _load_dotenv():
    try:
        from dotenv import load_dotenv
    except ImportError:
        logger.warning("python-dotenv 未安装，仅使用系统环境变量")
        return

    environment = os.getenv("ENVIRONMENT", "development")
    
    env_files = [
        BASE_DIR / ".env",
        BASE_DIR / f".env.{environment}",
        BASE_DIR / f".env.{environment}.local",
    ]
    
    logger.info(f"环境配置加载顺序 (后加载覆盖前): {[f.name for f in env_files]}")
    
    for env_file in env_files:
        if env_file.exists():
            loaded_vars = load_dotenv(env_file, override=True)
            logger.info(f"已加载配置文件: {env_file.name} ({loaded_vars} 个变量)")
            _log_sensitive_overrides(env_file)
        else:
            logger.debug(f"配置文件不存在，跳过: {env_file.name}")


def _log_sensitive_overrides(env_file: Path):
    sensitive_keys = {
        "MINIMAX_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY_THIRD", "PUBMED_API_KEY", "MINERU_API_KEY",
        "JWT_SECRET", "AUTH_ADMIN_API_KEY",
    }
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    key = line.split("=", 1)[0].strip()
                    value = line.split("=", 1)[1].strip()
                    if key in sensitive_keys and value == "":
                        logger.warning(
                            f"[空值覆盖风险] {env_file.name} L{line_num}: "
                            f"{key} 为空字符串，可能覆盖前面配置的有效值"
                        )
    except Exception as e:
        logger.debug(f"检查敏感配置覆盖时出错: {e}")


_load_dotenv()


class ConfigValidationError(Exception):
    """配置验证错误"""
    pass


class ConfigValidator:
    """配置验证器"""
    
    REQUIRED_CONFIGS: Set[str] = set()
    
    SENSITIVE_CONFIGS: Set[str] = {
        "MINIMAX_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY_THIRD",
        "PUBMED_API_KEY",
        "MINERU_API_KEY",
        "JWT_SECRET",
        "AUTH_ADMIN_API_KEY",
    }
    
    API_KEY_CONFIGS: Dict[str, str] = {
        "MINIMAX_API_KEY": "Minimax",
        "OPENAI_API_KEY": "OpenAI",
        "ANTHROPIC_API_KEY": "Anthropic",
        "OPENAI_API_KEY_THIRD": "第三方OpenAI兼容",
    }
    
    VALID_ENVIRONMENTS: Set[str] = {"development", "staging", "production"}
    
    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
    
    def validate(self) -> bool:
        self.errors = []
        self.warnings = []
        
        self._validate_environment()
        self._validate_api_keys()
        self._validate_auth()
        self._validate_port()
        self._validate_paths()
        
        override_issues = self.check_sensitive_empty_overrides()
        for issue in override_issues:
            self.warnings.append(f"[空值覆盖] {issue}")
        
        return len(self.errors) == 0
    
    def _validate_environment(self):
        """验证环境标识"""
        env = os.getenv("ENVIRONMENT", "development")
        if env not in self.VALID_ENVIRONMENTS:
            self.warnings.append(
                f"ENVIRONMENT='{env}' 不是有效值，应为: {', '.join(self.VALID_ENVIRONMENTS)}"
            )
    
    def _validate_api_keys(self):
        """验证 API Key 配置"""
        llm_provider = os.getenv("LLM_PROVIDER", "minimax").lower()
        
        provider_key_map = {
            "minimax": "MINIMAX_API_KEY",
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "deepseek": "OPENAI_API_KEY_THIRD",
            "siliconflow": "OPENAI_API_KEY_THIRD",
        }
        
        required_key = provider_key_map.get(llm_provider)
        if required_key:
            key_value = os.getenv(required_key, "")
            if not key_value:
                self.warnings.append(
                    f"LLM_PROVIDER='{llm_provider}' 但 {required_key} 未配置，LLM 功能将不可用"
                )
        
        has_any_key = any(
            os.getenv(key, "") for key in self.API_KEY_CONFIGS.keys()
        )
        if not has_any_key:
            self.warnings.append(
                "未配置任何 LLM API Key，报告生成将使用模板模式（功能受限）"
            )
    
    def _validate_auth(self):
        """验证认证配置"""
        auth_enabled = os.getenv("AUTH_ENABLED", "false").lower() in ("true", "1", "yes", "on")
        
        if auth_enabled:
            jwt_secret = os.getenv("JWT_SECRET", "")
            if not jwt_secret:
                self.errors.append(
                    "AUTH_ENABLED=true 但 JWT_SECRET 未配置，认证系统无法启动"
                )
            elif len(jwt_secret) < 32:
                self.warnings.append(
                    f"JWT_SECRET 长度不足（当前 {len(jwt_secret)} 字符），建议至少 32 字符"
                )
            
            jwt_expiration = os.getenv("JWT_EXPIRATION", "3600")
            try:
                exp = int(jwt_expiration)
                if exp < 300:
                    self.warnings.append("JWT_EXPIRATION 小于 300 秒，可能导致频繁重新认证")
                elif exp > 86400:
                    self.warnings.append("JWT_EXPIRATION 大于 24 小时，存在安全风险")
            except ValueError:
                self.errors.append(f"JWT_EXPIRATION='{jwt_expiration}' 不是有效的数字")
    
    def _validate_port(self):
        """验证端口配置"""
        port_str = os.getenv("PORT", "18765")
        try:
            port = int(port_str)
            if port < 1 or port > 65535:
                self.errors.append(f"PORT='{port}' 无效，应在 1-65535 范围内")
            elif port < 1024:
                self.warnings.append(f"PORT='{port}' 需要管理员权限")
        except ValueError:
            self.errors.append(f"PORT='{port_str}' 不是有效的数字")
    
    def _validate_paths(self):
        paths_to_check = [
            ("CACHE_DIR", BASE_DIR / "cache"),
            ("OUTPUT_DIR", BASE_DIR / "output"),
        ]
        
        for name, path in paths_to_check:
            if not path.exists():
                try:
                    path.mkdir(parents=True, exist_ok=True)
                    logger.debug(f"已创建目录: {path}")
                except Exception as e:
                    self.warnings.append(f"无法创建 {name} 目录: {path} - {e}")

    def check_sensitive_empty_overrides(self) -> List[str]:
        environment = os.getenv("ENVIRONMENT", "development")
        env_files = [
            BASE_DIR / ".env",
            BASE_DIR / f".env.{environment}",
            BASE_DIR / f".env.{environment}.local",
        ]
        
        issues = []
        seen_values: Dict[str, str] = {}
        
        for env_file in env_files:
            if not env_file.exists():
                continue
            try:
                with open(env_file, "r", encoding="utf-8") as f:
                    for line_num, line in enumerate(f, 1):
                        line = line.strip()
                        if "=" in line and not line.startswith("#"):
                            key = line.split("=", 1)[0].strip()
                            value = line.split("=", 1)[1].strip()
                            if key in self.SENSITIVE_CONFIGS:
                                if value and key in seen_values and seen_values[key]:
                                    pass
                                elif value == "" and key in seen_values and seen_values[key]:
                                    issues.append(
                                        f"{env_file.name} L{line_num}: {key} 为空值，"
                                        f"覆盖了前面配置的有效值 (前值长度: {len(seen_values[key])})"
                                    )
                                seen_values[key] = value
            except Exception as e:
                logger.debug(f"检查 {env_file.name} 敏感配置覆盖时出错: {e}")
        
        return issues
    
    def get_errors(self) -> List[str]:
        """获取所有错误"""
        return self.errors
    
    def get_warnings(self) -> List[str]:
        """获取所有警告"""
        return self.warnings


def _get_env(key: str, default: Any = None, required: bool = False) -> Any:
    value = os.getenv(key)
    
    if value is None:
        if required:
            raise ConfigValidationError(f"必需配置 {key} 未设置")
        return default
    
    if value == "":
        if default is not None and default != "":
            logger.warning(
                f"环境变量 {key} 为空字符串，使用默认值代替以防止空值覆盖"
            )
            return default
        if required:
            raise ConfigValidationError(f"必需配置 {key} 为空字符串")
        return default
    
    return value


def _get_env_bool(key: str, default: bool = False) -> bool:
    """获取布尔类型环境变量"""
    value = _get_env(key, str(default))
    return value.lower() in ("true", "1", "yes", "on")


def _get_env_int(key: str, default: int = 0) -> int:
    """获取整数类型环境变量"""
    value = _get_env(key, str(default))
    try:
        return int(value)
    except ValueError:
        return default


def _get_env_float(key: str, default: float = 0.0) -> float:
    """获取浮点类型环境变量"""
    value = _get_env(key, str(default))
    try:
        return float(value)
    except ValueError:
        return default


ENVIRONMENT = _get_env("ENVIRONMENT", "development")

_VERSION_FILE = BASE_DIR / "VERSION"
VERSION = _VERSION_FILE.read_text(encoding="utf-8").strip() if _VERSION_FILE.exists() else _get_env("APP_VERSION", "0.3.0")

DEBUG_MODE = _get_env_bool("DEBUG_MODE", ENVIRONMENT == "development")

LOG_LEVEL = _get_env("LOG_LEVEL", "DEBUG" if DEBUG_MODE else "INFO")

CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"
CACHE_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

LLM_PROVIDER = _get_env("LLM_PROVIDER", "minimax").lower()

ENABLE_LLM = _get_env_bool("ENABLE_LLM", True)
ENABLE_TRANSLATION = _get_env_bool("ENABLE_TRANSLATION", True)
TRANSLATION_SEGMENT_CHARS = _get_env_int("TRANSLATION_SEGMENT_CHARS", 1600)
TRANSLATION_BATCH_CHARS = _get_env_int("TRANSLATION_BATCH_CHARS", 4000)
LLM_TEMPERATURE = _get_env_float("LLM_TEMPERATURE", 0.3)
LLM_MAX_TOKENS = _get_env_int("LLM_MAX_TOKENS", 8192)
LLM_TIMEOUT_SECONDS = _get_env_int("LLM_TIMEOUT_SECONDS", 120)
LLM_RATE_LIMIT_ENABLED = _get_env_bool("LLM_RATE_LIMIT_ENABLED", True)
LLM_RATE_LIMIT_PER_HOUR = _get_env_int("LLM_RATE_LIMIT_PER_HOUR", 20)
LLM_RATE_LIMIT_BURST = _get_env_int("LLM_RATE_LIMIT_BURST", 5)

MINIMAX_API_KEY = _get_env("MINIMAX_API_KEY", "")
MINIMAX_BASE_URL = _get_env("MINIMAX_BASE_URL", "https://api.minimax.chat/v1")
MINIMAX_MODEL = _get_env("MINIMAX_MODEL", "MiniMax-Text-01")

ANTHROPIC_API_KEY = _get_env("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = _get_env("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

OPENAI_API_KEY = _get_env("OPENAI_API_KEY", "")
OPENAI_MODEL = _get_env("OPENAI_MODEL", "gpt-4o")

OPENAI_BASE_URL = _get_env("OPENAI_BASE_URL", "https://api.siliconflow.cn/v1")
OPENAI_API_KEY_THIRD = _get_env("OPENAI_API_KEY_THIRD", "")

ENABLE_FDA_DRUGS = _get_env_bool("ENABLE_FDA_DRUGS", True)
ENABLE_FDA_GUIDANCE = _get_env_bool("ENABLE_FDA_GUIDANCE", True)
ENABLE_FDA_REVIEW = _get_env_bool("ENABLE_FDA_REVIEW", True)
ENABLE_EMA = _get_env_bool("ENABLE_EMA", True)
ENABLE_PMDA = _get_env_bool("ENABLE_PMDA", True)
ENABLE_NMPA = _get_env_bool("ENABLE_NMPA", True)

ENABLE_CDE_REF_LISTED = _get_env_bool("ENABLE_CDE_REF_LISTED", True)
ENABLE_CDE_PUB = _get_env_bool("ENABLE_CDE_PUB", True)
ENABLE_CDE_YYXZPJ = _get_env_bool("ENABLE_CDE_YYXZPJ", True)
ENABLE_CDE = ENABLE_CDE_PUB

ENABLE_PUBMED = _get_env_bool("ENABLE_PUBMED", True)
ENABLE_HEALTH_CANADA = _get_env_bool("ENABLE_HEALTH_CANADA", True)
ENABLE_ICH_M13A = _get_env_bool("ENABLE_ICH_M13A", False)

CDE_SEARCH_URL = "https://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml"
CDE_MAX_RECORDS = None
CDE_PAGE_LOAD_TIMEOUT = 20000
CDE_DETAIL_TIMEOUT = 20000

PUBMED_API_KEY = _get_env("PUBMED_API_KEY", "")

MAX_CONCURRENT_REQUESTS = _get_env_int("MAX_CONCURRENT_REQUESTS", 5)
REQUEST_TIMEOUT_SECONDS = _get_env_int("REQUEST_TIMEOUT_SECONDS", 60)

DATASOURCE_TIMEOUT_TIERS = {
    "fast": 15,
    "medium": 30,
    "slow": 60,
}

DATASOURCE_TIER_MAP = {
    "fda_drugs": "fast",
    "fda_guidance": "fast",
    "fda_review": "fast",
    "ema": "fast",
    "pubmed": "fast",
    "health_canada": "medium",
    "dailymed": "fast",
    "ich_m13a": "fast",
    "nmpa": "medium",
    "cde_yzxpj": "medium",
    "cde_reflisted": "medium",
    "pmda": "medium",
    "cde": "slow",
    "cde_pub": "slow",
}

def get_datasource_timeout(source_name: str) -> int:
    tier = DATASOURCE_TIER_MAP.get(source_name, "medium")
    return DATASOURCE_TIMEOUT_TIERS.get(tier, 30)

CACHE_TTL_DAYS = _get_env_int("CACHE_TTL_DAYS", 7)

CACHE_ENABLED = _get_env_bool("CACHE_ENABLED", True)
CACHE_TYPE = _get_env("CACHE_TYPE", "memory")
CACHE_TTL = _get_env_int("CACHE_TTL", 300)
CACHE_MAX_SIZE = _get_env_int("CACHE_MAX_SIZE", 1000)
REDIS_URL = _get_env("REDIS_URL", "")

ENABLE_LLM_CACHE = _get_env_bool("ENABLE_LLM_CACHE", True)
LLM_CACHE_MAX_SIZE = _get_env_int("LLM_CACHE_MAX_SIZE", 1000)
LLM_CACHE_TTL_SECONDS = _get_env_int("LLM_CACHE_TTL_SECONDS", 604800)

HEALTH_CHECK_TIMEOUT = _get_env_float("HEALTH_CHECK_TIMEOUT", 10.0)
HEALTH_CHECK_CACHE_TTL = _get_env_int("HEALTH_CHECK_CACHE_TTL", 60)

MINERU_API_KEY = _get_env("MINERU_API_KEY", "")
MINERU_AVAILABLE = bool(MINERU_API_KEY)

PDF_STORAGE_DIR = BASE_DIR / "cache"
MAX_PDF_SIZE_MB = _get_env_int("MAX_PDF_SIZE_MB", 50)

REPORT_TEMPLATE = _get_env("REPORT_TEMPLATE", "standard")
INCLUDE_SOURCE_LINKS = _get_env_bool("INCLUDE_SOURCE_LINKS", True)
OUTPUT_INCLUDE_ZIP = _get_env_bool("OUTPUT_INCLUDE_ZIP", True)

PORT = _get_env_int("PORT", 18765)
HOST = _get_env("HOST", "0.0.0.0")

RATE_LIMIT_ENABLED = _get_env_bool("RATE_LIMIT_ENABLED", True)
RATE_LIMIT_REQUESTS_PER_MINUTE = _get_env_int("RATE_LIMIT_REQUESTS_PER_MINUTE", 60)
RATE_LIMIT_REQUESTS_PER_HOUR = _get_env_int("RATE_LIMIT_REQUESTS_PER_HOUR", 1000)
RATE_LIMIT_BURST_SIZE = _get_env_int("RATE_LIMIT_BURST_SIZE", 10)
RATE_LIMIT_STRATEGY = _get_env("RATE_LIMIT_STRATEGY", "token_bucket")

CIRCUIT_BREAKER_ENABLED = _get_env_bool("CIRCUIT_BREAKER_ENABLED", True)
CIRCUIT_BREAKER_FAILURE_THRESHOLD = _get_env_int("CIRCUIT_BREAKER_FAILURE_THRESHOLD", 5)
CIRCUIT_BREAKER_SUCCESS_THRESHOLD = _get_env_int("CIRCUIT_BREAKER_SUCCESS_THRESHOLD", 3)
CIRCUIT_BREAKER_TIMEOUT = _get_env_int("CIRCUIT_BREAKER_TIMEOUT", 60)
CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS = _get_env_int("CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS", 3)

RESPONSE_COMPRESSION_ENABLED = _get_env_bool("RESPONSE_COMPRESSION_ENABLED", True)
RESPONSE_COMPRESSION_MIN_SIZE = _get_env_int("RESPONSE_COMPRESSION_MIN_SIZE", 1000)

API_MONITORING_ENABLED = _get_env_bool("API_MONITORING_ENABLED", True)
API_MONITORING_SLOW_REQUEST_THRESHOLD = _get_env_float("API_MONITORING_SLOW_REQUEST_THRESHOLD", 1.0)

CORS_ALLOWED_ORIGINS = _get_env("CORS_ALLOWED_ORIGINS", "")
CORS_ALLOWED_METHODS = _get_env("CORS_ALLOWED_METHODS", "GET,POST,PUT,DELETE,OPTIONS,PATCH")
CORS_ALLOWED_HEADERS = _get_env("CORS_ALLOWED_HEADERS", "*")
CORS_ALLOW_CREDENTIALS = _get_env_bool("CORS_ALLOW_CREDENTIALS", True)
CORS_MAX_AGE = _get_env_int("CORS_MAX_AGE", 600)

CSP_POLICY = _get_env("CSP_POLICY", "")
CSP_REPORT_ONLY = _get_env_bool("CSP_REPORT_ONLY", False)
CSP_REPORT_URI = _get_env("CSP_REPORT_URI", "")

HSTS_MAX_AGE = _get_env_int("HSTS_MAX_AGE", 31536000)
HSTS_INCLUDE_SUBDOMAINS = _get_env_bool("HSTS_INCLUDE_SUBDOMAINS", True)
HSTS_PRELOAD = _get_env_bool("HSTS_PRELOAD", False)

FORCE_HTTPS = _get_env_bool("FORCE_HTTPS", ENVIRONMENT == "production")
HTTPS_REDIRECT_CODE = _get_env_int("HTTPS_REDIRECT_CODE", 301)

X_FRAME_OPTIONS = _get_env("X_FRAME_OPTIONS", "DENY")
REFERRER_POLICY = _get_env("REFERRER_POLICY", "strict-origin-when-cross-origin")

RATE_LIMIT_WHITELIST = _get_env("RATE_LIMIT_WHITELIST", "")
RATE_LIMIT_BLACKLIST = _get_env("RATE_LIMIT_BLACKLIST", "")
API_RATE_LIMIT = _get_env_int("API_RATE_LIMIT", 10)
API_BURST = _get_env_int("API_BURST", 20)
GENERAL_RATE_LIMIT = _get_env_int("GENERAL_RATE_LIMIT", 30)
GENERAL_BURST = _get_env_int("GENERAL_BURST", 50)
CONNECTION_LIMIT = _get_env_int("CONNECTION_LIMIT", 10)

ALERT_ENABLED = _get_env_bool("ALERT_ENABLED", True)
ALERT_EVALUATION_INTERVAL = _get_env_int("ALERT_EVALUATION_INTERVAL", 60)

ALERT_EMAIL_ENABLED = _get_env_bool("ALERT_EMAIL_ENABLED", False)
ALERT_EMAIL_SMTP_HOST = _get_env("ALERT_EMAIL_SMTP_HOST", "smtp.example.com")
ALERT_EMAIL_SMTP_PORT = _get_env_int("ALERT_EMAIL_SMTP_PORT", 587)
ALERT_EMAIL_SMTP_USER = _get_env("ALERT_EMAIL_SMTP_USER", "")
ALERT_EMAIL_SMTP_PASSWORD = _get_env("ALERT_EMAIL_SMTP_PASSWORD", "")
ALERT_EMAIL_FROM = _get_env("ALERT_EMAIL_FROM", "")
ALERT_EMAIL_RECIPIENTS = [
    email.strip()
    for email in _get_env("ALERT_EMAIL_RECIPIENTS", "").split(",")
    if email.strip()
]

ALERT_WEBHOOK_ENABLED = _get_env_bool("ALERT_WEBHOOK_ENABLED", False)
ALERT_WEBHOOK_URL = _get_env("ALERT_WEBHOOK_URL", "")
ALERT_WEBHOOK_HEADERS = {}
webhook_headers_str = _get_env("ALERT_WEBHOOK_HEADERS", "")
if webhook_headers_str:
    try:
        ALERT_WEBHOOK_HEADERS = json.loads(webhook_headers_str)
    except (json.JSONDecodeError, ValueError):
        ALERT_WEBHOOK_HEADERS = {}
ALERT_WEBHOOK_TIMEOUT = _get_env_int("ALERT_WEBHOOK_TIMEOUT", 10)

ALERT_SLACK_ENABLED = _get_env_bool("ALERT_SLACK_ENABLED", False)
ALERT_SLACK_WEBHOOK = _get_env("ALERT_SLACK_WEBHOOK", "")
ALERT_SLACK_CHANNEL = _get_env("ALERT_SLACK_CHANNEL", "")

ALERT_DINGTALK_ENABLED = _get_env_bool("ALERT_DINGTALK_ENABLED", False)
ALERT_DINGTALK_WEBHOOK = _get_env("ALERT_DINGTALK_WEBHOOK", "")
ALERT_DINGTALK_SECRET = _get_env("ALERT_DINGTALK_SECRET", "")

ALERT_RULE_HEALTH_CHECK_ENABLED = _get_env_bool("ALERT_RULE_HEALTH_CHECK_ENABLED", True)
ALERT_RULE_HEALTH_CHECK_DURATION = _get_env_int("ALERT_RULE_HEALTH_CHECK_DURATION", 30)
ALERT_RULE_HEALTH_CHECK_COOLDOWN = _get_env_int("ALERT_RULE_HEALTH_CHECK_COOLDOWN", 300)

ALERT_RULE_ERROR_RATE_ENABLED = _get_env_bool("ALERT_RULE_ERROR_RATE_ENABLED", True)
ALERT_RULE_ERROR_RATE_THRESHOLD = _get_env_float("ALERT_RULE_ERROR_RATE_THRESHOLD", 0.1)
ALERT_RULE_ERROR_RATE_DURATION = _get_env_int("ALERT_RULE_ERROR_RATE_DURATION", 60)
ALERT_RULE_ERROR_RATE_COOLDOWN = _get_env_int("ALERT_RULE_ERROR_RATE_COOLDOWN", 300)

ALERT_RULE_RESPONSE_TIME_ENABLED = _get_env_bool("ALERT_RULE_RESPONSE_TIME_ENABLED", True)
ALERT_RULE_RESPONSE_TIME_THRESHOLD = _get_env_float("ALERT_RULE_RESPONSE_TIME_THRESHOLD", 2.0)
ALERT_RULE_RESPONSE_TIME_DURATION = _get_env_int("ALERT_RULE_RESPONSE_TIME_DURATION", 60)
ALERT_RULE_RESPONSE_TIME_COOLDOWN = _get_env_int("ALERT_RULE_RESPONSE_TIME_COOLDOWN", 300)

ALERT_RULE_CACHE_HIT_RATE_ENABLED = _get_env_bool("ALERT_RULE_CACHE_HIT_RATE_ENABLED", True)
ALERT_RULE_CACHE_HIT_RATE_THRESHOLD = _get_env_float("ALERT_RULE_CACHE_HIT_RATE_THRESHOLD", 0.5)
ALERT_RULE_CACHE_HIT_RATE_DURATION = _get_env_int("ALERT_RULE_CACHE_HIT_RATE_DURATION", 120)
ALERT_RULE_CACHE_HIT_RATE_COOLDOWN = _get_env_int("ALERT_RULE_CACHE_HIT_RATE_COOLDOWN", 600)

ALERT_RULE_MEMORY_ENABLED = _get_env_bool("ALERT_RULE_MEMORY_ENABLED", True)
ALERT_RULE_MEMORY_THRESHOLD = _get_env_int("ALERT_RULE_MEMORY_THRESHOLD", 90)
ALERT_RULE_MEMORY_DURATION = _get_env_int("ALERT_RULE_MEMORY_DURATION", 60)
ALERT_RULE_MEMORY_COOLDOWN = _get_env_int("ALERT_RULE_MEMORY_COOLDOWN", 300)

ALERT_RULE_DISK_ENABLED = _get_env_bool("ALERT_RULE_DISK_ENABLED", True)
ALERT_RULE_DISK_THRESHOLD = _get_env_int("ALERT_RULE_DISK_THRESHOLD", 90)
ALERT_RULE_DISK_DURATION = _get_env_int("ALERT_RULE_DISK_DURATION", 60)
ALERT_RULE_DISK_COOLDOWN = _get_env_int("ALERT_RULE_DISK_COOLDOWN", 600)

ALERT_RULE_CIRCUIT_BREAKER_ENABLED = _get_env_bool("ALERT_RULE_CIRCUIT_BREAKER_ENABLED", True)
ALERT_RULE_CIRCUIT_BREAKER_COOLDOWN = _get_env_int("ALERT_RULE_CIRCUIT_BREAKER_COOLDOWN", 60)

AUTH_ENABLED = _get_env_bool("AUTH_ENABLED", False)
JWT_SECRET = _get_env("JWT_SECRET", "")
JWT_EXPIRATION = _get_env_int("JWT_EXPIRATION", 3600)
JWT_ALGORITHM = _get_env("JWT_ALGORITHM", "HS256")
API_KEY_HEADER = _get_env("API_KEY_HEADER", "X-API-Key")
SESSION_TTL = _get_env_int("SESSION_TTL", 3600)
AUTH_MAX_API_KEYS_PER_USER = _get_env_int("AUTH_MAX_API_KEYS_PER_USER", 10)
AUTH_API_KEY_DEFAULT_EXPIRY = _get_env_int("AUTH_API_KEY_DEFAULT_EXPIRY", 2592000)
AUTH_AUDIT_LOG_MAX_ENTRIES = _get_env_int("AUTH_AUDIT_LOG_MAX_ENTRIES", 10000)
AUTH_REQUIRE_API_KEY_FOR_QUERY = _get_env_bool("AUTH_REQUIRE_API_KEY_FOR_QUERY", False)
AUTH_REQUIRE_API_KEY_FOR_EXPORT = _get_env_bool("AUTH_REQUIRE_API_KEY_FOR_EXPORT", False)
AUTH_ADMIN_API_KEY = _get_env("AUTH_ADMIN_API_KEY", "")


def validate_config() -> bool:
    """
    验证配置并打印摘要
    
    Returns:
        bool: 配置是否有效
    """
    validator = ConfigValidator()
    is_valid = validator.validate()
    
    errors = validator.get_errors()
    warnings = validator.get_warnings()
    
    if errors:
        logger.error("配置验证失败:")
        for error in errors:
            logger.error(f"  ❌ {error}")
    
    if warnings:
        logger.warning("配置警告:")
        for warning in warnings:
            logger.warning(f"  ⚠️ {warning}")
    
    return is_valid


def print_config_summary():
    """打印配置摘要（脱敏）"""
    def mask_key(key: str) -> str:
        if not key:
            return "(未配置)"
        if len(key) <= 8:
            return "***"
        return f"{key[:4]}...{key[-4:]}"
    
    def bool_str(value: bool) -> str:
        return "✅ 启用" if value else "❌ 禁用"
    
    cache_status = bool_str(CACHE_ENABLED)
    redis_status = "✅ 已配置" if REDIS_URL else "❌ 未配置"
    
    summary = f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                     PharmaIntel 配置摘要                                    ║
╠═══════════════════════════════════════════════════════════════════════════╣
║ 环境: {ENVIRONMENT:<20} 调试模式: {bool_str(DEBUG_MODE):<12}              ║
╠═══════════════════════════════════════════════════════════════════════════╣
║ LLM 配置                                                                    ║
║   Enabled: {bool_str(ENABLE_LLM):<10} Provider: {LLM_PROVIDER:<15}                          ║
║   Model: {getattr(sys.modules[__name__], f'{LLM_PROVIDER.upper()}_MODEL', 'N/A'):<20} Temperature: {LLM_TEMPERATURE:<6}          ║
║   MaxTokens: {LLM_MAX_TOKENS:<8} Timeout: {LLM_TIMEOUT_SECONDS}s                                     ║
║   Minimax Key: {mask_key(MINIMAX_API_KEY):<20}                                  ║
║   OpenAI Key: {mask_key(OPENAI_API_KEY):<20}                                    ║
║   Anthropic Key: {mask_key(ANTHROPIC_API_KEY):<20}                                ║
╠═══════════════════════════════════════════════════════════════════════════╣
║ 数据源状态                                                                   ║
║   FDA Drugs: {bool_str(ENABLE_FDA_DRUGS):<10} FDA Guidance: {bool_str(ENABLE_FDA_GUIDANCE):<10}           ║
║   EMA: {bool_str(ENABLE_EMA):<15} PMDA: {bool_str(ENABLE_PMDA):<15}             ║
║   CDE参比: {bool_str(ENABLE_CDE_REF_LISTED):<12} CDE公示: {bool_str(ENABLE_CDE_PUB):<12}             ║
║   PubMed: {bool_str(ENABLE_PUBMED):<13} ICH M13A: {bool_str(ENABLE_ICH_M13A):<10}             ║
╠═══════════════════════════════════════════════════════════════════════════╣
║ 缓存配置                                                                     ║
║   状态: {cache_status:<10} 类型: {CACHE_TYPE:<10} TTL: {CACHE_TTL}s              ║
║   最大条目: {CACHE_MAX_SIZE:<8} Redis: {redis_status:<12}                        ║
╠═══════════════════════════════════════════════════════════════════════════╣
║ 服务配置                                                                     ║
║   Host: {HOST:<15} Port: {PORT:<8}                                  ║
║   并发数: {MAX_CONCURRENT_REQUESTS:<5} 超时: {REQUEST_TIMEOUT_SECONDS}s  文件缓存: {CACHE_TTL_DAYS}天            ║
╚═══════════════════════════════════════════════════════════════════════════╝
"""
    print(summary)


def get_config_dict() -> Dict[str, Any]:
    return {
        "environment": ENVIRONMENT,
        "debug_mode": DEBUG_MODE,
        "llm_provider": LLM_PROVIDER,
        "llm_enabled": ENABLE_LLM,
        "llm_temperature": LLM_TEMPERATURE,
        "llm_max_tokens": LLM_MAX_TOKENS,
        "llm_timeout_seconds": LLM_TIMEOUT_SECONDS,
        "llm_configured": bool(
            MINIMAX_API_KEY or OPENAI_API_KEY or ANTHROPIC_API_KEY
        ),
        "port": PORT,
        "host": HOST,
        "features": {
            "enable_fda_drugs": ENABLE_FDA_DRUGS,
            "enable_fda_guidance": ENABLE_FDA_GUIDANCE,
            "enable_fda_review": ENABLE_FDA_REVIEW,
            "enable_ema": ENABLE_EMA,
            "enable_pmda": ENABLE_PMDA,
            "enable_nmpa": ENABLE_NMPA,
            "enable_cde_ref_listed": ENABLE_CDE_REF_LISTED,
            "enable_cde_pub": ENABLE_CDE_PUB,
            "enable_cde_yzxpj": ENABLE_CDE_YYXZPJ,
            "enable_pubmed": ENABLE_PUBMED,
            "enable_ich_m13a": ENABLE_ICH_M13A,
        },
        "request": {
            "max_concurrent": MAX_CONCURRENT_REQUESTS,
            "timeout_seconds": REQUEST_TIMEOUT_SECONDS,
            "cache_ttl_days": CACHE_TTL_DAYS,
        },
        "cache": {
            "enabled": CACHE_ENABLED,
            "type": CACHE_TYPE,
            "ttl": CACHE_TTL,
            "max_size": CACHE_MAX_SIZE,
            "redis_configured": bool(REDIS_URL),
        },
        "rate_limit": {
            "enabled": RATE_LIMIT_ENABLED,
            "requests_per_minute": RATE_LIMIT_REQUESTS_PER_MINUTE,
            "requests_per_hour": RATE_LIMIT_REQUESTS_PER_HOUR,
            "burst_size": RATE_LIMIT_BURST_SIZE,
            "strategy": RATE_LIMIT_STRATEGY,
        },
        "circuit_breaker": {
            "enabled": CIRCUIT_BREAKER_ENABLED,
            "failure_threshold": CIRCUIT_BREAKER_FAILURE_THRESHOLD,
            "success_threshold": CIRCUIT_BREAKER_SUCCESS_THRESHOLD,
            "timeout": CIRCUIT_BREAKER_TIMEOUT,
            "half_open_max_calls": CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS,
        },
        "performance": {
            "compression_enabled": RESPONSE_COMPRESSION_ENABLED,
            "compression_min_size": RESPONSE_COMPRESSION_MIN_SIZE,
            "monitoring_enabled": API_MONITORING_ENABLED,
            "slow_request_threshold": API_MONITORING_SLOW_REQUEST_THRESHOLD,
        },
        "network_security": {
            "cors": {
                "allowed_origins": CORS_ALLOWED_ORIGINS.split(",") if CORS_ALLOWED_ORIGINS else [],
                "allow_credentials": CORS_ALLOW_CREDENTIALS,
                "max_age": CORS_MAX_AGE,
            },
            "csp": {
                "policy": CSP_POLICY,
                "report_only": CSP_REPORT_ONLY,
                "report_uri": CSP_REPORT_URI,
            },
            "hsts": {
                "max_age": HSTS_MAX_AGE,
                "include_subdomains": HSTS_INCLUDE_SUBDOMAINS,
                "preload": HSTS_PRELOAD,
            },
            "https": {
                "force_https": FORCE_HTTPS,
                "redirect_code": HTTPS_REDIRECT_CODE,
            },
            "headers": {
                "x_frame_options": X_FRAME_OPTIONS,
                "referrer_policy": REFERRER_POLICY,
            },
            "rate_limit": {
                "api_rate_limit": API_RATE_LIMIT,
                "api_burst": API_BURST,
                "general_rate_limit": GENERAL_RATE_LIMIT,
                "general_burst": GENERAL_BURST,
                "connection_limit": CONNECTION_LIMIT,
            },
        },
        "alerting": {
            "enabled": ALERT_ENABLED,
            "evaluation_interval": ALERT_EVALUATION_INTERVAL,
            "channels": {
                "email": ALERT_EMAIL_ENABLED,
                "webhook": ALERT_WEBHOOK_ENABLED,
                "slack": ALERT_SLACK_ENABLED,
                "dingtalk": ALERT_DINGTALK_ENABLED,
            },
            "rules": {
                "health_check": ALERT_RULE_HEALTH_CHECK_ENABLED,
                "error_rate": ALERT_RULE_ERROR_RATE_ENABLED,
                "response_time": ALERT_RULE_RESPONSE_TIME_ENABLED,
                "cache_hit_rate": ALERT_RULE_CACHE_HIT_RATE_ENABLED,
                "memory": ALERT_RULE_MEMORY_ENABLED,
                "disk": ALERT_RULE_DISK_ENABLED,
                "circuit_breaker": ALERT_RULE_CIRCUIT_BREAKER_ENABLED,
            },
        },
        "auth": {
            "enabled": AUTH_ENABLED,
            "jwt_expiration": JWT_EXPIRATION,
            "api_key_header": API_KEY_HEADER,
            "session_ttl": SESSION_TTL,
            "max_api_keys_per_user": AUTH_MAX_API_KEYS_PER_USER,
            "require_api_key_for_query": AUTH_REQUIRE_API_KEY_FOR_QUERY,
            "require_api_key_for_export": AUTH_REQUIRE_API_KEY_FOR_EXPORT,
        },
    }


_initialized = False


def init_config(validate: bool = True, print_summary: bool = False):
    """
    初始化配置
    
    Args:
        validate: 是否验证配置
        print_summary: 是否打印配置摘要
    """
    global _initialized
    
    if _initialized:
        return
    
    if validate:
        is_valid = validate_config()
        if not is_valid:
            logger.warning("配置验证存在问题，部分功能可能受限")
    
    if print_summary:
        print_config_summary()
    
    _initialized = True


DATASOURCES_CONFIG: Dict[str, Dict[str, Any]] = {
    "cde_reflisted": {
        "name": "CDE 参比制剂目录",
        "name_en": "CDE Reflisted Drugs",
        "icon": "🇨🇳",
        "source_module": "sources.cde_reflisted",
        "query_function": "query",
        "enabled": True,
        "timeout": 30,
        "order": 1,
        "result_key": "cde_reflisted"
    },
    "fda": {
        "name": "FDA (openFDA)",
        "name_en": "FDA (openFDA)",
        "icon": "🇺🇸",
        "source_module": "sources.fda_drugs",
        "query_function": "query",
        "enabled": True,
        "timeout": 30,
        "order": 2,
        "result_key": "fda"
    },
    "fda_guid": {
        "name": "FDA PSG",
        "name_en": "FDA Product-Specific Guidance",
        "icon": "📋",
        "source_module": "sources.fda_guidance",
        "query_function": "query",
        "enabled": True,
        "timeout": 25,
        "order": 3,
        "result_key": "fda_guid"
    },
    "cde_trials": {
        "name": "CDE 临床试验",
        "name_en": "CDE Clinical Trials",
        "icon": "🔬",
        "source_module": "sources.cde",
        "query_function": "query",
        "enabled": True,
        "timeout": 25,
        "order": 4,
        "result_key": "cde_trials"
    },
    "ema": {
        "name": "EMA",
        "name_en": "European Medicines Agency",
        "icon": "🇪🇺",
        "source_module": "sources.ema",
        "query_function": "query",
        "enabled": True,
        "timeout": 25,
        "order": 5,
        "result_key": "ema"
    },
    "pmda": {
        "name": "PMDA",
        "name_en": "Pharmaceuticals and Medical Devices Agency",
        "icon": "🇯🇵",
        "source_module": "sources.pmda",
        "query_function": "query",
        "enabled": True,
        "timeout": 20,
        "order": 6,
        "result_key": "pmda"
    },
    "nmpa": {
        "name": "NMPA",
        "name_en": "National Medical Products Administration",
        "icon": "🏥",
        "source_module": "sources.nmpa",
        "query_function": "query",
        "enabled": True,
        "timeout": 20,
        "order": 7,
        "result_key": "nmpa"
    },
    "fda_review": {
        "name": "FDA Review",
        "name_en": "FDA Review Documents",
        "icon": "📝",
        "source_module": "sources.fda_review",
        "query_function": "query",
        "enabled": True,
        "timeout": 20,
        "order": 8,
        "result_key": "fda_review"
    },
    "cde_yzxpj": {
        "name": "CDE 一致性评价",
        "name_en": "CDE Consistency Evaluation",
        "icon": "✅",
        "source_module": "sources.cde_yzxpj",
        "query_function": "query",
        "enabled": True,
        "timeout": 20,
        "order": 9,
        "result_key": "cde_yzxpj"
    },
    "pubmed": {
        "name": "PubMed",
        "name_en": "PubMed Literature Search",
        "icon": "📚",
        "source_module": "sources.pubmed",
        "query_function": "query",
        "enabled": True,
        "timeout": 15,
        "order": 10,
        "result_key": "pubmed"
    },
    "dailymed": {
        "name": "DailyMed",
        "name_en": "DailyMed Drug Information",
        "icon": "💊",
        "source_module": "sources.dailymed",
        "query_function": "query",
        "enabled": True,
        "timeout": 15,
        "order": 11,
        "result_key": "dailymed"
    },
    "ich_m13a": {
        "name": "ICH M13A",
        "name_en": "ICH M13A Guideline Check",
        "icon": "🌐",
        "source_module": "sources.ich_m13a",
        "query_function": "check_low_risk",
        "enabled": ENABLE_ICH_M13A,
        "timeout": 10,
        "order": 12,
        "result_key": "ich_m13a"
    },
    "health_canada": {
        "name": "Health Canada",
        "name_en": "Health Canada DPD metadata candidates",
        "icon": "🇨🇦",
        "source_module": "sources.health_canada",
        "query_function": "query",
        "enabled": ENABLE_HEALTH_CANADA,
        "timeout": 30,
        "order": 13,
        "result_key": "health_canada"
    }
}


def get_enabled_datasources() -> List[Dict[str, Any]]:
    """返回所有 enabled=True 的数据源，按 order 升序排列"""
    return sorted(
        [ds for ds in DATASOURCES_CONFIG.values() if ds.get("enabled", False)],
        key=lambda x: x.get("order", 999)
    )


def get_datasource_by_id(ds_id: str) -> Optional[Dict[str, Any]]:
    """根据数据源 ID 返回单个配置字典，未找到时返回 None"""
    return DATASOURCES_CONFIG.get(ds_id)


def get_datasource_query_fn(datasource_id: str) -> Callable:
    """
    动态导入指定数据源的查询函数

    Args:
        datasource_id: 数据源标识符（如 'fda', 'ema' 等）

    Returns:
        可调用的查询函数

    Raises:
        ImportError: 模块或函数不存在
        KeyError: datasource_id 无效
    """
    config = get_datasource_by_id(datasource_id)
    if config is None:
        raise KeyError(f"未知的数据源 ID: {datasource_id}")

    module_path = config["source_module"]
    func_name = config["query_function"]

    try:
        module = importlib.import_module(module_path)
    except ImportError as e:
        raise ImportError(
            f"无法导入数据源模块 '{module_path}': {e}"
        ) from e

    query_fn = getattr(module, func_name, None)
    if query_fn is None or not callable(query_fn):
        raise ImportError(
            f"模块 '{module_path}' 中不存在可调用函数 '{func_name}'"
        )

    return query_fn


if __name__ == "__main__":
    init_config(validate=True, print_summary=True)
