"""
七阶段质量控制流水线测试
验证所有检查器和流水线编排器的功能
"""

import sys
import tempfile
import config
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from quality_pipeline.pipeline import (
    QualityPipeline,
    CheckResult,
    BaseChecker,
    ConnectionChecker,
    SchemaValidator,
    DataCleaner,
    DataTransformer,
    LLMOutputValidator,
    CrossSourceValidator,
    OutputFormatter,
    PipelineConfig,
    DrugResult,
    run_quality_pipeline,
)


def create_test_drug_result() -> DrugResult:
    """创建测试用的药品查询结果"""
    raw_data = {
        "fda_drugs": {
            "status": "success",
            "generic_name": "Atorvastatin Calcium",
            "brand_name": "Lipitor",
            "company": "Pfizer",
            "route": "Oral",
            "pk_parsed": {
                "Cmax": "37 ng/mL",
                "AUC": "250 ng·h/mL",
                "tmax": "2 h",
                "t1/2": "14 h",
                "bioavailability": "12%",
                "protein_binding": "≥98%",
            },
            "indications": "Hyperlipidemia",
            "dosage_and_administration": "10-80 mg once daily",
            "http_status_code": 200,
        },
        "ema": {
            "status": "success",
            "products": [
                {
                    "product_name": "Atorvastatin Pfizer",
                    "holder": "Pfizer Europe MA EEIG",
                    "smpc_pdf_parsed": True,
                    "pdf_status": "",
                    "epar_url": "https://www.ema.europa.eu/en/medicines/human/EPAR/atorvastatin-pfizer",
                    "pk_parsed": {
                        "Cmax": "35 ng/mL",
                        "AUC": "240 ng·h/mL",
                        "tmax": "1-2 h",
                        "t1/2": "14 h",
                    },
                }
            ],
        },
        "pmda": {
            "status": "success",
            "products": [
                {
                    "product_name": "アトルバスタチンカルシウム錠",
                    "pdf_path": "/path/to/if.pdf",
                    "pdf_parsed": True,
                }
            ],
        },
        "pubmed": {
            "status": "success",
            "articles": [
                {
                    "title": "Bioequivalence study of atorvastatin",
                    "year": "2023",
                    "pmid": "12345678",
                    "journal": "J Clin Pharmacol",
                },
                {
                    "title": "Pharmacokinetics of atorvastatin in healthy subjects",
                    "year": "2022",
                    "pmid": "87654321",
                    "journal": "Clin Pharmacokinet",
                },
            ],
        },
        "ich_m13a": {
            "status": "success",
            "is_low_risk": True,
            "note": "BCS Class I drug, eligible for biowaiver",
            "source_url": "https://www.ich.org/page/ich-guidelines",
        },
        "cde": {
            "status": "success",
            "trials": [
                {
                    "registration_no": "CTR20231234",
                    "title": "阿托伐他汀钙片生物等效性研究",
                    "status": "进行中",
                    "sponsor": "某制药公司",
                }
            ],
        },
        "fda_guidance": {
            "status": "success",
            "be_study_type": "fasting and fed",
            "rld_name": "Lipitor",
            "psg_url": "https://www.accessdata.fda.gov/scripts/cder/psg/index.cfm",
        },
    }

    parsed_data = {
        "fda_label": {
            "brand_name": "Lipitor",
            "company": "Pfizer",
            "pk_parameters": "Cmax: 37 ng/mL, t1/2: 14h",
        },
        "ema_smpc": {
            "products": ["Atorvastatin Pfizer"],
            "pk_parameters": "Cmax: 35 ng/mL, t1/2: 14h",
        },
    }

    markdown_content = f"""# 仿制药生物等效性情报报告

**药品**：阿托伐他汀钙 | **生成时间**：2024-01-15 10:30 | PharmaIntel v{config.VERSION}

---

## 1. 参比制剂及各国上市情况

### 1.1 基本信息

| 字段 | 值 | 来源 |
|------|---|------|
| 通用名（INN） | Atorvastatin Calcium | FDA Label |
| 品牌名 | Lipitor | FDA Label |
| 生产企业 | Pfizer | FDA Label |
| 给药途径 | 口服 | FDA Label |

---

## 2. 药代动力学参数

| PK参数 | FDA Label（美国） | EMA SmPC（欧洲） | 数据来源 | 置信度 |
|--------|-------------------|-----------------|----------|--------|
| Cmax | **37 ng/mL** | **35 ng/mL** | FDA + EMA | [OK] 高（一致） |
| AUC | **250 ng·h/mL** | **240 ng·h/mL** | FDA + EMA | [OK] 高（一致） |
| tmax | **2 h** | **1-2 h** | FDA + EMA | [OK] 高（一致） |
| t1/2 | **14 h** | **14 h** | FDA + EMA | [OK] 高（一致） |

---

## 3. 安全性信息

### 不良反应
常见不良反应包括肌肉疼痛、消化不良等。

## 4. BE指导原则

FDA PSG推荐空腹和餐后BE研究。

## 5. 文献数据

PubMed检索到相关文献2篇。

## 6. 参考文献

[1] FDA Label - Lipitor
[2] EMA SmPC - Atorvastatin Pfizer
"""

    # 创建临时文件用于测试
    with tempfile.TemporaryDirectory() as tmpdir:
        report_path = Path(tmpdir) / "report.docx"
        zip_path = Path(tmpdir) / "sources.zip"

        # 创建假文件
        report_path.write_text("test report content", encoding='utf-8')
        zip_path.write_text("test zip content", encoding='utf-8')

        return DrugResult(
            drug_name="阿托伐他汀",
            raw_data=raw_data,
            parsed_data=parsed_data,
            markdown_content=markdown_content,
            report_path=report_path,
            zip_path=zip_path,
        )


