"""
routes/reports.py — 报告下载 API（R5.2 / R5.3）

实现三个核心接口：
  - POST /api/reports/generate     创建异步报告生成任务
  - GET  /api/reports/status/{task_id}  轮询报告生成进度
  - GET  /api/reports/download/{uuid}   一次性安全下载

安全机制：
  - HMAC-SHA256 签名验证（require_valid_signature）
  - IP 级速率限制（rate_limit，每 IP 每 10 分钟最多 5 次生成）
  - 文件大小上限（file_size_limit，50MB）
  - 下载链接单次使用 + 过期时间（默认 30 分钟）
  - 文件路径随机化

审计日志：
  - 记录每次生成/下载请求的 IP、时间、药品名、状态等

兼容原有路由，保持与项目现有设计模式一致。
"""

import os
import sys
import uuid
import hmac
import hashlib
import time
import json
import secrets
import threading
import shutil
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass, field
from functools import wraps
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from exceptions import make_error_response

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

import config

class ReportInputRoute(APIRoute):
    """Keep invalid report declarations at 400 without echoing private evidence."""
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def checked_handler(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                if request.method != "POST" or request.url.path != "/api/reports/generate":
                    raise
                fields = [".".join(str(part) for part in error["loc"]) for error in exc.errors()]
                raise HTTPException(status_code=400, detail=make_error_response(
                    "validation_error", "报告请求字段类型或格式无效", "请核对字段：" + ", ".join(fields))) from exc

        return checked_handler


router = APIRouter(route_class=ReportInputRoute)


# ============================================================================
# 常量与配置
# ============================================================================

VALID_FORMATS = {"docx", "pdf", "markdown", "zip"}
FORMAT_MIME_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "markdown": "text/markdown; charset=utf-8",
    "zip": "application/zip",
}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
DOWNLOAD_EXPIRE_SECONDS = int(os.getenv("REPORT_DOWNLOAD_EXPIRE_SECONDS", "1800"))
REPORT_GENERATE_RATE_LIMIT = int(os.getenv("REPORT_GENERATE_RATE_LIMIT", "5"))
REPORT_RATE_LIMIT_WINDOW = int(os.getenv("REPORT_RATE_LIMIT_WINDOW", "600"))
HMAC_SECRET_FILE = BASE_DIR / ".hmac_secret"


def _load_or_create_hmac_secret() -> str:
    env_secret = os.getenv("REPORT_HMAC_SECRET") or os.getenv("JWT_SECRET")
    if env_secret:
        return env_secret
    try:
        if HMAC_SECRET_FILE.exists():
            stored = HMAC_SECRET_FILE.read_text().strip()
            if stored:
                return stored
    except OSError:
        pass
    secret = secrets.token_hex(32)
    try:
        HMAC_SECRET_FILE.write_text(secret)
        logger.info("已生成新的 HMAC 密钥并保存到 %s", HMAC_SECRET_FILE)
    except OSError as exc:
        logger.warning("无法保存 HMAC 密钥到文件 (%s)，重启后将重新生成", exc)
    return secret


HMAC_SECRET = _load_or_create_hmac_secret()

REPORTS_DIR = BASE_DIR / "tmp" / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================================
# Pydantic 请求/响应模型
# ============================================================================

class ReportGenerateRequest(BaseModel):
    model_config = {"extra": "forbid"}
    drug_name: str = Field(..., min_length=1, max_length=200, description="药品名称")
    format: str = Field("docx", description="报告格式: docx | pdf (含docx+PDF双文件) | markdown | zip")
    include_mapping_report: bool = Field(True, description="是否包含字段映射报告")
    include_llm_report: bool = Field(True, description="是否包含 LLM 分析报告")
    evidence_bundle: Optional[Dict[str, Any]] = Field(None, description="已有受控证据，显式来源/定位/审阅/适用性及section；不接收自由报告文本")
    reviewed_evidence_dossier: Optional[Dict[str, Any]] = Field(None, description="已整理来源/完整所选段/中译/陈述及未认证审阅声明；与evidence_bundle互斥，不调用模型")
    evidence_translation_review: Optional[Dict[str, Any]] = Field(None, description="本次受控正文的现有中译审阅记录；程序仅转存，不审签")
    raw_data: Optional[Dict[str, Any]] = Field(None, description="受控交接时本次原始应用输入；不按其中路径读取文件")
    parsed_data: Optional[Dict[str, Any]] = Field(None, description="受控交接时本次解析输入；不得自动提升为证据")


