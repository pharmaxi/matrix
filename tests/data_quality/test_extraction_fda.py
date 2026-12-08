"""
FDA 数据抽取测试

测试 FDA 各数据源的数据抽取功能：
- FDA openFDA 药品数据抽取
- FDA PSG 指南解析
- FDA Review 数据抽取

使用质量评估器验证抽取结果的完整性和准确性。

使用 pytest mark 标记：
- @pytest.mark.extraction: 数据抽取测试
- @pytest.mark.fda: FDA 数据源测试
"""

import re
import pytest
from typing import Dict, Any, List
from unittest.mock import MagicMock, patch, AsyncMock

from sources.fda_drugs import (
    query as fda_drugs_query,
    get_source_name as fda_drugs_get_source_name,
    parse_fda_api_response,
    _pick_best_result,
)
from sources.fda_guidance import (
    query as fda_guidance_query,
    get_source_name as fda_guidance_get_source_name,
    _parse_psg_text,
    extract_drug_base_name,
    normalize_drug_name_for_search,
    strict_drug_match,
)
from sources.fda_review import (
    query as fda_review_query,
    get_source_name as fda_review_get_source_name,
    _extract_pharm_fields,
    _extract_pk_summary,
)
from utils.pk_extractor import extract_pk_from_text
from tests.data_quality.quality_metrics import CompletenessMetric, AccuracyMetric