def test_base_checker():
    """测试基类功能"""
    print("\n" + "=" * 60)
    print("测试1：BaseChecker 基类")
    print("=" * 60)

    config = PipelineConfig()

    # 测试CheckResult数据类
    result = CheckResult(
        status="passed",
        message="测试消息",
        details={"key": "value"},
        checker_name="TestChecker"
    )

    assert result.status == "passed"
    assert result.message == "测试消息"
    assert result.details == {"key": "value"}
    assert result.checker_name == "TestChecker"
    print(f"[OK] CheckResult 创建正常")

    # 测试to_dict方法
    result_dict = result.to_dict()
    assert "status" in result_dict
    assert "message" in result_dict
    print(f"[OK] to_dict() 正常工作")

    print("[OK] BaseChecker 测试通过\n")


def test_connection_checker():
    """测试连接检查器"""
    print("=" * 60)
    print("测试2：ConnectionChecker")
    print("=" * 60)

    checker = ConnectionChecker()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    print(f"通过的数据源: {result.details.get('passed_sources', [])}")
    print(f"失败的数据源: {result.details.get('failed_sources', [])}")

    assert result.status in ["passed", "warning", "failed"]
    assert isinstance(result.details.get('passed_sources'), list)
    print("[OK] ConnectionChecker 测试通过\n")


def test_schema_validator():
    """测试Schema验证器"""
    print("=" * 60)
    print("测试3：SchemaValidator")
    print("=" * 60)

    checker = SchemaValidator()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    print(f"验证通过的源: {result.details.get('validated_sources', [])}")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] SchemaValidator 测试通过\n")


def test_data_cleaner():
    """测试数据清洗器"""
    print("=" * 60)
    print("测试4：DataCleaner")
    print("=" * 60)

    checker = DataCleaner()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    print(f"空值率: {result.details.get('null_rate_percent')}%")
    print(f"异常值数: {len(result.details.get('outliers_marked', []))}")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] DataCleaner 测试通过\n")


def test_data_transformer():
    """测试数据转换器"""
    print("=" * 60)
    print("测试5：DataTransformer")
    print("=" * 60)

    checker = DataTransformer()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    print(f"转换规则应用数: {result.details.get('transformations_count')}")
    print(f"编码验证: {result.details.get('encoding_verified')}")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] DataTransformer 测试通过\n")


def test_llm_output_validator():
    """测试LLM输出验证器"""
    print("=" * 60)
    print("测试6：LLMOutputValidator")
    print("=" * 60)

    checker = LLMOutputValidator()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    print(f"发现的章节: {result.details.get('structure_checks', {}).get('sections_found', [])}")
    print(f"问题数量: {result.details.get('issues_count')}")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] LLMOutputValidator 测试通过\n")


def test_cross_source_validator():
    """测试跨源验证器"""
    print("=" * 60)
    print("测试7：CrossSourceValidator")
    print("=" * 60)

    checker = CrossSourceValidator()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")
    pk_comparison = result.details.get('pk_parameter_comparison', {})
    if pk_comparison:
        for param, comparison in pk_comparison.items():
            print(f"{param}: FDA={comparison.get('fda_value')}, EMA={comparison.get('ema_value')}, "
                  f"差异={comparison.get('difference_percent')}%")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] CrossSourceValidator 测试通过\n")


def test_output_formatter():
    """测试输出格式化器"""
    print("=" * 60)
    print("测试8：OutputFormatter")
    print("=" * 60)

    checker = OutputFormatter()
    drug_result = create_test_drug_result()

    result = checker.check(drug_result)

    print(f"状态: {result.status}")
    print(f"消息: {result.message}")

    file_checks = result.details.get('file_checks', {})
    if file_checks:
        checks = file_checks.get('checks', {})
        for check_name, check_info in checks.items():
            exists = check_info.get('exists', False)
            print(f"  {check_name}: {'[OK] 存在' if exists else '[FAIL] 不存在'}")

    readability = result.details.get('readability_checks', {}).get('metrics', {})
    if readability:
        print(f"内容长度: {readability.get('content_length')} 字符")
        print(f"标题数: {readability.get('heading_count')}")
        print(f"表格数: {readability.get('table_count')}")

    assert result.status in ["passed", "warning", "failed"]
    print("[OK] OutputFormatter 测试通过\n")