class ReportGenerateResponse(BaseModel):
    task_id: str
    status: str
    created_at: str
    estimated_time_seconds: int


class ReportStatusResponse(BaseModel):
    task_id: str
    status: str
    progress: int = 0
    phase: str = ""
    message: str = ""
    download_url: Optional[str] = None
    error: Optional[str] = None
    report_bridge: Optional[Dict[str, Any]] = None
    evidence_download_url: Optional[str] = None
    candidate_download_url: Optional[str] = None


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Optional[dict] = None


# ============================================================================
# 数据模型
# ============================================================================

@dataclass
class ReportTask:
    task_id: str
    drug_name: str
    fmt: str
    include_mapping_report: bool
    include_llm_report: bool
    status: str = "pending"
    progress: int = 0
    phase: str = ""
    message: str = ""
    file_path: Optional[str] = None
    file_name: Optional[str] = None
    file_size: int = 0
    error: Optional[str] = None
    download_url: Optional[str] = None
    sig: Optional[str] = None
    exp: Optional[float] = None
    download_count: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    evidence_bundle: Optional[Dict[str, Any]] = None
    reviewed_evidence_dossier: Optional[Dict[str, Any]] = None
    evidence_translation_review: Optional[Dict[str, Any]] = None
    raw_data: Optional[Dict[str, Any]] = None
    parsed_data: Optional[Dict[str, Any]] = None
    report_bridge: Optional[Dict[str, Any]] = None
    evidence_package_path: Optional[str] = None
    candidate_package_path: Optional[str] = None
    artifact_dir: Optional[str] = None


@dataclass
class AuditEntry:
    timestamp: float
    operation: str
    ip: Optional[str]
    drug_name: Optional[str]
    status: str
    file_name: Optional[str] = None
    file_size: int = 0
    details: Dict[str, Any] = field(default_factory=dict)


# ============================================================================
# 全局状态管理
# ============================================================================

_tasks: Dict[str, ReportTask] = {}
_tasks_lock = threading.RLock()
_audit_log: list = []
_audit_lock = threading.Lock()
_rate_limit_store: Dict[str, list] = {}
_rate_limit_lock = threading.Lock()
_executor: Optional[ThreadPoolExecutor] = None


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="report_gen")
    return _executor


# ============================================================================
# 安全装饰器
# ============================================================================

def rate_limit(max_requests: int = 5, window_seconds: int = 600):
    """
    API 速率限制装饰器（基于 IP 地址）。

    Args:
        max_requests: 时间窗口内最大请求数（默认 5 次）
        window_seconds: 时间窗口大小（默认 600 秒 = 10 分钟）
    """

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                    break
            if not request:
                for v in kwargs.values():
                    if isinstance(v, Request):
                        request = v
                        break

            client_ip = request.client.host if request and request.client else "unknown"

            with _rate_limit_lock:
                now = time.time()
                timestamps = _rate_limit_store.get(client_ip, [])
                timestamps = [t for t in timestamps if now - t < window_seconds]
                if len(timestamps) >= max_requests:
                    reset_at = timestamps[0] + window_seconds
                    raise HTTPException(
                        status_code=429,
                        detail=make_error_response(
                            "validation_error",
                            f"报告生成频率超限，每 {window_seconds // 60} 分钟最多 {max_requests} 次",
                            f"请在 {int(reset_at - now)} 秒后重试",
                        ),
                    )
                timestamps.append(now)
                _rate_limit_store[client_ip] = timestamps

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def require_valid_signature():
    """
    验证下载链接的 HMAC-SHA256 签名。

    签名算法: HMAC-SHA256(secret, "{file_uuid}:{exp_timestamp}")
    通过查询参数 sig 和 exp 进行验证。
    """

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            sig = kwargs.get("sig")
            exp_str = kwargs.get("exp")

            if not sig or not exp_str:
                raise HTTPException(
                    status_code=400,
                    detail=make_error_response("validation_error", "缺少签名参数 (sig, exp)", "请使用完整的下载链接，包含 sig 和 exp 参数"),
                )

            try:
                exp = float(exp_str)
            except (ValueError, TypeError):
                raise HTTPException(
                    status_code=400,
                    detail=make_error_response("validation_error", "过期时间参数格式错误", "请使用正确的下载链接"),
                )

            if time.time() > exp:
                raise HTTPException(
                    status_code=410,
                    detail=make_error_response("validation_error", "下载链接已过期", "请重新获取下载链接"),
                )

            file_uuid = kwargs.get("file_uuid")
            expected_sig = _generate_signature(file_uuid, exp)

            if not hmac.compare_digest(str(sig), str(expected_sig)):
                logger.warning(
                    "无效的下载签名",
                    extra={"ip": kwargs.get("_client_ip"), "uuid": file_uuid},
                )
                raise HTTPException(
                    status_code=403,
                    detail=make_error_response("auth_error", "签名验证失败，下载链接无效", "请重新获取下载链接"),
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


def file_size_limit(max_size_bytes: int = MAX_FILE_SIZE_BYTES):
    """
    文件大小限制装饰器。

    在返回文件响应前检查文件大小是否超过限制。
    """

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)
            if isinstance(result, FileResponse):
                file_path = getattr(result, 'path', None) or getattr(result, 'file_path', None)
                if file_path and os.path.exists(file_path):
                    size = os.path.getsize(file_path)
                    if size > max_size_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=make_error_response("validation_error", f"文件过大 ({size / 1024 / 1024:.1f}MB > {max_size_bytes / 1024 / 1024:.0f}MB)", "请选择较小的报告格式或联系管理员"),
                        )
            return result

        return wrapper

    return decorator


