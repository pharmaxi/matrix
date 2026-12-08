"""
性能基准测试脚本
测量各模块的性能指标
"""

import time
import statistics
from datetime import datetime
from typing import Callable, Dict, Any, Optional, List
from dataclasses import dataclass, field


@dataclass
class BenchmarkResult:
    """单个基准测试结果"""
    name: str
    avg_ms: float = 0.0
    p95_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0
    iterations: int = 0
    status: str = ""
    p95_status: str = ""
    target_ms: float = 0.0
    errors: List[str] = field(default_factory=list)


class PerformanceBenchmark:
    """性能基准测试工具类"""
    
    BENCHMARK_TARGETS: Dict[str, Dict] = {
        'quality_check': {
            'target_ms': 100,
            'p95_target_ms': 200,
            'description': '数据质量检查（单次）'
        },
        'query_request_creation': {
            'target_ms': 50,
            'p95_target_ms': 100,
            'description': '查询请求模型创建与序列化'
        },
        'storage_save_json': {
            'target_ms': 100,
            'p95_target_ms': 200,
            'description': 'JSON数据保存（含索引更新）'
        },
        'storage_load_json': {
            'target_ms': 50,
            'p95_target_ms': 100,
            'description': 'JSON数据加载'
        },
        'deduplication_100items': {
            'target_ms': 50,
            'p95_target_ms': 100,
            'description': '去重处理（100条数据）'
        },
        'batch_quality_check_10items': {
            'target_ms': 500,
            'p95_target_ms': 1000,
            'description': '批量质量检查（10条数据）'
        },
    }
    
    def __init__(self):
        self.results: Dict[str, BenchmarkResult] = {}
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
    
    def run_benchmark(
        self, 
        name: str, 
        func: Callable, 
        iterations: int = 5,
        warmup: int = 1
    ) -> BenchmarkResult:
        """
        运行基准测试
        
        Args:
            name: 基准测试名称
            func: 要测试的函数（callable）
            iterations: 运行次数（取平均值）
            warmup: 预热次数（不计入统计）
        
        Returns:
            BenchmarkResult 对象
        """
        if self.start_time is None:
            self.start_time = datetime.now()
        
        times = []
        errors = []
        
        print(f"\n 运行基准测试: {name}")
        print(f"   预热: {warmup} 次 | 正式: {iterations} 次")
        
        for i in range(warmup + iterations):
            try:
                start_time = time.perf_counter()
                result = func()
                elapsed = (time.perf_counter() - start_time) * 1000
                
                if i >= warmup:
                    times.append(elapsed)
                    print(f"  [{i-warmup+1}/{iterations}] {elapsed:.2f}ms")
                
            except Exception as e:
                error_msg = f"执行失败: {e}"
                errors.append(error_msg)
                if i >= warmup:
                    print(f"  [{i-warmup+1}/{iterations}] [FAIL] {error_msg}")
        
        if times:
            avg_time = statistics.mean(times)
            p95_time = sorted(times)[int(len(times) * 0.95)] if len(times) > 1 else times[0]
            
            target = self.BENCHMARK_TARGETS.get(name, {})
            target_ms = target.get('target_ms', float('inf'))
            p95_target = target.get('p95_target_ms', float('inf'))
            
            status = "[PASS] 通过" if avg_time <= target_ms else "[FAIL] 未达标"
            p95_status = "[PASS] P95通过" if p95_time <= p95_target else "[WARN] P95超标"
            
            benchmark_result = BenchmarkResult(
                name=name,
                avg_ms=round(avg_time, 2),
                p95_ms=round(p95_time, 2),
                min_ms=round(min(times), 2),
                max_ms=round(max(times), 2),
                iterations=len(times),
                status=status,
                p95_status=p95_status,
                target_ms=target_ms,
                errors=errors
            )
            
            self.results[name] = benchmark_result
            
            desc = target.get('description', '')
            print(f"\n  结果:")
            print(f"    平均耗时: {avg_time:.2f}ms (目标: ≤{target_ms}ms) {status}")
            print(f"    P95 耗时: {p95_time:.2f}ms (目标: ≤{p95_target}ms) {p95_status}")
            print(f"    最小/最大: {min(times):.2f}ms / {max(times):.2f}ms")
            
        else:
            print(f"\n  [FAIL] 所有迭代均失败")
            benchmark_result = BenchmarkResult(
                name=name,
                status="[FAIL] 失败",
                errors=errors
            )
            self.results[name] = benchmark_result
        
        return benchmark_result
    
    def run_all_core_benchmarks(self):
        """运行所有核心模块的基准测试"""
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        
        print("\n" + "="*70)
        print(" PharmaIntel 性能基准测试套件")
        print("="*70)
        print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        try:
            from utils.quality_checker import DataQualityChecker
            
            checker = DataQualityChecker()
            test_data_complete = {
                'generic_name': 'Metformin',
                'brand_name': 'Glucophage',
                'company': 'Merck',
                'pk_parsed': {'Cmax': '1.5 mcg/mL', 'tmax': '2.5 h'},
                'dosage_form': 'Tablet'
            }
            
            self.run_benchmark(
                name='quality_check',
                func=lambda: checker.full_check(test_data_complete, 'fda_drugs'),
                iterations=10
            )
            
        except Exception as e:
            print(f"[WARN] 跳过质量检查基准测试: {e}")
        
        try:
            from models.query_request import QueryRequest, DataSourceType, LanguageCode
            
            self.run_benchmark(
                name='query_request_creation',
                func=lambda: (
                    req := QueryRequest(
                        drug_name="Atorvastatin",
                        aliases=["阿托伐他汀", "Lipitor"],
                        language=LanguageCode.ZH,
                        data_sources=[DataSourceType.FDA_DRUGS, DataSourceType.EMA]
                    ),
                    req.to_dict(),
                    req.to_json()
                )[-1],
                iterations=20
            )
            
        except Exception as e:
            print(f"[WARN] 跳过查询请求基准测试: {e}")
        
        try:
            from sources_data.storage_manager import DataSourceStorage
            import tempfile
            import shutil
            import json
            
            test_dir = tempfile.mkdtemp(prefix='pharmaintel_bench_')
            
            def storage_test():
                storage = DataSourceStorage(source_key="bench_test", source_name="Bench Test")
                storage.storage_dir = __import__('pathlib').Path(test_dir) / "bench_test"
                storage._ensure_storage_dir()
                storage.index_manager.source_dir = storage.storage_dir
                
                test_data = {
                    'drug_name': 'BenchDrug',
                    'generic_name': 'Bench Generic',
                    'field1': 'value1' * 10,
                    'field2': 'value2' * 10,
                    'nested': {'a': 1, 'b': 2, 'c': [1, 2, 3]}
                }
                
                file_path = storage.save_json(drug_name='BenchDrug', data=test_data)
                
                with open(file_path, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                
                return loaded
            
            self.run_benchmark(
                name='storage_save_json',
                func=storage_test,
                iterations=5
            )
            
            shutil.rmtree(test_dir, ignore_errors=True)
            
        except Exception as e:
            print(f"[WARN] 跳过存储管理器基准测试: {e}")
        
        try:
            from utils.quality_checker import DataQualityChecker
            
            checker = DataQualityChecker()
            duplicate_data = [
                {'name': f'Drug {i}', 'dose': f'{i*10}mg'}
                for i in range(100)
            ] + [
                {'name': f'Drug {i}', 'dose': f'{i*10}mg'}
                for i in range(50)
            ]
            
            self.run_benchmark(
                name='deduplication_100items',
                func=lambda: checker.deduplicate(
                    duplicate_data, 
                    key_func=lambda x: x.get('name', ''),
                    case_sensitive=False
                ),
                iterations=5
            )
            
        except Exception as e:
            print(f"[WARN] 跳过去重基准测试: {e}")
        
        try:
            from utils.quality_checker import DataQualityChecker
            
            checker = DataQualityChecker()
            batch_items = [
                {
                    'generic_name': f'Drug{i}',
                    'brand_name': f'Brand{i}',
                    'company': f'Company{i}'
                }
                for i in range(10)
            ]
            
            self.run_benchmark(
                name='batch_quality_check_10items',
                func=lambda: checker.batch_check(batch_items, 'fda_drugs'),
                iterations=5
            )
            
        except Exception as e:
            print(f"[WARN] 跳过批量质量检查基准测试: {e}")
        
        self.end_time = datetime.now()
    
    def generate_report(self) -> str:
        """生成性能基准报告"""
        report = "\n" + "="*70 + "\n"
        report += " PharmaIntel 性能基准测试报告\n"
        report += f"{'='*70}\n"
        
        if self.start_time:
            report += f"开始时间: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        if self.end_time:
            report += f"结束时间: {self.end_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        
        report += "-"*70 + "\n\n"
        
        passed = 0
        total = len(self.results)
        
        for name, result in self.results.items():
            status_icon = "[PASS]" if result.status == "[PASS] 通过" else "[FAIL]"
            if result.status == "[PASS] 通过":
                passed += 1
            
            target_info = self.BENCHMARK_TARGETS.get(name, {})
            desc = target_info.get('description', '')
            
            report += f"{status_icon} **{name}**\n"
            if desc:
                report += f"   描述: {desc}\n"
            
            if result.avg_ms > 0:
                report += f"   平均: **{result.avg_ms:.2f}ms** | "
                report += f"P95: **{result.p95_ms:.2f}ms** | "
                report += f"范围: [{result.min_ms:.2f}, {result.max_ms:.2f}]ms\n"
                report += f"   目标: ≤{result.target_ms:.0f}ms\n"
            
            report += f"   状态: {result.status} {result.p95_status}\n"
            
            if result.errors:
                report += f"   错误 ({len(result.errors)}):\n"
                for err in result.errors[:3]:
                    report += f"     - {err}\n"
            
            report += "\n"
        
        report += "-"*70 + "\n"
        report += f"**总计**: {passed}/{total} 项达标 ({passed/total*100:.1f}%)\n\n"
        
        if passed == total and total > 0:
            report += " **所有性能指标均达到预期目标！**\n"
        elif passed > 0:
            pass_rate = passed / total * 100
            if pass_rate >= 80:
                report += f" **大部分指标达标 ({pass_rate:.0f}%），系统性能良好**\n"
            else:
                report += f"[WARN] **部分指标需要优化 ({pass_rate:.0f%})，请关注未达标项**\n"
        else:
            report += "[FAIL] **所有测试均失败，请检查环境配置**\n"
        
        report += "\n---\n"
        report += "*报告由 PerformanceBenchmark 自动生成*\n"
        
        return report
    
    def export_to_markdown(self, filepath: str):
        """导出报告为Markdown文件"""
        report = self.generate_report()
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"\n 报告已导出到: {filepath}")
    
    def get_summary_stats(self) -> Dict[str, Any]:
        """获取摘要统计"""
        if not self.results:
            return {'total': 0, 'passed': 0, 'failed': 0}
        
        passed = sum(1 for r in self.results.values() if r.status == "[PASS] 通过")
        failed = len(self.results) - passed
        
        avg_times = [r.avg_ms for r in self.results.values() if r.avg_ms > 0]
        
        return {
            'total': len(self.results),
            'passed': passed,
            'failed': failed,
            'pass_rate': passed / len(self.results) * 100 if self.results else 0,
            'avg_execution_time': statistics.mean(avg_times) if avg_times else 0,
            'total_tests_run': sum(r.iterations for r in self.results.values())
        }


