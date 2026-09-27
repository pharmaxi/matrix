"""
Unit tests for validation.py

Test coverage:
- ValidationResult dataclass
- SecurityAlert dataclass
- SecurityConfig class
- validate_drug_name
- validate_dosage_form
- validate_specification
- normalize_unit
- sanitize_input
- detect_sql_injection
- detect_xss
- detect_path_traversal
- escape_html
- escape_json
- sanitize_for_json
- CSRF token functions
- validate_file_upload
- validate_headers
- validate_request_size
- InputValidator class
"""

import pytest
import time
from unittest.mock import MagicMock, patch

from validation import (
    ValidationResult,
    SecurityAlert,
    SecurityConfig,
    security_config,
    validate_drug_name,
    validate_dosage_form,
    validate_specification,
    normalize_unit,
    sanitize_input,
    detect_sql_injection,
    detect_xss,
    detect_path_traversal,
    escape_html,
    escape_json,
    sanitize_for_json,
    generate_csrf_token,
    hash_csrf_token,
    store_csrf_token,
    validate_csrf_token,
    cleanup_expired_csrf_tokens,
    is_csrf_exempt,
    validate_file_upload,
    validate_headers,
    validate_request_size,
    InputValidator,
    get_security_alerts,
    clear_security_alerts,
    _log_security_alert,
)


class TestValidationResult:
    def test_default_values(self):
        result = ValidationResult(is_valid=True, error_message="")
        assert result.is_valid is True
        assert result.error_message == ""
        assert result.sanitized_value is None
        assert result.normalized_value is None

    def test_with_values(self):
        result = ValidationResult(
            is_valid=True,
            error_message="",
            sanitized_value="test",
            normalized_value="TEST"
        )
        assert result.sanitized_value == "test"
        assert result.normalized_value == "TEST"


class TestSecurityAlert:
    def test_creation(self):
        alert = SecurityAlert(
            alert_type="SQL_INJECTION",
            severity="HIGH",
            message="Test alert",
            input_value="test",
            timestamp=time.time()
        )
        assert alert.alert_type == "SQL_INJECTION"
        assert alert.severity == "HIGH"


class TestSecurityConfig:
    def test_max_lengths(self):
        assert security_config.MAX_DRUG_NAME_LENGTH == 100
        assert security_config.MAX_DOSAGE_FORM_LENGTH == 50
        assert security_config.MAX_SPECIFICATION_LENGTH == 30

    def test_allowed_file_extensions(self):
        assert ".pdf" in security_config.ALLOWED_FILE_EXTENSIONS
        assert ".doc" in security_config.ALLOWED_FILE_EXTENSIONS
        assert ".exe" not in security_config.ALLOWED_FILE_EXTENSIONS

    def test_sql_injection_patterns(self):
        assert len(security_config.SQL_INJECTION_PATTERNS) > 0

    def test_xss_patterns(self):
        assert len(security_config.XSS_PATTERNS) > 0


class TestValidateDrugName:
    def test_valid_name(self):
        result = validate_drug_name("metformin")
        assert result.is_valid
        assert result.normalized_value == "metformin"

    def test_valid_chinese_name(self):
        result = validate_drug_name("硝苯地平")
        assert result.is_valid

    def test_empty_name(self):
        result = validate_drug_name("")
        assert not result.is_valid
        assert "不能为空" in result.error_message

    def test_none_name(self):
        result = validate_drug_name(None)
        assert not result.is_valid

    def test_too_long_name(self):
        long_name = "a" * 200
        result = validate_drug_name(long_name)
        assert not result.is_valid
        assert "长度" in result.error_message

    def test_sql_injection(self):
        result = validate_drug_name("'; DROP TABLE users; --")
        assert not result.is_valid

    def test_xss_attack(self):
        result = validate_drug_name("<script>alert('xss')</script>")
        assert not result.is_valid

    def test_whitespace_trimming(self):
        result = validate_drug_name("  metformin  ")
        assert result.is_valid
        assert result.sanitized_value == "metformin"


class TestValidateDosageForm:
    def test_valid_form(self):
        result = validate_dosage_form("tablet")
        assert result.is_valid

    def test_valid_chinese_form(self):
        result = validate_dosage_form("片剂")
        assert result.is_valid

    def test_empty_form(self):
        result = validate_dosage_form("")
        assert not result.is_valid

    def test_too_long_form(self):
        long_form = "a" * 100
        result = validate_dosage_form(long_form)
        assert not result.is_valid

    def test_sql_injection(self):
        result = validate_dosage_form("' OR '1'='1")
        assert not result.is_valid


