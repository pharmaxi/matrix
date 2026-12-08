"""
tests/data_quality/test_missing_detection.py
=============================================
缺失值检测测试

测试覆盖：
- 必填字段缺失检测
- 条件必填字段检测
- 缺失率统计
- 缺失值处理机制
- 完整性评估

每个测试类验证：
- 缺失值正确识别
- 缺失率准确计算
- 缺失值处理机制有效
- 完整性评估准确
"""

import pytest
from typing import Dict, Any, List, Optional
from datetime import datetime

from tests.data_quality.quality_metrics import CompletenessMetric


# ════════════════════════════════════════════════════════════════════
# 必填字段缺失检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
class TestRequiredFieldMissingDetection:
    """必填字段缺失检测测试类"""

    @pytest.fixture
    def complete_records(self) -> List[Dict[str, Any]]:
        """完整数据记录 fixture"""
        return [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": "Atorvastatin",
                "dosage_form": "片剂",
                "strength": "10mg",
                "manufacturer": "Pfizer Inc.",
                "approval_date": "2024-01-15",
            },
            {
                "drug_name": "二甲双胍",
                "active_substance": "Metformin",
                "dosage_form": "片剂",
                "strength": "500mg",
                "manufacturer": "Test Pharma",
                "approval_date": "2023-06-20",
            },
        ]

    @pytest.fixture
    def required_fields(self) -> List[str]:
        """必填字段列表 fixture"""
        return ["drug_name", "active_substance", "dosage_form"]

    def test_no_missing_required_fields(
        self,
        complete_records: List[Dict[str, Any]],
        required_fields: List[str]
    ) -> None:
        """测试无缺失必填字段"""
        metric = CompletenessMetric(threshold=0.95)

        data = {
            "records": complete_records,
            "required_fields": required_fields
        }

        result = metric.evaluate(data)

        assert result["status"] == "success"
        assert result["completeness_rate"] == 1.0
        assert result["filled_count"] == 6
        assert result["total_count"] == 6
        assert len(result["missing_details"]) == 0
        assert metric.is_passed() is True

    def test_single_field_missing(self) -> None:
        """测试单个必填字段缺失"""
        records = [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": "Atorvastatin",
                "dosage_form": "片剂",
            },
            {
                "drug_name": "二甲双胍",
                "active_substance": None,
                "dosage_form": "片剂",
            },
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert result["completeness_rate"] == 5 / 6
        assert "active_substance" in result["missing_details"]
        assert result["missing_details"]["active_substance"] == 1

    def test_multiple_fields_missing(self) -> None:
        """测试多个必填字段缺失"""
        records = [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": None,
                "dosage_form": None,
            },
            {
                "drug_name": None,
                "active_substance": "Metformin",
                "dosage_form": None,
            },
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert result["completeness_rate"] == 2 / 6
        assert len(result["missing_details"]) == 3
        assert "active_substance" in result["missing_details"]
        assert "dosage_form" in result["missing_details"]
        assert "drug_name" in result["missing_details"]

    def test_empty_string_detection(self) -> None:
        """测试空字符串检测"""
        records = [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": "",
                "dosage_form": "片剂",
            },
            {
                "drug_name": "",
                "active_substance": "Metformin",
                "dosage_form": "",
            },
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert result["completeness_rate"] == 3 / 6
        assert "active_substance" in result["missing_details"]
        assert "drug_name" in result["missing_details"]
        assert "dosage_form" in result["missing_details"]

    def test_null_value_detection(self) -> None:
        """测试 null/None 值检测"""
        records = [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": None,
                "dosage_form": "片剂",
            },
            {
                "drug_name": None,
                "active_substance": "Metformin",
                "dosage_form": None,
            },
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert result["filled_count"] == 3
        assert result["total_count"] == 6
        assert "active_substance" in result["missing_details"]
        assert "drug_name" in result["missing_details"]
        assert "dosage_form" in result["missing_details"]

    def test_whitespace_only_detection(self) -> None:
        """测试仅空白字符检测"""
        records = [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": "Atorvastatin",
                "dosage_form": "   ",
            },
            {
                "drug_name": "  ",
                "active_substance": "Metformin",
                "dosage_form": "片剂",
            },
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert "drug_name" not in result["missing_details"]
        assert "dosage_form" not in result["missing_details"]


