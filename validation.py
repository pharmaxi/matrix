"""
validation.py — PharmaIntel 输入验证与安全防护模块

功能：
  1. 药品名称验证
  2. 剂型验证
  3. 规格验证
  4. 通用输入清理函数
  5. SQL 注入检测
  6. XSS 防护
  7. CSRF 防护
  8. 文件上传验证

使用方法：
  from validation import (
      validate_drug_name,
      sanitize_input,
      detect_sql_injection,
      escape_html,
      generate_csrf_token,
      validate_csrf_token,
      validate_file_upload
  )
"""

import re
import html
import secrets
import hashlib
import time
import logging
import threading
from typing import Optional, Tuple, List, Dict, Any
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    is_valid: bool
    error_message: str
    sanitized_value: Optional[str] = None
    normalized_value: Optional[str] = None


@dataclass
class SecurityAlert:
    alert_type: str
    severity: str
    message: str
    input_value: str
    timestamp: float


security_alerts: List[SecurityAlert] = []
_alerts_lock = threading.Lock()


class SecurityConfig:
    MAX_DRUG_NAME_LENGTH = 100
    MAX_DOSAGE_FORM_LENGTH = 50
    MAX_SPECIFICATION_LENGTH = 30
    MAX_QUERY_LENGTH = 500
    MAX_REQUEST_SIZE = 10 * 1024 * 1024
    MAX_HEADER_SIZE = 8192
    MAX_FILE_SIZE = 50 * 1024 * 1024
    
    CSRF_TOKEN_LENGTH = 32
    CSRF_TOKEN_EXPIRY = 3600
    
    ALLOWED_FILE_EXTENSIONS = {
        '.pdf', '.doc', '.docx', '.xls', '.xlsx',
        '.txt', '.csv', '.json', '.xml'
    }
    
    BLOCKED_USER_AGENTS = [
        "nikto", "sqlmap", "nmap", "masscan", "zap", "burp",
        "dirbuster", "wfuzz", "gobuster", "nuclei"
    ]
    
    SQL_INJECTION_PATTERNS = [
        r"('\s*(or|and)\s+[\d'\"])",
        r"(union\s+(all\s+)?select)",
        r"(;\s*(drop|delete|truncate|update|insert|alter)\s)",
        r"(--\s*$|#\s*$)",
        r"(/\*.*\*/)",
        r"(exec\s*\(|execute\s*\()",
        r"(xp_cmdshell|sp_executesql)",
        r"(waitfor\s+delay|benchmark\s*\(|sleep\s*\()",
        r"(load_file\s*\(|into\s+outfile)",
        r"('\s*;\s*--)",
        r"(\|\|.*select)",
        r"(concat\s*\(|group_concat\s*\()",
        r"(information_schema|sysobjects|syscolumns)",
        r"(0x[0-9a-fA-F]{8,})",
        r"(char\s*\(|chr\s*\()",
        r"(having\s+[\d'\"])",
        r"(order\s+by\s+\d+--)",
    ]
    
    XSS_PATTERNS = [
        r"<\s*script[^>]*>",
        r"<\s*/\s*script\s*>",
        r"javascript\s*:",
        r"vbscript\s*:",
        r"on(load|error|click|mouse|focus|blur|change|submit|key|mouseover|mouseout|drag)\s*=",
        r"<\s*iframe[^>]*>",
        r"<\s*object[^>]*>",
        r"<\s*embed[^>]*>",
        r"<\s*svg[^>]*onload",
        r"<\s*svg\s*/\s*onload",
        r"<\s*img[^>]*onerror",
        r"<\s*body[^>]*onload",
        r"expression\s*\(",
        r"document\.(cookie|location|write|domain)",
        r"eval\s*\(",
        r"fromcharcode\s*\(",
        r"alert\s*\(",
        r"prompt\s*\(",
        r"confirm\s*\(",
        r"data\s*:\s*text/html",
        r"<\s*base[^>]*>",
        r"<\s*meta[^>]*http-equiv[^>]*refresh",
        r"<\s*form[^>]*>",
    ]
    
    PATH_TRAVERSAL_PATTERNS = [
        r"\.\./",
        r"\.\.\\",
        r"%2e%2e%2f",
        r"%2e%2e/",
        r"\.\.%2f",
        r"%2e%2e\\",
    ]


security_config = SecurityConfig()


