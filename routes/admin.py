"""
routes/admin.py — 系统管理与配置端点

从 server.py 拆分的管理相关路由：
  - GET  /admin/stats          系统统计信息
  - GET  /admin/config         当前配置
  - POST /admin/config/update  更新配置
  - GET  /admin/cache/status   缓存状态
  - POST /admin/cache/clear    清除缓存
  - GET  /admin/users          用户列表
  - POST /admin/users          创建用户
  - GET  /admin/api-keys      API Key列表
  - POST /admin/api-keys      创建API Key
  - DELETE /admin/api-keys/{id} 废弃Key
  - GET  /admin/audit-log      审计日志
  - GET  /admin/alerts         告警列表
  - POST /admin/alerts/test   测试告警
  - GET  /admin/version        版本信息
  - GET  /admin/info           系统信息

路由数量：15个
原始位置：server.py L1858-2200+
"""

import sys
import os
import time
import logging
import platform
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Query, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from exceptions import make_error_response

logger = logging.getLogger(__name__)

router = APIRouter()


def _require_admin(request: Request):
    auth_context = getattr(request.state, 'auth_context', None)
    if not auth_context:
        return JSONResponse(
            status_code=401,
            content=make_error_response("auth_error", "需要管理员认证", "请提供有效的管理员 API Key 或 JWT Token"),
        )
    try:
        from auth import Permission
        if not auth_context.has_permission(Permission.ADMIN):
            return JSONResponse(
                status_code=403,
                content=make_error_response("auth_error", "权限不足，需要管理员权限", "请联系管理员获取相应权限"),
            )
    except Exception as e:
        logger.warning(f"[Admin] 权限检查异常: {type(e).__name__}: {e}")
        return JSONResponse(
            status_code=403,
            content=make_error_response("auth_error", "权限不足，需要管理员权限", "请联系管理员获取相应权限"),
        )
    return None


class ConfigUpdateRequest(BaseModel):
    key: str = Field(..., description="配置项名称")
    value: str = Field(..., description="新值")


@router.get("/admin/stats", summary="系统统计信息")
async def get_system_stats(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from task_queue_persistent import PersistentTaskQueue
        tasks = PersistentTaskQueue("data/tasks.db", ttl_days=7)
        stats = tasks.get_stats()

        stats.update({
            "server_info": {
                "uptime": time.time() - getattr(get_system_stats, '_start_time', time.time()),
            },
        })
        return stats
    except Exception as e:
        logger.error(f"获取系统统计信息失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取系统统计信息失败", "请稍后重试"),
        )


@router.get("/admin/config", summary="获取当前配置")
async def get_config(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        import config as cfg
        safe_config = {
            "environment": getattr(cfg, 'ENVIRONMENT', 'development'),
            "debug": getattr(cfg, 'DEBUG', False),
            "auth_enabled": getattr(cfg, 'AUTH_ENABLED', False),
            "log_level": getattr(cfg, 'LOG_LEVEL', 'INFO'),
            "max_query_length": getattr(cfg, 'MAX_QUERY_LENGTH', 200),
            "version": getattr(cfg, 'VERSION', '0.2.0'),
        }
        return safe_config
    except Exception as e:
        logger.error(f"获取配置失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取配置失败", "请稍后重试"),
        )


