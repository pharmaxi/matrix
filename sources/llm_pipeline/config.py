import json
import logging
from typing import Dict, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_SOURCE_DIRS = {
    "01_cde_reflisted": "CDE参比制剂目录",
    "02_fda_drugs": "FDA药品数据库",
    "03_fda_guidance": "FDA指南文档",
    "04_cde_trials": "CDE临床试验公示",
    "05_ema": "EMA欧洲药品",
    "06_pmda": "PMDA日本药品",
    "07_nmpa": "NMPA中国药品",
    "08_fda_review": "FDA审评报告",
    "09_cde_yzxpj": "CDE一致性评价",
    "10_pubmed": "PubMed文献数据",
    "11_dailymed": "DailyMed说明书",
    "12_ich_m13a": "ICH M13A指南",
}

QUALITY_WEIGHTS = {
    "completeness": 0.25,
    "accuracy": 0.25,
    "consistency": 0.20,
    "timeliness": 0.15,
    "coverage": 0.15,
}

AUTHORITATIVE_SOURCES = ["02_fda_drugs", "05_ema", "01_cde_reflisted"]

REGULATORY_SOURCES = ["01_cde_reflisted", "02_fda_drugs", "05_ema", "06_pmda", "07_nmpa"]

TRIAL_SOURCES = ["04_cde_trials", "10_pubmed"]

COMPLETENESS_FIELDS = ["has_pk_data", "has_indications", "has_dosage", "has_adverse_reactions"]

SOURCE_OVERLAP_PAIRS = {
    "fda_vs_ema": ("02_fda_drugs", "05_ema"),
    "cde_vs_nmpa": ("01_cde_reflisted", "07_nmpa"),
    "pubmed_vs_dailymed": ("10_pubmed", "11_dailymed"),
}


class PipelineConfig:
    def __init__(
        self,
        source_dirs: Optional[Dict[str, str]] = None,
        sources_data_base: Optional[Path] = None,
        output_base: Optional[Path] = None,
        quality_weights: Optional[Dict[str, float]] = None,
        config_path: Optional[Path] = None,
    ):
        self.sources_data_base = sources_data_base or Path("sources_data")
        self.output_base = output_base or Path("sources_data/llm_analyses")
        self.quality_weights = quality_weights or dict(QUALITY_WEIGHTS)
        self.source_dirs = source_dirs or self._load_source_config(config_path)
        self.output_base.mkdir(parents=True, exist_ok=True)

    def _load_source_config(self, config_path: Optional[Path] = None) -> Dict[str, str]:
        if config_path and config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and loaded:
                    logger.info(f"[PipelineConfig] 从 {config_path} 加载数据源配置")
                    return loaded
            except Exception as e:
                logger.warning(f"[PipelineConfig] 加载配置文件失败: {e}，使用默认配置")
        return dict(DEFAULT_SOURCE_DIRS)
