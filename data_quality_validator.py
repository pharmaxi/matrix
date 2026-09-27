"""
data_quality_validator.py — PharmaIntel 数据质量校验框架

功能：
- 定义11个数据源的字段 Schema 和验证规则
- 对每个数据源返回的数据进行存在性、类型、格式、合理性检查
- 计算质量评分（完整性/准确性/一致性/时效性）
- 生成质量报告，集成到 Pipeline 流程

使用方法：
    from data_quality_validator import validate_all_datasources, generate_quality_report

    results = validate_all_datasources(task_id, pipeline_data)
    report = generate_quality_report(results)

技术约束：
- 纯 Python 标准库 + dataclasses（无新依赖）
- 性能：<100ms 完成单数据源校验
- 向后兼容：只读取和分析，不修改原数据
- 容错性：单个数据源校验失败不影响其他数据源

作者：PharmaIntel Team
版本：v1.0.0 (2026-04-03)
"""

from __future__ import annotations

import re
import time
import logging
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set, Tuple
from datetime import datetime, timezone
from enum import Enum

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# 常量定义
# ═══════════════════════════════════════════════════════════

PLACEHOLDER_VALUES: Set[str] = {
    "N/A", "n/a", "NA", "na", "-", "—", "", "null", "NULL",
    "None", "none", "待补充", "暂无", "unknown", "Unknown",
    "TBD", "tbd", "N\\A", "\\N", "无", "Not available",
    "Not specified", "not found",
}

VALID_STATUSES: Set[str] = {"success", "error", "not_found", "skipped", "partial"}

DATE_PATTERN = re.compile(
    r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|^\d{4}\d{2}\d{2}"
    r"|^\d{1,2}[-/]\d{1,2}[-/]\d{4}"
)

URL_PATTERN = re.compile(r"^https?://[^\s<>\"']+$")

ERROR_KEYWORDS = {"timeout", "error", "exception", "fail", "connect", "refused", "reset", "abort"}


def _is_error_response(data: dict) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("status") == "error":
        return True
    for key in ("error", "exception", "Error", "message"):
        if key in data and data[key]:
            val = str(data[key]).lower()
            if any(kw in val for kw in ERROR_KEYWORDS):
                return True
    return False


def _is_not_found_response(data: dict) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("status") == "not_found":
        return True
    if data.get("not_found") is True:
        return True
    return False


class Severity(Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass
class ValidationIssue:
    """单个校验问题"""

    field: str
    severity: str
    message: str
    actual_value: Any = None
    expected: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ValidationResult:
    """单个数据源的校验结果"""

    source_id: str = ""
    is_valid: bool = False
    score: float = 0.0
    completeness_score: float = 0.0
    accuracy_score: float = 0.0
    consistency_score: float = 0.0
    timeliness_score: float = 0.0
    issues: List[ValidationIssue] = field(default_factory=list)
    missing_fields: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    validated_at: float = field(default_factory=time.time)
    validation_time_ms: float = 0.0
    data_status: str = "unknown"

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "is_valid": self.is_valid,
            "score": round(self.score, 1),
            "completeness_score": round(self.completeness_score, 1),
            "accuracy_score": round(self.accuracy_score, 1),
            "consistency_score": round(self.consistency_score, 1),
            "timeliness_score": round(self.timeliness_score, 1),
            "data_status": self.data_status,
            "issues_count": len(self.issues),
            "issues": [i.to_dict() for i in self.issues],
            "missing_fields": self.missing_fields,
            "warnings_count": len(self.warnings),
            "warnings": self.warnings,
            "validated_at": self.validated_at,
            "validation_time_ms": round(self.validation_time_ms, 2),
        }


@dataclass
class QualityReport:
    """整体质量报告"""

    task_id: str = ""
    drug_name: str = ""
    overall_score: float = 0.0
    datasource_count: int = 0
    valid_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    effective_sources_count: int = 0
    total_sources_count: int = 0
    results: Dict[str, ValidationResult] = field(default_factory=dict)
    generated_at: float = field(default_factory=time.time)
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "drug_name": self.drug_name,
            "overall_score": round(self.overall_score, 1),
            "datasource_count": self.datasource_count,
            "valid_count": self.valid_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "effective_sources_count": self.effective_sources_count,
            "total_sources_count": self.total_sources_count,
            "results": {k: v.to_dict() for k, v in self.results.items()},
            "generated_at": self.generated_at,
            "summary": self.summary,
        }


# ═══════════════════════════════════════════════════════════
# 字段规则定义
# ═══════════════════════════════════════════════════════════

@dataclass
class FieldRule:
    """字段验证规则"""

    name: str
    type: type = str
    required: bool = False
    min_length: int = 0
    max_length: int = 0
    allowed_values: Optional[Set[str]] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None
    description: str = ""


# ═══════════════════════════════════════════════════════════
# 11个数据源的 Schema 定义
# ═══════════════════════════════════════════════════════════

