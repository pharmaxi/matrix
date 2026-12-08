"""
PharmaIntel 结构化日志配置模块

特性：
- 结构化日志格式（JSON）
- 日志级别控制
- 敏感信息脱敏
- 日志轮转和归档
- 请求ID追踪
- 多输出目标（控制台 + 文件）

使用方法：
    from logging_config import setup_logging, get_logger
    
    # 初始化日志系统（在应用启动时调用一次）
    setup_logging()
    
    # 获取 logger
    logger = get_logger(__name__)
    
    # 记录日志
    logger.info("操作完成", extra={"drug_name": "metformin", "source": "FDA"})
"""

import json
import logging
import logging.handlers
import os
import re
import sys
import threading
import uuid
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


_log_context: ContextVar[Dict[str, Any]] = ContextVar("log_context", default={})

SENSITIVE_PATTERNS: Dict[str, re.Pattern] = {
    "api_key": re.compile(
        r"(api[_-]?key|apikey|token|secret|password|pwd|credential)[\"']?\s*[:=]\s*[\"']?[a-zA-Z0-9_\-]{8,}[\"']?",
        re.IGNORECASE
    ),
    "bearer_token": re.compile(
        r"bearer\s+[a-zA-Z0-9_\-\.]+",
        re.IGNORECASE
    ),
    "jwt": re.compile(
        r"eyJ[a-zA-Z0-9_\-]+\.eyJ[a-zA-Z0-9_\-]+\.[a-zA-Z0-9_\-]+"
    ),
    "email": re.compile(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    ),
    "phone_cn": re.compile(
        r"(?:\+86)?1[3-9]\d{9}"
    ),
    "id_card_cn": re.compile(
        r"\d{17}[\dXx]"
    ),
    "credit_card": re.compile(
        r"\b(?:\d{4}[-\s]?){3}\d{4}\b"
    ),
    "ip_address": re.compile(
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    ),
}

SENSITIVE_KEYS: Set[str] = {
    "password", "pwd", "pass", "secret", "token", "api_key", "apikey",
    "authorization", "auth", "credential", "private_key", "privatekey",
    "access_token", "refresh_token", "session_id", "sessionid",
    "minimax_api_key", "openai_api_key", "anthropic_api_key",
    "pubmed_api_key", "mineru_api_key", "openai_api_key_third",
}

MASK_STRATEGIES = {
    "full": lambda s: "***MASKED***",
    "partial": lambda s: s[:2] + "****" + s[-2:] if len(s) > 4 else "***",
    "hash": lambda s: f"***{hash(s) % 10000:04d}***",
    "type": lambda s: f"***{type(s).__name__}***",
}


def get_request_id() -> str:
    """获取当前请求ID"""
    ctx = _log_context.get()
    if "request_id" not in ctx:
        ctx["request_id"] = str(uuid.uuid4())[:8]
        _log_context.set(ctx)
    return ctx["request_id"]


def set_request_id(request_id: Optional[str] = None) -> str:
    """设置请求ID"""
    rid = request_id or str(uuid.uuid4())[:8]
    ctx = _log_context.get()
    ctx["request_id"] = rid
    _log_context.set(ctx)
    return rid


def set_log_context(**kwargs):
    """设置日志上下文"""
    ctx = _log_context.get()
    ctx.update(kwargs)
    _log_context.set(ctx)


def clear_log_context():
    """清除日志上下文"""
    _log_context.set({})


def mask_sensitive_value(value: str, pattern_name: str = "default") -> str:
    """
    脱敏敏感值
    
    Args:
        value: 原始值
        pattern_name: 脱敏策略名称
    
    Returns:
        脱敏后的值
    """
    if not isinstance(value, str):
        value = str(value)
    
    if not value:
        return value
    
    strategy = MASK_STRATEGIES.get(pattern_name, MASK_STRATEGIES["full"])
    return strategy(value)


