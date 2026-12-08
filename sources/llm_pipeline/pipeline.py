import logging
from typing import Dict, Any, Optional
from datetime import datetime

from .config import PipelineConfig
from .data_collector import DataCollector
from .data_normalizer import DataNormalizer
from .cross_source_analyzer import CrossSourceAnalyzer
from .key_findings_extractor import KeyFindingsExtractor
from .quality_assessor import QualityAssessor
from .recommendation_generator import RecommendationGenerator
from .result_persister import ResultPersister

logger = logging.getLogger(__name__)


class LLMPipeline:
    def __init__(self, config: Optional[PipelineConfig] = None):
        self.config = config or PipelineConfig()

        self.data_collector = DataCollector(self.config)
        self.data_normalizer = DataNormalizer()
        self.cross_source_analyzer = CrossSourceAnalyzer()
        self.key_findings_extractor = KeyFindingsExtractor()
        self.quality_assessor = QualityAssessor(self.config)
        self.recommendation_generator = RecommendationGenerator()
        self.result_persister = ResultPersister(self.config.output_base)

    async def analyze_drug(self, drug_name: str) -> Dict[str, Any]:
        logger.info(f"[LLM-Pipeline] 开始深度分析: {drug_name}")

        all_source_data = await self.data_collector.collect(drug_name)

        if not all_source_data:
            return {
                "status": "error",
                "drug_name": drug_name,
                "error": "未找到任何数据源的数据",
                "note": "请先运行数据采集流程",
            }

        standardized_data = self.data_normalizer.normalize(all_source_data)

        llm_analysis = self._perform_analysis(drug_name, standardized_data)

        final_result = {
            "status": "success",
            "drug_name": drug_name,
            "analysis_timestamp": datetime.now().isoformat(),
            "pipeline_version": "1.0",
            "data_sources_summary": self.data_collector.build_sources_summary(
                all_source_data
            ),
            **llm_analysis,
            "_meta": {
                "generated_by": "PharmaIntel LLM Pipeline",
                "quality_priority_mode": True,
                "token_usage_optimized": False,
            },
        }

        output_path = self.result_persister.save(drug_name, final_result)

        final_result["output_path"] = str(output_path)

        logger.info(f"[LLM-Pipeline] ✓ 深度分析完成: {drug_name}")
        return final_result

    def _perform_analysis(
        self, drug_name: str, data: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Any]:
        logger.info("[LLM-Pipeline] 开始LLM深度分析...")

        cross_source_analysis = self.cross_source_analyzer.analyze(data)

        key_findings = self.key_findings_extractor.extract(drug_name, data)

        consistency_validation = self.quality_assessor.validate_consistency(data)

        quality_assessment = self.quality_assessor.assess(data)

        recommendations = self.recommendation_generator.generate(
            cross_source_analysis, consistency_validation, quality_assessment
        )

        return {
            "cross_source_analysis": cross_source_analysis,
            "key_findings": key_findings,
            "consistency_validation": consistency_validation,
            "quality_assessment": quality_assessment,
            "recommendations": recommendations,
            "analysis_metadata": {
                "methodology": "multi-source-cross-validation",
                "quality_mode": "high_precision",
                "timestamp": datetime.now().isoformat(),
            },
        }