DATASOURCE_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "cde_reflisted": {
        "name": "CDE 参比制剂目录",
        "name_en": "CDE Reference Listed Drugs",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="reference_drugs", type=list, required=False),
            FieldRule(name="total_count", type=int, required=False, min_value=0),
            FieldRule(name="exact_count", type=int, required=False, min_value=0),
            FieldRule(name="note", type=str, required=False, min_length=5),
        ],
        "list_fields": ["reference_drugs"],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "fda_drugs": {
        "name": "FDA openFDA",
        "name_en": "FDA openFDA Drug Label",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="products", type=list, required=False),
            FieldRule(name="brand_name", type=str, required=False, min_length=2),
            FieldRule(name="generic_name", type=str, required=False, min_length=2),
            FieldRule(name="manufacturer", type=str, required=False, min_length=2),
            FieldRule(name="application_number", type=str, required=False, pattern=r"^NDA\d+|ANDA\d+"),
            FieldRule(name="pk_parameters", type=str, required=False, min_length=20),
            FieldRule(name="clinical_pharmacology", type=str, required=False, min_length=20),
            FieldRule(name="indications", type=str, required=False, min_length=10),
            FieldRule(name="pk_parsed", type=dict, required=False),
        ],
        "list_fields": ["products"],
        "nested_fields": {
            "products": [
                FieldRule(name="brand_name", type=str, required=True, min_length=1),
                FieldRule(name="generic_name", type=str, required=True, min_length=1),
                FieldRule(name="manufacturer", type=str, required=True, min_length=1),
                FieldRule(name="route", type=str, required=False),
                FieldRule(name="pk_parameters", type=str, required=False, min_length=10),
            ]
        },
        "score_weights": {"completeness": 0.35, "accuracy": 0.35, "consistency": 0.20, "timeliness": 0.10},
    },

    "fda_guidance": {
        "name": "FDA PSG (Product-Specific Guidance)",
        "name_en": "FDA Bioequivalence Guidance",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="has_psg", type=bool, required=True),
            FieldRule(name="psg_url", type=str, required=False),
            FieldRule(name="be_study_type", type=str, required=False, min_length=3),
            FieldRule(name="study_design", type=str, required=False, min_length=3),
            FieldRule(name="rld_name", type=str, required=False),
            FieldRule(name="rs_name", type=str, required=False),
            FieldRule(name="note", type=str, required=False, min_length=5),
        ],
        "list_fields": [],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "cde_trials": {
        "name": "CDE 临床试验登记",
        "name_en": "CDE Clinical Trials Registry",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="trials", type=list, required=False),
            FieldRule(name="note", type=str, required=False, min_length=3),
        ],
        "list_fields": ["trials"],
        "nested_fields": {
            "trials": [
                FieldRule(name="trial_id", type=str, required=True, min_length=3),
                FieldRule(name="title", type=str, required=True, min_length=5),
                FieldRule(name="status", type=str, required=True,
                         allowed_values={"招募中", "已完成", "终止", "暂停", "进行中",
                                        "Recruiting", "Completed", "Terminated", "Suspended",
                                        "Active, not recruiting", " recruiting"}),
                FieldRule(name="sponsor", type=str, required=True, min_length=2),
                FieldRule(name="enrollment", type=int, required=False, min_value=1),
            ]
        },
        "score_weights": {"completeness": 0.45, "accuracy": 0.30, "consistency": 0.15, "timeliness": 0.10},
    },

    "ema": {
        "name": "EMA 欧洲药品管理局",
        "name_en": "European Medicines Agency",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="products", type=list, required=False),
            FieldRule(name="total_count", type=int, required=False, min_value=0),
            FieldRule(name="note", type=str, required=False, min_length=5),
        ],
        "list_fields": ["products"],
        "nested_fields": {
            "products": [
                FieldRule(name="product_name", type=str, required=True, min_length=1),
                FieldRule(name="active_substance", type=str, required=True, min_length=1),
                FieldRule(name="authorisation_status", type=str, required=False),
                FieldRule(name="atc_code", type=str, required=False, pattern=r"^[A-Z]\d{2}[A-Z]\d{2}[A-Z]"),
            ]
        },
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "pmda": {
        "name": "PMDA 日本药品医疗器械局",
        "name_en": "PMDA (Japan)",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="products", type=list, required=False),
            FieldRule(name="note", type=str, required=False, min_length=3),
            FieldRule(name="error_detail", type=str, required=False),
        ],
        "list_fields": ["products"],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "nmpa": {
        "name": "NMPA 中国药监局",
        "name_en": "NMPA (China)",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="products", type=list, required=False),
            FieldRule(name="note", type=str, required=False, min_length=3),
        ],
        "list_fields": ["products"],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "pubmed": {
        "name": "PubMed 医学文献数据库",
        "name_en": "PubMed Literature Database",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="articles", type=list, required=False),
            FieldRule(name="count", type=int, required=False, min_value=0),
            FieldRule(name="search_term", type=str, required=False, min_length=3),
        ],
        "list_fields": ["articles"],
        "nested_fields": {
            "articles": [
                FieldRule(name="pmid", type=str, required=True, min_length=1, pattern=r"^\d+$"),
                FieldRule(name="title", type=str, required=True, min_length=10),
                FieldRule(name="authors", type=str, required=False, min_length=3),
                FieldRule(name="journal", type=str, required=False, min_length=2),
                FieldRule(name="abstract", type=str, required=False, min_length=20),
                FieldRule(name="publication_date", type=str, required=False),
            ]
        },
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.15, "timeliness": 0.15},
    },

    "dailymed": {
        "name": "DailyMed 药品标签",
        "name_en": "DailyMed Drug Labels",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="products", type=list, required=False),
            FieldRule(name="label_content", type=str, required=False, min_length=50),
            FieldRule(name="active_ingredients", type=list, required=False),
            FieldRule(name="note", type=str, required=False, min_length=3),
        ],
        "list_fields": ["products", "active_ingredients"],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "cde_consistency": {
        "name": "CDE 一致性评价公示",
        "name_en": "CDE Consistency Evaluation",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="passed_records", type=list, required=False),
            FieldRule(name="task_records", type=list, required=False),
            FieldRule(name="total_passed", type=int, required=False, min_value=0),
            FieldRule(name="total_tasks", type=int, required=False, min_value=0),
            FieldRule(name="total_count", type=int, required=False, min_value=0),
            FieldRule(name="source_url", type=str, required=False, pattern=r"^https?://"),
            FieldRule(name="note", type=str, required=False, min_length=5),
        ],
        "list_fields": ["passed_records", "task_records"],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "fda_review": {
        "name": "FDA Clinical Pharmacology Review",
        "name_en": "FDA Review Documents",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values=VALID_STATUSES),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="source", type=str, required=True, min_length=2),
            FieldRule(name="review_data", type=dict, required=False),
            FieldRule(name="pk_summary", type=str, required=False, min_length=20),
            FieldRule(name="bioavailability", type=(str, float, int), required=False),
            FieldRule(name="note", type=str, required=False, min_length=3),
            FieldRule(name="error_detail", type=str, required=False),
        ],
        "list_fields": [],
        "score_weights": {"completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10},
    },

    "ich_m13a": {
        "name": "ICH M13A 低风险豁免评估",
        "name_en": "ICH M13A Low-Risk Waiver Assessment",
        "required_fields": [
            FieldRule(name="status", type=str, required=True, allowed_values={"success", "error", "skipped"}),
            FieldRule(name="drug_name", type=str, required=True, min_length=2),
            FieldRule(name="is_low_risk", type=bool, required=True),
            FieldRule(name="confidence", type=str, required=False,
                     allowed_values={"high", "medium", "low"}),
            FieldRule(name="note", type=str, required=False, min_length=5),
            FieldRule(name="context", type=str, required=False),
        ],
        "list_fields": [],
        "score_weights": {"completeness": 0.35, "accuracy": 0.35, "consistency": 0.20, "timeliness": 0.10},
    },
}


