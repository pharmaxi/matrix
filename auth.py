"""
auth.py — PharmaIntel 认证和授权系统

功能模块：
1. API Key 管理 - 验证和管理 API 密钥
2. JWT Token - 生成和验证 JSON Web Token
3. RBAC - 基于角色的访问控制
4. 审计日志 - 敏感操作记录
5. 会话管理 - 用户会话追踪

使用方法：
    from auth import (
        require_auth,
        require_permission,
        AuditLogger,
        get_current_user,
        create_api_key,
    )
"""

import os
import time
import uuid
import hashlib
import secrets
import json
import hmac
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Set, Callable, Any
from dataclasses import dataclass, field, asdict
from enum import Enum
from functools import wraps
from collections import defaultdict

logger = logging.getLogger(__name__)


class Permission(Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    ADMIN = "admin"
    QUERY = "query"
    EXPORT = "export"
    CONFIG = "config"
    AUDIT = "audit"


class Role(Enum):
    ADMIN = "admin"
    USER = "user"
    READONLY = "readonly"
    SERVICE = "service"


ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.ADMIN: {
        Permission.READ, Permission.WRITE, Permission.DELETE,
        Permission.ADMIN, Permission.QUERY, Permission.EXPORT,
        Permission.CONFIG, Permission.AUDIT
    },
    Role.USER: {
        Permission.READ, Permission.WRITE, Permission.QUERY, Permission.EXPORT
    },
    Role.READONLY: {
        Permission.READ, Permission.QUERY
    },
    Role.SERVICE: {
        Permission.READ, Permission.WRITE, Permission.QUERY, Permission.EXPORT
    },
}

SENSITIVE_OPERATIONS = {
    "query": False,
    "export": False,
    "delete": True,
    "config_change": True,
    "api_key_create": True,
    "api_key_delete": True,
    "user_create": True,
    "user_delete": True,
    "role_change": True,
    "cache_clear": True,
    "circuit_breaker_reset": True,
}


@dataclass
class User:
    user_id: str
    username: str
    email: Optional[str] = None
    role: Role = Role.USER
    is_active: bool = True
    created_at: float = field(default_factory=time.time)
    last_login: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def has_permission(self, permission: Permission) -> bool:
        if not self.is_active:
            return False
        role_permissions = ROLE_PERMISSIONS.get(self.role, set())
        return permission in role_permissions

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "role": self.role.value,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "last_login": self.last_login,
            "metadata": self.metadata,
        }


@dataclass
class APIKey:
    key_id: str
    key_hash: str
    user_id: str
    name: str
    role: Role = Role.SERVICE
    is_active: bool = True
    created_at: float = field(default_factory=time.time)
    expires_at: Optional[float] = None
    last_used: Optional[float] = None
    usage_count: int = 0
    rate_limit: int = 100
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.time() > self.expires_at

    def is_valid(self) -> bool:
        return self.is_active and not self.is_expired()

    def to_dict(self, include_hash: bool = False) -> Dict[str, Any]:
        result = {
            "key_id": self.key_id,
            "user_id": self.user_id,
            "name": self.name,
            "role": self.role.value,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "last_used": self.last_used,
            "usage_count": self.usage_count,
            "rate_limit": self.rate_limit,
        }
        if include_hash:
            result["key_hash"] = self.key_hash
        return result


@dataclass
class Session:
    session_id: str
    user_id: str
    created_at: float = field(default_factory=time.time)
    expires_at: float = field(default_factory=lambda: time.time() + 3600)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    last_activity: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def is_valid(self) -> bool:
        return not self.is_expired()

    def refresh(self, ttl: int = 3600) -> None:
        self.expires_at = time.time() + ttl
        self.last_activity = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "last_activity": self.last_activity,
        }


@dataclass
class AuditLogEntry:
    log_id: str
    timestamp: float
    user_id: str
    operation: str
    resource: str
    is_sensitive: bool
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    request_id: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
    status: str = "success"
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "log_id": self.log_id,
            "timestamp": self.timestamp,
            "user_id": self.user_id,
            "operation": self.operation,
            "resource": self.resource,
            "is_sensitive": self.is_sensitive,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "request_id": self.request_id,
            "details": self.details,
            "status": self.status,
            "error_message": self.error_message,
        }