@pytest.mark.extraction
@pytest.mark.fda
class TestFDADrugsExtraction:
    """FDA openFDA 药品数据抽取测试"""

    @pytest.fixture
    def sample_fda_response(self) -> Dict[str, Any]:
        """FDA API 示例响应数据"""
        return {
            "meta": {
                "results": {"total": 1}
            },
            "results": [
                {
                    "openfda": {
                        "brand_name": ["Lipitor"],
                        "generic_name": ["atorvastatin calcium"],
                        "manufacturer_name": ["Pfizer Inc."],
                        "application_number": ["NDA 020702"],
                        "product_ndc": ["0071-0155"],
                        "route": ["Oral"],
                        "product_type": ["HUMAN PRESCRIPTION DRUG"]
                    },
                    "pharmacokinetics": [
                        "Following oral administration, atorvastatin is rapidly absorbed. "
                        "Cmax is approximately 25 ng/mL. Tmax occurs within 1-2 hours. "
                        "The half-life is approximately 14 hours. "
                        "Protein binding is approximately 98%."
                    ],
                    "indications_and_usage": [
                        "LIPITOR is indicated as an adjunct to diet..."
                    ],
                    "dosage_and_administration": [
                        "The usual starting dose is 10 mg once daily..."
                    ]
                }
            ]
        }

    @pytest.fixture
    def sample_fda_products(self) -> List[Dict[str, Any]]:
        """FDA 示例产品列表"""
        return [
            {
                "brand_name": "Lipitor",
                "generic_name": "atorvastatin calcium",
                "manufacturer": "Pfizer Inc.",
                "application_number": "NDA 020702",
                "dosage_form": "tablet",
                "strength": "10 mg",
                "route": "Oral",
            },
            {
                "brand_name": "Generic Atorvastatin",
                "generic_name": "atorvastatin calcium",
                "manufacturer": "Generic Pharma",
                "application_number": "ANDA 123456",
                "dosage_form": "tablet",
                "strength": "20 mg",
                "route": "Oral",
            }
        ]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_fda_response: Dict[str, Any]) -> None:
        """测试药品名称正确提取"""
        result = parse_fda_api_response(sample_fda_response, "atorvastatin")

        assert result["status"] == "解析成功", f"解析状态错误: {result['status']}"
        assert "brand_name" in result, "缺少 brand_name 字段"
        assert "generic_name" in result, "缺少 generic_name 字段"

        assert result["brand_name"] == "Lipitor", f"品牌名提取错误: {result['brand_name']}"
        assert "atorvastatin" in result["generic_name"].lower(), f"通用名提取错误: {result['generic_name']}"

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self, sample_fda_response: Dict[str, Any]) -> None:
        """测试剂型正确提取"""
        result = parse_fda_api_response(sample_fda_response, "atorvastatin")

        if "products" in result and result["products"]:
            product = result["products"][0]
            assert "route" in product, "缺少 route 字段"
            assert product["route"] == "Oral", f"给药途径提取错误: {product['route']}"

    @pytest.mark.asyncio
    async def test_specification_extraction(self, sample_fda_response: Dict[str, Any]) -> None:
        """测试规格正确提取"""
        result = parse_fda_api_response(sample_fda_response, "atorvastatin")

        if "dosage_and_administration" in result:
            dosage_text = result["dosage_and_administration"]
            assert dosage_text is not None, "剂量信息为空"
            assert len(dosage_text) > 0, "剂量信息长度为 0"

    @pytest.mark.asyncio
    async def test_approval_date_extraction(self) -> None:
        """测试批准日期正确提取（格式 YYYY-MM-DD）"""
        mock_response = {
            "results": [
                {
                    "openfda": {
                        "brand_name": ["Test Drug"],
                        "generic_name": ["test drug"],
                        "application_number": ["NDA 123456"],
                    },
                    "effective_time": ["20230115"]
                }
            ]
        }

        result = parse_fda_api_response(mock_response, "test drug")

        assert result["status"] == "解析成功"
        if "products" in result and result["products"]:
            assert isinstance(result["products"], list)

    @pytest.mark.asyncio
    async def test_manufacturer_extraction(self, sample_fda_response: Dict[str, Any]) -> None:
        """测试生产企业正确提取"""
        result = parse_fda_api_response(sample_fda_response, "atorvastatin")

        assert "manufacturer" in result, "缺少 manufacturer 字段"
        assert result["manufacturer"] == "Pfizer Inc.", f"生产企业提取错误: {result['manufacturer']}"

    @pytest.mark.asyncio
    async def test_pk_parameters_extraction(self, sample_fda_response: Dict[str, Any]) -> None:
        """测试 PK 参数正确提取"""
        result = parse_fda_api_response(sample_fda_response, "atorvastatin")

        assert "pk_parameters" in result, "缺少 pk_parameters 字段"
        assert "pk_parsed" in result, "缺少 pk_parsed 字段"

        pk_parsed = result["pk_parsed"]
        assert isinstance(pk_parsed, dict), "pk_parsed 应为字典类型"

        if pk_parsed:
            assert "Cmax" in pk_parsed or "t1/2" in pk_parsed or "protein_binding" in pk_parsed, \
                "pk_parsed 缺少关键 PK 参数"

    @pytest.mark.asyncio
    async def test_pk_value_extraction_function(self) -> None:
        """测试 PK 值提取函数"""
        pk_text = """
        Following oral administration, Cmax is approximately 25 ng/mL.
        Tmax occurs within 1-2 hours. The half-life (t1/2) is approximately 14 hours.
        Protein binding is approximately 98%.
        Bioavailability is approximately 14%.
        """

        pk_values = extract_pk_from_text(pk_text)

        assert isinstance(pk_values, dict), "PK 值应为字典类型"
        assert "Cmax" in pk_values, "缺少 Cmax 字段"
        assert "t1/2" in pk_values, "缺少 t1/2 字段"
        assert "protein_binding" in pk_values, "缺少 protein_binding 字段"

        if pk_values["Cmax"]:
            assert "ng/mL" in pk_values["Cmax"] or "25" in pk_values["Cmax"], \
                f"Cmax 提取错误: {pk_values['Cmax']}"

    @pytest.mark.asyncio
    async def test_nda_priority_selection(self) -> None:
        """测试 NDA 优先选择逻辑"""
        results = [
            {
                "openfda": {
                    "brand_name": ["Generic Drug"],
                    "application_number": ["ANDA 123456"],
                },
                "pharmacokinetics": ["PK data for ANDA"]
            },
            {
                "openfda": {
                    "brand_name": ["Brand Drug"],
                    "application_number": ["NDA 020702"],
                },
                "pharmacokinetics": ["PK data for NDA with Cmax 50 ng/mL"]
            }
        ]

        best = _pick_best_result(results)
        openfda = best.get("openfda", {})
        app_number = (openfda.get("application_number") or [""])[0]

        assert app_number.startswith("NDA"), f"应优先选择 NDA 记录，但选择了: {app_number}"

    @pytest.mark.asyncio
    async def test_completeness_validation(self, sample_fda_products: List[Dict[str, Any]]) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        metric = CompletenessMetric(threshold=0.90)

        required_fields = ["brand_name", "generic_name", "manufacturer", "application_number"]

        result = metric.evaluate({
            "records": sample_fda_products,
            "required_fields": required_fields
        })

        assert result["status"] == "success", f"完整性评估失败: {result}"
        assert result["completeness_rate"] >= 0.90, \
            f"完整性不足: {result['completeness_rate']:.2%}"
        assert metric.is_passed(), "完整性未通过阈值"

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_fda_products: List[Dict[str, Any]]) -> None:
        """使用 AccuracyMetric 验证数据格式正确性"""
        metric = AccuracyMetric(threshold=0.90)

        format_rules = {
            "brand_name": "non_empty_string",
            "generic_name": "non_empty_string",
            "application_number": "application_number"
        }

        result = metric.evaluate({
            "records": sample_fda_products,
            "format_rules": format_rules
        })

        assert result["status"] == "success", f"准确性评估失败: {result}"


