"""
tests/data_quality/quality_metrics.py
==================== 【数据质量评估器模块】====================
提供多维度数据质量评估功能，包括：
  - 完整性（Completeness）
  - 准确性（Accuracy）
  - 一致性（Consistency）
  - 有效性（Validity）
  - 唯一性（Uniqueness）
  - 及时性（Timeliness）

【设计原则】
  ✅ 所有评估器继承自 QualityMetric 基类
  ✅ 每个评估器返回标准化的评估结果
  ✅ 支持阈值配置和通过判断
  ✅ 综合评估器整合所有维度
"""

from abc import ABC, abstractmethod
from typing import Any
from datetime import datetime, timedelta
from collections import Counter
import re


class QualityMetric(ABC):
    """
    数据质量评估器基类。

    所有具体评估器必须实现 evaluate 方法。
    """

    def __init__(self, name: str, threshold: float):
        """
        初始化评估器。

        Args:
            name: 评估器名称
            threshold: 通过阈值
        """
        self.name = name
        self.threshold = threshold
        self._score: float = 0.0
        self._result: dict = {}

    @abstractmethod
    def evaluate(self, data: dict) -> dict:
        """
        评估数据质量（抽象方法）。

        Args:
            data: 待评估的数据字典

        Returns:
            评估结果字典
        """
        ...

    def get_score(self) -> float:
        """
        获取评估得分。

        Returns:
            评估得分（0.0 - 1.0）
        """
        return self._score

    def is_passed(self) -> bool:
        """
        判断是否通过阈值。

        Returns:
            是否通过阈值
        """
        return self._score >= self.threshold


class CompletenessMetric(QualityMetric):
    """
    完整性评估器。

    评估必填字段的填充率，确保数据完整无缺失。
    """

    def __init__(self, threshold: float = 0.95):
        """
        初始化完整性评估器。

        Args:
            threshold: 通过阈值，默认 0.95 (95%)
        """
        super().__init__("完整性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据完整性。

        Args:
            data: 待评估的数据字典，应包含 'records' 和 'required_fields' 字段

        Returns:
            评估结果字典
        """
        records = data.get("records", [])
        required_fields = data.get("required_fields", [])

        if not records:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "无数据记录",
                "filled_count": 0,
                "total_count": 0
            }
            return self._result

        result = self.check_required_fields(records, required_fields)
        self._score = result["completeness_rate"]
        self._result = result
        return result

    def check_required_fields(self, data: list, required_fields: list) -> dict:
        """
        检查必填字段填充率。

        Args:
            data: 数据记录列表
            required_fields: 必填字段列表

        Returns:
            包含填充率详情的字典
        """
        total_count = len(data) * len(required_fields)
        filled_count = 0
        missing_details: dict[str, int] = {}

        for field in required_fields:
            missing_count = 0
            for record in data:
                value = record.get(field)
                if value is not None and value != "" and value != []:
                    filled_count += 1
                else:
                    missing_count += 1
            if missing_count > 0:
                missing_details[field] = missing_count

        completeness_rate = filled_count / total_count if total_count > 0 else 0.0

        return {
            "status": "success",
            "completeness_rate": completeness_rate,
            "filled_count": filled_count,
            "total_count": total_count,
            "missing_details": missing_details,
            "passed": completeness_rate >= self.threshold
        }


class AccuracyMetric(QualityMetric):
    """
    准确性评估器。

    评估数据格式的正确率，确保数据符合预期格式。
    """

    FORMAT_PATTERNS = {
        "email": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
        "phone": r"^\+?[\d\s-]{7,15}$",
        "date": r"^\d{4}-\d{2}-\d{2}$",
        "datetime": r"^\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}",
        "url": r"^https?://[^\s]+$",
        "uuid": r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        "ndc": r"^\d{4,5}-\d{3,4}-\d{1,2}$",
        "application_number": r"^(NDA|ANDA|BLA)\s*\d+$"
    }

    def __init__(self, threshold: float = 0.98):
        """
        初始化准确性评估器。

        Args:
            threshold: 通过阈值，默认 0.98 (98%)
        """
        super().__init__("准确性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据准确性。

        Args:
            data: 待评估的数据字典，应包含 'records' 和 'format_rules' 字段

        Returns:
            评估结果字典
        """
        records = data.get("records", [])
        format_rules = data.get("format_rules", {})

        if not records:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "无数据记录",
                "valid_count": 0,
                "total_count": 0
            }
            return self._result

        total_count = 0
        valid_count = 0
        invalid_details: dict[str, list] = {}

        for record in records:
            for field, format_type in format_rules.items():
                if field in record:
                    total_count += 1
                    value = record[field]
                    if self.validate_format(value, format_type):
                        valid_count += 1
                    else:
                        if field not in invalid_details:
                            invalid_details[field] = []
                        invalid_details[field].append({
                            "value": str(value)[:100],
                            "expected_format": format_type
                        })

        accuracy_rate = valid_count / total_count if total_count > 0 else 0.0
        self._score = accuracy_rate
        self._result = {
            "status": "success",
            "accuracy_rate": accuracy_rate,
            "valid_count": valid_count,
            "total_count": total_count,
            "invalid_details": invalid_details,
            "passed": accuracy_rate >= self.threshold
        }
        return self._result

    def validate_format(self, value: Any, format_type: str) -> bool:
        """
        验证值是否符合指定格式。

        Args:
            value: 待验证的值
            format_type: 格式类型（如 'email', 'phone', 'date' 等）

        Returns:
            是否符合格式
        """
        if value is None:
            return False

        str_value = str(value)

        if format_type in self.FORMAT_PATTERNS:
            pattern = self.FORMAT_PATTERNS[format_type]
            return bool(re.match(pattern, str_value, re.IGNORECASE))

        if format_type == "numeric":
            try:
                float(str_value)
                return True
            except ValueError:
                return False

        if format_type == "integer":
            try:
                int(str_value)
                return True
            except ValueError:
                return False

        if format_type == "boolean":
            return str_value.lower() in ("true", "false", "1", "0", "yes", "no")

        if format_type == "non_empty_string":
            return len(str_value.strip()) > 0

        return True


