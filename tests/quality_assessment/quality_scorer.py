"""
五维度药品数据质量评分器核心实现

提供药品数据的五维度质量评估：
  1. Accuracy（准确性）：与权威源抽样比对一致性
  2. Completeness（完整性）：必填字段覆盖率
  3. Timeliness（及时性）：数据新鲜度评分
  4. Consistency（一致性）：跨源字段吻合率
  5. Validity（有效性）：格式范围合规率
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date
from enum import Enum
import re


@dataclass
class DrugResult:
    """
    药品数据结果对象

    用于封装待评估的药品数据，包含多个数据源的信息。
    """
    drug_name: str
    sources: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    timestamp: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DimensionScore:
    """单个维度的评分结果"""
    name: str
    score: float
    max_score: float = 100.0
    passed: bool = False
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 2),
            "max_score": self.max_score,
            "passed": self.passed,
            "details": self.details
        }


@dataclass
class QualityScore:
    """
    质量评分结果对象

    包含五个维度的评分和综合信息。
    """
    drug_name: str
    overall_score: float
    dimensions: Dict[str, DimensionScore] = field(default_factory=dict)
    assessment_time: str = field(default_factory=lambda: datetime.now().isoformat())
    radar_data: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "drug_name": self.drug_name,
            "overall_score": round(self.overall_score, 2),
            "assessment_time": self.assessment_time,
            "dimensions": {k: v.to_dict() for k, v in self.dimensions.items()},
            "radar_data": self.radar_data,
            "passed_all": all(d.passed for d in self.dimensions.values())
        }


class BaseMetric(ABC):
    """
    质量评估指标基类

    所有具体评估器必须继承此类并实现 evaluate 方法。
    """

    def __init__(self, name: str, threshold: float = 80.0, weight: float = 1.0):
        """
        初始化评估器

        Args:
            name: 评估器名称
            threshold: 通过阈值（分数），默认 80 分
            weight: 权重，用于计算综合得分
        """
        self.name = name
        self.threshold = threshold
        self.weight = weight
        self._score: float = 0.0
        self._details: Dict[str, Any] = {}

    @abstractmethod
    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估药品数据质量（抽象方法）

        Args:
            drug_result: 药品数据结果对象

        Returns:
            维度评分结果
        """
        pass

    def get_score(self) -> float:
        """获取当前评分"""
        return self._score

    def is_passed(self) -> bool:
        """判断是否通过阈值"""
        return self._score >= self.threshold


