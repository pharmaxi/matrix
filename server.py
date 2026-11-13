"""
server.py — PharmaIntel HTTP API 服务
将 main.py 的查询 pipeline 封装为 REST 接口，供前端调用。

运行：
    python server.py

本地访问：http://localhost:18765
局域网访问：http://<你电脑IP>:18765
外网暴露：搭配内网穿透（ngrok / Cloudflare Tunnel）

v2.8 更新：
  - 新增并发限制和超时控制，防止系统过载
  - 集成 validation.py 安全防护模块
  - 增强 XSS/SQL 注入防护
  - 添加 CSRF 防护
  - 全局验证中间件
"""

import sys
import io
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import asyncio
import uuid
import time
import os
import sys
import traceback
import logging
import re
import html
import json
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from typing import Optional, List
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor

from logging_config import setup_logging, get_logger, set_request_id, LogContext, clear_log_context

logger = get_logger(__name__)


def _download_disposition(filename: str) -> str:
    """ASCII-safe header plus the real UTF-8 download name (RFC 5987)."""
    fallback = ''.join(c for c in filename if c.isascii() and (c.isalnum() or c in '._- ')).strip(' .')
    fallback = fallback or 'Matrix-download'
    return f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(filename, safe="")}'

# ── 路径设置 ──────────────────────────────────────────
BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))

import config
from sources import (
    fda_drugs, fda_guidance, ema, pmda, nmpa, cde, pubmed, ich_m13a
)
from parser import label_parser, review_parser, clinical_parser
from llm_integration import generate_report, generate_dual_report, _retrieval_state
from report_generator import save_report
from drug_form_spec import (
    DrugQueryValidator,
    get_dosage_form_options,
    get_specification_options,
    validate_dosage_form,
    validate_specification,
    generate_genui_form_config,
)
from validation import (
    validate_drug_name as secure_validate_drug_name,
    validate_dosage_form as secure_validate_dosage_form,
    validate_specification as secure_validate_specification,
    sanitize_input as secure_sanitize_input,
    detect_sql_injection,
    detect_xss,
    escape_html,
    escape_json,
    sanitize_for_json,
    generate_csrf_token,
    validate_csrf_token,
    store_csrf_token,
    is_csrf_exempt,
    validate_file_upload,
    validate_headers as secure_validate_headers,
    validate_request_size,
    InputValidator,
    get_security_alerts,
    security_config as validation_config,
)

from exceptions import make_error_response

from network_security import (
    init_network_security,
    get_network_security_manager,
    NetworkSecurityManager,
    CORSConfig,
    ContentSecurityPolicy,
    SecurityHeaders,
    HTTPSConfig,
    RateLimitConfig,
)


class SecurityConfig:
    MAX_REQUEST_SIZE = validation_config.MAX_REQUEST_SIZE
    MAX_QUERY_LENGTH = validation_config.MAX_QUERY_LENGTH
    MAX_HEADER_SIZE = validation_config.MAX_HEADER_SIZE
    BLOCKED_USER_AGENTS = validation_config.BLOCKED_USER_AGENTS
    BLOCKED_PATTERNS = validation_config.SQL_INJECTION_PATTERNS + validation_config.XSS_PATTERNS


security_config = SecurityConfig()

# ── 药品搜索模块导入（超级增强版）──
from inn_rules import (
    INN_TO_CN,
    CN_TO_INN,
    BRAND_TO_INN,
    normalize_drug_name,
    DrugMatcher,
)

from inn_extended import (
    EXTENDED_INN_TO_CN,
    EXTENDED_CN_TO_INN,
    search_drug_extended,
    get_drug_stats_extended,
)

# 初始化DrugMatcher实例（五级匹配策略）
_drug_matcher = DrugMatcher()


class DrugSearchResult:
    """药品搜索结果的数据结构"""

    def __init__(
        self,
        id: str,
        name_zh: str,
        name_en: str,
        inn: str,
        category: str = "",
        therapeutic_class: str = "",
        aliases_zh: list = None,
        aliases_en: list = None,
        source: str = "inn",
        confidence: float = 1.0,
    ):
        self.id = id
        self.name_zh = name_zh
        self.name_en = name_en
        self.inn = inn
        self.category = category
        self.therapeutic_class = therapeutic_class
        self.aliases_zh = aliases_zh or []
        self.aliases_en = aliases_en or []
        self.source = source
        self.confidence = confidence

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "nameZh": self.name_zh,
            "nameEn": self.name_en,
            "inn": self.inn,
            "category": self.category,
            "therapeuticClass": self.therapeutic_class,
            "aliasesZh": self.aliases_zh,
            "aliasesEn": self.aliases_en,
            "source": self.source,
            "confidence": self.confidence,
        }


def sanitize_input(text: str, max_length: int = None) -> str:
    return secure_sanitize_input(text, max_length, allow_html=False, strict=True)


def validate_headers(headers: dict) -> tuple[bool, str]:
    return secure_validate_headers(headers)

from cache_manager import (
    init_cache,
    get_cache_manager,
    get_cache_stats,
    clear_cache,
    cleanup_cache,
    cached_async,
)

from rate_limiter import (
    init_rate_limiter,
    get_rate_limiter,
    RateLimitConfig,
    RateLimitStrategy,
    create_rate_limit_middleware,
)

from circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitOpenError,
    get_circuit_breaker_registry,
    protect_external_call,
)
from health_check import (
    quick_health_check,
    detailed_health_check,
    readiness_check,
    liveness_check,
    get_health_checker,
)

from metrics import (
    init_metrics,
    is_metrics_enabled,
    get_metrics_response,
    HTTPMetricsMiddleware,
    track_datasource_query,
    track_llm_request,
    track_report_generation,
    record_cache_hit,
    record_cache_miss,
    update_cache_metrics,
    record_task_created,
    record_task_completed,
    update_active_tasks,
    get_metrics_summary,
)

from sources import data_persistence
from sources import llm_strict_report

from alerting import (
    init_alerting,
    get_alert_manager,
    send_alert,
    AlertLevel,
    AlertStatus,
    AlertRule,
    AlertManager,
)

from auth import (
    init_auth,
    get_auth_manager,
    AuthManager,
    AuthContext,
    Role,
    Permission,
    extract_auth_from_request,
    require_auth,
    require_permission,
    audit_operation,
    create_api_key,
    get_audit_logs,
    get_sensitive_audit_logs,
)

# ── 依赖检查 ──────────────────────────────────────────
try:
    from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.middleware.gzip import GZipMiddleware
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel
    import uvicorn
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

# ── 任务存储（SQLite持久化）────────────────────────────
# 已从内存字典升级为 SQLite 持久化存储（解决 TD-02 重启丢失问题）
# 接口完全兼容原 dict，无需修改其他代码
from task_queue_persistent import PersistentTaskQueue

tasks = PersistentTaskQueue("data/tasks.db", ttl_days=7)
RESULTS_DIR = BASE_DIR / "output"
RESULTS_DIR.mkdir(exist_ok=True)

# 主线程池：用于普通异步任务的阻塞操作（如数据库IO）
EXECUTOR = ThreadPoolExecutor(max_workers=10)

# 浏览器线程池：专门用于 Playwright 等重量级同步操作
BROWSER_EXECUTOR = ThreadPoolExecutor(max_workers=2)


# ── 请求/响应模型 ─────────────────────────────────────
from typing import Any, Generic, TypeVar

T = TypeVar('T')


class QueryRequest(BaseModel):
    drug_name: str
    drug_name_cn: Optional[str] = None
    dosage_form: Optional[str] = None
    specification: Optional[str] = None
    sources: Optional[dict] = None
    selected_datasources: Optional[List[str]] = None

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "drug_name": "metformin",
                "drug_name_cn": "二甲双胍",
                "dosage_form": "tablet",
                "specification": "500mg",
                "sources": {"fda": True, "ema": True, "pubmed": True},
                "selected_datasources": ["ema", "fda", "pubmed"]
            }]
        }
    }


class DrugQueryRequest(BaseModel):
    drug_name: str
    dosage_form: str
    specification: str
    info_scope: Optional[list[str]] = None
    output_format: Optional[str] = "all"

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "drug_name": "metformin",
                "dosage_form": "tablet",
                "specification": "500mg",
                "info_scope": ["fda", "ema", "pubmed"],
                "output_format": "all"
            }]
        }
    }


class ValidateRequest(BaseModel):
    drug_name: Optional[str] = None
    dosage_form: Optional[str] = None
    specification: Optional[str] = None

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "drug_name": "metformin",
                "dosage_form": "tablet",
                "specification": "500mg"
            }]
        }
    }


class TaskResponse(BaseModel):
    task_id: str
    status: str
    message: str

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "task_id": "abc12345",
                "status": "PENDING",
                "message": "任务 abc12345 已创建，请在 /tasks/abc12345 查询结果"
            }]
        }
    }


class ValidationResult(BaseModel):
    is_valid: bool
    errors: list[str]
    normalized_data: Optional[dict] = None

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "is_valid": True,
                "errors": [],
                "normalized_data": {
                    "drug_name": "metformin",
                    "dosage_form": "tablet",
                    "specification": "500mg"
                }
            }]
        }
    }


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "code": "VALIDATION_ERROR",
                "message": "参数验证失败",
                "details": {"field": "drug_name", "reason": "不能为空"}
            }]
        }
    }


class PaginatedResponse(BaseModel, Generic[T]):
    status: str = "success"
    count: int
    total: Optional[int] = None
    items: list[T]

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "status": "success",
                "count": 10,
                "total": 100,
                "items": []
            }]
        }
    }


class DataSourceStatus(BaseModel):
    id: str
    name: str
    enabled: bool
    description: str
    icon: str

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "id": "fda_drugs",
                "name": "FDA 药品数据库",
                "enabled": True,
                "description": "美国 FDA 药品说明书和 PK 参数",
                "icon": "🇺🇸"
            }]
        }
    }


class HealthCheckResponse(BaseModel):
    status: str
    version: str

    model_config = {
        "json_schema_extra": {
            "examples": [{"status": "ok", "version": "1.0.0"}]
        }
    }


SERVER_MAX_CONCURRENT = 10
SERVER_QUERY_TIMEOUT = 120

circuit_breaker_registry = get_circuit_breaker_registry()


def get_source_circuit_breaker(source_name: str) -> CircuitBreaker:
    cb_config = CircuitBreakerConfig(
        failure_threshold=getattr(config, 'CIRCUIT_BREAKER_FAILURE_THRESHOLD', 5),
        success_threshold=getattr(config, 'CIRCUIT_BREAKER_SUCCESS_THRESHOLD', 3),
        timeout=getattr(config, 'CIRCUIT_BREAKER_TIMEOUT', 60),
        half_open_max_calls=getattr(config, 'CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS', 3),
        enabled=getattr(config, 'CIRCUIT_BREAKER_ENABLED', True),
    )
    return circuit_breaker_registry.get_or_create(source_name, cb_config)


async def safe_server_query(source_name: str, query_fn, drug_name: str, semaphore: asyncio.Semaphore = None, drug_name_cn: str = "", dosage_form: str = "", specification: str = ""):
    """
    带并发限制、超时控制和熔断器保护的查询包装器（供 server.py 使用）。

    Args:
        source_name: 数据源名称
        query_fn: 异步查询函数
        drug_name: 药品名称

    Returns:
        查询结果或错误信息字典
    """
    cache_manager = get_cache_manager()
    from main import prepare_source_query
    query_fn = prepare_source_query(query_fn, dosage_form, specification, source_name=source_name)
    query_context = query_fn.context_for(drug_name, drug_name_cn=drug_name_cn)
    if query_context["route_status"] == "identity_conflict":
        return {"status": "error", "error_type": "identity_conflict", "note": query_context["note"],
                "source": source_name, "drug_name": drug_name, "query_context": query_context}
    # Exact original names avoid returning another caller's request trace. The
    # version separates entries made before official-name routing was enabled.
    cache_key = "query:v3:" + json.dumps([query_context["routing_version"], source_name, drug_name, drug_name_cn, dosage_form, specification], ensure_ascii=False)

    if cache_manager:
        cached_result, found = await cache_manager.get_async(cache_key)
        if found:
            record_cache_hit()
            logger.debug(
                f"缓存命中",
                extra={"source": source_name, "drug_name": drug_name, "cache": "hit"}
            )
            return cached_result
        else:
            record_cache_miss()

    circuit_breaker = get_source_circuit_breaker(source_name)
    
    if not circuit_breaker.can_execute():
        retry_after = circuit_breaker.get_retry_after()
        logger.warning(
            f"Circuit breaker is open",
            extra={"source": source_name, "drug_name": drug_name, "retry_after": retry_after}
        )
        return {
            "status": "error",
            "error": f"服务暂时不可用（熔断器打开），请 {retry_after:.0f} 秒后重试",
            "source": source_name,
            "circuit_breaker": "open",
            "query_context": query_context,
        }

    _sem = semaphore or asyncio.Semaphore(SERVER_MAX_CONCURRENT)
    async with _sem:
        try:
            if drug_name_cn:
                result = await asyncio.wait_for(
                    query_fn(drug_name, drug_name_cn=drug_name_cn),
                    timeout=SERVER_QUERY_TIMEOUT
                )
            else:
                result = await asyncio.wait_for(
                    query_fn(drug_name),
                    timeout=SERVER_QUERY_TIMEOUT
                )
            if not isinstance(result, dict) or result.get("status") not in ("success", "not_found", "partial"):
                circuit_breaker._record_failure(RuntimeError("来源返回失败或未识别状态"))
                return result if isinstance(result, dict) else {"status": "error", "error": "来源返回格式错误", "query_context": query_context}
            circuit_breaker._record_success()
            logger.debug(
                f"数据源查询完成",
                extra={"source": source_name, "drug_name": drug_name, "status": "success"}
            )

            if cache_manager and result and result.get("status") in ("success", "not_found"):
                await cache_manager.set_async(
                    cache_key,
                    result,
                    ttl=config.CACHE_TTL,
                    tags=["query", source_name.lower().replace("(", "_").replace(")", "")]
                )

            return result
        except asyncio.TimeoutError as e:
            circuit_breaker._record_failure(e)
            logger.warning(
                f"数据源查询超时",
                extra={"source": source_name, "drug_name": drug_name, "timeout": SERVER_QUERY_TIMEOUT}
            )
            return {"status": "error", "error": f"查询超时（{SERVER_QUERY_TIMEOUT}秒）", "source": source_name, "query_context": getattr(query_fn, "last_context", query_context)}
        except Exception as e:
            circuit_breaker._record_failure(e)
            logger.error(
                f"数据源查询异常",
                extra={"source": source_name, "drug_name": drug_name, "error": str(e)},
                exc_info=True
            )
            return {"status": "error", "error": f"{type(e).__name__}: {e}", "source": source_name, "query_context": getattr(query_fn, "last_context", query_context)}


async def _check_llm_rate_limit(client_id: str) -> bool:
    if not config.LLM_RATE_LIMIT_ENABLED:
        return True
    limiter = get_rate_limiter()
    if limiter is None:
        return True
    result = await limiter.check_rate_limit(
        ip=client_id,
        user_id=f"llm:{client_id}",
    )
    return result.allowed


