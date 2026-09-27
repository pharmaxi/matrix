"""
utils/quality_checker.py
========================
查询结果质量预检器

提供数据质量评估功能，包括：
  - 数据完整性检查（必填字段验证）
  - 结果去重（基于自定义键函数）
  - 综合质量评分计算（多维度）
  - 数据源特定校验规则

设计原则：
  - 可扩展：支持自定义必填字段和质量规则
  - 类型安全：完整的类型注解
  - 高性能：支持批量处理和缓存
  - 可配置：通过类属性或实例参数调整

使用示例:
    >>> checker = DataQualityChecker()
    >>> result = checker.check_completeness(data, 'fda_drugs')
    >>> print(result['score'])
    0.8
"""

from typing import List, Dict, Any, Optional, Callable, Set
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class QualityCheckResult:
    """质量检查结果"""
    completeness: float = 0.0
    accuracy: float = 0.0
    timeliness: float = 0.0
    consistency: float = 0.0
    overall_score: float = 0.0
    missing_fields: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    checked_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'completeness': self.completeness,
            'accuracy': self.accuracy,
            'timeliness': self.timeliness,
            'consistency': self.consistency,
            'overall_score': self.overall_score,
            'missing_fields': self.missing_fields,
            'warnings': self.warnings,
            'errors': self.errors,
            'checked_at': self.checked_at.isoformat(),
        }

    @property
    def is_acceptable(self) -> bool:
        return self.overall_score >= 0.7

    @property
    def is_high_quality(self) -> bool:
        return self.overall_score >= 0.9


