"""
九阶段质量控制流水线
用于验证和提升 PharmaIntel 报告数据质量
"""

from .pipeline import (
    QualityPipeline,
    CheckResult,
    BaseChecker,
    PipelineConfig,
    DrugResult,
    ConnectionChecker,
    SchemaValidator,
    DataCleaner,
    DataTransformer,
    LLMOutputValidator,
    CrossSourceValidator,
    OutputFormatter,
    LoopDetectionChecker,
    CircuitBreakerChecker,
)

from .loop_detector import LoopDetector
from .circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    CircuitOpenError,
)
from .diagnostic_reporter import DiagnosticReporter

from .hallucination_detector import (
    HallucinationDetector,
    HallucinationType,
    StatementExtractor,
    FactChecker,
    ValueRangeValidator,
    ConfidenceAnnotator,
    Statement,
    FactCheckResult,
    HallucinationDetection,
    SectionConfidence,
    HallucinationReport,
    KNOWN_FACTS_BASELINE,
    VALUE_RANGES,
    run_hallucination_detection,
    check_report_for_hallucinations,
)

__all__ = [
    # 流水线核心（九阶段）
    "QualityPipeline",
    "CheckResult",
    "BaseChecker",
    "PipelineConfig",
    "DrugResult",
    "ConnectionChecker",
    "SchemaValidator",
    "DataCleaner",
    "DataTransformer",
    "LLMOutputValidator",
    "CrossSourceValidator",
    "OutputFormatter",
    # 质量控制增强模块（Stage 8-9）
    "LoopDetectionChecker",
    "CircuitBreakerChecker",
    "LoopDetector",
    "CircuitBreaker",
    "CircuitState",
    "CircuitOpenError",
    "DiagnosticReporter",
    # 幻觉检测模块
    "HallucinationDetector",
    "HallucinationType",
    "StatementExtractor",
    "FactChecker",
    "ValueRangeValidator",
    "ConfidenceAnnotator",
    "Statement",
    "FactCheckResult",
    "HallucinationDetection",
    "SectionConfidence",
    "HallucinationReport",
    "KNOWN_FACTS_BASELINE",
    "VALUE_RANGES",
    "run_hallucination_detection",
    "check_report_for_hallucinations",
]