class ConsistencyMetric(QualityMetric):
    """
    一致性评估器。

    评估跨数据源数据的匹配率，确保数据在不同来源间保持一致。
    """

    def __init__(self, threshold: float = 0.90):
        """
        初始化一致性评估器。

        Args:
            threshold: 通过阈值，默认 0.90 (90%)
        """
        super().__init__("一致性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据一致性。

        Args:
            data: 待评估的数据字典，应包含 'source1', 'source2' 和 'compare_fields' 字段

        Returns:
            评估结果字典
        """
        source1 = data.get("source1", {})
        source2 = data.get("source2", {})
        compare_fields = data.get("compare_fields", [])

        if not source1 or not source2:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "缺少数据源",
                "match_count": 0,
                "total_count": 0
            }
            return self._result

        result = self.compare_cross_source(source1, source2, compare_fields)
        self._score = result["consistency_rate"]
        self._result = result
        return result

    def compare_cross_source(self, data1: dict, data2: dict, fields: list) -> dict:
        """
        比较跨数据源数据的一致性。

        Args:
            data1: 第一个数据源的数据
            data2: 第二个数据源的数据
            fields: 需要比较的字段列表

        Returns:
            包含一致性详情的字典
        """
        total_count = len(fields)
        match_count = 0
        mismatch_details: list = []

        for field in fields:
            value1 = data1.get(field)
            value2 = data2.get(field)

            if self._normalize_value(value1) == self._normalize_value(value2):
                match_count += 1
            else:
                mismatch_details.append({
                    "field": field,
                    "source1_value": str(value1)[:100] if value1 else None,
                    "source2_value": str(value2)[:100] if value2 else None
                })

        consistency_rate = match_count / total_count if total_count > 0 else 0.0

        return {
            "status": "success",
            "consistency_rate": consistency_rate,
            "match_count": match_count,
            "total_count": total_count,
            "mismatch_details": mismatch_details,
            "passed": consistency_rate >= self.threshold
        }

    def _normalize_value(self, value: Any) -> Any:
        """
        标准化值以便比较。

        Args:
            value: 原始值

        Returns:
            标准化后的值
        """
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip().lower()
        if isinstance(value, (list, tuple)):
            return sorted([self._normalize_value(v) for v in value])
        return value


class ValidityMetric(QualityMetric):
    """
    有效性评估器。

    评估数据是否符合业务规则，确保数据在业务层面有效。
    """

    def __init__(self, threshold: float = 0.95):
        """
        初始化有效性评估器。

        Args:
            threshold: 通过阈值，默认 0.95 (95%)
        """
        super().__init__("有效性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据有效性。

        Args:
            data: 待评估的数据字典，应包含 'records' 和 'rules' 字段

        Returns:
            评估结果字典
        """
        records = data.get("records", [])
        rules = data.get("rules", [])

        if not records:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "无数据记录",
                "valid_count": 0,
                "total_count": 0
            }
            return self._result

        result = self.validate_business_rules(records, rules)
        self._score = result["validity_rate"]
        self._result = result
        return result

    def validate_business_rules(self, data: list, rules: list) -> dict:
        """
        验证数据是否符合业务规则。

        Args:
            data: 数据记录列表
            rules: 业务规则列表，每条规则包含 'field', 'rule_type', 'params'

        Returns:
            包含有效性详情的字典
        """
        total_count = len(data)
        valid_records = 0
        violations: list = []

        for idx, record in enumerate(data):
            is_valid = True
            for rule in rules:
                field = rule.get("field")
                rule_type = rule.get("rule_type")
                params = rule.get("params", {})

                if not self._apply_rule(record.get(field), rule_type, params):
                    is_valid = False
                    violations.append({
                        "record_index": idx,
                        "field": field,
                        "rule_type": rule_type,
                        "value": str(record.get(field))[:100]
                    })

            if is_valid:
                valid_records += 1

        validity_rate = valid_records / total_count if total_count > 0 else 0.0

        return {
            "status": "success",
            "validity_rate": validity_rate,
            "valid_count": valid_records,
            "total_count": total_count,
            "violations": violations,
            "passed": validity_rate >= self.threshold
        }

    def _apply_rule(self, value: Any, rule_type: str, params: dict) -> bool:
        """
        应用单条业务规则。

        Args:
            value: 待验证的值
            rule_type: 规则类型
            params: 规则参数

        Returns:
            是否符合规则
        """
        if rule_type == "range":
            min_val = params.get("min")
            max_val = params.get("max")
            try:
                num_val = float(value)
                if min_val is not None and num_val < min_val:
                    return False
                if max_val is not None and num_val > max_val:
                    return False
                return True
            except (TypeError, ValueError):
                return False

        if rule_type == "enum":
            allowed = params.get("values", [])
            return value in allowed

        if rule_type == "regex":
            pattern = params.get("pattern", "")
            return bool(re.match(pattern, str(value))) if value else False

        if rule_type == "not_empty":
            return value is not None and str(value).strip() != ""

        if rule_type == "custom":
            validator = params.get("validator")
            if callable(validator):
                return validator(value)

        return True