INN_DRUG_NAME_PATTERN = re.compile(
    r'^[a-zA-Z0-9\u4e00-\u9fff\s\-_\.]+$',
    re.UNICODE
)

DOSAGE_FORM_PATTERN = re.compile(
    r'^[a-zA-Z0-9\u4e00-\u9fff\s\-_]+$',
    re.UNICODE
)

SPECIFICATION_PATTERN = re.compile(
    r'^(\d+(?:\.\d+)?)\s*([a-zA-Zµμ%\/]+)$',
    re.IGNORECASE
)


def validate_drug_name(drug_name: str, max_length: int = None) -> ValidationResult:
    if not drug_name:
        return ValidationResult(
            is_valid=False,
            error_message="药品名称不能为空"
        )
    
    max_len = max_length or security_config.MAX_DRUG_NAME_LENGTH
    sanitized = drug_name.strip()
    
    if len(sanitized) > max_len:
        return ValidationResult(
            is_valid=False,
            error_message=f"药品名称长度不能超过 {max_len} 个字符"
        )
    
    if len(sanitized) < 1:
        return ValidationResult(
            is_valid=False,
            error_message="药品名称不能为空"
        )
    
    sql_result = detect_sql_injection(sanitized)
    if sql_result:
        _log_security_alert("SQL_INJECTION", "HIGH", sql_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="药品名称包含非法字符"
        )
    
    xss_result = detect_xss(sanitized)
    if xss_result:
        _log_security_alert("XSS", "HIGH", xss_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="药品名称包含非法字符"
        )
    
    normalized = sanitized.lower()
    
    return ValidationResult(
        is_valid=True,
        error_message="",
        sanitized_value=sanitized,
        normalized_value=normalized
    )


def validate_dosage_form(dosage_form: str, max_length: int = None) -> ValidationResult:
    if not dosage_form:
        return ValidationResult(
            is_valid=False,
            error_message="剂型不能为空"
        )
    
    max_len = max_length or security_config.MAX_DOSAGE_FORM_LENGTH
    sanitized = dosage_form.strip()
    
    if len(sanitized) > max_len:
        return ValidationResult(
            is_valid=False,
            error_message=f"剂型长度不能超过 {max_len} 个字符"
        )
    
    sql_result = detect_sql_injection(sanitized)
    if sql_result:
        _log_security_alert("SQL_INJECTION", "HIGH", sql_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="剂型包含非法字符"
        )
    
    xss_result = detect_xss(sanitized)
    if xss_result:
        _log_security_alert("XSS", "HIGH", xss_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="剂型包含非法字符"
        )
    
    return ValidationResult(
        is_valid=True,
        error_message="",
        sanitized_value=sanitized,
        normalized_value=sanitized
    )


def validate_specification(spec: str, max_length: int = None) -> ValidationResult:
    if not spec:
        return ValidationResult(
            is_valid=True,
            error_message="",
            sanitized_value="",
            normalized_value=""
        )
    
    max_len = max_length or security_config.MAX_SPECIFICATION_LENGTH
    sanitized = spec.strip()
    
    if len(sanitized) > max_len:
        return ValidationResult(
            is_valid=False,
            error_message=f"规格长度不能超过 {max_len} 个字符"
        )
    
    sql_result = detect_sql_injection(sanitized)
    if sql_result:
        _log_security_alert("SQL_INJECTION", "HIGH", sql_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="规格包含非法字符"
        )
    
    xss_result = detect_xss(sanitized)
    if xss_result:
        _log_security_alert("XSS", "HIGH", xss_result, sanitized)
        return ValidationResult(
            is_valid=False,
            error_message="规格包含非法字符"
        )
    
    match = SPECIFICATION_PATTERN.match(sanitized)
    if not match:
        if re.match(r'^\d+(?:\.\d+)?$', sanitized):
            return ValidationResult(
                is_valid=False,
                error_message="规格缺少单位（如 mg、ml、% 等）"
            )
        return ValidationResult(
            is_valid=False,
            error_message="规格格式无效，应为数值+单位（如 30mg、10ml）"
        )
    
    value, unit = match.groups()
    unit = normalize_unit(unit)
    
    valid_units = {
        "mg", "g", "ml", "µg", "%", "mg/ml", "mg/g",
        "µg/ml", "µg/g", "IU", "U", "cm²", "mg/贴", "µg/吸", "mg/喷"
    }
    
    if unit not in valid_units:
        return ValidationResult(
            is_valid=False,
            error_message=f"未知单位：{unit}，请使用常用单位（mg、ml、g、%、µg 等）"
        )
    
    normalized = f"{value}{unit}"
    
    return ValidationResult(
        is_valid=True,
        error_message="",
        sanitized_value=sanitized,
        normalized_value=normalized
    )