def sanitize_dict(data: Dict[str, Any], max_depth: int = 10) -> Dict[str, Any]:
    """
    递归脱敏字典中的敏感信息
    
    Args:
        data: 原始字典
        max_depth: 最大递归深度
    
    Returns:
        脱敏后的字典
    """
    if max_depth <= 0:
        return {"_truncated": "max depth exceeded"}
    
    if not isinstance(data, dict):
        return data
    
    result = {}
    for key, value in data.items():
        key_lower = key.lower().replace("-", "_")
        
        if key_lower in SENSITIVE_KEYS:
            if isinstance(value, str) and value:
                result[key] = mask_sensitive_value(value, "partial")
            else:
                result[key] = "***MASKED***"
        elif isinstance(value, dict):
            result[key] = sanitize_dict(value, max_depth - 1)
        elif isinstance(value, list):
            result[key] = [
                sanitize_dict(item, max_depth - 1) if isinstance(item, dict) else item
                for item in value
            ]
        elif isinstance(value, str):
            result[key] = sanitize_string(value)
        else:
            result[key] = value
    
    return result


def sanitize_string(text: str) -> str:
    """
    脱敏字符串中的敏感信息
    
    Args:
        text: 原始字符串
    
    Returns:
        脱敏后的字符串
    """
    if not isinstance(text, str):
        return text
    
    result = text
    
    for pattern_name, pattern in SENSITIVE_PATTERNS.items():
        matches = pattern.findall(result)
        for match in matches:
            if isinstance(match, tuple):
                match = match[0] if match[0] else match[1] if len(match) > 1 else ""
            if match and len(str(match)) > 4:
                masked = mask_sensitive_value(str(match), "partial")
                result = result.replace(str(match), masked)
    
    return result


class StructuredFormatter(logging.Formatter):
    """结构化日志格式化器（JSON格式）"""
    
    def __init__(
        self,
        include_extra: bool = True,
        sanitize: bool = True,
        json_indent: Optional[int] = None,
    ):
        super().__init__()
        self.include_extra = include_extra
        self.sanitize = sanitize
        self.json_indent = json_indent
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        ctx = _log_context.get()
        if ctx:
            log_data["context"] = ctx
        
        if record.exc_info:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]) if record.exc_info[1] else None,
                "traceback": self.formatException(record.exc_info),
            }
        
        if self.include_extra:
            extra_fields = {}
            for key, value in record.__dict__.items():
                if key not in {
                    "name", "msg", "args", "created", "filename", "funcName",
                    "levelname", "levelno", "lineno", "module", "msecs",
                    "pathname", "process", "processName", "relativeCreated",
                    "stack_info", "exc_info", "exc_text", "thread", "threadName",
                    "message", "asctime",
                }:
                    extra_fields[key] = value
            
            if extra_fields:
                if self.sanitize:
                    extra_fields = sanitize_dict(extra_fields)
                log_data["extra"] = extra_fields
        
        if self.sanitize:
            log_data["message"] = sanitize_string(log_data["message"])
        
        try:
            return json.dumps(log_data, ensure_ascii=False, indent=self.json_indent, default=str)
        except (TypeError, ValueError):
            return str(log_data)


class HumanReadableFormatter(logging.Formatter):
    """人类可读格式化器（带颜色）"""
    
    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[35m",  # Magenta
        "RESET": "\033[0m",
    }
    
    def __init__(self, sanitize: bool = True, use_colors: bool = True):
        super().__init__()
        self.sanitize = sanitize
        self.use_colors = use_colors
    
    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level = record.levelname
        
        if self.use_colors and sys.stdout.isatty():
            color = self.COLORS.get(level, self.COLORS["RESET"])
            reset = self.COLORS["RESET"]
            level_str = f"{color}{level:8}{reset}"
        else:
            level_str = f"{level:8}"
        
        ctx = _log_context.get()
        request_id = ctx.get("request_id", "")
        request_id_str = f"[{request_id}] " if request_id else ""
        
        message = record.getMessage()
        if self.sanitize:
            message = sanitize_string(message)
        
        log_line = f"{timestamp} | {level_str} | {record.name:20} | {request_id_str}{message}"
        
        if record.exc_info:
            log_line += f"\n{self.formatException(record.exc_info)}"
        
        return log_line


