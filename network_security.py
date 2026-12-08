"""
PharmaIntel 网络安全模块
提供 CORS 配置、安全响应头、HTTPS 重定向和请求速率限制

特性：
- CORS 配置管理（支持环境变量配置）
- 安全响应头配置（HSTS、CSP、X-Frame-Options 等）
- HTTPS 重定向中间件
- 请求速率限制配置
- 敏感数据传输加密配置
"""

import os
import re
import logging
from typing import List, Optional, Dict, Set, Callable, Any
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps

logger = logging.getLogger(__name__)


class Environment(Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


@dataclass
class CORSConfig:
    """CORS 配置"""
    
    allowed_origins: List[str] = field(default_factory=lambda: ["*"])
    allowed_methods: List[str] = field(default_factory=lambda: ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"])
    allowed_headers: List[str] = field(default_factory=lambda: ["*"])
    allow_credentials: bool = True
    max_age: int = 600
    expose_headers: List[str] = field(default_factory=lambda: ["X-Request-ID", "X-Response-Time"])
    
    @classmethod
    def from_env(cls, environment: str = "development") -> "CORSConfig":
        """从环境变量创建 CORS 配置"""
        origins_str = os.getenv("CORS_ALLOWED_ORIGINS", "")
        
        if origins_str:
            allowed_origins = [origin.strip() for origin in origins_str.split(",") if origin.strip()]
        else:
            if environment == "production":
                allowed_origins = []
                logger.warning("生产环境未配置 CORS_ALLOWED_ORIGINS，请设置允许的域名")
            else:
                allowed_origins = ["*"]
        
        methods_str = os.getenv("CORS_ALLOWED_METHODS", "")
        if methods_str:
            allowed_methods = [m.strip().upper() for m in methods_str.split(",") if m.strip()]
        
        headers_str = os.getenv("CORS_ALLOWED_HEADERS", "")
        if headers_str:
            allowed_headers = [h.strip() for h in headers_str.split(",") if h.strip()]
        
        return cls(
            allowed_origins=allowed_origins,
            allowed_methods=allowed_methods if methods_str else ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
            allowed_headers=allowed_headers if headers_str else ["*"],
            allow_credentials=os.getenv("CORS_ALLOW_CREDENTIALS", "true").lower() == "true",
            max_age=int(os.getenv("CORS_MAX_AGE", "600")),
        )
    
    def is_origin_allowed(self, origin: str) -> bool:
        """检查域名是否被允许"""
        if "*" in self.allowed_origins:
            return True
        return origin in self.allowed_origins
    
    def to_fastapi_middleware_args(self) -> Dict[str, Any]:
        """转换为 FastAPI CORSMiddleware 参数"""
        return {
            "allow_origins": self.allowed_origins,
            "allow_credentials": self.allow_credentials,
            "allow_methods": self.allowed_methods,
            "allow_headers": self.allowed_headers,
            "max_age": self.max_age,
            "expose_headers": self.expose_headers,
        }


@dataclass
class CSPDirective:
    """CSP 指令"""
    name: str
    values: List[str]
    
    def to_string(self) -> str:
        """转换为 CSP 字符串"""
        if not self.values:
            return f"{self.name}"
        return f"{self.name} {' '.join(self.values)}"


@dataclass
class ContentSecurityPolicy:
    """内容安全策略配置"""
    
    default_src: List[str] = field(default_factory=lambda: ["'self'"])
    script_src: List[str] = field(default_factory=lambda: ["'self'", "'unsafe-inline'"])
    style_src: List[str] = field(default_factory=lambda: ["'self'", "'unsafe-inline'"])
    img_src: List[str] = field(default_factory=lambda: ["'self'", "data:", "https:"])
    font_src: List[str] = field(default_factory=lambda: ["'self'", "data:"])
    connect_src: List[str] = field(default_factory=lambda: ["'self'"])
    frame_src: List[str] = field(default_factory=lambda: ["'none'"])
    object_src: List[str] = field(default_factory=lambda: ["'none'"])
    base_uri: List[str] = field(default_factory=lambda: ["'self'"])
    form_action: List[str] = field(default_factory=lambda: ["'self'"])
    frame_ancestors: List[str] = field(default_factory=lambda: ["'none'"])
    upgrade_insecure_requests: bool = True
    
    report_only: bool = False
    report_uri: Optional[str] = None
    
    @classmethod
    def from_env(cls, environment: str = "development") -> "ContentSecurityPolicy":
        """从环境变量创建 CSP 配置"""
        csp_string = os.getenv("CSP_POLICY", "")
        
        if csp_string:
            return cls.parse(csp_string)
        
        if environment == "production":
            return cls(
                default_src=["'self'"],
                script_src=["'self'"],
                style_src=["'self'"],
                img_src=["'self'", "data:"],
                font_src=["'self'", "data:"],
                connect_src=["'self'"],
                frame_src=["'none'"],
                object_src=["'none'"],
                upgrade_insecure_requests=True,
            )
        
        return cls(
            script_src=["'self'", "'unsafe-inline'", "'unsafe-eval'"],
            style_src=["'self'", "'unsafe-inline'"],
        )
    
    @classmethod
    def parse(cls, csp_string: str) -> "ContentSecurityPolicy":
        """解析 CSP 字符串"""
        directives = {}
        
        for part in csp_string.split(";"):
            part = part.strip()
            if not part:
                continue
            
            tokens = part.split()
            if not tokens:
                continue
            
            directive_name = tokens[0].lower().replace("-", "_")
            values = tokens[1:] if len(tokens) > 1 else []
            
            directives[directive_name] = values
        
        return cls(**directives)
    
    def to_string(self) -> str:
        """转换为 CSP 字符串"""
        directive_map = {
            "default_src": "default-src",
            "script_src": "script-src",
            "style_src": "style-src",
            "img_src": "img-src",
            "font_src": "font-src",
            "connect_src": "connect-src",
            "frame_src": "frame-src",
            "object_src": "object-src",
            "base_uri": "base-uri",
            "form_action": "form-action",
            "frame_ancestors": "frame-ancestors",
        }
        
        parts = []
        
        for attr, directive_name in directive_map.items():
            values = getattr(self, attr, None)
            if values is not None:
                if values:
                    parts.append(f"{directive_name} {' '.join(values)}")
                else:
                    parts.append(directive_name)
        
        if self.upgrade_insecure_requests:
            parts.append("upgrade-insecure-requests")
        
        if self.report_uri:
            parts.append(f"report-uri {self.report_uri}")
        
        return "; ".join(parts)
    
    def get_header_name(self) -> str:
        """获取 CSP 头名称"""
        return "Content-Security-Policy-Report-Only" if self.report_only else "Content-Security-Policy"


@dataclass
class SecurityHeaders:
    """安全响应头配置"""
    
    hsts_max_age: int = 31536000
    hsts_include_subdomains: bool = True
    hsts_preload: bool = False
    
    x_frame_options: str = "DENY"
    x_content_type_options: str = "nosniff"
    x_xss_protection: str = "1; mode=block"
    
    referrer_policy: str = "strict-origin-when-cross-origin"
    
    permissions_policy: Dict[str, List[str]] = field(default_factory=lambda: {
        "geolocation": [],
        "microphone": [],
        "camera": [],
        "payment": [],
        "usb": [],
    })
    
    @classmethod
    def from_env(cls) -> "SecurityHeaders":
        """从环境变量创建安全头配置"""
        return cls(
            hsts_max_age=int(os.getenv("HSTS_MAX_AGE", "31536000")),
            hsts_include_subdomains=os.getenv("HSTS_INCLUDE_SUBDOMAINS", "true").lower() == "true",
            hsts_preload=os.getenv("HSTS_PRELOAD", "false").lower() == "true",
            x_frame_options=os.getenv("X_FRAME_OPTIONS", "DENY"),
            referrer_policy=os.getenv("REFERRER_POLICY", "strict-origin-when-cross-origin"),
        )
    
    def get_hsts_header(self) -> str:
        """获取 HSTS 头值"""
        value = f"max-age={self.hsts_max_age}"
        if self.hsts_include_subdomains:
            value += "; includeSubDomains"
        if self.hsts_preload:
            value += "; preload"
        return value
    
    def get_permissions_policy_header(self) -> str:
        """获取 Permissions-Policy 头值"""
        parts = []
        for directive, allowlist in self.permissions_policy.items():
            if not allowlist:
                parts.append(f"{directive}=()")
            else:
                allowlist_str = ", ".join(f'"{a}"' for a in allowlist)
                parts.append(f"{directive}=({allowlist_str})")
        return ", ".join(parts)
    
    def to_headers(self, https: bool = True) -> Dict[str, str]:
        """转换为响应头字典"""
        headers = {
            "X-Frame-Options": self.x_frame_options,
            "X-Content-Type-Options": self.x_content_type_options,
            "X-XSS-Protection": self.x_xss_protection,
            "Referrer-Policy": self.referrer_policy,
            "Permissions-Policy": self.get_permissions_policy_header(),
        }
        
        if https:
            headers["Strict-Transport-Security"] = self.get_hsts_header()
        
        return headers


@dataclass
class HTTPSConfig:
    """HTTPS 配置"""
    
    enabled: bool = True
    force_https: bool = False
    redirect_code: int = 301
    hsts_max_age: int = 31536000
    
    ssl_protocols: List[str] = field(default_factory=lambda: ["TLSv1.2", "TLSv1.3"])
    ssl_ciphers: List[str] = field(default_factory=lambda: [
        "ECDHE-ECDSA-AES128-GCM-SHA256",
        "ECDHE-RSA-AES128-GCM-SHA256",
        "ECDHE-ECDSA-AES256-GCM-SHA384",
        "ECDHE-RSA-AES256-GCM-SHA384",
    ])
    ssl_prefer_server_ciphers: bool = False
    
    @classmethod
    def from_env(cls, environment: str = "development") -> "HTTPSConfig":
        """从环境变量创建 HTTPS 配置"""
        force_https = os.getenv("FORCE_HTTPS", "false").lower() == "true"
        
        if environment == "production":
            force_https = os.getenv("FORCE_HTTPS", "true").lower() == "true"
        
        return cls(
            enabled=True,
            force_https=force_https,
            redirect_code=int(os.getenv("HTTPS_REDIRECT_CODE", "301")),
            hsts_max_age=int(os.getenv("HSTS_MAX_AGE", "31536000")),
        )
    
    def get_nginx_ssl_config(self) -> str:
        """获取 Nginx SSL 配置"""
        lines = [
            f"ssl_protocols {' '.join(self.ssl_protocols)};",
            f"ssl_ciphers {':'.join(self.ssl_ciphers)};",
            f"ssl_prefer_server_ciphers {'on' if self.ssl_prefer_server_ciphers else 'off'};",
            "ssl_session_cache shared:SSL:10m;",
            "ssl_session_timeout 1d;",
            "ssl_session_tickets off;",
        ]
        return "\n    ".join(lines)


@dataclass
class RateLimitConfig:
    """请求速率限制配置"""
    
    enabled: bool = True
    requests_per_second: int = 10
    requests_per_minute: int = 60
    requests_per_hour: int = 1000
    burst_size: int = 20
    
    api_rate_limit: int = 10
    api_burst: int = 20
    
    general_rate_limit: int = 30
    general_burst: int = 50
    
    connection_limit: int = 10
    
    whitelist: List[str] = field(default_factory=list)
    blacklist: List[str] = field(default_factory=list)
    
    @classmethod
    def from_env(cls) -> "RateLimitConfig":
        """从环境变量创建速率限制配置"""
        whitelist_str = os.getenv("RATE_LIMIT_WHITELIST", "")
        blacklist_str = os.getenv("RATE_LIMIT_BLACKLIST", "")
        
        return cls(
            enabled=os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true",
            requests_per_second=int(os.getenv("RATE_LIMIT_REQUESTS_PER_SECOND", "10")),
            requests_per_minute=int(os.getenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "60")),
            requests_per_hour=int(os.getenv("RATE_LIMIT_REQUESTS_PER_HOUR", "1000")),
            burst_size=int(os.getenv("RATE_LIMIT_BURST_SIZE", "20")),
            api_rate_limit=int(os.getenv("API_RATE_LIMIT", "10")),
            api_burst=int(os.getenv("API_BURST", "20")),
            general_rate_limit=int(os.getenv("GENERAL_RATE_LIMIT", "30")),
            general_burst=int(os.getenv("GENERAL_BURST", "50")),
            connection_limit=int(os.getenv("CONNECTION_LIMIT", "10")),
            whitelist=[ip.strip() for ip in whitelist_str.split(",") if ip.strip()],
            blacklist=[ip.strip() for ip in blacklist_str.split(",") if ip.strip()],
        )
    
    def get_nginx_limit_config(self) -> str:
        """获取 Nginx 速率限制配置"""
        lines = [
            f"limit_req_zone $binary_remote_addr zone=api_limit:10m rate={self.api_rate_limit}r/s;",
            f"limit_req_zone $binary_remote_addr zone=general_limit:10m rate={self.general_rate_limit}r/s;",
            f"limit_conn_zone $binary_remote_addr zone=conn_limit:10m;",
        ]
        return "\n    ".join(lines)


class NetworkSecurityManager:
    """网络安全管理器"""
    
    def __init__(
        self,
        environment: str = "development",
        cors_config: Optional[CORSConfig] = None,
        csp_config: Optional[ContentSecurityPolicy] = None,
        security_headers: Optional[SecurityHeaders] = None,
        https_config: Optional[HTTPSConfig] = None,
        rate_limit_config: Optional[RateLimitConfig] = None,
    ):
        self.environment = environment
        self.cors_config = cors_config or CORSConfig.from_env(environment)
        self.csp_config = csp_config or ContentSecurityPolicy.from_env(environment)
        self.security_headers = security_headers or SecurityHeaders.from_env()
        self.https_config = https_config or HTTPSConfig.from_env(environment)
        self.rate_limit_config = rate_limit_config or RateLimitConfig.from_env()
    
    @classmethod
    def from_env(cls) -> "NetworkSecurityManager":
        """从环境变量创建网络安全管理器"""
        environment = os.getenv("ENVIRONMENT", "development")
        return cls(environment=environment)
    
    def get_all_security_headers(self, https: bool = True) -> Dict[str, str]:
        """获取所有安全响应头"""
        headers = self.security_headers.to_headers(https)
        headers[self.csp_config.get_header_name()] = self.csp_config.to_string()
        return headers
    
    def get_fastapi_cors_args(self) -> Dict[str, Any]:
        """获取 FastAPI CORS 中间件参数"""
        return self.cors_config.to_fastapi_middleware_args()
    
    def is_production(self) -> bool:
        """是否为生产环境"""
        return self.environment == "production"
    
    def should_force_https(self) -> bool:
        """是否强制 HTTPS"""
        return self.https_config.force_https and self.is_production()


def create_https_redirect_middleware(app, https_config: HTTPSConfig):
    """创建 HTTPS 重定向中间件"""
    from starlette.requests import Request
    from starlette.responses import RedirectResponse
    
    @app.middleware("http")
    async def https_redirect_middleware(request: Request, call_next):
        if https_config.force_https and request.url.scheme == "http":
            https_url = request.url.replace(scheme="https")
            return RedirectResponse(
                url=str(https_url),
                status_code=https_config.redirect_code
            )
        return await call_next(request)
    
    return https_redirect_middleware


def create_security_headers_middleware(app, security_headers: SecurityHeaders, csp_config: ContentSecurityPolicy):
    """创建安全响应头中间件"""
    @app.middleware("http")
    async def security_headers_middleware(request, call_next):
        response = await call_next(request)
        
        https = request.url.scheme == "https"
        
        for header_name, header_value in security_headers.to_headers(https).items():
            response.headers[header_name] = header_value
        
        response.headers[csp_config.get_header_name()] = csp_config.to_string()
        
        return response
    
    return security_headers_middleware


def generate_nginx_security_config(
    security_headers: SecurityHeaders,
    csp_config: ContentSecurityPolicy,
    https_config: HTTPSConfig,
    rate_limit_config: RateLimitConfig,
) -> str:
    """生成 Nginx 安全配置片段"""
    config_parts = []
    
    config_parts.append("# Rate Limiting")
    config_parts.append(rate_limit_config.get_nginx_limit_config())
    
    config_parts.append("\n# Security Headers")
    config_parts.append(f'add_header X-Frame-Options "{security_headers.x_frame_options}" always;')
    config_parts.append(f'add_header X-Content-Type-Options "{security_headers.x_content_type_options}" always;')
    config_parts.append(f'add_header X-XSS-Protection "{security_headers.x_xss_protection}" always;')
    config_parts.append(f'add_header Referrer-Policy "{security_headers.referrer_policy}" always;')
    config_parts.append(f'add_header Permissions-Policy "{security_headers.get_permissions_policy_header()}" always;')
    config_parts.append(f'add_header {csp_config.get_header_name()} "{csp_config.to_string()}" always;')
    
    config_parts.append("\n# HTTPS Configuration")
    config_parts.append(https_config.get_nginx_ssl_config())
    config_parts.append(f'add_header Strict-Transport-Security "{security_headers.get_hsts_header()}" always;')
    
    return "\n    ".join(config_parts)


network_security_manager = None


def init_network_security(environment: str = None) -> NetworkSecurityManager:
    """初始化网络安全管理器"""
    global network_security_manager
    
    if environment is None:
        environment = os.getenv("ENVIRONMENT", "development")
    
    network_security_manager = NetworkSecurityManager.from_env()
    
    logger.info(f"网络安全管理器已初始化: environment={environment}")
    
    return network_security_manager


def get_network_security_manager() -> Optional[NetworkSecurityManager]:
    """获取网络安全管理器实例"""
    return network_security_manager


if __name__ == "__main__":
    manager = init_network_security("production")
    
    print("=== CORS 配置 ===")
    print(f"允许的域名: {manager.cors_config.allowed_origins}")
    print(f"允许的方法: {manager.cors_config.allowed_methods}")
    
    print("\n=== CSP 配置 ===")
    print(manager.csp_config.to_string())
    
    print("\n=== 安全响应头 ===")
    for name, value in manager.get_all_security_headers().items():
        print(f"{name}: {value}")
    
    print("\n=== HTTPS 配置 ===")
    print(f"强制 HTTPS: {manager.should_force_https()}")
    print(f"HSTS Max Age: {manager.https_config.hsts_max_age}")
    
    print("\n=== Nginx 安全配置 ===")
    print(generate_nginx_security_config(
        manager.security_headers,
        manager.csp_config,
        manager.https_config,
        manager.rate_limit_config,
    ))
