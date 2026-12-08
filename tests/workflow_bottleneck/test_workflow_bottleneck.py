"""
工作流计时与卡点检测框架 - 测试用例

测试 WorkflowTimer、BottleneckDetector 和 BottleneckReportGenerator 的核心功能。
"""

import time
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from tests.workflow_bottleneck import (
    WorkflowTimer,
    WorkflowPhase,
    BottleneckDetector,
    BottleneckType,
    BottleneckReportGenerator,
    create_workflow_timer,
    create_bottleneck_detector,
    create_report_generator,
)
from tests.workflow_bottleneck.timer import WorkflowTimingResult, PhaseTiming


class TestWorkflowPhase:
    """测试 WorkflowPhase 枚举"""
    
    def test_phase_values(self):
        """测试阶段枚举值"""
        assert WorkflowPhase.COLLECT.value == "collect"
        assert WorkflowPhase.PARSE.value == "parse"
        assert WorkflowPhase.TRANSFORM.value == "transform"
        assert WorkflowPhase.STORE.value == "store"
    
    def test_phase_count(self):
        """测试阶段数量"""
        assert len(WorkflowPhase) == 4


class TestWorkflowTimer:
    """测试 WorkflowTimer 类"""
    
    def test_context_manager_basic(self):
        """测试上下文管理器基本用法"""
        with WorkflowTimer("fda_openfda", "dapagliflozin") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.01)
            timer.end_phase(WorkflowPhase.COLLECT)
            
            timer.start_phase(WorkflowPhase.PARSE)
            time.sleep(0.01)
            timer.end_phase(WorkflowPhase.PARSE)
        
        result = timer.result
        assert result.source_name == "fda_openfda"
        assert result.drug_name == "dapagliflozin"
        assert result.status == "success"
        assert WorkflowPhase.COLLECT.value in result.phases
        assert WorkflowPhase.PARSE.value in result.phases
        assert result.get_phase_duration(WorkflowPhase.COLLECT) > 0
        assert result.get_phase_duration(WorkflowPhase.PARSE) > 0
        assert result.total_time_ms > 0
    
    def test_time_phase_context_manager(self):
        """测试 time_phase 上下文管理器"""
        with WorkflowTimer("ema_epar", "dapagliflozin") as timer:
            with timer.time_phase(WorkflowPhase.TRANSFORM):
                time.sleep(0.01)
            
            with timer.time_phase(WorkflowPhase.STORE):
                time.sleep(0.005)
        
        result = timer.result
        assert result.get_phase_duration(WorkflowPhase.TRANSFORM) > 0
        assert result.get_phase_duration(WorkflowPhase.STORE) > 0
        assert result.phases[WorkflowPhase.TRANSFORM.value].success is True
        assert result.phases[WorkflowPhase.STORE.value].success is True
    
    def test_error_handling(self):
        """测试错误处理"""
        try:
            with WorkflowTimer("test_source", "test_drug") as timer:
                timer.start_phase(WorkflowPhase.COLLECT)
                raise ValueError("Test error")
        except ValueError:
            pass
        
        result = timer.result
        assert result.status == "error"
        assert "Test error" in result.error
    
    def test_result_to_dict(self):
        """测试结果转换为字典"""
        with WorkflowTimer("source1", "drug1") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.005)
            timer.end_phase(WorkflowPhase.COLLECT)
        
        result_dict = timer.result.to_dict()
        assert isinstance(result_dict, dict)
        assert "source_name" in result_dict
        assert "phases" in result_dict
        assert "total_time_ms" in result_dict
        assert "status" in result_dict
    
    def test_factory_function(self):
        """测试工厂函数"""
        timer = create_workflow_timer("factory_test", "factory_drug")
        assert timer.source_name == "factory_test"
        assert timer.drug_name == "factory_drug"


class TestBottleneckType:
    """测试 BottleneckType 枚举"""
    
    def test_type_values(self):
        """测试卡点类型值"""
        assert BottleneckType.NETWORK_TIMEOUT.value == "NETWORK_TIMEOUT"
        assert BottleneckType.PARSE_FAILURE.value == "PARSE_FAILURE"
        assert BottleneckType.MAPPING_MISSING.value == "MAPPING_MISSING"
        assert BottleneckType.API_RATE_LIMIT.value == "API_RATE_LIMIT"
        assert BottleneckType.PDF_DOWNLOAD_FAIL.value == "PDF_DOWNLOAD_FAIL"
        assert BottleneckType.NETWORK_LATENCY.value == "NETWORK_LATENCY"
        assert BottleneckType.TRANSFORM_ERROR.value == "TRANSFORM_ERROR"
        assert BottleneckType.STORE_ERROR.value == "STORE_ERROR"
    
    def test_type_count(self):
        """测试类型数量"""
        assert len(BottleneckType) == 8


