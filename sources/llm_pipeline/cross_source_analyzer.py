import logging
from typing import Dict, Any

from .config import SOURCE_OVERLAP_PAIRS

logger = logging.getLogger(__name__)


class CrossSourceAnalyzer:
    def analyze(self, data: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        sources_with_products = [
            (k, v) for k, v in data.items() if v.get("product_count", 0) > 0
        ]

        total_products_across_sources = sum(
            v["product_count"] for _, v in sources_with_products
        )

        overlap_analysis = {}
        for pair_name, (src1, src2) in SOURCE_OVERLAP_PAIRS.items():
            overlap_analysis[pair_name] = self._compare_two_sources(data, src1, src2)

        return {
            "total_sources_analyzed": len(data),
            "sources_with_product_data": len(sources_with_products),
            "total_product_records": total_products_across_sources,
            "coverage_percentage": round(
                len(sources_with_products) / max(len(data), 1) * 100, 1
            ),
            "source_overlap_analysis": overlap_analysis,
            "notes": (
                f"分析了{len(sources_with_products)}个包含产品数据的数据源，"
                f"共发现{total_products_across_sources}条产品记录"
            ),
        }

    def _compare_two_sources(
        self, data: Dict, src1: str, src2: str
    ) -> Dict[str, Any]:
        s1 = data.get(src1, {})
        s2 = data.get(src2, {})

        has_s1 = bool(s1.get("product_count", 0) > 0)
        has_s2 = bool(s2.get("product_count", 0) > 0)

        return {
            f"{src1}_available": has_s1,
            f"{src2}_available": has_s2,
            "both_available": has_s1 and has_s2,
            "comparison_possible": has_s1 and has_s2,
        }