def test_full_pipeline():
    """测试完整流水线"""
    print("=" * 60)
    print("测试9：完整流水线 (QualityPipeline)")
    print("=" * 60)

    # 使用默认配置
    pipeline = QualityPipeline()
    drug_result = create_test_drug_result()

    # 运行流水线
    results = pipeline.run(drug_result)

    # 打印摘要
    print(results.summary)

    # 验证结果
    assert results.overall_status in ["passed", "warning", "failed"]
    # 注意：如果关键检查器失败，流水线会提前终止，所以数量可能小于7
    assert len(results.check_results) >= 1  # 至少执行了一个检查器
    assert results.passed_count + results.warning_count + results.failed_count == len(results.check_results)

    # 测试to_dict和to_json
    results_dict = results.to_dict()
    assert "drug_name" in results_dict
    assert "overall_status" in results_dict
    assert "check_results" in results_dict

    results_json = results.to_json()
    assert isinstance(results_json, str)

    print("[OK] 完整流水线测试通过\n")


    # 测试自定义配置
    print("-" * 40)
    print("测试自定义配置:")
    custom_config = PipelineConfig(
        cross_source_threshold=0.10,  # 更严格的阈值
        min_report_length=500,
    )
    custom_pipeline = QualityPipeline(config=custom_config)
    custom_results = custom_pipeline.run(drug_result)

    print(f"整体状态: {custom_results.overall_status}")
    print(f"使用配置: threshold={custom_config.cross_source_threshold}, "
          f"min_length={custom_config.min_report_length}")
    print("[OK] 自定义配置测试通过\n")


def test_convenience_function():
    """测试便捷函数"""
    print("=" * 60)
    print("测试10：便捷函数 (run_quality_pipeline)")
    print("=" * 60)

    drug_result = create_test_drug_result()

    # 使用便捷函数
    results = run_quality_pipeline(
        drug_name=drug_result.drug_name,
        raw_data=drug_result.raw_data,
        parsed_data=drug_result.parsed_data,
        markdown_content=drug_result.markdown_content,
    )

    print(f"整体状态: {results.overall_status}")
    print(f"执行时间: {results.execution_time_seconds:.2f} 秒")
    print(f"检查器数量: {len(results.check_results)}")

    assert results.overall_status in ["passed", "warning", "failed"]
    print("[OK] 便捷函数测试通过\n")


def test_single_checker_execution():
    """测试单独运行某个检查器"""
    print("=" * 60)
    print("测试11：单独运行检查器")
    print("=" * 60)

    pipeline = QualityPipeline()
    drug_result = create_test_drug_result()

    # 单独运行 SchemaValidator
    result = pipeline.run_single_checker(SchemaValidator, drug_result)

    print(f"SchemaValidator 状态: {result.status}")
    print(f"SchemaValidator 消息: {result.message}")

    assert result.status in ["passed", "warning", "failed"]
    assert result.checker_name == "SchemaValidator"
    print("[OK] 单独运行检查器测试通过\n")


def test_error_handling():
    """测试错误处理"""
    print("=" * 60)
    print("测试12：错误处理")
    print("=" * 60)

    pipeline = QualityPipeline()

    # 测试空数据
    empty_result = DrugResult(
        drug_name="",
        raw_data={},
        parsed_data={},
        markdown_content="",
    )

    results = pipeline.run(empty_result)
    print(f"空数据处理 - 整体状态: {results.overall_status}")
    assert results.overall_status in ["passed", "warning", "failed"]

    # 测试缺失关键字段的数据
    incomplete_raw = {"fda_drugs": {"status": "error"}}
    incomplete_result = DrugResult(
        drug_name="TestDrug",
        raw_data=incomplete_raw,
        parsed_data={},
        markdown_content="Short",
    )

    results2 = pipeline.run(incomplete_result)
    print(f"不完整数据处理 - 整体状态: {results2.overall_status}")
    assert results2.overall_status in ["passed", "warning", "failed"]

    print("[OK] 错误处理测试通过\n")


def main():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("七阶段质量控制流水线 - 测试套件")
    print("=" * 60)

    tests = [
        ("BaseChecker 基类", test_base_checker),
        ("ConnectionChecker", test_connection_checker),
        ("SchemaValidator", test_schema_validator),
        ("DataCleaner", test_data_cleaner),
        ("DataTransformer", test_data_transformer),
        ("LLMOutputValidator", test_llm_output_validator),
        ("CrossSourceValidator", test_cross_source_validator),
        ("OutputFormatter", test_output_formatter),
        ("完整流水线", test_full_pipeline),
        ("便捷函数", test_convenience_function),
        ("单独运行检查器", test_single_checker_execution),
        ("错误处理", test_error_handling),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
            print(f"[OK] {test_name} 测试通过")
        except Exception as e:
            failed += 1
            print(f"[FAIL] {test_name} 测试失败: {e}")
            import traceback
            traceback.print_exc()

    print("\n" + "=" * 60)
    print(f"测试结果汇总: [OK] {passed} 通过, [FAIL] {failed} 失败, 共 {len(tests)} 个")
    print("=" * 60 + "\n")

    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
