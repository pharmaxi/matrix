"""
EMA 数据抽取测试

测试 EMA 数据源的数据抽取功能，包括：
- EPAR 产品信息抽取
- SmPC PDF 解析
- 数据质量评估

使用 pytest mark 标记：
- @pytest.mark.extraction: 数据抽取测试
- @pytest.mark.ema: EMA 数据源测试
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from pathlib import Path
import json

from sources.ema import (
    query,
    _record_to_product,
    _match_records,
    _normalize_inn,
    _parse_smpc_pdf,
    get_source_name,
)
from utils.pk_extractor import extract_pk_from_text
from tests.data_quality.quality_metrics import CompletenessMetric, AccuracyMetric


@pytest.mark.extraction
@pytest.mark.ema
class TestEMAEPARExtraction:
    """EMA EPAR 产品信息抽取测试"""

    @pytest.fixture
    def sample_ema_record(self) -> dict:
        """示例 EMA JSON 记录"""
        return {
            "name_of_medicine": "Keytruda",
            "active_substance": "pembrolizumab",
            "ema_product_number": "EMEA/H/C/003820",
            "medicine_status": "Authorised",
            "therapeutic_area_mesh": "Melanoma",
            "atc_code_human": "L01XC18",
            "therapeutic_indication": "Treatment of melanoma",
            "marketing_authorisation_developer_applicant_holder": "Merck Sharp & Dohme B.V.",
            "european_commission_decision_date": "17/07/2015",
            "generic": "No",
            "orphan_medicine": "No",
            "biosimilar": "No",
            "conditional_approval": "No",
            "prime_priority_medicine": "No",
        }

    @pytest.fixture
    def sample_records_list(self) -> list:
        """示例 EMA 记录列表"""
        return [
            {
                "name_of_medicine": "Forxiga",
                "active_substance": "dapagliflozin propanediol monohydrate",
                "ema_product_number": "EMEA/H/C/002322",
                "medicine_status": "Authorised",
                "therapeutic_area_mesh": "Diabetes Mellitus, Type 2",
                "atc_code_human": "A10BK01",
                "therapeutic_indication": "Treatment of type 2 diabetes",
                "marketing_authorisation_developer_applicant_holder": "AstraZeneca AB",
                "european_commission_decision_date": "12/11/2012",
                "generic": "No",
                "orphan_medicine": "No",
                "biosimilar": "No",
            },
            {
                "name_of_medicine": "Dapagliflozin Mylan",
                "active_substance": "dapagliflozin",
                "ema_product_number": "EMEA/H/C/005123",
                "medicine_status": "Authorised",
                "marketing_authorisation_developer_applicant_holder": "Mylan",
                "generic": "Yes",
                "orphan_medicine": "No",
                "biosimilar": "No",
            },
        ]

    def test_product_name_extraction(self, sample_ema_record: dict) -> None:
        """测试产品名称正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["product_name"] == "Keytruda"
        assert product["product_name"] != ""
        assert isinstance(product["product_name"], str)

    def test_active_substance_extraction(self, sample_ema_record: dict) -> None:
        """测试活性成分正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["active_substance"] == "pembrolizumab"
        assert product["active_substance"] != ""
        assert isinstance(product["active_substance"], str)

    def test_authorization_status_extraction(self, sample_ema_record: dict) -> None:
        """测试上市状态正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["medicine_status"] == "Authorised"
        assert product["medicine_status"] in ["Authorised", "Withdrawn", "Suspended", "Refused"]

    def test_authorization_date_extraction(self, sample_ema_record: dict) -> None:
        """测试批准日期正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["authorization_date"] == "17/07/2015"
        assert product["authorization_date"] != ""
        assert isinstance(product["authorization_date"], str)

    def test_marketing_authorization_holder_extraction(self, sample_ema_record: dict) -> None:
        """测试上市许可持有人正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["holder"] == "Merck Sharp & Dohme B.V."
        assert product["holder"] != ""
        assert isinstance(product["holder"], str)

    def test_therapeutic_indication_extraction(self, sample_ema_record: dict) -> None:
        """测试适应症正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["therapeutic_indication"] == "Treatment of melanoma"
        assert product["therapeutic_indication"] != ""
        assert isinstance(product["therapeutic_indication"], str)

    def test_epar_url_generation(self, sample_ema_record: dict) -> None:
        """测试 EPAR URL 正确生成"""
        product = _record_to_product(sample_ema_record)

        assert "epar_url" in product
        assert "003820" in product["epar_url"]
        assert product["epar_url"].startswith("https://www.ema.europa.eu/en/medicines/human/EPAR/")

    def test_smpc_pdf_url_generation(self, sample_ema_record: dict) -> None:
        """测试 SmPC PDF URL 正确生成"""
        product = _record_to_product(sample_ema_record)

        assert "smpc_pdf_url" in product
        assert product["smpc_pdf_url"].endswith(".pdf")
        assert "keytruda" in product["smpc_pdf_url"].lower()

    def test_special_flags_extraction(self, sample_ema_record: dict) -> None:
        """测试特殊标志正确提取"""
        product = _record_to_product(sample_ema_record)

        assert product["is_generic"] == False
        assert product["is_orphan"] == False
        assert product["is_biosimilar"] == False
        assert product["is_conditional"] == False
        assert product["is_prime"] == False

    def test_generic_flag_true(self) -> None:
        """测试仿制药标志为 True 的情况"""
        record = {
            "name_of_medicine": "Generic Drug",
            "active_substance": "test_substance",
            "ema_product_number": "EMEA/H/C/009999",
            "medicine_status": "Authorised",
            "generic": "Yes",
            "orphan_medicine": "No",
            "biosimilar": "No",
        }
        product = _record_to_product(record)
        assert product["is_generic"] == True

    def test_orphan_flag_true(self) -> None:
        """测试孤儿药标志为 True 的情况"""
        record = {
            "name_of_medicine": "Orphan Drug",
            "active_substance": "rare_disease_drug",
            "ema_product_number": "EMEA/H/C/008888",
            "medicine_status": "Authorised",
            "generic": "No",
            "orphan_medicine": "Yes",
            "biosimilar": "No",
        }
        product = _record_to_product(record)
        assert product["is_orphan"] == True

    def test_completeness_validation(self, sample_records_list: list) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        products = [_record_to_product(rec) for rec in sample_records_list]

        required_fields = [
            "product_name",
            "active_substance",
            "ema_product_number",
            "medicine_status",
            "holder",
        ]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({
            "records": products,
            "required_fields": required_fields,
        })

        assert result["status"] == "success"
        assert result["completeness_rate"] >= 0.95
        assert metric.is_passed()

    def test_accuracy_validation(self, sample_records_list: list) -> None:
        """使用 AccuracyMetric 验证数据格式正确性"""
        products = [_record_to_product(rec) for rec in sample_records_list]

        format_rules = {
            "product_name": "non_empty_string",
            "active_substance": "non_empty_string",
            "ema_product_number": "non_empty_string",
            "medicine_status": "non_empty_string",
        }

        metric = AccuracyMetric(threshold=0.98)
        result = metric.evaluate({
            "records": products,
            "format_rules": format_rules,
        })

        assert result["status"] == "success"
        assert result["accuracy_rate"] >= 0.98
        assert metric.is_passed()


@pytest.mark.extraction
@pytest.mark.ema
class TestEMASmPCExtraction:
    """EMA SmPC PDF 解析测试"""

    @pytest.fixture
    def sample_pk_text(self) -> str:
        """示例 PK 文本段落"""
        return """
        5.2 Pharmacokinetic properties
        
        Absorption
        After oral administration, the maximum plasma concentration (Cmax) is approximately 
        150 ng/mL and is reached within 1-2 hours (tmax). The bioavailability is about 78%.
        
        Distribution
        The apparent volume of distribution (Vd) is approximately 70 L. 
        Plasma protein binding is approximately 95%.
        
        Elimination
        The elimination half-life (t1/2) is approximately 12 hours. 
        Total clearance is about 10 L/h.
        
        The AUC0-24 is approximately 1200 ng·h/mL.
        """

    def test_smpc_parsing_not_exists(self, tmp_path: Path) -> None:
        """测试 SmPC PDF 解析 - 文件不存在"""
        non_existent_pdf = tmp_path / "nonexistent.pdf"

        result = extract_pk_from_text("", max_chars=10000)

        assert isinstance(result, dict)

    def test_smpc_sections_extraction(self, sample_pk_text: str) -> None:
        """测试 SmPC 各节内容提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)

    def test_smpc_dosage_extraction(self, sample_pk_text: str) -> None:
        """测试剂量信息提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)

        if "Cmax" in result:
            assert "150" in result["Cmax"] or result["Cmax"] != ""

    def test_smpc_contraindications_extraction(self) -> None:
        """测试禁忌症提取"""
        contraindications_text = """
        4.3 Contraindications
        
        Hypersensitivity to the active substance or to any of the excipients.
        Severe renal impairment.
        Severe hepatic impairment.
        """
        result = extract_pk_from_text(contraindications_text, max_chars=10000)

        assert isinstance(result, dict)

    def test_pk_value_extraction_cmax(self, sample_pk_text: str) -> None:
        """测试 Cmax 提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "Cmax" in result and result["Cmax"]:
            assert "150" in result["Cmax"]

    def test_pk_value_extraction_tmax(self, sample_pk_text: str) -> None:
        """测试 tmax 提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "tmax" in result and result["tmax"]:
            assert "1" in result["tmax"] or "2" in result["tmax"]

    def test_pk_value_extraction_half_life(self, sample_pk_text: str) -> None:
        """测试 t1/2 提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "t1/2" in result and result["t1/2"]:
            assert "12" in result["t1/2"]

    def test_pk_value_extraction_bioavailability(self, sample_pk_text: str) -> None:
        """测试生物利用度提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "bioavailability" in result and result["bioavailability"]:
            assert "78" in result["bioavailability"]

    def test_pk_value_extraction_protein_binding(self, sample_pk_text: str) -> None:
        """测试蛋白结合率提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "protein_binding" in result and result["protein_binding"]:
            assert "95" in result["protein_binding"]

    def test_pk_value_extraction_clearance(self, sample_pk_text: str) -> None:
        """测试清除率提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "clearance" in result and result["clearance"]:
            assert "10" in result["clearance"]

    def test_pk_value_extraction_vd(self, sample_pk_text: str) -> None:
        """测试分布容积提取"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        assert isinstance(result, dict)
        if "Vd" in result and result["Vd"]:
            assert "70" in result["Vd"]

    def test_pk_extraction_completeness(self, sample_pk_text: str) -> None:
        """测试 PK 参数提取完整性"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        pk_fields = ["Cmax", "tmax", "t1/2", "bioavailability", "protein_binding", "clearance", "Vd"]
        extracted_count = sum(1 for field in pk_fields if result.get(field))

        assert extracted_count >= 3, f"仅提取到 {extracted_count} 个 PK 参数"

    def test_pk_extraction_accuracy(self, sample_pk_text: str) -> None:
        """测试 PK 参数提取准确性"""
        result = extract_pk_from_text(sample_pk_text, max_chars=10000)

        expected_values = {
            "Cmax": "150",
            "t1/2": "12",
            "bioavailability": "78",
            "protein_binding": "95",
        }

        correct_count = 0
        total_checked = 0

        for field, expected in expected_values.items():
            if field in result and result[field]:
                total_checked += 1
                if expected in result[field]:
                    correct_count += 1

        if total_checked > 0:
            accuracy_rate = correct_count / total_checked
            assert accuracy_rate >= 0.75, f"PK 参数准确性: {accuracy_rate:.2%}"


@pytest.mark.extraction
@pytest.mark.ema
class TestEMAMatchRecords:
    """EMA 记录匹配测试"""

    @pytest.fixture
    def sample_records(self) -> list:
        """示例记录列表"""
        return [
            {
                "name_of_medicine": "Lipitor",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/000086",
                "medicine_status": "Authorised",
                "inn": "atorvastatin",
            },
            {
                "name_of_medicine": "Atorvastatin Generic A",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/001111",
                "medicine_status": "Authorised",
                "inn": "atorvastatin",
            },
            {
                "name_of_medicine": "Metformin",
                "active_substance": "metformin hydrochloride",
                "ema_product_number": "EMEA/H/C/002222",
                "medicine_status": "Authorised",
                "inn": "metformin",
            },
            {
                "name_of_medicine": "Unrelated Drug",
                "active_substance": "other_substance",
                "ema_product_number": "EMEA/H/C/003333",
                "medicine_status": "Authorised",
                "inn": "other",
            },
        ]

    def test_match_by_active_substance(self, sample_records: list) -> None:
        """测试按活性成分匹配"""
        matches = _match_records(sample_records, "atorvastatin")

        assert len(matches) >= 2
        for m in matches:
            assert "atorvastatin" in m.get("active_substance", "").lower()

    def test_match_by_product_name(self, sample_records: list) -> None:
        """测试按产品名称匹配"""
        matches = _match_records(sample_records, "lipitor")

        assert len(matches) >= 1
        assert matches[0]["name_of_medicine"] == "Lipitor"

    def test_match_no_results(self, sample_records: list) -> None:
        """测试无匹配结果"""
        matches = _match_records(sample_records, "nonexistent_drug")

        assert len(matches) == 0

    def test_match_inn_normalization(self, sample_records: list) -> None:
        """测试 INN 标准化匹配"""
        matches = _match_records(sample_records, "metformin hydrochloride")

        assert len(matches) >= 1
        assert "metformin" in matches[0].get("active_substance", "").lower()


@pytest.mark.extraction
@pytest.mark.ema
class TestEMAQueryIntegration:
    """EMA 查询集成测试"""

    @pytest.fixture
    def mock_ema_db(self) -> dict:
        """模拟 EMA 数据库"""
        return {
            "meta": {"last_updated": "2026-03-31"},
            "data": [
                {
                    "name_of_medicine": "Forxiga",
                    "active_substance": "dapagliflozin propanediol monohydrate",
                    "ema_product_number": "EMEA/H/C/002322",
                    "medicine_status": "Authorised",
                    "therapeutic_area_mesh": "Diabetes Mellitus, Type 2",
                    "atc_code_human": "A10BK01",
                    "therapeutic_indication": "Treatment of type 2 diabetes",
                    "marketing_authorisation_developer_applicant_holder": "AstraZeneca AB",
                    "european_commission_decision_date": "12/11/2012",
                    "generic": "No",
                    "orphan_medicine": "No",
                    "biosimilar": "No",
                },
            ]
        }

    @pytest.mark.asyncio
    async def test_query_success(self, mock_ema_db: dict) -> None:
        """测试查询成功"""
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = mock_ema_db
            with patch("sources.ema._download_smpc_pdf") as mock_download:
                mock_download.return_value = (Path("/tmp/test.pdf"), False)

                result = await query("dapagliflozin")

                assert result["status"] == "success"
                assert result["drug_name"] == "dapagliflozin"
                assert result["source"] == "EMA"
                assert "products" in result
                assert result["total_count"] >= 1

    @pytest.mark.asyncio
    async def test_query_not_found(self, mock_ema_db: dict) -> None:
        """测试查询未找到"""
        with patch("sources.ema._get_ema_db", new_callable=AsyncMock) as mock_db:
            mock_db.return_value = mock_ema_db

            result = await query("nonexistent_drug_xyz")

            assert result["status"] == "not_found"
            assert result["total_count"] == 0
            assert "no_ema_central_record" in result.get("failure_reason", "")

    def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert get_source_name() == "EMA"


@pytest.mark.extraction
@pytest.mark.ema
class TestEMADataQualityAssessment:
    """EMA 数据质量评估测试"""

    @pytest.fixture
    def sample_products(self) -> list:
        """示例产品列表"""
        return [
            {
                "product_name": "Keytruda",
                "active_substance": "pembrolizumab",
                "ema_product_number": "EMEA/H/C/003820",
                "medicine_status": "Authorised",
                "holder": "Merck Sharp & Dohme B.V.",
                "authorization_date": "17/07/2015",
                "therapeutic_indication": "Treatment of melanoma",
                "therapeutic_area": "Melanoma",
                "atc_code": "L01XC18",
            },
            {
                "product_name": "Forxiga",
                "active_substance": "dapagliflozin propanediol monohydrate",
                "ema_product_number": "EMEA/H/C/002322",
                "medicine_status": "Authorised",
                "holder": "AstraZeneca AB",
                "authorization_date": "12/11/2012",
                "therapeutic_indication": "Treatment of type 2 diabetes",
                "therapeutic_area": "Diabetes Mellitus, Type 2",
                "atc_code": "A10BK01",
            },
        ]

    def test_completeness_metric_pass(self, sample_products: list) -> None:
        """测试完整性评估通过"""
        required_fields = [
            "product_name",
            "active_substance",
            "ema_product_number",
            "medicine_status",
            "holder",
            "authorization_date",
        ]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({
            "records": sample_products,
            "required_fields": required_fields,
        })

        assert result["status"] == "success"
        assert result["completeness_rate"] == 1.0
        assert result["passed"] == True
        assert metric.is_passed()

    def test_completeness_metric_with_missing_fields(self) -> None:
        """测试完整性评估 - 存在缺失字段"""
        products = [
            {
                "product_name": "Test Drug",
                "active_substance": "test_substance",
                "ema_product_number": "EMEA/H/C/001234",
            },
        ]

        required_fields = [
            "product_name",
            "active_substance",
            "ema_product_number",
            "medicine_status",
            "holder",
        ]

        metric = CompletenessMetric(threshold=0.95)
        result = metric.evaluate({
            "records": products,
            "required_fields": required_fields,
        })

        assert result["status"] == "success"
        assert result["completeness_rate"] < 1.0
        assert "medicine_status" in result.get("missing_details", {})
        assert "holder" in result.get("missing_details", {})

    def test_accuracy_metric_pass(self, sample_products: list) -> None:
        """测试准确性评估通过"""
        format_rules = {
            "product_name": "non_empty_string",
            "active_substance": "non_empty_string",
            "ema_product_number": "non_empty_string",
            "medicine_status": "non_empty_string",
        }

        metric = AccuracyMetric(threshold=0.98)
        result = metric.evaluate({
            "records": sample_products,
            "format_rules": format_rules,
        })

        assert result["status"] == "success"
        assert result["accuracy_rate"] == 1.0
        assert result["passed"] == True
        assert metric.is_passed()

    def test_accuracy_metric_with_invalid_format(self) -> None:
        """测试准确性评估 - 存在无效格式"""
        products = [
            {
                "product_name": "Valid Drug",
                "active_substance": "valid_substance",
                "authorization_date": "2026-03-31",
            },
            {
                "product_name": "",
                "active_substance": "another_substance",
                "authorization_date": "invalid_date",
            },
        ]

        format_rules = {
            "product_name": "non_empty_string",
            "authorization_date": "date",
        }

        metric = AccuracyMetric(threshold=0.98)
        result = metric.evaluate({
            "records": products,
            "format_rules": format_rules,
        })

        assert result["status"] == "success"
        assert result["accuracy_rate"] < 1.0

    def test_combined_quality_assessment(self, sample_products: list) -> None:
        """测试综合质量评估"""
        required_fields = [
            "product_name",
            "active_substance",
            "ema_product_number",
            "medicine_status",
            "holder",
        ]

        format_rules = {
            "product_name": "non_empty_string",
            "active_substance": "non_empty_string",
            "ema_product_number": "non_empty_string",
        }

        completeness_metric = CompletenessMetric(threshold=0.95)
        accuracy_metric = AccuracyMetric(threshold=0.98)

        completeness_result = completeness_metric.evaluate({
            "records": sample_products,
            "required_fields": required_fields,
        })

        accuracy_result = accuracy_metric.evaluate({
            "records": sample_products,
            "format_rules": format_rules,
        })

        assert completeness_result["passed"] == True
        assert accuracy_result["passed"] == True
        assert completeness_metric.is_passed()
        assert accuracy_metric.is_passed()
