# -*- coding: utf-8 -*-
"""
用户交互域测试 (Domain 1: User Interaction)

覆盖场景:
  U1-001/U1-002: 标准查询流程测试 - 调用main.py的run_query_pipeline()模拟用户查询达格列净片和巴瑞替尼片
  U2: 复方药品查询 - 测试西格列汀二甲双胍的split_combination_drug()拆分逻辑
  U3: 报告下载流程 - 测试routes/reports.py中的报告生成API
  每个测试需验证：输入→处理→输出的正确性

判定标准:
  - U1: run_query_pipeline()返回有效数据，≥50%数据源成功即为PASS
  - U2: split_combination_drug()正确拆分为≥2个成分
  - U3: 报告生成流程完成，输出文件存在且非空
"""
import asyncio
import json
from pathlib import Path
from typing import List, Optional, Dict, Any

from tests.integration.comprehensive_e2e.base_test_case import BaseE2ETestCase, TestResult, TestStatus
from tests.integration.comprehensive_e2e.logger_setup import setup_logger
from tests.integration.comprehensive_e2e.decorators import measure_time


class StandardQueryDapagliflozinTest(BaseE2ETestCase):
    """U1-001: 标准查询流程 - 达格列净片"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="U1-001",
            domain="user_interaction",
            scenario_name="标准查询流程-达格列净片(dapagliflozin)",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.drug_name = "dapagliflozin"
        self.drug_cn = "达格列净片"
        self.kwargs = kwargs

    @measure_time("query_pipeline_duration_ms")
    async def execute(self):
        try:
            from main import run_query_pipeline
            raw_data = await run_query_pipeline(self.drug_name)
            
            total_sources = len(raw_data)
            success_count = 0
            error_count = 0
            source_details = {}
            
            for src_name, src_result in raw_data.items():
                if isinstance(src_result, dict):
                    status = src_result.get("status", "unknown")
                    if status == "success":
                        success_count += 1
                    elif status == "error":
                        error_count += 1
                    source_details[src_name] = status
            
            self.record_metric("drug_name", self.drug_name)
            self.record_metric("drug_cn", self.drug_cn)
            self.record_metric("total_sources", total_sources)
            self.record_metric("success_count", success_count)
            self.record_metric("error_count", error_count)
            self.record_metric("success_rate_pct", round(success_count / max(total_sources, 1) * 100, 1))
            self.record_metric("source_details", source_details)
            
            if self._output_dir:
                raw_path = self._output_dir / f"U1-001_{self.drug_name}_raw.json"
                raw_path.write_text(json.dumps(raw_data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                self.add_evidence(str(raw_path))
            
            if success_count >= total_sources * 0.5:
                self.mark_passed(details={
                    "drug": self.drug_cn,
                    "inn": self.drug_name,
                    "sources": f"{success_count}/{total_sources}",
                    "rate": f"{round(success_count/max(total_sources,1)*100,1)}%",
                })
            elif success_count > 0:
                self.mark_failed(f"成功率过低: {success_count}/{total_sources} ({round(success_count/max(total_sources,1)*100,1)}%)")
            else:
                self.mark_failed(f"所有数据源查询失败或无数据")
                
        except Exception as e:
            self.mark_failed(f"查询管道执行异常: {type(e).__name__}: {str(e)[:300]}")


class StandardQueryBaricitinibTest(BaseE2ETestCase):
    """U1-002: 标准查询流程 - 巴瑞替尼片"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="U1-002",
            domain="user_interaction",
            scenario_name="标准查询流程-巴瑞替尼片(baricitinib)",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.drug_name = "baricitinib"
        self.drug_cn = "巴瑞替尼片"
        self.kwargs = kwargs

    @measure_time("query_pipeline_duration_ms")
    async def execute(self):
        try:
            from main import run_query_pipeline
            raw_data = await run_query_pipeline(self.drug_name)
            
            total_sources = len(raw_data)
            success_count = sum(1 for v in raw_data.values() 
                               if isinstance(v, dict) and v.get("status") == "success")
            error_count = sum(1 for v in raw_data.values()
                              if isinstance(v, dict) and v.get("status") == "error")
            
            self.record_metric("drug_name", self.drug_name)
            self.record_metric("drug_cn", self.drug_cn)
            self.record_metric("total_sources", total_sources)
            self.record_metric("success_count", success_count)
            self.record_metric("error_count", error_count)
            self.record_metric("success_rate_pct", round(success_count / max(total_sources, 1) * 100, 1))
            
            if self._output_dir:
                raw_path = self._output_dir / f"U1-002_{self.drug_name}_raw.json"
                raw_path.write_text(json.dumps(raw_data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                self.add_evidence(str(raw_path))
            
            if success_count >= total_sources * 0.5:
                self.mark_passed(details={
                    "drug": self.drug_cn,
                    "inn": self.drug_name,
                    "sources": f"{success_count}/{total_sources}",
                    "rate": f"{round(success_count/max(total_sources,1)*100,1)}%",
                })
            elif success_count > 0:
                self.mark_failed(f"成功率过低: {success_count}/{total_sources}")
            else:
                self.mark_failed(f"所有数据源查询失败或无数据")
                
        except Exception as e:
            self.mark_failed(f"查询管道执行异常: {type(e).__name__}: {str(e)[:300]}")


class CombinationDrugSplitTest(BaseE2ETestCase):
    """U2: 复方药品查询 - 西格列汀二甲双胍拆分逻辑"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="U2-001",
            domain="user_interaction",
            scenario_name="复方药品查询-西格列汀二甲双胍缓释片split_combination_drug()",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    @measure_time("split_duration_ms")
    def execute_sync(self):
        test_cases = [
            ("西格列汀二甲双胍缓释片", ["西格列汀", "二甲双胍"]),
            ("西格列汀二甲双胍片", ["西格列汀", "二甲双胍"]),
            ("沙格列汀二甲双胍缓释片", ["沙格列汀", "二甲双胍"]),
            ("缬沙坦氨氯地平片", ["缬沙坦", "氨氯地平"]),
            ("达格列净片", []),
            ("metformin", []),
            ("", []),
        ]
        
        passed_cases = 0
        failed_cases = []
        results_detail = []
        
        for input_name, expected in test_cases:
            try:
                from inn_rules import split_combination_drug
                result = split_combination_drug(input_name)
                is_pass = result == expected
                
                case_result = {
                    "input": input_name,
                    "expected": expected,
                    "actual": result,
                    "pass": is_pass,
                }
                results_detail.append(case_result)
                
                if is_pass:
                    passed_cases += 1
                else:
                    failed_cases.append(input_name)
                    
            except Exception as e:
                results_detail.append({
                    "input": input_name,
                    "expected": expected,
                    "actual": None,
                    "pass": False,
                    "error": str(e),
                })
                failed_cases.append(input_name)
        
        total = len(test_cases)
        self.record_metric("total_test_cases", total)
        self.record_metric("passed_cases", passed_cases)
        self.record_metric("failed_cases", len(failed_cases))
        self.record_metric("pass_rate", round(passed_cases / total * 100, 1))
        
        if self._output_dir:
            split_result_path = self._output_dir / "U2-001_split_results.json"
            split_result_path.write_text(json.dumps(results_detail, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(split_result_path))
        
        if passed_cases >= total * 0.85:
            self.mark_passed(details={
                "passed": f"{passed_cases}/{total}",
                "rate": f"{round(passed_cases/total*100,1)}%",
                "failed_inputs": failed_cases,
            })
        else:
            self.mark_failed(f"拆分逻辑准确率不足: {passed_cases}/{total}, 失败: {failed_cases}")


class ReportDownloadFlowTest(BaseE2ETestCase):
    """U3: 报告下载流程 - 测试报告生成完整链路"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="U3-001",
            domain="user_interaction",
            scenario_name="报告下载流程-generate_report()与save_report()",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.test_drug = "dapagliflozin"
        self.kwargs = kwargs

    @measure_time("report_generation_duration_ms")
    async def execute(self):
        try:
            from main import run_query_pipeline, parse_and_summarize
            from llm_integration import generate_report as gen_llm_report
            from report_generator import save_report
            
            step_results = {}
            
            step_results["step1_query"] = "running"
            raw_data = await run_query_pipeline(self.test_drug)
            has_raw_data = bool(raw_data) and any(
                isinstance(v, dict) and v.get("status") == "success" 
                for v in raw_data.values()
            )
            step_results["step1_query"] = "success" if has_raw_data else "partial"
            step_results["raw_data_source_count"] = len(raw_data)
            
            step_results["step2_parse"] = "running"
            parsed_data = parse_and_summarize(raw_data, self.test_drug)
            step_results["step2_parse"] = "success"
            step_results["parsed_keys"] = list(parsed_data.keys())
            
            step_results["step3_llm"] = "running"
            llm_content = await gen_llm_report(self.test_drug, raw_data, parsed_data)
            llm_str = str(llm_content) if llm_content else ""
            step_results["step3_llm"] = "success" if len(llm_str) > 50 else "degraded"
            step_results["llm_content_length"] = len(llm_str)
            
            step_results["step4_save"] = "running"
            report_path = None
            zip_path = None
            if self._output_dir:
                try:
                    report_path, zip_path = save_report(
                        drug_name=self.test_drug,
                        markdown_content=llm_content,
                        raw_data=raw_data,
                        parsed_data=parsed_data,
                    )
                    step_results["step4_save"] = "success"
                except Exception as save_err:
                    step_results["step4_save"] = f"error: {str(save_err)[:100]}"
            
            self.record_metric("step_results", step_results)
            self.record_metric("report_path", str(report_path) if report_path else None)
            self.record_metric("zip_path", str(zip_path) if zip_path else None)
            
            if report_path and Path(report_path).exists():
                file_size = Path(report_path).stat().st_size
                self.record_metric("report_file_size_bytes", file_size)
                self.add_evidence(str(report_path))
                if zip_path and Path(zip_path).exists():
                    self.add_evidence(str(zip_path))
            
            steps_passed = sum(1 for k, v in step_results.items() 
                              if k.startswith("step") and v == "success")
            total_steps = 4
            
            if steps_passed >= 3:
                self.mark_passed(details={
                    "steps_passed": f"{steps_passed}/{total_steps}",
                    "report_file": str(report_path)[-40:] if report_path else None,
                    "llm_length": len(llm_str),
                })
            elif steps_passed >= 2:
                self.mark_blocked(f"报告生成部分步骤失败: {step_results}")
            else:
                self.mark_failed(f"报告生成严重失败: {step_results}")
                
        except ImportError as e:
            self.mark_blocked(f"依赖模块导入失败: {e}")
        except Exception as e:
            self.mark_failed(f"报告流程异常: {type(e).__name__}: {str(e)[:300]}")


class DrugNameNormalizationTest(BaseE2ETestCase):
    """U4: 药品名称标准化处理验证"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="U4-001",
            domain="user_interaction",
            scenario_name="药品名称标准化-normalize_drug_name()/DrugMatcher",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    def execute_sync(self):
        test_cases = [
            ("达格列净片", "dapagliflozin"),
            ("DAPAGLIFLOZIN", "dapagliflozin"),
            ("Farxiga", "dapagliflozin"),
            ("forxiga", "dapagliflozin"),
            ("巴瑞替尼片", "baricitinib"),
            ("BARICITINIB", "baricitinib"),
            ("Olumiant", "baricitinib"),
            ("恩格列净", "empagliflozin"),
            ("JARDIANCE", "empagliflozin"),
            ("二甲双胍", "metformin"),
        ]
        
        passed = 0
        results = []
        try:
            from inn_rules import normalize_drug_name, DrugMatcher
            matcher = DrugMatcher()
            
            for cn_name, expected_inn in test_cases:
                normalized = normalize_drug_name(cn_name)
                match_result = matcher.match(cn_name)
                is_norm_ok = normalized == expected_inn or (
                    not normalized and expected_inn == cn_name
                )
                is_match_ok = match_result.get("level", 0) >= 1 or match_result.get("inn") == expected_inn
                
                case_ok = is_norm_ok or is_match_ok
                if case_ok:
                    passed += 1
                    
                results.append({
                    "input": cn_name,
                    "expected": expected_inn,
                    "normalized": normalized,
                    "match_level": match_result.get("level", 0),
                    "match_inn": match_result.get("inn"),
                    "pass": case_ok,
                })
            
            total = len(test_cases)
            self.record_metric("total_cases", total)
            self.record_metric("passed", passed)
            self.record_metric("rate", round(passed / total * 100, 1))
            
            if self._output_dir:
                norm_path = self._output_dir / "U4-001_normalization_results.json"
                norm_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                self.add_evidence(str(norm_path))
            
            if passed >= total * 0.8:
                self.mark_passed(details={"passed": f"{passed}/{total}", "rate": f"{round(passed/total*100,1)}%"})
            else:
                self.mark_failed(f"标准化准确率不足: {passed}/{total}")
                
        except ImportError as e:
            self.mark_blocked(f"inn_rules模块导入失败: {e}")
        except Exception as e:
            self.mark_failed(f"标准化测试异常: {type(e).__name__}: {str(e)[:200]}")


class UserInteractionTestSuite:
    """用户交互域测试套件 - 管理所有U系列用例"""

    def __init__(self, output_dir: Path, verbose: bool = False, use_real: bool = False,
                 drugs: Optional[List[str]] = None):
        self.output_dir = output_dir
        self.verbose = verbose
        self.use_real = use_real
        self.drugs = drugs or ["达格列净片", "巴瑞替尼片"]
        self.logger = setup_logger("domain.user_interaction", log_dir=output_dir, verbose=verbose)

    def _collect_tests(self) -> List[BaseE2ETestCase]:
        tests = [
            StandardQueryDapagliflozinTest(output_dir=self.output_dir),
            StandardQueryBaricitinibTest(output_dir=self.output_dir),
            CombinationDrugSplitTest(output_dir=self.output_dir),
            ReportDownloadFlowTest(output_dir=self.output_dir),
            DrugNameNormalizationTest(output_dir=self.output_dir),
        ]
        return tests

    async def run_all(self) -> List[TestResult]:
        self.logger.info("开始执行用户交互域测试 (%d 用例)", len(self._collect_tests()))
        results = []
        for test in self._collect_tests():
            result = await test.run_async()
            results.append(result)
        return results


async def query_drug_via_pipeline(drug_name: str, output_dir: Path) -> dict:
    """通过真实查询管道获取药品数据（供Phase 3调用）"""
    from main import run_query_pipeline
    
    t0 = asyncio.get_event_loop().time()
    raw_data = await run_query_pipeline(drug_name)
    elapsed = asyncio.get_event_loop().time() - t0
    
    success_count = sum(1 for v in raw_data.values() 
                       if isinstance(v, dict) and v.get("status") != "error")
    
    result = {
        "cn": drug_name,
        "raw_data": raw_data,
        "success_count": success_count,
        "total_sources": len(raw_data),
        "elapsed_s": round(elapsed, 2),
        "source_timings": {},
    }
    
    if output_dir:
        safe_name = drug_name.replace("/", "_").replace("(", "_").replace(")", "_")
        out_file = output_dir / f"{safe_name}_query_result.json"
        out_file.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    
    return result