# ── Pipeline 核心（同步封装）──────────────────────────
def run_pipeline_sync(drug_name: str, task_id: str, selected_datasources: List[str] = None, drug_name_cn: str = "", dosage_form: str = "", specification: str = "") -> dict:
    """
    同步执行完整的12数据源查询pipeline（在线程池中运行）

    集成了实时状态追踪机制，通过 sources_progress 字段更新每个数据源的状态
    
    Args:
        drug_name: 药品名称
        task_id: 任务ID
        selected_datasources: 选中的数据源ID列表（可选，None表示全部）
    """
    from config import get_enabled_datasources, get_datasource_query_fn
    from main import _init_sources_progress, _update_source_status

    logger.info(f"[Pipeline-{task_id}] ▶️ 开始执行 | 药品={drug_name} | 时间={time.strftime('%Y-%m-%d %H:%M:%S')} | 数据源={selected_datasources or '全部'}")

    tasks.update(task_id, status="RUNNING", message="正在查询数据源...")

    async def _query_single_datasource(source_name: str, query_fn, ds_id: str, semaphore: asyncio.Semaphore = None):
        """包装单个数据源查询，带状态更新"""
        started_at = time.time()

        try:
            _update_source_status(task_id, source_name, "running", message="查询中...")

            if drug_name_cn:
                result = await safe_server_query(source_name, query_fn, drug_name, semaphore, drug_name_cn=drug_name_cn, dosage_form=dosage_form, specification=specification)
            else:
                result = await safe_server_query(source_name, query_fn, drug_name, semaphore, dosage_form=dosage_form, specification=specification)

            elapsed = time.time() - started_at
            status = _retrieval_state(result)
            raw_message = result.get('note', status) if isinstance(result, dict) else str(result)

            if status == 'success':
                final_status = "success"
                message = f"完成 ({elapsed:.1f}s)"
            elif status == 'not_found':
                final_status = "not_found"
                message = "未找到相关数据"
            elif status == 'partial':
                final_status = "partial"
                message = "部分获取；检索范围与缺口见报告"
            else:
                final_status = "error"
                message = f"查询失败: {raw_message}"

            _update_source_status(task_id, source_name, final_status, message=message)

            data_size_kb = len(json.dumps(result, default=str)) / 1024 if isinstance(result, dict) else 0
            quality_score = "N/A"
            if isinstance(result, dict) and result.get('status') == 'success':
                quality_score = "high" if data_size_kb > 5 else "medium" if data_size_kb > 1 else "low"
            logger.info(f"[Pipeline-{task_id}] ✓ {source_name} 完成 | 状态={final_status} | 耗时={elapsed:.1f}s | 数据大小={data_size_kb:.1f}KB | 质量={quality_score}")

            return result

        except Exception as e:
            elapsed = time.time() - started_at
            error_msg = f"异常 ({elapsed:.1f}s): {str(e)}"
            logger.error(f"[Pipeline-{task_id}] {source_name} failed: {error_msg}")

            _update_source_status(task_id, source_name, "error", message=error_msg)

            return {"status": "error", "note": error_msg}

    async def _pipeline():
        step_start = time.time()
        from reference_library import preflight
        reference_context = preflight(drug_name, dosage_form, specification)
        _semaphore = asyncio.Semaphore(SERVER_MAX_CONCURRENT)

        try:
            persist_base = data_persistence.ensure_sources_dir()
            logger.info(f"[Pipeline-{task_id}] 💾 数据持久化目录已初始化: {persist_base}")
        except Exception as persist_init_err:
            logger.warning(f"[Pipeline-{task_id}] ⚠️ 数据持久化目录初始化失败（不影响主流程）: {persist_init_err}")
            persist_base = None

        enabled_datasources = get_enabled_datasources()
        
        if selected_datasources:
            registry = {key: value for key, value in config.DATASOURCES_CONFIG.items()
                        if value in enabled_datasources}
            valid_ids = {name for key, ds in registry.items() for name in (key, ds.get("result_key")) if name}
            unknown_ids = set(selected_datasources) - valid_ids
            if unknown_ids:
                raise ValueError("未知或未启用的数据源: " + ", ".join(sorted(unknown_ids)))
            enabled_datasources = [ds for key, ds in registry.items()
                                   if key in selected_datasources or ds.get("result_key") in selected_datasources]

        logger.info(f"[Pipeline-{task_id}] Querying {len(enabled_datasources)} datasources in parallel...")

        source_names = [ds_config["name"] for ds_config in enabled_datasources]
        _init_sources_progress(source_names)
        try:
            from task_queue_persistent import PersistentTaskQueue as _PTQ
            _tasks_db = _PTQ("data/tasks.db", ttl_days=7)
            if task_id in _tasks_db:
                initial_progress = _init_sources_progress(source_names)
                _tasks_db.update(task_id, sources_progress=initial_progress)
        except Exception as e:
            logger.warning(f"[Pipeline] 任务进度初始化更新失败: {e}")
            pass

        ds_id_map = {v["name"]: k for k, v in config.DATASOURCES_CONFIG.items() if v.get("enabled", False)}
        tasks_list = []
        for ds_config in enabled_datasources:
            source_name = ds_config["name"]
            ds_id = ds_id_map.get(source_name, "")

            try:
                query_fn = get_datasource_query_fn(ds_id)
                if query_fn:
                    task = _query_single_datasource(source_name, query_fn, ds_id, _semaphore)
                    tasks_list.append((source_name, task))
                else:
                    logger.warning(f"[Pipeline-{task_id}] No query function for {ds_id}")
                    _update_source_status(task_id, source_name, "error",
                                         message="查询函数未找到")
            except Exception as e:
                logger.error(f"[Pipeline-{task_id}] Failed to load {ds_id}: {e}")
                _update_source_status(task_id, source_name, "error",
                                     message=f"加载失败: {e}")

        result_dict = {}
        if tasks_list:
            task_fns = [t[1] for t in tasks_list]
            results = await asyncio.gather(*task_fns, return_exceptions=True)

            for (source_name, _), result in zip(tasks_list, results):
                ds_id = ds_id_map.get(source_name, source_name)
                if isinstance(result, Exception):
                    logger.error(f"[Pipeline-{task_id}] {source_name} raised exception: {result}")
                    result_dict[source_name] = {"status": "error", "note": str(result)}
                    _update_source_status(task_id, source_name, "error",
                                         message=f"未处理的异常: {result}")
                else:
                    result_dict[source_name] = result

                try:
                    saved_path = data_persistence.save_json_data(ds_id, drug_name, result_dict[source_name], base_dir=persist_base)
                    if saved_path:
                        logger.debug(f"[Pipeline-{task_id}] 💾 已持久化 | source={source_name} | path={saved_path}")
                except Exception as persist_err:
                    logger.warning(f"[Pipeline-{task_id}] ⚠️ 持久化失败（不影响主流程）| source={source_name} | error={persist_err}")

        data = {}
        for ds_config in enabled_datasources:
            result_key = ds_config["result_key"]
            source_name = ds_config["name"]

            if source_name in result_dict:
                data[result_key] = result_dict[source_name]
            else:
                data[result_key] = {"status": "error", "error": "来源查询函数加载失败或未执行", "source": source_name}

        step_elapsed = time.time() - step_start
        logger.info(f"[Pipeline-{task_id}] All datasources completed in {step_elapsed:.1f}s")

        result_states = [_retrieval_state(value) for value in result_dict.values()]
        success_count = result_states.count('success')
        total_data_size = sum(len(json.dumps(v, default=str)) for v in result_dict.values() if isinstance(v, dict)) / 1024
        logger.info(f"[Pipeline-{task_id}] 📝 进入解析阶段 | 已收集数据源={success_count}/{len(enabled_datasources)} | 总数据量={total_data_size:.1f}KB")

        data["reference_library"] = reference_context
        # Operator-owned acquisition capture, before JSON persistence. Never
        # re-discover file paths from a download caller's raw JSON.
        from runtime_source_documents import capture_documents
        runtime_source_documents = capture_documents(data, config.CACHE_DIR)
        # Use this task's evidence for every report; shared per-drug files may be stale.
        from main import parse_and_summarize
        parsed_data = parse_and_summarize(data, drug_name)
        tasks.update(task_id, status="RUNNING", message="正在核对资料并生成中文报告...")
        allow_llm = await _check_llm_rate_limit(task_id) if config.ENABLE_LLM else False
        dual_result = await generate_dual_report(drug_name, data, parsed_data, allow_llm=allow_llm)
        template_report_text = dual_result["template_report"]
        report_text = dual_result.get("llm_report") or template_report_text
        llm_status = dual_result.get("llm_status", "unknown")
        llm_result_info = {"mode": "task_evidence", "error": dual_result.get("llm_error")}
        translation_audit = dual_result.get("translation_audit", {})

        tasks.update(task_id,
            status="RUNNING",
            message="正在生成 Word 报告（模板 + LLM）..."
        )

        report_path = ""
        llm_report_path = ""
        try:
            from report_generator import save_dual_report
            save_result = save_dual_report(
                drug_name,
                template_report_text or report_text,
                dual_result.get("llm_report") or "",
                data,
                parsed_data,
            )
            report_path = str(save_result.get("template_docx", ""))
            llm_report_path = str(save_result.get("llm_docx", "") or "")
        except Exception as e:
            traceback.print_exc()
            try:
                fallback_path, _ = save_report(drug_name, report_text, data, parsed_data)
                report_path = str(fallback_path)
            except Exception as e2:
                traceback.print_exc()

        if not report_path or not Path(report_path).is_file():
            raise RuntimeError("报告导出失败，任务未完成")

        from runtime_candidate_ledger import read_generated_report_member
        import hashlib
        generated_report_member = read_generated_report_member(Path(report_path), config.OUTPUT_DIR, "docx")
        runtime_report_binding = {"path": str(Path(report_path).resolve()),
                                  "sha256": hashlib.sha256(generated_report_member[1]).hexdigest(),
                                  "member": generated_report_member[0]}

        final_result = {
            "task_id":       task_id,
            "drug_name":     drug_name,
            "status":        "DONE",
            "message":       "查询完成",
            "llm_status":   llm_status,
            "report_mode": dual_result.get("report_mode", "ordinary_candidate_report"),
            "pdf_report_policy": dual_result.get("pdf_report_policy"),
            "llm_report":    llm_result_info,
            "report_path":   report_path,
            "llm_report_path": llm_report_path,
            "report_text":   report_text if report_text else "",
            "translation_audit": translation_audit,
            "runtime_candidate_ledger": dual_result.get("runtime_candidate_ledger"),
            "parsed_data": parsed_data,
            "runtime_report_binding": runtime_report_binding,
            "runtime_source_documents": runtime_source_documents,
            "report_bridge": dual_result.get("report_bridge", {
                "state": "not_provided", "medical_approval": False,
                "message": "未提供受控证据包；证据到十四章中文报告尚未贯通。",
            }),
            "query_context": {"dosage_form": dosage_form, "specification": specification},
            "data":          data,
            "datasource_count": len(enabled_datasources),
            "total_time":    round(step_elapsed, 2),
            "completed_at":  time.time(),
        }

        # ═════════════════════════════════════════════
        # 数据质量校验（Pipeline 完成后自动执行）
        # ═══════════════════════════════════════════════
        try:
            from data_quality_validator import (
                validate_all_datasources,
                generate_quality_report,
                format_validation_log,
            )

            quality_results = validate_all_datasources(task_id, final_result)
            quality_report = generate_quality_report(quality_results, task_id, drug_name)

            logger.info(f"[Pipeline-{task_id}] 📊 数据质量报告:")
            logger.info(f"[Pipeline-{task_id}]   总体评分: {quality_report.overall_score:.1f}/100")
            for source_id, result in quality_results.items():
                status_icon = "✅" if result.is_valid else "❌" if result.score < 40 else "⚠️"
                logger.info(
                    f"[Pipeline-{task_id}]   {status_icon} {source_id}: "
                    f"{result.score:.1f}分 ({len(result.issues)}个问题)"
                )
            logger.info(f"[Pipeline-{task_id}] {format_validation_log(quality_results)}")

            final_result['quality_report'] = quality_report.to_dict()

        except Exception as quality_err:
            logger.warning(
                f"[Pipeline-{task_id}] ⚠️ 数据质量校验跳过: {quality_err}"
            )
            final_result['quality_report'] = {
                "error": str(quality_err),
                "skipped": True,
                "note": "质量校验模块异常，已跳过"
            }

        logger.info(f"[Pipeline-{task_id}] ✅ Pipeline 执行完成，准备更新任务状态为 DONE")

        try:
            persist_stats = {
                "datasources": {k: v.get("status", "unknown") if isinstance(v, dict) else str(v) for k, v in result_dict.items()},
                "file_paths": {ds_id_map.get(k, k): str(data_persistence.get_source_path(ds_id_map.get(k, k), drug_name, base_dir=persist_base)) for k in result_dict},
                "total_datasources": len(enabled_datasources),
                "success_count": success_count,
                "partial_count": result_states.count('partial'),
                "not_found_count": result_states.count('not_found'),
                "error_count": sum(state not in {'success', 'partial', 'not_found'} for state in result_states),
                "total_size_kb": round(total_data_size, 1),
                "pipeline_duration_s": round(step_elapsed, 2),
            }
            meta_path = data_persistence.save_metadata(task_id, drug_name, persist_stats, base_dir=persist_base)
            if meta_path:
                logger.info(f"[Pipeline-{task_id}] 💾 元数据已保存 | path={meta_path}")
        except Exception as meta_err:
            logger.warning(f"[Pipeline-{task_id}] ⚠️ 元数据保存失败（不影响主流程）: {meta_err}")

        try:
            readme_path = data_persistence.update_readme_index(drug_name, task_id, base_dir=persist_base)
            if readme_path:
                logger.info(f"[Pipeline-{task_id}] 📋 README 索引已更新 | path={readme_path}")
        except Exception as index_err:
            logger.warning(f"[Pipeline-{task_id}] ⚠️ README 索引更新失败（不影响主流程）: {index_err}")

        try:
            result_size_kb = len(json.dumps(final_result, default=str)) / 1024
            logger.info(f"[Pipeline-{task_id}] 💾 更新任务状态 | 目标=DONE | result大小={result_size_kb:.1f}KB")
            tasks.update(task_id,
                status="DONE",
                message="查询完成",
                result=final_result
            )
            logger.info(f"[Pipeline-{task_id}] ✅✅✅ 任务状态已成功更新为 DONE")
            
            # 立即验证：从数据库重新读取确认写入成功
            try:
                verified = tasks[task_id]
                db_status = verified.get('status', 'UNKNOWN')
                done = verified.get('done', False)
                logger.info(f"[Pipeline-{task_id}] ✅ 状态验证 | DB status={db_status} | done={done}")
            except Exception as verify_err:
                logger.error(f"[Pipeline-{task_id}] ❌ 验证读取失败: {verify_err}")
            
            from metrics import record_task_completed
            try:
                record_task_completed()
            except Exception as e:
                logger.warning(f"[Pipeline-{task_id}] 指标记录失败: {e}")
                pass
        except Exception as update_err:
            logger.error(f"[Pipeline-{task_id}] ❌ 任务状态更新失败: {update_err}", exc_info=True)
            logger.warning(f"[Pipeline-{task_id}] ⚠️ 尝试降级更新（不带 result）...")
            try:
                tasks.update(task_id,
                    status="DONE",
                    message=f"查询完成（状态更新异常: {update_err}）"
                )
                logger.info(f"[Pipeline-{task_id}] ✅ 降级更新成功")
            except Exception as e2:
                logger.error(f"[Pipeline-{task_id}] ❌❌ 降级更新也失败: {e2}", exc_info=True)
                try:
                    tasks.update(task_id,
                        status="ERROR",
                        message=f"状态更新完全失败: {e2}"
                    )
                except Exception as e:
                    logger.error(f"[Pipeline-{task_id}] ❌❌❌ ERROR状态更新也失败: {e}")
                    pass

        return final_result

    async def _run_with_http_cleanup():
        try:
            return await _pipeline()
        finally:
            # Every worker owns a short-lived event loop. Close its transports
            # on that loop, without touching the live API or another worker.
            from http_client_pool import cleanup_http_client
            try:
                await cleanup_http_client()
            except Exception as cleanup_error:
                logger.warning("本任务HTTP客户端清理失败: %s", type(cleanup_error).__name__)

    try:
        from task_lifecycle import run_query
        result = run_query(task_id, tasks, _run_with_http_cleanup)
        logger.info(f"[Pipeline-{task_id}] ✅✅ Pipeline 成功完成并返回结果")
        return result
    except Exception as pipeline_error:
        logger.error(f"[Pipeline-{task_id}] ❌❌❌ Pipeline 执行异常: {pipeline_error}", exc_info=True)
        try:
            tasks.update(task_id,
                status="ERROR",
                message=f"查询执行异常: {pipeline_error}"
            )
            logger.info(f"[Pipeline-{task_id}] 已标记为 ERROR 状态")
        except Exception as update_err:
            logger.error(f"[Pipeline-{task_id}] ❌ 错误状态更新也失败: {update_err}", exc_info=True)
            try:
                tasks.update(task_id, status="ERROR", message=f"严重错误: {update_err}")
            except Exception as e:
                logger.error(f"[Pipeline-{task_id}] ❌ 严重错误状态更新也失败: {e}")
                pass
        return {
            "task_id": task_id,
            "drug_name": drug_name,
            "status": "ERROR",
            "message": f"查询执行异常: {pipeline_error}",
            "error_type": type(pipeline_error).__name__,
            "error_detail": str(pipeline_error),
        }