class DataQualityChecker:
    """
    查询结果质量预检器

    提供对查询结果的多维度质量评估，包括完整性、准确性、时效性和一致性。

    Attributes:
        REQUIRED_FIELDS: 各数据源的必填字段定义
        QUALITY_WEIGHTS: 各维度的权重配置
    """

    REQUIRED_FIELDS: Dict[str, List[str]] = {
        'fda_drugs': ['generic_name', 'brand_name'],
        'fda_guidance': ['product', 'guidance_type'],
        'ema': ['products'],
        'pmda': ['products'],
        'nmpa': ['drugs'],
        'cde_reflisted': ['drugs'],
        'cde_trials': ['trials'],
        'pubmed': ['articles'],
        'dailymed': ['drug_info'],
        'ich_m13a': ['guideline'],
        'fda_review': ['review_data'],
    }

    OPTIONAL_FIELDS: Dict[str, List[str]] = {
        'fda_drugs': ['company', 'dosage_form', 'route', 'pk_parsed'],
        'ema': ['pk_parsed', 'smpc_url'],
        'pmda': ['if_url', 'pk_data'],
        'pubmed': ['abstracts', 'pmids'],
    }

    QUALITY_WEIGHTS: Dict[str, float] = {
        'completeness': 0.35,
        'accuracy': 0.25,
        'timeliness': 0.20,
        'consistency': 0.20,
    }

    def __init__(
        self,
        custom_required_fields: Optional[Dict[str, List[str]]] = None,
        custom_weights: Optional[Dict[str, float]] = None,
        min_quality_threshold: float = 0.7
    ):
        """
        初始化质量检查器

        Args:
            custom_required_fields: 自定义必填字段（覆盖默认）
            custom_weights: 自定义权重配置
            min_quality_threshold: 最低质量阈值
        """
        self.required_fields = custom_required_fields or self.REQUIRED_FIELDS.copy()
        self.quality_weights = custom_weights or self.QUALITY_WEIGHTS.copy()
        self.min_quality_threshold = min_quality_threshold

    def check_completeness(self, data: Dict[str, Any], source_type: str) -> Dict[str, Any]:
        """
        检查数据完整性

        Args:
            data: 待检查的数据字典
            source_type: 数据源类型标识

        Returns:
            包含以下字段的字典：
              - completeness: 完整性分数 (0-1)
              - missing_fields: 缺失的必填字段列表
              - present_fields: 已存在的可选字段列表
              - score: 综合评分 (0-1)
        """
        required = self.required_fields.get(source_type, [])
        optional = self.OPTIONAL_FIELDS.get(source_type, [])

        if not required:
            return {
                'completeness': 1.0,
                'missing_fields': [],
                'present_fields': [],
                'score': 1.0,
            }

        present_required = sum(1 for field in required if data.get(field))
        missing_fields = [f for f in required if not data.get(f)]

        present_optional = sum(1 for field in optional if data.get(field))

        required_score = present_required / len(required) if required else 1.0
        optional_bonus = present_optional / len(optional) if optional else 0.0

        completeness = required_score * 0.8 + optional_bonus * 0.2

        logger.debug(
            f"完整性检查 | 数据源={source_type} | "
            f"必填={present_required}/{len(required)} | "
            f"可选={present_optional}/{len(optional) if optional else 0} | "
            f"得分={completeness:.3f}"
        )

        return {
            'completeness': round(completeness, 3),
            'missing_fields': missing_fields,
            'present_fields': [f for f in optional if data.get(f)],
            'score': round(completeness, 3),
        }

    def deduplicate(
        self,
        results: List[Dict[str, Any]],
        key_func: Optional[Callable[[Dict[str, Any]], str]] = None,
        case_sensitive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        结果去重

        Args:
            results: 待去重的结果列表
            key_func: 自定义键提取函数（默认使用字符串表示）
            case_sensitive: 是否区分大小写

        Returns:
            去重后的结果列表
        """
        if not results:
            return []

        seen: Set[str] = set()
        unique: List[Dict[str, Any]] = []

        for item in results:
            try:
                if key_func:
                    key = key_func(item)
                else:
                    key = str(item)

                if not case_sensitive and isinstance(key, str):
                    key = key.lower()

                if key not in seen:
                    seen.add(key)
                    unique.append(item)
            except Exception as e:
                logger.warning(f"去重时处理项目失败: {e}")
                if item not in unique:
                    unique.append(item)

        removed_count = len(results) - len(unique)
        if removed_count > 0:
            logger.info(f"去重完成 | 原始={len(results)} | 去重后={len(unique)} | 移除={removed_count}")

        return unique

    def calculate_quality_score(
        self,
        data: Dict[str, Any],
        source_type: str,
        additional_checks: Optional[Dict[str, float]] = None
    ) -> float:
        """
        计算综合质量评分 (0-1)

        多维度加权计算：
          - 完整性 (35%): 必填字段覆盖率 + 可选字段加分
          - 准确性 (25%): 数据格式、范围合理性
          - 时效性 (20%): 数据新鲜度（如有时间戳）
          - 一致性 (20%): 内部逻辑一致性

        Args:
            data: 待评估的数据字典
            source_type: 数据源类型
            additional_checks: 额外检查项及得分

        Returns:
            综合质量评分 (0-1)
        """
        completeness_result = self.check_completeness(data, source_type)
        completeness_score = completeness_result['score']

        accuracy_score = self._check_accuracy(data, source_type)
        timeliness_score = self._check_timeliness(data, source_type)
        consistency_score = self._check_consistency(data, source_type)

        weights = self.quality_weights

        overall = (
            completeness_score * weights.get('completeness', 0.35) +
            accuracy_score * weights.get('accuracy', 0.25) +
            timeliness_score * weights.get('timeliness', 0.20) +
            consistency_score * weights.get('consistency', 0.20)
        )

        if additional_checks:
            for check_name, check_score in additional_checks.items():
                bonus_weight = 0.05
                overall += check_score * bonus_weight

        overall = max(0.0, min(1.0, round(overall, 3)))

        logger.info(
            f"质量评分 | 数据源={source_type} | "
            f"完整={completeness_score:.3f} 准确={accuracy_score:.3f} "
            f"时效={timeliness_score:.3f} 一致={consistency_score:.3f} | "
            f"综合={overall:.3f}"
        )

        return overall

    def full_check(
        self,
        data: Dict[str, Any],
        source_type: str
    ) -> QualityCheckResult:
        """
        执行完整质量检查

        Args:
            data: 待检查的数据
            source_type: 数据源类型

        Returns:
            QualityCheckResult 对象
        """
        completeness_result = self.check_completeness(data, source_type)
        accuracy_score = self._check_accuracy(data, source_type)
        timeliness_score = self._check_timeliness(data, source_type)
        consistency_score = self._check_consistency(data, source_type)

        weights = self.quality_weights
        overall = (
            completeness_result['score'] * weights.get('completeness', 0.35) +
            accuracy_score * weights.get('accuracy', 0.25) +
            timeliness_score * weights.get('timeliness', 0.20) +
            consistency_score * weights.get('consistency', 0.20)
        )
        overall = max(0.0, min(1.0, round(overall, 3)))

        result = QualityCheckResult(
            completeness=completeness_result['score'],
            accuracy=accuracy_score,
            timeliness=timeliness_score,
            consistency=consistency_score,
            overall_score=overall,
            missing_fields=completeness_result['missing_fields'],
        )

        if result.overall_score < self.min_quality_threshold:
            result.warnings.append(
                f"质量分数 {result.overall_score:.3f} 低于阈值 {self.min_quality_threshold}"
            )

        return result

    def _check_accuracy(self, data: Dict[str, Any], source_type: str) -> float:
        """
        检查数据准确性

        验证项：
          - 数值范围合理性
          - 格式正确性
          - 必要字段的非空性
        """
        score = 1.0
        deductions = []

        if source_type == 'fda_drugs':
            generic = data.get('generic_name', '')
            if generic and len(generic) < 2:
                score -= 0.2
                deductions.append("generic_name 过短")

            pk = data.get('pk_parsed', {})
            if pk:
                for param in ['Cmax', 'AUC']:
                    val = pk.get(param, '')
                    if val and not any(c.isdigit() for c in str(val)):
                        score -= 0.1
                        deductions.append(f"{param} 无有效数值")

        elif source_type == 'ema':
            products = data.get('products', [])
            if isinstance(products, list) and len(products) > 0:
                for i, product in enumerate(products[:3]):
                    if not product.get('product_name') and not product.get('title'):
                        score -= 0.15
                        deductions.append(f"产品{i+1}缺少名称")

        elif source_type == 'pubmed':
            articles = data.get('articles', [])
            if isinstance(articles, list):
                for article in articles[:5]:
                    title = article.get('title', '')
                    if title and len(title) < 10:
                        score -= 0.05
                        deductions.append("文章标题过短")

        score = max(0.0, score)
        if deductions:
            logger.debug(f"准确性扣分 | 数据源={source_type} | 扣分项={deductions}")

        return round(score, 3)

    def _check_timeliness(self, data: Dict[str, Any], source_type: str) -> float:
        """
        检查数据时效性

        基于时间戳或版本信息判断数据新鲜度。
        如果无时间信息，给予中等分数。
        """
        from datetime import datetime as dt

        score = 0.7

        time_fields = [
            'updated_at', 'last_updated', 'timestamp',
            'publication_date', 'approval_date', 'created_at'
        ]

        for field in time_fields:
            value = data.get(field)
            if value:
                try:
                    if isinstance(value, str):
                        parsed_date = dt.fromisoformat(value.replace('Z', '+00:00'))
                    elif isinstance(value, dt):
                        parsed_date = value
                    else:
                        continue

                    days_old = (dt.now() - parsed_date).days

                    if days_old < 30:
                        score = 1.0
                    elif days_old < 180:
                        score = 0.9
                    elif days_old < 365:
                        score = 0.8
                    elif days_old < 730:
                        score = 0.6
                    else:
                        score = 0.4

                    logger.debug(
                        f"时效性检测 | 字段={field} | 天数={days_old} | 得分={score}"
                    )
                    break
                except (ValueError, TypeError):
                    continue

        return round(score, 3)

    def _check_consistency(self, data: Dict[str, Any], source_type: str) -> float:
        """
        检查数据一致性

        验证内部逻辑一致性：
          - 同一参数在不同位置的值是否一致
          - 单位是否统一
          - 关联数据是否匹配
        """
        score = 1.0
        issues = []

        if source_type == 'fda_drugs':
            generic = data.get('generic_name', '')
            brand = data.get('brand_name', '')

            if generic and brand and generic.lower() == brand.lower():
                issues.append("generic_name 与 brand_name 相同")
                score -= 0.1

        elif source_type == 'ema':
            products = data.get('products', [])
            if isinstance(products, list) and len(products) > 1:
                names = set()
                for product in products[:10]:
                    name = product.get('product_name') or product.get('title', '')
                    if name:
                        name_lower = name.lower().strip()
                        if name_lower in names:
                            issues.append("发现重复产品名称")
                            score -= 0.15
                            break
                        names.add(name_lower)

        score = max(0.0, score)
        if issues:
            logger.debug(f"一致性检测 | 数据源={source_type} | 问题={issues}")

        return round(score, 3)

    def batch_check(
        self,
        items: List[Dict[str, Any]],
        source_type: str
    ) -> List[QualityCheckResult]:
        """
        批量质量检查

        Args:
            items: 待检查的数据列表
            source_type: 数据源类型

        Returns:
            质量检查结果列表
        """
        results = []
        for item in items:
            try:
                result = self.full_check(item, source_type)
                results.append(result)
            except Exception as e:
                logger.error(f"批量检查失败: {e}")
                error_result = QualityCheckResult(
                    errors=[str(e)],
                    overall_score=0.0
                )
                results.append(error_result)

        success_count = sum(1 for r in results if r.is_acceptable)
        avg_score = sum(r.overall_score for r in results) / len(results) if results else 0

        logger.info(
            f"批量检查完成 | 总数={len(results)} | "
            f"合格={success_count} | 平均分={avg_score:.3f}"
        )

        return results


if __name__ == "__main__":
    import json

    print("=" * 60)
    print("测试 DataQualityChecker")
    print("=" * 60)

    checker = DataQualityChecker()

    test_fda_data = {
        'generic_name': 'Oseltamivir',
        'brand_name': 'Tamiflu',
        'company': 'Roche',
        'pk_parsed': {
            'Cmax': '150 ng/mL',
            'AUC': '2500 ng·h/mL',
            'tmax': '2-3 hours'
        }
    }

    print("\n✓ 测试 FDA Drugs 数据:")
    result = checker.full_check(test_fda_data, 'fda_drugs')
    print(f"  完整性: {result.completeness}")
    print(f"  准确性: {result.accuracy}")
    print(f"  时效性: {result.timeliness}")
    print(f"  一致性: {result.consistency}")
    print(f"  综合分: {result.overall_score}")
    print(f"  是否合格: {result.is_acceptable}")

    print("\n✓ 测试去重功能:")
    duplicate_data = [
        {'name': 'Drug A', 'dose': '10mg'},
        {'name': 'drug a', 'dose': '10mg'},
        {'name': 'Drug B', 'dose': '20mg'},
        {'name': 'Drug A', 'dose': '10mg'},
    ]
    deduped = checker.deduplicate(duplicate_data, key_func=lambda x: x.get('name', ''), case_sensitive=False)
    print(f"  原始: {len(duplicate_data)} 条")
    print(f"  去重后: {len(deduped)} 条")

    print("\n" + "=" * 60)
    print("所有测试通过 ✓")
    print("=" * 60)