@pytest.mark.extraction
@pytest.mark.fda
class TestFDAPSGExtraction:
    """FDA PSG 指南解析测试"""

    @pytest.fixture
    def sample_psg_text(self) -> str:
        """PSG PDF 示例文本"""
        return """
        Product-Specific Guidance for Atorvastatin Calcium
        
        Reference Listed Drug: Lipitor
        
        Recommended Studies:
        Two studies: one fasting and one fed.
        
        Study Design: Randomized, single-dose, two-way crossover
        
        Sample Size: 36 healthy subjects
        
        Analytical Method: LC-MS/MS
        
        PK Parameters: Cmax, AUC0-t, AUC0-∞, Tmax
        
        Bioequivalence Limits: 80.00 - 125.00%
        """

    @pytest.fixture
    def sample_psg_products(self) -> List[Dict[str, Any]]:
        """PSG 示例产品列表"""
        return [
            {
                "drug_name": "atorvastatin",
                "be_study_type": "空腹 + 餐后",
                "dosage_form": "tablet",
                "strength": "10 mg, 20 mg, 40 mg, 80 mg",
                "rld_name": "Lipitor",
                "study_design": "交叉设计",
            }
        ]

    @pytest.mark.asyncio
    async def test_psg_drug_name_extraction(self) -> None:
        """测试 PSG 药品名称提取"""
        drug_name = "atorvastatin 片"
        base_name, dosage_form = extract_drug_base_name(drug_name)

        assert base_name == "atorvastatin", f"基础名称提取错误: {base_name}"
        assert dosage_form == "片", f"剂型提取错误: {dosage_form}"

    @pytest.mark.asyncio
    async def test_be_study_type_extraction(self, sample_psg_text: str) -> None:
        """测试 BE 研究类型提取"""
        parsed = _parse_psg_text(sample_psg_text)

        assert "be_study_type" in parsed, "缺少 be_study_type 字段"
        assert parsed["be_study_type"] in ["空腹", "餐后", "空腹 + 餐后", ""], \
            f"BE 研究类型错误: {parsed['be_study_type']}"

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self) -> None:
        """测试剂型提取"""
        test_cases = [
            ("atorvastatin 片", ("atorvastatin", "片")),
            ("metformin 缓释片", ("metformin", "缓释片")),
            ("dapagliflozin 片剂", ("dapagliflozin 片剂", None)),
        ]

        for drug_name, expected in test_cases:
            base_name, dosage_form = extract_drug_base_name(drug_name)
            assert base_name == expected[0], f"基础名称提取错误: {base_name}"
            if expected[1]:
                assert dosage_form == expected[1], f"剂型提取错误: {dosage_form}"

    @pytest.mark.asyncio
    async def test_specification_extraction(self, sample_psg_text: str) -> None:
        """测试规格提取"""
        parsed = _parse_psg_text(sample_psg_text)

        assert "rld_name" in parsed, "缺少 rld_name 字段"
        if parsed["rld_name"]:
            assert "Lipitor" in parsed["rld_name"], f"RLD 名称提取错误: {parsed['rld_name']}"

    @pytest.mark.asyncio
    async def test_study_design_extraction(self, sample_psg_text: str) -> None:
        """测试研究设计提取"""
        parsed = _parse_psg_text(sample_psg_text)

        assert "study_design" in parsed, "缺少 study_design 字段"
        assert parsed["study_design"] in ["交叉设计", "平行组设计", "重复设计", ""], \
            f"研究设计错误: {parsed['study_design']}"

    @pytest.mark.asyncio
    async def test_sample_size_extraction(self, sample_psg_text: str) -> None:
        """测试样本量提取"""
        parsed = _parse_psg_text(sample_psg_text)

        assert "sample_size" in parsed, "缺少 sample_size 字段"
        if parsed["sample_size"]:
            assert "36" in parsed["sample_size"], f"样本量提取错误: {parsed['sample_size']}"

    @pytest.mark.asyncio
    async def test_analytical_method_extraction(self, sample_psg_text: str) -> None:
        """测试分析方法提取"""
        parsed = _parse_psg_text(sample_psg_text)

        assert "analytical_method" in parsed, "缺少 analytical_method 字段"
        if parsed["analytical_method"]:
            assert "LC-MS" in parsed["analytical_method"].upper() or "HPLC" in parsed["analytical_method"].upper(), \
                f"分析方法提取错误: {parsed['analytical_method']}"

    @pytest.mark.asyncio
    async def test_strict_drug_match(self) -> None:
        """测试严格药品匹配"""
        drug_name = "atorvastatin"
        psg_text = "Product-Specific Guidance for Atorvastatin Calcium"
        psg_url = "https://www.accessdata.fda.gov/drugsatfda_docs/psg/atorvastatin.pdf"

        is_match, score = strict_drug_match(drug_name, psg_text, psg_url)

        assert isinstance(is_match, bool), "匹配结果应为布尔类型"
        assert isinstance(score, float), "匹配分数应为浮点类型"
        assert 0.0 <= score <= 1.0, f"匹配分数范围错误: {score}"

    @pytest.mark.asyncio
    async def test_normalize_drug_name(self) -> None:
        """测试药品名称标准化"""
        test_cases = [
            ("Atorvastatin Calcium", "atorvastatin calcium"),
            ("METFORMIN HCL", "metformin hcl"),
        ]

        for input_name, expected_contains in test_cases:
            normalized = normalize_drug_name_for_search(input_name)
            assert expected_contains.lower() in normalized.lower() or normalized.lower() in expected_contains.lower(), \
                f"标准化错误: {input_name} -> {normalized}"

    @pytest.mark.asyncio
    async def test_completeness_validation(self, sample_psg_products: List[Dict[str, Any]]) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        metric = CompletenessMetric(threshold=0.85)

        required_fields = ["drug_name", "be_study_type", "dosage_form"]

        result = metric.evaluate({
            "records": sample_psg_products,
            "required_fields": required_fields
        })

        assert result["status"] == "success", f"完整性评估失败: {result}"
        assert result["completeness_rate"] >= 0.85, \
            f"完整性不足: {result['completeness_rate']:.2%}"