class AccuracyMetric(BaseMetric):
    """
    准确性评估器

    与权威源进行抽样比对，验证关键字段的一致性。
    抽样字段包括：分子式、CAS号、半衰期(t1/2)、生物利用度(F)等。
    """

    SAMPLE_FIELDS = [
        'molecular_formula',
        'cas_number',
        'half_life',
        'bioavailability',
        'molecular_weight',
        'dosage_form',
        'route_of_administration',
        'indication',
        'contraindication',
        'adverse_reaction'
    ]

    AUTHORITATIVE_SOURCES = ['fda_drugs', 'ema', 'pubchem']

    def __init__(self, threshold: float = 85.0, weight: float = 1.0):
        super().__init__("准确性", threshold, weight)

    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估准确性：与权威源比对关键字段

        计算公式：一致数 / 总数 × 100
        """
        sources = drug_result.sources
        if not sources:
            self._score = 0.0
            self._details = {"error": "无数据源"}
            return DimensionScore(
                name=self.name,
                score=0.0,
                passed=False,
                details=self._details
            )

        authoritative_data = self._get_authoritative_data(sources)
        if not authoritative_data:
            self._score = 70.0
            self._details = {"warning": "无权威源数据，给予默认分"}
            return DimensionScore(
                name=self.name,
                score=70.0,
                passed=70.0 >= self.threshold,
                details=self._details
            )

        comparison_results = []
        for sample_field in self.SAMPLE_FIELDS:
            result = self._compare_field(authoritative_data, sources, sample_field)
            comparison_results.append(result)

        total_comparisons = len(comparison_results)
        matches = sum(1 for r in comparison_results if r['matched'])

        self._score = (matches / total_comparisons * 100) if total_comparisons > 0 else 0.0
        self._details = {
            "total_fields": total_comparisons,
            "matched_fields": matches,
            "field_details": [r for r in comparison_results if not r['matched']],
            "authoritative_sources_used": list(authoritative_data.keys())
        }

        return DimensionScore(
            name=self.name,
            score=self._score,
            passed=self.is_passed(),
            details=self._details
        )

    def _get_authoritative_data(self, sources: Dict[str, Dict]) -> Dict[str, Dict]:
        """获取权威源数据"""
        authoritative = {}
        for source_name in self.AUTHORITATIVE_SOURCES:
            if source_name in sources and sources[source_name]:
                authoritative[source_name] = sources[source_name]
        return authoritative

    def _compare_field(self, authoritative: Dict[str, Dict],
                       all_sources: Dict[str, Dict], field_name: str) -> Dict:
        """比较单个字段在权威源和其他源之间的一致性"""
        auth_values = set()
        for source_data in authoritative.values():
            value = source_data.get(field_name)
            if value is not None and str(value).strip():
                auth_values.add(self._normalize_value(value))

        if not auth_values:
            return {'field': field_name, 'matched': True, 'reason': '权威源无此字段'}

        other_values = set()
        for source_name, source_data in all_sources.items():
            if source_name not in authoritative:
                value = source_data.get(field_name)
                if value is not None and str(value).strip():
                    other_values.add(self._normalize_value(value))

        if not other_values:
            return {'field': field_name, 'matched': True, 'reason': '其他源无此字段'}

        has_match = bool(auth_values & other_values)
        return {
            'field': field_name,
            'matched': has_match,
            'auth_values': list(auth_values)[:3],
            'other_values': list(other_values)[:3]
        }

    @staticmethod
    def _normalize_value(value: Any) -> str:
        """标准化值用于比较"""
        if value is None:
            return ""
        s = str(value).strip().lower()
        s = re.sub(r'\s+', ' ', s)
        return s


class CompletenessMetric(BaseMetric):
    """
    完整性评估器

    评估必填字段的填充覆盖率。
    必填字段包括：药品名称、剂型、给药途径、半衰期、批准日期等。
    """

    REQUIRED_FIELDS = [
        'drug_name',
        'dosage_form',
        'route_of_administration',
        'half_life',
        'approval_date',
        'indication',
        'manufacturer'
    ]

    def __init__(self, threshold: float = 85.0, weight: float = 1.0,
                 custom_required_fields: Optional[List[str]] = None):
        super().__init__("完整性", threshold, weight)
        self.required_fields = custom_required_fields or self.REQUIRED_FIELDS.copy()

    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估完整性：必填字段覆盖率

        计算公式：已填必填字段 / 总必填字段 × 100
        """
        sources = drug_result.sources
        if not sources:
            self._score = 0.0
            self._details = {"error": "无数据源"}
            return DimensionScore(name=self.name, score=0.0, passed=False, details=self._details)

        merged_data = self._merge_all_sources(sources)
        filled_count = 0
        missing_fields = []

        for req_field in self.required_fields:
            value = merged_data.get(req_field)
            if value is not None and str(value).strip() and str(value).strip() != '[]':
                filled_count += 1
            else:
                missing_fields.append(req_field)

        total_fields = len(self.required_fields)
        self._score = (filled_count / total_fields * 100) if total_fields > 0 else 0.0
        self._details = {
            "total_required_fields": total_fields,
            "filled_fields": filled_count,
            "missing_fields": missing_fields,
            "coverage_rate": round(filled_count / total_fields * 100, 2) if total_fields > 0 else 0
        }

        return DimensionScore(
            name=self.name,
            score=self._score,
            passed=self.is_passed(),
            details=self._details
        )

    @staticmethod
    def _merge_all_sources(sources: Dict[str, Dict]) -> Dict[str, Any]:
        """合并所有数据源的数据"""
        merged = {}
        for source_data in sources.values():
            if isinstance(source_data, dict):
                for key, value in source_data.items():
                    if key not in merged or (merged[key] is None or str(merged[key]).strip() == ''):
                        merged[key] = value
        return merged


