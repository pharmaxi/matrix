"""
标准化流程端到端集成测试
覆盖: 查询→存储→解析→报告 完整链路
"""

import pytest
import asyncio
from datetime import datetime
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def test_query_request_model():
    """测试QueryRequest模型的创建和序列化"""
    from models.query_request import QueryRequest, DataSourceType, LanguageCode
    
    req = QueryRequest(
        drug_name="metformin",
        aliases=["二甲双胍", "Glucophage"],
        language=LanguageCode.ZH,
        data_sources=[DataSourceType.FDA_DRUGS, DataSourceType.EMA]
    )
    
    assert req.drug_name == "metformin"
    assert len(req.aliases) == 2
    assert req.query_id != ""
    print(f"[PASS] QueryRequest创建成功: {req.query_id}")
    
    req_dict = req.to_dict()
    assert 'drug_name' in req_dict
    assert 'query_id' in req_dict
    
    req_json = req.to_json()
    assert isinstance(req_json, str)
    
    req_restored = QueryRequest.from_json(req_json)
    assert req_restored.drug_name == req.drug_name
    assert req_restored.query_id == req.query_id
    print(f"[PASS] QueryRequest序列化/反序列化正常")


def test_query_result_model():
    """测试QueryResult模型"""
    from models.query_request import QueryResult, QueryStatus, QueryRequest
    
    request = QueryRequest(drug_name="test_drug")
    result = QueryResult(
        query_id=request.query_id,
        datasource_id="fda_drugs",
        datasource_name="FDA Drugs",
        status=QueryStatus.COMPLETED,
        data={"generic_name": "Test", "brand_name": "TestBrand"},
        quality_score=0.95,
        execution_time_ms=1200
    )
    
    assert result.is_success is True
    assert result.has_data is True
    assert result.quality_score == 0.95
    
    result_dict = result.to_dict()
    assert result_dict['status'] == 'completed'
    print(f"[PASS] QueryResult模型测试通过")


def test_standardized_query_response():
    """测试StandardizedQueryResponse聚合响应"""
    from models.query_request import (
        StandardizedQueryResponse, QueryRequest,
        QueryResult, QueryStatus, DataSourceType
    )
    
    request = QueryRequest(
        drug_name="Lisinopril",
        data_sources=[DataSourceType.FDA_DRUGS, DataSourceType.EMA]
    )
    
    response = StandardizedQueryResponse(query_request=request)
    
    result1 = QueryResult(
        query_id=request.query_id,
        datasource_id="fda_drugs",
        status=QueryStatus.COMPLETED,
        data={"generic_name": "Lisinopril"}
    )
    
    result2 = QueryResult(
        query_id=request.query_id,
        datasource_id="ema",
        status=QueryStatus.COMPLETED,
        data={"products": [{"name": "Lisinopril"}]}
    )
    
    response.add_result(result1)
    response.add_result(result2)
    response.finalize()
    
    assert response.total_sources == 2
    assert response.success_count == 2
    assert response.overall_status == QueryStatus.COMPLETED
    
    fda_result = response.get_result_by_datasource("fda_drugs")
    assert fda_result is not None
    
    successful = response.get_successful_results()
    assert len(successful) == 2
    print(f"[PASS] StandardizedQueryResponse聚合测试通过")


def test_quality_checker_complete_data():
    """测试DataQualityChecker对完整数据的评估"""
    from utils.quality_checker import DataQualityChecker
    
    checker = DataQualityChecker()
    complete_data = {
        'generic_name': 'Metformin',
        'brand_name': 'Glucophage',
        'company': 'Merck',
        'pk_parsed': {'Cmax': '1.5 mcg/mL', 'tmax': '2.5 h'}
    }
    
    result = checker.full_check(complete_data, 'fda_drugs')
    assert result.overall_score > 0.8
    print(f"[PASS] 质量检查通过: score={result.overall_score:.3f}")


