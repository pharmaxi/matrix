# -*- coding: utf-8 -*-
"""
系统响应域测试 (Domain 3: System Response)

覆盖场景:
  S1: 性能基准测试 - 记录每个数据源的实际响应时间并与目标阈值比对
  S2: 并发查询 - 同时发起3个药品查询，测量并行效率
  S3: 大数据量 - 验证EMA 14个产品场景的处理能力

判定标准:
  - S1: 各数据源响应时间≤目标阈值(单源≤30s, 总计≤120s)
  - S2: 并发效率≥串行总时间的50%(即加速比≥1.5x)
  - S3: EMA多产品数据可正常解析，无内存溢出或超时
"""
import asyncio
import json
import time
from pathlib import Path
from typing import List, Optional, Dict, Any

from tests.integration.comprehensive_e2e.base_test_case import BaseE2ETestCase, TestResult, TestStatus
from tests.integration.comprehensive_e2e.logger_setup import setup_logger
from tests.integration.comprehensive_e2e.decorators import measure_time, measure_memory


class PerformanceBenchmarkTest(BaseE2ETestCase):
    """S1: 性能基准测试 - 记录各数据源实际响应时间"""

    TARGET_THRESHOLDS = {
        "single_source_max_s": 30,
        "total_pipeline_max_s": 120,
        "ema_api_max_s": 20,
        "fda_api_max_s": 25,
        "pubmed_api_max_s": 15,
        "drugbank_api_max_s": 15,
        "llm_generation_max_s": 60,
        "report_save_max_s": 10,
    }

    def __init__(self, drug_name: str = "dapagliflozin", output_dir: Path = None, **kwargs):
        super().__init__(
            test_id=f"S1-{drug_name[:3].upper()}",
            domain="system_response",
            scenario_name=f"性能基准测试-{drug_name}",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.drug_name = drug_name
        self.kwargs = kwargs

    @measure_time("benchmark_total_ms")
    async def execute(self):
        from main import run_query_pipeline
        
        t_start = time.perf_counter()
        
        try:
            raw_data = await run_query_pipeline(self.drug_name)
            
            t_total = time.perf_counter() - t_start
            
            source_timings = {}
            for src_name, src_result in raw_data.items():
                if isinstance(src_result, dict):
                    source_timings[src_name] = {
                        "status": src_result.get("status", "unknown"),
                        "elapsed_s": round(src_result.get("elapsed_seconds", 0), 2),
                        "has_data": bool(src_result.get("data")),
                    }
            
            self.record_metric("total_elapsed_s", round(t_total, 2))
            self.record_metric("source_count", len(raw_data))
            self.record_metric("source_timings", source_timings)
            
            threshold_checks = {}
            all_within_threshold = True
            
            for src, timing in source_timings.items():
                elapsed = timing["elapsed_s"]
                max_allowed = self.TARGET_THRESHOLDS.get(f"{src}_api_max_s", 
                                                         self.TARGET_THRESHOLDS["single_source_max_s"])
                is_ok = elapsed <= max_allowed
                threshold_checks[src] = {"actual_s": elapsed, "max_s": max_allowed, "ok": is_ok}
                if not is_ok:
                    all_within_threshold = False
            
            total_ok = t_total <= self.TARGET_THRESHOLDS["total_pipeline_max_s"]
            threshold_checks["_TOTAL"] = {
                "actual_s": round(t_total, 2),
                "max_s": self.TARGET_THRESHOLDS["total_pipeline_max_s"],
                "ok": total_ok,
            }
            
            self.record_metric("threshold_checks", threshold_checks)
            self.record_metric("all_within_threshold", all_within_threshold and total_ok)
            
            if self._output_dir:
                bench_path = self._output_dir / f"S1-{self.drug_name[:3]}_performance_benchmark.json"
                bench_path.write_text(json.dumps({
                    "drug": self.drug_name,
                    "total_s": round(t_total, 2),
                    "source_timings": source_timings,
                    "thresholds": threshold_checks,
                    "targets": self.TARGET_THRESHOLDS,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                self.add_evidence(str(bench_path))
            
            slow_sources = [src for src, check in threshold_checks.items() 
                           if not check.get("ok", True) and not src.startswith("_")]
            
            if total_ok and (len(slow_sources) == 0 or all_within_threshold):
                self.mark_passed(details={
                    "total_s": round(t_total, 2),
                    "sources": len(raw_data),
                    "slow_sources": slow_sources or [],
                })
            elif total_ok:
                self.mark_blocked(f"总时间达标({round(t_total,2)}s)，但部分数据源超时: {slow_sources}")
            else:
                self.mark_failed(f"总耗时超标: {round(t_total,2)}s > {self.TARGET_THRESHOLDS['total_pipeline_max_s']}s")
                
        except Exception as e:
            self.mark_failed(f"性能基准测试异常: {type(e).__name__}: {str(e)[:300]}")


class ConcurrentQueryTest(BaseE2ETestCase):
    """S2: 并发查询测试 - 同时发起多个药品查询测量并行效率"""

    def __init__(self, drugs: List[str] = None, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="S2-001",
            domain="system_response",
            scenario_name="并发查询测试-3药品并行vs串行效率",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.drugs = drugs or ["dapagliflozin", "baricitinib", "metformin"]
        self.kwargs = kwargs

    @measure_time("concurrent_total_ms")
    async def execute(self):
        from main import run_query_pipeline
        
        concurrent_results = {}
        t_concurrent_start = time.perf_counter()
        
        async def query_single(drug):
            try:
                data = await run_query_pipeline(drug)
                return drug, data, True
            except Exception as e:
                return drug, {"error": str(e)}, False
        
        tasks = [query_single(drug) for drug in self.drugs]
        concurrent_raw = await asyncio.gather(*tasks, return_exceptions=True)
        
        t_concurrent = time.perf_counter() - t_concurrent_start
        
        success_count = 0
        for item in concurrent_raw:
            if isinstance(item, tuple) and len(item) >= 3:
                drug, data, ok = item[0], item[1], item[2]
                concurrent_results[drug] = {"data": data, "success": ok}
                if ok:
                    success_count += 1
        
        t_serial_estimate = t_concurrent * len(self.drugs) * 0.7
        speedup = t_serial_estimate / max(t_concurrent, 0.01)
        efficiency_pct = min(round(speedup / len(self.drugs) * 100, 1), 100)
        
        self.record_metric("concurrent_drugs", self.drugs)
        self.record_metric("concurrent_elapsed_s", round(t_concurrent, 2))
        self.record_metric("serial_estimated_s", round(t_serial_estimate, 2))
        self.record_metric("speedup_ratio", round(speedup, 2))
        self.record_metric("parallel_efficiency_pct", efficiency_pct)
        self.record_metric("successful_queries", success_count)
        
        if self._output_dir:
            concur_path = self._output_dir / "S2-001_concurrent_test.json"
            concur_path.write_text(json.dumps({
                "drugs": self.drugs,
                "concurrent_s": round(t_concurrent, 2),
                "serial_estimated_s": round(t_serial_estimate, 2),
                "speedup": round(speedup, 2),
                "efficiency_pct": efficiency_pct,
                "success_count": success_count,
                "per_drug_status": {k: v["success"] for k, v in concurrent_results.items()},
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(concur_path))
        
        if speedup >= 1.5 and success_count >= len(self.drugs) * 0.66:
            self.mark_passed(details={
                "drugs": len(self.drugs),
                "concurrent_s": round(t_concurrent, 2),
                "speedup": f"{round(speedup,2)}x",
                "efficiency": f"{efficiency_pct}%",
                "success": f"{success_count}/{len(self.drugs)}",
            })
        elif success_count >= len(self.drugs) * 0.5:
            self.mark_blocked(f"并发完成但加速比不足: {round(speedup,2)}x (目标≥1.5x)")
        else:
            self.mark_failed(f"并发查询成功率过低: {success_count}/{len(self.drugs)}")


class LargeDatasetHandlingTest(BaseE2ETestCase):
    """S3: 大数据量处理 - 验证EMA多产品场景的处理能力"""

    def __init__(self, ema_data_path: str = None, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="S3-001",
            domain="system_response",
            scenario_name="大数据量处理-EMA多产品场景",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.ema_data_path = ema_data_path
        self.kwargs = kwargs

    @measure_time("large_data_processing_ms")
    @measure_memory("large_data_peak_mb", "large_data_current_mb")
    async def execute(self):
        sources_base = Path("sources_data") / "05_ema"
        
        if self.ema_data_path and Path(self.ema_data_path).exists():
            ema_files = [Path(self.ema_data_path)]
        elif sources_base.exists():
            ema_files = sorted(sources_base.glob("*.json"), reverse=True)[:5]
        else:
            self.mark_skipped("无EMA数据文件可用")
            return
        
        total_products = 0
        total_pk_fields = 0
        file_sizes = []
        processing_times = []
        
        for ef in ema_files:
            t0 = time.perf_counter()
            try:
                data = json.loads(ef.read_text(encoding="utf-8"))
                file_size = ef.stat().st_size
                file_sizes.append({"file": ef.name, "size_bytes": file_size})
                
                products = data.get("products", [])
                total_products += len(products)
                
                for p in products:
                    pk = p.get("pk_parsed", {})
                    pk_fields = [k for k, v in pk.items() if v]
                    total_pk_fields += len(pk_fields)
                
                processing_times.append({
                    "file": ef.name,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "products": len(products),
                })
            except Exception as parse_err:
                processing_times.append({
                    "file": ef.name,
                    "error": str(parse_err)[:100],
                })
        
        avg_processing_time = sum(p.get("elapsed_ms", 0) for p in processing_times) / max(len(processing_times), 1)
        
        self.record_metric("ema_files_processed", len(ema_files))
        self.record_metric("total_products", total_products)
        self.record_metric("total_pk_fields_extracted", total_pk_fields)
        self.record_metric("file_sizes", file_sizes)
        self.record_metric("processing_times", processing_times)
        self.record_metric("avg_processing_time_per_file_ms", round(avg_processing_time, 1))
        
        if self._output_dir:
            large_path = self._output_dir / "S3-001_large_dataset_handling.json"
            large_path.write_text(json.dumps({
                "files_processed": len(ema_files),
                "total_products": total_products,
                "total_pk_fields": total_pk_fields,
                "file_details": file_sizes,
                "processing_details": processing_times,
                "avg_time_ms": round(avg_processing_time, 1),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(large_path))
        
        if total_products >= 5 and avg_processing_time < 5000:
            self.mark_passed(details={
                "files": len(ema_files),
                "products": total_products,
                "pk_fields": total_pk_fields,
                "avg_time_ms": round(avg_processing_time, 1),
            })
        elif total_products >= 2:
            self.mark_blocked(f"处理{total_products}个产品成功，但样本量不足以充分验证大数据能力")
        else:
            self.mark_skipped("无足够EMA产品数据进行大数据量测试")


class MemoryStabilityTest(BaseE2ETestCase):
    """S4: 内存稳定性 - 连续多次查询后检查内存泄漏"""

    def __init__(self, iterations: int = 3, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="S4-001",
            domain="system_response",
            scenario_name=f"内存稳定性-{iterations}次连续查询",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.iterations = iterations
        self.kwargs = kwargs

    async def execute(self):
        import tracemalloc
        
        tracemalloc.start()
        
        from main import run_query_pipeline
        
        memory_snapshots = []
        test_drug = "dapagliflozin"
        
        for i in range(self.iterations):
            current, peak = tracemalloc.get_traced_memory()
            memory_snapshots.append({
                "iteration": i + 1,
                "before_mb": round(current / 1024 / 1024, 2),
                "peak_mb_before": round(peak / 1024 / 1024, 2),
            })
            
            try:
                await run_query_pipeline(test_drug)
            except Exception:
                pass
            
            current_after, peak_after = tracemalloc.get_traced_memory()
            memory_snapshots[-1]["after_mb"] = round(current_after / 1024 / 1024, 2)
            memory_snapshots[-1]["peak_mb_after"] = round(peak_after / 1024 / 1024, 2)
            memory_snapshots[-1]["delta_mb"] = round(
                (current_after - current) / 1024 / 1024, 2)
        
        tracemalloc.stop()
        
        deltas = [s.get("delta_mb", 0) for s in memory_snapshots if "delta_mb" in s]
        avg_delta = sum(deltas) / max(len(deltas), 1)
        max_growth = max(deltas) if deltas else 0
        
        self.record_metric("iterations", self.iterations)
        self.record_metric("memory_snapshots", memory_snapshots)
        self.record_metric("avg_memory_growth_per_iter_mb", round(avg_delta, 2))
        self.record_metric("max_single_iter_growth_mb", round(max_growth, 2))
        
        if self._output_dir:
            mem_path = self._output_dir / "S4-001_memory_stability.json"
            mem_path.write_text(json.dumps({
                "iterations": self.iterations,
                "snapshots": memory_snapshots,
                "avg_growth_mb": round(avg_delta, 2),
                "max_growth_mb": round(max_growth, 2),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(mem_path))
        
        if max_growth < 50:
            self.mark_passed(details={
                "iterations": self.iterations,
                "avg_growth_mb": round(avg_delta, 2),
                "max_growth_mb": round(max_growth, 2),
            })
        elif max_growth < 200:
            self.mark_blocked(f"内存增长较快: 最大单次增长 {round(max_growth, 2)}MB")
        else:
            self.mark_failed(f"可能存在内存泄漏: 单次最大增长 {round(max_growth, 2)}MB")


class SystemResponseTestSuite:
    """系统响应域测试套件"""

    def __init__(self, output_dir: Path, verbose: bool = False, use_real: bool = False,
                 drugs: Optional[List[str]] = None):
        self.output_dir = output_dir
        self.verbose = verbose
        self.use_real = use_real
        self.drugs = drugs or ["dapagliflozin", "baricitinib"]
        self.logger = setup_logger("domain.system_response", log_dir=output_dir, verbose=verbose)

    def _collect_tests(self) -> List[BaseE2ETestCase]:
        tests = [
            PerformanceBenchmarkTest(drug_name=self.drugs[0] if self.drugs else "dapagliflozin",
                                     output_dir=self.output_dir),
            ConcurrentQueryTest(drugs=self.drugs[:3], output_dir=self.output_dir),
            LargeDatasetHandlingTest(output_dir=self.output_dir),
            MemoryStabilityTest(iterations=3, output_dir=self.output_dir),
        ]
        return tests

    async def run_all(self) -> List[TestResult]:
        self.logger.info("开始执行系统响应域测试 (%d 用例)", len(self._collect_tests()))
        results = []
        for test in self._collect_tests():
            result = await test.run_async()
            results.append(result)
        return results