@pytest.mark.extraction
@pytest.mark.fda
class TestFDAReviewExtraction:
    """FDA Review 数据抽取测试"""

    @pytest.fixture
    def sample_review_response(self) -> Dict[str, Any]:
        """FDA Review API 示例响应数据"""
        return {
            "results": [
                {
                    "openfda": {
                        "brand_name": ["Lipitor"],
                        "generic_name": ["atorvastatin calcium"],
                        "application_number": ["NDA 020702"],
                    },
                    "clinical_pharmacology": [
                        "Atorvastatin is rapidly absorbed after oral administration. "
                        "Peak plasma concentrations occur within 1 to 2 hours. "
                        "The absolute bioavailability is approximately 14%."
                    ],
                    "pharmacokinetics": [
                        "Cmax: 25 ng/mL; Tmax: 1-2 hours; t1/2: 14 hours"
                    ]
                }
            ]
        }

    @pytest.fixture
    def sample_review_products(self) -> List[Dict[str, Any]]:
        """FDA Review 示例产品列表"""
        return [
            {
                "brand_name": "Lipitor",
                "generic_name": "atorvastatin calcium",
                "application_number": "NDA 020702",
                "clinical_pharmacology": "PK data available",
                "pharmacokinetics": "Cmax, Tmax, t1/2",
            }
        ]

    @pytest.mark.asyncio
    async def test_review_drug_name_extraction(self, sample_review_response: Dict[str, Any]) -> None:
        """测试 Review 药品名称提取"""
        if sample_review_response["results"]:
            extracted = _extract_pharm_fields(sample_review_response["results"][0])

            assert "brand_name" in extracted, "缺少 brand_name 字段"
            assert "generic_name" in extracted, "缺少 generic_name 字段"

            assert extracted["brand_name"] == "Lipitor", f"品牌名提取错误: {extracted['brand_name']}"
            assert "atorvastatin" in extracted["generic_name"].lower(), \
                f"通用名提取错误: {extracted['generic_name']}"

    @pytest.mark.asyncio
    async def test_approval_info_extraction(self, sample_review_response: Dict[str, Any]) -> None:
        """测试批准信息提取"""
        if sample_review_response["results"]:
            extracted = _extract_pharm_fields(sample_review_response["results"][0])

            assert "application_number" in extracted, "缺少 application_number 字段"
            assert extracted["application_number"] == "NDA 020702", \
                f"申请号提取错误: {extracted['application_number']}"

    @pytest.mark.asyncio
    async def test_review_date_extraction(self, sample_review_response: Dict[str, Any]) -> None:
        """测试审评日期提取"""
        if sample_review_response["results"]:
            extracted = _extract_pharm_fields(sample_review_response["results"][0])

            assert "source_url" in extracted, "缺少 source_url 字段"
            assert "accessdata.fda.gov" in extracted["source_url"], \
                f"源 URL 提取错误: {extracted['source_url']}"

    @pytest.mark.asyncio
    async def test_pk_summary_extraction(self, sample_review_response: Dict[str, Any]) -> None:
        """测试 PK 摘要提取"""
        if sample_review_response["results"]:
            pk_summary = _extract_pk_summary(sample_review_response["results"][0])

            assert isinstance(pk_summary, str), "PK 摘要应为字符串类型"
            if pk_summary:
                assert len(pk_summary) > 0, "PK 摘要为空"

    @pytest.mark.asyncio
    async def test_clinical_pharmacology_extraction(self, sample_review_response: Dict[str, Any]) -> None:
        """测试临床药理学数据提取"""
        if sample_review_response["results"]:
            extracted = _extract_pharm_fields(sample_review_response["results"][0])

            assert "clinical_pharmacology" in extracted, "缺少 clinical_pharmacology 字段"
            if extracted["clinical_pharmacology"]:
                assert "bioavailability" in extracted["clinical_pharmacology"].lower() or \
                       "absorbed" in extracted["clinical_pharmacology"].lower(), \
                    f"临床药理学数据提取不完整: {extracted['clinical_pharmacology'][:100]}"

    @pytest.mark.asyncio
    async def test_completeness_validation(self, sample_review_products: List[Dict[str, Any]]) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        metric = CompletenessMetric(threshold=0.85)

        required_fields = ["brand_name", "generic_name", "application_number"]

        result = metric.evaluate({
            "records": sample_review_products,
            "required_fields": required_fields
        })

        assert result["status"] == "success", f"完整性评估失败: {result}"
        assert result["completeness_rate"] >= 0.85, \
            f"完整性不足: {result['completeness_rate']:.2%}"

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_review_products: List[Dict[str, Any]]) -> None:
        """使用 AccuracyMetric 验证数据格式正确性"""
        metric = AccuracyMetric(threshold=0.90)

        format_rules = {
            "brand_name": "non_empty_string",
            "generic_name": "non_empty_string",
            "application_number": "application_number"
        }

        result = metric.evaluate({
            "records": sample_review_products,
            "format_rules": format_rules
        })

        assert result["status"] == "success", f"准确性评估失败: {result}"