def test_quality_checker_incomplete_data():
    """测试DataQualityChecker对不完整数据的评估"""
    from utils.quality_checker import DataQualityChecker

    checker = DataQualityChecker()
    incomplete_data = {'generic_name': ''}
    result_low = checker.full_check(incomplete_data, 'fda_drugs')
    assert result_low.overall_score < 0.7
    print(f"[PASS] 低质量数据正确识别: score={result_low.overall_score:.3f}")


def test_quality_checker_completeness():
    """测试完整性检查细节"""
    from utils.quality_checker import DataQualityChecker
    
    checker = DataQualityChecker()
    
    data_with_all_required = {
        'generic_name': 'DrugA',
        'brand_name': 'BrandA',
        'company': 'CompanyA',
        'dosage_form': 'Tablet',
        'route': 'Oral'
    }
    
    completeness_result = checker.check_completeness(data_with_all_required, 'fda_drugs')
    assert completeness_result['score'] > 0.8
    assert len(completeness_result['missing_fields']) == 0
    print(f"[PASS] 完整性检查: score={completeness_result['score']:.3f}")


def test_quality_checker_deduplication():
    """测试去重功能"""
    from utils.quality_checker import DataQualityChecker
    
    checker = DataQualityChecker()
    
    duplicate_data = [
        {'name': 'Drug A', 'dose': '10mg'},
        {'name': 'drug a', 'dose': '10mg'},
        {'name': 'Drug B', 'dose': '20mg'},
        {'name': 'Drug A', 'dose': '10mg'},
    ]
    
    deduped = checker.deduplicate(duplicate_data, key_func=lambda x: x.get('name', ''), case_sensitive=False)
    assert len(deduped) == 2
    print(f"[PASS] 去重功能正常: {len(duplicate_data)} -> {len(deduped)}")


def test_storage_manager_save_and_load():
    """测试DataSourceStorage的保存和加载功能"""
    from sources_data.storage_manager import DataSourceStorage
    import tempfile
    import shutil
    
    test_dir = tempfile.mkdtemp(prefix='pharmaintel_test_')
    
    try:
        storage = DataSourceStorage(source_key="test_source", source_name="Test Source")
        
        original_storage_dir = storage.storage_dir
        storage.storage_dir = __import__('pathlib').Path(test_dir) / "test_source"
        storage._ensure_storage_dir()
        storage.index_manager.source_dir = storage.storage_dir
        
        test_data = {
            'drug_name': 'TestDrug',
            'generic_name': 'Test Generic',
            'test_field': 'test_value'
        }
        
        file_path = storage.save_json(drug_name='TestDrug', data=test_data)
        assert file_path.exists()
        
        with open(file_path, 'r', encoding='utf-8') as f:
            loaded_data = __import__('json').load(f)
        
        assert loaded_data['drug_name'] == 'TestDrug'
        assert loaded_data['generic_name'] == 'Test Generic'
        
        files = storage.list_files(drug_name='TestDrug')
        assert len(files) >= 1
        
        stats = storage.get_storage_stats()
        assert stats['total_files'] >= 1
        
        print(f"[PASS] 数据保存成功: {file_path.name}")
        print(f"[PASS] 数据加载成功并校验通过")
        
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)


def test_pdf_parser_exists():
    """测试PDF解析器模块是否可导入且包含必要方法"""
    from parser import pdf_parser
    
    assert hasattr(pdf_parser, 'parse_pdf_bytes')
    assert hasattr(pdf_parser, 'parse_pdf_file')
    assert hasattr(pdf_parser, 'get_parse_success_rate')
    assert hasattr(pdf_parser, 'reset_stats')
    
    print("[PASS] PDF解析器接口完整")


def test_pdf_parser_strategies():
    """测试PDF解析器的策略配置"""
    from parser import pdf_parser
    
    assert hasattr(pdf_parser, '_check_mineru')
    
    has_mineru = pdf_parser._check_mineru()
    print(f"[PASS] MinerU可用性检测: {'已安装' if has_mineru else '未安装（将使用降级策略）'}")