# ============================================================================
# HMAC 签名工具函数
# ============================================================================

def _generate_signature(file_uuid: str, exp: float) -> str:
    """生成 HMAC-SHA256 签名"""
    message = f"{file_uuid}:{exp}"
    signature = hmac.new(
        HMAC_SECRET.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()
    return signature


def _generate_download_url(task: ReportTask) -> tuple:
    """为已完成的任务生成一次性下载链接"""
    exp = time.time() + DOWNLOAD_EXPIRE_SECONDS
    sig = _generate_signature(task.task_id, exp)
    download_url = f"/api/reports/download/{task.task_id}?sig={sig}&exp={exp}"
    return download_url, sig, exp


# ============================================================================
# 审计日志
# ============================================================================

def _add_audit_log(entry: AuditEntry):
    """添加审计日志条目"""
    with _audit_lock:
        _audit_log.append(entry)
        max_entries = int(os.getenv("REPORT_AUDIT_MAX_ENTRIES", "5000"))
        if len(_audit_log) > max_entries:
            _audit_log[:] = _audit_log[-max_entries:]


def _get_audit_logs(
    operation: Optional[str] = None,
    limit: int = 100,
) -> list:
    """获取审计日志"""
    with _audit_lock:
        logs = list(_audit_log)
    if operation:
        logs = [e for e in logs if e.operation == operation]
    return logs[-limit:]


# ============================================================================
# 任务状态管理
# ============================================================================

def _get_task(task_id: str) -> Optional[ReportTask]:
    with _tasks_lock:
        return _tasks.get(task_id)


def _update_task(task_id: str, **kwargs):
    with _tasks_lock:
        task = _tasks.get(task_id)
        if task:
            for k, v in kwargs.items():
                if hasattr(task, k):
                    setattr(task, k, v)
            task.updated_at = time.time()


def _cleanup_task_files(task: ReportTask) -> None:
    """Delete only this task's generated directory, after absolute-path checks."""
    if task.artifact_dir:
        try:
            if str(uuid.UUID(task.task_id)) != task.task_id:
                raise ValueError("非规范任务ID")
            root = REPORTS_DIR.resolve()
            expected = root / task.task_id
            target = Path(task.artifact_dir)
            if target.is_symlink() or target.resolve() != expected or expected.parent != root:
                raise ValueError("生成目录不在本任务输出范围")
            if target.exists():
                shutil.rmtree(target)
        except (OSError, ValueError):
            logger.warning("拒绝或未完成过期任务目录清理: %s", task.task_id)
        return
    if task.file_path:
        try:
            target = Path(task.file_path)
            resolved = target.resolve()
            if not any(resolved.is_relative_to(root.resolve()) for root in (REPORTS_DIR, BASE_DIR / "output")):
                raise ValueError("报告文件不在输出范围")
            if target.is_file():
                target.unlink()
        except (OSError, ValueError):
            logger.warning("拒绝或未完成过期报告文件清理: %s", task.task_id)


def _cleanup_expired_tasks() -> int:
    """惰性清理过期任务和文件"""
    removed = 0
    cutoff = time.time() - DOWNLOAD_EXPIRE_SECONDS * 2
    with _tasks_lock:
        to_remove = [
            tid for tid, t in _tasks.items()
            if t.status in ("completed", "failed") and t.updated_at < cutoff
        ]
        for tid in to_remove:
            task = _tasks.pop(tid, None)
            if task:
                _cleanup_task_files(task)
            removed += 1
    if removed > 0:
        logger.info(f"已清理 {removed} 个过期报告任务")
    return removed


# ============================================================================
# 报告生成后台任务
# ============================================================================

def _run_report_generation(task_id: str):
    """在线程池中执行报告生成（同步阻塞）"""
    task = _get_task(task_id)
    if not task:
        return

    try:
        _update_task(task_id, status="processing", phase="initializing", progress=5)

        from main import run_query_pipeline, parse_and_summarize
        from llm_integration import generate_dual_report
        from report_generator import generate_report as unified_generate_report

        import asyncio
        controlled_bundle = getattr(task, "evidence_bundle", None)
        controlled_dossier = getattr(task, "reviewed_evidence_dossier", None)
        controlled = controlled_bundle is not None or controlled_dossier is not None
        if controlled:
            _update_task(task_id, phase="controlled_handoff", progress=40,
                         message="正在交接已有受控证据；原始输入不自动成为医学支持...")
            raw_data = getattr(task, "raw_data", None) or {}
            parsed_data = getattr(task, "parsed_data", None) or {}
        else:
            _update_task(task_id, phase="querying_sources", progress=10, message="正在查询数据源...")
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                raw_data = loop.run_until_complete(run_query_pipeline(task.drug_name))
            finally:
                loop.close()
            _update_task(task_id, phase="parsing_data", progress=40, message="正在解析数据...")
            parsed_data = parse_and_summarize(raw_data, task.drug_name)

        _update_task(task_id, phase="generating_llm_report", progress=60,
                     message="正在生成 LLM 分析报告..." if task.include_llm_report else "跳过 LLM 报告")

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            handoff = ({"evidence_bundle": controlled_bundle,
                        "reviewed_evidence_dossier": controlled_dossier,
                        "evidence_translation_review": getattr(task, "evidence_translation_review", None)}
                       if controlled else {})
            reports = loop.run_until_complete(generate_dual_report(
                task.drug_name, raw_data, parsed_data, allow_llm=task.include_llm_report,
                **handoff,
            ))
            markdown_content = reports.get("llm_report") or reports["template_report"]
        finally:
            loop.close()

        _update_task(task_id, phase="generating_file", progress=80,
                     message=f"正在生成 {task.fmt} 格式文件...")

        output_dir = BASE_DIR / "output"
        output_dir.mkdir(exist_ok=True)

        random_suffix = secrets.token_hex(4)

        evidence_package_path = None
        if controlled:
            if task.fmt == "pdf":
                raise ValueError("受控十四章草稿尚无已验收PDF导出；不能调用旧摘要报告器冒充")
            from evidence_report_bridge import export_application_evidence
            artifact_dir = BASE_DIR / "tmp" / "reports" / task_id
            _update_task(task_id, artifact_dir=str(artifact_dir))
            generated = export_application_evidence(
                reports["controlled_evidence_bridge"], artifact_dir,
                raw_data=getattr(task, "raw_data", None), parsed_data=getattr(task, "parsed_data", None),
                translation_audit=reports["translation_audit"],
                reference_library_snapshot=reports.get("reference_library"),
            )
            evidence_package_path = generated["zip_path"]
            final_path = generated[{"docx": "docx_path", "markdown": "markdown_path", "zip": "zip_path"}[task.fmt]]
        elif task.fmt == "pdf":
            result = unified_generate_report(
                drug_name=task.drug_name,
                raw_data=raw_data,
                parsed_data=parsed_data,
                markdown_content=markdown_content or f"# {task.drug_name}\n",
                formats=["docx", "pdf"],
            )
            if not result.pdf_path or not os.path.exists(result.pdf_path):
                raise RuntimeError("PDF 生成失败；未以其他格式冒充 PDF 完成")
            final_path = result.pdf_path
        elif task.fmt == "docx":
            result = unified_generate_report(
                drug_name=task.drug_name,
                raw_data=raw_data,
                parsed_data=parsed_data,
                markdown_content=markdown_content or f"# {task.drug_name}\n",
                formats=["docx"],
            )
            final_path = result.docx_path
        elif task.fmt == "markdown":
            md_content = markdown_content or f"# {task.drug_name} 报告\n\n生成时间: {datetime.now().isoformat()}\n"
            safe_name = "".join(c for c in task.drug_name if c.isalnum() or c in "_- ")
            final_path = output_dir / f"{safe_name}_{random_suffix}.md"
            final_path.write_text(md_content, encoding="utf-8")
            from report_generator import _create_sources_zip
            _create_sources_zip(task.drug_name, raw_data, final_path.with_suffix(".sources.zip"))
            final_path.with_suffix(".parsed.json").write_text(
                json.dumps(parsed_data, ensure_ascii=False, indent=2, default=str), encoding="utf-8",
            )
        elif task.fmt == "zip":
            result = unified_generate_report(
                drug_name=task.drug_name,
                raw_data=raw_data,
                parsed_data=parsed_data,
                markdown_content=markdown_content or f"# {task.drug_name}\n",
                formats=["docx"],
            )
            if not result.zip_path or not result.docx_path:
                raise RuntimeError("中文报告或来源资料包未生成")
            import zipfile
            final_path = Path(result.output_dir) / "report_bundle.zip"
            with zipfile.ZipFile(final_path, "w", zipfile.ZIP_DEFLATED) as bundle:
                bundle.write(result.zip_path, "sources.zip")
                bundle.write(result.docx_path, "report.docx")
                bundle.writestr("report.md", markdown_content)
        else:
            result = unified_generate_report(
                drug_name=task.drug_name,
                raw_data=raw_data,
                parsed_data=parsed_data,
                markdown_content=markdown_content or f"# {task.drug_name}\n",
                formats=["docx"],
            )
            final_path = result.docx_path

        if not final_path or not os.path.isfile(final_path):
            raise RuntimeError("报告文件未生成")

        candidate_package_path = None
        if not controlled:
            from runtime_candidate_ledger import (export_runtime_candidate_package, runtime_candidate_members,
                                                  read_generated_report_member)
            artifact_dir = REPORTS_DIR / task_id
            _update_task(task_id, artifact_dir=str(artifact_dir))
            # Use this call's in-memory snapshots, never metadata file paths.
            # The common report entry point may have added a local preflight.
            candidate_raw = dict(raw_data)
            candidate_raw["reference_library"] = reports.get("reference_library")
            candidate = reports["runtime_candidate_ledger"]
            if task.fmt == "zip":
                with zipfile.ZipFile(final_path, "a", zipfile.ZIP_DEFLATED) as bundle:
                    for name, body in runtime_candidate_members(task.drug_name, candidate_raw, parsed_data,
                                                              reports["translation_audit"], candidate).items():
                        bundle.writestr(name, body)
            # One signed download delivers both this generated report and its
            # review ledger. Never read a path declared inside caller payloads.
            generated_report = read_generated_report_member(
                Path(final_path), BASE_DIR / "output", task.fmt, max_bytes=MAX_FILE_SIZE_BYTES)
            generated = export_runtime_candidate_package(
                artifact_dir / "runtime_candidates", task.drug_name,
                candidate_raw, parsed_data, reports["translation_audit"], candidate,
                generated_report=generated_report)
            candidate_package_path = generated["zip_path"]
        file_size = os.path.getsize(final_path)
        file_name = os.path.basename(final_path)

        download_url, sig, exp = _generate_download_url(_get_task(task_id))

        _update_task(
            task_id,
            status="completed",
            progress=100,
            phase="completed",
            message="报告生成完成",
            file_path=str(final_path),
            file_name=file_name,
            file_size=file_size,
            download_url=download_url,
            sig=sig,
            exp=exp,
            report_bridge=reports.get("report_bridge"),
            evidence_package_path=evidence_package_path,
            candidate_package_path=candidate_package_path,
        )

        _add_audit_log(AuditEntry(
            timestamp=time.time(),
            operation="report_generate",
            ip=task.client_ip,
            drug_name=task.drug_name,
            status="completed",
            file_name=file_name,
            file_size=file_size,
            details={"task_id": task_id, "format": task.fmt},
        ))

        logger.info(
            "报告生成完成",
            extra={
                "task_id": task_id,
                "drug_name": task.drug_name,
                "format": task.fmt,
                "file_size": file_size,
            },
        )

    except Exception as e:
        error_msg = "报告生成过程中发生内部错误"
        logger.error(
            "报告生成失败",
            extra={"task_id": task_id, "error": f"{type(e).__name__}: {e}"},
            exc_info=True,
        )

        _update_task(
            task_id,
            status="failed",
            phase="error",
            message=f"报告生成失败: {error_msg}",
            error=error_msg,
        )

        _add_audit_log(AuditEntry(
            timestamp=time.time(),
            operation="report_generate",
            ip=_get_task(task_id).client_ip if _get_task(task_id) else None,
            drug_name=_get_task(task_id).drug_name if _get_task(task_id) else None,
            status="failed",
            details={"task_id": task_id, "error": error_msg},
        ))


# ============================================================================
# API 接口 1: POST /api/reports/generate
# ============================================================================

@router.post(
    "/api/reports/generate",
    response_model=ReportGenerateResponse,
    summary="创建异步报告生成任务",
    description="""
提交报告生成请求，系统将在后台异步执行。

**流程**: 提交请求 → 创建任务 → 后台查询数据源 → LLM分析 → 生成文件 → 返回下载链接

**参数说明**:
- drug_name: 药品名称（必填）
- format: 输出格式 docx/pdf/markdown/zip（默认 docx）
- include_mapping_report: 是否包含字段映射报告（默认 true）
- include_llm_report: 是否包含 LLM 分析报告（默认 true）
- evidence_bundle: 可选已有受控证据；显式提供时不重新查询，不由自由文本产生证据
- reviewed_evidence_dossier: 可选已整理来源/完整所选段/中译/陈述台账，与evidence_bundle互斥；审阅声明未认证
- evidence_translation_review: 可选本次受控正文中译审阅记录；与raw/parsed机器审计分开
- raw_data / parsed_data: 可选本次受控交接原始输入；仅保留，不按其中路径读取原件

**限流规则**: 每 IP 每 10 分钟最多 5 次生成请求
""",
    responses={
        400: {"description": "参数错误", "model": ErrorResponse},
        429: {"description": "频率限制", "model": ErrorResponse},
    },
)
@rate_limit(max_requests=REPORT_GENERATE_RATE_LIMIT, window_seconds=REPORT_RATE_LIMIT_WINDOW)
async def generate_report(req: ReportGenerateRequest, request: Request):
    if req.format not in VALID_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=make_error_response("validation_error", f"不支持的格式: {req.format}，可选值: {', '.join(sorted(VALID_FORMATS))}", "请使用 docx、pdf、markdown 或 zip 格式"),
        )

    if req.evidence_bundle is not None or req.reviewed_evidence_dossier is not None:
        if req.format == "pdf":
            raise HTTPException(status_code=400, detail=make_error_response(
                "validation_error", "受控十四章草稿尚未支持验收后的PDF导出", "请使用docx、markdown或zip；完整附件交付请选择zip"))
        from evidence_report_bridge import assemble_application_evidence
        try:
            assemble_application_evidence(req.drug_name.strip(), req.evidence_bundle, req.evidence_translation_review,
                                         reviewed_evidence_dossier=req.reviewed_evidence_dossier)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=make_error_response(
                "validation_error", "受控证据输入不满足交接契约", str(exc))) from exc
    elif any(value is not None for value in (req.evidence_translation_review, req.raw_data, req.parsed_data)):
        raise HTTPException(status_code=400, detail=make_error_response(
            "validation_error", "没有受控证据包不能绑定其原始输入或正文翻译记录", "原查询请求可省略这些字段"))

    task_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "")[:200]

    task = ReportTask(
        task_id=task_id,
        drug_name=req.drug_name.strip(),
        fmt=req.format,
        include_mapping_report=req.include_mapping_report,
        include_llm_report=req.include_llm_report,
        status="processing",
        progress=0,
        phase="queued",
        message="任务已创建，排队中",
        client_ip=client_ip,
        user_agent=user_agent,
        evidence_bundle=req.evidence_bundle,
        reviewed_evidence_dossier=req.reviewed_evidence_dossier,
        evidence_translation_review=req.evidence_translation_review,
        raw_data=req.raw_data,
        parsed_data=req.parsed_data,
    )

    with _tasks_lock:
        _tasks[task_id] = task
        _cleanup_expired_tasks()

    executor = _get_executor()
    executor.submit(_run_report_generation, task_id)

    _add_audit_log(AuditEntry(
        timestamp=time.time(),
        operation="report_generate",
        ip=client_ip,
        drug_name=req.drug_name,
        status="submitted",
        details={"task_id": task_id, "format": req.format},
    ))

    logger.info(
        "报告生成任务已提交",
        extra={
            "task_id": task_id,
            "drug_name": req.drug_name,
            "format": req.format,
            "ip": client_ip,
        },
    )

    return ReportGenerateResponse(
        task_id=task_id,
        status="processing",
        created_at=now,
        estimated_time_seconds=30,
    )


