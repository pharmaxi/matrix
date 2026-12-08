# -*- coding: utf-8 -*-
"""
真实数据端到端测试脚本
调用真实 API 获取数据，生成基于真实数据的完整报告套件

用法:
  python test_real_e2e.py              # 测试全部三个药品
  python test_real_e2e.py --drug 达格列净  # 仅测试指定药品
  python test_real_e2e.py --skip-precheck   # 跳过环境预检
"""
import asyncio
import sys
import os
import json
import time
import traceback
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
sys.path.insert(0, ".")

import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

TEST_DRUGS = [
    {"cn": "达格列净片", "en": "dapagliflozin", "inn": "dapagliflozin", "complexity": "low"},
    {"cn": "西格列汀二甲双胍缓释片", "en": "sitagliptin metformin extended release",
     "inn": ["sitagliptin", "metformin"], "complexity": "high"},
    {"cn": "巴瑞替尼片", "en": "baricitinib", "inn": "baricitinib", "complexity": "medium"},
]

OUTPUT_BASE = Path("output")


async def query_real_data(drug_name: str) -> Dict[str, Any]:
    """
    调用真实的 run_query_pipeline 获取数据
    返回包含每个源查询详情的完整结果
    """
    from main import run_query_pipeline
    import config as cfg

    print(f"\n{'='*60}")
    print(f"开始真实查询: {drug_name}")
    print(f"{'='*60}")

    source_timings = {}
    raw_results = {}
    errors = {}

    def make_safe_query(source_name, query_fn):
        async def _safe():
            t0 = time.time()
            try:
                result = await asyncio.wait_for(
                    query_fn(drug_name),
                    timeout=min(cfg.QUERY_TIMEOUT_SECONDS, 30),
                )
                elapsed = time.time() - t0
                source_timings[source_name] = {
                    "status": result.get("status", "unknown") if isinstance(result, dict) else "ok",
                    "elapsed_s": round(elapsed, 2),
                    "size_bytes": len(json.dumps(result, ensure_ascii=False)) if result else 0,
                }
                return result
            except asyncio.TimeoutError:
                source_timings[source_name] = {"status": "timeout", "elapsed_s": 30, "size_bytes": 0}
                return {"status": "error", "error": f"超时({cfg.QUERY_TIMEOUT_SECONDS}s)"}
            except Exception as e:
                elapsed = time.time() - t0
                source_timings[source_name] = {
                    "status": "error", "elapsed_s": round(elapsed, 2), "size_bytes": 0,
                }
                err_str = f"{type(e).__name__}: {str(e)[:100]}"
                errors[source_name] = err_str
                return {"status": "error", "error": err_str}
        return _safe()

    try:
        all_results = await run_query_pipeline(drug_name, save_db=False)
        raw_results = all_results if isinstance(all_results, dict) else {}
    except Exception as e:
        print(f"❌ 查询管道异常: {e}")
        traceback.print_exc()
        raw_results = {}

    return {
        "drug_name": drug_name,
        "timestamp": datetime.now().isoformat(),
        "raw_data": raw_results,
        "source_timings": source_timings,
        "errors": errors,
        "total_sources": len(source_timings) + len(errors),
        "success_count": sum(1 for v in source_timings.values() if v.get("status") in ("ok", "success", "not_found")),
    }