def normalize_unit(unit: str) -> str:
    unit_aliases = {
        "ug": "µg",
        "mcg": "µg",
        "ug/ml": "µg/ml",
        "ug/g": "µg/g",
        "u": "U",
        "iu": "IU",
        "mg/ml": "mg/ml",
        "mg/g": "mg/g",
    }
    
    unit = unit.strip().lower()
    unit = unit.replace("μ", "µ")
    
    return unit_aliases.get(unit, unit)


def sanitize_input(
    text: str,
    max_length: int = 200,
    allow_html: bool = False,
    strict: bool = True
) -> str:
    if not text:
        return ""

    sanitized = text.strip()

    # 强制执行最大长度限制（防止超长输入攻击）
    MAX_ALLOWED_LENGTH = 500  # 绝对上限，即使调用者指定更大的值也不允许
    effective_max = min(max_length, MAX_ALLOWED_LENGTH) if max_length else MAX_ALLOWED_LENGTH

    if len(sanitized) > effective_max:
        logger.warning(f"输入长度 {len(sanitized)} 超过限制 {effective_max}，已截断")
        sanitized = sanitized[:effective_max]
    
    sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", sanitized)
    
    if not allow_html:
        sanitized = html.escape(sanitized, quote=True)
    
    if strict:
        for pattern in security_config.SQL_INJECTION_PATTERNS:
            sanitized = re.sub(pattern, "", sanitized, flags=re.IGNORECASE)
        
        for pattern in security_config.XSS_PATTERNS:
            sanitized = re.sub(pattern, "", sanitized, flags=re.IGNORECASE)
    
    return sanitized


def detect_sql_injection(input_str: str) -> Optional[str]:
    if not input_str:
        return None
    
    for pattern in security_config.SQL_INJECTION_PATTERNS:
        match = re.search(pattern, input_str, re.IGNORECASE)
        if match:
            return f"检测到 SQL 注入模式: {match.group()}"
    
    return None


def detect_xss(input_str: str) -> Optional[str]:
    if not input_str:
        return None
    
    for pattern in security_config.XSS_PATTERNS:
        match = re.search(pattern, input_str, re.IGNORECASE)
        if match:
            return f"检测到 XSS 攻击模式: {match.group()}"
    
    return None


def detect_path_traversal(input_str: str) -> Optional[str]:
    if not input_str:
        return None
    
    for pattern in security_config.PATH_TRAVERSAL_PATTERNS:
        match = re.search(pattern, input_str, re.IGNORECASE)
        if match:
            return f"检测到路径遍历攻击: {match.group()}"
    
    return None


def escape_html(text: str) -> str:
    if not text:
        return ""
    
    return html.escape(text, quote=True)


def escape_json(text: str) -> str:
    if not text:
        return ""
    
    return (
        text
        .replace('\\', '\\\\')
        .replace('"', '\\"')
        .replace('\n', '\\n')
        .replace('\r', '\\r')
        .replace('\t', '\\t')
        .replace('<', '\\u003c')
        .replace('>', '\\u003e')
        .replace('&', '\\u0026')
    )


