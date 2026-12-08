"""
tests/data_quality/test_anomaly_detection.py
============================================
异常值检测测试

测试覆盖：
- 数值范围异常检测
- 日期异常检测
- 格式异常检测
- 文本异常检测
- 异常处理机制

每个测试类验证：
- 异常值正确识别
- 异常数据正确标记
- 异常不影响正常数据处理
"""

import pytest
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
import re
import logging

from tests.data_quality.quality_metrics import AccuracyMetric, ValidityMetric


# ════════════════════════════════════════════════════════════════════
# 数值范围异常检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
class TestNumericAnomalyDetection:
    """数值范围异常检测测试类"""

    @pytest.fixture
    def numeric_range_rules(self) -> Dict[str, Tuple[float, float]]:
        """数值范围规则"""
        return {
            "price": (0.0, 100000.0),
            "dosage": (0.0, 1000.0),
            "age": (0.0, 150.0),
            "quantity": (0.0, 1000000.0),
        }

    def _check_value_in_range(
        self,
        value: Any,
        min_val: float,
        max_val: float
    ) -> Tuple[bool, Optional[str]]:
        """
        检查值是否在指定范围内。

        Args:
            value: 待检查的值
            min_val: 最小值
            max_val: 最大值

        Returns:
            (是否在范围内, 异常类型描述)
        """
        if value is None:
            return False, "空值"

        try:
            num_val = float(value)
        except (TypeError, ValueError):
            return False, "非数值类型"

        if num_val < min_val:
            return False, "低于下限"
        if num_val > max_val:
            return False, "超出上限"

        return True, None

    def _detect_negative_value(self, value: Any) -> bool:
        """
        检测是否为负值。

        Args:
            value: 待检测的值

        Returns:
            是否为负值
        """
        if value is None:
            return False

        try:
            return float(value) < 0
        except (TypeError, ValueError):
            return False

    def _detect_zero_value(self, value: Any) -> bool:
        """
        检测是否为零值。

        Args:
            value: 待检测的值

        Returns:
            是否为零值
        """
        if value is None:
            return False

        try:
            return float(value) == 0
        except (TypeError, ValueError):
            return False

    def _detect_outliers_iqr(
        self,
        values: List[float],
        multiplier: float = 1.5
    ) -> List[int]:
        """
        使用 IQR 方法检测离群值。

        Args:
            values: 数值列表
            multiplier: IQR 乘数因子

        Returns:
            离群值索引列表
        """
        if len(values) < 4:
            return []

        sorted_values = sorted(values)
        n = len(sorted_values)
        q1_idx = n // 4
        q3_idx = (3 * n) // 4

        q1 = sorted_values[q1_idx]
        q3 = sorted_values[q3_idx]
        iqr = q3 - q1

        lower_bound = q1 - multiplier * iqr
        upper_bound = q3 + multiplier * iqr

        outlier_indices = []
        for idx, val in enumerate(values):
            if val < lower_bound or val > upper_bound:
                outlier_indices.append(idx)

        return outlier_indices

    def test_value_in_range(
        self,
        numeric_range_rules: Dict[str, Tuple[float, float]]
    ) -> None:
        """测试正常范围内的值"""
        test_cases = [
            ("price", 50.0),
            ("price", 50000.0),
            ("dosage", 10.0),
            ("dosage", 500.0),
            ("age", 25.0),
            ("age", 80.0),
            ("quantity", 100.0),
            ("quantity", 500000.0),
        ]

        for field, value in test_cases:
            min_val, max_val = numeric_range_rules[field]
            is_valid, anomaly_type = self._check_value_in_range(
                value, min_val, max_val
            )
            assert is_valid is True, f"字段 {field} 的值 {value} 应在范围内"
            assert anomaly_type is None

    def test_value_out_of_range_high(
        self,
        numeric_range_rules: Dict[str, Tuple[float, float]]
    ) -> None:
        """测试超出上限的异常值"""
        test_cases = [
            ("price", 200000.0),
            ("dosage", 2000.0),
            ("age", 200.0),
            ("quantity", 2000000.0),
        ]

        for field, value in test_cases:
            min_val, max_val = numeric_range_rules[field]
            is_valid, anomaly_type = self._check_value_in_range(
                value, min_val, max_val
            )
            assert is_valid is False, f"字段 {field} 的值 {value} 应超出上限"
            assert anomaly_type == "超出上限"

    def test_value_out_of_range_low(
        self,
        numeric_range_rules: Dict[str, Tuple[float, float]]
    ) -> None:
        """测试低于下限的异常值"""
        test_cases = [
            ("price", -10.0),
            ("dosage", -5.0),
            ("age", -1.0),
            ("quantity", -100.0),
        ]

        for field, value in test_cases:
            min_val, max_val = numeric_range_rules[field]
            is_valid, anomaly_type = self._check_value_in_range(
                value, min_val, max_val
            )
            assert is_valid is False, f"字段 {field} 的值 {value} 应低于下限"
            assert anomaly_type == "低于下限"

    def test_negative_value_detection(self) -> None:
        """测试负值检测（不应为负的字段）"""
        test_cases = [
            (-10.0, True),
            (-0.001, True),
            (0.0, False),
            (10.0, False),
            (None, False),
            ("invalid", False),
        ]

        for value, expected_is_negative in test_cases:
            result = self._detect_negative_value(value)
            assert result == expected_is_negative, \
                f"值 {value} 的负值检测结果应为 {expected_is_negative}"

    def test_zero_value_detection(self) -> None:
        """测试零值检测"""
        test_cases = [
            (0, True),
            (0.0, True),
            (0.000, True),
            (0.001, False),
            (-0.0, True),
            (None, False),
            ("invalid", False),
        ]

        for value, expected_is_zero in test_cases:
            result = self._detect_zero_value(value)
            assert result == expected_is_zero, \
                f"值 {value} 的零值检测结果应为 {expected_is_zero}"

    def test_outlier_detection(self) -> None:
        """测试离群值检测（使用 IQR 方法）"""
        values = [10, 12, 11, 13, 12, 11, 14, 12, 100, 11, 13, 12]
        outlier_indices = self._detect_outliers_iqr(values)

        assert 8 in outlier_indices, "值 100 应被检测为离群值"
        assert len(outlier_indices) == 1

    def test_outlier_detection_multiple(self) -> None:
        """测试多个离群值检测"""
        values = [10, 12, 11, 13, 12, 100, 150, 11, 13, 12, -50]
        outlier_indices = self._detect_outliers_iqr(values)

        assert len(outlier_indices) >= 2, "应检测到多个离群值"

    def test_outlier_detection_no_outliers(self) -> None:
        """测试无离群值情况"""
        values = [10, 11, 12, 11, 13, 12, 11, 14, 12, 11, 13, 12]
        outlier_indices = self._detect_outliers_iqr(values)

        assert len(outlier_indices) == 0, "无离群值时应返回空列表"