class JWTManager:
    JWT_ALGORITHM = "HS256"

    def __init__(self, secret: str, expiration: int = 3600):
        self.secret = secret
        self.expiration = expiration
        self._token_blacklist: Set[str] = set()

    def _encode_base64(self, data: str) -> str:
        import base64
        return base64.urlsafe_b64encode(data.encode()).rstrip(b'=').decode()

    def _decode_base64(self, data: str) -> str:
        import base64
        padding = 4 - len(data) % 4
        if padding != 4:
            data += '=' * padding
        return base64.urlsafe_b64decode(data).decode()

    def _create_signature(self, header: str, payload: str) -> str:
        message = f"{header}.{payload}"
        signature = hmac.new(
            self.secret.encode(),
            message.encode(),
            hashlib.sha256
        ).digest()
        return self._encode_base64(signature.decode('latin-1'))

    def generate_token(self, user_id: str, role: Role, additional_claims: Dict = None) -> str:
        import hmac
        import base64

        header = self._encode_base64(json.dumps({
            "alg": self.JWT_ALGORITHM,
            "typ": "JWT"
        }))

        now = time.time()
        payload = {
            "sub": user_id,
            "role": role.value,
            "iat": now,
            "exp": now + self.expiration,
            "jti": str(uuid.uuid4()),
        }
        if additional_claims:
            payload.update(additional_claims)

        payload_encoded = self._encode_base64(json.dumps(payload))
        signature = self._create_signature(header, payload_encoded)

        return f"{header}.{payload_encoded}.{signature}"

    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        import hmac

        try:
            parts = token.split('.')
            if len(parts) != 3:
                return None

            header, payload, signature = parts

            expected_signature = self._create_signature(header, payload)
            if not hmac.compare_digest(signature, expected_signature):
                return None

            payload_data = json.loads(self._decode_base64(payload))

            if payload_data.get("jti") in self._token_blacklist:
                return None

            if time.time() > payload_data.get("exp", 0):
                return None

            return payload_data

        except Exception as e:
            logger.debug(f"JWT verification failed: {e}")
            return None

    def revoke_token(self, token: str) -> bool:
        try:
            payload = self.verify_token(token)
            if payload and "jti" in payload:
                self._token_blacklist.add(payload["jti"])
                return True
        except Exception:
            pass
        return False

    def cleanup_blacklist(self, max_age: int = 86400) -> int:
        return len(self._token_blacklist)