# ═══════════════════════════════════════════════════════════
# 核心校验函数
# ═══════════════════════════════════════════════════════════

def _is_placeholder(value: Any) -> bool:
    """判断值是否为占位符或空值"""
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "":
            return True
        return stripped in PLACEHOLDER_VALUES
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def _check_type(value: Any, expected_type: type) -> bool:
    """类型检查（支持多种类型的联合）"""
    if value is None:
        return True
    if isinstance(expected_type, tuple):
        return any(isinstance(value, t) for t in expected_type)
    try:
        if expected_type is bool and isinstance(value, (bool, int)):
            return isinstance(value, bool) or value in (0, 1, True, False)
        return isinstance(value, expected_type)
    except Exception:
        return False


def _check_string_format(value: str, rule: FieldRule) -> List[str]:
    """字符串格式检查"""
    errors = []
    if not isinstance(value, str):
        return errors

    if rule.min_length > 0 and len(value.strip()) < rule.min_length:
        errors.append(f"长度不足: 实际{len(value.strip())}字符, 要求≥{rule.min_length}")

    if rule.max_length > 0 and len(value) > rule.max_length:
        errors.append(f"超长: 实际{len(value)}字符, 要求≤{rule.max_length}")

    if rule.pattern:
        if not re.match(rule.pattern, str(value)):
            errors.append(f"格式不匹配模式: {rule.pattern}")

    return errors


def _check_numeric_range(value: Any, rule: FieldRule) -> List[str]:
    """数值范围检查"""
    errors = []
    try:
        num_val = float(value)
        if rule.min_value is not None and num_val < rule.min_value:
            errors.append(f"值过小: 实际{num_val}, 要求≥{rule.min_value}")
        if rule.max_value is not None and num_val > rule.max_value:
            errors.append(f"值过大: 实际{num_val}, 要求≤{rule.max_value}")
    except (TypeError, ValueError):
        pass
    return errors


