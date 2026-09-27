import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


class DataNormalizer:
    def normalize(self, raw_data: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        standardized = {}

        for source_key, source_info in raw_data.items():
            standardized[source_key] = self._normalize_entry(source_key, source_info)

        logger.info(f"[DataNormalizer] 标准化 {len(standardized)} 个数据源")
        return standardized

    def _normalize_entry(self, source_key: str, source_info: Dict[str, Any]) -> Dict[str, Any]:
        data = source_info.get("data", {})

        return {
            "source_key": source_key,
            "display_name": source_info.get("display_name", source_key),
            "collection_time": source_info.get("collected_at", ""),
            "status": data.get("status", "unknown"),
            "drug_name": data.get("drug_name", ""),
            "products": data.get("products", []) or data.get("reference_drugs", []),
            "product_count": len(
                data.get("products", []) or data.get("reference_drugs", [])
            ),
            "has_pk_data": bool(data.get("pk_parameters") or data.get("pk_parsed")),
            "has_indications": bool(data.get("indications")),
            "has_dosage": bool(data.get("dosage_and_administration")),
            "has_adverse_reactions": bool(data.get("adverse_reactions")),
            "_raw_data": data,
        }