class TestBottleneckDetector:
    """测试 BottleneckDetector 类"""
    
    def test_detect_performance_bottleneck(self):
        """检测性能卡点"""
        detector = BottleneckDetector()
        
        with WorkflowTimer("slow_source", "test_drug") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.02)  # 20ms (远小于阈值30s，但用于演示)
            timer.end_phase(WorkflowPhase.COLLECT)
        
        detector.add_timing_result(timer.result)
        bottlenecks = detector.detect_bottlenecks()
        
        assert "slow_source" in bottlenecks
        
    def test_custom_thresholds(self):
        """测试自定义阈值"""
        from tests.workflow_bottleneck.detector import BottleneckConfig
        
        custom_config = BottleneckConfig(thresholds={
            WorkflowPhase.COLLECT.value: 10.0,  # 10ms 阈值
            WorkflowPhase.PARSE.value: 10.0,
            WorkflowPhase.TRANSFORM.value: 5.0,
            WorkflowPhase.STORE.value: 2.0,
        })
        
        detector = BottleneckDetector(config=custom_config)
        
        with WorkflowTimer("fast_source", "test_drug") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.015)  # 15ms > 10ms 阈值
            timer.end_phase(WorkflowPhase.COLLECT)
        
        detector.add_timing_result(timer.result)
        bottlenecks = detector.detect_bottlenecks()
        
        source_bottlenecks = bottlenecks.get("fast_source", [])
        assert len(source_bottlenecks) > 0
        assert source_bottlenecks[0].phase == "collect"
    
    def test_error_bottleneck_detection(self):
        """测试错误卡点检测"""
        detector = BottleneckDetector()
        
        timing_result = WorkflowTimingResult(
            source_name="error_source",
            drug_name="error_drug",
            status="error"
        )
        
        from tests.workflow_bottleneck.timer import PhaseTiming
        error_timing = PhaseTiming(
            phase=WorkflowPhase.PARSE,
            start_time=time.time() - 1,
            end_time=time.time(),
            duration_ms=1000.0,
            success=False,
            error="JSON 解析失败"
        )
        timing_result.phases[WorkflowPhase.PARSE.value] = error_timing
        
        detector.add_timing_result(timing_result)
        bottlenecks = detector.detect_bottlenecks()
        
        source_bottlenecks = bottlenecks.get("error_source", [])
        assert len(source_bottlenecks) > 0
        assert source_bottlenecks[0].type == BottleneckType.PARSE_FAILURE
        assert source_bottlenecks[0].severity == "critical"
    
    def test_get_summary(self):
        """测试摘要统计"""
        detector = BottleneckDetector()
        
        for i in range(3):
            with WorkflowTimer(f"source_{i}", f"drug_{i}") as timer:
                for phase in list(WorkflowPhase):
                    timer.start_phase(phase)
                    if i == 1 and phase == WorkflowPhase.COLLECT:
                        time.sleep(0.001)
                    timer.end_phase(phase)
            detector.add_timing_result(timer.result)
        
        detector.detect_bottlenecks()
        summary = detector.get_summary()
        
        assert "total_sources_analyzed" in summary
        assert summary["total_sources_analyzed"] == 3
        assert "health_score" in summary
        assert 0 <= summary["health_score"] <= 100
    
    def test_factory_function(self):
        """测试工厂函数"""
        detector = create_bottleneck_detector()
        assert isinstance(detector, BottleneckDetector)
        assert detector.config.thresholds[WorkflowPhase.COLLECT.value] == 30000.0