def _validate_field(data: Dict[str, Any], rule: FieldRule) -> Tuple[bool, List[ValidationIssue]]:
    """
    校验单个字段

    Returns:
        (is_valid, issues_list)
    """
    issues: List[ValidationIssue] = []
    field_name = rule.name
    value = data.get(field_name)

    # 存在性检查
    if rule.required:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.ERROR.value,
                message=f"必填字段缺失",
                actual_value=value,
                expected=f"{rule.type.__name__}(必填)"
            ))
            return False, issues

        if _is_placeholder(value):
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.ERROR.value,
                message=f"必填字段为占位符值",
                actual_value=str(value)[:50],
                expected="有效非空值"
            ))

    # 空值的可选字段跳过后续检查
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return len(issues) == 0, issues

    # 类型检查
    if not _check_type(value, rule.type):
        issues.append(ValidationIssue(
            field=field_name,
            severity=Severity.WARNING.value,
            message=f"类型不匹配",
            actual_value=f"{type(value).__name__}: {str(value)[:50]}",
            expected=rule.type.__name__
        ))

    # 枚举值检查
    if rule.allowed_values and isinstance(value, str):
        if value.strip() not in rule.allowed_values:
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.WARNING.value,
                message=f"不在允许值列表中",
                actual_value=value,
                expected=f"one of {sorted(rule.allowed_values)}"
            ))

    # 字符串格式检查
    if isinstance(value, str):
        format_errors = _check_string_format(value, rule)
        for err in format_errors:
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.WARNING.value,
                message=err,
                actual_value=value[:50],
                expected=f"min_len={rule.min_length}, max_len={rule.max_length}, pattern={rule.pattern}"
            ))

    # 数值范围检查
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        range_errors = _check_numeric_range(value, rule)
        for err in range_errors:
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.WARNING.value,
                message=err,
                actual_value=value,
                expected=f"[{rule.min_value}, {rule.max_value}]"
            ))

    # URL 格式检查（可选）
    if field_name.lower() in ("url", "psg_url", "source_url") and isinstance(value, str):
        if value and not URL_PATTERN.match(value):
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.WARNING.value,
                message="URL 格式可能无效",
                actual_value=value[:80],
                expected="http(s)://..."
            ))

    # 日期格式检查（可选）
    if "date" in field_name.lower() and isinstance(value, str):
        if value and not DATE_PATTERN.match(value):
            issues.append(ValidationIssue(
                field=field_name,
                severity=Severity.WARNING.value,
                message="日期格式可能无效",
                actual_value=value[:30],
                expected="YYYY-MM-DD 或类似格式"
            ))

    is_valid = all(i.severity != Severity.ERROR.value for i in issues)
    return is_valid, issues


def _validate_nested_items(items: List[Any], rules: List[FieldRule], parent_field: str) -> List[ValidationIssue]:
    """校验列表中的嵌套对象"""
    issues: List[ValidationIssue] = []

    if not items:
        return issues

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            issues.append(ValidationIssue(
                field=f"{parent_field}[{idx}]",
                severity=Severity.WARNING.value,
                message="列表项不是字典类型",
                actual_value=type(item).__name__,
                expected="dict"
            ))
            continue

        for rule in rules:
            valid, item_issues = _validate_field(item, rule)
            for issue in item_issues:
                issue.field = f"{parent_field}[{idx}].{issue.field}"
                issues.append(issue)

    return issues


def validate_datasource_data(source_id: str, data: Any) -> ValidationResult:
    """
    校验单个数据源的数据质量

    Args:
        source_id: 数据源标识符（如 'fda_drugs', 'ema' 等）
        data: 待校验的数据（通常是 dict）

    Returns:
        ValidationResult 包含详细的校验结果和评分
    """
    start_time = time.time()

    result = ValidationResult(source_id=source_id)

    if _is_error_response(data):
        result.score = 0.0
        result.is_valid = False
        result.data_status = "error"
        error_msg = data.get("error", "未知错误")
        error_detail = data.get("error_detail", "")
        result.issues.append(ValidationIssue(
            field="_data_status",
            severity=Severity.ERROR.value,
            message=f"数据源返回错误响应: {error_msg}",
            actual_value=f"{error_msg} | {error_detail}" if error_detail else error_msg,
            expected="有效药品数据"
        ))
        result.validation_time_ms = (time.time() - start_time) * 1000
        return result

    if _is_not_found_response(data):
        result.score = -1.0
        result.is_valid = False
        result.data_status = "not_found"
        result.issues.append(ValidationIssue(
            field="_data_status",
            severity=Severity.WARNING.value,
            message="数据源未找到匹配数据",
            actual_value="not_found",
            expected="有效药品数据或空结果"
        ))
        result.validation_time_ms = (time.time() - start_time) * 1000
        return result

    schema = DATASOURCE_SCHEMAS.get(source_id)
    if not schema:
        result.warnings.append(f"未知数据源: {source_id}, 跳过校验")
        result.score = 0.0
        result.validation_time_ms = (time.time() - start_time) * 1000
        return result

    # 处理空数据或非字典数据
    if data is None:
        result.issues.append(ValidationIssue(
            field="_root",
            severity=Severity.ERROR.value,
            message="数据为 null",
            actual_value=None,
            expected="dict with fields"
        ))
        result.score = 0.0
        result.validation_time_ms = (time.time() - start_time) * 1000
        return result

    if not isinstance(data, dict):
        result.issues.append(ValidationIssue(
            field="_root",
            severity=Severity.ERROR.value,
            message=f"数据类型错误: 期望 dict, 实际 {type(data).__name__}",
            actual_value=type(data).__name__,
            expected="dict"
        ))
        result.score = 0.0
        result.validation_time_ms = (time.time() - start_time) * 1000
        return result

    field_rules: List[FieldRule] = schema["required_fields"]
    list_fields: List[str] = schema.get("list_fields", [])
    nested_fields: Dict[str, List[FieldRule]] = schema.get("nested_fields", {})

    total_required = sum(1 for r in field_rules if r.required)
    total_optional = sum(1 for r in field_rules if not r.required)
    required_present = 0
    optional_present = 0
    accuracy_passes = 0
    accuracy_checks = 0

    # 逐字段校验
    for rule in field_rules:
        is_valid, issues = _validate_field(data, rule)
        result.issues.extend(issues)

        if rule.required:
            value = data.get(rule.name)
            if value is not None and not _is_placeholder(value):
                required_present += 1
            else:
                result.missing_fields.append(rule.name)
        else:
            value = data.get(rule.name)
            if value is not None and not _is_placeholder(value):
                optional_present += 1

        if data.get(rule.name) is not None and not _is_placeholder(data.get(rule.name)):
            accuracy_checks += 1
            if is_valid:
                accuracy_passes += 1

    # 列表字段校验
    for list_field in list_fields:
        items = data.get(list_field)
        if items is None:
            continue

        if not isinstance(items, list):
            result.issues.append(ValidationIssue(
                field=list_field,
                severity=Severity.WARNING.value,
                message="期望列表类型",
                actual_value=type(items).__name__,
                expected="list"
            ))
            continue

        if list_field in nested_fields:
            nested_issues = _validate_nested_items(items, nested_fields[list_field], list_field)
            result.issues.extend(nested_issues)

        elif len(items) == 0 and list_field in [r.name for r in field_rules if r.required]:
            result.warnings.append(f"列表字段 '{list_field}' 为空")

    # 计算各项得分
    weights = schema.get("score_weights", {
        "completeness": 0.40, "accuracy": 0.30, "consistency": 0.20, "timeliness": 0.10
    })

    # 完整性得分
    if total_required > 0:
        result.completeness_score = (required_present / total_required) * 80 + \
                                    (optional_present / max(total_optional, 1)) * 20
    else:
        result.completeness_score = 60.0

    result.completeness_score = min(100.0, max(0.0, result.completeness_score))

    # 准确性得分
    if accuracy_checks > 0:
        result.accuracy_score = (accuracy_passes / accuracy_checks) * 100
    else:
        result.accuracy_score = 30.0

    result.accuracy_score = min(100.0, max(0.0, result.accuracy_score))

    # 一致性得分（基于跨字段逻辑检查）
    result.consistency_score = _calculate_consistency_score(source_id, data, result.issues)

    # 时效性得分（如果有时间戳字段）
    result.timeliness_score = _calculate_timeliness_score(source_id, data)

    # 加权总分
    result.score = (
        result.completeness_score * weights.get("completeness", 0.40) +
        result.accuracy_score * weights.get("accuracy", 0.30) +
        result.consistency_score * weights.get("consistency", 0.20) +
        result.timeliness_score * weights.get("timeliness", 0.10)
    )

    # 判定是否有效（>=60分且无ERROR级别问题）
    error_issues = [i for i in result.issues if i.severity == Severity.ERROR.value]
    result.is_valid = result.score >= 60.0 and len(error_issues) == 0

    # 收集 warnings
    result.warnings = [i.message for i in result.issues if i.severity == Severity.WARNING.value]

    result.data_status = "success"
    result.validation_time_ms = (time.time() - start_time) * 1000

    logger.debug(
        f"[QualityValidator] {source_id}: score={result.score:.1f}, "
        f"valid={result.is_valid}, issues={len(result.issues)}, "
        f"time={result.validation_time_ms:.1f}ms"
    )

    return result