class TimelinessMetric(BaseMetric):
    """
    及时性评估器

    基于数据时间戳评估数据新鲜度。
    计算公式：min(100, 100 - 距今天数 × 0.5)
    无时间戳时默认 70 分。
    """

    DEFAULT_SCORE = 70.0
    DECAY_RATE = 0.5

    def __init__(self, threshold: float = 75.0, weight: float = 1.0):
        super().__init__("及时性", threshold, weight)

    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估及时性：基于时间戳计算新鲜度评分
        """
        timestamp = drug_result.timestamp

        if not timestamp:
            self._score = self.DEFAULT_SCORE
            self._details = {
                "warning": "无时间戳，使用默认分",
                "default_score": self.DEFAULT_SCORE
            }
            return DimensionScore(
                name=self.name,
                score=self._score,
                passed=self.is_passed(),
                details=self._details
            )

        try:
            if isinstance(timestamp, (int, float)):
                data_date = datetime.fromtimestamp(timestamp).date()
            elif isinstance(timestamp, str):
                data_date = self._parse_date(timestamp)
            elif isinstance(timestamp, (datetime, date)):
                data_date = timestamp.date() if hasattr(timestamp, 'date') else timestamp
            else:
                raise ValueError(f"不支持的时间戳类型: {type(timestamp)}")

            today = date.today()
            days_diff = (today - data_date).days

            self._score = max(0, min(100, 100 - days_diff * self.DECAY_RATE))
            self._details = {
                "data_date": str(data_date),
                "days_ago": days_diff,
                "decay_applied": round(days_diff * self.DECAY_RATE, 2)
            }
        except Exception as e:
            self._score = self.DEFAULT_SCORE
            self._details = {
                "error": f"时间戳解析失败: {str(e)}",
                "default_score_used": True
            }

        return DimensionScore(
            name=self.name,
            score=self._score,
            passed=self.is_passed(),
            details=self._details
        )

    @staticmethod
    def _parse_date(date_str: str) -> date:
        """解析多种格式的日期字符串"""
        formats = [
            '%Y-%m-%d',
            '%Y/%m/%d',
            '%Y-%m-%dT%H:%M:%S',
            '%Y-%m-%d %H:%M:%S',
            '%Y%m%d',
            '%d-%m-%Y',
            '%d/%m/%Y'
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"无法解析日期: {date_str}")


class ConsistencyMetric(BaseMetric):
    """
    一致性评估器

    比较同一药品在不同数据源的相同字段值，评估跨源一致性。
    - 数值型：差异 < 阈值（如20%）视为一致
    - 枚举型：完全匹配视为一致
    """

    NUMERIC_THRESHOLD = 0.20
    COMPARE_FIELDS = [
        'half_life',
        'bioavailability',
        'molecular_weight',
        'dosage_form',
        'route_of_administration',
        'indication',
        'manufacturer',
        'approval_date'
    ]

    def __init__(self, threshold: float = 80.0, weight: float = 1.0,
                 numeric_threshold: float = 0.20,
                 compare_fields: Optional[List[str]] = None):
        super().__init__("一致性", threshold, weight)
        self.numeric_threshold = numeric_threshold
        self.compare_fields = compare_fields or self.COMPARE_FIELDS.copy()

    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估一致性：跨源字段吻合率

        计算公式：一致字段数 / 可比字段总数 × 100
        """
        sources = drug_result.sources
        if len(sources) < 2:
            self._score = 75.0
            self._details = {"warning": "数据源不足2个，无法充分评估"}
            return DimensionScore(
                name=self.name,
                score=75.0,
                passed=75.0 >= self.threshold,
                details=self._details
            )

        comparable_count = 0
        consistent_count = 0
        inconsistency_details = []

        source_names = list(sources.keys())

        for field_name in self.compare_fields:
            values_by_source = {}
            for src_name in source_names:
                value = sources[src_name].get(field_name)
                if value is not None and str(value).strip():
                    values_by_source[src_name] = value

            if len(values_by_source) < 2:
                continue

            comparable_count += 1
            is_consistent = self._check_consistency(values_by_source)

            if is_consistent:
                consistent_count += 1
            else:
                inconsistency_details.append({
                    "field": field_name,
                    "values": {k: str(v)[:50] for k, v in values_by_source.items()}
                })

        self._score = (consistent_count / comparable_count * 100) if comparable_count > 0 else 75.0
        self._details = {
            "total_comparable_fields": comparable_count,
            "consistent_fields": consistent_count,
            "inconsistencies": inconsistency_details[:10],
            "sources_compared": source_names
        }

        return DimensionScore(
            name=self.name,
            score=self._score,
            passed=self.is_passed(),
            details=self._details
        )

    def _check_consistency(self, values: Dict[str, Any]) -> bool:
        """检查一组值是否一致"""
        value_list = list(values.values())

        if self._is_numeric(value_list[0]):
            return self._check_numeric_consistency(value_list)
        else:
            return self._check_enum_consistency(value_list)

    def _is_numeric(self, value: Any) -> bool:
        """判断是否为数值型"""
        if isinstance(value, (int, float)):
            return True
        try:
            float(str(value))
            return True
        except (ValueError, TypeError):
            return False

    def _check_numeric_consistency(self, values: List[Any]) -> bool:
        """检查数值型一致性（差异 < 阈值）"""
        try:
            numeric_values = [float(v) for v in values]
            if len(numeric_values) < 2:
                return True

            avg = sum(numeric_values) / len(numeric_values)
            if avg == 0:
                return all(v == 0 for v in numeric_values)

            for v in numeric_values:
                if abs(v - avg) / abs(avg) > self.numeric_threshold:
                    return False
            return True
        except (ValueError, TypeError):
            return False

    def _check_enum_consistency(self, values: List[Any]) -> bool:
        """检查枚举型一致性（完全匹配）"""
        normalized = set(self._normalize_for_compare(v) for v in values)
        return len(normalized) == 1

    @staticmethod
    def _normalize_for_compare(value: Any) -> str:
        """标准化枚举值用于比较"""
        if value is None:
            return ""
        return str(value).strip().lower()


