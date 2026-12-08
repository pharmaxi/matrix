"""
tests/security/penetration_test.py - PharmaIntel 渗透测试脚本

功能：
  1. API 端点安全测试
  2. 输入验证测试
  3. 会话管理测试
  4. 敏感数据暴露测试

运行方法：
    pytest tests/security/penetration_test.py -v -m security
    python tests/security/penetration_test.py --base-url http://localhost:18765
"""

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class PenetrationTestResult:
    def __init__(self, test_name: str, category: str):
        self.test_name = test_name
        self.category = category
        self.passed = False
        self.vulnerabilities: List[Dict] = []
        self.details: str = ""
        self.duration: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "test_name": self.test_name,
            "category": self.category,
            "passed": self.passed,
            "vulnerabilities": self.vulnerabilities,
            "details": self.details,
            "duration": self.duration,
        }


class APIEndpointTester:
    """API 端点安全测试"""

    SQL_INJECTION_PAYLOADS = [
        "' OR '1'='1",
        "'; DROP TABLE users; --",
        "' UNION SELECT NULL--",
        "1' AND '1'='1",
        "admin'--",
        "1; SELECT * FROM users",
        "' OR 1=1--",
        "1' ORDER BY 1--",
        "' AND SLEEP(5)--",
    ]

    XSS_PAYLOADS = [
        "<script>alert('XSS')</script>",
        "<img src=x onerror=alert(1)>",
        "javascript:alert(1)",
        "<svg onload=alert(1)>",
        "'\"><script>alert(1)</script>",
        "<body onload=alert(1)>",
        "<iframe src='javascript:alert(1)'>",
    ]

    PATH_TRAVERSAL_PAYLOADS = [
        "../../../etc/passwd",
        "..\\..\\..\\windows\\system.ini",
        "....//....//etc/passwd",
        "%2e%2e%2f%2e%2e%2fetc/passwd",
        "/etc/passwd%00",
    ]

    def __init__(self):
        self.results: List[PenetrationTestResult] = []

    def test_sql_injection_on_query_endpoint(self) -> PenetrationTestResult:
        result = PenetrationTestResult("SQL Injection on Query Endpoint", "API Security")
        start = time.time()

        from validation import validate_drug_name

        vulnerabilities = []
        for payload in self.SQL_INJECTION_PAYLOADS:
            validation_result = validate_drug_name(payload)
            if validation_result.is_valid:
                vulnerabilities.append({
                    "type": "SQL_INJECTION",
                    "payload": payload,
                    "severity": "HIGH",
                    "message": f"SQL 注入 payload 未被阻止: {payload}",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(self.SQL_INJECTION_PAYLOADS)} 个 SQL 注入 payload"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_xss_on_query_endpoint(self) -> PenetrationTestResult:
        result = PenetrationTestResult("XSS on Query Endpoint", "API Security")
        start = time.time()

        from validation import validate_drug_name

        vulnerabilities = []
        for payload in self.XSS_PAYLOADS:
            validation_result = validate_drug_name(payload)
            if validation_result.is_valid:
                vulnerabilities.append({
                    "type": "XSS",
                    "payload": payload,
                    "severity": "HIGH",
                    "message": f"XSS payload 未被阻止: {payload}",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(self.XSS_PAYLOADS)} 个 XSS payload"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_path_traversal_on_file_endpoints(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Path Traversal on File Endpoints", "API Security")
        start = time.time()

        from validation import validate_file_upload

        vulnerabilities = []
        for payload in self.PATH_TRAVERSAL_PAYLOADS:
            validation_result = validate_file_upload(payload, 1024)
            if validation_result.is_valid:
                vulnerabilities.append({
                    "type": "PATH_TRAVERSAL",
                    "payload": payload,
                    "severity": "HIGH",
                    "message": f"路径遍历 payload 未被阻止: {payload}",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(self.PATH_TRAVERSAL_PAYLOADS)} 个路径遍历 payload"
        result.duration = time.time() - start

        self.results.append(result)
        return result


class InputValidationTester:
    """输入验证测试"""

    def __init__(self):
        self.results: List[PenetrationTestResult] = []

    def test_empty_input_handling(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Empty Input Handling", "Input Validation")
        start = time.time()

        from validation import validate_drug_name, validate_dosage_form, validate_specification

        vulnerabilities = []

        empty_tests = [
            ("drug_name", validate_drug_name, ""),
            ("drug_name", validate_drug_name, "   "),
            ("drug_name", validate_drug_name, "\t\n"),
            ("dosage_form", validate_dosage_form, ""),
            ("specification", validate_specification, ""),
        ]

        for field, validator, value in empty_tests:
            validation_result = validator(value)
            if field == "specification" and value == "":
                continue
            if validation_result.is_valid:
                vulnerabilities.append({
                    "type": "EMPTY_INPUT_ACCEPTED",
                    "field": field,
                    "value": repr(value),
                    "severity": "MEDIUM",
                    "message": f"空输入被接受: {field}",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(empty_tests)} 个空输入场景"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_oversized_input_handling(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Oversized Input Handling", "Input Validation")
        start = time.time()

        from validation import validate_drug_name, validate_dosage_form, validate_specification

        vulnerabilities = []

        oversized_tests = [
            ("drug_name", validate_drug_name, "a" * 10000),
            ("dosage_form", validate_dosage_form, "b" * 10000),
            ("specification", validate_specification, "c" * 10000),
        ]

        for field, validator, value in oversized_tests:
            validation_result = validator(value)
            if validation_result.is_valid:
                vulnerabilities.append({
                    "type": "OVERSIZED_INPUT_ACCEPTED",
                    "field": field,
                    "length": len(value),
                    "severity": "MEDIUM",
                    "message": f"超大输入被接受: {field} ({len(value)} 字符)",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(oversized_tests)} 个超大输入场景"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_special_characters_handling(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Special Characters Handling", "Input Validation")
        start = time.time()

        from validation import validate_drug_name

        vulnerabilities = []

        special_chars = [
            "\x00",  # Null byte
            "\x01\x02\x03",  # Control characters
            "\u202e",  # Right-to-left override
            "\u200b",  # Zero-width space
            "\ufeff",  # BOM
            "test\x00admin",  # Null byte injection
            "test\r\nadmin",  # CRLF injection
        ]

        for chars in special_chars:
            validation_result = validate_drug_name(f"drug{chars}name")
            if validation_result.is_valid:
                if validation_result.sanitized_value:
                    if chars in validation_result.sanitized_value:
                        vulnerabilities.append({
                            "type": "SPECIAL_CHARS_ACCEPTED",
                            "chars": repr(chars),
                            "severity": "LOW",
                            "message": f"特殊字符未被清理: {repr(chars)}",
                        })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(special_chars)} 个特殊字符场景"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_unicode_handling(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Unicode Handling", "Input Validation")
        start = time.time()

        from validation import validate_drug_name

        vulnerabilities = []

        unicode_tests = [
            "metformin",  # ASCII
            "硝苯地平",  # Chinese
            "metformin™",  # Trademark symbol
            "drug\u00A0name",  # Non-breaking space
            "drug\u200Bname",  # Zero-width space
            "тест",  # Cyrillic
            "ドラッグ",  # Japanese
        ]

        for test_input in unicode_tests:
            try:
                validation_result = validate_drug_name(test_input)
            except Exception as e:
                vulnerabilities.append({
                    "type": "UNICODE_ERROR",
                    "input": test_input,
                    "severity": "MEDIUM",
                    "message": f"Unicode 处理异常: {str(e)}",
                })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(unicode_tests)} 个 Unicode 场景"
        result.duration = time.time() - start

        self.results.append(result)
        return result


