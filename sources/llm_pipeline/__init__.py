from .pipeline import LLMPipeline
from .config import PipelineConfig
from .data_collector import DataCollector
from .data_normalizer import DataNormalizer
from .cross_source_analyzer import CrossSourceAnalyzer
from .key_findings_extractor import KeyFindingsExtractor
from .quality_assessor import QualityAssessor
from .recommendation_generator import RecommendationGenerator
from .result_persister import ResultPersister

_llm_pipeline = None


def get_llm_pipeline(config: PipelineConfig = None) -> LLMPipeline:
    global _llm_pipeline
    if _llm_pipeline is None:
        _llm_pipeline = LLMPipeline(config)
    return _llm_pipeline


__all__ = [
    "LLMPipeline",
    "PipelineConfig",
    "get_llm_pipeline",
    "DataCollector",
    "DataNormalizer",
    "CrossSourceAnalyzer",
    "KeyFindingsExtractor",
    "QualityAssessor",
    "RecommendationGenerator",
    "ResultPersister",
]
