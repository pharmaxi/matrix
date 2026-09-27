"""
routes/__init__.py — 路由模块包

将 server.py 中的 54 个路由拆分为 6 个独立模块：

  - health.py:    健康检查、监控指标（8个路由）
  - query.py:     药品查询、任务管理（12个路由）
  - reports.py:   报告生成、下载（6个路由）
  - admin.py:     系统管理、配置、用户管理（15个路由）
  - sources.py:   数据源直接查询、验证（13个路由）
  - drugs.py:     药品搜索与建议（5+路由）

使用方法：
    from routes import register_all_routes
    register_all_routes(app)

迁移状态：Phase 3 第二阶段（新增drugs模块）
"""

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from .health import router as health_router
from .query import router as query_router
from .reports import router as reports_router
from .admin import router as admin_router
from .sources import router as sources_router
from .drugs import router as drugs_router

from exceptions import make_error_response


def register_all_routes(app):
    """
    注册所有路由模块到 FastAPI 应用。

    Args:
        app: FastAPI 应用实例
    """
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        first_error = errors[0] if errors else {}
        field = ".".join(str(loc) for loc in first_error.get("loc", []))
        msg = first_error.get("msg", "参数验证失败")
        return JSONResponse(
            status_code=422,
            content=make_error_response(
                "validation_error",
                f"参数验证失败: {field} {msg}" if field else "参数验证失败",
                "请检查请求参数是否符合API文档要求",
            ),
        )

    app.include_router(health_router, tags=["health"])
    app.include_router(query_router, tags=["query", "tasks"])
    app.include_router(reports_router, tags=["reports"])
    app.include_router(admin_router, tags=["admin", "system"])
    app.include_router(sources_router, tags=["sources", "validation"])
    app.include_router(drugs_router, tags=["drugs", "search"])


__all__ = [
    "register_all_routes",
    "health_router",
    "query_router",
    "reports_router",
    "admin_router",
    "sources_router",
    "drugs_router",
]