class TestValidateSpecification:
    def test_valid_spec(self):
        result = validate_specification("30mg")
        assert result.is_valid
        assert result.normalized_value == "30mg"

    def test_valid_spec_with_ml(self):
        result = validate_specification("10ml")
        assert result.is_valid

    def test_valid_spec_with_percent(self):
        result = validate_specification("5%")
        assert result.is_valid

    def test_empty_spec(self):
        result = validate_specification("")
        assert result.is_valid

    def test_spec_without_unit(self):
        result = validate_specification("100")
        assert not result.is_valid
        assert "单位" in result.error_message

    def test_invalid_spec_format(self):
        result = validate_specification("invalid")
        assert not result.is_valid

    def test_sql_injection(self):
        result = validate_specification("30mg'; DROP TABLE--")
        assert not result.is_valid


class TestNormalizeUnit:
    def test_mg(self):
        assert normalize_unit("mg") == "mg"

    def test_ug_to_microgram(self):
        assert normalize_unit("ug") == "µg"

    def test_mcg_to_microgram(self):
        assert normalize_unit("mcg") == "µg"

    def test_iu(self):
        assert normalize_unit("iu") == "IU"


class TestSanitizeInput:
    def test_basic_sanitize(self):
        result = sanitize_input("  test  ")
        assert result == "test"

    def test_max_length(self):
        result = sanitize_input("a" * 200, max_length=100)
        assert len(result) == 100

    def test_html_escape(self):
        result = sanitize_input("<script>alert('xss')</script>")
        assert "<script>" not in result

    def test_control_characters(self):
        result = sanitize_input("test\x00\x01\x02")
        assert "\x00" not in result

    def test_allow_html(self):
        result = sanitize_input("<b>test</b>", allow_html=True)
        assert "<b>" in result


class TestDetectSqlInjection:
    def test_clean_input(self):
        result = detect_sql_injection("metformin")
        assert result is None

    def test_or_injection(self):
        result = detect_sql_injection("' OR '1'='1")
        assert result is not None

    def test_union_select(self):
        result = detect_sql_injection("UNION SELECT * FROM users")
        assert result is not None

    def test_drop_table(self):
        result = detect_sql_injection("; DROP TABLE users")
        assert result is not None

    def test_comment_injection(self):
        result = detect_sql_injection("admin'--")
        assert result is not None


class TestDetectXss:
    def test_clean_input(self):
        result = detect_xss("metformin")
        assert result is None

    def test_script_tag(self):
        result = detect_xss("<script>alert('xss')</script>")
        assert result is not None

    def test_javascript_protocol(self):
        result = detect_xss("javascript:alert('xss')")
        assert result is not None

    def test_onerror_handler(self):
        result = detect_xss("<img onerror='alert(1)' src=x>")
        assert result is not None

    def test_iframe_tag(self):
        result = detect_xss("<iframe src='evil.com'>")
        assert result is not None


class TestDetectPathTraversal:
    def test_clean_input(self):
        result = detect_path_traversal("normal_file.pdf")
        assert result is None

    def test_relative_path(self):
        result = detect_path_traversal("../../../etc/passwd")
        assert result is not None

    def test_encoded_traversal(self):
        result = detect_path_traversal("%2e%2e%2f")
        assert result is not None


class TestEscapeHtml:
    def test_escape_tags(self):
        result = escape_html("<script>")
        assert result == "&lt;script&gt;"

    def test_escape_quotes(self):
        result = escape_html('"test"')
        assert "&quot;" in result

    def test_empty_string(self):
        result = escape_html("")
        assert result == ""


class TestEscapeJson:
    def test_escape_backslash(self):
        result = escape_json("test\\path")
        assert "\\\\" in result

    def test_escape_quotes(self):
        result = escape_json('"test"')
        assert '\\"' in result

    def test_escape_newline(self):
        result = escape_json("test\nvalue")
        assert "\\n" in result


class TestSanitizeForJson:
    def test_string(self):
        result = sanitize_for_json("test")
        assert result == "test"

    def test_dict(self):
        result = sanitize_for_json({"key": "<script>"})
        assert "<script>" not in result["key"]

    def test_list(self):
        result = sanitize_for_json(["<script>", "normal"])
        assert "<script>" not in result[0]