# ============================================================================
# API 接口 2: GET /api/reports/status/{task_id}
# ============================================================================

@router.get(
    "/api/reports/status/{task_id}",
    response_model=ReportStatusResponse,
    summary="轮询报告生成进度",
    description="""
查询异步报告生成任务的当前状态和进度。

**状态流转**: pending → processing → completed | failed

**返回字段**:
- status: pending | processing | completed | failed
- progress: 0-100 的进度百分比
- phase: 当前阶段描述
- download_url: 仅在 completed 状态时提供（含签名的一次性链接）
- report_bridge: 未提供受控证据包/已机械组装草稿的独立状态
- evidence_download_url: 本任务完整Word、JSON与双语交接ZIP；与单报告共享一次下载限制
""",
    responses={
        404: {"description": "任务不存在或已过期", "model": ErrorResponse},
    },
)
async def get_report_status(task_id: str):
    task = _get_task(task_id)
    if not task:
        raise HTTPException(
            status_code=404,
            detail=make_error_response("not_found", "任务不存在或已过期被清理", "请检查任务ID是否正确"),
        )

    response = ReportStatusResponse(
        task_id=task.task_id,
        status=task.status,
        progress=task.progress,
        phase=task.phase,
        message=task.message,
        error=task.error,
        report_bridge=task.report_bridge,
    )

    if task.status == "completed" and task.download_url:
        if task.exp and time.time() > task.exp:
            new_url, new_sig, new_exp = _generate_download_url(task)
            _update_task(task_id, download_url=new_url, sig=new_sig, exp=new_exp)
            response.download_url = new_url
        else:
            response.download_url = task.download_url
        if task.evidence_package_path:
            response.evidence_download_url = response.download_url + "&package=evidence"
        if task.candidate_package_path:
            response.candidate_download_url = response.download_url + "&package=candidates"

    return response