def _build_plain_report(drug_name: str, parsed_data: dict) -> str:
    """无 LLM 时的纯文本报告"""
    fda = parsed_data.get("fda", {})
    guid = parsed_data.get("fda_guid", {})
    ich = parsed_data.get("ich_m13a", {})

    lines = [
        f"# {drug_name.capitalize()} 仿制药情报报告",
        "",
        "**⚠️ 注意：LLM API 未配置，以下为原始数据汇总，人工整理后使用效果更佳。**",
        "",
        "## FDA 药品信息",
        f"- 品牌名：{fda.get('brand_name', 'N/A')}",
        f"- 通用名：{fda.get('generic_name', drug_name)}",
        f"- 生产企业：{fda.get('manufacturer', 'N/A')}",
        f"- PK参数：{fda.get('pk_parameters', 'N/A')}",
        "",
        "## FDA 生物等效性指南",
        f"- 状态：{guid.get('status', 'N/A')}",
        f"- PSG：{guid.get('psg_url', 'N/A')}",
        "",
        "## ICH M13A 低风险豁免",
        f"- 判断：{ich.get('is_low_risk', '未知')}",
        f"- 说明：{ich.get('note', 'N/A')}",
    ]
    return "\n".join(lines)


def _generate_standard_report(drug_name: str, data: dict, task: dict) -> str:
    lines = []
    lines.append(f"# {drug_name} - 药品信息查询报告\n")
    lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append(f"**查询耗时**: {task.get('duration', 'N/A')}\n")
    lines.append(f"**数据源数量**: {len(data)}\n")
    lines.append("---\n")

    lines.append("## 1. 查询概览\n")
    lines.append(f"- **药品名称**: {drug_name}\n")
    lines.append(f"- **任务 ID**: {task.get('task_id', 'N/A')}\n")
    lines.append(f"- **数据源总数**: {len(data)}\n")
    success_count = sum(1 for v in data.values() if v and not isinstance(v, dict) or (isinstance(v, dict) and v.get('status') == 'success'))
    lines.append(f"- **成功获取**: {success_count}\n")
    lines.append("")

    lines.append("## 2. 数据源结果汇总\n")
    lines.append("| 数据源 | 状态 | 数据量 | 耗时 |")
    lines.append("|--------|------|--------|------|")
    for source_id, source_data in data.items():
        if source_data and isinstance(source_data, dict):
            count = len(source_data.get('results', [])) if isinstance(source_data.get('results'), list) else 1
            status = "✅ 成功"
        elif source_data:
            count = len(source_data) if isinstance(source_data, list) else 1
            status = "✅ 成功"
        else:
            count = 0
            status = "❌ 失败/无数据"
        lines.append(f"| {source_id} | {status} | {count}条 | - |\n")
    lines.append("")

    for source_id, source_data in data.items():
        lines.append(f"## {source_id.upper()}\n")
        if source_data:
            if isinstance(source_data, dict):
                lines.append(f"- **状态**: {source_data.get('status', 'N/A')}\n")
                lines.append(f"- **来源**: {source_data.get('source', source_id)}\n")
                if source_data.get('drug_name'):
                    lines.append(f"- **药品名**: {source_data.get('drug_name')}\n")
                key_fields = ['indications', 'dosage', 'pk_parameters', 'adverse_reactions',
                              'mechanism_of_action', 'clinical_pharmacology', 'bioavailability',
                              'half_life', 'protein_binding', 'approval_status', 'generic_name',
                              'brand_name', 'manufacturer', 'formulation', 'guidance_title',
                              'trial_id', 'title', 'abstract', 'epa_number']
                for field in key_fields:
                    val = source_data.get(field)
                    if val:
                        if isinstance(val, (dict, list)):
                            val_str = json.dumps(val, ensure_ascii=False, default=str)
                            if len(val_str) > 500:
                                val_str = val_str[:500] + "..."
                            lines.append(f"- **{field}**: {val_str}\n")
                        elif isinstance(val, str) and len(val) > 500:
                            lines.append(f"- **{field}**: {val[:500]}...\n")
                        else:
                            lines.append(f"- **{field}**: {val}\n")
                lines.append(f"\n<details>\n<summary>完整原始数据</summary>\n\n```json\n{json.dumps(source_data, indent=2, ensure_ascii=False, default=str)}\n```\n\n</details>\n")
            else:
                data_str = json.dumps(source_data, indent=2, ensure_ascii=False, default=str)
                lines.append(f"```json\n{data_str}\n```\n")
        else:
            lines.append("> ⚠️ 该数据源未返回有效数据\n")
        lines.append("")

    lines.append("---\n")
    lines.append("## 附录\n")
    lines.append("- 本报告由 PharmaIntel 系统自动生成\n")
    lines.append(f"- 报告版本: 2.0\n")
    lines.append(f"- 如需完整原始数据，请下载 Sources ZIP 压缩包\n")

    return "\n".join(lines)


def _generate_readme(drug_name: str, data: dict, task: dict) -> str:
    """生成 ZIP 包的 README.md 索引文件"""
    lines = []
    lines.append(f"# {drug_name} - 查询数据包\n")
    lines.append(f"\n本压缩包包含药品 **{drug_name}** 的所有查询原始数据。\n")
    lines.append(f"\n## 📁 文件结构\n")
    lines.append("```\n")
    lines.append(f"{drug_name}_sources_YYYYMMDD_HHMMSS.zip\n")
    lines.append("├── README.md              # 本索引文件\n")
    lines.append("├── metadata.json          # 查询元数据\n")
    source_names = {
        'cde_reflisted': 'CDE参比制剂目录',
        'cde_trials': 'CDE临床试验',
        'fda_drugs': 'FDA openFDA',
        'fda_guidance': 'FDA PSG指导原则',
        'fda_review': 'FDA Clinical Review',
        'ema': 'EMA SMPC',
        'pmda': 'PMDA IF',
        'nmpa': 'NMPA',
        'pubmed': 'PubMed文献',
        'health_canada': '加拿大DPD产品候选',
        'dailymed': 'DailyMed标签',
        'cde_consistency': 'CDE一致性评价'
    }
    for idx, (source_id, _) in enumerate(data.items(), 1):
        name = source_names.get(source_id, source_id)
        lines.append(f"├── {idx:02d}_{source_id}/\n")
        lines.append(f"│   └── {drug_name}_{source_id}.json  # {name}数据\n")
    lines.append("```\n\n")

    lines.append("## 📊 数据说明\n")
    lines.append("| 文件夹 | 内容说明 | 数据来源 |\n")
    lines.append("|--------|----------|----------|\n")
    urls = {
        'cde_reflisted': 'https://www.cde.org.cn/',
        'cde_trials': 'https://www.chinadrugtrials.org.cn/',
        'fda_drugs': 'https://open.fda.gov/',
        'fda_guidance': 'https://www.accessdata.fda.gov/scripts/cder/daf/',
        'fda_review': 'https://www.accessdata.fda.gov/scripts/cder/drugsatfda/',
        'ema': 'https://www.ema.europa.eu/en',
        'pmda': 'https://www.pmda.go.jp/',
        'nmpa': 'https://www.nmpa.gov.cn/',
        'pubmed': 'https://pubmed.ncbi.nlm.nih.gov/',
        'health_canada': 'https://health-products.canada.ca/dpd-bdpp/',
        'dailymed': 'https://dailymed.nlm.nih.gov/dailymed/',
        'cde_consistency': 'https://www.cde.org.cn/'
    }
    for idx, (source_id, source_data) in enumerate(data.items(), 1):
        name = source_names.get(source_id, source_id)
        url = urls.get(source_id, '-')
        has_data = "✅ 有数据" if source_data else "❌ 无数据"
        lines.append(f"| {idx:02d}_{source_id} | {name} ({has_data}) | [{url}]({url}) |\n")

    lines.append("\n---\n")
    lines.append(f"*由 PharmaIntel 系统于 {datetime.now().strftime('%Y-%m-%d %H:%M')} 自动生成*\n")

    return "\n".join(lines)


