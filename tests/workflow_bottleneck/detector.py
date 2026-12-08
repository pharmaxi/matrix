"""
卡点检测器

定义卡点类型、阈值配置和检测逻辑。
"""

from enum import Enum
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from .timer import WorkflowTimer, WorkflowTimingResult, WorkflowPhase


class BottleneckType(Enum):
    """卡点类型枚举"""
    NETWORK_TIMEOUT = "NETWORK_TIMEOUT"
    PARSE_FAILURE = "PARSE_FAILURE"
    MAPPING_MISSING = "MAPPING_MISSING"
    API_RATE_LIMIT = "API_RATE_LIMIT"
    PDF_DOWNLOAD_FAIL = "PDF_DOWNLOAD_FAIL"
    NETWORK_LATENCY = "NETWORK_LATENCY"
    TRANSFORM_ERROR = "TRANSFORM_ERROR"
    STORE_ERROR = "STORE_ERROR"


@dataclass
class BottleneckConfig:
    """卡点检测配置"""
    thresholds: Dict[str, float] = field(default_factory=lambda: {
        WorkflowPhase.COLLECT.value: 30000.0,
        WorkflowPhase.PARSE.value: 15000.0,
        WorkflowPhase.TRANSFORM.value: 5000.0,
        WorkflowPhase.STORE.value: 3000.0,
    })
    
    def get_threshold(self, phase: str) -> float:
        """获取指定阶段的阈值（毫秒）"""
        return self.thresholds.get(phase, float('inf'))


@dataclass
class BottleneckInfo:
    """单个卡点信息"""
    phase: str
    type: BottleneckType
    detail: str
    severity: str  # "low", "medium", "high", "critical"
    actual_time_ms: float
    threshold_ms: float
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "phase": self.phase,
            "type": self.type.value,
            "detail": self.detail,
            "severity": self.severity,
            "actual_time_ms": round(self.actual_time_ms, 2),
            "threshold_ms": self.threshold_ms
        }


