"""
九阶段质量控制流水线实现
用于验证和提升 PharmaIntel 报告数据质量

流水线阶段：
1. ConnectionChecker - 连接质量检查
2. SchemaValidator - 数据结构验证
3. DataCleaner - 数据清洗
4. DataTransformer - 数据转换和标准化
5. LLMOutputValidator - LLM输出验证
6. CrossSourceValidator - 跨源交叉验证
7. OutputFormatter - 输出格式化检查
8. LoopDetectionChecker - 循环请求检测（新增）
9. CircuitBreakerChecker - 熔断机制与诊断报告生成（新增）
"""

import re
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
from pathlib import Path
from abc import ABC, abstractmethod

from logging_config import get_logger

from .loop_detector import LoopDetector
from .circuit_breaker import CircuitBreaker, CircuitOpenError
from .diagnostic_reporter import DiagnosticReporter

logger = get_logger(__name__)


# ════════════════════════════════════════════════════════════
# 数据结构定义
# ════════════════════════════════════════════════════════════

@dataclass
class CheckResult:
    """检查结果数据类"""
    status: str  # "passed", "warning", "failed", "skipped"
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    checker_name: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp,
            "checker_name": self.checker_name,
        }


@dataclass
class PipelineConfig:
    """流水线配置"""
    # 连接检查配置
    http_timeout: int = 30
    max_retries: int = 3
    allowed_status_codes: List[int] = field(default_factory=lambda: [200, 201, 202, 204])

    # Schema验证配置
    required_fields: Dict[str, List[str]] = field(default_factory=lambda: {
        "fda_drugs": ["status", "generic_name"],
        "ema": ["status", "products"],
        "pmda": ["status"],
        "pubmed": ["status", "articles"],
        "ich_m13a": ["status"],
        "cde": ["status", "trials"],
        "fda_guidance": ["status"],
    })

    # 数据清洗配置
    null_values: List[str] = field(default_factory=lambda: [
        "", "N/A", "n/a", "NA", "null", "NULL", "None", "none",
        "无", "未知", "暂无", "Not Available", "not found"
    ])
    duplicate_threshold: float = 0.95

    # 数据转换配置
    unit_mappings: Dict[str, str] = field(default_factory=lambda: {
        "mg": "mg", "μg": "μg", "mcg": "μg", "microgram": "μg",
        "g": "g", "gram": "g", "kg": "kg",
        "mL": "ml", "L": "l", "hour": "h", "min": "min",
        "day": "d", "week": "w",
    })
    terminology_mappings: Dict[str, str] = field(default_factory=lambda: {
        "Tablet": "片剂", "Capsule": "胶囊", "Injection": "注射剂",
        "Solution": "溶液", "Suspension": "混悬液", "Cream": "乳膏",
        "Ointment": "软膏", "Patch": "贴剂", "Inhaler": "吸入剂",
        "Oral": "口服", "Intravenous": "静脉注射", "Intramuscular": "肌肉注射",
        "Subcutaneous": "皮下注射", "Topical": "外用",
    })

    # LLM输出验证配置
    required_sections: List[str] = field(default_factory=lambda: [
        "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8."
    ])
    t12_min_hours: float = 0.5
    t12_max_hours: float = 1000.0

    # 跨源验证配置
    cross_source_threshold: float = 0.20  # 20%差异阈值

    # 输出格式化配置
    encoding: str = "utf-8"
    min_report_length: int = 1000

    # 循环检测配置（Stage 8）
    loop_detection: bool = True
    loop_max_history: int = 100
    loop_max_same_requests: int = 2

    # 熔断机制配置（Stage 9）
    circuit_breaker_enabled: bool = True
    failure_threshold: int = 2
    circuit_breaker_timeout: int = 300

    # 诊断报告配置（Stage 9）
    diagnostic_output_dir: Optional[str] = None


@dataclass
class DrugResult:
    """药品查询结果（输入到流水线的完整数据）"""
    drug_name: str
    raw_data: Dict[str, Any]
    parsed_data: Dict[str, Any]
    markdown_content: str
    report_path: Optional[Path] = None
    zip_path: Optional[Path] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


# ════════════════════════════════════════════════════════════
# 基类定义
# ════════════════════════════════════════════════════════════

class BaseChecker(ABC):
    """检查器基类"""

    def __init__(self, config: Optional[PipelineConfig] = None):
        self.config = config or PipelineConfig()
        self.name = self.__class__.__name__

    @abstractmethod
    def check(self, drug_result: DrugResult) -> CheckResult:
        """
        执行检查逻辑

        Args:
            drug_result: 药品查询结果

        Returns:
            CheckResult: 检查结果
        """
        pass

    def _create_result(self, status: str, message: str, details: Dict[str, Any] = None) -> CheckResult:
        """创建检查结果"""
        return CheckResult(
            status=status,
            message=message,
            details=details or {},
            checker_name=self.name,
        )

    def _log_check(self, result: CheckResult):
        """记录检查结果"""
        if result.status == "failed":
            logger.error(f"[{self.name}] 检查失败: {result.message}", extra=result.details)
        elif result.status == "warning":
            logger.warning(f"[{self.name}] 检查警告: {result.message}", extra=result.details)
        else:
            logger.info(f"[{self.name}] 检查通过: {result.message}")


# ════════════════════════════════════════════════════════════
# 阶段1：ConnectionChecker - 连接质量检查
# ════════════════════════════════════════════════════════════