# ── FastAPI 应用 ──────────────────────────────────────
def create_app() -> "FastAPI":
    if not FASTAPI_AVAILABLE:
        raise RuntimeError("FastAPI 未安装，请运行：pip install fastapi uvicorn")

    init_cache(
        enabled=config.CACHE_ENABLED,
        cache_type=config.CACHE_TYPE,
        max_size=config.CACHE_MAX_SIZE,
        default_ttl=config.CACHE_TTL,
        redis_url=config.REDIS_URL if config.REDIS_URL else None
    )

    init_metrics(
        enabled=getattr(config, 'METRICS_ENABLED', True),
        prefix=getattr(config, 'METRICS_PREFIX', 'pharmaintel')
    )

    if getattr(config, 'ALERT_ENABLED', True):
        email_config = None
        if getattr(config, 'ALERT_EMAIL_ENABLED', False):
            email_config = {
                "enabled": True,
                "smtp_host": getattr(config, 'ALERT_EMAIL_SMTP_HOST', ''),
                "smtp_port": getattr(config, 'ALERT_EMAIL_SMTP_PORT', 587),
                "smtp_user": getattr(config, 'ALERT_EMAIL_SMTP_USER', ''),
                "smtp_password": getattr(config, 'ALERT_EMAIL_SMTP_PASSWORD', ''),
                "recipients": getattr(config, 'ALERT_EMAIL_RECIPIENTS', []),
                "from_addr": getattr(config, 'ALERT_EMAIL_FROM', ''),
            }

        webhook_config = None
        if getattr(config, 'ALERT_WEBHOOK_ENABLED', False):
            webhook_config = {
                "enabled": True,
                "url": getattr(config, 'ALERT_WEBHOOK_URL', ''),
                "headers": getattr(config, 'ALERT_WEBHOOK_HEADERS', {}),
                "timeout": getattr(config, 'ALERT_WEBHOOK_TIMEOUT', 10),
            }

        slack_config = None
        if getattr(config, 'ALERT_SLACK_ENABLED', False):
            slack_config = {
                "enabled": True,
                "webhook_url": getattr(config, 'ALERT_SLACK_WEBHOOK', ''),
                "channel": getattr(config, 'ALERT_SLACK_CHANNEL', ''),
            }

        dingtalk_config = None
        if getattr(config, 'ALERT_DINGTALK_ENABLED', False):
            dingtalk_config = {
                "enabled": True,
                "webhook_url": getattr(config, 'ALERT_DINGTALK_WEBHOOK', ''),
                "secret": getattr(config, 'ALERT_DINGTALK_SECRET', ''),
            }

        init_alerting(
            email_config=email_config,
            webhook_config=webhook_config,
            slack_config=slack_config,
            dingtalk_config=dingtalk_config,
        )

    if getattr(config, 'AUTH_ENABLED', False):
        jwt_secret = getattr(config, 'JWT_SECRET', '')
        if not jwt_secret:
            import secrets
            jwt_secret = secrets.token_urlsafe(32)
            logger.warning("JWT_SECRET 未配置，已生成临时密钥（重启后失效）")
        
        init_auth(
            jwt_secret=jwt_secret,
            jwt_expiration=getattr(config, 'JWT_EXPIRATION', 3600),
            session_ttl=getattr(config, 'SESSION_TTL', 3600),
            auth_enabled=True
        )
        
        auth_manager = get_auth_manager()
        if auth_manager:
            admin_api_key = getattr(config, 'AUTH_ADMIN_API_KEY', '')
            if admin_api_key:
                admin_user = auth_manager.user_manager.create_user(
                    username="admin",
                    role=Role.ADMIN,
                    metadata={"type": "admin"}
                )
                raw_key, api_key_obj = auth_manager.create_api_key(
                    user_id=admin_user.user_id,
                    name="Admin API Key",
                    role=Role.ADMIN,
                )
                logger.info(f"已创建管理员 API Key: {raw_key[:10]}...")
            else:
                logger.info("认证系统已启用，未配置 AUTH_ADMIN_API_KEY")

    app = FastAPI(
        title="PharmaIntel API",
        description="""
## PharmaIntel 仿制药情报平台 API

PharmaIntel 是一个专业的仿制药情报查询平台，整合了全球多个权威药品数据源，
为仿制药研发提供全面的药品信息查询和分析服务。

### 主要功能

- **多数据源查询**：整合 FDA、EMA、PMDA、PubMed、CDE 等多个数据源
- **智能报告生成**：支持 AI 整合报告和 Word 文档导出
- **参数验证**：提供药品名称、剂型、规格的智能验证
- **异步任务处理**：支持长时间查询任务的异步处理

### 数据源

| 数据源 | 说明 | 状态 |
|--------|------|------|
| FDA Drugs | 美国 FDA 药品数据库 | ✅ 默认启用 |
| FDA Guidance | FDA 生物等效性指南 | ✅ 默认启用 |
| EMA | 欧洲药品管理局 | ✅ 默认启用 |
| PMDA | 日本药品医疗器械局 | ✅ 默认启用 |
| PubMed | 医学文献数据库 | ✅ 默认启用 |
| CDE | 中国临床试验登记 | ✅ 默认启用 |
| ICH M13A | 低风险豁免评估 | ⚙️ 可选启用 |
| NMPA | 中国药监局 | ⚙️ 可选启用 |

### 使用流程

1. 调用 `/api/validate` 验证查询参数
2. 调用 `/query` 或 `/api/drug-query` 提交查询任务
3. 轮询 `/tasks/{task_id}` 获取任务状态
4. 任务完成后调用 `/tasks/{task_id}/report` 下载报告

### 错误处理

所有错误响应遵循统一格式，详见 [API 错误码文档](/docs/API_ERROR_CODES.md)。
""",
        version=getattr(config, 'VERSION', '0.2.0'),
        contact={
            "name": "PharmaIntel Team",
            "email": "support@pharmaintel.example.com",
        },
        license_info={
            "name": "MIT License",
            "url": "https://opensource.org/licenses/MIT",
        },
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_tags=[
            {
                "name": "health",
                "description": "健康检查和系统状态接口",
            },
            {
                "name": "query",
                "description": "药品查询相关接口，包括任务提交和结果获取",
            },
            {
                "name": "validation",
                "description": "参数验证接口，用于验证药品名称、剂型、规格等参数",
            },
            {
                "name": "management",
                "description": "系统管理接口，包括数据源状态、配置信息等",
            },
            {
                "name": "monitoring",
                "description": "Prometheus 监控指标接口",
            },
            {
                "name": "alerting",
                "description": "告警系统接口，包括告警管理、静默规则、告警规则等",
            },
            {
                "name": "auth",
                "description": "认证和授权接口，包括 API Key 管理、JWT Token、审计日志等",
            },
        ],
    )

    from routes.reference_library import router as reference_library_router
    app.include_router(reference_library_router)
    from routes.reports import router as reports_router
    app.include_router(reports_router)

    # 响应压缩中间件
    if getattr(config, 'RESPONSE_COMPRESSION_ENABLED', True):
        app.add_middleware(
            GZipMiddleware,
            minimum_size=getattr(config, 'RESPONSE_COMPRESSION_MIN_SIZE', 1000)
        )

    @app.middleware("http")
    async def security_middleware(request, call_next):
        from starlette.responses import JSONResponse

        is_valid, error_msg = validate_headers(dict(request.headers))
        if not is_valid:
            logger.warning(f"Security: {error_msg}")
            return JSONResponse(
                status_code=400,
                content=make_error_response("validation_error", "安全验证失败", "请检查请求头是否合法")
            )

        content_length = request.headers.get("content-length")
        if content_length:
            is_valid, error_msg = validate_request_size(int(content_length))
            if not is_valid:
                logger.warning(f"Request size exceeds limit: {content_length}")
                return JSONResponse(
                    status_code=413,
                    content=make_error_response("validation_error", "请求体过大", "请减少请求内容大小")
                )

        if request.method in ("POST", "PUT", "DELETE", "PATCH"):
            if not is_csrf_exempt(request.url.path):
                csrf_token = request.headers.get("X-CSRF-Token")
                csrf_required = request.url.path in ("/api/reports/generate", "/query") or bool(re.fullmatch(r"/tasks/[^/]+/cancel", request.url.path))
                if not csrf_token and csrf_required:
                    return JSONResponse(
                        status_code=403,
                        content=make_error_response("auth_error", "缺少CSRF Token", "请先获取本次CSRF Token并通过X-CSRF-Token提交")
                    )
                content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if not csrf_token and content_type in ("application/x-www-form-urlencoded", "multipart/form-data"):
                    form_data = None
                    try:
                        form_data = await request.form()
                        csrf_token = form_data.get("csrf_token")
                    except (TypeError, ValueError, RuntimeError):
                        logger.debug("[CSRF] form数据解析跳过")
                
                if csrf_token:
                    is_valid, error_msg = validate_csrf_token(csrf_token)
                    if not is_valid:
                        logger.warning(f"CSRF validation failed: {error_msg}")
                        return JSONResponse(
                            status_code=403,
                            content=make_error_response("auth_error", "CSRF验证失败", "请刷新页面重试")
                        )

        response = await call_next(request)
        
        ns_manager = get_network_security_manager()
        if ns_manager:
            https = request.url.scheme == "https"
            for header_name, header_value in ns_manager.security_headers.to_headers(https).items():
                response.headers[header_name] = header_value
            response.headers[ns_manager.csp_config.get_header_name()] = ns_manager.csp_config.to_string()
        else:
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-XSS-Protection"] = "1; mode=block"
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'"
        
        response.headers["X-Request-ID"] = str(uuid.uuid4())[:8]
        
        if request.method == "GET" and not is_csrf_exempt(request.url.path):
            csrf_token = generate_csrf_token()
            store_csrf_token(csrf_token)
            response.set_cookie(
                key="csrf_token",
                value=csrf_token,
                httponly=True,
                samesite="strict",
                secure=validation_config.CSRF_TOKEN_EXPIRY > 0
            )
        
        return response

    ns_manager = init_network_security(config.ENVIRONMENT)
    cors_args = ns_manager.get_fastapi_cors_args()
    
    if config.ENVIRONMENT == "production" and not cors_args["allow_origins"]:
        logger.warning("生产环境 CORS_ALLOWED_ORIGINS 未配置，使用默认安全配置")
        cors_args["allow_origins"] = []
    
    app.add_middleware(
        CORSMiddleware,
        **cors_args
    )

    # 初始化限流器
    rate_limit_config = RateLimitConfig(
        requests_per_minute=getattr(config, 'RATE_LIMIT_REQUESTS_PER_MINUTE', 60),
        requests_per_hour=getattr(config, 'RATE_LIMIT_REQUESTS_PER_HOUR', 1000),
        burst_size=getattr(config, 'RATE_LIMIT_BURST_SIZE', 10),
        strategy=RateLimitStrategy.TOKEN_BUCKET,
        enabled=getattr(config, 'RATE_LIMIT_ENABLED', True),
    )
    rate_limiter = init_rate_limiter(rate_limit_config)

    # 限流中间件
    @app.middleware("http")
    async def rate_limit_middleware(request, call_next):
        from starlette.responses import JSONResponse

        exempt_paths = [
            "/health", "/docs", "/redoc", "/openapi.json",
            "/metrics", "/api/health", "/api/metrics"
        ]
        
        if request.url.path in exempt_paths or request.url.path.startswith("/static"):
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        result = await rate_limiter.check_rate_limit(ip)

        if not result.allowed:
            logger.warning(
                f"Rate limit exceeded",
                extra={"ip": ip, "path": request.url.path}
            )
            error_resp = make_error_response("validation_error", "请求频率超限", f"请在 {int(result.retry_after)} 秒后重试")
            error_resp["retry_after"] = result.retry_after
            response = JSONResponse(
                status_code=429,
                content=error_resp
            )
            for key, value in result.to_headers().items():
                response.headers[key] = value
            return response

        response = await call_next(request)
        for key, value in result.to_headers().items():
            response.headers[key] = value
        return response

    # API 响应时间监控中间件
    api_monitoring_enabled = getattr(config, 'API_MONITORING_ENABLED', True)
    slow_request_threshold = getattr(config, 'API_MONITORING_SLOW_REQUEST_THRESHOLD', 1.0)

    @app.middleware("http")
    async def response_time_monitoring_middleware(request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time

        response.headers["X-Response-Time"] = f"{process_time:.4f}"

        if api_monitoring_enabled and process_time > slow_request_threshold:
            logger.warning(
                f"Slow request detected",
                extra={
                    "path": request.url.path,
                    "method": request.method,
                    "response_time": process_time,
                    "threshold": slow_request_threshold
                }
            )

        return response

    # Prometheus 监控中间件
    if is_metrics_enabled():
        app.add_middleware(HTTPMetricsMiddleware)

    @app.middleware("http")
    async def auth_middleware(request, call_next):
        from starlette.responses import JSONResponse

        auth_manager = get_auth_manager()
        if not auth_manager or not auth_manager.auth_enabled:
            return await call_next(request)

        exempt_paths = [
            "/health", "/docs", "/redoc", "/openapi.json",
            "/metrics", "/api/health", "/api/metrics",
            "/api/auth/login", "/api/auth/token", "/api/auth/refresh",
        ]

        if request.url.path in exempt_paths or request.url.path.startswith("/static"):
            return await call_next(request)

        auth_context = extract_auth_from_request(request)

        if auth_context:
            request.state.auth_context = auth_context
            request.state.user_id = auth_context.user_id
            request.state.user_role = auth_context.role
        else:
            require_auth_paths = []
            if getattr(config, 'AUTH_REQUIRE_API_KEY_FOR_QUERY', False):
                require_auth_paths.extend(["/query", "/api/drug-query"])
            if getattr(config, 'AUTH_REQUIRE_API_KEY_FOR_EXPORT', False):
                require_auth_paths.extend(["/tasks/", "/api/tasks/"])

            needs_auth = any(
                request.url.path.startswith(p) for p in require_auth_paths
            )

            if needs_auth:
                return JSONResponse(
                    status_code=401,
                    content=make_error_response("auth_error", "需要认证", "请提供有效的 API Key 或 JWT Token")
                )

            request.state.auth_context = None
            request.state.user_id = "anonymous"
            request.state.user_role = Role.READONLY

        response = await call_next(request)

        return response

    def _resolve_dist_dir() -> Path:
        ui_dist = BASE_DIR / "pharmaintel-ui" / "dist"
        if (ui_dist / "index.html").is_file():
            return ui_dist
        return BASE_DIR / "dist"

    # ── 接口 ──────────────────────────────────────────

    # ═══════════════════════════════════════════════════
    # 药品搜索API（超级增强版 - 1123个药品）
    # ═══════════════════════════════════════════════════

    def _search_inn_database(query: str, limit: int = 20) -> list:
        """在扩展INN数据库中进行模糊搜索"""
        if not query or not query.strip():
            return []

        results = []
        query_lower = query.lower().strip()
        seen_inns = set()

        # 使用扩展数据库进行搜索
        extended_results = search_drug_extended(query, limit=limit * 2)
        for r in extended_results:
            inn = r["inn"]
            cn = r["cn"]
            conf = r["confidence"]
            if inn not in seen_inns:
                seen_inns.add(inn)
                results.append(DrugSearchResult(
                    id=f"extended_{inn}",
                    name_zh=cn,
                    name_en=inn,
                    inn=inn,
                    source="extended",
                    confidence=conf,
                ).to_dict())

        # 补充原有INN数据库的搜索
        if query_lower in INN_TO_CN and query_lower not in seen_inns:
            inn = query_lower
            cn = INN_TO_CN[inn]
            seen_inns.add(inn)
            results.append(DrugSearchResult(
                id=f"inn_{inn}", name_zh=cn, name_en=inn, inn=inn,
                source="inn", confidence=1.0
            ).to_dict())

        if query in CN_TO_INN and CN_TO_INN[query] not in seen_inns:
            cn = query
            inn = CN_TO_INN[cn]
            if inn not in seen_inns:
                seen_inns.add(inn)
                results.append(DrugSearchResult(
                    id=f"inn_{inn}", name_zh=cn, name_en=inn, inn=inn,
                    source="inn", confidence=1.0
                ).to_dict())

        # 中文异体字归一化匹配
        from inn_rules import normalize_cn_variant
        normalized_cn = normalize_cn_variant(query)
        if normalized_cn != query and normalized_cn in CN_TO_INN:
            inn = CN_TO_INN[normalized_cn]
            if inn not in seen_inns:
                seen_inns.add(inn)
                results.append(DrugSearchResult(
                    id=f"inn_{inn}", name_zh=normalized_cn, name_en=inn, inn=inn,
                    source="inn_variant", confidence=1.0
                ).to_dict())

        # 品牌名匹配
        if query_lower in BRAND_TO_INN:
            brand = query_lower
            inn = BRAND_TO_INN[brand]
            cn = INN_TO_CN.get(inn, inn)
            if inn not in seen_inns:
                seen_inns.add(inn)
                results.append(DrugSearchResult(
                    id=f"inn_{inn}", name_zh=cn, name_en=inn, inn=inn,
                    aliases_en=[brand], source="inn_brand", confidence=0.95
                ).to_dict())

        results.sort(key=lambda x: x["confidence"], reverse=True)
        return results[:limit]

    @app.get(
        "/api/drugs/search",
        tags=["drugs"],
        summary="药品模糊搜索（终极版-无限搜索）",
        description="""
药品名称建议（可选）：本地候选及FDA/EMA/PMDA有限元数据查询。

直接输入中文或英文可提交正式查询，无需建议列表命中。
建议和近似名称不确认产品身份、盐型、剂型或批准状态。
外部检索失败/超时分别记录，不计为目标药不存在。
"""
    )
    async def api_search_drugs(
        q: str,
        limit: int = 10,
        auto_external: bool = True,  # 默认启用外部搜索！
    ):
        """
        终极版药品搜索API - 四层混合搜索架构

        特性：
          - 自动启用外部搜索（auto_external=True）
          - 本地无结果时自动fallback到外部
          - 整合FDA/EMA/PMDA/CDE多源数据
          - 支持原名直接提交；建议覆盖有限且可失败
        """
        if not q or not q.strip():
            return {"error": "搜索关键词不能为空"}

        if not 1 <= limit <= 50:
            raise HTTPException(status_code=400, detail="建议数量须在1至50之间")
        validated = secure_validate_drug_name(q)
        if not validated.is_valid:
            raise HTTPException(status_code=400, detail=validated.error_message)
        q = validated.sanitized_value
        all_results = []
        sources_used = []
        external_attempts = []
        seen_inns = set()

        # ══════════════════════════════════════════
        # Layer 1: 本地扩展数据库搜索（1123个药品）
        # ══════════════════════════════════════════
        extended_results = _search_inn_database(q, limit=limit)
        for r in extended_results:
            if r["inn"] not in seen_inns:
                seen_inns.add(r["inn"])
                all_results.append(r)

        if extended_results:
            sources_used.extend(list(set(r["source"] for r in extended_results)))

        # ══════════════════════════════════════════
        # Layer 2: DrugMatcher五级匹配
        # ══════════════════════════════════════════
        try:
            match_result = _drug_matcher.match(q)
            if match_result.get("level", 0) > 0:
                inn = match_result.get("inn")
                cn = match_result.get("cn")
                if inn and str(inn) not in seen_inns:
                    seen_inns.add(str(inn))
                    all_results.append(DrugSearchResult(
                        id=f"matcher_{inn}",
                        name_zh=str(cn) if isinstance(cn, str) else str(cn),
                        name_en=str(inn) if isinstance(inn, str) else str(inn),
                        inn=str(inn),
                        source="matcher",
                        confidence=match_result.get("level", 0) / 5.0,
                    ).to_dict())
                    sources_used.append("matcher")
        except Exception as e:
            logger.warning(f"[DrugSearch] DrugMatcher失败: {e}")

        # ══════════════════════════════════════════
        # Layer 3 & 4: 外部实时搜索 + 智能Fallback
        # ⚠️ 安全保护：短关键词禁用外部搜索，防止性能灾难
        # ══════════════════════════════════════════
        query_len = len(q.strip())

        should_search_external = (
            auto_external and
            query_len >= 3 and  # 🔒 关键：至少3个字符才启用外部搜索
            len(all_results) < limit
        )

        if should_search_external:
            try:
                external_result = await asyncio.wait_for(
                    _search_all_external_sources(q, min(limit - len(all_results), 5)),  # 最多5个外部结果
                    timeout=5.0  # ⏰ 5秒硬超时！防止卡死
                )

                external_results = external_result["results"]
                external_attempts = external_result["attempts"]
                for r in external_results:
                    inn_key = (r.get("inn") or r.get("nameEn", "")).lower()
                    if inn_key and inn_key not in seen_inns:
                        seen_inns.add(inn_key)
                        all_results.append(r)

                if external_results:
                    sources_used.extend(list(set(r.get("source", "external") for r in external_results)))

            except asyncio.TimeoutError:
                logger.warning(f"[DrugSearch] ⚠️ 外部搜索超时(5s): q={q} - 已跳过")
                sources_used.append("external_timeout")
            except Exception as e:
                logger.error(f"[DrugSearch] 外部搜索失败: {e}", exc_info=True)
        elif query_len < 3 and auto_external:
            logger.info(f"[DrugSearch] ℹ️ 短关键词({query_len}字符)已禁用外部搜索: q={q}")

        # 最终排序：按置信度降序
        all_results.sort(key=lambda x: x.get("confidence", 0), reverse=True)

        return {
            "query": q,
            "total": len(all_results),
            "results": all_results[:limit],
            "sources_used": list(set(sources_used)),
            "external_attempts": external_attempts,
            "suggestions_required_for_query": False,
            "database_info": {
                "local_available": len(EXTENDED_INN_TO_CN),
                "external_sources": ["FDA", "EMA", "PMDA"],
                "version": "5.0-literal-input",
                "coverage": "本地名称候选及有限外部元数据；不代表全库覆盖或批准状态"
            },
            "performance": {
                "local_results": len([r for r in all_results if r["source"] in ["extended", "inn", "matcher"]]),
                "external_results": len([r for r in all_results if r["source"] not in ["extended", "inn", "matcher"]]),
            }
        }

    async def _search_all_external_sources(query: str, limit: int = 10) -> dict:
        """Bounded real metadata lookups; suggestions never gate task submission."""
        from drug_identity import route_source_query
        providers = [("fda", fda_drugs.search_drug_by_name),
                     ("ema", ema.search_medicine), ("pmda", pmda.search_drug)]

        async def lookup(source_id, provider):
            context = route_source_query(query, source_id)
            candidates = [{"query": context["routed_query"], "basis": context["route_status"]}]
            candidates.extend(context.get("additional_query_candidates", []))
            attempts, seen = [], set()
            for candidate in candidates[:3]:
                name = candidate["query"]
                if name.casefold() in seen:
                    continue
                seen.add(name.casefold())
                attempt = {"source": source_id, "query": name, "basis": candidate.get("basis", "literal"),
                           "requested_name": query}
                try:
                    rows = await asyncio.wait_for(provider(name, limit=max(1, min(limit, 5))), timeout=1.25)
                    attempt.update(status="success" if rows else "not_found", retrieved=len(rows))
                    attempts.append(attempt)
                    if rows:
                        results = []
                        for item in rows:
                            actual_name = item.get("name")
                            if not isinstance(actual_name, str) or not actual_name.strip():
                                continue
                            result = DrugSearchResult(
                                id=f"{source_id}_" + str(item.get("application_number") or item.get("id") or actual_name),
                                name_zh=item.get("name_cn") or "", name_en=actual_name, inn=actual_name,
                                category="来源名称候选", source=source_id, confidence=0.5,
                            ).to_dict()
                            result.update(sourceUrl=item.get("source_url", ""), identityStatus="candidate",
                                          queryName=name, requestedName=query,
                                          candidateBasis=candidate.get("basis", "literal"))
                            results.append(result)
                        return results, attempts
                except asyncio.TimeoutError:
                    attempt.update(status="timeout", error_type="TimeoutError")
                    attempts.append(attempt)
                except Exception as error:
                    attempt.update(status="error", error_type=type(error).__name__)
                    attempts.append(attempt)
            return [], attempts

        completed = await asyncio.gather(*(lookup(source, provider) for source, provider in providers))
        return {"results": [item for rows, _ in completed for item in rows],
                "attempts": [attempt for _, attempts in completed for attempt in attempts]}

    @app.get("/api/drugs/stats", tags=["drugs"], summary="药品数据库统计信息（终极版）")
    async def api_drug_stats():
        """返回终极版药品搜索系统的统计信息"""
        base_stats = get_drug_stats_extended()
        return {
            "database": {**base_stats, "total_inn_original": len(INN_TO_CN)},
            "external_sources": {
                "fda": {"name": "FDA openFDA label metadata", "coverage": "有界名称字段候选", "status": "已配置；访问状态按每次返回核对"},
                "ema": {"name": "EMA medicine metadata", "coverage": "有界成分/产品候选", "status": "已配置；首次元数据获取可超时"},
                "pmda": {"name": "PMDA official links", "coverage": "有界公开链接候选", "status": "已配置；不代表全库查全"},
            },
            "features": [
                "🚀 四层混合搜索架构",
                "中英文自由药名查询；建议不作为准入条件",
                "⚡ 智能Fallback机制",
                "🔬 FDA/EMA/PMDA实时搜索",
                "保留原名和候选名称；不自动确认药品身份",
                "📊 多源结果合并去重"
            ],
            "version": "5.0-literal-input",
            "last_updated": "2026-10-09",
            "performance": {
                "local_search_time": "< 20ms",
                "external_search_time": "最多5秒建议预算；超时仍可提交原药名",
                "auto_fallback": "✅ 启用",
            }
        }

    @app.get(
        "/api/drugs/search/inn",
        tags=["drugs"],
        summary="INN标准化"
    )
    async def api_normalize_drug(name: str):
        """将药品名称标准化为INN格式"""
        if not name or not name.strip():
            return {"error": "药品名称不能为空"}

        result = _drug_matcher.match(name)

        extended_match = None
        extended_results = search_drug_extended(name, limit=1)
        if extended_results:
            extended_match = extended_results[0]

        final_result = result.copy()
        database_source = "matcher"

        if extended_match:
            if extended_match["match_type"] == "exact":
                final_result["inn"] = extended_match["inn"]
                final_result["cn"] = extended_match["cn"]
                final_result["level"] = 5
                database_source = "extended_exact"
            elif extended_match["match_type"] == "prefix" and result.get("level", 0) <= 2:
                final_result["inn"] = extended_match["inn"]
                final_result["cn"] = extended_match["cn"]
                final_result["level"] = 4
                database_source = "extended_prefix"

        return {
            "original": name,
            "normalized": final_result.get("inn"),
            "name_cn": final_result.get("cn"),
            "match_level": final_result.get("level", 0),
            "database_source": database_source,
        }

    # ═══════════════════════════════════════════════════

    @app.get(
        "/api/datasources",
        tags=["management"],
        summary="获取启用的数据源列表及元数据",
        description="""
返回当前启用的数据源列表及元数据信息。

**返回内容：**
- datasources: 启用的数据源配置列表
- total: 数据源总数
- enabled_count: 启用的数据源数量

**每个数据源包含：**
- id: 数据源标识符
- name: 中文名称
- name_en: 英文名称
- icon: 图标
- enabled: 是否启用
- timeout: 超时时间
- order: 排序顺序
- estimated_duration: 预估查询时长
"""
    )
    async def get_datasources():
        import logging
        _ds_logger = logging.getLogger("pharmaintel.datasources")
        try:
            all_sources = config.DATASOURCES_CONFIG
            enabled = config.get_enabled_datasources()

            _ds_logger.info(
                "datasources endpoint called: total=%d, enabled=%d",
                len(all_sources), len(enabled),
            )

            return {
                "datasources": [
                    {
                        "id": next(
                            (k for k, v in all_sources.items() if v is ds),
                            ""
                        ),
                        "name": ds["name"],
                        "name_en": ds.get("name_en", ""),
                        "icon": ds.get("icon", ""),
                        "enabled": ds["enabled"],
                        "timeout": ds.get("timeout", 30),
                        "order": ds.get("order", 99),
                        "estimated_duration": ds.get("timeout", 30)
                    }
                    for ds in enabled
                ],
                "total": len(all_sources),
                "enabled_count": len(enabled)
            }
        except ImportError as e:
            _ds_logger.error("[DATASOURCE_IMPORT_ERROR] %s", e)
            raise HTTPException(
                status_code=503,
                detail={
                    "error_code": "DATASOURCE_MODULE_MISSING",
                    "message": "数据源模块加载失败，请检查依赖是否完整安装",
                    "suggestion": "运行 pip install -r requirements.txt 重装依赖",
                    "debug_info": str(e) if os.environ.get("DEBUG") else None,
                }
            )
        except AttributeError as e:
            _ds_logger.error("[DATASOURCE_ATTR_ERROR] %s", e)
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "DATASOURCE_CONFIG_BROKEN",
                    "message": "数据源配置结构异常，可能存在配置文件损坏或版本不兼容",
                    "suggestion": "请检查 config.py 中 DATASOURCES_CONFIG 定义是否完整，或重新初始化配置",
                    "debug_info": str(e) if os.environ.get("DEBUG") else None,
                }
            )
        except KeyError as e:
            _ds_logger.error("[DATASOURCE_KEY_ERROR] 缺少配置项: %s", e)
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "DATASOURCE_KEY_MISSING",
                    "message": f"数据源配置缺少必要字段: {e}",
                    "suggestion": "请检查 config.py 中每个数据源配置是否包含 name/enabled 等必填字段",
                    "debug_info": str(e) if os.environ.get("DEBUG") else None,
                }
            )
        except TypeError as e:
            _ds_logger.error("[DATASOURCE_TYPE_ERROR] 类型错误: %s", e)
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "DATASOURCE_TYPE_MISMATCH",
                    "message": "数据源配置类型不正确",
                    "suggestion": "请确保 config.py 中 DATASOURCES_CONFIG 为字典类型，且值为包含 name 字段的字典",
                    "debug_info": str(e) if os.environ.get("DEBUG") else None,
                }
            )
        except Exception as e:
            _ds_logger.exception("[DATASOURCE_UNEXPECTED] 未预期的异常: %s", e)
            raise HTTPException(
                status_code=500,
                detail={
                    "error_code": "DATASOURCE_UNKNOWN_ERROR",
                    "message": f"获取数据源信息失败: {type(e).__name__}",
                    "suggestion": "请查看服务器日志获取详细信息，必要时重启服务",
                    "debug_info": str(e) if os.environ.get("DEBUG") else None,
                }
            )

    @app.get("/", tags=["health"], include_in_schema=False)
    async def root():
        current_dist = _resolve_dist_dir()
        if (current_dist / "index.html").is_file():
            from fastapi.responses import FileResponse
            return FileResponse(current_dist / "index.html", media_type="text/html")
        return {"message": "PharmaIntel API 运行中，请访问 /docs 查看接口"}

    @app.get(
        "/health",
        tags=["health"],
        summary="健康检查",
        description="""
检查 API 服务是否正常运行。

**使用场景：**
- 监控系统健康状态
- 负载均衡器健康检查
- 服务启动验证

**返回：**
- status: 服务状态 (ok)
- version: 服务版本
- uptime: 运行时间（秒）
"""
    )
    async def health():
        return await quick_health_check()

    @app.get(
        "/health/detailed",
        tags=["health"],
        summary="详细健康检查",
        description="""
获取详细的系统健康检查报告。

**检查项目：**
- 数据库连接状态
- 缓存服务状态
- 外部 API 连接（FDA、EMA、PubMed）
- LLM API 可用性
- Redis 连接（如配置）
- 磁盘空间
- 内存使用

**参数：**
- include_external: 是否包含外部 API 检查（默认 true）
- include_system: 是否包含系统资源检查（默认 true）

**返回：**
- status: 整体健康状态
- checks: 各项检查结果列表
- summary: 检查结果统计
"""
    )
    async def health_detailed(
        include_external: bool = Query(True, description="是否包含外部 API 检查"),
        include_system: bool = Query(True, description="是否包含系统资源检查"),
    ):
        return await detailed_health_check(include_external, include_system)

    @app.get(
        "/health/ready",
        tags=["health"],
        summary="就绪探针",
        description="""
Kubernetes 就绪探针端点。

**用途：**
- 检查服务是否准备好接收流量
- 用于容器编排系统的就绪检查

**返回：**
- ready: 是否就绪
- checks: 核心服务状态
"""
    )
    async def health_ready():
        result = await readiness_check()
        if not result.get("ready"):
            from fastapi.responses import JSONResponse
            return JSONResponse(content=result, status_code=503)
        return result

    @app.get(
        "/health/live",
        tags=["health"],
        summary="存活探针",
        description="""
Kubernetes 存活探针端点。

**用途：**
- 检查服务是否存活
- 用于容器编排系统的存活检查

**返回：**
- alive: 是否存活
- uptime: 运行时间（秒）
"""
    )
    async def health_live():
        return await liveness_check()

    @app.get(
        "/health/sources",
        tags=["health"],
        summary="数据源健康检查",
        description="""
检查各数据源的连接状态。

**检查的数据源：**
- FDA API
- EMA Website
- PubMed API
- LLM API

**返回：**
- 各数据源的连接状态和响应时间
"""
    )
    async def health_sources():
        checker = get_health_checker()
        checks = await asyncio.gather(
            checker.check_fda_api(),
            checker.check_ema_website(),
            checker.check_pubmed_api(),
            checker.check_llm_api(),
        )
        return {
            "checked_at": time.time(),
            "sources": [c.to_dict() for c in checks],
            "summary": {
                "total": len(checks),
                "healthy": sum(1 for c in checks if c.status.value == "healthy"),
                "degraded": sum(1 for c in checks if c.status.value == "degraded"),
                "unhealthy": sum(1 for c in checks if c.status.value == "unhealthy"),
            }
        }

    @app.get(
        "/metrics",
        tags=["monitoring"],
        include_in_schema=False,
    )
    async def metrics_endpoint():
        from fastapi.responses import Response
        content, content_type = get_metrics_response()
        return Response(content=content, media_type=content_type)

    @app.get(
        "/api/metrics/summary",
        tags=["monitoring"],
        summary="获取监控指标摘要",
        description="""
获取 Prometheus 监控指标的摘要信息。

**返回内容：**
- 监控是否启用
- 指标前缀
- 可用指标列表
"""
    )
    async def metrics_summary():
        return get_metrics_summary()

    @app.post(
        "/query",
        response_model=TaskResponse,
        tags=["query"],
        summary="提交药品查询任务",
        description="""
提交一个药品查询任务，系统将异步查询多个数据源并生成报告。

**请求参数：**
- `drug_name`: 药品通用名（INN），必填
- `dosage_form`: 剂型，可选
- `specification`: 规格，可选
- `sources`: 指定查询的数据源，可选

**返回：**
- `task_id`: 任务 ID，用于后续查询状态
- `status`: 初始状态为 PENDING

**注意：**
- 任务为异步执行，需要轮询 `/tasks/{task_id}` 获取结果
- 建议先调用 `/api/validate` 验证参数
""",
        responses={
            400: {
                "description": "参数错误",
                "model": ErrorResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "code": "INVALID_DRUG_NAME",
                            "message": "药名不能为空",
                            "details": None
                        }
                    }
                }
            }
        }
    )
    async def query_drug(req: QueryRequest):
        drug = sanitize_input(req.drug_name, security_config.MAX_QUERY_LENGTH)
        drug_cn = req.drug_name_cn or ""
        if not drug:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_DRUG_NAME", "message": "药名不能为空"}
            )

        selected_datasources = req.selected_datasources
        if selected_datasources is not None:
            registry = {key: ds for key, ds in config.DATASOURCES_CONFIG.items() if ds in config.get_enabled_datasources()}
            valid_sources = {name for key, ds in registry.items() for name in (key, ds.get("result_key")) if name}
            if not selected_datasources or any(ds not in valid_sources for ds in selected_datasources):
                raise HTTPException(status_code=400, detail={"code": "INVALID_DATASOURCES", "message": "请选择有效且已启用的数据源"})
            selected_datasources = list(dict.fromkeys(selected_datasources))
        task_id = str(uuid.uuid4())[:8]
        tasks[task_id] = {
            "status":   "PENDING",
            "message":  "任务已排队，等待执行",
            "drug_name": drug,
            "selected_datasources": selected_datasources,
            "dosage_form": req.dosage_form or "",
            "specification": req.specification or "",
            "result":   None,
            "created_at": time.time(),
        }

        record_task_created()
        update_active_tasks(
            sum(1 for t in tasks.values() if t["status"] in ("PENDING", "RUNNING")),
            "running"
        )

        EXECUTOR.submit(run_pipeline_sync, drug, task_id, selected_datasources, drug_cn, req.dosage_form or "", req.specification or "")

        return TaskResponse(
            task_id=task_id,
            status="PENDING",
            message=f"任务 {task_id} 已创建，药品 {drug}，请在 /tasks/{task_id} 查询结果"
        )

    @app.get(
        "/tasks/{task_id}",
        tags=["query"],
        summary="查询任务状态",
        description="""
获取指定任务的执行状态和结果。

**任务状态：**
- `PENDING`: 任务排队中
- `RUNNING`: 任务执行中
- `DONE`: 任务完成
- `FAILED`: 任务失败

**返回数据：**
- 任务完成时，`result` 字段包含完整查询结果
- 结果包括各数据源数据和生成的报告
""",
        responses={
            404: {
                "description": "任务不存在",
                "model": ErrorResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "code": "TASK_NOT_FOUND",
                            "message": "任务不存在或已过期",
                            "details": None
                        }
                    }
                }
            }
        }
    )
    async def get_task(task_id: str):
        """获取任务状态，包含细粒度的数据源进度"""
        if task_id not in tasks:
            raise HTTPException(
                status_code=404,
                detail={"code": "TASK_NOT_FOUND", "message": "任务不存在或已过期"}
            )

        task = tasks[task_id]

        # 提取基础字段
        status = task.get("status", "UNKNOWN")
        done = status in ("DONE", "ERROR", "CANCELLED")
        result = task.get("result") if done else None

        response = {
            "task_id": task_id,
            "status": status,
            "message": task.get("message", ""),
            "drug_name": task.get("drug_name", ""),
            "done": done,
        }

        sources_progress = task.get("sources_progress")
        if sources_progress and isinstance(sources_progress, list):
            response["sources_progress"] = sources_progress

            total = len(sources_progress)
            counts = {"pending": 0, "running": 0, "success": 0, "partial": 0, "error": 0, "not_found": 0}

            for source in sources_progress:
                src_status = source.get("status", "pending")
                if src_status in counts:
                    counts[src_status] += 1

            completed = counts["success"] + counts["partial"] + counts["error"] + counts["not_found"]
            percentage = round((completed / total) * 100, 1) if total > 0 else 0

            running_count = counts["running"]
            pending_count = counts["pending"]
            estimated_remaining = (running_count + pending_count) * 15

            response["progress_summary"] = {
                "total": total,
                "pending": counts["pending"],
                "running": counts["running"],
                "success": counts["success"],
                "partial": counts["partial"],
                "error": counts["error"],
                "not_found": counts["not_found"],
                "percentage": percentage,
                "estimated_remaining": estimated_remaining
            }

        if done and result:
            response["result"] = result

        return response

    @app.post("/tasks/{task_id}/cancel", tags=["query"], summary="取消查询任务")
    async def cancel_task(task_id: str):
        from task_lifecycle import cancel_query
        if task_id not in tasks:
            raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "任务不存在或已过期"})
        task = cancel_query(task_id, tasks)
        return {"task_id": task_id, "status": task["status"], "message": task.get("message", "")}

    @app.get(
        "/tasks/{task_id}/report",
        tags=["query"],
        summary="下载报告文件",
        description="""
下载指定任务的 Word 报告文件。

**前置条件：**
- 任务必须已完成（status = DONE）
- 报告文件必须存在

**返回：**
- Content-Type: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
- 文件名格式: `{drug_name}_{timestamp}.docx`
""",
        responses={
            404: {
                "description": "任务或报告不存在",
                "model": ErrorResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "code": "REPORT_NOT_FOUND",
                            "message": "报告文件不存在",
                            "details": None
                        }
                    }
                }
            }
        }
    )
    async def download_report(task_id: str):
        if task_id not in tasks:
            raise HTTPException(
                status_code=404,
                detail={"code": "TASK_NOT_FOUND", "message": "任务不存在"}
            )

        result = tasks[task_id].get("result") or {}
        report_path = result.get("report_path")

        if not report_path or not os.path.exists(report_path):
            raise HTTPException(
                status_code=404,
                detail={"code": "REPORT_NOT_FOUND", "message": "报告文件不存在"}
            )

        from fastapi.responses import FileResponse
        filename = os.path.basename(report_path)
        return FileResponse(
            report_path,
            filename=filename,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )


    @app.get(
        "/tasks/{task_id}/report/llm",
        tags=["query"],
        summary="获取 LLM 生成的整合报告",
        description="""
获取 LLM 生成的 AI 整合报告（Markdown 格式）。

**前置条件：**
- 任务必须已完成（status = DONE）
- 必须已生成 LLM 报告

**返回：**
- Content-Type: text/markdown
- 文件名格式: {drug_name}_AI_Report.md
""",
        responses={
            404: {"description": "任务不存在或未生成 LLM 报告", "model": ErrorResponse}
        }
    )
    async def get_llm_report(task_id: str):
        from fastapi.responses import Response
        task = tasks.get(task_id)
        if not task or task.get("status") != "DONE":
            raise HTTPException(
                status_code=404,
                detail={"code": "TASK_NOT_FOUND", "message": "任务不存在或未完成"}
            )

        result = task.get("result", {})
        report_text = result.get("report_text")

        if not report_text:
            raise HTTPException(
                status_code=404,
                detail={"code": "LLM_REPORT_NOT_FOUND", "message": "该查询未生成 LLM 报告"}
            )

        drug_name = result.get("drug_name", "unknown")
        safe_filename = "".join(c for c in drug_name if c.isalnum() or c in "_- ")

        return Response(
            content=report_text,
            media_type="text/markdown",
            headers={
                "Content-Disposition": _download_disposition(f"{safe_filename}_AI_Report.md")
            }
        )

    @app.get(
        "/tasks/{task_id}/report/standard",
        tags=["query"],
        summary="获取标准结构化报告",
        description="""
获取自动生成的标准 Markdown 结构化报告。

**报告内容：**
- 查询概览（药品名、任务ID、数据源统计）
- 各数据源结果汇总表
- 每个数据源的详细数据
- 附录信息

**前置条件：**
- 任务必须已完成（status = DONE）

**返回：**
- Content-Type: text/markdown; charset=utf-8
- 文件名格式: {drug_name}_Standard_Report.md
""",
        responses={
            404: {"description": "任务不存在或未完成", "model": ErrorResponse}
        }
    )
    async def get_standard_report(task_id: str):
        from fastapi.responses import Response
        task = tasks.get(task_id)
        if not task or task.get("status") != "DONE":
            raise HTTPException(
                status_code=404,
                detail={"code": "TASK_NOT_FOUND", "message": "任务不存在或未完成"}
            )

        result = task.get("result", {})
        drug_name = result.get("drug_name", "unknown")
        data = result.get("data", {})

        report = _generate_standard_report(drug_name, data, task)

        safe_filename = "".join(c for c in drug_name if c.isalnum() or c in "_- ")
        return Response(
            content=report,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": _download_disposition(f"{safe_filename}_Standard_Report.md")
            }
        )

    @app.get(
        "/tasks/{task_id}/download/sources",
        tags=["query"],
        summary="下载数据源原始数据 ZIP 包",
        description="""
下载所有数据源的原始数据 ZIP 压缩包。

**ZIP 包内容：**
- README.md: 数据包索引和说明
- metadata.json: 查询元数据（任务ID、时间戳、数据源列表等）
- {序号}_{数据源ID}/{药品名}_{数据源ID}.json: 各数据源的 JSON 数据

**安全措施：**
- 验证任务存在且为 DONE 状态
- 文件名经过特殊字符过滤

**返回：**
- Content-Type: application/zip
- 文件名格式: {drug_name}_sources_{timestamp}.zip
""",
        responses={
            404: {"description": "任务不存在或未完成", "model": ErrorResponse}
        }
    )
    async def download_sources_zip(task_id: str):
        from fastapi.responses import Response
        task = tasks.get(task_id)
        if not task or task.get("status") != "DONE":
            raise HTTPException(
                status_code=404,
                detail={"code": "TASK_NOT_FOUND", "message": "任务不存在或未完成"}
            )

        result = task.get("result", {})
        drug_name = result.get("drug_name", "unknown")
        data = result.get("data", {})

        zip_buffer = io.BytesIO()

        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            readme_content = _generate_readme(drug_name, data, task)
            zipf.writestr("README.md", readme_content)

            metadata = {
                "task_id": task_id,
                "drug_name": drug_name,
                "query_time": task.get("created_at"),
                "completion_time": task.get("updated_at"),
                "datasources_count": len(data),
                "datasources": list(data.keys()),
                "generated_at": datetime.now().isoformat(),
                "version": "1.0"
            }
            zipf.writestr("metadata.json", json.dumps(metadata, indent=2, ensure_ascii=False))

            candidate = result.get("runtime_candidate_ledger")
            if candidate is not None:
                from runtime_candidate_ledger import runtime_candidate_members, read_generated_report_member
                # Only this task's supplied objects; no paths inside JSON are
                # opened. Stale/mismatched snapshots fail instead of exporting.
                try:
                    report_binding = result.get("runtime_report_binding")
                    generated_report = None
                    if report_binding is not None:
                        if (not isinstance(report_binding, dict) or report_binding.get("member") != "report.docx"
                                or report_binding.get("path") != str(Path(result.get("report_path", "")).resolve())
                                or not isinstance(report_binding.get("sha256"), str)):
                            raise ValueError("当前任务生成报告绑定不一致")
                        generated_report = read_generated_report_member(
                            Path(result["report_path"]), config.OUTPUT_DIR, "docx", expected_sha256=report_binding["sha256"])
                    from runtime_source_documents import export_document_members
                    documents = export_document_members(result.get("runtime_source_documents"), config.CACHE_DIR)
                    members = runtime_candidate_members(drug_name, data, result.get("parsed_data"),
                                                        result.get("translation_audit"), candidate,
                                                        generated_report=generated_report, source_documents=documents)
                except (ValueError, TypeError, KeyError, OSError) as exc:
                    raise HTTPException(status_code=409, detail={
                        "code": "CANDIDATE_SNAPSHOT_MISMATCH",
                        "message": "本任务待审台账与原始输入或翻译审计不一致，未导出；请重新核对本次任务。"}) from exc
                for member, body in members.items():
                    zipf.writestr(member, body)
            else:
                # Historical task snapshots predate this feature. Do not
                # create a candidate ledger using today's rules/data silently.
                zipf.writestr("runtime_candidates_not_available.json", json.dumps({
                    "status": "not_available", "medical_approval": False,
                    "reason": "本历史任务未保存运行待审台账；原始返回保留，不推定完整中译或受控报告贯通。"
                }, ensure_ascii=False, indent=2))

            for idx, (source_id, source_data) in enumerate(data.items(), 1):
                folder_name = f"{idx:02d}_{source_id}"

                if source_data and isinstance(source_data, (dict, list)):
                    json_content = json.dumps(source_data, indent=2, ensure_ascii=False, default=str)
                    safe_drug_name = "".join(c for c in drug_name if c.isalnum() or c in "_- ")
                    zipf.writestr(f"{folder_name}/{safe_drug_name}_{source_id}.json", json_content)
                else:
                    zipf.writestr(f"{folder_name}/{drug_name}_{source_id}.json", json.dumps({"error": "No data"}))

        zip_buffer.seek(0)

        safe_filename = "".join(c for c in drug_name if c.isalnum() or c in "_- ")
        return Response(
            content=zip_buffer.getvalue(),
            media_type="application/zip",
            headers={
                "Content-Disposition": _download_disposition(f"{safe_filename}_sources_{timestamp}.zip")
            }
        )

    @app.get(
        "/tasks",
        tags=["query"],
        summary="列出所有任务",
        description="""
获取当前系统中所有任务的简要列表。

**注意：**
- 任务存储在内存中，服务重启后会丢失
- 生产环境建议使用持久化存储
"""
    )
    async def list_tasks():
        return {
            "count": len(tasks),
            "tasks": [
                {"task_id": k, "status": v["status"], "drug": v.get("drug_name")}
                for k, v in tasks.items()
            ]
        }

    @app.get(
        "/api/tasks/recent",
        tags=["query"],
        summary="获取最近任务列表",
        description="""
获取最近创建的任务列表，按创建时间倒序排列。

**参数：**
- `limit`: 返回数量限制，默认 20，最大 100
"""
    )
    async def get_recent_tasks(limit: int = Query(20, ge=1, le=100, description="返回数量限制")):
        task_list = []
        for task_id, task_data in tasks.items():
            task_list.append({
                "task_id": task_id,
                "drug_name": task_data.get("drug_name", ""),
                "status": task_data.get("status", "PENDING"),
                "created_at": task_data.get("created_at", ""),
                "updated_at": task_data.get("updated_at", "")
            })
        task_list.sort(key=lambda x: x.get("created_at", "") or "", reverse=True)
        return task_list[:limit]

    # ── 剂型与规格双重确认接口 ─────────────────────────────

    @app.get(
        "/api/dosage-forms",
        tags=["validation"],
        summary="获取剂型选项列表",
        description="""
获取所有可用的剂型选项，按类别分组。

**返回格式：**
```json
[
  {
    "label": "口服固体制剂",
    "options": [
      {"value": "tablet", "label": "片剂", "description": "普通片剂、薄膜衣片等"}
    ]
  }
]
```

**用途：**
- 前端下拉框渲染
- 剂型选择验证
"""
    )
    async def get_dosage_forms():
        return {
            "status": "success",
            "data": get_dosage_form_options()
        }

    @app.get(
        "/api/specifications",
        tags=["validation"],
        summary="获取规格选项列表",
        description="""
根据剂型获取可用的规格选项。

**参数：**
- `dosage_form`: 剂型代码（如 tablet, capsule, injection）

**返回：**
- 该剂型下常用的规格选项列表
""",
        responses={
            400: {
                "description": "参数错误",
                "model": ErrorResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "code": "MISSING_DOSAGE_FORM",
                            "message": "剂型代码不能为空",
                            "details": None
                        }
                    }
                }
            }
        }
    )
    async def get_specifications(dosage_form: str = Query(..., description="剂型代码（如 tablet, capsule, injection）")):
        if not dosage_form:
            raise HTTPException(
                status_code=400,
                detail={"code": "MISSING_DOSAGE_FORM", "message": "剂型代码不能为空"}
            )
        
        specs = get_specification_options(dosage_form)
        return {
            "status": "success",
            "dosage_form": dosage_form,
            "data": specs
        }

    @app.post(
        "/api/validate",
        response_model=ValidationResult,
        tags=["validation"],
        summary="验证药品查询参数",
        description="""
验证药品名称、剂型、规格的组合是否有效。

**验证规则：**
1. 药品名称：非空，支持 INN 名称
2. 剂型：必须是预定义列表中的值
3. 规格：格式必须正确（如 500mg, 10ml）

**返回：**
- `is_valid`: 是否通过验证
- `errors`: 错误信息列表
- `normalized_data`: 标准化后的数据（验证通过时）
"""
    )
    async def validate_query_params(req: ValidateRequest):
        validator = DrugQueryValidator()
        
        drug_name = req.drug_name or ""
        dosage_form = req.dosage_form or ""
        specification = req.specification or ""
        
        is_valid, errors, normalized = validator.validate(
            drug_name, dosage_form, specification
        )
        
        return ValidationResult(
            is_valid=is_valid,
            errors=errors,
            normalized_data=normalized if is_valid else None
        )

    @app.post(
        "/api/validate/dosage-form",
        tags=["validation"],
        summary="单独验证剂型",
        description="""
验证单个剂型输入是否有效。

**参数：**
- `dosage_form`: 剂型名称或代码

**返回：**
- `is_valid`: 是否有效
- `matched`: 匹配到的剂型信息（有效时）
"""
    )
    async def validate_dosage_form_endpoint(dosage_form: str = Query(..., description="剂型名称或代码")):
        is_valid, error, matched = validate_dosage_form(dosage_form)
        
        return {
            "is_valid": is_valid,
            "error": error,
            "matched": {
                "code": matched.code,
                "name": matched.name,
                "category": matched.category.value,
                "common_units": matched.common_units,
            } if matched else None
        }

    @app.post(
        "/api/validate/specification",
        tags=["validation"],
        summary="单独验证规格",
        description="""
验证单个规格输入是否有效。

**参数：**
- `specification`: 规格字符串（如 30mg, 10ml）
- `dosage_form`: 剂型代码（可选，用于验证单位匹配）

**返回：**
- `is_valid`: 是否有效
- `matched`: 匹配到的规格信息（有效时）
"""
    )
    async def validate_specification_endpoint(
        specification: str = Query(..., description="规格字符串（如 30mg, 10ml）"),
        dosage_form: str = Query(None, description="剂型代码（可选，用于验证单位匹配）")
    ):
        is_valid, error, matched = validate_specification(specification, dosage_form)
        
        return {
            "is_valid": is_valid,
            "error": error,
            "matched": {
                "value": matched.value,
                "unit": matched.unit,
                "display_name": matched.display_name,
            } if matched else None
        }

    @app.get(
        "/api/form-config",
        tags=["validation"],
        summary="获取表单配置",
        description="""
获取完整的表单向导配置，供前端渲染使用。

**包含内容：**
- 字段定义
- 验证规则
- 选项列表
"""
    )
    async def get_form_config():
        return {
            "status": "success",
            "config": generate_genui_form_config()
        }

    @app.post(
        "/api/drug-query",
        response_model=TaskResponse,
        tags=["query"],
        summary="提交药品查询任务（带验证）",
        description="""
提交药品查询任务，自动验证参数。

**与 `/query` 的区别：**
- 自动验证药品名称、剂型、规格
- 验证失败返回详细错误信息
- 支持指定信息范围和输出格式

**请求参数：**
- `drug_name`: 药品通用名，必填
- `dosage_form`: 剂型，必填
- `specification`: 规格，必填
- `info_scope`: 信息范围，可选
- `output_format`: 输出格式，可选
""",
        responses={
            400: {
                "description": "参数验证失败",
                "model": ErrorResponse,
                "content": {
                    "application/json": {
                        "example": {
                            "code": "VALIDATION_ERROR",
                            "message": "参数验证失败",
                            "details": {"errors": ["剂型不能为空", "规格格式不正确"]}
                        }
                    }
                }
            }
        }
    )
    async def drug_query_with_validation(req: DrugQueryRequest):
        validator = DrugQueryValidator()
        sanitized_drug = sanitize_input(req.drug_name, security_config.MAX_QUERY_LENGTH)
        sanitized_dosage = sanitize_input(req.dosage_form, 100)
        sanitized_spec = sanitize_input(req.specification, 100)
        
        is_valid, errors, normalized = validator.validate(
            sanitized_drug, sanitized_dosage, sanitized_spec
        )
        
        if not is_valid:
            raise HTTPException(
                status_code=400, 
                detail={"code": "VALIDATION_ERROR", "message": "参数验证失败", "errors": errors}
            )
        
        drug = normalized.get("drug_name", sanitized_drug)
        dosage_form = normalized.get("dosage_form", "")
        specification = normalized.get("specification", "")
        
        task_id = str(uuid.uuid4())[:8]
        tasks[task_id] = {
            "status": "PENDING",
            "message": "任务已排队，等待执行",
            "drug_name": drug,
            "dosage_form": dosage_form,
            "specification": specification,
            "info_scope": req.info_scope,
            "output_format": req.output_format,
            "result": None,
            "created_at": time.time(),
        }

        record_task_created()
        update_active_tasks(
            sum(1 for t in tasks.values() if t["status"] in ("PENDING", "RUNNING")),
            "running"
        )
        
        EXECUTOR.submit(run_pipeline_sync, drug, task_id, None, "", dosage_form, specification)
        
        return TaskResponse(
            task_id=task_id,
            status="PENDING",
            message=f"任务 {task_id} 已创建，药品：{drug}（{dosage_form}，{specification}），请在 /tasks/{task_id} 查询结果"
        )

    # ── 管理 API ──────────────────────────────────────────
    
    @app.get(
        "/api/sources",
        tags=["management"],
        summary="获取数据源状态",
        description="""
获取所有可用数据源的配置和状态信息。

**返回内容：**
- 数据源 ID 和名称
- 启用状态
- 描述信息
- 图标标识
"""
    )
    async def get_sources_status():
        return {
            "sources": [
                {
                    "id": "fda_drugs",
                    "name": "FDA 药品数据库",
                    "enabled": True,
                    "description": "美国 FDA 药品说明书和 PK 参数",
                    "icon": "🇺🇸"
                },
                {
                    "id": "fda_guidance",
                    "name": "FDA BE 指南",
                    "enabled": True,
                    "description": "FDA 生物等效性研究指南",
                    "icon": "📋"
                },
                {
                    "id": "ema",
                    "name": "EMA 欧洲药品",
                    "enabled": True,
                    "description": "欧洲药品管理局 EPAR 产品信息",
                    "icon": "🇪🇺"
                },
                {
                    "id": "pubmed",
                    "name": "PubMed 文献",
                    "enabled": True,
                    "description": "医学文献数据库",
                    "icon": "📚"
                },
                {
                    "id": "cde",
                    "name": "CDE 临床试验",
                    "enabled": getattr(config, 'ENABLE_CDE', True),
                    "description": "中国 CDE 临床试验公示",
                    "icon": "🇨🇳"
                },
                {
                    "id": "ich_m13a",
                    "name": "ICH M13A",
                    "enabled": getattr(config, 'ENABLE_ICH_M13A', False),
                    "description": "低风险豁免评估（需本地 mineru）",
                    "icon": "🔬"
                },
                {
                    "id": "nmpa",
                    "name": "NMPA 中国药监局",
                    "enabled": getattr(config, 'ENABLE_NMPA', False),
                    "description": "中国药品数据（数据质量较差）",
                    "icon": "🏥"
                },
            ]
        }
    
    @app.get(
        "/api/sources/check",
        tags=["management"],
        summary="检查数据源健康状态",
        description="""
检查各数据源的连接健康状态。

**检查内容：**
- FDA API 连接
- EMA 网站连接
- PubMed 网站连接
- LLM API 配置状态

**返回：**
- 各数据源的健康状态
- 响应时间
- 错误信息（如有）
"""
    )
    async def check_sources_health():
        import httpx
        
        results = []
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get("https://api.fda.gov/drug/label.json?limit=1")
                results.append({
                    "id": "fda_drugs",
                    "name": "FDA 药品数据库",
                    "status": "healthy" if response.status_code == 200 else "error",
                    "response_time": response.elapsed.total_seconds(),
                    "message": "正常" if response.status_code == 200 else f"错误: {response.status_code}"
                })
        except Exception as e:
            results.append({
                "id": "fda_drugs",
                "name": "FDA 药品数据库",
                "status": "error",
                "response_time": None,
                "message": str(e)
            })
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get("https://www.ema.europa.eu/en/medicines")
                results.append({
                    "id": "ema",
                    "name": "EMA 欧洲药品",
                    "status": "healthy" if response.status_code == 200 else "error",
                    "response_time": response.elapsed.total_seconds(),
                    "message": "正常" if response.status_code == 200 else f"错误: {response.status_code}"
                })
        except Exception as e:
            results.append({
                "id": "ema",
                "name": "EMA 欧洲药品",
                "status": "error",
                "response_time": None,
                "message": str(e)
            })
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get("https://pubmed.ncbi.nlm.nih.gov/")
                results.append({
                    "id": "pubmed",
                    "name": "PubMed 文献",
                    "status": "healthy" if response.status_code == 200 else "error",
                    "response_time": response.elapsed.total_seconds(),
                    "message": "正常" if response.status_code == 200 else f"错误: {response.status_code}"
                })
        except Exception as e:
            results.append({
                "id": "pubmed",
                "name": "PubMed 文献",
                "status": "error",
                "response_time": None,
                "message": str(e)
            })
        
        llm_provider = getattr(config, 'LLM_PROVIDER', None)
        provider_key_map = {
            "minimax": getattr(config, 'MINIMAX_API_KEY', None),
            "openai": getattr(config, 'OPENAI_API_KEY', None),
            "anthropic": getattr(config, 'ANTHROPIC_API_KEY', None),
            "deepseek": getattr(config, 'OPENAI_API_KEY_THIRD', None),
            "siliconflow": getattr(config, 'OPENAI_API_KEY_THIRD', None),
        }
        llm_key = provider_key_map.get(llm_provider, None) if llm_provider else None
        
        results.append({
            "id": "llm",
            "name": f"LLM ({llm_provider or '未配置'})",
            "status": "healthy" if llm_key else "not_configured",
            "response_time": None,
            "message": "API Key 已配置" if llm_key else "未配置 API Key"
        })
        
        return {
            "checked_at": time.time(),
            "sources": results,
            "summary": {
                "total": len(results),
                "healthy": sum(1 for r in results if r["status"] == "healthy"),
                "error": sum(1 for r in results if r["status"] == "error"),
                "not_configured": sum(1 for r in results if r["status"] == "not_configured")
            }
        }
    
    @app.get(
        "/api/config",
        tags=["management"],
        summary="获取系统配置",
        description="""
获取当前系统配置信息（脱敏）。

**返回内容：**
- LLM 提供商和配置状态
- 服务端口和主机配置
- 功能开关状态

**注意：**
- 不包含敏感信息（如 API Key）
"""
    )
    async def get_config():
        return {
            "llm_provider": getattr(config, 'LLM_PROVIDER', None),
            "llm_configured": bool(
                getattr(config, 'MINIMAX_API_KEY', None) or
                getattr(config, 'OPENAI_API_KEY', None) or
                getattr(config, 'ANTHROPIC_API_KEY', None)
            ),
            "port": config.PORT,
            "host": config.HOST,
            "features": {
                "enable_cde": getattr(config, 'ENABLE_CDE', True),
                "enable_pubmed": getattr(config, 'ENABLE_PUBMED', True),
                "enable_ich_m13a": getattr(config, 'ENABLE_ICH_M13A', False),
                "enable_nmpa": getattr(config, 'ENABLE_NMPA', False),
            }
        }
    
    @app.get(
        "/api/stats",
        tags=["management"],
        summary="获取系统统计信息",
        description="""
获取系统运行统计信息。

**统计内容：**
- 任务统计（总数、待处理、运行中、已完成）
- 存储使用情况
- 最近查询的药品列表
"""
    )
    async def get_stats():
        total_tasks = len(tasks)
        pending_tasks = sum(1 for t in tasks.values() if t["status"] == "PENDING")
        running_tasks = sum(1 for t in tasks.values() if t["status"] == "RUNNING")
        completed_tasks = sum(1 for t in tasks.values() if t["status"] == "DONE")
        
        output_size = 0
        try:
            for file in RESULTS_DIR.glob("**/*"):
                if file.is_file():
                    output_size += file.stat().st_size
        except OSError:
            logger.debug("[Stats] 输出目录大小计算跳过")
        
        recent_drugs = []
        for task_id, task in sorted(tasks.items(), key=lambda x: x[1].get("created_at", 0), reverse=True)[:10]:
            if task.get("drug_name"):
                recent_drugs.append({
                    "task_id": task_id,
                    "drug_name": task["drug_name"],
                    "status": task["status"],
                    "created_at": task.get("created_at", time.time())
                })
        
        return {
            "tasks": {
                "total": total_tasks,
                "pending": pending_tasks,
                "running": running_tasks,
                "completed": completed_tasks
            },
            "storage": {
                "output_dir": str(RESULTS_DIR),
                "output_size_bytes": output_size,
                "output_size_mb": round(output_size / 1024 / 1024, 2)
            },
            "recent_drugs": recent_drugs,
            "cache": get_cache_stats(),
            "server_time": time.time()
        }

    @app.get(
        "/api/cache/stats",
        tags=["management"],
        summary="获取缓存统计信息",
        description="""
获取缓存系统的详细统计信息。

**统计内容：**
- 内存缓存统计（命中率、条目数、大小）
- Redis 缓存统计（如果配置）
- 缓存配置信息
"""
    )
    async def get_cache_statistics():
        stats = get_cache_stats()
        cache_manager = get_cache_manager()

        result = {
            "enabled": stats.get("enabled", False),
            "config": {
                "type": config.CACHE_TYPE,
                "ttl": config.CACHE_TTL,
                "max_size": config.CACHE_MAX_SIZE,
            },
            "stats": stats,
        }

        if cache_manager:
            result["memory_size_bytes"] = cache_manager.get_memory_size()

        return result

    @app.post(
        "/api/cache/clear",
        tags=["management"],
        summary="清空缓存",
        description="""
清空所有缓存数据。

**警告：**
- 此操作会清空所有缓存，可能导致短期性能下降
- 需要管理员权限
"""
    )
    async def clear_all_cache():
        clear_cache()
        return {
            "status": "success",
            "message": "缓存已清空",
            "timestamp": time.time()
        }

    @app.post(
        "/api/cache/cleanup",
        tags=["management"],
        summary="清理过期缓存",
        description="""
清理所有过期的缓存条目。

**返回：**
- 清理的条目数量
"""
    )
    async def cleanup_expired_cache():
        count = cleanup_cache()
        return {
            "status": "success",
            "cleaned_count": count,
            "message": f"已清理 {count} 个过期缓存条目",
            "timestamp": time.time()
        }

    @app.delete(
        "/api/cache/tag/{tag}",
        tags=["management"],
        summary="按标签失效缓存",
        description="""
根据标签失效缓存条目。

**参数：**
- `tag`: 缓存标签名称

**返回：**
- 失效的条目数量
"""
    )
    async def invalidate_cache_by_tag(tag: str):
        cache_manager = get_cache_manager()
        if cache_manager is None:
            return {
                "status": "error",
                "message": "缓存未启用",
                "invalidated_count": 0
            }

        count = cache_manager.invalidate_tag(tag)
        return {
            "status": "success",
            "tag": tag,
            "invalidated_count": count,
            "message": f"已失效 {count} 个缓存条目",
            "timestamp": time.time()
        }

    @app.get(
        "/api/csrf-token",
        tags=["security"],
        summary="获取 CSRF Token",
        description="""
获取用于 CSRF 防护的 Token。

**使用方法：**
1. 在发送 POST/PUT/DELETE 请求前，先调用此接口获取 Token
2. 将 Token 放入请求头 `X-CSRF-Token` 或表单字段 `csrf_token`
3. Token 有效期为 1 小时

**返回：**
- `csrf_token`: CSRF Token 字符串
- `expires_in`: 有效期（秒）
"""
    )
    async def get_csrf_token():
        token = generate_csrf_token()
        store_csrf_token(token)
        return {
            "csrf_token": token,
            "expires_in": validation_config.CSRF_TOKEN_EXPIRY,
            "header_name": "X-CSRF-Token",
            "form_field": "csrf_token"
        }

    @app.get(
        "/api/security/alerts",
        tags=["security"],
        summary="获取安全告警列表",
        description="""
获取系统记录的安全告警信息。

**告警类型：**
- SQL_INJECTION: SQL 注入攻击检测
- XSS: XSS 攻击检测
- PATH_TRAVERSAL: 路径遍历攻击检测
- BLOCKED_USER_AGENT: 恶意 User-Agent 检测

**参数：**
- `alert_type`: 过滤告警类型（可选）
- `severity`: 过滤严重程度（HIGH/MEDIUM/LOW）
- `limit`: 返回数量限制（默认 100）
"""
    )
    async def get_security_alerts_api(
        alert_type: str = Query(None, description="告警类型过滤"),
        severity: str = Query(None, description="严重程度过滤"),
        limit: int = Query(100, ge=1, le=1000, description="返回数量限制")
    ):
        alerts = get_security_alerts(alert_type=alert_type, severity=severity, limit=limit)
        return {
            "count": len(alerts),
            "alerts": alerts
        }

    @app.post(
        "/api/validate-input",
        tags=["security"],
        summary="验证输入数据",
        description="""
验证输入数据的安全性。

**验证内容：**
- SQL 注入检测
- XSS 攻击检测
- 路径遍历检测
- 输入清理

**请求体：**
```json
{
  "input": "要验证的输入字符串",
  "type": "drug_name|dosage_form|specification|general"
}
```
"""
    )
    async def validate_input_api(request: dict):
        input_value = request.get("input", "")
        input_type = request.get("type", "general")
        
        results = {
            "input": input_value[:100] if input_value else "",
            "type": input_type,
            "is_safe": True,
            "issues": [],
            "sanitized": None
        }
        
        sql_result = detect_sql_injection(input_value)
        if sql_result:
            results["is_safe"] = False
            results["issues"].append({"type": "SQL_INJECTION", "message": sql_result})
        
        xss_result = detect_xss(input_value)
        if xss_result:
            results["is_safe"] = False
            results["issues"].append({"type": "XSS", "message": xss_result})
        
        if input_type == "drug_name":
            validation_result = secure_validate_drug_name(input_value)
            results["sanitized"] = validation_result.sanitized_value
            if not validation_result.is_valid:
                results["is_safe"] = False
                results["issues"].append({"type": "VALIDATION", "message": validation_result.error_message})
        elif input_type == "dosage_form":
            validation_result = secure_validate_dosage_form(input_value)
            results["sanitized"] = validation_result.sanitized_value
            if not validation_result.is_valid:
                results["is_safe"] = False
                results["issues"].append({"type": "VALIDATION", "message": validation_result.error_message})
        elif input_type == "specification":
            validation_result = secure_validate_specification(input_value)
            results["sanitized"] = validation_result.sanitized_value
            if not validation_result.is_valid:
                results["is_safe"] = False
                results["issues"].append({"type": "VALIDATION", "message": validation_result.error_message})
        else:
            results["sanitized"] = secure_sanitize_input(input_value)
        
        return results

    @app.get(
        "/api/performance/rate-limit",
        tags=["monitoring"],
        summary="获取限流统计",
        description="""
获取限流器的统计信息。

**返回内容：**
- 限流器启用状态
- 限流策略
- 活跃的 IP 和用户桶数量
- 白名单和黑名单数量
"""
    )
    async def get_rate_limit_stats():
        limiter = get_rate_limiter()
        if limiter is None:
            return {
                "status": "error",
                "message": "限流器未启用"
            }
        return {
            "status": "success",
            "stats": limiter.get_stats()
        }

    @app.get(
        "/api/performance/circuit-breakers",
        tags=["monitoring"],
        summary="获取熔断器状态",
        description="""
获取所有熔断器的状态信息。

**返回内容：**
- 各数据源熔断器状态
- 失败计数和成功计数
- 熔断器打开时的重试时间
"""
    )
    async def get_circuit_breakers_status():
        registry = get_circuit_breaker_registry()
        return {
            "status": "success",
            "circuit_breakers": registry.get_all_status(),
            "summary": registry.get_all_stats()
        }

    @app.post(
        "/api/performance/circuit-breakers/{name}/reset",
        tags=["monitoring"],
        summary="重置熔断器",
        description="""
重置指定熔断器的状态。

**参数：**
- `name`: 熔断器名称（如 FDA(openFDA), EMA, PubMed 等）
"""
    )
    async def reset_circuit_breaker(name: str):
        registry = get_circuit_breaker_registry()
        cb = registry.get(name)
        if cb is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "CIRCUIT_BREAKER_NOT_FOUND", "message": f"熔断器 '{name}' 不存在"}
            )
        cb.reset()
        return {
            "status": "success",
            "message": f"熔断器 '{name}' 已重置",
            "circuit_breaker": cb.get_status()
        }

    @app.get(
        "/api/performance/stats",
        tags=["monitoring"],
        summary="获取性能统计",
        description="""
获取系统性能统计信息。

**返回内容：**
- 限流统计
- 熔断器统计
- 缓存统计
- 任务统计
"""
    )
    async def get_performance_stats():
        limiter = get_rate_limiter()
        registry = get_circuit_breaker_registry()
        
        return {
            "status": "success",
            "timestamp": time.time(),
            "rate_limit": limiter.get_stats() if limiter else {"enabled": False},
            "circuit_breakers": registry.get_all_stats(),
            "cache": get_cache_stats(),
            "tasks": {
                "total": len(tasks),
                "pending": sum(1 for t in tasks.values() if t["status"] == "PENDING"),
                "running": sum(1 for t in tasks.values() if t["status"] == "RUNNING"),
                "completed": sum(1 for t in tasks.values() if t["status"] == "DONE"),
            }
        }

    @app.get(
        "/api/alerts",
        tags=["alerting"],
        summary="获取告警列表",
        description="""
获取当前告警列表。

**参数：**
- `status`: 按状态过滤（pending/firing/resolved/silenced）
- `level`: 按级别过滤（info/warning/error/critical）
- `source`: 按来源过滤
- `limit`: 返回数量限制（默认 100）

**返回：**
- 告警列表
"""
    )
    async def get_alerts(
        status: Optional[str] = Query(None, description="状态过滤"),
        level: Optional[str] = Query(None, description="级别过滤"),
        source: Optional[str] = Query(None, description="来源过滤"),
        limit: int = Query(100, ge=1, le=1000, description="返回数量限制"),
    ):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            return {"status": "error", "message": "告警系统未启用", "alerts": []}

        status_enum = None
        if status:
            try:
                status_enum = AlertStatus(status)
            except ValueError:
                pass

        level_enum = None
        if level:
            try:
                level_enum = AlertLevel(level)
            except ValueError:
                pass

        alerts = alert_manager.get_alerts(
            status=status_enum,
            level=level_enum,
            source=source,
            limit=limit,
        )

        return {
            "status": "success",
            "count": len(alerts),
            "alerts": [a.to_dict() for a in alerts],
        }

    @app.get(
        "/api/alerts/history",
        tags=["alerting"],
        summary="获取告警历史",
        description="""
获取告警历史记录。

**参数：**
- `level`: 按级别过滤
- `source`: 按来源过滤
- `hours`: 查询最近 N 小时的记录（默认 24）
- `limit`: 返回数量限制（默认 100）

**返回：**
- 告警历史列表
"""
    )
    async def get_alert_history(
        level: Optional[str] = Query(None, description="级别过滤"),
        source: Optional[str] = Query(None, description="来源过滤"),
        hours: int = Query(24, ge=1, le=168, description="查询最近 N 小时"),
        limit: int = Query(100, ge=1, le=1000, description="返回数量限制"),
    ):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            return {"status": "error", "message": "告警系统未启用", "history": []}

        level_enum = None
        if level:
            try:
                level_enum = AlertLevel(level)
            except ValueError:
                pass

        start_time = time.time() - (hours * 3600)

        history = alert_manager.get_alert_history(
            level=level_enum,
            source=source,
            start_time=start_time,
            limit=limit,
        )

        return {
            "status": "success",
            "count": len(history),
            "hours": hours,
            "history": [a.to_dict() for a in history],
        }

    @app.get(
        "/api/alerts/stats",
        tags=["alerting"],
        summary="获取告警统计",
        description="""
获取告警系统统计信息。

**返回内容：**
- 告警总数和活跃告警数
- 按级别/来源/状态分布
- 活跃静默数量
- 已配置的告警通道
- 已配置的告警规则
"""
    )
    async def get_alert_stats():
        alert_manager = get_alert_manager()
        if alert_manager is None:
            return {"status": "error", "message": "告警系统未启用"}

        return {
            "status": "success",
            "stats": alert_manager.get_stats(),
        }

    @app.post(
        "/api/alerts/{alert_id}/resolve",
        tags=["alerting"],
        summary="解决告警",
        description="""
手动解决指定告警。

**参数：**
- `alert_id`: 告警 ID

**返回：**
- 操作结果
"""
    )
    async def resolve_alert(alert_id: str):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "ALERT_SYSTEM_DISABLED", "message": "告警系统未启用"}
            )

        success = alert_manager.resolve_alert(alert_id)
        if not success:
            raise HTTPException(
                status_code=404,
                detail={"code": "ALERT_NOT_FOUND", "message": f"告警 '{alert_id}' 不存在"}
            )

        return {
            "status": "success",
            "message": f"告警 '{alert_id}' 已解决",
            "alert_id": alert_id,
        }

    @app.post(
        "/api/alerts/silences",
        tags=["alerting"],
        summary="创建静默规则",
        description="""
创建告警静默规则。

**请求体：**
```json
{
  "matchers": [
    {"name": "severity", "value": "low", "is_regex": false}
  ],
  "duration": 3600,
  "created_by": "admin",
  "comment": "维护窗口静默"
}
```

**参数：**
- `matchers`: 匹配规则列表
- `duration`: 静默持续时间（秒）
- `created_by`: 创建者
- `comment`: 备注

**返回：**
- 静默规则 ID
"""
    )
    async def create_silence(request: dict):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "ALERT_SYSTEM_DISABLED", "message": "告警系统未启用"}
            )

        matchers = request.get("matchers", [])
        duration = request.get("duration", 3600)
        created_by = request.get("created_by", "api")
        comment = request.get("comment")

        silence_id = alert_manager.create_silence(
            matchers=matchers,
            duration=duration,
            created_by=created_by,
            comment=comment,
        )

        return {
            "status": "success",
            "silence_id": silence_id,
            "message": f"静默规则 '{silence_id}' 已创建",
            "expires_at": time.time() + duration,
        }

    @app.get(
        "/api/alerts/silences",
        tags=["alerting"],
        summary="获取静默规则列表",
        description="""
获取所有静默规则列表。

**返回：**
- 静默规则列表
"""
    )
    async def get_silences():
        alert_manager = get_alert_manager()
        if alert_manager is None:
            return {"status": "error", "message": "告警系统未启用", "silences": []}

        current_time = time.time()
        silences = []
        for silence_id, silence in alert_manager.silences.items():
            silence_data = silence.copy()
            silence_data["is_active"] = silence.get("expires_at", 0) > current_time
            silences.append(silence_data)

        return {
            "status": "success",
            "count": len(silences),
            "silences": silences,
        }

    @app.delete(
        "/api/alerts/silences/{silence_id}",
        tags=["alerting"],
        summary="删除静默规则",
        description="""
删除指定的静默规则。

**参数：**
- `silence_id`: 静默规则 ID

**返回：**
- 操作结果
"""
    )
    async def delete_silence(silence_id: str):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "ALERT_SYSTEM_DISABLED", "message": "告警系统未启用"}
            )

        success = alert_manager.delete_silence(silence_id)
        if not success:
            raise HTTPException(
                status_code=404,
                detail={"code": "SILENCE_NOT_FOUND", "message": f"静默规则 '{silence_id}' 不存在"}
            )

        return {
            "status": "success",
            "message": f"静默规则 '{silence_id}' 已删除",
            "silence_id": silence_id,
        }

    @app.post(
        "/api/alerts/test",
        tags=["alerting"],
        summary="发送测试告警",
        description="""
发送测试告警以验证告警通道配置。

**请求体：**
```json
{
  "level": "warning",
  "message": "这是一条测试告警",
  "source": "manual"
}
```

**参数：**
- `level`: 告警级别（info/warning/error/critical）
- `message`: 告警消息
- `source`: 告警来源

**返回：**
- 告警 ID 和发送结果
"""
    )
    async def test_alert(request: dict):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "ALERT_SYSTEM_DISABLED", "message": "告警系统未启用"}
            )

        level_str = request.get("level", "info")
        message = request.get("message", "测试告警")
        source = request.get("source", "manual")

        try:
            level = AlertLevel(level_str)
        except ValueError:
            level = AlertLevel.INFO

        alert = await send_alert(
            name="test_alert",
            level=level,
            message=message,
            source=source,
            labels={"type": "test"},
        )

        if alert is None:
            return {
                "status": "error",
                "message": "告警发送失败",
            }

        return {
            "status": "success",
            "message": "测试告警已发送",
            "alert": alert.to_dict(),
        }

    @app.get(
        "/api/alerts/rules",
        tags=["alerting"],
        summary="获取告警规则列表",
        description="""
获取所有告警规则配置。

**返回：**
- 告警规则列表
"""
    )
    async def get_alert_rules():
        alert_manager = get_alert_manager()
        if alert_manager is None:
            return {"status": "error", "message": "告警系统未启用", "rules": []}

        rules = []
        for name, rule in alert_manager.rules.rules.items():
            rules.append(rule.to_dict())

        return {
            "status": "success",
            "count": len(rules),
            "rules": rules,
        }

    @app.post(
        "/api/alerts/evaluate",
        tags=["alerting"],
        summary="手动评估告警规则",
        description="""
手动触发告警规则评估。

**请求体：**
```json
{
  "metrics": {
    "health_status": true,
    "error_rate": 0.05,
    "avg_response_time": 1.5,
    "cache_hit_rate": 0.8,
    "memory_percent": 75,
    "disk_percent": 60
  }
}
```

**返回：**
- 触发的告警列表
"""
    )
    async def evaluate_alerts(request: dict):
        alert_manager = get_alert_manager()
        if alert_manager is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "ALERT_SYSTEM_DISABLED", "message": "告警系统未启用"}
            )

        metrics = request.get("metrics", {})

        alerts = await alert_manager.evaluate_and_notify(metrics)

        return {
            "status": "success",
            "triggered_count": len(alerts),
            "alerts": [a.to_dict() for a in alerts],
        }

    @app.get(
        "/api/auth/status",
        tags=["auth"],
        summary="获取认证系统状态",
        description="""
获取认证系统的当前状态和配置信息。

**返回内容：**
- 认证是否启用
- JWT 配置信息
- 当前用户信息（如已认证）
"""
    )
    async def get_auth_status(request):
        auth_manager = get_auth_manager()
        auth_context = getattr(request.state, 'auth_context', None)
        
        return {
            "status": "success",
            "auth_enabled": auth_manager is not None and auth_manager.auth_enabled,
            "current_user": auth_context.to_dict() if auth_context else None,
            "config": {
                "api_key_header": getattr(config, 'API_KEY_HEADER', 'X-API-Key'),
                "jwt_expiration": getattr(config, 'JWT_EXPIRATION', 3600),
                "require_api_key_for_query": getattr(config, 'AUTH_REQUIRE_API_KEY_FOR_QUERY', False),
                "require_api_key_for_export": getattr(config, 'AUTH_REQUIRE_API_KEY_FOR_EXPORT', False),
            }
        }

    @app.post(
        "/api/auth/token",
        tags=["auth"],
        summary="获取 JWT Token",
        description="""
通过 API Key 换取 JWT Token。

**请求体：**
```json
{
  "api_key": "pi_xxxx..."
}
```

**返回：**
- JWT Token
- 过期时间
- 用户信息
"""
    )
    async def get_jwt_token(request: dict):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        api_key = request.get("api_key")
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail={"code": "MISSING_API_KEY", "message": "请提供 API Key"}
            )

        key_obj = auth_manager.authenticate_api_key(api_key)
        if not key_obj:
            raise HTTPException(
                status_code=401,
                detail={"code": "INVALID_API_KEY", "message": "无效或已过期的 API Key"}
            )

        token = auth_manager.generate_jwt(key_obj.user_id, key_obj.role)
        
        return {
            "status": "success",
            "token": token,
            "token_type": "Bearer",
            "expires_in": getattr(config, 'JWT_EXPIRATION', 3600),
            "user": {
                "user_id": key_obj.user_id,
                "role": key_obj.role.value,
            }
        }

    @app.post(
        "/api/auth/api-keys",
        tags=["auth"],
        summary="创建 API Key",
        description="""
创建新的 API Key。

**需要权限：** ADMIN

**请求体：**
```json
{
  "name": "My API Key",
  "role": "user",
  "expires_in": 2592000
}
```

**返回：**
- API Key（仅显示一次，请妥善保存）
- Key ID
- 配置信息
"""
    )
    async def create_new_api_key(request_obj, request: dict):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request_obj.state, 'auth_context', None)
        if not auth_context or not auth_context.has_permission(Permission.ADMIN):
            raise HTTPException(
                status_code=403,
                detail={"code": "PERMISSION_DENIED", "message": "需要管理员权限"}
            )

        name = request.get("name", "API Key")
        role_str = request.get("role", "service")
        expires_in = request.get("expires_in")

        try:
            role = Role(role_str)
        except ValueError:
            role = Role.SERVICE

        user_id = auth_context.user_id
        raw_key, api_key_obj = auth_manager.create_api_key(
            user_id=user_id,
            name=name,
            role=role,
            expires_in=expires_in,
        )

        auth_manager.log_audit(
            user_id=user_id,
            operation="api_key_create",
            resource=f"api_key:{api_key_obj.key_id}",
            status="success",
            details={"name": name, "role": role.value}
        )

        return {
            "status": "success",
            "api_key": raw_key,
            "key_id": api_key_obj.key_id,
            "name": api_key_obj.name,
            "role": api_key_obj.role.value,
            "expires_at": api_key_obj.expires_at,
            "message": "API Key 已创建，请妥善保存（仅显示一次）"
        }

    @app.get(
        "/api/auth/api-keys",
        tags=["auth"],
        summary="列出 API Keys",
        description="""
列出当前用户的所有 API Keys。

**返回：**
- API Key 列表（不包含实际密钥）
"""
    )
    async def list_api_keys(request):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request.state, 'auth_context', None)
        if not auth_context:
            raise HTTPException(
                status_code=401,
                detail={"code": "AUTHENTICATION_REQUIRED", "message": "需要认证"}
            )

        keys = auth_manager.api_key_manager.list_keys(user_id=auth_context.user_id)
        
        return {
            "status": "success",
            "count": len(keys),
            "api_keys": [k.to_dict() for k in keys]
        }

    @app.delete(
        "/api/auth/api-keys/{key_id}",
        tags=["auth"],
        summary="撤销 API Key",
        description="""
撤销指定的 API Key。

**需要权限：** Key 所属用户或 ADMIN
"""
    )
    async def revoke_api_key_endpoint(request, key_id: str):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request.state, 'auth_context', None)
        if not auth_context:
            raise HTTPException(
                status_code=401,
                detail={"code": "AUTHENTICATION_REQUIRED", "message": "需要认证"}
            )

        api_key = auth_manager.api_key_manager.get_key(key_id)
        if not api_key:
            raise HTTPException(
                status_code=404,
                detail={"code": "API_KEY_NOT_FOUND", "message": "API Key 不存在"}
            )

        if api_key.user_id != auth_context.user_id and not auth_context.has_permission(Permission.ADMIN):
            raise HTTPException(
                status_code=403,
                detail={"code": "PERMISSION_DENIED", "message": "无权操作此 API Key"}
            )

        auth_manager.revoke_api_key(key_id)
        
        auth_manager.log_audit(
            user_id=auth_context.user_id,
            operation="api_key_delete",
            resource=f"api_key:{key_id}",
            status="success"
        )

        return {
            "status": "success",
            "message": f"API Key '{key_id}' 已撤销"
        }

    @app.get(
        "/api/auth/audit-logs",
        tags=["auth"],
        summary="获取审计日志",
        description="""
获取审计日志列表。

**需要权限：** AUDIT

**参数：**
- `operation`: 按操作类型过滤
- `is_sensitive`: 仅显示敏感操作
- `limit`: 返回数量限制
"""
    )
    async def get_audit_logs_endpoint(
        request,
        operation: Optional[str] = Query(None, description="操作类型过滤"),
        is_sensitive: Optional[bool] = Query(None, description="仅敏感操作"),
        limit: int = Query(100, ge=1, le=1000, description="返回数量限制")
    ):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request.state, 'auth_context', None)
        if not auth_context or not auth_context.has_permission(Permission.AUDIT):
            raise HTTPException(
                status_code=403,
                detail={"code": "PERMISSION_DENIED", "message": "需要审计权限"}
            )

        logs = auth_manager.audit_logger.get_logs(
            operation=operation,
            is_sensitive=is_sensitive,
            limit=limit
        )

        return {
            "status": "success",
            "count": len(logs),
            "logs": [log.to_dict() for log in logs]
        }

    @app.get(
        "/api/auth/audit-logs/sensitive",
        tags=["auth"],
        summary="获取敏感操作审计日志",
        description="""
获取所有敏感操作的审计日志。

**需要权限：** AUDIT
"""
    )
    async def get_sensitive_audit_logs_endpoint(request, limit: int = Query(100, ge=1, le=1000)):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request.state, 'auth_context', None)
        if not auth_context or not auth_context.has_permission(Permission.AUDIT):
            raise HTTPException(
                status_code=403,
                detail={"code": "PERMISSION_DENIED", "message": "需要审计权限"}
            )

        logs = auth_manager.audit_logger.get_sensitive_operations(limit=limit)

        return {
            "status": "success",
            "count": len(logs),
            "logs": [log.to_dict() for log in logs]
        }

    @app.get(
        "/api/auth/audit-logs/stats",
        tags=["auth"],
        summary="获取审计日志统计",
        description="""
获取审计日志的统计信息。

**需要权限：** AUDIT
"""
    )
    async def get_audit_stats(request):
        auth_manager = get_auth_manager()
        if auth_manager is None or not auth_manager.auth_enabled:
            raise HTTPException(
                status_code=503,
                detail={"code": "AUTH_DISABLED", "message": "认证系统未启用"}
            )

        auth_context = getattr(request.state, 'auth_context', None)
        if not auth_context or not auth_context.has_permission(Permission.AUDIT):
            raise HTTPException(
                status_code=403,
                detail={"code": "PERMISSION_DENIED", "message": "需要审计权限"}
            )

        stats = auth_manager.audit_logger.get_stats()

        return {
            "status": "success",
            "stats": stats
        }

    @app.get(
        "/api/auth/permissions",
        tags=["auth"],
        summary="获取权限和角色信息",
        description="""
获取系统中所有权限和角色的定义。

**返回：**
- 权限列表
- 角色列表
- 角色权限映射
"""
    )
    async def get_permissions_info():
        from auth import ROLE_PERMISSIONS
        
        return {
            "status": "success",
            "permissions": [p.value for p in Permission],
            "roles": [r.value for r in Role],
            "role_permissions": {
                role.value: [p.value for p in perms]
                for role, perms in ROLE_PERMISSIONS.items()
            }
        }

    # A root static mount must follow every API route, including drug search.
    # Otherwise a production frontend build shadows /api/drugs/search and /query.
    dist_dir = _resolve_dist_dir()
    if dist_dir.exists():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="static")
    return app


# ── 启动 ──────────────────────────────────────────────
def main():
    if not FASTAPI_AVAILABLE:
        print("❌ FastAPI 未安装")
        print("   请运行：pip install fastapi uvicorn")
        print("   或：cd /workspace/仿制药开发 && pip install -r requirements.txt")
        return

    setup_logging(
        environment=config.ENVIRONMENT,
        json_format=config.ENVIRONMENT == "production",
        sanitize=True,
    )
    
    config.init_config(validate=True, print_summary=True)

    app = create_app()
    port = config.PORT
    host = config.HOST

    logger.info(f"PharmaIntel HTTP API 启动", extra={"host": host, "port": port})

    print(f"""
╔══════════════════════════════════════════════════════╗
║  PharmaIntel HTTP API                               ║
║  本地访问：http://localhost:{port}                      ║
║  局域网：http://<你电脑IP>:{port}                       ║
║  文档：    http://localhost:{port}/docs                ║
╚══════════════════════════════════════════════════════╝
    """)

    uvicorn.run(app, host=host, port=port, log_level="info")


app = create_app()


if __name__ == "__main__":
    main()