class BottleneckDetector:
    """
    卡点检测器
    
    根据工作流计时结果和预定义的阈值，自动检测各阶段是否存在性能瓶颈。
    
    使用示例：
        detector = BottleneckDetector()
        
        # 添加计时结果
        detector.add_timing_result(timer.result)
        
        # 检测卡点
        bottlenecks = detector.detect_bottlenecks()
        
        # 获取完整报告
        report = detector.generate_report()
    
    阈值配置（默认值）：
        - 采集阶段（collect）：≤ 30s (30000ms)
        - 解析阶段（parse）：≤ 15s (15000ms)
        - 转换阶段（transform）：≤ 5s (5000ms)
        - 存储阶段（store）：≤ 3s (3000ms)
    """
    
    DEFAULT_THRESHOLDS = {
        WorkflowPhase.COLLECT.value: 30000.0,
        WorkflowPhase.PARSE.value: 15000.0,
        WorkflowPhase.TRANSFORM.value: 5000.0,
        WorkflowPhase.STORE.value: 3000.0,
    }
    
    SEVERITY_LEVELS = {
        "low": 1.5,
        "medium": 2.0,
        "high": 3.0,
        "critical": 5.0,
    }
    
    def __init__(self, config: Optional[BottleneckConfig] = None):
        """
        初始化卡点检测器
        
        Args:
            config: 可选的配置对象，如果为None则使用默认配置
        """
        self.config = config or BottleneckConfig(thresholds=self.DEFAULT_THRESHOLDS.copy())
        self.timing_results: Dict[str, WorkflowTimingResult] = {}
        self.detected_bottlenecks: Dict[str, List[BottleneckInfo]] = {}
    
    def add_timing_result(self, result: WorkflowTimingResult):
        """
        添加工作流计时结果
        
        Args:
            result: WorkflowTimingResult 实例
        """
        key = f"{result.source_name}"
        self.timing_results[key] = result
    
    def detect_bottlenecks(self) -> Dict[str, List[BottleneckInfo]]:
        """
        检测所有已添加的计时结果中的卡点
        
        Returns:
            字典：{source_name: [BottleneckInfo, ...]}
        """
        self.detected_bottlenecks.clear()
        
        for source_key, timing_result in self.timing_results.items():
            bottlenecks = []
            
            for phase_name, phase_timing in timing_result.phases.items():
                threshold = self.config.get_threshold(phase_name)
                
                if not phase_timing.success:
                    bottlenecks.append(
                        self._create_error_bottleneck(
                            phase_name=phase_name,
                            phase_timing=phase_timing,
                            threshold=threshold
                        )
                    )
                elif phase_timing.duration_ms > threshold:
                    bottlenecks.append(
                        self._create_performance_bottleneck(
                            phase_name=phase_name,
                            phase_timing=phase_timing,
                            threshold=threshold
                        )
                    )
            
            self.detected_bottlenecks[source_key] = bottlenecks
        
        return self.detected_bottlenecks
    
    def _create_performance_bottleneck(
        self, 
        phase_name: str, 
        phase_timing: Any,
        threshold: float
    ) -> BottleneckInfo:
        """创建性能相关的卡点信息"""
        ratio = phase_timing.duration_ms / threshold if threshold > 0 else float('inf')
        severity = self._calculate_severity(ratio)
        
        bottleneck_type = self._determine_bottleneck_type(phase_name, is_error=False)
        
        detail_templates = {
            WorkflowPhase.COLLECT.value: f"采集耗时 {phase_timing.duration_ms/1000:.1f}s，超过阈值 {threshold/1000:.1f}s",
            WorkflowPhase.PARSE.value: f"解析耗时 {phase_timing.duration_ms/1000:.1f}s，超过阈值 {threshold/1000:.1f}s",
            WorkflowPhase.TRANSFORM.value: f"转换耗时 {phase_timing.duration_ms/1000:.2f}s，超过阈值 {threshold/1000:.2f}s",
            WorkflowPhase.STORE.value: f"存储耗时 {phase_timing.duration_ms/1000:.2f}s，超过阈值 {threshold/1000:.2f}s",
        }
        
        detail = detail_templates.get(
            phase_name, 
            f"阶段 '{phase_name}' 耗时 {phase_timing.duration_ms:.2f}ms，超过阈值 {threshold:.2f}ms"
        )
        
        return BottleneckInfo(
            phase=phase_name,
            type=bottleneck_type,
            detail=detail,
            severity=severity,
            actual_time_ms=phase_timing.duration_ms,
            threshold_ms=threshold
        )
    
    def _create_error_bottleneck(
        self, 
        phase_name: str, 
        phase_timing: Any,
        threshold: float
    ) -> BottleneckInfo:
        """创建错误相关的卡点信息"""
        bottleneck_type = self._determine_bottleneck_type(phase_name, is_error=True)
        
        error_msg = phase_timing.error or "未知错误"
        detail = f"{phase_name} 阶段失败: {error_msg}"
        
        severity = "critical"
        
        return BottleneckInfo(
            phase=phase_name,
            type=bottleneck_type,
            detail=detail,
            severity=severity,
            actual_time_ms=phase_timing.duration_ms,
            threshold_ms=threshold
        )
    
    def _calculate_severity(self, ratio: float) -> str:
        """根据超时倍数计算严重程度"""
        if ratio >= self.SEVERITY_LEVELS["critical"]:
            return "critical"
        elif ratio >= self.SEVERITY_LEVELS["high"]:
            return "high"
        elif ratio >= self.SEVERITY_LEVELS["medium"]:
            return "medium"
        else:
            return "low"
    
    def _determine_bottleneck_type(self, phase_name: str, is_error: bool) -> BottleneckType:
        """根据阶段和是否错误确定卡点类型"""
        if is_error:
            type_mapping = {
                WorkflowPhase.COLLECT.value: BottleneckType.NETWORK_TIMEOUT,
                WorkflowPhase.PARSE.value: BottleneckType.PARSE_FAILURE,
                WorkflowPhase.TRANSFORM.value: BottleneckType.MAPPING_MISSING,
                WorkflowPhase.STORE.value: BottleneckType.STORE_ERROR,
            }
            return type_mapping.get(phase_name, BottleneckType.PARSE_FAILURE)
        else:
            type_mapping = {
                WorkflowPhase.COLLECT.value: BottleneckType.NETWORK_LATENCY,
                WorkflowPhase.PARSE.value: BottleneckType.PARSE_FAILURE,
                WorkflowPhase.TRANSFORM.value: BottleneckType.TRANSFORM_ERROR,
                WorkflowPhase.STORE.value: BottleneckType.STORE_ERROR,
            }
            return type_mapping.get(phase_name, BottleneckType.NETWORK_LATENCY)
    
    def get_summary(self) -> Dict[str, Any]:
        """
        获取卡点检测摘要统计
        
        Returns:
            包含统计信息的字典
        """
        total_sources = len(self.timing_results)
        sources_with_bottlenecks = sum(
            1 for bottlenecks in self.detected_bottlenecks.values() 
            if len(bottlenecks) > 0
        )
        total_bottlenecks = sum(len(b) for b in self.detected_bottlenecks.values())
        
        bottleneck_by_severity = {}
        for bottlenecks in self.detected_bottlenecks.values():
            for b in bottlenecks:
                severity = b.severity
                bottleneck_by_severity[severity] = bottleneck_by_severity.get(severity, 0) + 1
        
        bottleneck_by_phase = {}
        for bottlenecks in self.detected_bottlenecks.values():
            for b in bottlenecks:
                phase = b.phase
                bottleneck_by_phase[phase] = bottleneck_by_phase.get(phase, 0) + 1
        
        return {
            "total_sources_analyzed": total_sources,
            "sources_with_bottlenecks": sources_with_bottlenecks,
            "total_bottlenecks_detected": total_bottlenecks,
            "bottleneck_by_severity": bottleneck_by_severity,
            "bottleneck_by_phase": bottleneck_by_phase,
            "health_score": self._calculate_health_score()
        }
    
    def _calculate_health_score(self) -> float:
        """计算整体健康评分（0-100）"""
        if not self.timing_results:
            return 100.0
        
        total_phases_possible = len(self.timing_results) * len(WorkflowPhase)
        total_bottlenecks = sum(len(b) for b in self.detected_bottlenecks.values())
        
        if total_phases_possible == 0:
            return 100.0
        
        base_score = 100.0
        penalty_per_bottleneck = {
            "critical": 20,
            "high": 10,
            "medium": 5,
            "low": 2,
        }
        
        total_penalty = 0
        for bottlenecks in self.detected_bottlenecks.values():
            for b in bottlenecks:
                total_penalty += penalty_per_bottleneck.get(b.severity, 5)
        
        score = max(0, base_score - total_penalty)
        
        normalized_score = score * (total_phases_possible - total_bottlenecks) / total_phases_possible
        
        return round(normalized_score, 1)


def create_bottleneck_detector() -> BottleneckDetector:
    """
    工厂函数：创建使用默认配置的卡点检测器
    
    Returns:
        BottleneckDetector 实例
    """
    return BottleneckDetector()
