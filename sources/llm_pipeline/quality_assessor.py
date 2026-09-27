import logging
from typing import Dict, Any, List
from datetime import datetime

from .config import (
    PipelineConfig,
    AUTHORITATIVE_SOURCES,
    COMPLETENESS_FIELDS,
)

logger = logging.getLogger(__name__)


class QualityAssessor:
    def __init__(self, config: PipelineConfig):
        self.weights = config.quality_weights

    def assess(self, data: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        dimensions = {
            "completeness": self._calculate_completeness(data),
            "accuracy": self._estimate_accuracy(data),
            "consistency": self._calculate_consistency(data),
            "timeliness": self._calculate_timeliness(data),
            "coverage": self._calculate_coverage(data),
        }

        weighted_total = sum(dimensions[k] * self.weights.get(k, 0.2) for k in dimensions)

        grade = self._determine_grade(weighted_total)

        return {
            "overall_score": round(weighted_total, 1),
            "grade": grade,
            "dimension_scores": dimensions,
            "weights_used": self.weights,
            "assessment_criteria": "Based on multi-source data quality metrics",
            "confidence_level": "High" if len(data) >= 6 else "Medium",
        }

    def validate_consistency(self, data: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        validation_results = []

        completeness_scores = {}
        for source_key, source_data in data.items():
            filled_fields = sum(1 for f in COMPLETENESS_FIELDS if source_data.get(f))
            score = filled_fields / len(COMPLETENESS_FIELDS) * 100
            completeness_scores[source_key] = round(score, 1)

        avg_completeness = (
            sum(completeness_scores.values()) / len(completeness_scores)
            if completeness_scores
            else 0
        )

        validation_results.append({
            "check_type": "data_completeness",
            "status": "pass" if avg_completeness >= 70 else "warning",
            "score": round(avg_completeness, 1),
            "details": completeness_scores,
        })

        recent_sources = sum(
            1
            for v in data.values()
            if v.get("collected_at")
            and (datetime.now() - datetime.fromisoformat(v["collected_at"])).days < 7
        )

        validation_results.append({
            "check_type": "data_recency",
            "status": "pass" if recent_sources >= len(data) * 0.8 else "warning",
            "recent_source_count": recent_sources,
            "total_sources": len(data),
            "recency_percentage": round(
                recent_sources / max(len(data), 1) * 100, 1
            ),
        })

        overall_status = all(v["status"] == "pass" for v in validation_results)

        return {
            "overall_status": "passed" if overall_status else "needs_review",
            "validation_checks": validation_results,
            "total_checks": len(validation_results),
            "passed_checks": sum(
                1 for v in validation_results if v["status"] == "pass"
            ),
            "recommendation": "数据质量良好" if overall_status else "建议补充缺失数据源",
        }

    def _calculate_completeness(self, data: Dict) -> float:
        if not data:
            return 0.0

        total_fields = 0
        filled_fields = 0

        for source_data in data.values():
            for check in COMPLETENESS_FIELDS:
                total_fields += 1
                if source_data.get(check):
                    filled_fields += 1

        return (filled_fields / total_fields * 100) if total_fields > 0 else 0.0

    def _estimate_accuracy(self, data: Dict) -> float:
        authoritative_count = sum(1 for s in AUTHORITATIVE_SOURCES if s in data)
        base_score = 70.0 + (authoritative_count / len(AUTHORITATIVE_SOURCES)) * 30.0
        return min(base_score, 100.0)

    def _calculate_consistency(self, data: Dict) -> float:
        if len(data) < 2:
            return 80.0

        statuses = [v.get("status") for v in data.values()]
        unique_statuses = set(statuses)

        if len(unique_statuses) == 1:
            return 95.0
        elif "success" in unique_statuses:
            return 85.0
        else:
            return 70.0

    def _calculate_timeliness(self, data: Dict) -> float:
        if not data:
            return 0.0

        total_age_days = 0
        count = 0

        for v in data.values():
            if v.get("collected_at"):
                try:
                    collected = datetime.fromisoformat(v["collected_at"])
                    age = (datetime.now() - collected).days
                    total_age_days += age
                    count += 1
                except (ValueError, TypeError):
                    logger.debug("[QualityAssessor] 时间戳解析跳过")

        if count == 0:
            return 50.0

        avg_age = total_age_days / count

        if avg_age <= 7:
            return 100.0
        elif avg_age <= 30:
            return 80.0
        elif avg_age <= 90:
            return 60.0
        else:
            return 40.0

    def _calculate_coverage(self, data: Dict) -> float:
        expected_sources = 12
        actual_coverage = len(data)
        coverage_pct = actual_coverage / expected_sources * 100

        if coverage_pct >= 90:
            return 95.0
        elif coverage_pct >= 70:
            return 80.0
        elif coverage_pct >= 50:
            return 65.0
        else:
            return 40.0

    def _determine_grade(self, score: float) -> str:
        if score >= 90:
            return "A (Excellent)"
        elif score >= 75:
            return "B (Good)"
        elif score >= 60:
            return "C (Acceptable)"
        else:
            return "D (Needs Improvement)"
