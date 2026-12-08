# -*- coding: utf-8 -*-
"""
全功能端到端测试主入口脚本

Usage:
  python tests/integration/comprehensive_e2e/run_comprehensive_test.py \\
      --real \\
      --drugs "达格列净片,西格列汀二甲双胍缓释片,巴瑞替尼片" \\
      --output-dir output/comprehensive_e2e_YYYYMMDD_HHMMSS \\
      --generate-word \\
      --pack-sources \\
      --verbose

6阶段执行流程 (spec.md R4):
  Phase 1: Environment Precheck
  Phase 2: Functional Testing (6大域)
  Phase 3: Real Data Acquisition (集成 real_e2e)
  Phase 4: Report Generation
  Phase 5: Validation & Verification
  Phase 6: Report Compilation (Word + Sources打包)
"""
import asyncio
import sys
import os
import json
import time
import argparse
import traceback
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
sys.path.insert(0, ".")

import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from tests.integration.comprehensive_e2e.logger_setup import (
    get_framework_logger,
    create_run_log_dir,
    setup_logger,
)
from tests.integration.comprehensive_e2e.base_test_case import TestStatus

DEFAULT_DRUGS = "达格列净片,西格列汀二甲双胍缓释片,巴瑞替尼片"
OUTPUT_BASE = Path("output")

logger = get_framework_logger()