class APIKeyManager:
    def __init__(self):
        self._keys: Dict[str, APIKey] = {}
        self._key_lookup: Dict[str, str] = {}

    def _hash_key(self, key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()

    def create_key(
        self,
        user_id: str,
        name: str,
        role: Role = Role.SERVICE,
        expires_in: Optional[int] = None,
        rate_limit: int = 100,
        metadata: Dict = None
    ) -> tuple[str, APIKey]:
        key_id = str(uuid.uuid4())[:8]
        raw_key = f"pi_{secrets.token_urlsafe(32)}"
        key_hash = self._hash_key(raw_key)

        expires_at = None
        if expires_in:
            expires_at = time.time() + expires_in

        api_key = APIKey(
            key_id=key_id,
            key_hash=key_hash,
            user_id=user_id,
            name=name,
            role=role,
            expires_at=expires_at,
            rate_limit=rate_limit,
            metadata=metadata or {},
        )

        self._keys[key_id] = api_key
        self._key_lookup[key_hash] = key_id

        return raw_key, api_key

    def verify_key(self, raw_key: str) -> Optional[APIKey]:
        if not raw_key or not raw_key.startswith("pi_"):
            return None

        key_hash = self._hash_key(raw_key)
        key_id = self._key_lookup.get(key_hash)

        if not key_id:
            return None

        api_key = self._keys.get(key_id)
        if not api_key or not api_key.is_valid():
            return None

        api_key.last_used = time.time()
        api_key.usage_count += 1

        return api_key

    def revoke_key(self, key_id: str) -> bool:
        if key_id not in self._keys:
            return False

        api_key = self._keys[key_id]
        api_key.is_active = False

        if api_key.key_hash in self._key_lookup:
            del self._key_lookup[api_key.key_hash]

        return True

    def delete_key(self, key_id: str) -> bool:
        if key_id not in self._keys:
            return False

        api_key = self._keys[key_id]

        if api_key.key_hash in self._key_lookup:
            del self._key_lookup[api_key.key_hash]

        del self._keys[key_id]
        return True

    def get_key(self, key_id: str) -> Optional[APIKey]:
        return self._keys.get(key_id)

    def list_keys(self, user_id: Optional[str] = None) -> List[APIKey]:
        if user_id:
            return [k for k in self._keys.values() if k.user_id == user_id]
        return list(self._keys.values())

    def cleanup_expired(self) -> int:
        expired_keys = [
            key_id for key_id, api_key in self._keys.items()
            if api_key.is_expired()
        ]
        for key_id in expired_keys:
            self.delete_key(key_id)
        return len(expired_keys)


class SessionManager:
    def __init__(self, default_ttl: int = 3600):
        self._sessions: Dict[str, Session] = {}
        self._user_sessions: Dict[str, Set[str]] = defaultdict(set)
        self._default_ttl = default_ttl

    def create_session(
        self,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        ttl: Optional[int] = None
    ) -> Session:
        session_id = str(uuid.uuid4())
        now = time.time()
        ttl = ttl or self._default_ttl

        session = Session(
            session_id=session_id,
            user_id=user_id,
            created_at=now,
            expires_at=now + ttl,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        self._sessions[session_id] = session
        self._user_sessions[user_id].add(session_id)

        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        session = self._sessions.get(session_id)
        if session and session.is_valid():
            return session
        return None

    def refresh_session(self, session_id: str, ttl: Optional[int] = None) -> bool:
        session = self._sessions.get(session_id)
        if not session:
            return False

        session.refresh(ttl or self._default_ttl)
        return True

    def end_session(self, session_id: str) -> bool:
        session = self._sessions.get(session_id)
        if not session:
            return False

        if session_id in self._user_sessions.get(session.user_id, set()):
            self._user_sessions[session.user_id].discard(session_id)

        del self._sessions[session_id]
        return True

    def end_user_sessions(self, user_id: str) -> int:
        session_ids = list(self._user_sessions.get(user_id, set()))
        count = 0
        for session_id in session_ids:
            if self.end_session(session_id):
                count += 1
        return count

    def get_user_sessions(self, user_id: str) -> List[Session]:
        session_ids = self._user_sessions.get(user_id, set())
        return [
            self._sessions[sid]
            for sid in session_ids
            if sid in self._sessions and self._sessions[sid].is_valid()
        ]

    def cleanup_expired(self) -> int:
        expired = [
            sid for sid, session in self._sessions.items()
            if session.is_expired()
        ]
        for sid in expired:
            self.end_session(sid)
        return len(expired)


class AuditLogger:
    def __init__(self, max_entries: int = 10000):
        self._logs: List[AuditLogEntry] = []
        self._max_entries = max_entries
        self._log_index: Dict[str, int] = {}

    def log(
        self,
        user_id: str,
        operation: str,
        resource: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
        details: Dict[str, Any] = None,
        status: str = "success",
        error_message: Optional[str] = None
    ) -> AuditLogEntry:
        is_sensitive = SENSITIVE_OPERATIONS.get(operation, False)

        entry = AuditLogEntry(
            log_id=str(uuid.uuid4())[:12],
            timestamp=time.time(),
            user_id=user_id,
            operation=operation,
            resource=resource,
            is_sensitive=is_sensitive,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            details=details or {},
            status=status,
            error_message=error_message,
        )

        self._logs.append(entry)
        self._log_index[entry.log_id] = len(self._logs) - 1

        if len(self._logs) > self._max_entries:
            removed = self._logs.pop(0)
            if removed.log_id in self._log_index:
                del self._log_index[removed.log_id]
            for log_id in self._log_index:
                self._log_index[log_id] -= 1

        return entry

    def get_logs(
        self,
        user_id: Optional[str] = None,
        operation: Optional[str] = None,
        is_sensitive: Optional[bool] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        status: Optional[str] = None,
        limit: int = 100
    ) -> List[AuditLogEntry]:
        results = []

        for entry in reversed(self._logs):
            if user_id and entry.user_id != user_id:
                continue
            if operation and entry.operation != operation:
                continue
            if is_sensitive is not None and entry.is_sensitive != is_sensitive:
                continue
            if start_time and entry.timestamp < start_time:
                continue
            if end_time and entry.timestamp > end_time:
                continue
            if status and entry.status != status:
                continue

            results.append(entry)
            if len(results) >= limit:
                break

        return results

    def get_sensitive_operations(self, limit: int = 100) -> List[AuditLogEntry]:
        return self.get_logs(is_sensitive=True, limit=limit)

    def get_stats(self) -> Dict[str, Any]:
        total = len(self._logs)
        sensitive_count = sum(1 for log in self._logs if log.is_sensitive)
        success_count = sum(1 for log in self._logs if log.status == "success")
        error_count = sum(1 for log in self._logs if log.status == "error")

        operation_counts: Dict[str, int] = defaultdict(int)
        for log in self._logs:
            operation_counts[log.operation] += 1

        return {
            "total_entries": total,
            "sensitive_operations": sensitive_count,
            "success_count": success_count,
            "error_count": error_count,
            "operation_breakdown": dict(operation_counts),
        }

    def export_logs(self, format: str = "json") -> str:
        if format == "json":
            return json.dumps(
                [log.to_dict() for log in self._logs],
                indent=2,
                ensure_ascii=False
            )
        return ""


class UserManager:
    def __init__(self):
        self._users: Dict[str, User] = {}
        self._username_index: Dict[str, str] = {}

    def create_user(
        self,
        username: str,
        email: Optional[str] = None,
        role: Role = Role.USER,
        metadata: Dict = None
    ) -> User:
        if username in self._username_index:
            raise ValueError(f"用户名 '{username}' 已存在")

        user_id = str(uuid.uuid4())[:8]
        user = User(
            user_id=user_id,
            username=username,
            email=email,
            role=role,
            metadata=metadata or {},
        )

        self._users[user_id] = user
        self._username_index[username] = user_id

        return user

    def get_user(self, user_id: str) -> Optional[User]:
        return self._users.get(user_id)

    def get_user_by_username(self, username: str) -> Optional[User]:
        user_id = self._username_index.get(username)
        if user_id:
            return self._users.get(user_id)
        return None

    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        user = self._users.get(user_id)
        if not user:
            return None

        if "username" in kwargs:
            new_username = kwargs["username"]
            if new_username != user.username:
                if new_username in self._username_index:
                    raise ValueError(f"用户名 '{new_username}' 已存在")
                del self._username_index[user.username]
                self._username_index[new_username] = user_id
                user.username = new_username

        if "email" in kwargs:
            user.email = kwargs["email"]
        if "role" in kwargs:
            user.role = kwargs["role"]
        if "is_active" in kwargs:
            user.is_active = kwargs["is_active"]
        if "metadata" in kwargs:
            user.metadata.update(kwargs["metadata"])

        return user

    def delete_user(self, user_id: str) -> bool:
        user = self._users.get(user_id)
        if not user:
            return False

        if user.username in self._username_index:
            del self._username_index[user.username]

        del self._users[user_id]
        return True

    def list_users(self, is_active: Optional[bool] = None) -> List[User]:
        users = list(self._users.values())
        if is_active is not None:
            users = [u for u in users if u.is_active == is_active]
        return users


class AuthManager:
    _instance: Optional['AuthManager'] = None

    def __init__(
        self,
        jwt_secret: str,
        jwt_expiration: int = 3600,
        session_ttl: int = 3600,
        auth_enabled: bool = True
    ):
        self.auth_enabled = auth_enabled
        self.jwt_manager = JWTManager(jwt_secret, jwt_expiration)
        self.api_key_manager = APIKeyManager()
        self.session_manager = SessionManager(session_ttl)
        self.audit_logger = AuditLogger()
        self.user_manager = UserManager()

    @classmethod
    def get_instance(cls) -> Optional['AuthManager']:
        return cls._instance

    @classmethod
    def initialize(
        cls,
        jwt_secret: str,
        jwt_expiration: int = 3600,
        session_ttl: int = 3600,
        auth_enabled: bool = True
    ) -> 'AuthManager':
        cls._instance = cls(
            jwt_secret=jwt_secret,
            jwt_expiration=jwt_expiration,
            session_ttl=session_ttl,
            auth_enabled=auth_enabled
        )
        return cls._instance

    def authenticate_api_key(self, api_key: str) -> Optional[APIKey]:
        if not self.auth_enabled:
            return None
        return self.api_key_manager.verify_key(api_key)

    def authenticate_jwt(self, token: str) -> Optional[Dict[str, Any]]:
        if not self.auth_enabled:
            return None
        return self.jwt_manager.verify_token(token)

    def create_session(
        self,
        user_id: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Session:
        return self.session_manager.create_session(
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent
        )

    def get_session(self, session_id: str) -> Optional[Session]:
        return self.session_manager.get_session(session_id)

    def end_session(self, session_id: str) -> bool:
        return self.session_manager.end_session(session_id)

    def log_audit(
        self,
        user_id: str,
        operation: str,
        resource: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        request_id: Optional[str] = None,
        details: Dict = None,
        status: str = "success",
        error_message: Optional[str] = None
    ) -> AuditLogEntry:
        return self.audit_logger.log(
            user_id=user_id,
            operation=operation,
            resource=resource,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            details=details,
            status=status,
            error_message=error_message
        )

    def check_permission(self, role: Role, permission: Permission) -> bool:
        role_permissions = ROLE_PERMISSIONS.get(role, set())
        return permission in role_permissions

    def create_api_key(
        self,
        user_id: str,
        name: str,
        role: Role = Role.SERVICE,
        expires_in: Optional[int] = None,
        rate_limit: int = 100
    ) -> tuple[str, APIKey]:
        return self.api_key_manager.create_key(
            user_id=user_id,
            name=name,
            role=role,
            expires_in=expires_in,
            rate_limit=rate_limit
        )

    def revoke_api_key(self, key_id: str) -> bool:
        return self.api_key_manager.revoke_key(key_id)

    def generate_jwt(self, user_id: str, role: Role) -> str:
        return self.jwt_manager.generate_token(user_id, role)

    def revoke_jwt(self, token: str) -> bool:
        return self.jwt_manager.revoke_token(token)


_auth_manager: Optional[AuthManager] = None


def init_auth(
    jwt_secret: str,
    jwt_expiration: int = 3600,
    session_ttl: int = 3600,
    auth_enabled: bool = True
) -> AuthManager:
    global _auth_manager
    _auth_manager = AuthManager.initialize(
        jwt_secret=jwt_secret,
        jwt_expiration=jwt_expiration,
        session_ttl=session_ttl,
        auth_enabled=auth_enabled
    )
    return _auth_manager


def get_auth_manager() -> Optional[AuthManager]:
    global _auth_manager
    return _auth_manager


class AuthContext:
    def __init__(
        self,
        user_id: str,
        role: Role,
        auth_type: str,
        api_key: Optional[APIKey] = None,
        session: Optional[Session] = None
    ):
        self.user_id = user_id
        self.role = role
        self.auth_type = auth_type
        self.api_key = api_key
        self.session = session

    def has_permission(self, permission: Permission) -> bool:
        role_permissions = ROLE_PERMISSIONS.get(self.role, set())
        return permission in role_permissions

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "role": self.role.value,
            "auth_type": self.auth_type,
        }


def extract_auth_from_request(request) -> Optional[AuthContext]:
    auth_manager = get_auth_manager()
    if not auth_manager or not auth_manager.auth_enabled:
        return AuthContext(
            user_id="anonymous",
            role=Role.READONLY,
            auth_type="none"
        )

    api_key_header = getattr(request, '_api_key_header', 'X-API-Key')

    api_key = None
    if hasattr(request, 'headers'):
        api_key = request.headers.get(api_key_header)
    if not api_key and hasattr(request, 'get'):
        api_key = request.get(api_key_header)

    if api_key:
        key_obj = auth_manager.authenticate_api_key(api_key)
        if key_obj:
            return AuthContext(
                user_id=key_obj.user_id,
                role=key_obj.role,
                auth_type="api_key",
                api_key=key_obj
            )

    auth_header = None
    if hasattr(request, 'headers'):
        auth_header = request.headers.get('Authorization', '')
    if not auth_header and hasattr(request, 'get'):
        auth_header = request.get('Authorization', '')

    if auth_header and auth_header.startswith('Bearer '):
        token = auth_header[7:]
        payload = auth_manager.authenticate_jwt(token)
        if payload:
            return AuthContext(
                user_id=payload.get('sub', ''),
                role=Role(payload.get('role', 'user')),
                auth_type="jwt"
            )

    return None


def require_auth(
    permissions: Optional[List[Permission]] = None,
    allow_api_key: bool = True,
    allow_jwt: bool = True
):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            auth_manager = get_auth_manager()
            if not auth_manager or not auth_manager.auth_enabled:
                return await func(*args, **kwargs)

            request = None
            for arg in args:
                if hasattr(arg, 'headers'):
                    request = arg
                    break

            if not request:
                for key, value in kwargs.items():
                    if hasattr(value, 'headers'):
                        request = value
                        break

            if not request:
                raise PermissionError("无法获取请求上下文")

            auth_context = extract_auth_from_request(request)

            if not auth_context:
                raise PermissionError("未提供有效的认证凭据")

            if auth_context.auth_type == "api_key" and not allow_api_key:
                raise PermissionError("此接口不支持 API Key 认证")

            if auth_context.auth_type == "jwt" and not allow_jwt:
                raise PermissionError("此接口不支持 JWT 认证")

            if permissions:
                for perm in permissions:
                    if not auth_context.has_permission(perm):
                        raise PermissionError(f"缺少必要权限: {perm.value}")

            kwargs['_auth_context'] = auth_context

            return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            auth_manager = get_auth_manager()
            if not auth_manager or not auth_manager.auth_enabled:
                return func(*args, **kwargs)

            request = None
            for arg in args:
                if hasattr(arg, 'headers'):
                    request = arg
                    break

            if not request:
                for key, value in kwargs.items():
                    if hasattr(value, 'headers'):
                        request = value
                        break

            if not request:
                raise PermissionError("无法获取请求上下文")

            auth_context = extract_auth_from_request(request)

            if not auth_context:
                raise PermissionError("未提供有效的认证凭据")

            if auth_context.auth_type == "api_key" and not allow_api_key:
                raise PermissionError("此接口不支持 API Key 认证")

            if auth_context.auth_type == "jwt" and not allow_jwt:
                raise PermissionError("此接口不支持 JWT 认证")

            if permissions:
                for perm in permissions:
                    if not auth_context.has_permission(perm):
                        raise PermissionError(f"缺少必要权限: {perm.value}")

            kwargs['_auth_context'] = auth_context

            return func(*args, **kwargs)

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def require_permission(permission: Permission):
    return require_auth(permissions=[permission])


def audit_operation(operation: str, resource: str = None):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            auth_manager = get_auth_manager()
            auth_context = kwargs.get('_auth_context')
            request = None

            for arg in args:
                if hasattr(arg, 'headers'):
                    request = arg
                    break

            user_id = auth_context.user_id if auth_context else "anonymous"
            ip_address = None
            user_agent = None
            request_id = None

            if request:
                ip_address = getattr(request.client, 'host', None) if hasattr(request, 'client') else None
                user_agent = request.headers.get('user-agent') if hasattr(request, 'headers') else None
                request_id = request.headers.get('x-request-id') if hasattr(request, 'headers') else None

            resource_name = resource or func.__name__
            status = "success"
            error_message = None

            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                status = "error"
                error_message = str(e)
                raise
            finally:
                if auth_manager:
                    auth_manager.log_audit(
                        user_id=user_id,
                        operation=operation,
                        resource=resource_name,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        request_id=request_id,
                        status=status,
                        error_message=error_message
                    )

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            auth_manager = get_auth_manager()
            auth_context = kwargs.get('_auth_context')
            request = None

            for arg in args:
                if hasattr(arg, 'headers'):
                    request = arg
                    break

            user_id = auth_context.user_id if auth_context else "anonymous"
            ip_address = None
            user_agent = None
            request_id = None

            if request:
                ip_address = getattr(request.client, 'host', None) if hasattr(request, 'client') else None
                user_agent = request.headers.get('user-agent') if hasattr(request, 'headers') else None
                request_id = request.headers.get('x-request-id') if hasattr(request, 'headers') else None

            resource_name = resource or func.__name__
            status = "success"
            error_message = None

            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                status = "error"
                error_message = str(e)
                raise
            finally:
                if auth_manager:
                    auth_manager.log_audit(
                        user_id=user_id,
                        operation=operation,
                        resource=resource_name,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        request_id=request_id,
                        status=status,
                        error_message=error_message
                    )

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def create_api_key(
    user_id: str,
    name: str,
    role: Role = Role.SERVICE,
    expires_in: Optional[int] = None,
    rate_limit: int = 100
) -> tuple[str, APIKey]:
    auth_manager = get_auth_manager()
    if not auth_manager:
        raise RuntimeError("认证系统未初始化")
    return auth_manager.create_api_key(
        user_id=user_id,
        name=name,
        role=role,
        expires_in=expires_in,
        rate_limit=rate_limit
    )


def get_current_user(request) -> Optional[AuthContext]:
    return extract_auth_from_request(request)


def get_audit_logs(**kwargs) -> List[AuditLogEntry]:
    auth_manager = get_auth_manager()
    if not auth_manager:
        return []
    return auth_manager.audit_logger.get_logs(**kwargs)


def get_sensitive_audit_logs(limit: int = 100) -> List[AuditLogEntry]:
    auth_manager = get_auth_manager()
    if not auth_manager:
        return []
    return auth_manager.audit_logger.get_sensitive_operations(limit=limit)
