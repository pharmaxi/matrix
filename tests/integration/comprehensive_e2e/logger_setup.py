# -*- coding: utf-8 -*-
"""
日志系统配置 - 同时输出到控制台和文件

支持:
  - 控制台彩色输出
  - 文件日志（保存至 output/<run_id>/logs/ 目录）
  - verbose 级别控制
  - 自动按测试运行隔离日志目录
"""
import sys
import os
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional

_LOG_FORMAT = "[%(asctime)s] %(levelname)-8s [%(name)s] %(message)s"
_LOG_DATEFMT = "%H:%M:%S"
_VERBOSE_LOG_FORMAT = "[%(asctime)s.%(msecs)03d] %(levelname)-8s [%(name)s:%(lineno)d] %(message)s"

_COLOR_MAP = {
    logging.DEBUG: "\033[36m",
    logging.INFO: "\033[32m",
    logging.WARNING: "\033[33m",
    logging.ERROR: "\033[31m",
    logging.CRITICAL: "\033[1;31m",
}
_RESET = "\033[0m"


class _ColorStreamHandler(logging.StreamHandler):
    """支持ANSI颜色的控制台Handler"""

    def emit(self, record):
        try:
            color = _COLOR_MAP.get(record.levelno, "")
            record.msg = f"{color}{record.msg}{_RESET}"
            super().emit(record)
        except Exception:
            self.handleError(record)


_global_logger_cache = {}


def setup_logger(
    name: str,
    log_dir: Optional[Path] = None,
    verbose: bool = False,
    level: int = logging.INFO,
) -> logging.Logger:
    """
    创建或获取已配置的logger实例

    Args:
        name: logger名称，通常使用 __name__
        log_dir: 日志文件输出目录，为None则仅控制台输出
        verbose: 是否启用详细模式（显示行号、毫秒等）
        level: 基础日志级别

    Returns:
        配置好的 Logger 实例
    """
    cache_key = (name, str(log_dir), verbose)
    if cache_key in _global_logger_cache:
        return _global_logger_cache[cache_key]

    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG if verbose else level)

    console_handler = _ColorStreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else level)
    console_fmt = logging.Formatter(_VERBOSE_LOG_FORMAT if verbose else _LOG_FORMAT, datefmt=_LOG_DATEFMT)
    console_handler.setFormatter(console_fmt)
    logger.addHandler(console_handler)

    if log_dir is not None:
        logs_subdir = log_dir / "logs"
        logs_subdir.mkdir(parents=True, exist_ok=True)
        safe_name = name.replace(".", "_")
        log_file = logs_subdir / f"{safe_name}.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8", mode="a")
        file_handler.setLevel(logging.DEBUG)
        file_fmt = logging.Formatter(
            "[%(asctime)s.%(msecs)03d] %(levelname)-8s [%(name)s:%(lineno)d] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(file_fmt)
        logger.addHandler(file_handler)
        logger.debug("日志文件已初始化: %s", log_file)

    _global_logger_cache[cache_key] = logger
    return logger


def get_framework_logger(output_dir: Optional[Path] = None, verbose: bool = False) -> logging.Logger:
    """获取框架主logger（便捷方法）"""
    return setup_logger("comprehensive_e2e", log_dir=output_dir, verbose=verbose)


def create_run_log_dir(base_output_dir: Path) -> Path:
    """
    创建本次测试运行的日志目录

    Args:
        base_output_dir: 基础输出目录（如 output/）

    Returns:
        本次运行专用目录，格式: output/comprehensive_e2e_YYYYMMDD_HHMMSS/
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = base_output_dir / f"comprehensive_e2e_{ts}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "logs").mkdir(exist_ok=True)
    (run_dir / "test_cases").mkdir(exist_ok=True)
    (run_dir / "error_scenarios").mkdir(exist_ok=True)
    return run_dir