def parse_args():
    parser = argparse.ArgumentParser(
        description="PharmaIntel 全功能端到端测试框架",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_comprehensive_test.py --real --verbose
  python run_comprehensive_test.py --real --drugs "达格列净片" --generate-word
  python run_comprehensive_test.py --drugs "达格列净片,巴瑞替尼" --pack-sources
        """,
    )
    parser.add_argument(
        "--real", action="store_true", default=False,
        help="使用真实API（默认使用mock模式）",
    )
    parser.add_argument(
        "--drugs", type=str, default=DEFAULT_DRUGS,
        help=f"指定测试药品（逗号分隔）。默认: {DEFAULT_DRUGS}",
    )
    parser.add_argument(
        "--output-dir", type=str, default=None,
        help="输出目录路径（默认自动生成时间戳目录）",
    )
    parser.add_argument(
        "--generate-word", action="store_true", default=False,
        help="生成Word格式报告（需安装python-docx）",
    )
    parser.add_argument(
        "--pack-sources", action="store_true", default=False,
        help="打包sources文件夹为zip并生成校验和",
    )
    parser.add_argument(
        "--verbose", action="store_true", default=False,
        help="显示详细执行日志",
    )
    return parser.parse_args()


class ComprehensiveE2ERunner:
    """
    E2E测试执行引擎 - 协调6个阶段的完整执行流程
    """

    def __init__(self, args):
        self.args = args
        self.drug_list: List[str] = [d.strip() for d in args.drugs.split(",") if d.strip()]
        self.use_real_api: bool = args.real
        self.verbose: bool = args.verbose
        self.generate_word: bool = args.generate_word
        self.pack_sources: bool = args.pack_sources

        self.output_dir: Path = Path(args.output_dir) if args.output_dir else create_run_log_dir(OUTPUT_BASE)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.logger = setup_logger("runner", log_dir=self.output_dir, verbose=self.verbose)
        self.all_results: List[Any] = []
        self.phase_timings: Dict[str, float] = {}
        self.acquired_data: Dict[str, Any] = {}
        self.precheck_result: Optional[Any] = None

    async def run(self):
        """执行完整的6阶段测试流程"""
        total_start = time.time()
        self.logger.info("=" * 70)
        self.logger.info("  PharmaIntel 全功能端到端测试框架 v1.0")
        self.logger.info("=" * 70)
        self.logger.info("输出目录: %s", self.output_dir)
        self.logger.info("测试药品: %s", ", ".join(self.drug_list))
        self.logger.info("模式: %s", "真实API" if self.use_real_api else "Mock")

        phases = [
            ("Phase 1: Environment Precheck", self._phase1_precheck),
            ("Phase 2: Functional Testing", self._phase2_functional),
            ("Phase 3: Real Data Acquisition", self._phase3_data_acquisition),
            ("Phase 4: Report Generation", self._phase4_report_generation),
            ("Phase 5: Validation & Verification", self._phase5_validation),
            ("Phase 6: Report Compilation", self._phase6_compilation),
        ]

        for phase_name, phase_fn in phases:
            phase_start = time.time()
            self.logger.info("\n%s", "-" * 60)
            self.logger.info("[START] %s", phase_name)
            try:
                await phase_fn()
                elapsed = time.time() - phase_start
                self.phase_timings[phase_name] = round(elapsed, 2)
                self.logger.info("[DONE] %s (%.2fs)", phase_name, elapsed)
            except Exception as e:
                elapsed = time.time() - phase_start
                self.phase_timings[phase_name] = round(elapsed, 2)
                self.logger.error("[ERROR] %s 失败: %s", phase_name, e)
                traceback.print_exc()

        total_elapsed = time.time() - total_start
        self._print_summary(total_elapsed)

    async def _phase1_precheck(self):
        """Phase 1: 环境预检 - 检查网络/API Key/依赖/磁盘"""
        self.logger.info("执行环境预检...")
        from tests.integration.real_e2e.env_precheck import run_precheck
        self.precheck_result = await run_precheck()
        preck_md = self.precheck_result.to_markdown()
        preck_path = self.output_dir / "env_precheck.md"
        preck_path.write_text(preck_md, encoding="utf-8")
        self.logger.info("预检结果: %s", self.precheck_result.overall_status.upper())
        if self.precheck_result.overall_status == "not_ready":
            self.logger.warning("环境未就绪，部分数据源可能不可用，继续尝试...")

    async def _phase2_functional(self):
        """Phase 2: 功能测试 - 执行6大域的测试用例"""
        from tests.integration.comprehensive_e2e.domains import ALL_DOMAINS
        for domain_key, suite_class, domain_label in ALL_DOMAINS:
            self.logger.info("\n  [域] %s (%s)", domain_label, domain_key)
            suite = suite_class(output_dir=self.output_dir, verbose=self.verbose,
                                use_real=self.use_real_api, drugs=self.drug_list)
            results = await suite.run_all()
            self.all_results.extend(results)
            self._log_domain_summary(domain_label, results)

    def _log_domain_summary(self, domain_label: str, results: list):
        counts = {s.value: 0 for s in TestStatus}
        for r in results:
            st = r.status if isinstance(r.status, TestStatus) else TestStatus(r.get("status", "SKIP"))
            counts[st.value] = counts.get(st.value, 0) + 1
        total = len(results)
        passed = counts.get("PASS", 0)
        rate = f"{passed}/{total} ({passed/total*100:.0f}%)" if total else "N/A"
        self.logger.info("  [%s] 结果: %s", domain_label, rate)

    async def _phase3_data_acquisition(self):
        """Phase 3: 真实数据获取 - 集成 real_e2e/test_real_e2e.py"""
        if not self.use_real_api:
            self.logger.info("非真实API模式，跳过数据获取阶段")
            return
        self.logger.info("开始真实数据获取（集成 real_e2e 模块）...")
        from tests.integration.comprehensive_e2e.domains.test_user_interaction import query_drug_via_pipeline
        for drug in self.drug_list:
            self.logger.info("  获取药品数据: %s", drug)
            drug_output = self.output_dir / "sources" / drug.replace("/", "_").replace("(", "_").replace(")", "_")
            drug_output.mkdir(parents=True, exist_ok=True)
            try:
                result = await query_drug_via_pipeline(drug, output_dir=drug_output)
                self.acquired_data[drug] = result
                succ = result.get("success_count", 0)
                tot = result.get("total_sources", 0)
                self.logger.info("  ✅ %s: %d/%d 数据源成功", drug, succ, tot)
            except Exception as e:
                self.logger.error("  ❌ %s 数据获取失败: %s", drug, e)
                self.acquired_data[drug] = {"error": str(e), "drug_name": drug}

    async def _phase4_report_generation(self):
        """Phase 4: 报告生成 - 字段映射/LLM分析/对比/质量评分/幻觉检测/流水线检查"""
        if not self.use_real_api or not self.acquired_data:
            self.logger.info("无真实数据，跳过报告生成阶段")
            return
        from tests.integration.comprehensive_e2e.domains.test_output_quality import generate_full_report_suite
        for drug, data in self.acquired_data.items():
            if data.get("error"):
                continue
            drug_output = self.output_dir / "sources" / drug.replace("/", "_").replace("(", "_").replace(")", "_")
            self.logger.info("  为 %s 生成报告套件...", drug)
            try:
                await generate_full_report_suite(drug, data, drug_output)
            except Exception as e:
                self.logger.error("  报告生成失败 [%s]: %s", drug, e)

    async def _phase5_validation(self):
        """Phase 5: 验证与校验 - 交叉验证/源追溯/评分合理性/性能指标"""
        self.logger.info("执行验证与校验...")
        from tests.integration.comprehensive_e2e.validators.data_cross_validator import DataCrossValidator
        from tests.integration.comprehensive_e2e.validators.performance_analyzer import PerformanceAnalyzer
        cross_validator = DataCrossValidator(output_dir=self.output_dir)
        perf_analyzer = PerformanceAnalyzer(output_dir=self.output_dir, phase_timings=self.phase_timings)
        if self.acquired_data:
            cross_val_result = cross_validator.validate_all(self.acquired_data)
            cross_val_path = self.output_dir / "cross_validation_result.json"
            cross_val_path.write_text(json.dumps(cross_val_result, ensure_ascii=False, indent=2, default=str),
                                      encoding="utf-8")
            self.logger.info("  交叉验证完成: %s", cross_val_path.name)
        perf_result = perf_analyzer.analyze(self.all_results)
        perf_path = self.output_dir / "performance_metrics.json"
        perf_path.write_text(json.dumps(perf_result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        self.logger.info("  性能分析完成: %s", perf_path.name)

    async def _phase6_compilation(self):
        """Phase 6: 报告编译 - Word报告 + Sources打包 + 汇总统计"""
        self.logger.info("编译最终交付物...")

        summary = self._build_summary_json()
        summary_path = self.output_dir / "test_summary.json"
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        self.logger.info("  汇总统计: %s", summary_path.name)

        if self.generate_word:
            try:
                from tests.integration.comprehensive_e2e.reporters.word_generator import WordReportGenerator
                gen = WordReportGenerator(self.output_dir)
                test_report_path = gen.generate_test_report(self.all_results, summary)
                val_report_path = gen.generate_validation_report(self.acquired_data, summary)
                self.logger.info("  ✅ Word测试报告: %s", test_report_path)
                self.logger.info("  ✅ Word验证报告: %s", val_report_path)
            except ImportError:
                self.logger.warning("  ⚠️ python-docx 未安装，跳过Word报告生成（pip install python-docx）")
            except Exception as e:
                self.logger.error("  Word报告生成失败: %s", e)

        if self.pack_sources:
            try:
                from tests.integration.comprehensive_e2e.reporters.sources_packer import SourcesPacker
                packer = SourcesPacker(self.output_dir)
                zip_path, checksum_path = packer.pack()
                self.logger.info("  ✅ Sources打包: %s", zip_path)
                self.logger.info("  ✅ 校验和文件: %s", checksum_path)
            except Exception as e:
                self.logger.error("  Sources打包失败: %s", e)

    def _build_summary_json(self) -> Dict:
        domain_stats = {}
        for r in self.all_results:
            dom = r.domain if hasattr(r, 'domain') else r.get("domain", "unknown")
            if dom not in domain_stats:
                domain_stats[dom] = {"total": 0, "passed": 0, "failed": 0, "blocked": 0, "skipped": 0}
            domain_stats[dom]["total"] += 1
            status_val = r.status.value if hasattr(r, 'status') else r.get("status", "SKIP")
            key = status_val.lower()
            if key in domain_stats[dom]:
                domain_stats[dom][key] += 1

        grand_total = sum(d["total"] for d in domain_stats.values())
        grand_passed = sum(d["passed"] for d in domain_stats.values())
        return {
            "run_timestamp": datetime.now().isoformat(),
            "mode": "real" if self.use_real_api else "mock",
            "drugs": self.drug_list,
            "output_dir": str(self.output_dir),
            "domain_statistics": domain_stats,
            "overall": {
                "total_cases": grand_total,
                "passed": grand_passed,
                "failed": sum(d["failed"] for d in domain_stats.values()),
                "blocked": sum(d["blocked"] for d in domain_stats.values()),
                "skipped": sum(d["skipped"] for d in domain_stats.values()),
                "pass_rate": round(grand_passed / grand_total * 100, 1) if grand_total > 0 else 0.0,
            },
            "phase_timings": self.phase_timings,
            "precheck_status": self.precheck_result.overall_status if self.precheck_result else "unknown",
            "acquired_drugs": list(self.acquired_data.keys()),
        }

    def _print_summary(self, total_elapsed: float):
        self.logger.info("\n" + "=" * 70)
        self.logger.info("  测试执行完毕!")
        self.logger.info("=" * 70)
        self.logger.info("  总耗时: %.1fs", total_elapsed)
        self.logger.info("  输出目录: %s", self.output_dir)
        for phase, t in self.phase_timings.items():
            self.logger.info("    %s: %.2fs", phase, t)


async def main():
    args = parse_args()
    runner = ComprehensiveE2ERunner(args)
    await runner.run()


if __name__ == "__main__":
    asyncio.run(main())