def _calculate_consistency_score(source_id: str, data: Dict[str, Any], issues: List[ValidationIssue]) -> float:
    """
    计算一致性得分

    检查项：
    - status 与实际内容的一致性
    - 数量字段之间的逻辑关系
    - 跨字段的语义一致性
    """
    score = 50.0
    deductions = 0.0

    status = data.get("status", "")

    # status='success' 但没有实质内容
    if status == "success":
        has_content = any([
            v is not None and not _is_placeholder(v)
            for k, v in data.items()
            if k not in ("status", "drug_name", "source", "start_time", "end_time", "duration_seconds")
        ])
        if not has_content:
            deductions += 25.0
            issues.append(ValidationIssue(
                field="status",
                severity=Severity.WARNING.value,
                message="status=success 但缺少实质数据内容",
                actual_value=status,
                expected="success 时应有数据内容"
            ))

    # 特定数据源的一致性检查
    if source_id == "cde_reflisted":
        total = data.get("total_count", 0)
        exact = data.get("exact_count", 0)
        approx = data.get("approximate_count", 0)
        if total > 0 and exact + approx != total and approx != 0:
            deductions += 10.0

    if source_id == "pubmed":
        count = data.get("count", 0)
        articles = data.get("articles", [])
        if count > 0 and articles and len(articles) != count:
            deductions += 8.0

    if source_id == "cde_consistency":
        passed = data.get("total_passed", 0)
        tasks = data.get("total_tasks", 0)
        total = data.get("total_count", 0)
        if passed + tasks != total and total > 0:
            deductions += 8.0

    if source_id == "fda_guidance":
        has_psg = data.get("has_psg", False)
        psg_url = data.get("psg_url", "")
        if has_psg and not psg_url:
            deductions += 12.0
            issues.append(ValidationIssue(
                field="psg_url",
                severity=Severity.WARNING.value,
                message="has_psg=True 但 psg_url 为空",
                actual_value=psg_url,
                expected="有效的 PSG URL"
            ))

    if source_id == "fda_drugs":
        products = data.get("products", [])
        brand = data.get("brand_name", "")
        if products and not brand:
            deductions += 5.0

    return max(0.0, min(100.0, score - deductions))


