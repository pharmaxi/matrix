"""
五维度药品数据质量评分器

提供药品数据的五维度质量评估功能：
  - 准确性（Accuracy）：与权威源抽样比对一致性
  - 完整性（Completeness）：必填字段覆盖率
  - 及时性（Timeliness）：数据新鲜度评分
  - 一致性（Consistency）：跨源字段吻合率
  - 有效性（Validity）：格式范围合规率
"""

from .quality_scorer import (
    BaseMetric,
    AccuracyMetric,
    CompletenessMetric,
    TimelinessMetric,
    ConsistencyMetric,
    ValidityMetric,
    QualityScorer,
    QualityScore,
    DrugResult,
    create_quality_scorer,
)

__all__ = [
    'BaseMetric',
    'AccuracyMetric',
    'CompletenessMetric',
    'TimelinessMetric',
    'ConsistencyMetric',
    'ValidityMetric',
    'QualityScorer',
    'QualityScore',
    'DrugResult',
    'create_quality_scorer',
]