class TestBottleneckReportGenerator:
    """测试 BottleneckReportGenerator 类"""
    
    def test_generate_complete_report(self):
        """生成完整报告"""
        generator = BottleneckReportGenerator(drug_name="达格列净片")
        
        detectors = []
        for source_name in ["fda_openfda", "ema_epar", "cde_reflisted"]:
            with WorkflowTimer(source_name, "dapagliflozin") as timer:
                timer.start_phase(WorkflowPhase.COLLECT)
                time.sleep(0.01)
                timer.end_phase(WorkflowPhase.COLLECT)
                
                timer.start_phase(WorkflowPhase.PARSE)
                time.sleep(0.01)
                timer.end_phase(WorkflowPhase.PARSE)
                
                timer.start_phase(WorkflowPhase.TRANSFORM)
                time.sleep(0.005)
                timer.end_phase(WorkflowPhase.TRANSFORM)
                
                timer.start_phase(WorkflowPhase.STORE)
                time.sleep(0.002)
                timer.end_phase(WorkflowPhase.STORE)
            
            generator.add_timing_result(timer.result)
            
            detector = BottleneckDetector()
            detector.add_timing_result(timer.result)
            detector.detect_bottlenecks()
            generator.add_detector(detector)
        
        report = generator.generate_report()
        
        assert report.drug == "达格列净片"
        assert "timestamp" in report.__dict__
        assert len(report.sources) == 3
        assert "fda_openfda" in report.sources
        assert "summary" in report.__dict__ or report.summary is not None
    
    def test_report_to_json(self):
        """测试报告转换为 JSON"""
        generator = BottleneckReportGenerator(drug_name="test_drug")
        
        with WorkflowTimer("test_source", "test_drug") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.01)
            timer.end_phase(WorkflowPhase.COLLECT)
        
        generator.add_timing_result(timer.result)
        
        detector = BottleneckDetector()
        detector.add_timing_result(timer.result)
        detector.detect_bottlenecks()
        generator.add_detector(detector)
        
        report = generator.generate_report()
        json_str = report.to_json()
        
        import json
        parsed = json.loads(json_str)
        assert "drug" in parsed
        assert "sources" in parsed
        assert "timestamp" in parsed
        assert parsed["drug"] == "test_drug"
    
    def test_example_report_format(self):
        """测试示例报告格式是否符合 spec.md R1.1 要求"""
        report = BottleneckReportGenerator.create_example_report()
        report_dict = report.to_dict()
        
        assert "drug" in report_dict
        assert "timestamp" in report_dict
        assert "sources" in report_dict
        
        sources = report_dict["sources"]
        assert "fda_openfda" in sources
        assert "ema_epar" in sources
        
        fda_data = sources["fda_openfda"]
        assert "total_time_ms" in fda_data
        assert "phases" in fda_data
        assert "bottlenecks" in fda_data
        assert "status" in fda_data
        
        phases = fda_data["phases"]
        assert "collect" in phases
        assert "parse" in phases
        assert "transform" in phases
        assert "store" in phases
        
        ema_data = sources["ema_epar"]
        assert len(ema_data["bottlenecks"]) > 0
        bottleneck = ema_data["bottlenecks"][0]
        assert "phase" in bottleneck
        assert "type" in bottleneck
        assert "detail" in bottleneck
    
    def test_save_to_file(self, tmp_path):
        """测试保存报告到文件"""
        generator = BottleneckReportGenerator(drug_name="save_test")
        
        with WorkflowTimer("source1", "drug1") as timer:
            timer.start_phase(WorkflowPhase.COLLECT)
            time.sleep(0.005)
            timer.end_phase(WorkflowPhase.COLLECT)
        
        generator.add_timing_result(timer.result)
        report = generator.generate_report()
        
        filepath = tmp_path / "report.json"
        report.save_to_file(str(filepath))
        
        assert filepath.exists()
        
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            import json
            data = json.loads(content)
            assert data["drug"] == "save_test"
    
    def test_factory_function(self):
        """测试工厂函数"""
        generator = create_report_generator("factory_drug")
        assert generator.drug_name == "factory_drug"
    
    def test_generate_sample_report(self):
        """测试生成示例报告函数"""
        from tests.workflow_bottleneck.report import generate_sample_report
        json_str = generate_sample_report()
        
        import json
        data = json.loads(json_str)
        assert "drug" in data
        assert "sources" in data


class TestIntegration:
    """集成测试：完整的工作流"""
    
    def test_full_workflow_with_bottlenecks(self):
        """完整工作流测试：包含正常和异常情况"""
        all_timers = []
        all_detectors = []
        
        source_configs = [
            ("fda_openfda", True, False),
            ("ema_epar", True, True),  
            ("cde_reflisted", False, False),
        ]
        
        for source_name, should_succeed, should_be_slow in source_configs:
            with WorkflowTimer(source_name, "integration_drug") as timer:
                try:
                    timer.start_phase(WorkflowPhase.COLLECT)
                    sleep_time = 0.03 if should_be_slow else 0.01
                    time.sleep(sleep_time)
                    
                    if not should_succeed:
                        raise ConnectionError("网络连接失败")
                    
                    timer.end_phase(WorkflowPhase.COLLECT, success=True)
                    
                    timer.start_phase(WorkflowPhase.PARSE)
                    time.sleep(0.01)
                    timer.end_phase(WorkflowPhase.PARSE, success=True)
                    
                    timer.start_phase(WorkflowPhase.TRANSFORM)
                    time.sleep(0.005)
                    timer.end_phase(WorkflowPhase.TRANSFORM, success=True)
                    
                    timer.start_phase(WorkflowPhase.STORE)
                    time.sleep(0.002)
                    timer.end_phase(WorkflowPhase.STORE, success=True)
                    
                except Exception as e:
                    if WorkflowPhase.COLLECT.value in timer.result.phases:
                        timer.end_phase(WorkflowPhase.COLLECT, success=False, error=str(e))
                    timer.result.status = "error"
                    timer.result.error = str(e)
            
            all_timers.append(timer)
            
            detector = BottleneckDetector()
            detector.add_timing_result(timer.result)
            detector.detect_bottlenecks()
            all_detectors.append(detector)
        
        generator = BottleneckReportGenerator(drug_name="集成测试药品")
        for timer, detector in zip(all_timers, all_detectors):
            generator.add_workflow_data(timer.result, detector)
        
        report = generator.generate_report()
        
        assert report.drug == "集成测试药品"
        assert len(report.sources) == 3
        
        cde_source = report.sources.get("cde_reflisted")
        assert cde_source is not None
        assert cde_source.status == "error"
        
        json_output = report.to_json()
        assert len(json_output) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