def _calculate_timeliness_score(source_id: str, data: Dict[str, Any]) -> float:
    """
    计算时效性得分

    检查项：
    - 是否有时间戳字段
    - 时间戳是否在合理范围内（最近5年内）
    """
    base_score = 40.0
    now = time.time()

    time_fields = ["start_time", "end_time", "completed_at", "updated_at",
                    "publication_date", "last_updated"]

    for tf in time_fields:
        value = data.get(tf)
        if not value:
            continue

        try:
            if isinstance(value, (int, float)):
                ts = value
            elif isinstance(value, str):
                if "T" in value:
                    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    ts = dt.timestamp()
                else:
                    base_score += 5.0
                    continue
            else:
                continue

            age_days = (now - ts) / 86400

            if 0 <= age_days <= 30:
                base_score = min(100.0, base_score + 15.0)
            elif age_days <= 365:
                base_score = min(100.0, base_score + 10.0)
            elif age_days <= 1825:  # 5年
                base_score = min(100.0, base_score + 5.0)
            else:
                base_score = max(50.0, base_score - 10.0)

        except (ValueError, TypeError, OSError):
            pass

    return min(100.0, max(0.0, base_score))


# ═══════════════════════════════════════════════════════════
# 批量校验与报告生成
# ═══════════════════════════════════════════════════════════

def validate_all_datasources(task_id: str, pipeline_data: Dict[str, Any]) -> Dict[str, ValidationResult]:
    """
    批量校验所有数据源

    Args:
        task_id: 任务 ID
        pipeline_data: Pipeline 返回的完整数据字典（包含各数据源结果）

    Returns:
        dict: {source_id: ValidationResult}
    """
    results: Dict[str, ValidationResult] = {}
    drug_name = pipeline_data.get("drug_name", "unknown")

    logger.info(f"[QualityValidator-{task_id}] 开始批量校验, 药品: {drug_name}")

    validated_count = 0
    total_time = 0.0

    for source_id, schema_info in DATASOURCE_SCHEMAS.items():
        try:
            ds_data = pipeline_data.get(source_id) or pipeline_data.get("data", {}).get(source_id)

            if ds_data is None:
                result = ValidationResult(source_id=source_id)
                result.score = 0.0
                result.issues.append(ValidationIssue(
                    field="_root",
                    severity=Severity.ERROR.value,
                    message="数据源未返回数据",
                    actual_value=None,
                    expected="dict with data"
                ))
                result.missing_fields = [r.name for r in schema_info["required_fields"] if r.required]
                results[source_id] = result
                continue

            result = validate_datasource_data(source_id, ds_data)
            results[source_id] = result
            validated_count += 1
            total_time += result.validation_time_ms

        except Exception as e:
            logger.error(f"[QualityValidator-{task_id}] {source_id} 校验异常: {e}")
            error_result = ValidationResult(source_id=source_id)
            error_result.score = 0.0
            error_result.issues.append(ValidationIssue(
                field="_exception",
                severity=Severity.ERROR.value,
                message=f"校验过程异常: {str(e)}",
                expected="正常完成校验"
            ))
            results[source_id] = error_result

    logger.info(
        f"[QualityValidator-{task_id}] 批量校验完成: "
        f"{validated_count} 个数据源, 总耗时 {total_time:.1f}ms"
    )

    return results


def generate_quality_report(results: Dict[str, ValidationResult],
                            task_id: str = "",
                            drug_name: str = "") -> QualityReport:
    """
    生成质量报告

    Args:
        results: validate_all_datasources() 的返回值
        task_id: 任务 ID
        drug_name: 药品名称

    Returns:
        QualityReport 完整的质量报告

    重要说明：
        - overall_score 仅基于 status=success 的数据源计算
        - status=error 的数据源 score 固定为 0.0
        - status=not_found 的数据源 score 为 -1.0（不计入 overall_score）
        - 这样可以避免"虚假高分"问题
    """
    report = QualityReport(
        task_id=task_id,
        drug_name=drug_name,
        results=results,
        datasource_count=len(results),
    )

    # 只统计 success 状态的数据源，确保 quality score 反映真实数据质量
    success_results = [r for r in results.values() if getattr(r, 'data_status', 'unknown') == 'success']
    error_results = [r for r in results.values() if getattr(r, 'data_status', 'unknown') == 'error']
    notfound_results = [r for r in results.values() if getattr(r, 'data_status', 'unknown') == 'not_found']

    if success_results:
        report.overall_score = sum(r.score for r in success_results) / len(success_results)
    else:
        report.overall_score = 0.0

    report.effective_sources_count = len(success_results)
    report.total_sources_count = len(results)

    report.valid_count = sum(1 for r in results.values() if r.is_valid)
    report.error_count = sum(len([i for i in r.issues if i.severity == Severity.ERROR.value])
                              for r in results.values())
    report.warning_count = sum(len(r.warnings) for r in results.values())

    logger.info(
        f"[QualityReport] 数据源统计: success={len(success_results)}, "
        f"error={len(error_results)}, not_found={len(notfound_results)}, "
        f"overall_score={report.overall_score:.1f}"
    )

    lines = []
    lines.append(f"=== 数据质量报告 ===")
    lines.append(f"任务ID: {task_id}")
    lines.append(f"药品: {drug_name}")
    lines.append(f"总体评分: {report.overall_score:.1f}/100")
    lines.append(f"数据源数: {report.datasource_count}")
    lines.append(f"通过数: {report.valid_count}/{report.datasource_count}")
    lines.append(f"问题总数: {report.error_count} 错误, {report.warning_count} 警告")
    lines.append("")
    lines.append("--- 各数据源详情 ---")

    for source_id, result in sorted(results.items(), key=lambda x: x[1].score, reverse=True):
        schema = DATASOURCE_SCHEMAS.get(source_id, {})
        display_name = schema.get("name", source_id)
        status_icon = "✅" if result.is_valid else "❌" if result.score < 40 else "⚠️"

        lines.append(f"\n{status_icon} [{source_id}] {display_name}")
        lines.append(f"   评分: {result.score:.1f}/100 "
                     f"(完整性:{result.completeness_score:.0f}% "
                     f"准确性:{result.accuracy_score:.0f}% "
                     f"一致性:{result.consistency_score:.0f}% "
                     f"时效性:{result.timeliness_score:.0f}%)")
        lines.append(f"   问题: {len(result.issues)}个 ({len(result.missing_fields)}缺失)")

        if result.issues:
            for issue in result.issues[:5]:
                lines.append(f"   • [{issue.severity.upper()}] {issue.field}: {issue.message}")
            if len(result.issues) > 5:
                lines.append(f"   ... 还有 {len(result.issues)-5} 个问题")

    report.summary = "\n".join(lines)

    logger.info(
        f"[QualityReport] 总体评分: {report.overall_score:.1f}, "
        f"通过: {report.valid_count}/{report.datasource_count}"
    )

    return report