def sanitize_for_json(data: Any) -> Any:
    if isinstance(data, str):
        return escape_json(data)
    elif isinstance(data, dict):
        return {k: sanitize_for_json(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [sanitize_for_json(item) for item in data]
    else:
        return data


def generate_csrf_token() -> str:
    token = secrets.token_hex(security_config.CSRF_TOKEN_LENGTH)
    return token


def hash_csrf_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


_csrf_tokens: Dict[str, float] = {}
_csrf_lock = threading.Lock()


def store_csrf_token(token: str, expiry: int = None) -> None:
    expiry = expiry or security_config.CSRF_TOKEN_EXPIRY
    token_hash = hash_csrf_token(token)
    with _csrf_lock:
        _csrf_tokens[token_hash] = time.time() + expiry


def validate_csrf_token(token: str) -> Tuple[bool, str]:
    if not token:
        return False, "CSRF Token 不能为空"

    token_hash = hash_csrf_token(token)

    with _csrf_lock:
        if token_hash not in _csrf_tokens:
            return False, "无效的 CSRF Token"

        expiry_time = _csrf_tokens[token_hash]

        if time.time() > expiry_time:
            del _csrf_tokens[token_hash]
            return False, "CSRF Token 已过期"

        del _csrf_tokens[token_hash]

    return True, ""


def cleanup_expired_csrf_tokens() -> int:
    current_time = time.time()
    with _csrf_lock:
        expired = [
            token_hash for token_hash, expiry in _csrf_tokens.items()
            if current_time > expiry
        ]

        for token_hash in expired:
            del _csrf_tokens[token_hash]

    return len(expired)


CSRF_EXEMPT_PATHS = {
    "/health",
    "/api/health",
    "/docs",
    "/redoc",
    "/openapi.json",
}


def is_csrf_exempt(path: str) -> bool:
    return path in CSRF_EXEMPT_PATHS or path.startswith("/static/")


def validate_file_upload(
    filename: str,
    file_size: int,
    content_type: str = None
) -> ValidationResult:
    if not filename:
        return ValidationResult(
            is_valid=False,
            error_message="文件名不能为空"
        )
    
    path_result = detect_path_traversal(filename)
    if path_result:
        _log_security_alert("PATH_TRAVERSAL", "HIGH", path_result, filename)
        return ValidationResult(
            is_valid=False,
            error_message="文件名包含非法字符"
        )
    
    ext = Path(filename).suffix.lower()
    if ext not in security_config.ALLOWED_FILE_EXTENSIONS:
        return ValidationResult(
            is_valid=False,
            error_message=f"不支持的文件类型: {ext}"
        )
    
    if file_size > security_config.MAX_FILE_SIZE:
        max_mb = security_config.MAX_FILE_SIZE / (1024 * 1024)
        return ValidationResult(
            is_valid=False,
            error_message=f"文件大小超过限制 ({max_mb}MB)"
        )
    
    sanitized_filename = Path(filename).name
    
    return ValidationResult(
        is_valid=True,
        error_message="",
        sanitized_value=sanitized_filename
    )


def validate_headers(headers: Dict[str, str]) -> Tuple[bool, str]:
    for key, value in headers.items():
        if len(str(value)) > security_config.MAX_HEADER_SIZE:
            return False, f"Header {key} 超过最大长度限制"
    
    user_agent = headers.get("user-agent", "").lower()
    for blocked in security_config.BLOCKED_USER_AGENTS:
        if blocked in user_agent:
            _log_security_alert(
                "BLOCKED_USER_AGENT",
                "MEDIUM",
                f"检测到恶意 User-Agent: {blocked}",
                user_agent
            )
            return False, f"被阻止的 User-Agent: {blocked}"
    
    return True, ""


def validate_request_size(content_length: int) -> Tuple[bool, str]:
    if content_length > security_config.MAX_REQUEST_SIZE:
        max_mb = security_config.MAX_REQUEST_SIZE / (1024 * 1024)
        return False, f"请求体大小超过限制 ({max_mb}MB)"
    
    return True, ""


def _log_security_alert(
    alert_type: str,
    severity: str,
    message: str,
    input_value: str
) -> None:
    alert = SecurityAlert(
        alert_type=alert_type,
        severity=severity,
        message=message,
        input_value=input_value[:200] if input_value else "",
        timestamp=time.time()
    )

    with _alerts_lock:
        security_alerts.append(alert)

        if len(security_alerts) > 1000:
            security_alerts.pop(0)

    log_message = f"[SECURITY ALERT] {alert_type} ({severity}): {message}"
    if severity == "HIGH":
        logger.error(log_message)
    elif severity == "MEDIUM":
        logger.warning(log_message)
    else:
        logger.info(log_message)


def get_security_alerts(
    alert_type: str = None,
    severity: str = None,
    limit: int = 100
) -> List[Dict[str, Any]]:
    with _alerts_lock:
        alerts = security_alerts.copy()

    if alert_type:
        alerts = [a for a in alerts if a.alert_type == alert_type]

    if severity:
        alerts = [a for a in alerts if a.severity == severity]

    alerts = alerts[-limit:]

    return [
        {
            "alert_type": a.alert_type,
            "severity": a.severity,
            "message": a.message,
            "input_value": a.input_value,
            "timestamp": a.timestamp,
        }
        for a in alerts
    ]


def clear_security_alerts() -> int:
    with _alerts_lock:
        count = len(security_alerts)
        security_alerts.clear()
    return count


class InputValidator:
    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
    
    def validate_drug_query(
        self,
        drug_name: str,
        dosage_form: str = None,
        specification: str = None
    ) -> Tuple[bool, Dict[str, str]]:
        self.errors = []
        self.warnings = []
        normalized = {}
        
        drug_result = validate_drug_name(drug_name)
        if not drug_result.is_valid:
            self.errors.append(drug_result.error_message)
        else:
            normalized["drug_name"] = drug_result.normalized_value
        
        if dosage_form:
            form_result = validate_dosage_form(dosage_form)
            if not form_result.is_valid:
                self.errors.append(form_result.error_message)
            else:
                normalized["dosage_form"] = form_result.normalized_value
        
        if specification:
            spec_result = validate_specification(specification)
            if not spec_result.is_valid:
                self.errors.append(spec_result.error_message)
            else:
                normalized["specification"] = spec_result.normalized_value
        
        return len(self.errors) == 0, normalized
    
    def get_errors(self) -> List[str]:
        return self.errors.copy()
    
    def get_warnings(self) -> List[str]:
        return self.warnings.copy()


if __name__ == "__main__":
    print("=" * 60)
    print("PharmaIntel 输入验证与安全防护模块测试")
    print("=" * 60)
    
    print("\n[药品名称验证]")
    result = validate_drug_name("metformin")
    print(f"  metformin: {'通过' if result.is_valid else '失败'} - {result.normalized_value}")
    
    result = validate_drug_name("硝苯地平")
    print(f"  硝苯地平: {'通过' if result.is_valid else '失败'} - {result.normalized_value}")
    
    result = validate_drug_name("'; DROP TABLE users; --")
    print(f"  SQL 注入: {'通过' if result.is_valid else '失败'} - {result.error_message}")
    
    result = validate_drug_name("<script>alert('xss')</script>")
    print(f"  XSS 攻击: {'通过' if result.is_valid else '失败'} - {result.error_message}")
    
    print("\n[规格验证]")
    result = validate_specification("30mg")
    print(f"  30mg: {'通过' if result.is_valid else '失败'} - {result.normalized_value}")
    
    result = validate_specification("10ml")
    print(f"  10ml: {'通过' if result.is_valid else '失败'} - {result.normalized_value}")
    
    result = validate_specification("100")
    print(f"  100 (无单位): {'通过' if result.is_valid else '失败'} - {result.error_message}")
    
    print("\n[SQL 注入检测]")
    test_inputs = [
        "' OR '1'='1",
        "admin'--",
        "1; DROP TABLE users",
        "UNION SELECT * FROM passwords",
        "normal_input",
    ]
    for inp in test_inputs:
        result = detect_sql_injection(inp)
        print(f"  '{inp}': {'检测到' if result else '安全'}")
    
    print("\n[XSS 检测]")
    test_inputs = [
        "<script>alert('xss')</script>",
        "<img onerror='alert(1)' src=x>",
        "javascript:alert(1)",
        "normal_text",
    ]
    for inp in test_inputs:
        result = detect_xss(inp)
        print(f"  '{inp[:30]}...': {'检测到' if result else '安全'}")
    
    print("\n[CSRF Token 测试]")
    token = generate_csrf_token()
    print(f"  生成 Token: {token[:20]}...")
    store_csrf_token(token)
    is_valid, msg = validate_csrf_token(token)
    print(f"  验证 Token: {'通过' if is_valid else '失败'} - {msg}")
    
    print("\n[文件上传验证]")
    result = validate_file_upload("test.pdf", 1024 * 1024)
    print(f"  test.pdf (1MB): {'通过' if result.is_valid else '失败'}")
    
    result = validate_file_upload("../../../etc/passwd", 1024)
    print(f"  路径遍历攻击: {'通过' if result.is_valid else '失败'} - {result.error_message}")
    
    result = validate_file_upload("test.exe", 1024)
    print(f"  test.exe: {'通过' if result.is_valid else '失败'} - {result.error_message}")
    
    print("\n[安全告警记录]")
    alerts = get_security_alerts()
    print(f"  总告警数: {len(alerts)}")
    for alert in alerts[:3]:
        print(f"  - [{alert['severity']}] {alert['alert_type']}: {alert['message'][:50]}...")
    
    print("\n" + "=" * 60)
    print("测试完成")