class SessionManagementTester:
    """会话管理测试"""

    def __init__(self):
        self.results: List[PenetrationTestResult] = []

    def test_csrf_token_security(self) -> PenetrationTestResult:
        result = PenetrationTestResult("CSRF Token Security", "Session Management")
        start = time.time()

        from validation import (
            generate_csrf_token,
            validate_csrf_token,
            store_csrf_token,
        )

        vulnerabilities = []

        token1 = generate_csrf_token()
        token2 = generate_csrf_token()
        if token1 == token2:
            vulnerabilities.append({
                "type": "CSRF_TOKEN_NOT_UNIQUE",
                "severity": "HIGH",
                "message": "CSRF Token 不唯一",
            })

        if len(token1) < 16:
            vulnerabilities.append({
                "type": "CSRF_TOKEN_TOO_SHORT",
                "severity": "MEDIUM",
                "message": f"CSRF Token 长度过短: {len(token1)}",
            })

        is_valid, _ = validate_csrf_token("invalid_token")
        if is_valid:
            vulnerabilities.append({
                "type": "CSRF_TOKEN_ACCEPTS_INVALID",
                "severity": "HIGH",
                "message": "无效 Token 被接受",
            })

        is_valid, _ = validate_csrf_token("")
        if is_valid:
            vulnerabilities.append({
                "type": "CSRF_TOKEN_ACCEPTS_EMPTY",
                "severity": "HIGH",
                "message": "空 Token 被接受",
            })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = "测试了 CSRF Token 生成、唯一性和验证"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_csrf_token_expiry(self) -> PenetrationTestResult:
        result = PenetrationTestResult("CSRF Token Expiry", "Session Management")
        start = time.time()

        from validation import (
            generate_csrf_token,
            validate_csrf_token,
            store_csrf_token,
        )

        vulnerabilities = []

        token = generate_csrf_token()
        store_csrf_token(token, expiry=0)

        time.sleep(0.1)

        is_valid, msg = validate_csrf_token(token)
        if is_valid:
            vulnerabilities.append({
                "type": "CSRF_TOKEN_NO_EXPIRY",
                "severity": "MEDIUM",
                "message": "过期的 Token 仍然有效",
            })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = "测试了 CSRF Token 过期机制"
        result.duration = time.time() - start

        self.results.append(result)
        return result


