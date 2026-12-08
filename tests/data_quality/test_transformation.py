"""
tests/data_quality/test_transformation.py
=========================================
数据转换质量测试

测试覆盖：
- 字段映射测试
- 数据类型转换测试
- 数据标准化测试
- 数据清洗测试

每个测试类验证：
- 字段正确映射
- 数据类型正确转换
- 数据标准化一致性
- 数据清洗有效性
"""

import pytest
from typing import Dict, Any, List, Optional
from datetime import datetime
import re

from tests.data_quality.quality_metrics import AccuracyMetric, ValidityMetric


# ════════════════════════════════════════════════════════════════════
# 字段映射测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.transformation
class TestFieldMapping:
    """字段映射测试类"""

    @pytest.fixture
    def source_data(self) -> Dict[str, Any]:
        """原始数据源"""
        return {
            "drug_name_en": "Atorvastatin Calcium",
            "drug_name_cn": "阿托伐他汀钙",
            "dosage_form_code": "tab",
            "spec": "10mg",
            "manufacturer_name": "Pfizer Inc.",
            "approval_dt": "2024-01-15",
            "status_code": "approved"
        }

    @pytest.fixture
    def field_mapping_rules(self) -> Dict[str, str]:
        """字段映射规则"""
        return {
            "drug_name_en": "drug_name",
            "drug_name_cn": "drug_name_cn",
            "dosage_form_code": "dosage_form",
            "spec": "specification",
            "manufacturer_name": "manufacturer",
            "approval_dt": "approval_date",
            "status_code": "status"
        }

    def _apply_field_mapping(
        self,
        source: Dict[str, Any],
        mapping_rules: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        应用字段映射。

        Args:
            source: 原始数据
            mapping_rules: 映射规则

        Returns:
            映射后的数据
        """
        result = {}
        for source_field, target_field in mapping_rules.items():
            if source_field in source:
                result[target_field] = source[source_field]
        return result

    def test_drug_name_mapping(self, source_data: Dict[str, Any]) -> None:
        """测试药品名称字段映射正确"""
        mapping_rules = {
            "drug_name_en": "drug_name",
            "drug_name_cn": "drug_name_cn"
        }

        result = self._apply_field_mapping(source_data, mapping_rules)

        assert "drug_name" in result
        assert result["drug_name"] == "Atorvastatin Calcium"
        assert "drug_name_cn" in result
        assert result["drug_name_cn"] == "阿托伐他汀钙"

    def test_dosage_form_mapping(self, source_data: Dict[str, Any]) -> None:
        """测试剂型字段映射正确"""
        mapping_rules = {"dosage_form_code": "dosage_form"}

        result = self._apply_field_mapping(source_data, mapping_rules)

        assert "dosage_form" in result
        assert result["dosage_form"] == "tab"

    def test_specification_mapping(self, source_data: Dict[str, Any]) -> None:
        """测试规格字段映射正确"""
        mapping_rules = {"spec": "specification"}

        result = self._apply_field_mapping(source_data, mapping_rules)

        assert "specification" in result
        assert result["specification"] == "10mg"

    def test_manufacturer_mapping(self, source_data: Dict[str, Any]) -> None:
        """测试生产企业字段映射正确"""
        mapping_rules = {"manufacturer_name": "manufacturer"}

        result = self._apply_field_mapping(source_data, mapping_rules)

        assert "manufacturer" in result
        assert result["manufacturer"] == "Pfizer Inc."

    def test_approval_date_mapping(self, source_data: Dict[str, Any]) -> None:
        """测试批准日期字段映射正确"""
        mapping_rules = {"approval_dt": "approval_date"}

        result = self._apply_field_mapping(source_data, mapping_rules)

        assert "approval_date" in result
        assert result["approval_date"] == "2024-01-15"

    def test_all_fields_mapped(
        self,
        source_data: Dict[str, Any],
        field_mapping_rules: Dict[str, str]
    ) -> None:
        """测试所有字段正确映射，无丢失"""
        result = self._apply_field_mapping(source_data, field_mapping_rules)

        assert len(result) == len(field_mapping_rules)

        expected_fields = set(field_mapping_rules.values())
        actual_fields = set(result.keys())
        assert expected_fields == actual_fields

        for target_field in expected_fields:
            assert target_field in result
            assert result[target_field] is not None


# ════════════════════════════════════════════════════════════════════
# 数据类型转换测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.transformation
class TestDataTypeConversion:
    """数据类型转换测试类"""

    def _convert_date(self, date_str: str) -> Optional[str]:
        """
        转换日期格式为 YYYY-MM-DD。

        Args:
            date_str: 原始日期字符串

        Returns:
            标准化后的日期字符串
        """
        if not date_str:
            return None

        date_formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%Y年%m月%d日",
            "%d-%m-%Y",
            "%m-%d-%Y",
            "%Y.%m.%d",
            "%d.%m.%Y",
        ]

        for fmt in date_formats:
            try:
                dt = datetime.strptime(date_str.strip(), fmt)
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                continue

        return None

    def _convert_numeric(self, value: Any) -> Optional[float]:
        """
        转换数值类型。

        Args:
            value: 原始值

        Returns:
            转换后的数值
        """
        if value is None:
            return None

        if isinstance(value, (int, float)):
            return float(value)

        if isinstance(value, str):
            cleaned = value.strip().replace(",", "").replace(" ", "")
            if cleaned == "":
                return None
            try:
                return float(cleaned)
            except ValueError:
                return None

        return None

    def _convert_string(self, value: Any) -> Optional[str]:
        """
        转换字符串类型。

        Args:
            value: 原始值

        Returns:
            转换后的字符串
        """
        if value is None:
            return None

        if isinstance(value, str):
            return value.strip()

        return str(value)

    def _convert_boolean(self, value: Any) -> Optional[bool]:
        """
        转换布尔类型。

        Args:
            value: 原始值

        Returns:
            转换后的布尔值
        """
        if value is None:
            return None

        if isinstance(value, bool):
            return value

        if isinstance(value, str):
            lower_val = value.strip().lower()
            if lower_val in ("true", "1", "yes", "是", "y"):
                return True
            if lower_val in ("false", "0", "no", "否", "n"):
                return False

        if isinstance(value, (int, float)):
            return bool(value)

        return None

    def test_date_conversion(self) -> None:
        """测试日期格式转换（各种格式 → YYYY-MM-DD）"""
        test_cases = [
            ("2024-01-15", "2024-01-15"),
            ("2024/01/15", "2024-01-15"),
            ("15/01/2024", "2024-01-15"),
            ("01/15/2024", "2024-01-15"),
            ("2024年01月15日", "2024-01-15"),
            ("15-01-2024", "2024-01-15"),
            ("01-15-2024", "2024-01-15"),
            ("2024.01.15", "2024-01-15"),
        ]

        for input_date, expected_output in test_cases:
            result = self._convert_date(input_date)
            assert result == expected_output, f"日期转换失败: {input_date} -> {result}"

    def test_numeric_conversion(self) -> None:
        """测试数值类型转换"""
        test_cases = [
            ("10.5", 10.5),
            ("1,234.56", 1234.56),
            (123, 123.0),
            (45.67, 45.67),
            (" 100 ", 100.0),
        ]

        for input_val, expected_val in test_cases:
            result = self._convert_numeric(input_val)
            assert result == expected_val, f"数值转换失败: {input_val} -> {result}"

    def test_string_conversion(self) -> None:
        """测试字符串类型转换"""
        test_cases = [
            ("  hello  ", "hello"),
            (123, "123"),
            (45.67, "45.67"),
            ("already trimmed", "already trimmed"),
        ]

        for input_val, expected_val in test_cases:
            result = self._convert_string(input_val)
            assert result == expected_val, f"字符串转换失败: {input_val} -> {result}"

    def test_boolean_conversion(self) -> None:
        """测试布尔类型转换"""
        test_cases = [
            ("true", True),
            ("True", True),
            ("TRUE", True),
            ("1", True),
            ("yes", True),
            ("是", True),
            ("false", False),
            ("False", False),
            ("FALSE", False),
            ("0", False),
            ("no", False),
            ("否", False),
            (True, True),
            (False, False),
            (1, True),
            (0, False),
        ]

        for input_val, expected_val in test_cases:
            result = self._convert_boolean(input_val)
            assert result == expected_val, f"布尔转换失败: {input_val} -> {result}"

    def test_null_handling(self) -> None:
        """测试空值处理"""
        assert self._convert_date(None) is None
        assert self._convert_date("") is None
        assert self._convert_numeric(None) is None
        assert self._convert_numeric("") is None
        assert self._convert_string(None) is None
        assert self._convert_boolean(None) is None


# ════════════════════════════════════════════════════════════════════
# 数据标准化测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.transformation
class TestDataStandardization:
    """数据标准化测试类"""

    @pytest.fixture
    def dosage_form_mapping(self) -> Dict[str, str]:
        """剂型标准化映射"""
        return {
            "tab": "片剂",
            "tablet": "片剂",
            "tablets": "片剂",
            "cap": "胶囊剂",
            "capsule": "胶囊剂",
            "capsules": "胶囊剂",
            "inj": "注射剂",
            "injection": "注射剂",
            "sol": "口服溶液",
            "solution": "口服溶液",
            "syrup": "糖浆剂",
            "sus": "混悬剂",
            "suspension": "混悬剂",
            "ointment": "软膏剂",
            "cream": "乳膏剂",
            "gel": "凝胶剂",
            "patch": "贴剂",
            "spray": "喷雾剂",
            "drops": "滴眼剂",
            "powder": "粉剂",
            "granules": "颗粒剂",
        }

    @pytest.fixture
    def unit_mapping(self) -> Dict[str, str]:
        """单位标准化映射"""
        return {
            "mg": "mg",
            "milligram": "mg",
            "milligrams": "mg",
            "g": "g",
            "gram": "g",
            "grams": "g",
            "ml": "ml",
            "milliliter": "ml",
            "milliliters": "ml",
            "l": "L",
            "liter": "L",
            "liters": "L",
            "iu": "IU",
            "units": "U",
            "u": "U",
            "%": "%",
            "w/w": "%(w/w)",
            "w/v": "%(w/v)",
        }

    @pytest.fixture
    def country_mapping(self) -> Dict[str, str]:
        """国家名称标准化映射"""
        return {
            "cn": "中国",
            "china": "中国",
            "中国": "中国",
            "us": "美国",
            "usa": "美国",
            "united states": "美国",
            "美国": "美国",
            "uk": "英国",
            "united kingdom": "英国",
            "英国": "英国",
            "jp": "日本",
            "japan": "日本",
            "日本": "日本",
            "de": "德国",
            "germany": "德国",
            "德国": "德国",
            "fr": "法国",
            "france": "法国",
            "法国": "法国",
        }

    def _normalize_dosage_form(
        self,
        form: str,
        mapping: Dict[str, str]
    ) -> str:
        """
        标准化剂型名称。

        Args:
            form: 原始剂型名称
            mapping: 映射规则

        Returns:
            标准化后的剂型名称
        """
        if not form:
            return form

        lower_form = form.strip().lower()
        return mapping.get(lower_form, form)

    def _normalize_specification(self, spec: str) -> str:
        """
        标准化规格单位。

        Args:
            spec: 原始规格字符串

        Returns:
            标准化后的规格字符串
        """
        if not spec:
            return spec

        spec = spec.strip()

        patterns = [
            (r"(\d+(?:\.\d+)?)\s*mg", r"\1 mg"),
            (r"(\d+(?:\.\d+)?)\s*g\b", r"\1 g"),
            (r"(\d+(?:\.\d+)?)\s*ml", r"\1 ml"),
            (r"(\d+(?:\.\d+)?)\s*IU", r"\1 IU"),
            (r"(\d+(?:\.\d+)?)\s*%", r"\1%"),
        ]

        for pattern, replacement in patterns:
            spec = re.sub(pattern, replacement, spec, flags=re.IGNORECASE)

        return spec

    def _normalize_company_name(self, name: str) -> str:
        """
        标准化企业名称。

        Args:
            name: 原始企业名称

        Returns:
            标准化后的企业名称
        """
        if not name:
            return name

        name = name.strip()

        suffixes = [
            ("Inc.", "Inc."),
            ("Inc", "Inc."),
            ("Co., Ltd.", "Co., Ltd."),
            ("Co. Ltd.", "Co., Ltd."),
            ("Co Ltd", "Co., Ltd."),
            ("Ltd.", "Ltd."),
            ("Ltd", "Ltd."),
            ("Corp.", "Corp."),
            ("Corp", "Corp."),
            ("GmbH", "GmbH"),
            ("AG", "AG"),
            ("S.A.", "S.A."),
            ("LLC", "LLC"),
        ]

        for old_suffix, new_suffix in suffixes:
            if name.endswith(old_suffix) and not name.endswith(new_suffix):
                name = name[:-len(old_suffix)] + new_suffix
                break

        return name

    def _normalize_country_name(
        self,
        country: str,
        mapping: Dict[str, str]
    ) -> str:
        """
        标准化国家名称。

        Args:
            country: 原始国家名称
            mapping: 映射规则

        Returns:
            标准化后的国家名称
        """
        if not country:
            return country

        lower_country = country.strip().lower()
        return mapping.get(lower_country, country)

    def test_dosage_form_normalization(
        self,
        dosage_form_mapping: Dict[str, str]
    ) -> None:
        """测试剂型名称标准化（如 'tab' → '片剂'）"""
        test_cases = [
            ("tab", "片剂"),
            ("tablet", "片剂"),
            ("TABLET", "片剂"),
            ("cap", "胶囊剂"),
            ("capsule", "胶囊剂"),
            ("inj", "注射剂"),
            ("injection", "注射剂"),
            ("syrup", "糖浆剂"),
            ("granules", "颗粒剂"),
        ]

        for input_form, expected_form in test_cases:
            result = self._normalize_dosage_form(input_form, dosage_form_mapping)
            assert result == expected_form, f"剂型标准化失败: {input_form} -> {result}"

    def test_specification_normalization(self) -> None:
        """测试规格单位标准化（如 'mg' → 'mg'）"""
        test_cases = [
            ("10mg", "10 mg"),
            ("10 mg", "10 mg"),
            ("10MG", "10 mg"),
            ("0.5g", "0.5 g"),
            ("100ml", "100 ml"),
            ("500IU", "500 IU"),
            ("5%", "5%"),
            ("10 mg/片", "10 mg/片"),
        ]

        for input_spec, expected_spec in test_cases:
            result = self._normalize_specification(input_spec)
            assert result == expected_spec, f"规格标准化失败: {input_spec} -> {result}"

    def test_company_name_normalization(self) -> None:
        """测试企业名称标准化"""
        test_cases = [
            ("Pfizer Inc", "Pfizer Inc."),
            ("Pfizer Inc.", "Pfizer Inc."),
            ("Test Co Ltd", "Test Co., Ltd."),
            ("Test Co., Ltd.", "Test Co., Ltd."),
            ("Pharma Ltd", "Pharma Ltd."),
            ("Pharma Ltd.", "Pharma Ltd."),
            ("Bio Corp", "Bio Corp."),
            ("Tech GmbH", "Tech GmbH"),
        ]

        for input_name, expected_name in test_cases:
            result = self._normalize_company_name(input_name)
            assert result == expected_name, f"企业名称标准化失败: {input_name} -> {result}"

    def test_country_name_normalization(
        self,
        country_mapping: Dict[str, str]
    ) -> None:
        """测试国家名称标准化"""
        test_cases = [
            ("cn", "中国"),
            ("CN", "中国"),
            ("china", "中国"),
            ("中国", "中国"),
            ("us", "美国"),
            ("USA", "美国"),
            ("united states", "美国"),
            ("jp", "日本"),
            ("japan", "日本"),
            ("uk", "英国"),
        ]

        for input_country, expected_country in test_cases:
            result = self._normalize_country_name(input_country, country_mapping)
            assert result == expected_country, f"国家名称标准化失败: {input_country} -> {result}"


# ════════════════════════════════════════════════════════════════════
# 数据清洗测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.transformation
class TestDataCleansing:
    """数据清洗测试类"""

    def _remove_special_characters(self, text: str) -> str:
        """
        移除特殊字符。

        Args:
            text: 原始文本

        Returns:
            清洗后的文本
        """
        if not text:
            return text

        cleaned = re.sub(r'[^\w\s\u4e00-\u9fff\-\.\/\(\)（）]', '', text)
        return cleaned.strip()

    def _normalize_whitespace(self, text: str) -> str:
        """
        规范化空白字符。

        Args:
            text: 原始文本

        Returns:
            清洗后的文本
        """
        if not text:
            return text

        cleaned = re.sub(r'\s+', ' ', text)
        return cleaned.strip()

    def _remove_duplicates(
        self,
        records: List[Dict[str, Any]],
        key_fields: List[str]
    ) -> List[Dict[str, Any]]:
        """
        移除重复数据。

        Args:
            records: 数据记录列表
            key_fields: 用于判断重复的关键字段

        Returns:
            去重后的记录列表
        """
        seen = set()
        unique_records = []

        for record in records:
            key_parts = []
            for field in key_fields:
                value = record.get(field)
                if value is not None:
                    key_parts.append(str(value).strip().lower())

            key = "|".join(key_parts)

            if key not in seen:
                seen.add(key)
                unique_records.append(record)

        return unique_records

    def _handle_invalid_value(
        self,
        value: Any,
        field_type: str,
        default: Any = None
    ) -> Any:
        """
        处理无效值。

        Args:
            value: 原始值
            field_type: 字段类型
            default: 默认值

        Returns:
            处理后的值
        """
        if value is None:
            return default

        if field_type == "string":
            if isinstance(value, str):
                cleaned = value.strip()
                return cleaned if cleaned else default
            return str(value)

        if field_type == "numeric":
            if isinstance(value, (int, float)):
                return value
            if isinstance(value, str):
                try:
                    cleaned = value.strip().replace(",", "")
                    return float(cleaned) if cleaned else default
                except ValueError:
                    return default
            return default

        if field_type == "date":
            if isinstance(value, str):
                try:
                    datetime.strptime(value.strip(), "%Y-%m-%d")
                    return value.strip()
                except ValueError:
                    return default
            return default

        return value

    def test_special_character_handling(self) -> None:
        """测试特殊字符处理"""
        test_cases = [
            ("药品@名称#", "药品名称"),
            ("Test*Drug!", "TestDrug"),
            ("阿托伐他汀-钙片", "阿托伐他汀-钙片"),
            ("Drug (Brand)", "Drug (Brand)"),
            ("药品（商品名）", "药品（商品名）"),
            ("Test/Drug", "Test/Drug"),
        ]

        for input_text, expected_text in test_cases:
            result = self._remove_special_characters(input_text)
            assert result == expected_text, f"特殊字符处理失败: {input_text} -> {result}"

    def test_whitespace_handling(self) -> None:
        """测试空白字符处理"""
        test_cases = [
            ("  hello  world  ", "hello world"),
            ("药品\t名称\n测试", "药品 名称 测试"),
            ("multiple   spaces", "multiple spaces"),
            ("no_extra_space", "no_extra_space"),
        ]

        for input_text, expected_text in test_cases:
            result = self._normalize_whitespace(input_text)
            assert result == expected_text, f"空白字符处理失败: {input_text} -> {result}"

    def test_duplicate_removal(self) -> None:
        """测试重复数据移除"""
        records = [
            {"drug_name": "阿托伐他汀", "specification": "10mg"},
            {"drug_name": "阿托伐他汀", "specification": "10mg"},
            {"drug_name": "阿托伐他汀", "specification": "20mg"},
            {"drug_name": "阿托伐他汀", "specification": "10mg"},
            {"drug_name": "二甲双胍", "specification": "500mg"},
        ]

        key_fields = ["drug_name", "specification"]
        result = self._remove_duplicates(records, key_fields)

        assert len(result) == 3

        unique_keys = set()
        for record in result:
            key = f"{record['drug_name']}|{record['specification']}"
            unique_keys.add(key)

        assert len(unique_keys) == 3

    def test_invalid_value_handling(self) -> None:
        """测试无效值处理"""
        assert self._handle_invalid_value(None, "string", "default") == "default"
        assert self._handle_invalid_value("", "string", "default") == "default"
        assert self._handle_invalid_value("  ", "string", "default") == "default"
        assert self._handle_invalid_value("valid", "string", "default") == "valid"

        assert self._handle_invalid_value(None, "numeric", 0) == 0
        assert self._handle_invalid_value("invalid", "numeric", 0) == 0
        assert self._handle_invalid_value("123", "numeric", 0) == 123.0
        assert self._handle_invalid_value("1,234.56", "numeric", 0) == 1234.56

        assert self._handle_invalid_value(None, "date", "1970-01-01") == "1970-01-01"
        assert self._handle_invalid_value("invalid", "date", "1970-01-01") == "1970-01-01"
        assert self._handle_invalid_value("2024-01-15", "date", "1970-01-01") == "2024-01-15"


# ════════════════════════════════════════════════════════════════════
# 数据转换综合测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.transformation
@pytest.mark.integration
class TestTransformationIntegration:
    """数据转换综合测试类"""

    @pytest.fixture
    def raw_source_data(self) -> List[Dict[str, Any]]:
        """原始数据源列表"""
        return [
            {
                "drug_name_en": "Atorvastatin",
                "dosage_form_code": "tab",
                "spec": "10mg",
                "manufacturer_name": "Pfizer Inc",
                "approval_dt": "2024/01/15",
                "is_prescription": "yes",
                "price": "  15.50  "
            },
            {
                "drug_name_en": "Metformin",
                "dosage_form_code": "tab",
                "spec": "500mg",
                "manufacturer_name": "Test Co Ltd",
                "approval_dt": "2023-06-20",
                "is_prescription": "true",
                "price": "5.00"
            },
            {
                "drug_name_en": "Metformin",
                "dosage_form_code": "tab",
                "spec": "500mg",
                "manufacturer_name": "Test Co Ltd",
                "approval_dt": "2023-06-20",
                "is_prescription": "true",
                "price": "5.00"
            }
        ]

    def test_full_transformation_pipeline(
        self,
        raw_source_data: List[Dict[str, Any]]
    ) -> None:
        """测试完整数据转换流程"""
        field_mapping = {
            "drug_name_en": "drug_name",
            "dosage_form_code": "dosage_form",
            "spec": "specification",
            "manufacturer_name": "manufacturer",
            "approval_dt": "approval_date",
            "is_prescription": "prescription_required",
            "price": "price"
        }

        dosage_form_mapping = {
            "tab": "片剂",
            "cap": "胶囊剂"
        }

        transformed_records = []

        for record in raw_source_data:
            transformed = {}

            for source_field, target_field in field_mapping.items():
                if source_field in record:
                    transformed[target_field] = record[source_field]

            if "dosage_form" in transformed:
                lower_form = transformed["dosage_form"].lower()
                transformed["dosage_form"] = dosage_form_mapping.get(
                    lower_form,
                    transformed["dosage_form"]
                )

            if "approval_date" in transformed:
                date_str = transformed["approval_date"]
                for fmt in ["%Y/%m/%d", "%Y-%m-%d"]:
                    try:
                        dt = datetime.strptime(date_str, fmt)
                        transformed["approval_date"] = dt.strftime("%Y-%m-%d")
                        break
                    except ValueError:
                        continue

            if "prescription_required" in transformed:
                val = str(transformed["prescription_required"]).lower()
                transformed["prescription_required"] = val in ("true", "yes", "1")

            if "price" in transformed:
                try:
                    transformed["price"] = float(
                        str(transformed["price"]).strip().replace(",", "")
                    )
                except ValueError:
                    transformed["price"] = None

            if "specification" in transformed:
                spec = transformed["specification"]
                spec = re.sub(r"(\d+)\s*mg", r"\1 mg", spec, flags=re.IGNORECASE)
                transformed["specification"] = spec

            if "manufacturer" in transformed:
                name = transformed["manufacturer"]
                if name.endswith(" Inc") and not name.endswith(" Inc."):
                    name = name + "."
                if name.endswith(" Co Ltd"):
                    name = name.replace(" Co Ltd", " Co., Ltd.")
                transformed["manufacturer"] = name

            transformed_records.append(transformed)

        seen = set()
        unique_records = []
        for record in transformed_records:
            key = f"{record.get('drug_name')}|{record.get('specification')}"
            if key not in seen:
                seen.add(key)
                unique_records.append(record)

        assert len(unique_records) == 2

        first_record = unique_records[0]
        assert first_record["drug_name"] == "Atorvastatin"
        assert first_record["dosage_form"] == "片剂"
        assert first_record["specification"] == "10 mg"
        assert first_record["manufacturer"] == "Pfizer Inc."
        assert first_record["approval_date"] == "2024-01-15"
        assert first_record["prescription_required"] is True
        assert first_record["price"] == 15.5

    def test_transformation_with_accuracy_validation(
        self,
        raw_source_data: List[Dict[str, Any]]
    ) -> None:
        """测试数据转换后的准确性验证"""
        transformed_records = [
            {
                "drug_name": "Atorvastatin",
                "approval_date": "2024-01-15",
                "price": 15.50
            },
            {
                "drug_name": "Metformin",
                "approval_date": "2023-06-20",
                "price": 5.00
            }
        ]

        accuracy_metric = AccuracyMetric(threshold=0.90)

        format_rules = {
            "approval_date": "date",
            "price": "numeric"
        }

        evaluation_data = {
            "records": transformed_records,
            "format_rules": format_rules
        }

        result = accuracy_metric.evaluate(evaluation_data)

        assert result["status"] == "success"
        assert result["accuracy_rate"] >= 0.90

    def test_transformation_with_validity_validation(
        self,
        raw_source_data: List[Dict[str, Any]]
    ) -> None:
        """测试数据转换后的有效性验证"""
        transformed_records = [
            {
                "drug_name": "Atorvastatin",
                "dosage_form": "片剂",
                "status": "approved"
            },
            {
                "drug_name": "Metformin",
                "dosage_form": "片剂",
                "status": "approved"
            }
        ]

        validity_metric = ValidityMetric(threshold=0.90)

        rules = [
            {
                "field": "dosage_form",
                "rule_type": "enum",
                "params": {"values": ["片剂", "胶囊剂", "注射剂", "口服溶液"]}
            },
            {
                "field": "status",
                "rule_type": "enum",
                "params": {"values": ["approved", "pending", "rejected"]}
            }
        ]

        evaluation_data = {
            "records": transformed_records,
            "rules": rules
        }

        result = validity_metric.evaluate(evaluation_data)

        assert result["status"] == "success"
        assert result["validity_rate"] >= 0.90