def get_quality_thresholds() -> Dict[str, Tuple[float, float]]:
    """
    获取质量阈值配置

    Returns:
        {(source_id): (warning_threshold, error_threshold)}
    """
    defaults = {
        "excellent": 90.0,
        "good": 75.0,
        "acceptable": 60.0,
        "poor": 40.0,
    }

    thresholds = {}
    for source_id in DATASOURCE_SCHEMAS:
        thresholds[source_id] = (defaults["acceptable"], defaults["poor"])

    return thresholds


def calculate_quality_score_strict(data_source_result: dict) -> dict:
    """
    严格的质量评分计算（防止虚假高分）

    核心原则：
    1. status=error → score=0.0（必须）
    2. status=not_found → score=-1 (N/A 标记，不计入 overall_score)
    3. status=success → 正常计算分数
    4. 移除任何给 error 状态正分的逻辑

    Args:
        data_source_result: 单个数据源的查询结果字典

    Returns:
        dict: 包含评分结果的字典
            {
                "score": float,           # 质量评分
                "is_valid": bool,         # 是否有效
                "data_status": str,       # 数据状态 (success/error/not_found)
                "issues_count": int,      # 问题数量
                "message": str            # 说明信息
            }
    """
    status = data_source_result.get("status", "unknown")

    # 严格规则1: error 状态必须返回 0 分
    if status == "error":
        return {
            "score": 0.0,
            "is_valid": False,
            "data_status": "error",
            "issues_count": 99,
            "message": data_source_result.get("error_message", "未知错误"),
            "error_type": data_source_result.get("error_type", "unknown"),
            "suggestion": data_source_result.get("suggestion", "请检查日志获取详细信息")
        }

    # 严格规则2: not_found 返回 -1 (N/A 标记)
    if status == "not_found":
        return {
            "score": -1.0,  # N/A 标记，不计入 overall_score
            "is_valid": False,
            "data_status": "not_found",
            "issues_count": 0,
            "message": "未找到相关数据",
            "note": data_source_result.get("note", "")
        }

    # 严格规则3: 只有 success 状态才进行正常评分
    if status == "success":
        # 调用完整的校验流程（需要 source_id）
        # 这里返回基础信息，完整校验应使用 validate_datasource_data()
        return {
            "score": None,  # 需要进一步校验
            "is_valid": True,
            "data_status": "success",
            "issues_count": 0,
            "message": "数据获取成功，待进行详细质量校验"
        }

    # 未知状态
    return {
        "score": 0.0,
        "is_valid": False,
        "data_status": "unknown",
        "issues_count": 1,
        "message": f"未知的数据状态: {status}",
        "warning": "建议检查数据源返回格式"
    }


def format_validation_log(results: Dict[str, ValidationResult]) -> str:
    """
    格式化校验日志，用于输出到 Pipeline 日志

    Args:
        results: 校验结果字典

    Returns:
        格式化的日志文本

    注意：
        平均分仅基于 success 状态的数据源计算，避免 error/not_found 拉低分数
    """
    lines = []
    lines.append("📊 数据质量校验结果:")
    lines.append(f"{'数据源':<18} {'评分':>6} {'状态':>6} {'问题':>5} {'耗时(ms)':>9}")
    lines.append("-" * 48)

    # 只统计 success 状态的数据源用于计算平均分
    success_results = {k: v for k, v in results.items()
                       if getattr(v, 'data_status', 'unknown') == 'success'}

    for source_id, result in sorted(results.items()):
        schema = DATASOURCE_SCHEMAS.get(source_id, {})
        display_name = schema.get("name", source_id)[:16]
        status = "PASS" if result.is_valid else "FAIL" if result.score < 40 else "WARN"

        # 显示数据状态（success/error/not_found）
        data_status = getattr(result, 'data_status', 'unknown')
        status_display = f"{status}/{data_status[:3]}" if data_status != 'success' else status

        lines.append(
            f"{display_name:<18} {result.score:>5.1f} {status_display:>6} "
            f"{len(result.issues):>5} {result.validation_time_ms:>9.1f}"
        )

    # 只对 success 数据源计算平均分
    if success_results:
        avg_score = sum(r.score for r in success_results.values()) / len(success_results)
    else:
        avg_score = 0.0

    lines.append("-" * 48)
    lines.append(f"{'平均(success)':<18} {avg_score:>5.1f}")
    lines.append(f"  (基于 {len(success_results)}/{len(results)} 个有效数据源)")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════
