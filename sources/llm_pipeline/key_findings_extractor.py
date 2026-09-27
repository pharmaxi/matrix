import logging
from typing import Dict, Any, List

from .config import REGULATORY_SOURCES, TRIAL_SOURCES

logger = logging.getLogger(__name__)


class KeyFindingsExtractor:
    def extract(self, drug_name: str, data: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
        findings = []

        pk_sources = [k for k, v in data.items() if v.get("has_pk_data")]
        if pk_sources:
            findings.append({
                "category": "pharmacokinetics",
                "priority": "high",
                "finding": f"在{len(pk_sources)}个数据源中找到药代动力学(PK)数据",
                "sources": pk_sources,
                "significance": "PK数据对于生物等效性评估至关重要",
            })

        available_regulatory = [s for s in REGULATORY_SOURCES if s in data]
        if len(available_regulatory) >= 3:
            findings.append({
                "category": "regulatory_status",
                "priority": "critical",
                "finding": f"该药品在{len(available_regulatory)}个国家/地区有监管批准记录",
                "regions": [s.split("_", 1)[1].upper() for s in available_regulatory],
                "significance": "多地区监管批准表明该药品具有广泛的国际认可",
            })

        trial_sources = [s for s in TRIAL_SOURCES if s in data]
        if trial_sources:
            findings.append({
                "category": "clinical_evidence",
                "priority": "high",
                "finding": f"发现{len(trial_sources)}个临床试验相关数据源",
                "sources": trial_sources,
                "significance": "临床试验数据支持安全性和有效性评估",
            })

        return findings