# ============================================================================
# API 接口 3: GET /api/reports/download/{uuid}
# ============================================================================

@router.get(
    "/api/reports/download/{file_uuid}",
    summary="一次性安全下载报告文件",
    description="""
通过签名验证的安全下载接口。

**安全措施**:
- HMAC-SHA256 签名验证
- 过期时间检查（默认 30 分钟）
- 单次下载限制（下载后链接立即失效）
- 文件路径随机化防猜测

**必需查询参数**:
- sig: HMAC-SHA256 签名
- exp: 过期时间戳（Unix 秒）
""",
    responses={
        400: {"description": "缺少签名参数", "model": ErrorResponse},
        403: {"description": "签名无效", "model": ErrorResponse},
        404: {"description": "文件不存在", "model": ErrorResponse},
        410: {"description": "链接已过期", "model": ErrorResponse},
        413: {"description": "文件过大", "model": ErrorResponse},
    },
)
@require_valid_signature()
@file_size_limit()
async def download_report(
    file_uuid: str,
    sig: str = Query(..., description="HMAC-SHA256 签名"),
    exp: str = Query(..., description="过期时间戳"),
    request: Request = None,
    package: Optional[str] = Query(None, description="evidence为受控证据ZIP，candidates为普通查询待审台账ZIP；与单报告共用一次下载限制"),
):
    task = _get_task(file_uuid)
    if not task:
        raise HTTPException(
            status_code=404,
            detail=make_error_response("not_found", "报告文件不存在或已被清理", "请检查下载链接是否正确"),
        )

    if task.status != "completed":
        raise HTTPException(
            status_code=404,
            detail=make_error_response("not_found", f"报告尚未生成完成（当前状态: {task.status}）", "请等待报告生成完成后再下载"),
        )

    if package not in (None, "evidence", "candidates"):
        raise HTTPException(status_code=400, detail=make_error_response("validation_error", "未知报告包类型", "使用evidence、candidates或省略"))
    selected_path = (task.evidence_package_path if package == "evidence" else
                     task.candidate_package_path if package == "candidates" else task.file_path)
    if not selected_path or not os.path.isfile(selected_path):
        raise HTTPException(
            status_code=404,
            detail=make_error_response("not_found", "报告文件已被删除", "请重新生成报告"),
        )

    allowed_dir = os.path.realpath(str(REPORTS_DIR))
    real_file_path = os.path.realpath(selected_path)
    output_dir = os.path.realpath(str(BASE_DIR / "output"))
    if not Path(real_file_path).is_relative_to(Path(allowed_dir)) and not Path(real_file_path).is_relative_to(Path(output_dir)):
        logger.warning(f"路径遍历攻击嫌疑: uuid={file_uuid}, path={task.file_path}")
        raise HTTPException(
            status_code=403,
            detail=make_error_response("auth_error", "文件路径无效", "请联系管理员"),
        )
    if os.path.getsize(selected_path) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail=make_error_response("validation_error", "报告包超过大小上限", "请缩小本次输入范围"))

    with _tasks_lock:
        current_task = _tasks.get(file_uuid)
        if current_task and current_task.download_count >= 1:
            _update_task(file_uuid, download_url=None, sig=None, exp=None)
            raise HTTPException(
                status_code=410,
                detail=make_error_response("validation_error", "下载链接已使用过，仅允许单次下载", "请重新生成报告获取新的下载链接"),
            )
        if current_task:
            current_task.download_count += 1

    file_path = selected_path
    file_size = os.path.getsize(file_path)
    file_name = os.path.basename(file_path) if package is not None else (task.file_name or os.path.basename(file_path))
    media_type = FORMAT_MIME_TYPES["zip"] if package is not None else FORMAT_MIME_TYPES.get(task.fmt, "application/octet-stream")

    client_ip = request.client.host if request and request.client else "unknown"

    _add_audit_log(AuditEntry(
        timestamp=time.time(),
        operation="report_download",
        ip=client_ip,
        drug_name=task.drug_name,
        status="success",
        file_name=file_name,
        file_size=file_size,
        details={"task_id": file_uuid, "format": task.fmt},
    ))

    logger.info(
        "报告文件已下载",
        extra={
            "task_id": file_uuid,
            "file_name": file_name,
            "file_size": file_size,
            "ip": client_ip,
        },
    )

    return FileResponse(
        path=file_path,
        filename=file_name,
        media_type=media_type,
        headers={
            "Content-Length": str(file_size),
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ============================================================================
# 辅助管理接口
# ============================================================================

@router.get(
    "/api/reports/tasks",
    summary="列出所有报告任务",
    tags=["reports-admin"],
)
async def list_report_tasks(limit: int = Query(20, ge=1, le=100)):
    with _tasks_lock:
        tasks_list = sorted(
            _tasks.values(),
            key=lambda t: t.created_at,
            reverse=True,
        )[:limit]
    return {
        "count": len(tasks_list),
        "tasks": [
            {
                "task_id": t.task_id,
                "drug_name": t.drug_name,
                "status": t.status,
                "progress": t.progress,
                "phase": t.phase,
                "format": t.fmt,
                "created_at": t.created_at,
            }
            for t in tasks_list
        ],
    }


@router.get(
    "/api/reports/audit-log",
    summary="获取报告操作审计日志",
    tags=["reports-admin"],
)
async def get_report_audit_log(
    operation: Optional[str] = Query(None, description="筛选操作类型"),
    limit: int = Query(50, ge=1, le=500),
):
    logs = _get_audit_logs(operation=operation, limit=limit)
    return {
        "count": len(logs),
        "logs": [
            {
                "timestamp": datetime.fromtimestamp(e.timestamp, tz=timezone.utc).isoformat(),
                "operation": e.operation,
                "ip": e.ip,
                "drug_name": e.drug_name,
                "status": e.status,
                "file_name": e.file_name,
                "file_size": e.file_size,
                "details": e.details,
            }
            for e in reversed(logs)
        ],
    }