# ════════════════════════════════════════════════════════════════════
# 条件必填字段检测测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
class TestConditionalRequiredDetection:
    """条件必填字段检测测试类"""

    def _check_conditional_required(
        self,
        record: Dict[str, Any],
        condition_field: str,
        condition_value: Any,
        required_field: str
    ) -> bool:
        """
        检查条件必填字段。

        Args:
            record: 数据记录
            condition_field: 条件字段名
            condition_value: 条件值
            required_field: 条件满足时必填的字段

        Returns:
            是否满足条件必填要求
        """
        if record.get(condition_field) == condition_value:
            required_value = record.get(required_field)
            return required_value is not None and required_value != ""
        return True

    def _check_nested_conditional_required(
        self,
        record: Dict[str, Any],
        conditions: List[Dict[str, Any]],
        required_field: str
    ) -> bool:
        """
        检查嵌套条件必填字段。

        Args:
            record: 数据记录
            conditions: 条件列表，每个条件包含 field, value, operator
            required_field: 所有条件满足时必填的字段

        Returns:
            是否满足嵌套条件必填要求
        """
        all_conditions_met = True

        for condition in conditions:
            field = condition["field"]
            expected_value = condition["value"]
            operator = condition.get("operator", "eq")

            actual_value = record.get(field)

            if operator == "eq":
                if actual_value != expected_value:
                    all_conditions_met = False
                    break
            elif operator == "in":
                if actual_value not in expected_value:
                    all_conditions_met = False
                    break
            elif operator == "not_null":
                if actual_value is None:
                    all_conditions_met = False
                    break

        if all_conditions_met:
            required_value = record.get(required_field)
            return required_value is not None and required_value != ""

        return True

    def test_conditional_required_when_condition_met(self) -> None:
        """测试条件满足时必填"""
        records = [
            {
                "drug_type": "biologic",
                "drug_name": "帕博利珠单抗",
                "biologic_source": "CHO细胞",
            },
            {
                "drug_type": "biologic",
                "drug_name": "替雷利珠单抗",
                "biologic_source": None,
            },
            {
                "drug_type": "small_molecule",
                "drug_name": "阿托伐他汀",
                "biologic_source": None,
            },
        ]

        for i, record in enumerate(records):
            result = self._check_conditional_required(
                record,
                "drug_type",
                "biologic",
                "biologic_source"
            )

            if i == 0:
                assert result is True
            elif i == 1:
                assert result is False
            elif i == 2:
                assert result is True

    def test_conditional_not_required_when_condition_not_met(self) -> None:
        """测试条件不满足时非必填"""
        records = [
            {
                "drug_type": "small_molecule",
                "drug_name": "阿托伐他汀",
                "biologic_source": None,
            },
            {
                "drug_type": "small_molecule",
                "drug_name": "二甲双胍",
                "biologic_source": "",
            },
        ]

        for record in records:
            result = self._check_conditional_required(
                record,
                "drug_type",
                "biologic",
                "biologic_source"
            )
            assert result is True

    def test_nested_conditional_required(self) -> None:
        """测试嵌套条件必填"""
        records = [
            {
                "drug_type": "biologic",
                "status": "approved",
                "drug_name": "帕博利珠单抗",
                "clinical_trial_id": "NCT01234567",
            },
            {
                "drug_type": "biologic",
                "status": "approved",
                "drug_name": "替雷利珠单抗",
                "clinical_trial_id": None,
            },
            {
                "drug_type": "biologic",
                "status": "pending",
                "drug_name": "测试药物",
                "clinical_trial_id": None,
            },
            {
                "drug_type": "small_molecule",
                "status": "approved",
                "drug_name": "阿托伐他汀",
                "clinical_trial_id": None,
            },
        ]

        conditions = [
            {"field": "drug_type", "value": "biologic", "operator": "eq"},
            {"field": "status", "value": "approved", "operator": "eq"},
        ]

        expected_results = [True, False, True, True]

        for i, record in enumerate(records):
            result = self._check_nested_conditional_required(
                record,
                conditions,
                "clinical_trial_id"
            )
            assert result == expected_results[i]