class ValidityMetric(BaseMetric):
    """
    有效性评估器

    检查数值范围合规性和枚举值合法性。
    包括：
    - 半衰期(t1/2): 0.5-1000h
    - 生物利用度(F): 0-100%
    - 分子量: 合理范围
    - 给药途径、剂型等枚举值合法性
    """

    VALIDATION_RULES = {
        'half_life': {
            'type': 'range',
            'min': 0.5,
            'max': 1000.0,
            'unit': 'h'
        },
        'bioavailability': {
            'type': 'range',
            'min': 0.0,
            'max': 100.0,
            'unit': '%'
        },
        'molecular_weight': {
            'type': 'range',
            'min': 50.0,
            'max': 5000.0,
            'unit': 'g/mol'
        }
    }

    VALID_ENUM_VALUES = {
        'route_of_administration': [
            'oral', 'intravenous', 'intramuscular', 'subcutaneous',
            'topical', 'inhalation', 'ophthalmic', 'nasal',
            '口服', '静脉注射', '肌肉注射', '皮下注射',
            '外用', '吸入', '眼用', '鼻用'
        ],
        'dosage_form': [
            'tablet', 'capsule', 'injection', 'solution',
            'suspension', 'cream', 'ointment', 'patch',
            '片剂', '胶囊', '注射剂', '溶液',
            '混悬液', '乳膏', '软膏', '贴剂'
        ]
    }

    def __init__(self, threshold: float = 85.0, weight: float = 1.0,
                 validation_rules: Optional[Dict] = None,
                 valid_enums: Optional[Dict] = None):
        super().__init__("有效性", threshold, weight)
        self.validation_rules = validation_rules or self.VALIDATION_RULES.copy()
        self.valid_enums = valid_enums or self.VALID_ENUM_VALUES.copy()

    def evaluate(self, drug_result: DrugResult) -> DimensionScore:
        """
        评估有效性：格式范围合规率

        计算公式：合规字段数 / 总字段数 × 100
        """
        sources = drug_result.sources
        if not sources:
            self._score = 0.0
            self._details = {"error": "无数据源"}
            return DimensionScore(name=self.name, score=0.0, passed=False, details=self._details)

        merged_data = CompletenessMetric._merge_all_sources(sources)
        total_checked = 0
        valid_count = 0
        violations = []

        for field_name, rule in self.validation_rules.items():
            value = merged_data.get(field_name)
            if value is not None and str(value).strip():
                total_checked += 1
                is_valid, detail = self._validate_range(value, field_name, rule)
                if is_valid:
                    valid_count += 1
                else:
                    violations.append(detail)

        for field_name, allowed_values in self.valid_enums.items():
            value = merged_data.get(field_name)
            if value is not None and str(value).strip():
                total_checked += 1
                is_valid, detail = self._validate_enum(value, field_name, allowed_values)
                if is_valid:
                    valid_count += 1
                else:
                    violations.append(detail)

        self._score = (valid_count / total_checked * 100) if total_checked > 0 else 75.0
        self._details = {
            "total_fields_checked": total_checked,
            "valid_fields": valid_count,
            "violations": violations[:15],
            "validation_rate": round(valid_count / total_checked * 100, 2) if total_checked > 0 else 0
        }

        return DimensionScore(
            name=self.name,
            score=self._score,
            passed=self.is_passed(),
            details=self._details
        )

    def _validate_range(self, value: Any, field_name: str, rule: Dict) -> Tuple[bool, Dict]:
        """验证数值范围"""
        try:
            num_value = float(value)
            min_val = rule.get('min')
            max_val = rule.get('max')

            if min_val is not None and num_value < min_val:
                return False, {
                    "field": field_name,
                    "type": "range_violation",
                    "value": num_value,
                    "expected_range": f"{min_val}-{max_val} {rule.get('unit', '')}",
                    "violation": "below_minimum"
                }

            if max_val is not None and num_value > max_val:
                return False, {
                    "field": field_name,
                    "type": "range_violation",
                    "value": num_value,
                    "expected_range": f"{min_val}-{max_val} {rule.get('unit', '')}",
                    "violation": "above_maximum"
                }

            return True, {}
        except (ValueError, TypeError):
            return False, {
                "field": field_name,
                "type": "invalid_format",
                "value": str(value)[:50],
                "expected": "numeric"
            }

    def _validate_enum(self, value: Any, field_name: str, allowed: List[str]) -> Tuple[bool, Dict]:
        """验证枚举值合法性"""
        normalized_value = str(value).strip().lower()

        for allowed_val in allowed:
            if normalized_value == allowed_val.lower():
                return True, {}

        return False, {
            "field": field_name,
            "type": "enum_violation",
            "value": str(value)[:50],
            "allowed_values": allowed[:8]
        }


