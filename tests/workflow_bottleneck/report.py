"""
卡点报告生成器

根据工作流计时结果和卡点检测结果，生成 JSON 格式的卡点报告。
"""

import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict

from .timer import WorkflowTimer, WorkflowTimingResult, WorkflowPhase
from .detector import (
    BottleneckDetector, 
    BottleneckType, 
    BottleneckInfo,
    BottleneckConfig
)


@dataclass
class SourceReport:
    """单个数据源的报告数据"""
    source_name: str
    total_time_ms: float
    phases: Dict[str, float]
    bottlenecks: List[Dict[str, Any]]
    status: str
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "source_name": self.source_name,
            "total_time_ms": round(self.total_time_ms, 2),
            "phases": {k: round(v, 2) for k, v in self.phases.items()},
            "bottlenecks": self.bottlenecks,
            "status": self.status
        }


@dataclass
class BottleneckReport:
    """完整的卡点检测报告"""
    drug: str
    timestamp: str
    sources: Dict[str, SourceReport]
    summary: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "drug": self.drug,
            "timestamp": self.timestamp,
            "sources": {k: v.to_dict() for k, v in self.sources.items()},
            "summary": self.summary
        }
    
    def to_json(self, indent: int = 2, ensure_ascii: bool = False) -> str:
        """
        转换为 JSON 字符串
        
        Args:
            indent: 缩进空格数
            ensure_ascii: 是否转义非ASCII字符
        
        Returns:
            JSON 格式字符串
        """
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=ensure_ascii)
    
    def save_to_file(self, filepath: str):
        """
        保存报告到文件
        
        Args:
            filepath: 输出文件路径
        """
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(self.to_json())