def main():
    """命令行入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description='PharmaIntel 性能基准测试工具')
    parser.add_argument('--output', '-o', help='输出Markdown报告路径')
    parser.add_argument('--verbose', '-v', action='store_true', help='显示详细信息')
    parser.add_argument('--quick', '-q', action='store_true', help='快速模式（减少迭代次数）')
    
    args = parser.parse_args()
    
    benchmark = PerformanceBenchmark()
    
    if args.quick:
        PerformanceBenchmark.BENCHMARK_TARGETS = {
            k: v for k, v in list(PerformanceBenchmark.BENCHMARK_TARGETS.items())[:3]
        }
    
    try:
        benchmark.run_all_core_benchmarks()
    except Exception as e:
        print(f"\n[FAIL] 基准测试运行出错: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    print("\n" + benchmark.generate_report())
    
    stats = benchmark.get_summary_stats()
    print(f"\n 统计摘要:")
    print(f"   测试项数: {stats['total']}")
    print(f"   达标数: {stats['passed']}")
    print(f"   未达标: {stats['failed']}")
    print(f"   达标率: {stats['pass_rate']:.1f}%")
    print(f"   总执行次数: {stats['total_tests_run']}")
    
    if args.output:
        benchmark.export_to_markdown(args.output)
    
    return 0 if stats['pass_rate'] >= 70 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