class UniquenessMetric(QualityMetric):
    """
    唯一性评估器。

    评估数据的重复率，确保数据唯一性。
    """

    def __init__(self, threshold: float = 0.02):
        """
        初始化唯一性评估器。

        Args:
            threshold: 重复率阈值，默认 0.02 (2%)，即重复率不超过 2%
        """
        super().__init__("唯一性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据唯一性。

        Args:
            data: 待评估的数据字典，应包含 'records' 和 'key_fields' 字段

        Returns:
            评估结果字典
        """
        records = data.get("records", [])
        key_fields = data.get("key_fields", [])

        if not records:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "无数据记录",
                "duplicate_count": 0,
                "total_count": 0
            }
            return self._result

        result = self.check_duplicates(records, key_fields)
        self._score = 1.0 - result["duplicate_rate"]
        self._result = result
        return result

    def check_duplicates(self, data_list: list, key_fields: list) -> dict:
        """
        检查数据重复情况。

        Args:
            data_list: 数据记录列表
            key_fields: 用于判断重复的关键字段列表

        Returns:
            包含重复详情的字典
        """
        key_counter: Counter = Counter()
        duplicate_keys: list = []

        for record in data_list:
            key_parts = []
            for field in key_fields:
                value = record.get(field)
                if value is not None:
                    key_parts.append(str(value).strip().lower())
            key = "|".join(key_parts) if key_parts else str(id(record))
            key_counter[key] += 1

        total_count = len(data_list)
        unique_count = len(key_counter)
        duplicate_count = total_count - unique_count

        for key, count in key_counter.items():
            if count > 1:
                duplicate_keys.append({
                    "key": key[:100],
                    "count": count
                })

        duplicate_rate = duplicate_count / total_count if total_count > 0 else 0.0

        return {
            "status": "success",
            "duplicate_rate": duplicate_rate,
            "unique_count": unique_count,
            "duplicate_count": duplicate_count,
            "total_count": total_count,
            "duplicate_keys": duplicate_keys[:10],
            "passed": duplicate_rate <= self.threshold
        }


class TimelinessMetric(QualityMetric):
    """
    及时性评估器。

    评估数据更新延迟，确保数据的时效性。
    """

    def __init__(self, threshold: float = 24.0):
        """
        初始化及时性评估器。

        Args:
            threshold: 最大延迟时间（小时），默认 24 小时
        """
        super().__init__("及时性", threshold)

    def evaluate(self, data: dict) -> dict:
        """
        评估数据及时性。

        Args:
            data: 待评估的数据字典，应包含 'timestamp' 字段

        Returns:
            评估结果字典
        """
        timestamp = data.get("timestamp")
        max_delay_hours = int(self.threshold)

        if not timestamp:
            self._score = 0.0
            self._result = {
                "status": "error",
                "message": "缺少时间戳",
                "delay_hours": None
            }
            return self._result

        result = self.check_update_delay(timestamp, max_delay_hours)
        delay_hours = result.get("delay_hours", float("inf"))

        if delay_hours <= max_delay_hours:
            self._score = 1.0 - (delay_hours / max_delay_hours)
        else:
            self._score = 0.0

        self._result = result
        return result

    def check_update_delay(self, timestamp: str, max_delay_hours: int) -> dict:
        """
        检查数据更新延迟。

        Args:
            timestamp: 数据时间戳（ISO 格式字符串）
            max_delay_hours: 最大允许延迟时间（小时）

        Returns:
            包含延迟详情的字典
        """
        try:
            data_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            now = datetime.now(data_time.tzinfo) if data_time.tzinfo else datetime.now()
            delay = now - data_time
            delay_hours = delay.total_seconds() / 3600
        except (ValueError, TypeError):
            return {
                "status": "error",
                "message": "无效的时间戳格式",
                "delay_hours": None,
                "passed": False
            }

        return {
            "status": "success",
            "timestamp": timestamp,
            "delay_hours": round(delay_hours, 2),
            "delay_days": round(delay_hours / 24, 2),
            "max_delay_hours": max_delay_hours,
            "passed": delay_hours <= max_delay_hours
        }


class DataQualityAssessor:
    """
    综合数据质量评估器。

    整合所有维度的评估器，提供全面的数据质量评估。
    """

    def __init__(
        self,
        completeness_threshold: float = 0.95,
        accuracy_threshold: float = 0.98,
        consistency_threshold: float = 0.90,
        validity_threshold: float = 0.95,
        uniqueness_threshold: float = 0.02,
        timeliness_threshold: float = 24.0
    ):
        """
        初始化综合评估器。

        Args:
            completeness_threshold: 完整性阈值
            accuracy_threshold: 准确性阈值
            consistency_threshold: 一致性阈值
            validity_threshold: 有效性阈值
            uniqueness_threshold: 唯一性阈值（重复率上限）
            timeliness_threshold: 及时性阈值（小时）
        """
        self.metrics: dict[str, QualityMetric] = {
            "completeness": CompletenessMetric(completeness_threshold),
            "accuracy": AccuracyMetric(accuracy_threshold),
            "consistency": ConsistencyMetric(consistency_threshold),
            "validity": ValidityMetric(validity_threshold),
            "uniqueness": UniquenessMetric(uniqueness_threshold),
            "timeliness": TimelinessMetric(timeliness_threshold)
        }
        self._assessment_results: dict = {}
        self._overall_score: float = 0.0

    def assess(self, data: dict) -> dict:
        """
        执行全面的数据质量评估。

        Args:
            data: 待评估的数据字典，包含各维度评估所需的数据

        Returns:
            各维度的评估结果
        """
        self._assessment_results = {}

        if "completeness" in data or "records" in data:
            completeness_data = data.get("completeness", {
                "records": data.get("records", []),
                "required_fields": data.get("required_fields", [])
            })
            self._assessment_results["completeness"] = self.metrics["completeness"].evaluate(completeness_data)

        if "accuracy" in data or "format_rules" in data:
            accuracy_data = data.get("accuracy", {
                "records": data.get("records", []),
                "format_rules": data.get("format_rules", {})
            })
            self._assessment_results["accuracy"] = self.metrics["accuracy"].evaluate(accuracy_data)

        if "consistency" in data or ("source1" in data and "source2" in data):
            consistency_data = data.get("consistency", {
                "source1": data.get("source1", {}),
                "source2": data.get("source2", {}),
                "compare_fields": data.get("compare_fields", [])
            })
            self._assessment_results["consistency"] = self.metrics["consistency"].evaluate(consistency_data)

        if "validity" in data or "rules" in data:
            validity_data = data.get("validity", {
                "records": data.get("records", []),
                "rules": data.get("rules", [])
            })
            self._assessment_results["validity"] = self.metrics["validity"].evaluate(validity_data)

        if "uniqueness" in data or "key_fields" in data:
            uniqueness_data = data.get("uniqueness", {
                "records": data.get("records", []),
                "key_fields": data.get("key_fields", [])
            })
            self._assessment_results["uniqueness"] = self.metrics["uniqueness"].evaluate(uniqueness_data)

        if "timeliness" in data or "timestamp" in data:
            timeliness_data = data.get("timeliness", {
                "timestamp": data.get("timestamp")
            })
            self._assessment_results["timeliness"] = self.metrics["timeliness"].evaluate(timeliness_data)

        self._calculate_overall_score()
        return self._assessment_results

    def _calculate_overall_score(self) -> None:
        """
        计算综合得分。

        综合得分为各维度得分的加权平均值。
        """
        if not self._assessment_results:
            self._overall_score = 0.0
            return

        weights = {
            "completeness": 0.20,
            "accuracy": 0.20,
            "consistency": 0.15,
            "validity": 0.20,
            "uniqueness": 0.15,
            "timeliness": 0.10
        }

        total_weight = 0.0
        weighted_sum = 0.0

        for metric_name, result in self._assessment_results.items():
            if result.get("status") == "success":
                weight = weights.get(metric_name, 0.1)
                score = self.metrics[metric_name].get_score()
                weighted_sum += score * weight
                total_weight += weight

        self._overall_score = weighted_sum / total_weight if total_weight > 0 else 0.0

    def generate_report(self) -> dict:
        """
        生成评估报告。

        Returns:
            包含各维度详情和综合评估的报告字典
        """
        report = {
            "assessment_time": datetime.now().isoformat(),
            "overall_score": round(self._overall_score, 4),
            "overall_passed": self._overall_score >= 0.90,
            "dimensions": {}
        }

        for metric_name, metric in self.metrics.items():
            if metric_name in self._assessment_results:
                result = self._assessment_results[metric_name]
                report["dimensions"][metric_name] = {
                    "name": metric.name,
                    "score": round(metric.get_score(), 4),
                    "threshold": metric.threshold,
                    "passed": metric.is_passed(),
                    "details": result
                }

        passed_count = sum(
            1 for m in report["dimensions"].values() if m["passed"]
        )
        total_count = len(report["dimensions"])
        report["summary"] = {
            "passed_dimensions": passed_count,
            "total_dimensions": total_count,
            "pass_rate": round(passed_count / total_count, 4) if total_count > 0 else 0.0
        }

        return report

    def get_overall_score(self) -> float:
        """
        获取综合得分。

        Returns:
            综合得分（0.0 - 1.0）
        """
        return self._overall_score

    def get_metric(self, metric_name: str) -> QualityMetric | None:
        """
        获取指定维度的评估器。

        Args:
            metric_name: 评估器名称

        Returns:
            评估器实例，不存在则返回 None
        """
        return self.metrics.get(metric_name)

    def add_custom_metric(self, name: str, metric: QualityMetric) -> None:
        """
        添加自定义评估器。

        Args:
            name: 评估器名称
            metric: 评估器实例
        """
        self.metrics[name] = metric