class ConnectionChecker(BaseChecker):
    """
    HTTP状态码检查、响应完整性校验、重试机制记录
    
    检查项：
    - 各数据源的HTTP状态码是否在允许范围内
    - 响应数据是否完整（非空、非截断）
    - 重试次数记录
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        issues = []
        passed_sources = []
        failed_sources = []
        retry_records = []

        raw_data = drug_result.raw_data

        for source_key, source_data in raw_data.items():
            if not isinstance(source_data, dict):
                continue

            # 检查状态字段
            status = source_data.get("status", "")
            source_name = source_key.upper()

            # 记录重试信息
            retries = source_data.get("retries", 0)
            if retries > 0:
                retry_records.append({
                    "source": source_name,
                    "retries": retries,
                })

            # 检查HTTP状态码
            http_status = source_data.get("http_status_code")
            if http_status and http_status not in self.config.allowed_status_codes:
                issues.append(f"{source_name}: HTTP状态码 {http_status} 不在允许范围内")
                failed_sources.append(source_name)
                continue

            # 检查响应完整性
            if status == "error":
                error_msg = source_data.get("error_message", "未知错误")
                issues.append(f"{source_name}: 查询失败 - {error_msg}")
                failed_sources.append(source_name)
            elif status == "success":
                # 检查数据完整性
                data_keys = list(source_data.keys())
                if len(data_keys) < 3:  # 至少应有status和其他几个字段
                    issues.append(f"{source_name}: 响应数据不完整，仅有字段: {data_keys}")
                    failed_sources.append(source_name)
                else:
                    passed_sources.append(source_name)
            elif status == "not_found":
                # not_found 是可接受的（药品可能未在该数据库注册）
                passed_sources.append(f"{source_name}(未找到)")
            else:
                issues.append(f"{source_name}: 未知状态 '{status}'")
                failed_sources.append(source_name)

        # 判定结果
        if len(failed_sources) > len(passed_sources):
            status = "failed"
            message = f"多数数据源连接失败 ({len(failed_sources)}/{len(passed_sources)+len(failed_sources)})"
        elif failed_sources:
            status = "warning"
            message = f"部分数据源连接异常 ({len(failed_sources)} 个失败)"
        else:
            status = "passed"
            message = f"所有数据源连接正常 ({len(passed_sources)} 个)"

        result = self._create_result(
            status=status,
            message=message,
            details={
                "passed_sources": passed_sources,
                "failed_sources": failed_sources,
                "issues": issues,
                "retry_records": retry_records,
                "total_sources": len(passed_sources) + len(failed_sources),
            }
        )
        self._log_check(result)
        return result


# ════════════════════════════════════════════════════════════
# 阶段2：SchemaValidator - 数据结构验证
# ════════════════════════════════════════════════════════════

class SchemaValidator(BaseChecker):
    """
    Schema校验、必填字段检查、数据类型验证
    
    检查项：
    - 各数据源是否包含必需字段
    - 字段值的数据类型是否正确
    - 嵌套结构的有效性
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        schema_issues = []
        validated_sources = []
        missing_fields_summary = {}

        raw_data = drug_result.raw_data

        for source_key, required_fields in self.config.required_fields.items():
            source_data = raw_data.get(source_key, {})

            if not isinstance(source_data, dict):
                schema_issues.append(f"{source_key}: 数据不是字典类型 (type={type(source_data).__name__})")
                continue

            source_missing_fields = []
            type_errors = []

            for field in required_fields:
                value = source_data.get(field)

                # 检查字段是否存在
                if value is None:
                    source_missing_fields.append(field)
                    continue

                # 检查常见字段的类型
                expected_types = self._get_expected_type(field, value)
                if expected_types and not any(isinstance(value, t) for t in expected_types):
                    type_errors.append({
                        "field": field,
                        "actual_type": type(value).__name__,
                        "expected_types": [t.__name__ for t in expected_types],
                    })

            # 特殊检查：嵌套结构
            nested_issues = self._validate_nested_structures(source_key, source_data)

            if source_missing_fields or type_errors or nested_issues:
                missing_fields_summary[source_key] = {
                    "missing": source_missing_fields,
                    "type_errors": type_errors,
                    "nested_issues": nested_issues,
                }
                schema_issues.extend([
                    f"{source_key}: 缺少必填字段 {source_missing_fields}" if source_missing_fields else "",
                    f"{source_key}: 类型错误 {[e['field'] for e in type_errors]}" if type_errors else "",
                    *nested_issues,
                ])
            else:
                validated_sources.append(source_key)

        # 判定结果
        critical_sources = ["fda_drugs", "ema"]
        critical_failed = [s for s in critical_sources if s in missing_fields_summary]

        if critical_failed:
            status = "failed"
            message = f"关键数据源Schema验证失败: {', '.join(critical_failed)}"
        elif schema_issues:
            status = "warning"
            message = f"部分数据源存在Schema问题 ({len(schema_issues)} 个问题)"
        else:
            status = "passed"
            message = f"所有数据源Schema验证通过 ({len(validated_sources)} 个)"

        result = self._create_result(
            status=status,
            message=message,
            details={
                "validated_sources": validated_sources,
                "missing_fields_summary": missing_fields_summary,
                "schema_issues_count": len(schema_issues),
            }
        )
        self._log_check(result)
        return result

    def _get_expected_type(self, field_name: str, value: Any) -> List[type]:
        """获取字段的期望类型"""
        type_mapping = {
            "status": [str],
            "generic_name": [str],
            "brand_name": [str],
            "products": [list],
            "articles": [list],
            "trials": [list],
            "pk_parsed": [dict],
            "is_low_risk": [bool, type(None)],
        }
        return type_mapping.get(field_name, [])

    def _validate_nested_structures(self, source_key: str, data: Dict) -> List[str]:
        """验证嵌套数据结构"""
        issues = []

        if source_key == "ema":
            products = data.get("products", [])
            if isinstance(products, list):
                for i, product in enumerate(products[:5]):  # 只检查前5个
                    if not isinstance(product, dict):
                        issues.append(f"ema.products[{i}]: 不是字典类型")
                        continue
                    # EMA产品应该有基本字段
                    if not product.get("product_name") and not product.get("title"):
                        issues.append(f"ema.products[{i}]: 缺少产品名称")

        elif source_key == "pubmed":
            articles = data.get("articles", [])
            if isinstance(articles, list):
                for i, article in enumerate(articles[:10]):
                    if not isinstance(article, dict):
                        issues.append(f"pubmed.articles[{i}]: 不是字典类型")
                        continue
                    if not article.get("title") or not article.get("pmid"):
                        issues.append(f"pubmed.articles[{i}]: 缺少title或pmid")

        elif source_key == "cde":
            trials = data.get("trials", [])
            if isinstance(trials, list):
                for i, trial in enumerate(trials[:10]):
                    if not isinstance(trial, dict):
                        issues.append(f"cde.trials[{i}]: 不是字典类型")
                        continue

        return issues


# ════════════════════════════════════════════════════════════
# 阶段3：DataCleaner - 数据清洗
# ════════════════════════════════════════════════════════════