# ════════════════════════════════════════════════════════════════════
# 缺失率统计测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
class TestMissingRateCalculation:
    """缺失率统计测试类"""

    def _calculate_missing_rate(
        self,
        records: List[Dict[str, Any]],
        field: str
    ) -> float:
        """
        计算单个字段的缺失率。

        Args:
            records: 数据记录列表
            field: 字段名

        Returns:
            缺失率（0.0 - 1.0）
        """
        if not records:
            return 0.0

        missing_count = 0
        for record in records:
            value = record.get(field)
            if value is None or value == "" or value == []:
                missing_count += 1

        return missing_count / len(records)

    def _calculate_missing_rate_by_field(
        self,
        records: List[Dict[str, Any]],
        fields: List[str]
    ) -> Dict[str, float]:
        """
        计算多个字段的缺失率。

        Args:
            records: 数据记录列表
            fields: 字段名列表

        Returns:
            字段缺失率字典
        """
        result = {}
        for field in fields:
            result[field] = self._calculate_missing_rate(records, field)
        return result

    def _calculate_missing_rate_by_source(
        self,
        records: List[Dict[str, Any]],
        source_field: str,
        required_fields: List[str]
    ) -> Dict[str, Dict[str, float]]:
        """
        按数据源统计缺失率。

        Args:
            records: 数据记录列表
            source_field: 数据源字段名
            required_fields: 必填字段列表

        Returns:
            按数据源分组的缺失率字典
        """
        source_records: Dict[str, List[Dict[str, Any]]] = {}

        for record in records:
            source = record.get(source_field, "unknown")
            if source not in source_records:
                source_records[source] = []
            source_records[source].append(record)

        result = {}
        for source, source_data in source_records.items():
            result[source] = self._calculate_missing_rate_by_field(
                source_data,
                required_fields
            )

        return result

    def _check_missing_rate_threshold(
        self,
        missing_rate: float,
        threshold: float
    ) -> bool:
        """
        检查缺失率是否超过阈值。

        Args:
            missing_rate: 缺失率
            threshold: 阈值

        Returns:
            是否在阈值范围内
        """
        return missing_rate <= threshold

    def test_missing_rate_calculation(self) -> None:
        """测试缺失率计算正确"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin"},
            {"drug_name": "二甲双胍", "active_substance": None},
            {"drug_name": None, "active_substance": "Metformin"},
            {"drug_name": "", "active_substance": "Test"},
        ]

        drug_name_missing_rate = self._calculate_missing_rate(records, "drug_name")
        assert drug_name_missing_rate == 0.5

        active_substance_missing_rate = self._calculate_missing_rate(records, "active_substance")
        assert active_substance_missing_rate == 0.25

    def test_missing_rate_by_field(self) -> None:
        """测试按字段统计缺失率"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "dosage_form": "片剂"},
            {"drug_name": "二甲双胍", "active_substance": None, "dosage_form": "片剂"},
            {"drug_name": None, "active_substance": "Metformin", "dosage_form": None},
            {"drug_name": "", "active_substance": "Test", "dosage_form": ""},
        ]

        fields = ["drug_name", "active_substance", "dosage_form"]
        missing_rates = self._calculate_missing_rate_by_field(records, fields)

        assert "drug_name" in missing_rates
        assert "active_substance" in missing_rates
        assert "dosage_form" in missing_rates

        assert missing_rates["drug_name"] == 0.5
        assert missing_rates["active_substance"] == 0.25
        assert missing_rates["dosage_form"] == 0.5

    def test_missing_rate_by_source(self) -> None:
        """测试按数据源统计缺失率"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "source": "ema"},
            {"drug_name": "二甲双胍", "active_substance": None, "source": "ema"},
            {"drug_name": None, "active_substance": "Metformin", "source": "fda"},
            {"drug_name": "", "active_substance": "Test", "source": "fda"},
        ]

        required_fields = ["drug_name", "active_substance"]
        source_missing_rates = self._calculate_missing_rate_by_source(
            records,
            "source",
            required_fields
        )

        assert "ema" in source_missing_rates
        assert "fda" in source_missing_rates

        assert source_missing_rates["ema"]["drug_name"] == 0.0
        assert source_missing_rates["ema"]["active_substance"] == 0.5

        assert source_missing_rates["fda"]["drug_name"] == 1.0
        assert source_missing_rates["fda"]["active_substance"] == 0.0

    def test_missing_rate_threshold(self) -> None:
        """测试缺失率阈值判断"""
        threshold = 0.05

        assert self._check_missing_rate_threshold(0.03, threshold) is True
        assert self._check_missing_rate_threshold(0.05, threshold) is True
        assert self._check_missing_rate_threshold(0.10, threshold) is False
        assert self._check_missing_rate_threshold(0.0, threshold) is True


# ════════════════════════════════════════════════════════════════════
# 缺失值处理机制测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
class TestMissingValueHandling:
    """缺失值处理机制测试类"""

    def _fill_default_value(
        self,
        record: Dict[str, Any],
        field: str,
        default_value: Any
    ) -> Dict[str, Any]:
        """
        填充默认值。

        Args:
            record: 数据记录
            field: 字段名
            default_value: 默认值

        Returns:
            填充后的记录
        """
        result = record.copy()
        if result.get(field) is None or result.get(field) == "":
            result[field] = default_value
        return result

    def _mark_missing_value(
        self,
        record: Dict[str, Any],
        field: str,
        marker: str = "__MISSING__"
    ) -> Dict[str, Any]:
        """
        标记缺失值。

        Args:
            record: 数据记录
            field: 字段名
            marker: 标记字符串

        Returns:
            标记后的记录
        """
        result = record.copy()
        if result.get(field) is None or result.get(field) == "":
            result[field] = marker
        return result

    def _log_missing_value(
        self,
        record: Dict[str, Any],
        fields: List[str],
        record_id: Any = None
    ) -> Dict[str, Any]:
        """
        记录缺失值日志。

        Args:
            record: 数据记录
            fields: 需要检查的字段列表
            record_id: 记录标识

        Returns:
            缺失值日志信息
        """
        missing_fields = []
        for field in fields:
            value = record.get(field)
            if value is None or value == "" or value == []:
                missing_fields.append(field)

        return {
            "record_id": record_id,
            "missing_fields": missing_fields,
            "missing_count": len(missing_fields),
            "timestamp": datetime.now().isoformat()
        }

    def _process_record_with_missing(
        self,
        record: Dict[str, Any],
        required_fields: List[str],
        default_values: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        处理包含缺失值的记录，不影响其他字段。

        Args:
            record: 数据记录
            required_fields: 必填字段列表
            default_values: 默认值映射

        Returns:
            处理后的记录
        """
        result = record.copy()

        for field in required_fields:
            value = result.get(field)
            if value is None or value == "" or value == []:
                if field in default_values:
                    result[field] = default_values[field]

        return result

    def test_default_value_filling(self) -> None:
        """测试默认值填充"""
        record = {
            "drug_name": "阿托伐他汀",
            "active_substance": None,
            "dosage_form": ""
        }

        filled_record = self._fill_default_value(record, "active_substance", "Unknown")
        assert filled_record["active_substance"] == "Unknown"

        filled_record = self._fill_default_value(record, "dosage_form", "未指定")
        assert filled_record["dosage_form"] == "未指定"

        filled_record = self._fill_default_value(record, "drug_name", "Unknown")
        assert filled_record["drug_name"] == "阿托伐他汀"

    def test_missing_value_marking(self) -> None:
        """测试缺失值标记"""
        record = {
            "drug_name": "阿托伐他汀",
            "active_substance": None,
            "dosage_form": ""
        }

        marked_record = self._mark_missing_value(record, "active_substance")
        assert marked_record["active_substance"] == "__MISSING__"

        marked_record = self._mark_missing_value(record, "dosage_form", "N/A")
        assert marked_record["dosage_form"] == "N/A"

        marked_record = self._mark_missing_value(record, "drug_name")
        assert marked_record["drug_name"] == "阿托伐他汀"

    def test_missing_value_logging(self) -> None:
        """测试缺失值日志记录"""
        record = {
            "drug_name": "阿托伐他汀",
            "active_substance": None,
            "dosage_form": "",
            "manufacturer": "Pfizer"
        }

        fields_to_check = ["drug_name", "active_substance", "dosage_form", "manufacturer"]
        log_info = self._log_missing_value(record, fields_to_check, record_id="REC001")

        assert log_info["record_id"] == "REC001"
        assert "active_substance" in log_info["missing_fields"]
        assert "dosage_form" in log_info["missing_fields"]
        assert "drug_name" not in log_info["missing_fields"]
        assert "manufacturer" not in log_info["missing_fields"]
        assert log_info["missing_count"] == 2
        assert "timestamp" in log_info

    def test_missing_value_not_blocking(self) -> None:
        """测试缺失值不影响其他字段处理"""
        record = {
            "drug_name": "阿托伐他汀",
            "active_substance": None,
            "dosage_form": "片剂",
            "strength": ""
        }

        required_fields = ["drug_name", "active_substance", "dosage_form", "strength"]
        default_values = {
            "active_substance": "Unknown",
            "strength": "未指定"
        }

        processed_record = self._process_record_with_missing(
            record,
            required_fields,
            default_values
        )

        assert processed_record["drug_name"] == "阿托伐他汀"
        assert processed_record["active_substance"] == "Unknown"
        assert processed_record["dosage_form"] == "片剂"
        assert processed_record["strength"] == "未指定"