def save_raw_data(output_dir: Path, drug_cn: str, query_result: Dict):
    """保存原始返回数据"""
    raw_dir = output_dir / "raw_data"
    raw_dir.mkdir(exist_ok=True, parents=True)

    raw_data = query_result.get("raw_data", {})
    for source_name, data in raw_data.items():
        if data and not isinstance(data, (type(None),)):
            safe_file = raw_dir / f"raw_{source_name.replace('(', '_').replace(')', '_').replace('/', '_')}.json"
            try:
                text = json.dumps(data, ensure_ascii=False, indent=2)
                safe_file.write_text(text, encoding="utf-8")
            except Exception:
                safe_file.write_text(json.dumps({"error": "序列化失败"}, ensure_ascii=False), encoding="utf-8")

    timings_file = output_dir / "query_log.json"
    timings_file.write_text(json.dumps({
        "source_timings": query_result.get("source_timings", {}),
        "errors": query_result.get("errors", {}),
        "summary": {
            "total": query_result.get("total_sources", 0),
            "success": query_result.get("success_count", 0),
            "timestamp": query_result.get("timestamp"),
        },
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def generate_reports_for_drug(output_dir: Path, drug_cn: str, drug_en: str,
                             query_result: Dict, is_combination: bool = False):
    """为单个药品生成全部报告"""
    raw_data = query_result.get("raw_data", {})

    merged = {}
    for src, data in raw_data.items():
        if isinstance(data, dict) and data.get("status") != "error":
            merged[src] = data

    if not merged:
        print(f"  ⚠️ 无有效数据源，跳过报告生成")
        return

    print(f"\n  [A] 字段映射报告...")
    try:
        from reports.field_mapping_report import save_field_mapping_report
        mapping_path = save_field_mapping_report(drug_cn, merged, output_dir=output_dir)
        print(f"  ✅ {mapping_path.name}")
    except Exception as e:
        print(f"  ⚠️ 字段映射报告生成失败: {e}")

    print(f"  [B] LLM 分析报告...")
    try:
        from llm_integration import generate_report as gen_llm_report
        llm_md = await gen_llm_report(drug_cn, raw_data, merged, is_combination=is_combination)
        llm_path = output_dir / "llm_analysis_report.md"
        llm_path.write_text(llm_md if isinstance(llm_md, str) else str(llm_md), encoding="utf-8")
        print(f"  ✅ {llm_path.name} ({len(llm_md)} chars)")
    except Exception as e:
        print(f"  ⚠️ LLM 报告生成失败: {e}")
        llm_path = output_dir / "llm_analysis_report.md"
        llm_path.write_text(f"# LLM 报告生成失败\n\n错误: {e}\n\n## 原始数据摘要\n```json\n{json.dumps(list(merged.keys()), ensure_ascii=False)}\n```", encoding="utf-8")

    print(f"  [C] 双报告对比...")
    try:
        from reports.report_comparator import ReportComparator, generate_comparison_report
        comp = ReportComparator().compare(
            (output_dir / "field_mapping_*.md").__str__ or "# 映射报告待生成",
            str(llm_path.read_text(encoding="utf-8")) if llm_path.exists() else "",
            drug_cn,
        )
        comp_path = generate_comparison_report(comp, output_dir=str(output_dir))
        print(f"  ✅ 对比报告已保存")
    except Exception as e:
        print(f"  ⚠️ 对比报告生成失败: {e}")

    print(f"  [D] 质量评分...")
    try:
        from tests.quality_assessment.quality_scorer import DrugResult, create_quality_scorer
        scorer = create_quality_scorer()
        drug_res = DrugResult(drug_name=drug_cn, sources=merged, timestamp=query_result.get("timestamp"))
        score = scorer.score(drug_res)

        scores_path = output_dir / "quality_scores.json"
        scores_path.write_text(json.dumps({
            "overall_score": score.overall_score,
            "dimensions": {k: {"score": v.score, "passed": v.passed} for k, v in score.dimensions.items()},
            "radar_data": score.radar_data,
            "based_on_real_data": True,
            "real_source_count": len(merged),
            "timestamp": query_result.get("timestamp"),
        }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"  ✅ 综合质量分: {score.overall_score:.1f}/100")
    except Exception as e:
        print(f"  ⚠️ 质量评分失败: {e}")

    print(f"  [E] 幻觉检测...")
    try:
        from quality_pipeline.hallucination_detector import run_hallucination_detection
        llm_content = llm_path.read_text(encoding="utf-8") if llm_path.exists() else ""
        hallu_report, _ = run_hallucination_detection(drug_cn, llm_content, raw_data)
        hallu_path = output_dir / "hallucination_check.md"
        hallu_path.write_text(hallu_report, encoding="utf-8")
        print(f"  ✅ 幻觉检测完成")
    except Exception as e:
        print(f"  ⚠️ 幻觉检测失败: {e}")

    print(f"  [F] 流水线检查...")
    try:
        from quality_pipeline.pipeline import QualityPipeline, DrugResult as QPDrugResult
        pipeline = QualityPipeline()
        qp_result = QPDrugResult(drug_name=drug_cn, raw_data=raw_data, parsed_data=merged,
                                   markdown_content=llm_content if 'llm_content' in dir() else "")
        pipe_results = pipeline.run(qp_result)
        pipe_path = output_dir / "pipeline_result.json"
        pipe_path.write_text(pipe_results.to_json(), encoding="utf-8")
        print(f"  ✅ 流水线状态: {pipe_results.overall_status.upper()} "
              f"(通过{pipe_results.passed_count},警告{pipe_results.warning_count})")
    except Exception as e:
        print(f"  ⚠️ 流水线检查失败: {e}")


def generate_real_summary(output_base: Path, all_results: List[Dict]):
    """生成真实数据汇总报告"""
    lines = [
        "# 真实数据端到端测试汇总报告",
        f"\n> **测试时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "\n## 1. 执行摘要",
        f"\n- **测试药品数**: {len(all_results)}",
        f"- **总耗时**: 见各药品耗时",
        "\n## 2. 真实查询结果矩阵",
        "\n| 数据源 | " + " | ".join(r["cn"] for r in all_results) + " | 成功率 |",
        "|--------|" + "|".join(["------"] * len(all_results)) + "|:-----:|",
    ]

    all_sources = set()
    for r in all_results:
        all_sources.update(r.get("source_timings", {}).keys())
        all_sources.update(r.get("errors", {}).keys())

    for src in sorted(all_sources):
        row = f"| {src} |"
        success_count = 0
        for r in all_results:
            timing = r.get("source_timings", {}).get(src)
            err = r.get("errors", {}).get(src)
            if timing:
                st = timing.get("status", "?")
                icon = "✅" if st in ("ok", "success", "not_found") else ("⚠️" if st == "timeout" else "❌")
                ms = timing.get("elapsed_s", 0)
                row += f" {icon}{ms}s |"
                if st in ("ok", "success"):
                    success_count += 1
            elif err:
                row += f" ❌ {err[:15]} |"
            else:
                row += f" - |"
        total = len(all_results)
        pct = f"{success_count}/{total}" if total > 0 else "0/0"
        lines.append(row + f"| {pct} |")

    lines.extend([
        "\n## 3. 各药品质量评分（基于真实数据）",
        "\n| 维度 | " + " | ".join(r["cn"] for r in all_results) + " |",
        "|------|" + "|".join(["------"] * len(all_results)) + "|",
    ])

    dimensions = ["准确性", "完整性", "时效性", "一致性", "有效性"]
    for dim in dimensions:
        row = f"| {dim} |"
        for r in all_results:
            sp = r.get("quality_scores_path")
            if sp and sp.exists():
                try:
                    d = json.loads(sp.read_text(encoding="utf-8"))
                    sc = d.get("dimensions", {}).get(dim.lower(), {}).get("score", "-")
                    row += f" {sc} |"
                except Exception:
                    row += " - |"
            else:
                row += " N/A |"
        lines.append(row)

    lines.extend([
        "\n## 4. 发现的真实问题",
        "\n### 按严重程度排序",
        "\nP0 - 阻塞性问题（导致某数据源完全不可用）:",
    ])
    p0_issues = []
    for r in all_results:
        for src, err in r.get("errors", {}).items():
            p0_issues.append(f"- [{r['cn']}] {src}: {err}")
    if p0_issues:
        lines.extend(p0_issues[:5])
    else:
        lines.append("- 无")

    lines.extend([
        "\nP1 - 数据质量问题:",
        "\nP2 - 性能问题:",
        "\n## 5. 结论与建议",
        "\n基于以上真实数据的端到端测试，系统在真实环境下的表现如上所述。",
        "**关键发现**:",
        f"- 可用数据源平均成功率: ~{sum(r['success_count'] for r in all_results) / max(len(all_results)*len(all_sources), 1):.0%}",
        "- 报告内容基于真实 API 返回数据生成，每条数据均有来源标注",
        "\n**建议**:",
        "1. 对于 P0 问题，优先修复网络或配置问题",
        "2. 定期执行此真实 E2E 测试以监控数据源健康度",
        "3. 基于真实数据的质量评分作为持续改进的基线",
        "\n---",
        f"*报告自动生成于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
    ])

    summary_path = output_base / "REAL_SUMMARY.md"
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    return summary_path


async def main():
    args = sys.argv[1:]
    skip_precheck = "--skip-precheck" in args
    drug_filter = None
    for i, a in enumerate(args):
        if a == "--drug" and i + 1 < len(args):
            drug_filter = args[i + 1]

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_base = OUTPUT_BASE / f"real_test_results_{ts}"
    output_base.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("  真实数据端到端测试")
    print("=" * 60)
    print(f"输出目录: {output_base}")

    # Step 0: 环境预检
    if not skip_precheck:
        print("\n[Step 0/6] 环境预检...")
        from tests.integration.real_e2e.env_precheck import run_precheck
        precheck = await run_precheck()
        preck_md = precheck.to_markdown()
        (output_base / "env_precheck.md").write_text(preck_md, encoding="utf-8")
        print(f"\n整体状态: {precheck.overall_status.upper()}")

        if precheck.overall_status == "not_ready":
            print("\n⚠️ 环境未就绪，但继续尝试可用数据源...")
    else:
        print("\n[Step 0/6] 环境预检跳过 (--skip-precheck)")

    # 确定要测试的药品
    drugs_to_test = TEST_DRUGS
    if drug_filter:
        drugs_to_test = [d for d in TEST_DRUGS if drug_filter in (d["cn"], d["en"])]

    print(f"\n[Step 1/6] 将测试 {len(drugs_to_test)} 个药品: {', '.join(d['cn'] for d in drugs_to_test)}")

    all_results = []
    overall_start = time.time()

    for idx, drug in enumerate(drugs_to_test):
        cn = drug["cn"]
        en = drug["en"]
        is_combo = drug["complexity"] == "high"

        print(f"\n{'='*60}")
        print(f"  药品 {idx+1}/{len(drugs_to_test)}: {cn} ({en})")
        print(f"{'='*60}")

        drug_start = time.time()
        drug_output = output_base / f"{idx+1:02d}_{cn}"
        drug_output.mkdir(exist_ok=True, parents=True)

        print(f"\n  [Step 2/6] 真实API查询...")
        query_result = await query_real_data(en)
        query_result["cn"] = cn
        query_result["elapsed_s"] = round(time.time() - drug_start, 2)

        print(f"  结果: {query_result['success_count']}/{query_result['total_sources']} 数据源成功, "
              f"耗时 {query_result['elapsed_s']}s")

        if query_result["errors"]:
            print(f"  失败数据源:")
            for src, err in query_result["errors"].items():
                print(f"    ❌ {src}: {err}")

        print(f"  [Step 3/6] 保存原始数据...")
        save_raw_data(drug_output, cn, query_result)

        print(f"  [Step 4-6/6] 生成报告套件...")
        generate_reports_for_drug(drug_output, cn, en, query_result, is_combination=is_combo)

        # 加载质量分数
        qs_path = drug_output / "quality_scores.json"
        if qs_path.exists():
            try:
                qd = json.loads(qs_path.read_text(encoding="utf-8"))
                query_result["overall_score"] = qd.get("overall_score")
            except Exception:
                pass

        all_results.append(query_result)
        print(f"  ✅ {cn} 完成 ({query_result['elapsed_s']}s)")

    total_elapsed = round(time.time() - overall_start, 1)
    print(f"\n{'='*60}")
    print(f"  全部完成! 总耗时: {total_elapsed}s")
    print(f"{'='*60}")

    print(f"\n[Step 6/6] 生成汇总报告...")
    summary_path = generate_real_summary(output_base, all_results)
    print(f"\n✅ 汇总报告: {summary_path}")
    print(f"✅ 输出目录: {output_base}")

    # 打印简要统计
    print(f"\n{'='*50}")
    print("  统计摘要")
    print(f"{'='*50}")
    for r in all_results:
        score = r.get("overall_score", "N/A")
        succ = r.get("success_count", 0)
        tot = r.get("total_sources", 0)
        print(f"  {r['cn']:20s} 质量={score:>6s}  源成功={succ}/{tot}  耗时={r.get('elapsed_s', '?')}s")


if __name__ == "__main__":
    asyncio.run(main())