class SensitiveDataExposureTester:
    """敏感数据暴露测试"""

    def __init__(self):
        self.results: List[PenetrationTestResult] = []

    def test_error_message_exposure(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Error Message Exposure", "Sensitive Data")
        start = time.time()

        vulnerabilities = []

        sensitive_patterns = [
            (r"/etc/passwd", "Unix 系统文件路径"),
            (r"C:\\Windows\\", "Windows 系统路径"),
            (r"password\s*=", "密码字段"),
            (r"api[_-]?key\s*=", "API Key"),
            (r"secret[_-]?key\s*=", "Secret Key"),
            (r"-----BEGIN.*PRIVATE KEY-----", "私钥"),
        ]

        from validation import validate_drug_name

        for pattern, desc in sensitive_patterns:
            validation_result = validate_drug_name(pattern)
            if validation_result.error_message:
                error_msg = validation_result.error_message.lower()
                if "password" in error_msg or "key" in error_msg or "secret" in error_msg:
                    vulnerabilities.append({
                        "type": "SENSITIVE_INFO_IN_ERROR",
                        "pattern": desc,
                        "severity": "LOW",
                        "message": f"错误消息可能暴露敏感信息: {desc}",
                    })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = f"测试了 {len(sensitive_patterns)} 个敏感模式"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_response_header_security(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Response Header Security", "Sensitive Data")
        start = time.time()

        vulnerabilities = []

        from validation import validate_headers

        safe_headers = {
            "Content-Type": "application/json",
            "X-Custom-Header": "value",
        }

        is_valid, _ = validate_headers(safe_headers)
        if not is_valid:
            vulnerabilities.append({
                "type": "SAFE_HEADERS_REJECTED",
                "severity": "LOW",
                "message": "安全的请求头被拒绝",
            })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = "测试了响应头安全性"
        result.duration = time.time() - start

        self.results.append(result)
        return result

    def test_security_alerts_not_exposed(self) -> PenetrationTestResult:
        result = PenetrationTestResult("Security Alerts Not Exposed", "Sensitive Data")
        start = time.time()

        from validation import get_security_alerts, clear_security_alerts

        vulnerabilities = []

        clear_security_alerts()

        alerts = get_security_alerts()
        if len(alerts) > 0:
            vulnerabilities.append({
                "type": "ALERTS_NOT_CLEARED",
                "severity": "LOW",
                "message": "安全告警未正确清理",
            })

        result.vulnerabilities = vulnerabilities
        result.passed = len(vulnerabilities) == 0
        result.details = "测试了安全告警隔离"
        result.duration = time.time() - start

        self.results.append(result)
        return result


class PenetrationTestSuite:
    """渗透测试套件"""

    def __init__(self):
        self.api_tester = APIEndpointTester()
        self.input_tester = InputValidationTester()
        self.session_tester = SessionManagementTester()
        self.data_tester = SensitiveDataExposureTester()
        self.all_results: List[PenetrationTestResult] = []

    def run_all_tests(self) -> Dict:
        print("=" * 60)
        print("PharmaIntel 渗透测试套件")
        print("=" * 60)

        start_time = time.time()

        print("\n[1/4] API 端点安全测试...")
        self.all_results.extend([
            self.api_tester.test_sql_injection_on_query_endpoint(),
            self.api_tester.test_xss_on_query_endpoint(),
            self.api_tester.test_path_traversal_on_file_endpoints(),
        ])

        print("\n[2/4] 输入验证测试...")
        self.all_results.extend([
            self.input_tester.test_empty_input_handling(),
            self.input_tester.test_oversized_input_handling(),
            self.input_tester.test_special_characters_handling(),
            self.input_tester.test_unicode_handling(),
        ])

        print("\n[3/4] 会话管理测试...")
        self.all_results.extend([
            self.session_tester.test_csrf_token_security(),
            self.session_tester.test_csrf_token_expiry(),
        ])

        print("\n[4/4] 敏感数据暴露测试...")
        self.all_results.extend([
            self.data_tester.test_error_message_exposure(),
            self.data_tester.test_response_header_security(),
            self.data_tester.test_security_alerts_not_exposed(),
        ])

        duration = time.time() - start_time

        return self._generate_report(duration)

    def _generate_report(self, duration: float) -> Dict:
        total_tests = len(self.all_results)
        passed_tests = sum(1 for r in self.all_results if r.passed)
        total_vulnerabilities = sum(len(r.vulnerabilities) for r in self.all_results)

        severity_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for r in self.all_results:
            for v in r.vulnerabilities:
                sev = v.get("severity", "LOW")
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

        report = {
            "scan_time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_seconds": round(duration, 2),
            "summary": {
                "total_tests": total_tests,
                "passed_tests": passed_tests,
                "failed_tests": total_tests - passed_tests,
                "total_vulnerabilities": total_vulnerabilities,
                "high": severity_counts["HIGH"],
                "medium": severity_counts["MEDIUM"],
                "low": severity_counts["LOW"],
            },
            "results": [r.to_dict() for r in self.all_results],
        }

        return report

    def print_summary(self, report: Dict):
        print("\n" + "=" * 60)
        print("渗透测试完成！")
        print("=" * 60)
        print(f"\n扫描耗时: {report['duration_seconds']} 秒")
        print(f"\n测试结果:")
        print(f"  - 总测试数: {report['summary']['total_tests']}")
        print(f"  - 通过: {report['summary']['passed_tests']}")
        print(f"  - 失败: {report['summary']['failed_tests']}")
        print(f"\n漏洞统计:")
        print(f"  - 总漏洞数: {report['summary']['total_vulnerabilities']}")
        print(f"  - 🔴 高危: {report['summary']['high']}")
        print(f"  - 🟠 中危: {report['summary']['medium']}")
        print(f"  - 🔵 低危: {report['summary']['low']}")

        if report['summary']['total_vulnerabilities'] > 0:
            print("\n发现的漏洞:")
            for r in report["results"]:
                if r["vulnerabilities"]:
                    print(f"\n  [{r['category']}] {r['test_name']}:")
                    for v in r["vulnerabilities"][:5]:
                        print(f"    - [{v['severity']}] {v['message']}")


# Pytest 测试类
@pytest.mark.security
class TestAPIEndpointSecurity:
    """API 端点安全测试 (Pytest)"""

    @pytest.mark.security
    def test_sql_injection_protection(self):
        tester = APIEndpointTester()
        result = tester.test_sql_injection_on_query_endpoint()
        assert result.passed, f"SQL 注入保护失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_xss_protection(self):
        tester = APIEndpointTester()
        result = tester.test_xss_on_query_endpoint()
        assert result.passed, f"XSS 保护失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_path_traversal_protection(self):
        tester = APIEndpointTester()
        result = tester.test_path_traversal_on_file_endpoints()
        assert result.passed, f"路径遍历保护失败: {result.vulnerabilities}"


@pytest.mark.security
class TestInputValidationSecurity:
    """输入验证安全测试 (Pytest)"""

    @pytest.mark.security
    def test_empty_input_handling(self):
        tester = InputValidationTester()
        result = tester.test_empty_input_handling()
        assert result.passed, f"空输入处理失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_oversized_input_handling(self):
        tester = InputValidationTester()
        result = tester.test_oversized_input_handling()
        assert result.passed, f"超大输入处理失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_special_characters_handling(self):
        tester = InputValidationTester()
        result = tester.test_special_characters_handling()
        assert result.passed, f"特殊字符处理失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_unicode_handling(self):
        tester = InputValidationTester()
        result = tester.test_unicode_handling()
        assert result.passed, f"Unicode 处理失败: {result.vulnerabilities}"


@pytest.mark.security
class TestSessionManagementSecurity:
    """会话管理安全测试 (Pytest)"""

    @pytest.mark.security
    def test_csrf_token_security(self):
        tester = SessionManagementTester()
        result = tester.test_csrf_token_security()
        assert result.passed, f"CSRF Token 安全失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_csrf_token_expiry(self):
        tester = SessionManagementTester()
        result = tester.test_csrf_token_expiry()
        assert result.passed, f"CSRF Token 过期失败: {result.vulnerabilities}"


@pytest.mark.security
class TestSensitiveDataExposure:
    """敏感数据暴露测试 (Pytest)"""

    @pytest.mark.security
    def test_error_message_exposure(self):
        tester = SensitiveDataExposureTester()
        result = tester.test_error_message_exposure()
        assert result.passed, f"错误消息暴露失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_response_header_security(self):
        tester = SensitiveDataExposureTester()
        result = tester.test_response_header_security()
        assert result.passed, f"响应头安全失败: {result.vulnerabilities}"

    @pytest.mark.security
    def test_security_alerts_not_exposed(self):
        tester = SensitiveDataExposureTester()
        result = tester.test_security_alerts_not_exposed()
        assert result.passed, f"安全告警暴露失败: {result.vulnerabilities}"


def main():
    import argparse

    parser = argparse.ArgumentParser(description="PharmaIntel 渗透测试")
    parser.add_argument("--output", type=str, default=None, help="输出报告文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式报告")

    args = parser.parse_args()

    suite = PenetrationTestSuite()
    report = suite.run_all_tests()
    suite.print_summary(report)

    if args.output or args.json:
        output_path = args.output or "penetration_test_report.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print(f"\n报告已保存: {output_path}")

    if report["summary"]["total_vulnerabilities"] > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