class SensitiveDataFilter(logging.Filter):
    """敏感数据过滤器"""
    
    def __init__(self, sanitize: bool = True):
        super().__init__()
        self.sanitize = sanitize
    
    def filter(self, record: logging.LogRecord) -> bool:
        if self.sanitize:
            record.msg = sanitize_string(str(record.msg))
            if record.args:
                record.args = tuple(
                    sanitize_string(str(arg)) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        return True


class LogLevelManager:
    """日志级别管理器"""
    
    DEFAULT_LEVELS = {
        "development": logging.DEBUG,
        "staging": logging.INFO,
        "production": logging.INFO,
    }
    
    MODULE_LEVELS = {
        "httpx": logging.WARNING,
        "httpcore": logging.WARNING,
        "urllib3": logging.WARNING,
        "asyncio": logging.WARNING,
        "multipart": logging.WARNING,
        "watchfiles": logging.WARNING,
    }
    
    @classmethod
    def get_level(cls, environment: str = None) -> int:
        """获取日志级别"""
        env = environment or os.getenv("ENVIRONMENT", "development")
        return cls.DEFAULT_LEVELS.get(env, logging.INFO)
    
    @classmethod
    def apply_module_levels(cls):
        """应用模块级别配置"""
        for module, level in cls.MODULE_LEVELS.items():
            logging.getLogger(module).setLevel(level)


class LogRotator:
    """日志轮转配置"""
    
    @staticmethod
    def get_file_handler(
        log_dir: Path,
        log_name: str = "pharmaintel",
        max_bytes: int = 10 * 1024 * 1024,  # 10MB
        backup_count: int = 5,
        encoding: str = "utf-8",
    ) -> logging.Handler:
        """获取按大小轮转的文件处理器"""
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"{log_name}.log"
        
        handler = logging.handlers.RotatingFileHandler(
            filename=str(log_file),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding=encoding,
        )
        return handler
    
    @staticmethod
    def get_timed_handler(
        log_dir: Path,
        log_name: str = "pharmaintel",
        when: str = "midnight",
        interval: int = 1,
        backup_count: int = 30,
        encoding: str = "utf-8",
    ) -> logging.Handler:
        """获取按时间轮转的文件处理器"""
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"{log_name}.log"
        
        handler = logging.handlers.TimedRotatingFileHandler(
            filename=str(log_file),
            when=when,
            interval=interval,
            backupCount=backup_count,
            encoding=encoding,
        )
        return handler


_logging_initialized = False
_loggers: Dict[str, logging.Logger] = {}


def setup_logging(
    log_level: int = None,
    log_dir: Path = None,
    environment: str = None,
    json_format: bool = None,
    sanitize: bool = True,
    console_output: bool = True,
    file_output: bool = True,
    rotation_type: str = "size",
    max_bytes: int = 10 * 1024 * 1024,
    backup_count: int = 5,
) -> None:
    """
    初始化日志系统
    
    Args:
        log_level: 日志级别（默认根据环境自动选择）
        log_dir: 日志目录（默认为 logs/）
        environment: 环境名称
        json_format: 是否使用JSON格式（默认生产环境使用）
        sanitize: 是否脱敏敏感信息
        console_output: 是否输出到控制台
        file_output: 是否输出到文件
        rotation_type: 轮转类型（"size" 或 "time"）
        max_bytes: 单个日志文件最大大小
        backup_count: 保留的日志文件数量
    """
    global _logging_initialized
    
    if _logging_initialized:
        return
    
    env = environment or os.getenv("ENVIRONMENT", "development")
    
    if log_level is None:
        log_level = LogLevelManager.get_level(env)
    
    if json_format is None:
        json_format = env == "production"
    
    if log_dir is None:
        log_dir = Path(__file__).parent / "logs"
    
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    root_logger.addFilter(SensitiveDataFilter(sanitize=sanitize))
    
    handlers: List[logging.Handler] = []
    
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)
        
        if json_format:
            console_handler.setFormatter(StructuredFormatter(sanitize=sanitize))
        else:
            console_handler.setFormatter(HumanReadableFormatter(sanitize=sanitize))
        
        handlers.append(console_handler)
    
    if file_output:
        if rotation_type == "time":
            file_handler = LogRotator.get_timed_handler(
                log_dir=log_dir,
                backup_count=backup_count,
            )
        else:
            file_handler = LogRotator.get_file_handler(
                log_dir=log_dir,
                max_bytes=max_bytes,
                backup_count=backup_count,
            )
        
        file_handler.setLevel(log_level)
        file_handler.setFormatter(StructuredFormatter(sanitize=sanitize))
        handlers.append(file_handler)
        
        error_handler = LogRotator.get_file_handler(
            log_dir=log_dir,
            log_name="pharmaintel_error",
            max_bytes=max_bytes,
            backup_count=backup_count,
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(StructuredFormatter(sanitize=sanitize))
        handlers.append(error_handler)
    
    for handler in handlers:
        root_logger.addHandler(handler)
    
    LogLevelManager.apply_module_levels()
    
    _logging_initialized = True
    
    root_logger.info(
        "日志系统初始化完成",
        extra={
            "log_level": logging.getLevelName(log_level),
            "environment": env,
            "json_format": json_format,
            "sanitize": sanitize,
            "log_dir": str(log_dir),
        }
    )


def get_logger(name: str = None) -> logging.Logger:
    """
    获取 Logger 实例
    
    Args:
        name: Logger 名称（默认为调用模块名）
    
    Returns:
        Logger 实例
    """
    if name is None:
        frame = sys._getframe(1)
        name = frame.f_globals.get("__name__", "root")
    
    if name not in _loggers:
        _loggers[name] = logging.getLogger(name)
    
    return _loggers[name]


class LogContext:
    """日志上下文管理器"""
    
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.old_context = None
    
    def __enter__(self):
        self.old_context = _log_context.get().copy()
        ctx = _log_context.get()
        ctx.update(self.kwargs)
        _log_context.set(ctx)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        _log_context.set(self.old_context or {})
        return False


def log_function_call(func):
    """函数调用日志装饰器"""
    import functools
    
    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        logger = get_logger(func.__module__)
        func_name = func.__qualname__
        
        logger.debug(f"调用函数: {func_name}", extra={"args_count": len(args), "kwargs_keys": list(kwargs.keys())})
        
        try:
            result = func(*args, **kwargs)
            logger.debug(f"函数返回: {func_name}")
            return result
        except Exception as e:
            logger.error(f"函数异常: {func_name}", extra={"error": str(e)}, exc_info=True)
            raise
    
    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        logger = get_logger(func.__module__)
        func_name = func.__qualname__
        
        logger.debug(f"调用异步函数: {func_name}", extra={"args_count": len(args), "kwargs_keys": list(kwargs.keys())})
        
        try:
            result = await func(*args, **kwargs)
            logger.debug(f"异步函数返回: {func_name}")
            return result
        except Exception as e:
            logger.error(f"异步函数异常: {func_name}", extra={"error": str(e)}, exc_info=True)
            raise
    
    import asyncio
    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


def configure_third_party_logging():
    """配置第三方库的日志级别"""
    third_party_loggers = {
        "httpx": logging.WARNING,
        "httpcore": logging.WARNING,
        "urllib3": logging.WARNING,
        "asyncio": logging.WARNING,
        "multipart": logging.WARNING,
        "watchfiles": logging.WARNING,
        "uvicorn": logging.INFO,
        "uvicorn.access": logging.WARNING,
        "uvicorn.error": logging.INFO,
    }
    
    for logger_name, level in third_party_loggers.items():
        logging.getLogger(logger_name).setLevel(level)


if __name__ == "__main__":
    setup_logging(environment="development", json_format=False)
    
    logger = get_logger(__name__)
    
    logger.debug("调试消息")
    logger.info("信息消息")
    logger.warning("警告消息")
    logger.error("错误消息")
    
    logger.info("测试敏感信息脱敏", extra={
        "api_key": "sk-1234567890abcdef",
        "password": "mysecretpassword",
        "email": "user@example.com",
        "normal_data": "这是正常数据",
    })
    
    with LogContext(drug_name="metformin", source="FDA"):
        logger.info("查询药品信息")
        set_request_id("test-123")
        logger.info("处理请求")
    
    print("\n日志系统测试完成")
