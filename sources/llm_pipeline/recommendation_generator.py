import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)


class RecommendationGenerator:
    def generate(
        self,
        cross_analysis: Dict[str, Any],
        consistency: Dict[str, Any],
        quality: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        recommendations = []

        grade = quality.get("grade", "")

        if "D" in grade or "C" in grade:
            recommendations.append({
                "priority": "high",
                "category": "data_enhancement",
                "recommendation": "建议补充更多数据源以提高分析全面性",
                "actionable": True,
                "effort": "medium",
            })

        if consistency.get("overall_status") == "needs_review":
            failed_checks = [
                c["check_type"]
                for c in consistency.get("validation_checks", [])
                if c["status"] != "pass"
            ]
            recommendations.append({
                "priority": "medium",
                "category": "quality_improvement",
                "recommendation": f"需要关注以下验证项: {', '.join(failed_checks)}",
                "actionable": True,
                "effort": "low",
            })

        coverage = cross_analysis.get("coverage_percentage", 0)
        if coverage < 70:
            recommendations.append({
                "priority": "high",
                "category": "coverage_expansion",
                "recommendation": f"当前数据源覆盖率仅{coverage}%，建议增加更多区域监管数据",
                "actionable": True,
                "effort": "high",
            })

        if not recommendations:
            recommendations.append({
                "priority": "low",
                "category": "maintenance",
                "recommendation": "当前数据质量和覆盖范围良好，建议定期更新以保持时效性",
                "actionable": True,
                "effort": "low",
            })

        return recommendations