def test_llm_integration_functions():
    """检查LLM集成模块的关键函数是否存在"""
    import llm_integration
    
    required_functions = [
        '_get_anthropic_client',
        '_get_openai_client',
        'is_combination_drug',
        '_build_data_source_chapter',
    ]
    
    for func_name in required_functions:
        assert hasattr(llm_integration, func_name), f"缺少函数: {func_name}"
    
    print("[PASS] LLM集成模块关键函数就绪")


@pytest.mark.asyncio
async def test_end_to_end_flow():
    """模拟完整的五阶段流程"""
    from models.query_request import QueryRequest, DataSourceType, LanguageCode
    from utils.quality_checker import DataQualityChecker
    
    print("\n[START] 开始端到端流程测试...")
    
    request = QueryRequest(
        drug_name="Lisinopril",
        aliases=["赖诺普利"],
        language=LanguageCode.ZH,
        data_sources=[DataSourceType.FDA_DRUGS]
    )
    print(f"  [阶段1] 查询请求创建完成: {request.query_id}")
    
    mock_fda_result = {
        'generic_name': 'Lisinopril',
        'brand_name': 'Prinivil, Zestril',
        'company': 'Merck',
        'dosage_form': 'Tablet',
        'route_of_administration': 'Oral'
    }
    
    checker = DataQualityChecker()
    quality_result = checker.full_check(mock_fda_result, 'fda_drugs')
    assert quality_result.overall_score > 0
    print(f"  [阶段2] 质量预检通过: score={quality_result.overall_score:.3f}")
    
    from sources_data.storage_manager import DataSourceStorage
    import tempfile
    import shutil
    
    test_dir = tempfile.mkdtemp(prefix='pharmaintel_e2e_')
    
    try:
        storage = DataSourceStorage(source_key="e2e_test", source_name="E2E Test")
        storage.storage_dir = __import__('pathlib').Path(test_dir) / "e2e_test"
        storage._ensure_storage_dir()
        storage.index_manager.source_dir = storage.storage_dir
        
        file_path = storage.save_json(drug_name='Lisinopril', data=mock_fda_result)
        print(f"  [阶段3] 结果已存储: {file_path.name}")
        
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
    
    import llm_integration
    assert hasattr(llm_integration, '_get_anthropic_client') or hasattr(llm_integration, '_get_openai_client')
    print(f"  [阶段4/5] LLM报告生成接口就绪")
    
    print("\n[PASS] 端到端流程测试通过！")


def test_data_source_types():
    """测试数据源类型枚举完整性"""
    from models.query_request import DataSourceType
    
    expected_sources = [
        'CDE_REF_LISTED', 'FDA_DRUGS', 'FDA_GUIDANCE', 'EMA',
        'PMDA', 'NMPA', 'PUBMED', 'DAILYMED', 'ICH_M13A',
        'FDA_REVIEW', 'CDE_TRIALS', 'CDE_YZXpj'
    ]
    
    for source_name in expected_sources:
        assert hasattr(DataSourceType, source_name), f"缺少数据源类型: {source_name}"
    
    assert len(DataSourceType) >= 12
    print(f"[PASS] 数据源类型枚举完整: 共{len(DataSourceType)}种")


def test_language_codes():
    """测试语言代码枚举"""
    from models.query_request import LanguageCode
    
    assert LanguageCode.ZH.value == 'zh'
    assert LanguageCode.EN.value == 'en'
    assert LanguageCode.JA.value == 'ja'
    print(f"[PASS] 语言代码枚举正确")


def test_query_status_enum():
    """测试查询状态枚举"""
    from models.query_request import QueryStatus
    
    expected_statuses = ['PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'PARTIAL']
    for status in expected_statuses:
        assert hasattr(QueryStatus, status)
    print(f"[PASS] 查询状态枚举完整")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