class BottleneckReportGenerator:
    """
    卡点报告生成器
    
    将工作流计时结果和卡点检测结果整合为结构化的 JSON 报告。
    
    使用示例：
        generator = BottleneckReportGenerator()
        
        # 添加计时器和检测器
        generator.add_workflow_data(timer.result, detector)
        
        # 生成报告
        report = generator.generate_report("达格列净片")
        
        # 输出 JSON
        print(report.to_json())
        
        # 或保存到文件
        report.save_to_file("bottleneck_report.json")
    """
    
    def __init__(self, drug_name: str = ""):
        """
        初始化报告生成器
        
        Args:
            drug_name: 药品名称
        """
        self.drug_name = drug_name
        self.timing_results: List[WorkflowTimingResult] = []
        self.detectors: List[BottleneckDetector] = []
    
    def set_drug_name(self, drug_name: str):
        """
        设置药品名称
        
        Args:
            drug_name: 药品名称
        """
        self.drug_name = drug_name
    
    def add_timing_result(self, timing_result: WorkflowTimingResult):
        """
        添加工作流计时结果
        
        Args:
            timing_result: WorkflowTimingResult 实例
        """
        self.timing_results.append(timing_result)
    
    def add_detector(self, detector: BottleneckDetector):
        """
        添加卡点检测器及其结果
        
        Args:
            detector: 已经执行过 detect_bottlenecks() 的 BottleneckDetector 实例
        """
        self.detectors.append(detector)
    
    def add_workflow_data(
        self, 
        timing_result: WorkflowTimingResult, 
        detector: Optional[BottleneckDetector] = None
    ):
        """
        添加完整的工作流数据（计时结果 + 可选的检测器）
        
        Args:
            timing_result: 工作流计时结果
            detector: 可选的卡点检测器
        """
        self.add_timing_result(timing_result)
        if detector:
            self.add_detector(detector)
    
    def generate_report(
        self, 
        drug_name: Optional[str] = None,
        include_summary: bool = True
    ) -> BottleneckReport:
        """
        生成完整的卡点检测报告
        
        Args:
            drug_name: 可选的药品名称（覆盖初始化时的设置）
            include_summary: 是否包含摘要统计
        
        Returns:
            BottleneckReport 实例
        """
        if drug_name:
            self.drug_name = drug_name
        
        sources = {}
        
        for i, timing_result in enumerate(self.timing_results):
            source_key = timing_result.source_name
            
            phases = {}
            for phase_name, phase_timing in timing_result.phases.items():
                phases[phase_name] = phase_timing.duration_ms
            
            bottlenecks = []
            if i < len(self.detectors):
                detector = self.detectors[i]
                source_bottlenecks = detector.detected_bottlenecks.get(source_key, [])
                bottlenecks = [b.to_dict() for b in source_bottlenecks]
            
            source_report = SourceReport(
                source_name=source_key,
                total_time_ms=timing_result.total_time_ms,
                phases=phases,
                bottlenecks=bottlenecks,
                status=timing_result.status
            )
            
            sources[source_key] = source_report
        
        summary = None
        if include_summary and self.detectors:
            summary = self._generate_summary()
        
        report = BottleneckReport(
            drug=self.drug_name or "unknown",
            timestamp=datetime.now().isoformat(),
            sources=sources,
            summary=summary or {}
        )
        
        return report
    
    def _generate_summary(self) -> Dict[str, Any]:
        """生成摘要统计信息"""
        all_summaries = [d.get_summary() for d in self.detectors if d]
        
        if not all_summaries:
            return {}
        
        total_sources = sum(s.get("total_sources_analyzed", 0) for s in all_summaries)
        total_bottlenecks = sum(s.get("total_bottlenecks_detected", 0) for s in all_summaries)
        
        combined_severity = {}
        for s in all_summaries:
            for severity, count in s.get("bottleneck_by_severity", {}).items():
                combined_severity[severity] = combined_severity.get(severity, 0) + count
        
        combined_phase = {}
        for s in all_summaries:
            for phase, count in s.get("bottleneck_by_phase", {}).items():
                combined_phase[phase] = combined_phase.get(phase, 0) + count
        
        health_scores = [s.get("health_score", 100) for s in all_summaries]
        avg_health_score = sum(health_scores) / len(health_scores) if health_scores else 100.0
        
        return {
            "total_sources_analyzed": total_sources,
            "total_bottlenecks_detected": total_bottlenecks,
            "bottleneck_by_severity": combined_severity,
            "bottleneck_by_phase": combined_phase,
            "average_health_score": round(avg_health_score, 1),
            "overall_status": "healthy" if avg_health_score >= 80 else ("warning" if avg_health_score >= 60 else "critical")
        }
    
    @staticmethod
    def create_example_report() -> 'BottleneckReport':
        """
        创建示例报告（用于测试和文档）
        
        Returns:
            示例 BottleneckReport 实例
        """
        sources = {
            "fda_openfda": SourceReport(
                source_name="fda_openfda",
                total_time_ms=2340.0,
                phases={"collect": 1200.0, "parse": 800.0, "transform": 280.0, "store": 60.0},
                bottlenecks=[],
                status="success"
            ),
            "ema_epar": SourceReport(
                source_name="ema_epar",
                total_time_ms=5670.0,
                phases={"collect": 3000.0, "parse": 2200.0, "transform": 400.0, "store": 70.0},
                bottlenecks=[{
                    "phase": "collect",
                    "type": "NETWORK_LATENCY",
                    "detail": "API响应3s",
                    "severity": "medium",
                    "actual_time_ms": 3000.0,
                    "threshold_ms": 30000.0
                }],
                status="success"
            ),
            "cde_reflisted": SourceReport(
                source_name="cde_reflisted",
                total_time_ms=45230.0,
                phases={"collect": 35000.0, "parse": 9000.0, "transform": 1000.0, "store": 230.0},
                bottlenecks=[
                    {
                        "phase": "collect",
                        "type": "NETWORK_TIMEOUT",
                        "detail": "采集耗时 35.0s，超过阈值 30.0s",
                        "severity": "high",
                        "actual_time_ms": 35000.0,
                        "threshold_ms": 30000.0
                    },
                    {
                        "phase": "parse",
                        "type": "PARSE_FAILURE",
                        "detail": "解析耗时 9.0s，超过阈值 15.0s",
                        "severity": "low",
                        "actual_time_ms": 9000.0,
                        "threshold_ms": 15000.0
                    }
                ],
                status="success"
            )
        }
        
        summary = {
            "total_sources_analyzed": 3,
            "total_bottlenecks_detected": 3,
            "bottleneck_by_severity": {"high": 1, "medium": 1, "low": 1},
            "bottleneck_by_phase": {"collect": 2, "parse": 1},
            "average_health_score": 78.5,
            "overall_status": "warning"
        }
        
        return BottleneckReport(
            drug="达格列净片",
            timestamp="2026-04-02T10:00:00",
            sources=sources,
            summary=summary
        )


def create_report_generator(drug_name: str = "") -> BottleneckReportGenerator:
    """
    工厂函数：创建报告生成器
    
    Args:
        drug_name: 药品名称
    
    Returns:
        BottleneckReportGenerator 实例
    """
    return BottleneckReportGenerator(drug_name)


def generate_sample_report() -> str:
    """
    生成示例报告的 JSON 字符串（用于演示）
    
    Returns:
        JSON 格式的示例报告字符串
    """
    report = BottleneckReportGenerator.create_example_report()
    return report.to_json()