# ════════════════════════════════════════════════════════════════════
# 完整性评估测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
class TestCompletenessAssessment:
    """完整性评估测试类"""

    def _calculate_completeness_score(
        self,
        records: List[Dict[str, Any]],
        required_fields: List[str],
        weights: Optional[Dict[str, float]] = None
    ) -> float:
        """
        计算完整性得分。

        Args:
            records: 数据记录列表
            required_fields: 必填字段列表
            weights: 字段权重映射（可选）

        Returns:
            完整性得分（0.0 - 1.0）
        """
        if not records or not required_fields:
            return 0.0

        if weights is None:
            weights = {field: 1.0 / len(required_fields) for field in required_fields}

        total_score = 0.0

        for field in required_fields:
            filled_count = 0
            for record in records:
                value = record.get(field)
                if value is not None and value != "" and value != []:
                    filled_count += 1

            field_score = filled_count / len(records)
            total_score += field_score * weights.get(field, 1.0 / len(required_fields))

        return total_score

    def _check_completeness_threshold(
        self,
        score: float,
        threshold: float
    ) -> bool:
        """
        检查完整性是否达到阈值。

        Args:
            score: 完整性得分
            threshold: 阈值

        Returns:
            是否达到阈值
        """
        return score >= threshold

    def _generate_completeness_report(
        self,
        records: List[Dict[str, Any]],
        required_fields: List[str],
        threshold: float
    ) -> Dict[str, Any]:
        """
        生成完整性报告。

        Args:
            records: 数据记录列表
            required_fields: 必填字段列表
            threshold: 完整性阈值

        Returns:
            完整性报告字典
        """
        field_stats = {}
        total_filled = 0
        total_count = len(records) * len(required_fields)

        for field in required_fields:
            filled_count = 0
            missing_count = 0

            for record in records:
                value = record.get(field)
                if value is not None and value != "" and value != []:
                    filled_count += 1
                else:
                    missing_count += 1

            field_stats[field] = {
                "filled_count": filled_count,
                "missing_count": missing_count,
                "fill_rate": filled_count / len(records) if records else 0.0
            }
            total_filled += filled_count

        overall_score = total_filled / total_count if total_count > 0 else 0.0

        return {
            "overall_score": overall_score,
            "threshold": threshold,
            "passed": overall_score >= threshold,
            "total_records": len(records),
            "total_fields": len(required_fields),
            "total_filled": total_filled,
            "total_missing": total_count - total_filled,
            "field_statistics": field_stats,
            "generated_at": datetime.now().isoformat()
        }

    def test_completeness_score_calculation(self) -> None:
        """测试完整性得分计算"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "dosage_form": "片剂"},
            {"drug_name": "二甲双胍", "active_substance": None, "dosage_form": "片剂"},
            {"drug_name": None, "active_substance": "Metformin", "dosage_form": None},
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        score = self._calculate_completeness_score(records, required_fields)

        assert score == 6 / 9

    def test_completeness_score_with_weights(self) -> None:
        """测试带权重的完整性得分计算"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "dosage_form": "片剂"},
            {"drug_name": "二甲双胍", "active_substance": None, "dosage_form": "片剂"},
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]
        weights = {
            "drug_name": 0.5,
            "active_substance": 0.3,
            "dosage_form": 0.2
        }

        score = self._calculate_completeness_score(records, required_fields, weights)

        expected_score = (
            1.0 * 0.5 +
            0.5 * 0.3 +
            1.0 * 0.2
        )
        assert abs(score - expected_score) < 0.001

    def test_completeness_threshold_check(self) -> None:
        """测试完整性阈值检查"""
        threshold = 0.90

        assert self._check_completeness_threshold(0.95, threshold) is True
        assert self._check_completeness_threshold(0.90, threshold) is True
        assert self._check_completeness_threshold(0.85, threshold) is False
        assert self._check_completeness_threshold(1.0, threshold) is True

    def test_completeness_report_generation(self) -> None:
        """测试完整性报告生成"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "dosage_form": "片剂"},
            {"drug_name": "二甲双胍", "active_substance": None, "dosage_form": "片剂"},
            {"drug_name": None, "active_substance": "Metformin", "dosage_form": None},
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]
        threshold = 0.80

        report = self._generate_completeness_report(records, required_fields, threshold)

        assert "overall_score" in report
        assert "threshold" in report
        assert "passed" in report
        assert "field_statistics" in report
        assert "generated_at" in report

        assert report["overall_score"] == 6 / 9
        assert report["threshold"] == threshold
        assert report["passed"] is False
        assert report["total_records"] == 3
        assert report["total_fields"] == 3
        assert report["total_filled"] == 6
        assert report["total_missing"] == 3

        assert "drug_name" in report["field_statistics"]
        assert "active_substance" in report["field_statistics"]
        assert "dosage_form" in report["field_statistics"]

        assert report["field_statistics"]["drug_name"]["filled_count"] == 2
        assert report["field_statistics"]["drug_name"]["missing_count"] == 1
        assert report["field_statistics"]["active_substance"]["filled_count"] == 2
        assert report["field_statistics"]["dosage_form"]["filled_count"] == 2

    def test_completeness_with_metric_class(self) -> None:
        """测试使用 CompletenessMetric 类进行完整性评估"""
        records = [
            {"drug_name": "阿托伐他汀", "active_substance": "Atorvastatin", "dosage_form": "片剂"},
            {"drug_name": "二甲双胍", "active_substance": "Metformin", "dosage_form": "片剂"},
            {"drug_name": "奥司他韦", "active_substance": "Oseltamivir", "dosage_form": "胶囊"},
        ]

        required_fields = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({"records": records, "required_fields": required_fields})

        assert result["status"] == "success"
        assert result["completeness_rate"] == 1.0
        assert result["passed"] is True
        assert metric.get_score() == 1.0
        assert metric.is_passed() is True


# ════════════════════════════════════════════════════════════════════
# 缺失值检测综合测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.missing
@pytest.mark.quality
@pytest.mark.integration
class TestMissingDetectionIntegration:
    """缺失值检测综合测试类"""

    @pytest.fixture
    def mixed_quality_records(self) -> List[Dict[str, Any]]:
        """混合质量数据记录 fixture"""
        return [
            {
                "drug_name": "阿托伐他汀钙",
                "active_substance": "Atorvastatin",
                "dosage_form": "片剂",
                "strength": "10mg",
                "manufacturer": "Pfizer Inc.",
                "approval_date": "2024-01-15",
                "source": "ema"
            },
            {
                "drug_name": "二甲双胍",
                "active_substance": None,
                "dosage_form": "片剂",
                "strength": "500mg",
                "manufacturer": "",
                "approval_date": "2023-06-20",
                "source": "fda"
            },
            {
                "drug_name": None,
                "active_substance": "Oseltamivir",
                "dosage_form": "",
                "strength": "75mg",
                "manufacturer": "Roche",
                "approval_date": None,
                "source": "ema"
            },
            {
                "drug_name": "帕博利珠单抗",
                "active_substance": "Pembrolizumab",
                "dosage_form": "注射液",
                "strength": "",
                "manufacturer": "Merck",
                "approval_date": "2024-03-01",
                "source": "fda"
            },
        ]

    def test_full_missing_detection_pipeline(
        self,
        mixed_quality_records: List[Dict[str, Any]]
    ) -> None:
        """测试完整缺失值检测流程"""
        required_fields = [
            "drug_name",
            "active_substance",
            "dosage_form",
            "strength",
            "manufacturer"
        ]

        metric = CompletenessMetric(threshold=0.80)
        result = metric.evaluate({
            "records": mixed_quality_records,
            "required_fields": required_fields
        })

        assert result["status"] == "success"
        assert result["completeness_rate"] < 1.0
        assert len(result["missing_details"]) > 0

        assert "drug_name" in result["missing_details"]
        assert "active_substance" in result["missing_details"]
        assert "dosage_form" in result["missing_details"]
        assert "strength" in result["missing_details"]
        assert "manufacturer" in result["missing_details"]

    def test_missing_detection_with_conditional_fields(
        self,
        mixed_quality_records: List[Dict[str, Any]]
    ) -> None:
        """测试带条件字段的缺失值检测"""
        base_required = ["drug_name", "active_substance", "dosage_form"]

        metric = CompletenessMetric(threshold=0.90)
        result = metric.evaluate({
            "records": mixed_quality_records,
            "required_fields": base_required
        })

        assert result["status"] == "success"

        filled_base = result["filled_count"]
        total_base = result["total_count"]

        assert filled_base == 9
        assert total_base == 12

    def test_missing_detection_report_generation(
        self,
        mixed_quality_records: List[Dict[str, Any]]
    ) -> None:
        """测试缺失值检测报告生成"""
        required_fields = ["drug_name", "active_substance", "dosage_form", "strength"]

        metric = CompletenessMetric(threshold=0.85)
        result = metric.evaluate({
            "records": mixed_quality_records,
            "required_fields": required_fields
        })

        assert "completeness_rate" in result
        assert "filled_count" in result
        assert "total_count" in result
        assert "missing_details" in result
        assert "passed" in result

        assert isinstance(result["completeness_rate"], float)
        assert isinstance(result["filled_count"], int)
        assert isinstance(result["total_count"], int)
        assert isinstance(result["missing_details"], dict)
        assert isinstance(result["passed"], bool)