# ════════════════════════════════════════════════════════════════════
# 日期异常检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
class TestDateAnomalyDetection:
    """日期异常检测测试类"""

    @pytest.fixture
    def date_rules(self) -> Dict[str, Any]:
        """日期规则配置"""
        return {
            "min_year": 1900,
            "max_future_days": 365,
            "valid_formats": [
                "%Y-%m-%d",
                "%Y/%m/%d",
                "%d/%m/%Y",
                "%m/%d/%Y",
            ]
        }

    def _detect_future_date(
        self,
        date_str: str,
        max_future_days: int = 365
    ) -> Tuple[bool, Optional[str]]:
        """
        检测未来日期。

        Args:
            date_str: 日期字符串
            max_future_days: 允许的最大未来天数

        Returns:
            (是否异常, 异常类型描述)
        """
        if not date_str:
            return True, "空日期"

        date_formats = ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y"]

        parsed_date = None
        for fmt in date_formats:
            try:
                parsed_date = datetime.strptime(date_str.strip(), fmt)
                break
            except ValueError:
                continue

        if parsed_date is None:
            return True, "无效日期格式"

        now = datetime.now()
        diff_days = (parsed_date - now).days

        if diff_days > max_future_days:
            return True, "未来日期超出允许范围"

        return False, None

    def _detect_too_old_date(
        self,
        date_str: str,
        min_year: int = 1900
    ) -> Tuple[bool, Optional[str]]:
        """
        检测过早日期。

        Args:
            date_str: 日期字符串
            min_year: 最小允许年份

        Returns:
            (是否异常, 异常类型描述)
        """
        if not date_str:
            return True, "空日期"

        date_formats = ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y"]

        parsed_date = None
        for fmt in date_formats:
            try:
                parsed_date = datetime.strptime(date_str.strip(), fmt)
                break
            except ValueError:
                continue

        if parsed_date is None:
            return True, "无效日期格式"

        if parsed_date.year < min_year:
            return True, f"日期早于 {min_year} 年"

        return False, None

    def _detect_invalid_date_format(
        self,
        date_str: str,
        valid_formats: List[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        检测无效日期格式。

        Args:
            date_str: 日期字符串
            valid_formats: 有效格式列表

        Returns:
            (是否异常, 异常类型描述)
        """
        if valid_formats is None:
            valid_formats = ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y"]

        if not date_str:
            return True, "空日期"

        for fmt in valid_formats:
            try:
                datetime.strptime(date_str.strip(), fmt)
                return False, None
            except ValueError:
                continue

        return True, "无效日期格式"

    def _detect_date_range_anomaly(
        self,
        start_date_str: str,
        end_date_str: str
    ) -> Tuple[bool, Optional[str]]:
        """
        检测日期范围异常（如结束日期早于开始日期）。

        Args:
            start_date_str: 开始日期字符串
            end_date_str: 结束日期字符串

        Returns:
            (是否异常, 异常类型描述)
        """
        date_formats = ["%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y"]

        start_date = None
        end_date = None

        for fmt in date_formats:
            if start_date is None:
                try:
                    start_date = datetime.strptime(start_date_str.strip(), fmt)
                except (ValueError, AttributeError):
                    pass
            if end_date is None:
                try:
                    end_date = datetime.strptime(end_date_str.strip(), fmt)
                except (ValueError, AttributeError):
                    pass

        if start_date is None:
            return True, "无效的开始日期"
        if end_date is None:
            return True, "无效的结束日期"

        if end_date < start_date:
            return True, "结束日期早于开始日期"

        return False, None

    def test_future_date_detection(self) -> None:
        """测试未来日期检测"""
        now = datetime.now()
        future_date_within = (now + timedelta(days=30)).strftime("%Y-%m-%d")
        future_date_exceeded = (now + timedelta(days=500)).strftime("%Y-%m-%d")
        past_date = (now - timedelta(days=30)).strftime("%Y-%m-%d")

        is_anomaly, _ = self._detect_future_date(future_date_within, 365)
        assert is_anomaly is False, "30 天后的日期应在允许范围内"

        is_anomaly, anomaly_type = self._detect_future_date(future_date_exceeded, 365)
        assert is_anomaly is True, "500 天后的日期应超出允许范围"
        assert anomaly_type == "未来日期超出允许范围"

        is_anomaly, _ = self._detect_future_date(past_date, 365)
        assert is_anomaly is False, "过去的日期应正常"

    def test_too_old_date_detection(self, date_rules: Dict[str, Any]) -> None:
        """测试过早日期检测（如 1900 年前）"""
        min_year = date_rules["min_year"]

        test_cases = [
            ("1850-01-01", True, f"日期早于 {min_year} 年"),
            ("1899-12-31", True, f"日期早于 {min_year} 年"),
            ("1900-01-01", False, None),
            ("1950-06-15", False, None),
            ("2024-01-01", False, None),
        ]

        for date_str, expected_anomaly, expected_type in test_cases:
            is_anomaly, anomaly_type = self._detect_too_old_date(date_str, min_year)
            assert is_anomaly == expected_anomaly, \
                f"日期 {date_str} 的异常检测结果应为 {expected_anomaly}"
            if expected_anomaly:
                assert anomaly_type == expected_type

    def test_invalid_date_format_detection(self) -> None:
        """测试无效日期格式检测"""
        test_cases = [
            ("2024-01-15", False, None),
            ("2024/01/15", False, None),
            ("15/01/2024", False, None),
            ("01/15/2024", False, None),
            ("2024年01月15日", True, "无效日期格式"),
            ("2024-13-01", True, "无效日期格式"),
            ("2024-01-32", True, "无效日期格式"),
            ("invalid-date", True, "无效日期格式"),
            ("", True, "空日期"),
            (None, True, "空日期"),
        ]

        for date_str, expected_anomaly, expected_type in test_cases:
            is_anomaly, anomaly_type = self._detect_invalid_date_format(date_str)
            assert is_anomaly == expected_anomaly, \
                f"日期 {date_str} 的格式检测结果应为 {expected_anomaly}"
            if expected_anomaly:
                assert anomaly_type == expected_type

    def test_date_range_anomaly(self) -> None:
        """测试日期范围异常（如批准日期在申请日期之前）"""
        test_cases = [
            ("2024-01-01", "2024-06-15", False, None),
            ("2024-06-15", "2024-01-01", True, "结束日期早于开始日期"),
            ("2024-01-01", "2024-01-01", False, None),
            ("invalid", "2024-06-15", True, "无效的开始日期"),
            ("2024-01-01", "invalid", True, "无效的结束日期"),
        ]

        for start_date, end_date, expected_anomaly, expected_type in test_cases:
            is_anomaly, anomaly_type = self._detect_date_range_anomaly(start_date, end_date)
            assert is_anomaly == expected_anomaly, \
                f"日期范围 {start_date} - {end_date} 的检测结果应为 {expected_anomaly}"
            if expected_anomaly:
                assert anomaly_type == expected_type


# ════════════════════════════════════════════════════════════════════
# 格式异常检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
class TestFormatAnomalyDetection:
    """格式异常检测测试类"""

    FORMAT_PATTERNS = {
        "email": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
        "phone": r"^\+?[\d\s-]{7,15}$",
        "url": r"^https?://[^\s]+$",
        "ndc": r"^\d{4,5}-\d{3,4}-\d{1,2}$",
        "application_number": r"^(NDA|ANDA|BLA)\s*\d+$",
    }

    def _detect_format_anomaly(
        self,
        value: str,
        format_type: str
    ) -> Tuple[bool, Optional[str]]:
        """
        检测格式异常。

        Args:
            value: 待检测的值
            format_type: 格式类型

        Returns:
            (是否异常, 异常类型描述)
        """
        if value is None or str(value).strip() == "":
            return True, "空值"

        pattern = self.FORMAT_PATTERNS.get(format_type)
        if pattern is None:
            return False, None

        if not re.match(pattern, str(value), re.IGNORECASE):
            return True, f"不符合 {format_type} 格式"

        return False, None

    def test_email_format_anomaly(self) -> None:
        """测试邮箱格式异常"""
        valid_emails = [
            "test@example.com",
            "user.name@domain.co.uk",
            "test123@test.org",
        ]

        invalid_emails = [
            "invalid-email",
            "@example.com",
            "test@",
            "test @example.com",
            "test@example",
            "",
            None,
        ]

        for email in valid_emails:
            is_anomaly, _ = self._detect_format_anomaly(email, "email")
            assert is_anomaly is False, f"邮箱 {email} 应为有效格式"

        for email in invalid_emails:
            is_anomaly, _ = self._detect_format_anomaly(email, "email")
            assert is_anomaly is True, f"邮箱 {email} 应为无效格式"

    def test_phone_format_anomaly(self) -> None:
        """测试电话格式异常"""
        valid_phones = [
            "13812345678",
            "+1-800-123-4567",
            "021-12345678",
            "+86-138-1234",
        ]

        invalid_phones = [
            "abc",
            "123",
            "",
            None,
            "phone-number-with-letters",
        ]

        for phone in valid_phones:
            is_anomaly, _ = self._detect_format_anomaly(phone, "phone")
            assert is_anomaly is False, f"电话 {phone} 应为有效格式"

        for phone in invalid_phones:
            is_anomaly, _ = self._detect_format_anomaly(phone, "phone")
            assert is_anomaly is True, f"电话 {phone} 应为无效格式"

    def test_url_format_anomaly(self) -> None:
        """测试 URL 格式异常"""
        valid_urls = [
            "https://example.com",
            "http://test.org/path",
            "https://www.example.com/path?query=value",
        ]

        invalid_urls = [
            "example.com",
            "ftp://example.com",
            "not a url",
            "",
            None,
        ]

        for url in valid_urls:
            is_anomaly, _ = self._detect_format_anomaly(url, "url")
            assert is_anomaly is False, f"URL {url} 应为有效格式"

        for url in invalid_urls:
            is_anomaly, _ = self._detect_format_anomaly(url, "url")
            assert is_anomaly is True, f"URL {url} 应为无效格式"

    def test_ndc_format_anomaly(self) -> None:
        """测试 NDC 编码格式异常"""
        valid_ndcs = [
            "1234-5678-90",
            "12345-123-01",
            "1234-1234-1",
        ]

        invalid_ndcs = [
            "1234567890",
            "12-34-56",
            "ABC-123-45",
            "",
            None,
        ]

        for ndc in valid_ndcs:
            is_anomaly, _ = self._detect_format_anomaly(ndc, "ndc")
            assert is_anomaly is False, f"NDC {ndc} 应为有效格式"

        for ndc in invalid_ndcs:
            is_anomaly, _ = self._detect_format_anomaly(ndc, "ndc")
            assert is_anomaly is True, f"NDC {ndc} 应为无效格式"

    def test_application_number_format_anomaly(self) -> None:
        """测试申请号格式异常"""
        valid_app_numbers = [
            "NDA 123456",
            "ANDA789012",
            "BLA 456789",
            "NDA12345",
        ]

        invalid_app_numbers = [
            "123456",
            "XYZ 123456",
            "NDA",
            "",
            None,
        ]

        for app_num in valid_app_numbers:
            is_anomaly, _ = self._detect_format_anomaly(app_num, "application_number")
            assert is_anomaly is False, f"申请号 {app_num} 应为有效格式"

        for app_num in invalid_app_numbers:
            is_anomaly, _ = self._detect_format_anomaly(app_num, "application_number")
            assert is_anomaly is True, f"申请号 {app_num} 应为无效格式"


# ════════════════════════════════════════════════════════════════════
# 文本异常检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
class TestTextAnomalyDetection:
    """文本异常检测测试类"""

    @pytest.fixture
    def text_rules(self) -> Dict[str, Any]:
        """文本规则配置"""
        return {
            "max_length": {
                "drug_name": 200,
                "description": 5000,
                "manufacturer": 100,
            },
            "min_length": {
                "drug_name": 1,
                "description": 10,
            },
            "forbidden_chars": ["\x00", "\x01", "\x02"],
        }

    def _detect_text_length_anomaly(
        self,
        text: str,
        min_length: int = None,
        max_length: int = None
    ) -> Tuple[bool, Optional[str]]:
        """
        检测文本长度异常。

        Args:
            text: 待检测的文本
            min_length: 最小长度
            max_length: 最大长度

        Returns:
            (是否异常, 异常类型描述)
        """
        if text is None:
            return True, "空文本"

        text_len = len(str(text))

        if min_length is not None and text_len < min_length:
            return True, f"文本长度低于最小值 {min_length}"

        if max_length is not None and text_len > max_length:
            return True, f"文本长度超过最大值 {max_length}"

        return False, None

    def _detect_special_character_anomaly(
        self,
        text: str,
        forbidden_chars: List[str] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        检测特殊字符异常。

        Args:
            text: 待检测的文本
            forbidden_chars: 禁止的字符列表

        Returns:
            (是否异常, 异常类型描述)
        """
        if forbidden_chars is None:
            forbidden_chars = ["\x00", "\x01", "\x02", "\x03", "\x04"]

        if text is None:
            return True, "空文本"

        for char in forbidden_chars:
            if char in str(text):
                return True, f"包含禁止的特殊字符"

        return False, None

    def _detect_encoding_anomaly(
        self,
        text: str
    ) -> Tuple[bool, Optional[str]]:
        """
        检测编码异常。

        Args:
            text: 待检测的文本

        Returns:
            (是否异常, 异常类型描述)
        """
        if text is None:
            return True, "空文本"

        try:
            text.encode("utf-8").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            return True, "编码异常"

        replacement_chars = ["�", "\ufffd"]
        for char in replacement_chars:
            if char in str(text):
                return True, "包含替换字符，可能存在编码问题"

        return False, None

    def test_text_length_anomaly(self, text_rules: Dict[str, Any]) -> None:
        """测试文本长度异常"""
        max_lengths = text_rules["max_length"]
        min_lengths = text_rules["min_length"]

        test_cases = [
            ("drug_name", "阿托伐他汀钙片", False, None),
            ("drug_name", "", True, f"文本长度低于最小值 {min_lengths['drug_name']}"),
            ("drug_name", "A" * 250, True, f"文本长度超过最大值 {max_lengths['drug_name']}"),
            ("description", "这是一个有效的药品描述信息", False, None),
            ("description", "短", True, f"文本长度低于最小值 {min_lengths['description']}"),
        ]

        for field, text, expected_anomaly, expected_type in test_cases:
            min_len = min_lengths.get(field)
            max_len = max_lengths.get(field)
            is_anomaly, anomaly_type = self._detect_text_length_anomaly(
                text, min_len, max_len
            )
            assert is_anomaly == expected_anomaly, \
                f"字段 {field} 的文本 '{text[:20]}...' 长度检测结果应为 {expected_anomaly}"
            if expected_anomaly:
                assert anomaly_type == expected_type

    def test_special_character_anomaly(self, text_rules: Dict[str, Any]) -> None:
        """测试特殊字符异常"""
        forbidden_chars = text_rules["forbidden_chars"]

        valid_texts = [
            "正常药品名称",
            "Drug Name (Brand)",
            "药品-规格/剂型",
        ]

        invalid_texts = [
            "药品\x00名称",
            "Drug\x01Name",
            "测试\x02文本",
        ]

        for text in valid_texts:
            is_anomaly, _ = self._detect_special_character_anomaly(
                text, forbidden_chars
            )
            assert is_anomaly is False, f"文本 '{text}' 不应包含特殊字符异常"

        for text in invalid_texts:
            is_anomaly, _ = self._detect_special_character_anomaly(
                text, forbidden_chars
            )
            assert is_anomaly is True, f"文本 '{repr(text)}' 应包含特殊字符异常"

    def test_encoding_anomaly(self) -> None:
        """测试编码异常"""
        valid_texts = [
            "正常中文文本",
            "Normal English Text",
            "混合 Mixed 文本 123",
            "特殊字符：© ® ™",
        ]

        for text in valid_texts:
            is_anomaly, _ = self._detect_encoding_anomaly(text)
            assert is_anomaly is False, f"文本 '{text}' 不应有编码异常"

        invalid_texts = [
            "包含替换字符�的文本",
            "文本\ufffd有问题",
        ]

        for text in invalid_texts:
            is_anomaly, _ = self._detect_encoding_anomaly(text)
            assert is_anomaly is True, f"文本 '{text}' 应有编码异常"


# ════════════════════════════════════════════════════════════════════
# 异常处理机制测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
class TestAnomalyHandling:
    """异常处理机制测试类"""

    @pytest.fixture
    def anomaly_logger(self, tmp_path) -> logging.Logger:
        """异常日志记录器"""
        logger = logging.getLogger("anomaly_test")
        logger.setLevel(logging.WARNING)

        log_file = tmp_path / "anomaly.log"
        handler = logging.FileHandler(str(log_file), encoding="utf-8")
        handler.setLevel(logging.WARNING)
        formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

        return logger

    @pytest.fixture
    def anomaly_records(self) -> List[Dict[str, Any]]:
        """异常记录列表"""
        return []

    def _log_anomaly(
        self,
        logger: logging.Logger,
        record: Dict[str, Any],
        anomaly_type: str,
        field: str,
        value: Any
    ) -> None:
        """
        记录异常日志。

        Args:
            logger: 日志记录器
            record: 数据记录
            anomaly_type: 异常类型
            field: 异常字段
            value: 异常值
        """
        logger.warning(
            f"异常检测 - 类型: {anomaly_type}, 字段: {field}, "
            f"值: {str(value)[:50]}, 记录: {str(record)[:100]}"
        )

    def _mark_anomaly(
        self,
        record: Dict[str, Any],
        field: str,
        anomaly_type: str
    ) -> Dict[str, Any]:
        """
        标记异常数据。

        Args:
            record: 数据记录
            field: 异常字段
            anomaly_type: 异常类型

        Returns:
            标记后的记录
        """
        marked_record = record.copy()
        if "_anomalies" not in marked_record:
            marked_record["_anomalies"] = []
        marked_record["_anomalies"].append({
            "field": field,
            "type": anomaly_type,
            "timestamp": datetime.now().isoformat()
        })
        return marked_record

    def _process_with_anomaly_handling(
        self,
        records: List[Dict[str, Any]],
        validation_func: callable
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        处理数据并处理异常。

        Args:
            records: 数据记录列表
            validation_func: 验证函数

        Returns:
            (正常记录列表, 异常记录列表)
        """
        normal_records = []
        anomaly_records = []

        for record in records:
            is_valid, anomaly_type = validation_func(record)
            if is_valid:
                normal_records.append(record)
            else:
                marked_record = self._mark_anomaly(
                    record, "validated_field", anomaly_type
                )
                anomaly_records.append(marked_record)

        return normal_records, anomaly_records

    def test_anomaly_logging(self, anomaly_logger: logging.Logger) -> None:
        """测试异常日志记录"""
        test_record = {
            "drug_name": "测试药品",
            "price": -100
        }

        self._log_anomaly(
            anomaly_logger,
            test_record,
            "负值异常",
            "price",
            -100
        )

        for handler in anomaly_logger.handlers:
            if isinstance(handler, logging.FileHandler):
                handler.flush()

        assert anomaly_logger.handlers[0].baseFilename is not None

    def test_anomaly_marking(self) -> None:
        """测试异常数据标记"""
        test_record = {
            "drug_name": "测试药品",
            "price": -100
        }

        marked_record = self._mark_anomaly(
            test_record,
            "price",
            "负值异常"
        )

        assert "_anomalies" in marked_record
        assert len(marked_record["_anomalies"]) == 1
        assert marked_record["_anomalies"][0]["field"] == "price"
        assert marked_record["_anomalies"][0]["type"] == "负值异常"
        assert "timestamp" in marked_record["_anomalies"][0]

        assert marked_record["drug_name"] == "测试药品"
        assert marked_record["price"] == -100

    def test_anomaly_not_blocking(self) -> None:
        """测试异常不影响正常数据处理"""
        test_records = [
            {"drug_name": "正常药品1", "price": 100},
            {"drug_name": "异常药品", "price": -100},
            {"drug_name": "正常药品2", "price": 200},
            {"drug_name": "异常药品2", "price": 0},
            {"drug_name": "正常药品3", "price": 300},
        ]

        def validate_price(record: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
            price = record.get("price")
            if price is None:
                return False, "空值"
            if price <= 0:
                return False, "非正值"
            return True, None

        normal_records, anomaly_records = self._process_with_anomaly_handling(
            test_records, validate_price
        )

        assert len(normal_records) == 3, "应有 3 条正常记录"
        assert len(anomaly_records) == 2, "应有 2 条异常记录"

        normal_names = [r["drug_name"] for r in normal_records]
        assert "正常药品1" in normal_names
        assert "正常药品2" in normal_names
        assert "正常药品3" in normal_names

        anomaly_names = [r["drug_name"] for r in anomaly_records]
        assert "异常药品" in anomaly_names
        assert "异常药品2" in anomaly_names

    def test_multiple_anomalies_in_one_record(self) -> None:
        """测试单条记录中多个异常"""
        test_record = {
            "drug_name": "测试药品",
            "price": -100,
            "email": "invalid-email"
        }

        marked_record = self._mark_anomaly(test_record, "price", "负值异常")
        marked_record = self._mark_anomaly(marked_record, "email", "格式异常")

        assert len(marked_record["_anomalies"]) == 2
        anomaly_fields = [a["field"] for a in marked_record["_anomalies"]]
        assert "price" in anomaly_fields
        assert "email" in anomaly_fields


# ════════════════════════════════════════════════════════════════════
# 异常检测综合测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.anomaly
@pytest.mark.quality
@pytest.mark.integration
class TestAnomalyDetectionIntegration:
    """异常检测综合测试类"""

    @pytest.fixture
    def sample_records(self) -> List[Dict[str, Any]]:
        """示例数据记录"""
        return [
            {
                "drug_name": "阿托伐他汀钙片",
                "price": 35.5,
                "approval_date": "2024-01-15",
                "manufacturer_email": "contact@pfizer.com",
                "ndc": "0091-1234-01",
                "application_number": "NDA 123456"
            },
            {
                "drug_name": "测试药品",
                "price": -10,
                "approval_date": "2050-01-01",
                "manufacturer_email": "invalid-email",
                "ndc": "invalid-ndc",
                "application_number": "INVALID"
            },
            {
                "drug_name": "",
                "price": 0,
                "approval_date": "1850-01-01",
                "manufacturer_email": "",
                "ndc": "",
                "application_number": ""
            },
            {
                "drug_name": "正常药品",
                "price": 100,
                "approval_date": "2023-06-15",
                "manufacturer_email": "test@example.com",
                "ndc": "1234-5678-90",
                "application_number": "ANDA 789012"
            }
        ]

    def _detect_all_anomalies(
        self,
        record: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        检测记录中的所有异常。

        Args:
            record: 数据记录

        Returns:
            异常列表
        """
        anomalies = []

        if not record.get("drug_name"):
            anomalies.append({"field": "drug_name", "type": "空值"})

        price = record.get("price")
        if price is None:
            anomalies.append({"field": "price", "type": "空值"})
        elif price <= 0:
            anomalies.append({"field": "price", "type": "非正值"})

        approval_date = record.get("approval_date")
        if approval_date:
            try:
                date = datetime.strptime(approval_date, "%Y-%m-%d")
                if date.year < 1900:
                    anomalies.append({"field": "approval_date", "type": "日期过早"})
                if date > datetime.now() + timedelta(days=365):
                    anomalies.append({"field": "approval_date", "type": "未来日期"})
            except ValueError:
                anomalies.append({"field": "approval_date", "type": "无效日期格式"})

        email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        email = record.get("manufacturer_email")
        if email and not re.match(email_pattern, email):
            anomalies.append({"field": "manufacturer_email", "type": "格式异常"})

        ndc_pattern = r"^\d{4,5}-\d{3,4}-\d{1,2}$"
        ndc = record.get("ndc")
        if ndc and not re.match(ndc_pattern, ndc):
            anomalies.append({"field": "ndc", "type": "格式异常"})

        app_pattern = r"^(NDA|ANDA|BLA)\s*\d+$"
        app_num = record.get("application_number")
        if app_num and not re.match(app_pattern, app_num, re.IGNORECASE):
            anomalies.append({"field": "application_number", "type": "格式异常"})

        return anomalies

    def test_comprehensive_anomaly_detection(
        self,
        sample_records: List[Dict[str, Any]]
    ) -> None:
        """测试综合异常检测"""
        results = []
        for record in sample_records:
            anomalies = self._detect_all_anomalies(record)
            results.append({
                "record": record,
                "anomalies": anomalies,
                "anomaly_count": len(anomalies)
            })

        assert results[0]["anomaly_count"] == 0, "第一条记录应无异常"

        assert results[1]["anomaly_count"] >= 3, "第二条记录应有多处异常"
        anomaly_fields = [a["field"] for a in results[1]["anomalies"]]
        assert "price" in anomaly_fields
        assert "manufacturer_email" in anomaly_fields

        assert results[2]["anomaly_count"] >= 3, "第三条记录应有多处异常"

        assert results[3]["anomaly_count"] == 0, "第四条记录应无异常"

    def test_anomaly_detection_with_quality_metrics(
        self,
        sample_records: List[Dict[str, Any]]
    ) -> None:
        """测试异常检测与质量评估器结合"""
        accuracy_metric = AccuracyMetric(threshold=0.80)

        format_rules = {
            "manufacturer_email": "email",
            "ndc": "ndc",
            "application_number": "application_number"
        }

        evaluation_data = {
            "records": sample_records,
            "format_rules": format_rules
        }

        result = accuracy_metric.evaluate(evaluation_data)

        assert result["status"] == "success"
        assert result["accuracy_rate"] < 1.0, "准确率应低于 100%（存在异常数据）"
        assert len(result.get("invalid_details", {})) > 0, "应检测到无效数据"

    def test_anomaly_detection_with_validity_metric(
        self,
        sample_records: List[Dict[str, Any]]
    ) -> None:
        """测试异常检测与有效性评估器结合"""
        validity_metric = ValidityMetric(threshold=0.80)

        rules = [
            {
                "field": "price",
                "rule_type": "range",
                "params": {"min": 0.01, "max": 100000}
            },
            {
                "field": "drug_name",
                "rule_type": "not_empty",
                "params": {}
            }
        ]

        evaluation_data = {
            "records": sample_records,
            "rules": rules
        }

        result = validity_metric.evaluate(evaluation_data)

        assert result["status"] == "success"
        assert result["validity_rate"] < 1.0, "有效性应低于 100%（存在异常数据）"
        assert len(result.get("violations", [])) > 0, "应检测到违规数据"