class QualityScorer:
    """
    五维度质量评分器整合类

    整合五个维度的评估器，提供全面的药品数据质量评分。
    支持自定义阈值配置和雷达图数据生成。

    使用示例：
        scorer = QualityScorer()
        drug_data = DrugResult(
            drug_name="达格列净",
            sources={"fda_drugs": {...}, "ema": {...}},
            timestamp="2026-03-28"
        )
        quality_score = scorer.score(drug_data)
        print(quality_score.overall_score)
        radar = quality_score.get_radar_data()
    """

    DEFAULT_THRESHOLDS = {
        'accuracy': 85.0,
        'completeness': 85.0,
        'timeliness': 75.0,
        'consistency': 80.0,
        'validity': 85.0
    }

    DIMENSION_NAMES_CN = {
        'accuracy': '准确性',
        'completeness': '完整性',
        'timeliness': '及时性',
        'consistency': '一致性',
        'validity': '有效性'
    }

    def __init__(
        self,
        thresholds: Optional[Dict[str, float]] = None,
        weights: Optional[Dict[str, float]] = None,
        target_scores: Optional[Dict[str, float]] = None
    ):
        """
        初始化质量评分器

        Args:
            thresholds: 各维度阈值配置 {dimension_name: threshold}
            weights: 各维度权重配置 {dimension_name: weight}
            target_scores: 目标分数配置（用于特定药品）
        """
        self.thresholds = {**self.DEFAULT_THRESHOLDS, **(thresholds or {})}
        self.weights = weights or {
            'accuracy': 1.0,
            'completeness': 1.0,
            'timeliness': 0.8,
            'consistency': 1.0,
            'validity': 1.0
        }
        self.target_scores = target_scores or {}
        self._metrics = self._initialize_metrics()

    def _initialize_metrics(self) -> Dict[str, BaseMetric]:
        """初始化各维度评估器"""
        return {
            'accuracy': AccuracyMetric(
                threshold=self.thresholds.get('accuracy', 85.0),
                weight=self.weights.get('accuracy', 1.0)
            ),
            'completeness': CompletenessMetric(
                threshold=self.thresholds.get('completeness', 85.0),
                weight=self.weights.get('completeness', 1.0)
            ),
            'timeliness': TimelinessMetric(
                threshold=self.thresholds.get('timeliness', 75.0),
                weight=self.weights.get('timeliness', 0.8)
            ),
            'consistency': ConsistencyMetric(
                threshold=self.thresholds.get('consistency', 80.0),
                weight=self.weights.get('consistency', 1.0)
            ),
            'validity': ValidityMetric(
                threshold=self.thresholds.get('validity', 85.0),
                weight=self.weights.get('validity', 1.0)
            )
        }

    def score(self, drug_result: DrugResult) -> QualityScore:
        """
        对药品数据进行五维度质量评分

        Args:
            drug_result: 药品数据结果对象

        Returns:
            QualityScore 对象，包含各维度分数和综合信息
        """
        dimensions = {}
        weighted_sum = 0.0
        total_weight = 0.0

        for metric_name, metric in self._metrics.items():
            dimension_score = metric.evaluate(drug_result)
            dimensions[metric_name] = dimension_score

            weight = self.weights.get(metric_name, 1.0)
            weighted_sum += dimension_score.score * weight
            total_weight += weight

        overall_score = weighted_sum / total_weight if total_weight > 0 else 0.0

        radar_data = self._generate_radar_data(dimensions)

        quality_score = QualityScore(
            drug_name=drug_result.drug_name,
            overall_score=overall_score,
            dimensions=dimensions,
            radar_data=radar_data
        )

        return quality_score

    def _generate_radar_data(self, dimensions: Dict[str, DimensionScore]) -> Dict[str, Any]:
        """
        生成雷达图数据

        返回可用于 matplotlib/echarts 的标准数据结构。

        Returns:
            雷达图数据字典，包含：
            - indicators: 指标列表
            - values: 各维度得分
            - labels: 中文标签
        """
        dimension_order = ['accuracy', 'completeness', 'timeliness', 'consistency', 'validity']

        indicators = []
        values = []
        labels = []

        for dim_key in dimension_order:
            if dim_key in dimensions:
                dim = dimensions[dim_key]
                cn_name = self.DIMENSION_NAMES_CN.get(dim_key, dim_key)
                indicators.append({
                    "name": cn_name,
                    "max": dim.max_score,
                    "key": dim_key
                })
                values.append(round(dim.score, 2))
                labels.append(cn_name)

        radar_data = {
            "indicators": indicators,
            "values": values,
            "labels": labels,
            "chart_config": {
                "title": "药品数据质量五维度评估",
                "shape": "polygon",
                "radius": "65%",
                "split_number": 5
            },
            "echarts_option": self._build_echarts_option(indicators, values, labels),
            "matplotlib_data": {
                "categories": labels,
                "values": values,
                "num_vars": len(labels)
            }
        }

        return radar_data

    @staticmethod
    def _build_echarts_option(indicators: List[Dict], values: List[float],
                              labels: List[str]) -> Dict[str, Any]:
        """
        构建 ECharts 雷达图配置选项

        可直接用于 ECharts 实例的 setOption 方法。
        """
        echarts_indicators = [
            {"name": ind["name"], "max": ind["max"]}
            for ind in indicators
        ]

        option = {
            "title": {"text": "药品数据质量五维度评估"},
            "tooltip": {},
            "legend": {"data": ["质量评分"]},
            "radar": {
                "indicator": echarts_indicators,
                "shape": "polygon",
                "radius": "65%",
                "splitNumber": 5
            },
            "series": [{
                "name": "质量评分",
                "type": "radar",
                "data": [{"value": values, "name": "质量评分"}]
            }]
        }

        return option

    def get_target_evaluation(self, drug_name: str, quality_score: QualityScore) -> Dict[str, Any]:
        """
        根据目标值评估药品是否达标

        三药品目标值：
          - 达格列净: 各维度 ≥ 85 分
          - 西格列汀二甲双胍: 各维度 ≥ 80 分
          - 巴瑞替尼: 各维度 ≥ 75 分

        Args:
            drug_name: 药品名称
            quality_score: 质量评分结果

        Returns:
            达标评估结果字典
        """
        default_targets = {
            '达格列净': 85.0,
            'dapagliflozin': 85.0,
            '西格列汀二甲双胍': 80.0,
            'sitagliptin_metformin': 80.0,
            '巴瑞替尼': 75.0,
            'baricitinib': 75.0
        }

        target = self.target_scores.get(drug_name) or default_targets.get(drug_name, 80.0)

        dimension_results = {}
        all_passed = True
        failed_dimensions = []

        for dim_name, dim_score in quality_score.dimensions.items():
            dim_passed = dim_score.score >= target
            dimension_results[dim_name] = {
                "score": dim_score.score,
                "target": target,
                "passed": dim_passed,
                "gap": round(target - dim_score.score, 2) if not dim_passed else 0
            }
            if not dim_passed:
                all_passed = False
                failed_dimensions.append(dim_name)

        evaluation = {
            "drug_name": drug_name,
            "target_score": target,
            "overall_passed": all_passed,
            "failed_dimensions": failed_dimensions,
            "dimensions_detail": dimension_results,
            "recommendation": self._generate_recommendation(all_passed, failed_dimensions, target)
        }

        return evaluation

    @staticmethod
    def _generate_recommendation(all_passed: bool, failed_dims: List[str],
                                 target: float) -> str:
        """生成改进建议"""
        if all_passed:
            return f"✅ 所有维度均达到目标分 {target} 分，数据质量优秀"

        dim_cn_map = {
            'accuracy': '准确性',
            'completeness': '完整性',
            'timeliness': '及时性',
            'consistency': '一致性',
            'validity': '有效性'
        }

        failed_cn = [dim_cn_map.get(d, d) for d in failed_dims]
        return (f"⚠️ 以下维度未达目标分 {target} 分：{', '.join(failed_cn)}\n"
                f"建议重点改进这些维度的数据质量")

    def configure_dimension(self, dimension_name: str, **kwargs) -> None:
        """
        动态配置指定维度的参数

        Args:
            dimension_name: 维度名称
            **kwargs: 要修改的参数（threshold, weight 等）
        """
        if dimension_name in self._metrics:
            metric = self._metrics[dimension_name]
            for key, value in kwargs.items():
                if hasattr(metric, key):
                    setattr(metric, key, value)

    def get_metric(self, dimension_name: str) -> Optional[BaseMetric]:
        """
        获取指定维度的评估器实例

        Args:
            dimension_name: 维度名称

        Returns:
            评估器实例，不存在则返回 None
        """
        return self._metrics.get(dimension_name)


def create_quality_scorer(**kwargs) -> QualityScorer:
    """
    工厂函数：创建默认配置的质量评分器

    Args:
        **kwargs: 传递给 QualityScorer 的参数

    Returns:
        QualityScorer 实例
    """
    return QualityScorer(**kwargs)