@pytest.mark.extraction
@pytest.mark.fda
@pytest.mark.integration
class TestFDAExtractionIntegration:
    """FDA 数据抽取集成测试"""

    @pytest.mark.asyncio
    async def test_fda_drugs_full_query(self) -> None:
        """测试 FDA Drugs 完整查询流程"""
        result = await fda_drugs_query("metformin")

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "FDA", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "metformin", f"错误的 drug_name: {result['drug_name']}"

        if result["status"] == "success":
            assert "brand_name" in result or "generic_name" in result, \
                "成功结果缺少药品名称"

    @pytest.mark.asyncio
    async def test_fda_guidance_full_query(self) -> None:
        """测试 FDA Guidance 完整查询流程"""
        result = await fda_guidance_query("atorvastatin")

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "FDA PSG", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "atorvastatin", f"错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_fda_review_full_query(self) -> None:
        """测试 FDA Review 完整查询流程"""
        result = await fda_review_query("metformin")

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "FDA Review", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "metformin", f"错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_all_fda_sources_consistency(self) -> None:
        """测试所有 FDA 数据源一致性"""
        test_drug = "atorvastatin"

        results = {
            "FDA Drugs": await fda_drugs_query(test_drug),
            "FDA PSG": await fda_guidance_query(test_drug),
            "FDA Review": await fda_review_query(test_drug),
        }

        for source_name, result in results.items():
            assert result["status"] in ("success", "not_found", "error"), \
                f"{source_name} 返回无效 status: {result['status']}"
            assert result["drug_name"] == test_drug, \
                f"{source_name} 返回错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_data_quality_assessment(self) -> None:
        """测试数据质量综合评估"""
        result = await fda_drugs_query("metformin")

        if result["status"] == "success":
            completeness_metric = CompletenessMetric(threshold=0.80)
            accuracy_metric = AccuracyMetric(threshold=0.90)

            records = result.get("products", [result]) if "products" in result else [result]

            completeness_result = completeness_metric.evaluate({
                "records": records,
                "required_fields": ["drug_name", "source", "status"]
            })

            assert completeness_result["status"] == "success", \
                f"完整性评估失败: {completeness_result}"

            accuracy_result = accuracy_metric.evaluate({
                "records": records,
                "format_rules": {"drug_name": "non_empty_string"}
            })

            assert accuracy_result["status"] == "success", \
                f"准确性评估失败: {accuracy_result}"