class DataCleaner(BaseChecker):
    """
    空值处理、重复数据去除、异常值标记
    
    处理项：
    - 识别并标记空值/缺失值
    - 检测并报告重复数据
    - 标记可能的异常值（如极端的PK参数）
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        cleaning_stats = {
            "null_values_found": [],
            "duplicates_detected": [],
            "outliers_marked": [],
        }

        raw_data = drug_result.raw_data
        total_fields_checked = 0
        total_nulls = 0

        for source_key, source_data in raw_data.items():
            if not isinstance(source_data, dict):
                continue

            # 递归检查空值
            nulls_in_source = self._find_null_values(source_key, source_data, path="")
            cleaning_stats["null_values_found"].extend(nulls_in_source)
            total_nulls += len(nulls_in_source)

            # 检测重复数据
            duplicates = self._detect_duplicates(source_key, source_data)
            if duplicates:
                cleaning_stats["duplicates_detected"].extend(duplicates)

            # 标记异常值（主要针对PK参数）
            outliers = self._detect_outliers(source_key, source_data)
            if outliers:
                cleaning_stats["outliers_marked"].extend(outliers)

            total_fields_checked += self._count_fields(source_data)

        # 统计字段数
        null_rate = (total_nulls / total_fields_checked * 100) if total_fields_checked > 0 else 0

        # 判定结果
        has_critical_outliers = any(
            o.get("severity") == "critical"
            for o in cleaning_stats["outliers_marked"]
        )

        if has_critical_outliers:
            status = "failed"
            message = f"发现关键异常值需要人工审核"
        elif null_rate > 50:
            status = "warning"
            message = f"空值率较高 ({null_rate:.1f}%)"
        else:
            status = "passed"
            message = f"数据清洗完成 (空值率: {null_rate:.1f}%, 异常值: {len(cleaning_stats['outliers_marked'])})"

        result = self._create_result(
            status=status,
            message=message,
            details={
                **cleaning_stats,
                "total_fields_checked": total_fields_checked,
                "null_rate_percent": round(null_rate, 2),
            }
        )
        self._log_check(result)
        return result

    def _find_null_values(self, source_key: str, data: Any, path: str = "") -> List[Dict]:
        """递归查找空值"""
        nulls = []

        if isinstance(data, dict):
            for key, value in data.items():
                current_path = f"{path}.{key}" if path else key
                if value is None or (isinstance(value, str) and value.strip() in self.config.null_values):
                    nulls.append({
                        "source": source_key,
                        "path": current_path,
                        "value": str(value)[:100] if value else "None",
                    })
                elif isinstance(value, (dict, list)):
                    nulls.extend(self._find_null_values(source_key, value, current_path))
        elif isinstance(data, list):
            for i, item in enumerate(data[:20]):  # 限制深度
                current_path = f"{path}[{i}]"
                if item is None or (isinstance(item, str) and item.strip() in self.config.null_values):
                    nulls.append({
                        "source": source_key,
                        "path": current_path,
                        "value": str(item)[:100] if item else "None",
                    })
                elif isinstance(item, (dict, list)):
                    nulls.extend(self._find_null_values(source_key, item, current_path))

        return nulls

    def _detect_duplicates(self, source_key: str, data: Dict) -> List[Dict]:
        """检测重复数据"""
        duplicates = []

        # 检查EMA产品重复
        if source_key == "ema":
            products = data.get("products", [])
            if isinstance(products, list):
                titles = [p.get("product_name") or p.get("title", "") for p in products]
                seen = set()
                for i, title in enumerate(titles):
                    if title and title in seen:
                        duplicates.append({
                            "source": source_key,
                            "type": "duplicate_product",
                            "index": i,
                            "value": title[:80],
                        })
                    seen.add(title)

        # 检查PubMed文章重复
        if source_key == "pubmed":
            articles = data.get("articles", [])
            if isinstance(articles, list):
                pmids = [a.get("pmid", "") for a in articles]
                seen_pmid = set()
                for i, pmid in enumerate(pmids):
                    if pmid and pmid in seen_pmid:
                        duplicates.append({
                            "source": source_key,
                            "type": "duplicate_article",
                            "index": i,
                            "pmid": pmid,
                        })
                    seen_pmid.add(pmid)

        return duplicates

    def _detect_outliers(self, source_key: str, data: Dict) -> List[Dict]:
        """检测异常值（主要是PK参数）"""
        outliers = []
        pk_params = ["Cmax", "AUC", "tmax", "t1/2"]

        # 从FDA Label提取PK参数
        pk_parsed = data.get("pk_parsed", {})
        if isinstance(pk_parsed, dict):
            for param in pk_params:
                value = pk_parsed.get(param)
                if value and isinstance(value, (int, float)):
                    # 提取数值
                    numeric_value = self._extract_numeric(value)
                    if numeric_value is not None:
                        if self._is_outlier(param, numeric_value):
                            severity = "critical" if param in ["t1/2"] else "warning"
                            outliers.append({
                                "source": source_key,
                                "parameter": param,
                                "value": value,
                                "numeric_value": numeric_value,
                                "severity": severity,
                                "reason": self._get_outlier_reason(param, numeric_value),
                            })

        # 从EMA产品提取PK参数
        products = data.get("products", [])
        if isinstance(products, list):
            for product in products[:3]:
                pk = product.get("pk_parsed", {})
                if isinstance(pk, dict):
                    for param in pk_params:
                        value = pk.get(param)
                        if value and isinstance(value, (int, float)):
                            numeric_value = self._extract_numeric(value)
                            if numeric_value is not None and self._is_outlier(param, numeric_value):
                                outliers.append({
                                    "source": f"{source_key}_ema",
                                    "parameter": param,
                                    "value": value,
                                    "numeric_value": numeric_value,
                                    "severity": "warning",
                                    "reason": self._get_outlier_reason(param, numeric_value),
                                })

        return outliers

    def _extract_numeric(self, value: Any) -> Optional[float]:
        """从字符串或数字中提取数值"""
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            match = re.search(r"[\d.]+", value.replace(",", ""))
            if match:
                try:
                    return float(match.group())
                except ValueError:
                    pass
        return None

    def _is_outlier(self, param: str, value: float) -> bool:
        """判断是否为异常值"""
        ranges = {
            "Cmax": (0.01, 10000),  # ng/mL 或 μg/mL
            "AUC": (0.1, 100000),   # ng·h/mL 或 μg·h/mL
            "tmax": (0.1, 48),      # 小时
            "t1/2": (0.1, 500),     # 小时
        }
        param_range = ranges.get(param)
        if param_range:
            return not (param_range[0] <= value <= param_range[1])
        return False

    def _get_outlier_reason(self, param: str, value: float) -> str:
        """获取异常原因说明"""
        ranges = {
            "Cmax": (0.01, 10000),
            "AUC": (0.1, 100000),
            "tmax": (0.1, 48),
            "t1/2": (0.1, 500),
        }
        param_range = ranges.get(param)
        if param_range:
            if value < param_range[0]:
                return f"值 {value} 低于正常范围下限 {param_range[0]}"
            else:
                return f"值 {value} 高于正常范围上限 {param_range[1]}"
        return "超出常规范围"

    def _count_fields(self, data: Any, depth: int = 0) -> int:
        """递归统计字段数量"""
        if depth > 5:  # 防止无限递归
            return 0
        if isinstance(data, dict):
            return sum(1 + self._count_fields(v, depth+1) for v in data.values())
        elif isinstance(data, list):
            return sum(self._count_fields(item, depth+1) for item in data[:20])
        return 1


# ════════════════════════════════════════════════════════════
# 阶段4：DataTransformer - 数据转换和标准化
# ════════════════════════════════════════════════════════════

class DataTransformer(BaseChecker):
    """
    单位统一、术语标准化、编码转换
    
    转换项：
    - 将不同单位统一为标准单位（如mcg→μg）
    - 将英文术语转换为中文标准术语
    - 确保UTF-8编码正确性
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        transformations_applied = []
        standardization_stats = {
            "units_normalized": [],
            "terms_standardized": [],
            "encoding_verified": True,
        }

        raw_data = drug_result.raw_data
        markdown_content = drug_result.markdown_content

        # 单位标准化
        unit_transformations = self._normalize_units(raw_data)
        standardization_stats["units_normalized"] = unit_transformations
        transformations_applied.extend(unit_transformations)

        # 术语标准化
        term_transformations = self._standardize_terminology(raw_data, markdown_content)
        standardization_stats["terms_standardized"] = term_transformations
        transformations_applied.extend(term_transformations)

        # 编码验证
        encoding_ok = self._verify_encoding(markdown_content)
        standardization_stats["encoding_verified"] = encoding_ok

        if not encoding_ok:
            transformations_applied.append({"issue": "encoding_problem", "fixed": False})

        # 判定结果
        if not encoding_ok:
            status = "warning"
            message = "编码问题需要修复"
        elif transformations_applied:
            status = "passed"
            message = f"数据转换完成 (应用了 {len(transformations_applied)} 个转换规则)"
        else:
            status = "passed"
            message = "数据已符合标准格式"

        result = self._create_result(
            status=status,
            message=message,
            details={
                **standardization_stats,
                "transformations_count": len(transformations_applied),
            }
        )
        self._log_check(result)
        return result

    def _normalize_units(self, data: Dict) -> List[Dict]:
        """标准化单位"""
        transformations = []

        def check_and_normalize(obj: Any, path: str = ""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    if isinstance(value, str):
                        # 检查并转换单位
                        for non_standard, standard in self.config.unit_mappings.items():
                            pattern = rf"\b{non_standard}\b(?!\w)"
                            if re.search(pattern, value, re.IGNORECASE):
                                transformations.append({
                                    "field": current_path,
                                    "original_unit": non_standard,
                                    "standard_unit": standard,
                                    "sample_value": value[:60],
                                })
                    check_and_normalize(value, current_path)
            elif isinstance(obj, list):
                for i, item in enumerate(obj[:15]):
                    check_and_normalize(item, f"{path}[{i}]")

        check_and_normalize(data)
        return transformations

    def _standardize_terminology(self, data: Dict, markdown: str) -> List[Dict]:
        """标准化术语"""
        transformations = []

        # 检查raw_data中的术语
        def check_terms(obj: Any, path: str = ""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    if isinstance(value, str) and key in ["route", "dosage_form", "form"]:
                        for eng_term, cn_term in self.config.terminology_mappings.items():
                            if re.search(rf"\b{eng_term}\b", value, re.IGNORECASE):
                                transformations.append({
                                    "field": current_path,
                                    "original_term": eng_term,
                                    "standard_term": cn_term,
                                    "context": value[:60],
                                })
                    check_terms(value, current_path)
            elif isinstance(obj, list):
                for i, item in enumerate(obj[:15]):
                    check_terms(item, f"{path}[{i}]")

        check_terms(data)

        # 检查markdown中的术语
        for eng_term, cn_term in self.config.terminology_mappings.items():
            if re.search(rf"\b{eng_term}\b", markdown, re.IGNORECASE):
                transformations.append({
                    "field": "markdown_content",
                    "original_term": eng_term,
                    "standard_term": cn_term,
                    "context": "report_body",
                })

        return transformations

    def _verify_encoding(self, content: str) -> bool:
        """验证编码正确性"""
        try:
            encoded = content.encode('utf-8')
            decoded = encoded.decode('utf-8')
            return decoded == content
        except (UnicodeEncodeError, UnicodeDecodeError) as e:
            logger.warning(f"编码验证失败: {e}")
            return False


# ════════════════════════════════════════════════════════════
# 阶段5：LLMOutputValidator - LLM输出验证
# ════════════════════════════════════════════════════════════

class LLMOutputValidator(BaseChecker):
    """
    提示词完整性检查、输出结构验证(六章)、内容合理性初筛(t1/2范围)
    
    检查项：
    - LLM输出是否包含所有必需章节
    - Markdown格式是否规范
    - PK参数值是否在合理范围内
    - 内容长度是否充足
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        validation_results = {
            "structure_checks": {},
            "content_checks": {},
            "format_checks": {},
        }

        markdown = drug_result.markdown_content
        raw_data = drug_result.raw_data

        # 1. 结构验证：检查章节完整性
        structure_result = self._check_structure(markdown)
        validation_results["structure_checks"] = structure_result

        # 2. 内容验证：检查PK参数合理性
        content_result = self._check_content_reasonableness(markdown, raw_data)
        validation_results["content_checks"] = content_result

        # 3. 格式验证：Markdown格式检查
        format_result = self._check_format(markdown)
        validation_results["format_checks"] = format_result

        # 汇总问题
        all_issues = []
        all_issues.extend(structure_result.get("issues", []))
        all_issues.extend(content_result.get("issues", []))
        all_issues.extend(format_result.get("issues", []))

        # 统计通过情况
        checks_passed = sum(1 for r in [structure_result, content_result, format_result] if r.get("passed", False))

        # 判定结果
        if not structure_result.get("passed"):
            status = "failed"
            message = "LLM输出结构不符合要求（缺少必要章节）"
        elif len(all_issues) > 5:
            status = "warning"
            message = f"LLM输出存在多个问题 ({len(all_issues)} 个)"
        elif all_issues:
            status = "warning"
            message = f"LLM输出有轻微问题 ({len(all_issues)} 个)"
        else:
            status = "passed"
            message = "LLM输出验证通过"

        result = self._create_result(
            status=status,
            message=message,
            details={
                **validation_results,
                "issues_count": len(all_issues),
                "checks_passed": f"{checks_passed}/3",
            }
        )
        self._log_check(result)
        return result

    def _check_structure(self, markdown: str) -> Dict:
        """检查报告结构（章节完整性）"""
        issues = []
        sections_found = []

        # 检查一级标题（## 或 #）
        headers = re.findall(r"^#{1,3}\s+(.+)$", markdown, re.MULTILINE)

        # 检查是否有至少6个主要章节
        major_headers = re.findall(r"^#{1,2}\s+.+$", markdown, re.MULTILINE)
        if len(major_headers) < 6:
            issues.append(f"主要章节数量不足: 找到 {len(major_headers)} 个，期望至少 6 个")

        # 检查特定章节关键词
        required_keywords = [
            ("概述", "概述"),
            ("上市", "上市"),
            ("药代动力学|PK|Pharmacokinetic", "PK参数"),
            ("BE|生物等效性", "BE"),
            ("安全性|不良反应", "安全性"),
            ("参考文献|References", "参考文献"),
        ]

        for pattern, name in required_keywords:
            if re.search(pattern, markdown, re.IGNORECASE):
                sections_found.append(name)
            else:
                issues.append(f"缺少章节: {name}")

        return {
            "passed": len(sections_found) >= 4,
            "sections_found": sections_found,
            "total_major_sections": len(major_headers),
            "issues": issues,
        }

    def _check_content_reasonableness(self, markdown: str, raw_data: Dict) -> Dict:
        """检查内容合理性（特别是PK参数）"""
        issues = []
        reasonableness_checks = []

        # 提取t1/2值
        t12_pattern = r"t1/2[^0-9]*(\d+\.?\d*)\s*(小时|h|hr)?"
        t12_matches = re.findall(t12_pattern, markdown, re.IGNORECASE)

        for match in t12_matches:
            value_str, unit = match
            try:
                value = float(value_str)
                if value < self.config.t12_min_hours:
                    issues.append(f"t1/2值异常偏低: {value}{unit or 'h'} (< {self.config.t12_min_hours}h)")
                    reasonableness_checks.append({
                        "parameter": "t1/2",
                        "value": value,
                        "unit": unit or "h",
                        "status": "anomalous_low",
                    })
                elif value > self.config.t12_max_hours:
                    issues.append(f"t1/2值异常偏高: {value}{unit or 'h'} (> {self.config.t12_max_hours}h)")
                    reasonableness_checks.append({
                        "parameter": "t1/2",
                        "value": value,
                        "unit": unit or "h",
                        "status": "anomalous_high",
                    })
                else:
                    reasonableness_checks.append({
                        "parameter": "t1/2",
                        "value": value,
                        "unit": unit or "h",
                        "status": "normal",
                    })
            except ValueError:
                pass

        # 检查Cmax/AUC值
        cmax_pattern = r"Cmax[^0-9]*(\d+\.?\d*)\s*"
        cmax_matches = re.findall(cmax_pattern, markdown, re.IGNORECASE)
        for match in cmax_matches[:5]:
            try:
                value = float(match)
                if value <= 0 or value > 100000:
                    issues.append(f"Cmax值可能异常: {match}")
            except ValueError:
                pass

        # 检查内容长度
        content_length = len(markdown.strip())
        if content_length < 500:
            issues.append(f"报告内容过短: {content_length} 字符 (建议 > 500)")

        return {
            "passed": len(issues) == 0,
            "reasonableness_checks": reasonableness_checks,
            "content_length": content_length,
            "issues": issues,
        }

    def _check_format(self, markdown: str) -> Dict:
        """检查Markdown格式"""
        issues = []

        # 检查表格语法
        tables = re.findall(r'\|.+\|\n\|[-:| ]+\|', markdown)
        malformed_tables = 0
        for table in tables:
            lines = table.split('\n')
            if len(lines) >= 2:
                header_cols = len([c for c in lines[0].split('|') if c.strip()])
                sep_cols = len([c for c in lines[1].split('|') if c.strip()])
                if header_cols != sep_cols:
                    malformed_tables += 1

        if malformed_tables > 0:
            issues.append(f"发现 {malformed_tables} 个格式错误的表格")

        # 检查列表格式
        broken_lists = len(re.findall(r'^\d+\. [^\n]*$', markdown, re.MULTILINE)) > 0
        # 这不是错误，只是统计

        # 检查特殊字符
        special_chars = re.findall(r'[^\x00-\x7F\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]', markdown)
        if len(special_chars) > 10:
            issues.append(f"发现可疑的特殊字符: {len(special_chars)} 个")

        return {
            "passed": len(issues) == 0,
            "tables_count": len(tables),
            "malformed_tables": malformed_tables,
            "special_chars_count": len(special_chars),
            "issues": issues,
        }


# ════════════════════════════════════════════════════════════
# 阶段6：CrossSourceValidator - 跨源交叉验证
# ════════════════════════════════════════════════════════════

class CrossSourceValidator(BaseChecker):
    """
    跨源交叉验证(FDA vs EMA t1/2差异<20%)、逻辑一致性检查、完整性审计
    
    验证项：
    - 不同数据源的PK参数差异是否在合理范围内
    - 各数据源之间的信息是否逻辑一致
    - 关键数据点在各源中的覆盖情况
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        cross_validation_results = {
            "pk_parameter_comparison": {},
            "consistency_checks": [],
            "coverage_audit": {},
            "discrepancies": [],
        }

        raw_data = drug_result.raw_data

        # 1. PK参数跨源对比
        pk_comparison = self._compare_pk_parameters(raw_data)
        cross_validation_results["pk_parameter_comparison"] = pk_comparison

        # 2. 一致性检查
        consistency = self._check_consistency(raw_data)
        cross_validation_results["consistency_checks"] = consistency["checks"]
        cross_validation_results["discrepancies"].extend(consistency["discrepancies"])

        # 3. 完整性审计
        coverage = self._audit_coverage(raw_data)
        cross_validation_results["coverage_audit"] = coverage

        # 汇总差异
        significant_discrepancies = [
            d for d in cross_validation_results["discrepancies"]
            if d.get("significance") == "high"
        ]

        # 判定结果
        if len(significant_discrepancies) > 0:
            status = "warning"
            message = f"发现 {len(significant_discrepancies)} 个重要跨源差异需核实"
        elif cross_validation_results["discrepancies"]:
            status = "warning"
            message = f"存在轻微跨源差异 ({len(cross_validation_results['discrepancies'])} 个)"
        else:
            status = "passed"
            message = "跨源验证通过，各数据源一致"

        result = self._create_result(
            status=status,
            message=message,
            details=cross_validation_results
        )
        self._log_check(result)
        return result

    def _compare_pk_parameters(self, raw_data: Dict) -> Dict:
        """对比不同数据源的PK参数"""
        comparison = {}
        params_to_compare = ["Cmax", "AUC", "tmax", "t1/2"]

        # 收集FDA的PK参数
        fda_pk = {}
        fda_data = raw_data.get("fda_drugs", {})
        if isinstance(fda_data, dict):
            fda_pk = fda_data.get("pk_parsed", {}) or {}

        # 收集EMA的PK参数
        ema_pk = {}
        ema_data = raw_data.get("ema", {})
        if isinstance(ema_data, dict):
            products = ema_data.get("products", [])
            if products and isinstance(products, list):
                for product in products[:3]:
                    pk = product.get("pk_parsed", {})
                    if pk:
                        ema_pk = pk
                        break

        # 对比每个参数
        for param in params_to_compare:
            fda_val = fda_pk.get(param)
            ema_val = ema_pk.get(param)

            if fda_val and ema_val:
                fda_num = self._extract_number(fda_val)
                ema_num = self._extract_number(ema_val)

                if fda_num is not None and ema_num is not None:
                    if fda_num > 0:
                        diff_pct = abs(fda_num - ema_num) / fda_num * 100
                        within_threshold = diff_pct < (self.config.cross_source_threshold * 100)

                        comparison[param] = {
                            "fda_value": str(fda_val),
                            "ema_value": str(ema_val),
                            "difference_percent": round(diff_pct, 2),
                            "within_threshold": within_threshold,
                            "threshold": f"{self.config.cross_source_threshold * 100}%",
                        }

                        if not within_threshold:
                            comparison[param]["significance"] = "high" if param == "t1/2" else "medium"
            elif fda_val or ema_val:
                comparison[param] = {
                    "fda_value": str(fda_val) if fda_val else "N/A",
                    "ema_value": str(ema_val) if ema_val else "N/A",
                    "note": "单源数据，无法对比",
                }

        return comparison

    def _check_consistency(self, raw_data: Dict) -> Dict:
        """检查各数据源间的逻辑一致性"""
        checks = []
        discrepancies = []

        # 检查药品名称一致性
        names = {}
        for source in ["fda_drugs", "ema", "pmda"]:
            data = raw_data.get(source, {})
            if isinstance(data, dict):
                if source == "fda_drugs":
                    name = data.get("generic_name") or data.get("brand_name")
                elif source == "ema":
                    products = data.get("products", [])
                    name = products[0].get("product_name") if products else None
                else:
                    name = data.get("drug_name")
                if name:
                    names[source] = name

        if len(names) >= 2:
            name_list = list(names.values())
            # 简单检查名称是否包含相同的关键词
            base_names = [re.sub(r'[\s\-]', '', n.lower()) for n in name_list]
            if len(set(base_names)) > 1:
                discrepancies.append({
                    "type": "name_inconsistency",
                    "sources": names,
                    "significance": "medium",
                    "message": "不同数据源的药品名称不一致",
                })

        checks.append({
            "check_type": "name_consistency",
            "sources_compared": list(names.keys()),
            "consistent": len(discrepancies) == 0 or not any(d["type"] == "name_inconsistency" for d in discrepancies),
        })

        # 检查状态一致性
        success_sources = []
        not_found_sources = []
        for source, data in raw_data.items():
            if isinstance(data, dict) and data.get("status") == "success":
                success_sources.append(source)
            elif isinstance(data, dict) and data.get("status") == "not_found":
                not_found_sources.append(source)

        checks.append({
            "check_type": "status_distribution",
            "success_count": len(success_sources),
            "not_found_count": len(not_found_sources),
        })

        return {"checks": checks, "discrepancies": discrepancies}

    def _audit_coverage(self, raw_data: Dict) -> Dict:
        """审计关键数据点的覆盖情况"""
        audit = {}

        key_data_points = {
            "basic_info": ["generic_name", "brand_name", "company"],
            "pk_parameters": ["Cmax", "AUC", "tmax", "t1/2"],
            "safety": ["adverse_reactions", "contraindications"],
            "dosage": ["dosage_and_administration", "indications"],
        }

        for category, fields in key_data_points.items():
            covered = {}
            for field in fields:
                sources_with_field = []
                for source_name, source_data in raw_data.items():
                    if isinstance(source_data, dict):
                        # 直接检查
                        if source_data.get(field):
                            sources_with_field.append(source_name)
                        # 检查嵌套的pk_parsed
                        pk_parsed = source_data.get("pk_parsed", {})
                        if isinstance(pk_parsed, dict) and pk_parsed.get(field):
                            if source_name not in sources_with_field:
                                sources_with_field.append(source_name)
                        # 检查EMA产品的pk_parsed
                        products = source_data.get("products", [])
                        if isinstance(products, list):
                            for p in products:
                                pk = p.get("pk_parsed", {})
                                if isinstance(pk, dict) and pk.get(field):
                                    if source_name not in sources_with_field:
                                        sources_with_field.append(f"{source_name}(EMA)")
                                    break

                covered[field] = sources_with_field

            audit[category] = {
                "fields": covered,
                "coverage_rate": sum(1 for v in covered.values() if v) / len(fields) * 100,
            }

        return audit

    def _extract_number(self, value: Any) -> Optional[float]:
        """从值中提取数字"""
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            match = re.search(r"[\d.]+", value.replace(",", ""))
            if match:
                try:
                    return float(match.group())
                except ValueError:
                    pass
        return None


# ════════════════════════════════════════════════════════════
# 阶段7：OutputFormatter - 输出格式化检查
# ════════════════════════════════════════════════════════════

class OutputFormatter(BaseChecker):
    """
    文件格式校验、编码正确性(UTF-8)、可读性检查
    
    检查项：
    - 输出文件是否存在且格式正确
    - 文件编码是否为UTF-8
    - 报告内容是否具有良好的可读性
    """

    def check(self, drug_result: DrugResult) -> CheckResult:
        format_checks = {
            "file_checks": {},
            "encoding_checks": {},
            "readability_checks": {},
        }

        issues = []

        # 1. 文件格式检查
        file_result = self._check_files(drug_result)
        format_checks["file_checks"] = file_result
        issues.extend(file_result.get("issues", []))

        # 2. 编码检查
        encoding_result = self._check_encoding(drug_result)
        format_checks["encoding_checks"] = encoding_result
        if not encoding_result.get("valid"):
            issues.append(encoding_result.get("message", "编码问题"))

        # 3. 可读性检查
        readability_result = self._check_readability(drug_result)
        format_checks["readability_checks"] = readability_result
        issues.extend(readability_result.get("issues", []))

        # 判定结果
        critical_issues = [i for i in issues if "缺失" in i or "不存在" in i]

        if critical_issues:
            status = "failed"
            message = f"关键文件缺失: {', '.join(critical_issues[:3])}"
        elif issues:
            status = "warning"
            message = f"输出格式存在问题 ({len(issues)} 个)"
        else:
            status = "passed"
            message = "输出文件格式检查通过"

        result = self._create_result(
            status=status,
            message=message,
            details=format_checks
        )
        self._log_check(result)
        return result

    def _check_files(self, drug_result: DrugResult) -> Dict:
        """检查输出文件"""
        checks = {}
        issues = []

        # 检查报告文件
        report_path = drug_result.report_path
        if report_path and report_path.exists():
            checks["report_file"] = {
                "exists": True,
                "path": str(report_path),
                "size_kb": round(report_path.stat().st_size / 1024, 2),
                "extension": report_path.suffix.lower(),
            }
            # 检查最小大小
            if report_path.stat().st_size < 1024:  # < 1KB
                issues.append("报告文件过小，可能生成不完整")
        else:
            checks["report_file"] = {"exists": False, "path": str(report_path) if report_path else "None"}
            issues.append("报告文件不存在")

        # 检查ZIP文件（可选输出，缺失仅警告）
        zip_path = drug_result.zip_path
        if zip_path and zip_path.exists():
            checks["zip_file"] = {
                "exists": True,
                "path": str(zip_path),
                "size_kb": round(zip_path.stat().st_size / 1024, 2),
            }
        else:
            checks["zip_file"] = {"exists": False, "path": str(zip_path) if zip_path else "None"}
            # ZIP 文件为可选输出，缺失不视为失败，仅记录警告信息

        return {"checks": checks, "issues": issues}

    def _check_encoding(self, drug_result: DrugResult) -> Dict:
        """检查编码"""
        result = {"valid": True, "message": ""}

        # 检查markdown内容编码
        markdown = drug_result.markdown_content
        try:
            encoded = markdown.encode(self.config.encoding)
            decoded = encoded.decode(self.config.encoding)
            if decoded != markdown:
                result["valid"] = False
                result["message"] = "Markdown内容编码转换后不一致"
        except (UnicodeEncodeError, UnicodeDecodeError) as e:
            result["valid"] = False
            result["message"] = f"编码错误: {str(e)}"

        # 如果有报告文件，也检查文件编码
        if drug_result.report_path and drug_result.report_path.exists():
            try:
                with open(drug_result.report_path, 'rb') as f:
                    raw_bytes = f.read(8192)
                    raw_bytes.decode(self.config.encoding)
            except UnicodeDecodeError as e:
                result["valid"] = False
                result["message"] = f"报告文件编码错误: {str(e)}"

        return result

    def _check_readability(self, drug_result: DrugResult) -> Dict:
        """检查可读性"""
        issues = []
        readability_metrics = {}

        markdown = drug_result.markdown_content

        # 内容长度
        length = len(markdown.strip())
        readability_metrics["content_length"] = length
        if length < self.config.min_report_length:
            issues.append(f"报告内容过短: {length} 字符 (建议 > {self.config.min_report_length})")

        # 段落数量
        paragraphs = len([p for p in markdown.split('\n\n') if p.strip()])
        readability_metrics["paragraph_count"] = paragraphs

        # 标题层级
        headings = re.findall(r'^#{1,4}\s+.+', markdown, re.MULTILINE)
        readability_metrics["heading_count"] = len(headings)
        if len(headings) < 5:
            issues.append(f"标题数量不足: {len(headings)} (建议 > 5)")

        # 表格数量
        tables = len(re.findall(r'\|.+ \|', markdown))
        readability_metrics["table_count"] = tables

        # 中文字符比例（针对中文报告）
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', markdown))
        if length > 0:
            chinese_ratio = chinese_chars / length * 100
            readability_metrics["chinese_char_ratio"] = round(chinese_ratio, 2)
            if chinese_ratio < 20:
                issues.append(f"中文内容比例过低: {chinese_ratio:.1f}%")

        # 平均段落长度
        if paragraphs > 0:
            avg_para_length = length / paragraphs
            readability_metrics["avg_paragraph_length"] = round(avg_para_length, 1)
            if avg_para_length > 2000:
                issues.append("段落过长，建议分段")

        return {
            "metrics": readability_metrics,
            "issues": issues,
        }


# ════════════════════════════════════════════════════════════
# 阶段8：LoopDetectionChecker - 循环请求检测
# ════════════════════════════════════════════════════════════

class LoopDetectionChecker(BaseChecker):
    """
    循环请求检测 - 基于历史记录防止重复执行相同请求

    检查项：
    - 当前请求参数是否与历史请求重复
    - 相同参数的最近两次结果是否一致
    - 超过阈值时标记为循环并建议跳过
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        super().__init__(config)
        self._detector: Optional[LoopDetector] = None

    def _get_detector(self) -> LoopDetector:
        """懒初始化循环检测器"""
        if self._detector is None:
            self._detector = LoopDetector(
                max_history=self.config.loop_max_history,
                max_same_requests=self.config.loop_max_same_requests,
            )
        return self._detector

    def check(self, drug_result: DrugResult) -> CheckResult:
        if not self.config.loop_detection:
            return self._create_result(
                status="skipped",
                message="循环检测已禁用",
            )

        detector = self._get_detector()

        request_params = {
            "drug_name": drug_result.drug_name,
            "raw_data_keys": list(drug_result.raw_data.keys()),
        }

        is_loop, message = detector.check(request_params)

        if is_loop:
            result = self._create_result(
                status="warning",
                message=message or "检测到循环请求",
                details={
                    "loop_detected": True,
                    "action": "skipped",
                    "detector_stats": detector.stats,
                },
            )
            self._log_check(result)
            return result

        detector.record(request_params, drug_result.markdown_content)

        result = self._create_result(
            status="passed",
            message=f"非循环请求 (历史记录: {detector.history_size} 条)",
            details={
                "loop_detected": False,
                "history_size": detector.history_size,
            },
        )
        self._log_check(result)
        return result


# ════════════════════════════════════════════════════════════
# 阶段9：CircuitBreakerChecker - 熔断检查与诊断报告
# ════════════════════════════════════════════════════════════

class CircuitBreakerChecker(BaseChecker):
    """
    熔断机制与诊断报告生成

    功能：
    - 检查前序阶段失败情况，判断是否需要触发熔断
    - 当连续失败达到阈值时生成诊断报告
    - 提供熔断器状态查询和统计
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        super().__init__(config)
        self._circuit_breaker: Optional[CircuitBreaker] = None
        self._reporter: Optional[DiagnosticReporter] = None
        self._consecutive_failures: int = 0
        self._last_report_path: Optional[Path] = None

    def _get_circuit_breaker(self) -> CircuitBreaker:
        """懒初始化熔断器"""
        if self._circuit_breaker is None:
            self._circuit_breaker = CircuitBreaker(
                failure_threshold=self.config.failure_threshold,
                recovery_timeout=self.config.circuit_breaker_timeout,
                name="quality_pipeline",
            )
        return self._circuit_breaker

    def _get_reporter(self) -> DiagnosticReporter:
        """懒初始化诊断报告生成器"""
        if self._reporter is None:
            self._reporter = DiagnosticReporter(
                output_dir=self.config.diagnostic_output_dir,
            )
        return self._reporter

    def check(self, drug_result: DrugResult) -> CheckResult:
        if not self.config.circuit_breaker_enabled:
            return self._create_result(
                status="skipped",
                message="熔断机制已禁用",
            )

        breaker = self._get_circuit_breaker()

        try:
            state = breaker.state
            stats = breaker.stats

            if state.name == "open":
                result = self._create_result(
                    status="failed",
                    message=(
                        f"熔断器处于开启状态，拒绝执行 "
                        f"(连续失败: {stats['failure_count']}/{stats['failure_threshold']}, "
                        f"剩余冷却: {stats['remaining_cooldown_seconds']:.0f}秒)"
                    ),
                    details={
                        "circuit_state": state.value,
                        "breaker_stats": stats,
                        "action": "blocked",
                    },
                )
                self._log_check(result)
                return result

            result = self._create_result(
                status="passed",
                message=f"熔断器正常 (状态: {state.value})",
                details={
                    "circuit_state": state.value,
                    "breaker_stats": stats,
                },
            )
            self._log_check(result)
            return result

        except Exception as e:
            logger.error(f"熔断检查异常: {e}", exc_info=True)
            return self._create_result(
                status="warning",
                message=f"熔断检查异常: {str(e)}",
                details={"exception": str(e)},
            )

    def record_failure(self, error_info: Dict[str, Any]):
        """记录一次失败，更新连续失败计数"""
        self._consecutive_failures += 1
        breaker = self._get_circuit_breaker()

        breaker._on_failure(type(error_info.get('error', Exception()))(
            error_info.get('message', '未知错误')
        ))

        if self._consecutive_failures >= self.config.failure_threshold:
            self._generate_diagnostic_report(error_info)

    def record_success(self):
        """记录一次成功，重置连续失败计数"""
        self._consecutive_failures = 0
        breaker = self._get_circuit_breaker()
        breaker._on_success()

    def _generate_diagnostic_report(self, error_info: Dict[str, Any]):
        """触发时自动生成诊断报告"""
        reporter = self._get_reporter()
        breaker = self._get_circuit_breaker()

        errors = [{
            "step": error_info.get("stage", "unknown"),
            "error_type": error_info.get("type", "unknown"),
            "message": error_info.get("message", ""),
            "severity": error_info.get("severity", "major"),
            "timestamp": datetime.now().isoformat(),
        }]

        metrics = {
            "completeness": max(0.0, 1.0 - self._consecutive_failures * 0.2),
            "accuracy": 0.8,
            "coverage": 0.75,
        }

        workflow_steps = [{
            "step": f"Stage_{i+1}",
            "status": "failed" if i < self._consecutive_failures else "passed",
            "duration": 0.0,
        } for i in range(7)]

        try:
            report_path = reporter.generate_report(
                title=f"熔断诊断_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                errors=errors,
                metrics=metrics,
                workflow_steps=workflow_steps,
            )
            self._last_report_path = report_path
            logger.info(f"熔断诊断报告已生成: {report_path}")
        except Exception as e:
            logger.error(f"生成诊断报告失败: {e}", exc_info=True)


# ════════════════════════════════════════════════════════════
# 流水线编排器
# ════════════════════════════════════════════════════════════

class QualityPipeline:
    """
    九阶段质量控制流水线编排器

    使用示例：
        pipeline = QualityPipeline(config)
        results = pipeline.run(drug_result)

        # 查看整体结果
        print(results.summary)

        # 查看详细结果
        for checker_name, result in results.check_results.items():
            print(f"{checker_name}: {result.status}")
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        """
        初始化流水线

        Args:
            config: 流水线配置（可选，使用默认配置如果未提供）
        """
        self.config = config or PipelineConfig()

        self.checkers: List[BaseChecker] = [
            ConnectionChecker(self.config),
            SchemaValidator(self.config),
            DataCleaner(self.config),
            DataTransformer(self.config),
            LLMOutputValidator(self.config),
            CrossSourceValidator(self.config),
            OutputFormatter(self.config),
            LoopDetectionChecker(self.config),
            CircuitBreakerChecker(self.config),
        ]

        logger.info(
            "质量控制流水线初始化完成（九阶段）",
            extra={"checker_count": len(self.checkers)}
        )

    def run(self, drug_result: DrugResult) -> 'PipelineResults':
        """
        运行完整的质量控制流水线
        
        Args:
            drug_result: 药品查询结果（包含raw_data, parsed_data, markdown_content等）

        Returns:
            PipelineResults: 包含所有检查结果的汇总对象
        """
        logger.info(
            "开始运行质量控制流水线",
            extra={
                "drug_name": drug_result.drug_name,
                "checkers_count": len(self.checkers),
            }
        )

        start_time = datetime.now()
        check_results: Dict[str, CheckResult] = {}

        # 依次执行每个检查器
        for checker in self.checkers:
            try:
                logger.debug(f"执行检查器: {checker.name}")
                result = checker.check(drug_result)
                check_results[checker.name] = result

                # 如果是关键失败，可以选择提前终止
                if result.status == "failed" and self._should_stop_on_failure(checker.name):
                    logger.warning(
                        f"检查器 {checker.name} 返回失败状态，终止后续检查",
                        extra={"failed_checker": checker.name}
                    )
                    break

            except Exception as e:
                logger.error(
                    f"检查器 {checker.name} 执行异常: {str(e)}",
                    exc_info=True
                )
                check_results[checker.name] = CheckResult(
                    status="failed",
                    message=f"检查器执行异常: {str(e)}",
                    details={"exception": str(e)},
                    checker_name=checker.name,
                )

        end_time = datetime.now()
        execution_time = (end_time - start_time).total_seconds()

        # 创建结果汇总
        results = PipelineResults(
            drug_name=drug_result.drug_name,
            check_results=check_results,
            execution_time_seconds=execution_time,
            timestamp=start_time.isoformat(),
            config_used=self.config,
        )

        logger.info(
            "质量控制流水线执行完成",
            extra={
                "drug_name": drug_result.drug_name,
                "execution_time": execution_time,
                "overall_status": results.overall_status,
                "passed_count": results.passed_count,
                "warning_count": results.warning_count,
                "failed_count": results.failed_count,
            }
        )

        return results

    def _should_stop_on_failure(self, checker_name: str) -> bool:
        """判断是否应该在某个检查器失败时终止流水线"""
        # ConnectionChecker 和 SchemaValidator 的失败可能导致后续检查无意义
        critical_checkers = ["ConnectionChecker", "SchemaValidator"]
        return checker_name in critical_checkers

    def run_single_checker(self, checker_class: type, drug_result: DrugResult) -> CheckResult:
        """
        单独运行某个检查器（用于调试或特定场景）

        Args:
            checker_class: 检查器类
            drug_result: 药品查询结果

        Returns:
            CheckResult: 该检查器的结果
        """
        checker = checker_class(self.config)
        return checker.check(drug_result)


@dataclass
class PipelineResults:
    """流水线执行结果的汇总"""

    drug_name: str
    check_results: Dict[str, CheckResult]
    execution_time_seconds: float
    timestamp: str
    config_used: PipelineConfig

    @property
    def overall_status(self) -> str:
        """整体状态判定"""
        statuses = [r.status for r in self.check_results.values()]
        if "failed" in statuses:
            return "failed"
        elif "warning" in statuses:
            return "warning"
        elif statuses:
            return "passed"
        return "unknown"

    @property
    def passed_count(self) -> int:
        return sum(1 for r in self.check_results.values() if r.status == "passed")

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.check_results.values() if r.status == "warning")

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.check_results.values() if r.status == "failed")

    @property
    def summary(self) -> str:
        """生成人类可读的结果摘要"""
        lines = [
            f"=" * 60,
            f"质量控制流水线执行报告",
            f"=" * 60,
            f"",
            f"药品名称: {self.drug_name}",
            f"执行时间: {self.timestamp}",
            f"耗时: {self.execution_time_seconds:.2f} 秒",
            f"",
            f"整体状态: {self.overall_status.upper()}",
            f"",
            f"检查结果汇总:",
            f"  [OK] 通过: {self.passed_count}",
            f"  [WARN] 警告: {self.warning_count}",
            f"  [FAIL] 失败: {self.failed_count}",
            f"",
            f"详细结果:",
            f"-" * 60,
        ]

        for checker_name, result in self.check_results.items():
            status_icon = {"passed": "[OK]", "warning": "[WARN]", "failed": "[FAIL]", "skipped": "[SKIP]"}.get(result.status, "[?]")
            lines.append(f"{status_icon} {checker_name}")
            lines.append(f"   状态: {result.status}")
            lines.append(f"   消息: {result.message}")
            if result.details:
                detail_str = json.dumps(result.details, ensure_ascii=False, indent=2)
                if len(detail_str) > 200:
                    detail_str = detail_str[:200] + "..."
                lines.append(f"   详情: {detail_str}")
            lines.append("")

        lines.append("=" * 60)
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（便于序列化和API返回）"""
        return {
            "drug_name": self.drug_name,
            "overall_status": self.overall_status,
            "execution_time_seconds": self.execution_time_seconds,
            "timestamp": self.timestamp,
            "summary": {
                "passed": self.passed_count,
                "warning": self.warning_count,
                "failed": self.failed_count,
                "total": len(self.check_results),
            },
            "check_results": {
                name: result.to_dict() for name, result in self.check_results.items()
            },
        }

    def to_json(self, indent: int = 2) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def save_report(self, output_path: Path) -> Path:
        """保存质检报告到文件"""
        output_path = Path(output_path)
        output_path.write_text(self.to_json(), encoding='utf-8')
        logger.info(f"质检报告已保存: {output_path}")
        return output_path


# ════════════════════════════════════════════════════════════
# 便捷函数
# ════════════════════════════════════════════════════════════

def run_quality_pipeline(
    drug_name: str,
    raw_data: Dict[str, Any],
    parsed_data: Dict[str, Any],
    markdown_content: str,
    report_path: Optional[Path] = None,
    zip_path: Optional[Path] = None,
    config: Optional[PipelineConfig] = None,
) -> PipelineResults:
    """
    便捷函数：快速运行质量控制流水线

    Args:
        drug_name: 药品名称
        raw_data: 原始数据字典
        parsed_data: 解析后的数据字典
        markdown_content: Markdown格式的报告内容
        report_path: 报告文件路径（可选）
        zip_path: ZIP文件路径（可选）
        config: 自定义配置（可选）

    Returns:
        PipelineResults: 质检结果

    使用示例：
        results = run_quality_pipeline(
            drug_name="阿托伐他汀",
            raw_data=my_raw_data,
            parsed_data=my_parsed_data,
            markdown_content=my_markdown,
        )
        print(results.summary)
    """
    drug_result = DrugResult(
        drug_name=drug_name,
        raw_data=raw_data,
        parsed_data=parsed_data,
        markdown_content=markdown_content,
        report_path=report_path,
        zip_path=zip_path,
    )

    pipeline = QualityPipeline(config=config)
    return pipeline.run(drug_result)