class TestCsrfToken:
    def test_generate_csrf_token(self):
        token = generate_csrf_token()
        assert len(token) == 64

    def test_generate_unique_tokens(self):
        token1 = generate_csrf_token()
        token2 = generate_csrf_token()
        assert token1 != token2

    def test_hash_csrf_token(self):
        token = "test_token"
        hashed = hash_csrf_token(token)
        assert len(hashed) == 64

    def test_store_and_validate(self):
        token = generate_csrf_token()
        store_csrf_token(token)
        
        is_valid, msg = validate_csrf_token(token)
        assert is_valid

    def test_validate_invalid_token(self):
        is_valid, msg = validate_csrf_token("invalid_token")
        assert not is_valid

    def test_validate_empty_token(self):
        is_valid, msg = validate_csrf_token("")
        assert not is_valid
        assert "不能为空" in msg

    def test_cleanup_expired(self):
        token = generate_csrf_token()
        store_csrf_token(token, expiry=-1)
        
        count = cleanup_expired_csrf_tokens()
        assert count >= 1
        
        is_valid, _ = validate_csrf_token(token)
        assert not is_valid


class TestIsCsrfExempt:
    def test_exempt_paths(self):
        assert is_csrf_exempt("/health")
        assert is_csrf_exempt("/docs")
        assert is_csrf_exempt("/static/test.js")

    def test_non_exempt_paths(self):
        assert not is_csrf_exempt("/api/query")
        assert not is_csrf_exempt("/tasks")


class TestValidateFileUpload:
    def test_valid_pdf(self):
        result = validate_file_upload("test.pdf", 1024 * 1024)
        assert result.is_valid

    def test_invalid_extension(self):
        result = validate_file_upload("test.exe", 1024)
        assert not result.is_valid
        assert "不支持" in result.error_message

    def test_path_traversal(self):
        result = validate_file_upload("../../../etc/passwd", 1024)
        assert not result.is_valid

    def test_file_too_large(self):
        result = validate_file_upload("test.pdf", 100 * 1024 * 1024)
        assert not result.is_valid
        assert "大小超过" in result.error_message

    def test_empty_filename(self):
        result = validate_file_upload("", 1024)
        assert not result.is_valid


class TestValidateHeaders:
    def test_valid_headers(self):
        headers = {"Content-Type": "application/json"}
        is_valid, msg = validate_headers(headers)
        assert is_valid

    def test_blocked_user_agent(self):
        headers = {"user-agent": "sqlmap/1.0"}
        is_valid, msg = validate_headers(headers)
        assert not is_valid

    def test_header_too_large(self):
        headers = {"X-Custom": "a" * 10000}
        is_valid, msg = validate_headers(headers)
        assert not is_valid


class TestValidateRequestSize:
    def test_valid_size(self):
        is_valid, msg = validate_request_size(1024)
        assert is_valid

    def test_too_large(self):
        is_valid, msg = validate_request_size(100 * 1024 * 1024)
        assert not is_valid


class TestInputValidator:
    def test_valid_query(self):
        validator = InputValidator()
        is_valid, normalized = validator.validate_drug_query(
            "metformin", "tablet", "500mg"
        )
        assert is_valid
        assert normalized["drug_name"] == "metformin"

    def test_invalid_drug_name(self):
        validator = InputValidator()
        is_valid, normalized = validator.validate_drug_query("")
        assert not is_valid
        assert len(validator.get_errors()) > 0

    def test_get_errors(self):
        validator = InputValidator()
        validator.validate_drug_query("")
        errors = validator.get_errors()
        assert isinstance(errors, list)

    def test_get_warnings(self):
        validator = InputValidator()
        warnings = validator.get_warnings()
        assert isinstance(warnings, list)


class TestSecurityAlerts:
    def test_log_security_alert(self):
        clear_security_alerts()
        _log_security_alert("TEST", "HIGH", "Test alert", "test_input")
        
        alerts = get_security_alerts()
        assert len(alerts) > 0
        assert alerts[-1]["alert_type"] == "TEST"

    def test_get_security_alerts_filtered(self):
        clear_security_alerts()
        _log_security_alert("TYPE1", "HIGH", "Alert 1", "input1")
        _log_security_alert("TYPE2", "LOW", "Alert 2", "input2")
        
        alerts = get_security_alerts(alert_type="TYPE1")
        assert all(a["alert_type"] == "TYPE1" for a in alerts)

    def test_get_security_alerts_severity(self):
        clear_security_alerts()
        _log_security_alert("TEST", "HIGH", "Alert 1", "input1")
        _log_security_alert("TEST", "LOW", "Alert 2", "input2")
        
        alerts = get_security_alerts(severity="HIGH")
        assert all(a["severity"] == "HIGH" for a in alerts)

    def test_clear_security_alerts(self):
        _log_security_alert("TEST", "HIGH", "Alert", "input")
        count = clear_security_alerts()
        assert count >= 0
        
        alerts = get_security_alerts()
        assert len(alerts) == 0