@router.post("/admin/config/update", summary="更新运行时配置")
async def update_config(req: ConfigUpdateRequest, request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        import config as cfg

        allowed_keys = ['LOG_LEVEL', 'DEBUG']
        if req.key not in allowed_keys:
            return JSONResponse(
                status_code=422,
                content=make_error_response("validation_error", f"不允许修改配置项: {req.key}", f"仅允许修改: {', '.join(allowed_keys)}"),
            )

        old_value = getattr(cfg, req.key, None)
        setattr(cfg, req.key, req.value)

        return {
            "key": req.key,
            "old_value": str(old_value),
            "new_value": req.value,
            "updated_at": time.time(),
        }
    except Exception as e:
        logger.error(f"更新配置失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "更新配置失败", "请稍后重试"),
        )


@router.get("/admin/cache/status", summary="缓存状态")
async def cache_status(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from cache_manager import get_cache_stats
        stats = get_cache_stats()
        return stats or {"status": "cache_manager_not_available"}
    except Exception as e:
        logger.error(f"获取缓存状态失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取缓存状态失败", "请稍后重试"),
        )


@router.post("/admin/cache/clear", summary="清除缓存")
async def clear_cache(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from cache_manager import clear_all_cache
        cleared = clear_all_cache()
        return {"cleared": cleared, "timestamp": time.time()}
    except Exception as e:
        logger.error(f"清除缓存失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "清除缓存失败", "请稍后重试"),
        )


@router.get("/admin/users", summary="用户列表")
async def list_users(limit: int = Query(50, ge=1, le=200), request: Request = None):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    auth_manager = None
    try:
        from auth import get_auth_manager
        auth_manager = get_auth_manager()
    except (ImportError, AttributeError) as e:
        logger.debug(f"[Admin] auth模块不可用: {type(e).__name__}")

    if not auth_manager:
        return {"users": [], "note": "认证系统未启用"}

    try:
        users = auth_manager.user_manager.list_users()
        return {
            "users": [u.to_dict() for u in users[:limit]],
            "total": len(users),
        }
    except Exception as e:
        logger.error(f"获取用户列表失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取用户列表失败", "请稍后重试"),
        )


@router.post("/admin/users", summary="创建用户")
async def create_user(username: str = Query(...), role: str = Query("user"), request: Request = None):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from auth import get_auth_manager, Role
        auth_manager = get_auth_manager()
        if not auth_manager:
            return JSONResponse(
                status_code=503,
                content=make_error_response("internal_error", "认证系统未启用", "请先启用认证系统"),
            )

        role_enum = Role(role) if role in [r.value for r in Role] else Role.USER
        user = auth_manager.user_manager.create_user(username=username, role=role_enum)
        return user.to_dict()
    except Exception as e:
        logger.error(f"创建用户失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "创建用户失败", "请检查参数后重试"),
        )


@router.get("/admin/api-keys", summary="API Key列表")
async def list_api_keys(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from auth import get_auth_manager
        auth_manager = get_auth_manager()
        if not auth_manager:
            return {"keys": [], "note": "认证系统未启用"}

        keys = auth_manager.api_key_manager.list_keys()
        return {
            "keys": [k.to_dict(include_hash=False) for k in keys],
            "total": len(keys),
        }
    except Exception as e:
        logger.error(f"获取API Key列表失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取API Key列表失败", "请稍后重试"),
        )


@router.post("/admin/api-keys", summary="创建API Key")
async def create_api_key(
    name: str = Query(..., description="Key名称"),
    role: str = Query("service", description="角色"),
    expires_in: Optional[int] = Query(None, description="过期时间（秒）"),
    request: Request = None,
):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from auth import get_auth_manager, Role
        auth_manager = get_auth_manager()
        if not auth_manager:
            return JSONResponse(
                status_code=503,
                content=make_error_response("internal_error", "认证系统未启用", "请先启用认证系统"),
            )

        admin_user = auth_manager.user_manager.create_user(
            username=f"key_{name}_{int(time.time())}",
            role=Role.ADMIN,
            metadata={"auto_created": True}
        )

        raw_key, key_obj = auth_manager.create_api_key(
            user_id=admin_user.user_id,
            name=name,
            role=Role(role.upper()),
            expires_in=expires_in,
        )

        return {
            "key": raw_key,
            "key_id": key_obj.key_id,
            "role": key_obj.role.value,
            "expires_at": key_obj.expires_at,
            "warning": "请妥善保存此Key，之后将无法再次查看明文",
        }
    except Exception as e:
        logger.error(f"创建API Key失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "创建API Key失败", "请检查参数后重试"),
        )


@router.delete("/admin/api-keys/{key_id}", summary="废弃API Key")
async def revoke_api_key(key_id: str, request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from auth import get_auth_manager
        auth_manager = get_auth_manager()
        if not auth_manager:
            return JSONResponse(
                status_code=503,
                content=make_error_response("internal_error", "认证系统未启用", "请先启用认证系统"),
            )

        success = auth_manager.revoke_api_key(key_id)
        if not success:
            return JSONResponse(
                status_code=404,
                content=make_error_response("not_found", "Key不存在或已废弃", "请检查Key ID是否正确"),
            )

        return {"revoked": True, "key_id": key_id}
    except Exception as e:
        logger.error(f"废弃API Key失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "废弃API Key失败", "请稍后重试"),
        )


@router.get("/admin/audit-log", summary="审计日志")
async def get_audit_log(
    limit: int = Query(100, ge=1, le=1000),
    operation: Optional[str] = Query(None),
    request: Request = None,
):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from auth import get_auth_manager, get_audit_logs
        auth_manager = get_auth_manager()
        if not auth_manager:
            return {"logs": [], "note": "认证系统未启用"}

        logs = get_audit_logs(limit=limit, operation=operation)
        return {
            "logs": [log.to_dict() for log in logs],
            "total": len(logs),
        }
    except Exception as e:
        logger.error(f"获取审计日志失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取审计日志失败", "请稍后重试"),
        )


@router.get("/admin/alerts", summary="告警列表")
async def get_alerts(level: Optional[str] = Query(None), request: Request = None):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from alerting import get_alert_manager
        mgr = get_alert_manager()
        if not mgr:
            return {"alerts": []}

        alerts = mgr.get_active_alerts()
        if level:
            alerts = [a for a in alerts if a.level.value == level.lower()]

        return {"alerts": [a.to_dict() for a in alerts], "total": len(alerts)}
    except Exception as e:
        logger.error(f"获取告警列表失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取告警列表失败", "请稍后重试"),
        )


@router.post("/admin/alerts/test", summary="测试告警通道")
async def test_alert(channel: str = Query("log"), request: Request = None):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        from alerting import send_alert, AlertLevel
        success = send_alert(
            level=AlertLevel.INFO,
            title="测试告警",
            message="这是一条来自管理接口的测试告警",
            channel=channel,
        )
        return {"success": success, "channel": channel}
    except Exception as e:
        logger.error(f"测试告警失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "测试告警失败", "请检查告警通道配置"),
        )


@router.get("/admin/version", summary="版本信息")
async def version_info(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        import config as cfg
        return {
            "version": getattr(cfg, 'VERSION', '0.2.0'),
            "phase": "3",
            "build_time": time.strftime('%Y-%m-%d %H:%M:%S'),
            "git_commit": "phase3-mvp",
        }
    except Exception as e:
        logger.error(f"获取版本信息失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取版本信息失败", "请稍后重试"),
        )


@router.get("/admin/info", summary="系统详细信息")
async def system_info(request: Request):
    auth_error = _require_admin(request)
    if auth_error:
        return auth_error
    try:
        import psutil
        process = psutil.Process(os.getpid())

        return {
            "system": {
                "python": platform.python_version(),
            },
            "process": {
                "memory_mb": round(process.memory_info().rss / 1024 / 1024, 2),
                "cpu_percent": process.cpu_percent(),
                "threads": process.num_threads(),
            },
        }
    except Exception as e:
        logger.error(f"获取系统信息失败: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content=make_error_response("internal_error", "获取系统信息失败", "请稍后重试"),
        )