# 使用示例（测试用）
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("=" * 60)
    print("PharmaIntel 数据质量校验框架 - 测试运行")
    print("=" * 60)

    test_cases = {
        "fda_drugs_success": {
            "source_id": "fda_drugs",
            "data": {
                "status": "success",
                "drug_name": "dapagliflozin",
                "source": "FDA",
                "products": [
                    {
                        "brand_name": "Farxiga",
                        "generic_name": "DAPAGLIFLOZIN",
                        "manufacturer": "AstraZeneca",
                        "route": "ORAL",
                        "pk_parameters": "Bioavailability 78%, Tmax 2h..."
                    }
                ],
                "brand_name": "Farxiga",
                "generic_name": "DAPAGLIFLOZIN PROpanediol",
                "manufacturer": "AstraZeneca Pharmaceuticals LP",
                "application_number": "NDA202293",
                "pk_parameters": "12.3 Pharmacokinetics...",
                "clinical_pharmacology": "12 CLINICAL PHARMACOLOGY...",
                "indications": "Type 2 diabetes mellitus...",
                "pk_parsed": {"Cmax": "", "tmax": "2 hours", "bioavailability": "78%"},
                "start_time": "2026-04-03T10:00:00",
                "end_time": "2026-04-03T10:00:30",
            }
        },
        "cde_reflisted_success": {
            "source_id": "cde_reflisted",
            "data": {
                "status": "success",
                "drug_name": "metformin",
                "source": "CDE参比制剂",
                "reference_drugs": [
                    {"drug_name": "盐酸二甲双胍片", "specification": "0.25g", "holder": "某制药"}
                ],
                "total_count": 23,
                "exact_count": 23,
                "approximate_count": 0,
                "note": "三源查询完成：共找到23条记录",
            }
        },
        "cde_trials_notfound": {
            "source_id": "cde_trials",
            "data": {
                "status": "not_found",
                "drug_name": "metformin",
                "source": "CDE",
                "note": "未搜索到任何登记号",
            }
        },
        "fda_drugs_error": {
            "source_id": "fda_drugs",
            "data": {
                "status": "error",
                "drug_name": "test_drug",
                "source": "FDA",
                "error_detail": "HTTP 500 Internal Server Error",
                "note": "FDA API 请求失败",
            }
        },
        "empty_data": {
            "source_id": "ema",
            "data": None,
        },
        "invalid_structure": {
            "source_id": "pubmed",
            "data": "this is not a dict",
        }
    }

    print("\n--- 单元测试 ---\n")

    for case_name, case_data in test_cases.items():
        sid = case_data["source_id"]
        d = case_data["data"]
        print(f"\n▶ 测试: {case_name} (source={sid})")

        result = validate_datasource_data(sid, d)

        print(f"  有效: {result.is_valid}")
        print(f"  评分: {result.score:.1f}/100")
        print(f"  完整性: {result.completeness_score:.1f}%")
        print(f"  准确性: {result.accuracy_score:.1f}%")
        print(f"  一致性: {result.consistency_score:.1f}%")
        print(f"  时效性: {result.timeliness_score:.1f}%")
        print(f"  缺失字段: {result.missing_fields}")
        print(f"  问题数: {len(result.issues)}")
        for issue in result.issues[:3]:
            print(f"    [{issue.severity.upper()}] {issue.field}: {issue.message}")
        print(f"  耗时: {result.validation_time_ms:.2f}ms")

    print("\n\n--- 批量测试 ---\n")

    mock_pipeline_data = {
        "task_id": "TEST001",
        "drug_name": "dapagliflozin",
        "fda_drugs": test_cases["fda_drugs_success"]["data"],
        "cde_reflisted": test_cases["cde_reflisted_success"]["data"],
        "cde_trials": test_cases["cde_trials_notfound"]["data"],
        "ema": {"status": "success", "drug_name": "dapagliflozin", "source": "EMA",
               "products": [{"product_name": "Forxiga"}], "total_count": 5, "note": "Found"},
        "pubmed": {"status": "success", "drug_name": "dapagliflozin", "source": "PubMed",
                  "articles": [{"pmid": "12345", "title": "Dapagliflozin BE study review..."}],
                  "count": 10, "search_term": "dapagliflozin bioequivalence"},
        "fda_guid": {"status": "not_found", "drug_name": "dapagliflozin", "source": "FDA PSG",
                    "has_psg": False, "note": "No specific PSG found"},
        "dailymed": {"status": "not_found", "drug_name": "dapagliflozin", "source": "DailyMed",
                    "note": "Not found in DailyMed"},
    }

    batch_results = validate_all_datasources("TEST001", mock_pipeline_data)
    report = generate_quality_report(batch_results, "TEST001", "dapagliflozin")

    print(format_validation_log(batch_results))
    print("\n")
    print(report.summary[:2000])

    print("\n\n✅ 测试完成！")
