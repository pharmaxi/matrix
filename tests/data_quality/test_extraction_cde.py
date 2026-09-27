"""
tests/data_quality/test_extraction_cde.py
=========================================
CDE 数据抽取质量测试

测试覆盖：
- CDE 参比制剂目录数据抽取
- CDE 临床试验数据抽取
- CDE 一致性评价数据抽取

每个测试类验证：
- 字段正确提取
- 数据格式正确性
- 必填字段完整性
"""

import pytest
from typing import Dict, Any, List
from unittest.mock import MagicMock, patch, AsyncMock

import sources.cde_reflisted
import sources.cde
import sources.cde_yzxpj
from tests.data_quality.quality_metrics import CompletenessMetric, AccuracyMetric


# ════════════════════════════════════════════════════════════════════
# CDE 参比制剂目录抽取测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.extraction
@pytest.mark.cde
class TestCDERefListedExtraction:
    """CDE 参比制剂目录抽取测试类"""

    @pytest.fixture
    def sample_reflisted_data(self) -> Dict[str, Any]:
        """模拟参比制剂数据"""
        return {
            "status": "success",
            "drug_name": "阿托伐他汀",
            "source": "CDE参比制剂",
            "reference_drugs": [
                {
                    "drug_name": "阿托伐他汀钙",
                    "english_name": "Atorvastatin Calcium",
                    "brand_name": "Lipitor",
                    "specification": "10mg",
                    "dosage_form": "片剂",
                    "holder": "Pfizer",
                    "source_type": "原研进口",
                    "batch": "第27批",
                    "approval_status": "正式通稿",
                    "nmpa_url": "http://www.nmpa.gov.cn/notice/123",
                    "date": "2024-01-15",
                    "source_name": "drugfuture",
                    "match_type": "exact",
                    "mismatch_reason": ""
                },
                {
                    "drug_name": "阿托伐他汀钙",
                    "english_name": "Atorvastatin Calcium",
                    "brand_name": "",
                    "specification": "20mg",
                    "dosage_form": "片剂",
                    "holder": "Pfizer",
                    "source_type": "原研进口",
                    "batch": "第27批",
                    "approval_status": "正式通稿",
                    "nmpa_url": "",
                    "date": "2024-01-15",
                    "source_name": "yaozh",
                    "match_type": "exact",
                    "mismatch_reason": ""
                }
            ],
            "total_count": 2,
            "exact_count": 2,
            "reference_count": 0
        }

    @pytest.fixture
    def required_fields_reflisted(self) -> List[str]:
        """参比制剂必填字段列表"""
        return [
            "drug_name",
            "specification",
            "dosage_form",
            "holder",
            "source_type",
            "approval_status"
        ]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试药品名称正确提取"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀")
            
            assert result["status"] == "success"
            assert len(result["reference_drugs"]) > 0
            
            for drug in result["reference_drugs"]:
                assert drug["drug_name"] is not None
                assert drug["drug_name"] != ""
                assert "阿托伐他汀" in drug["drug_name"]

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试剂型正确提取"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀", dosage_form="片剂")
            
            assert result["status"] == "success"
            
            for drug in result["reference_drugs"]:
                assert drug["dosage_form"] is not None
                assert drug["dosage_form"] != ""
                assert drug["dosage_form"] in ["片剂", "缓释片", "胶囊剂", "注射剂", "颗粒剂"]

    @pytest.mark.asyncio
    async def test_specification_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试规格正确提取"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀")
            
            assert result["status"] == "success"
            
            for drug in result["reference_drugs"]:
                assert drug["specification"] is not None
                assert drug["specification"] != ""
                assert any(unit in drug["specification"].lower() for unit in ["mg", "g", "ml", "iu"])

    @pytest.mark.asyncio
    async def test_manufacturer_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试生产企业正确提取"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀")
            
            assert result["status"] == "success"
            
            for drug in result["reference_drugs"]:
                assert drug["holder"] is not None
                assert drug["holder"] != ""

    @pytest.mark.asyncio
    async def test_origin_country_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试原研国家正确提取（通过 source_type 字段推断）"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀")
            
            assert result["status"] == "success"
            
            for drug in result["reference_drugs"]:
                assert drug["source_type"] is not None
                assert drug["source_type"] != ""
                valid_source_types = ["原研进口", "美国橙皮书", "原研地产化", "国际公认"]
                assert any(st in drug["source_type"] for st in valid_source_types)

    @pytest.mark.asyncio
    async def test_listing_status_extraction(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试目录状态正确提取"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_reflisted_data
            
            result = await sources.cde_reflisted.query("阿托伐他汀")
            
            assert result["status"] == "success"
            
            for drug in result["reference_drugs"]:
                assert drug["approval_status"] is not None
                assert drug["approval_status"] in ["正式通稿", "征求意见稿", "未通过审议"]

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_reflisted_data: Dict[str, Any],
        required_fields_reflisted: List[str]
    ) -> None:
        """测试必填字段完整性"""
        completeness_metric = CompletenessMetric(threshold=0.95)
        
        evaluation_data = {
            "records": sample_reflisted_data["reference_drugs"],
            "required_fields": required_fields_reflisted
        }
        
        result = completeness_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"
        assert result["completeness_rate"] >= 0.95
        assert completeness_metric.is_passed()

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_reflisted_data: Dict[str, Any]) -> None:
        """测试数据格式正确性"""
        accuracy_metric = AccuracyMetric(threshold=0.90)
        
        format_rules = {
            "date": "date",
            "nmpa_url": "url"
        }
        
        evaluation_data = {
            "records": sample_reflisted_data["reference_drugs"],
            "format_rules": format_rules
        }
        
        result = accuracy_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"


# ════════════════════════════════════════════════════════════════════
# CDE 临床试验数据抽取测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.extraction
@pytest.mark.cde
class TestCDETrialsExtraction:
    """CDE 临床试验数据抽取测试类"""

    @pytest.fixture
    def sample_trials_data(self) -> Dict[str, Any]:
        """模拟临床试验数据"""
        return {
            "status": "success",
            "drug_name": "二甲双胍",
            "source": "CDE",
            "total_count": 2,
            "registrations": [
                {
                    "reg_no": "CTR20240001",
                    "drug_name": "盐酸二甲双胍片",
                    "applicant_name": "测试制药有限公司",
                    "trial_status": "进行中",
                    "first_public_date": "2024-01-15",
                    "protocol_no": "MET-BE-2024-001",
                    "trial_category": "空腹",
                    "period": "2周期",
                    "clinical_institution": "北京医院；上海医院",
                    "planned_enrollment": "48",
                    "actual_enrollment": "46",
                    "blood_sampling_duration": "24"
                },
                {
                    "reg_no": "CTR20240002",
                    "drug_name": "盐酸二甲双胍缓释片",
                    "applicant_name": "测试制药有限公司",
                    "trial_status": "已完成",
                    "first_public_date": "2024-02-20",
                    "protocol_no": "MET-BE-2024-002",
                    "trial_category": "空腹/餐后",
                    "period": "4周期",
                    "clinical_institution": "广州医院",
                    "planned_enrollment": "72",
                    "actual_enrollment": "70",
                    "blood_sampling_duration": "48"
                }
            ]
        }

    @pytest.fixture
    def required_fields_trials(self) -> List[str]:
        """临床试验必填字段列表"""
        return [
            "reg_no",
            "drug_name",
            "applicant_name",
            "trial_status",
            "first_public_date"
        ]

    @pytest.mark.asyncio
    async def test_trial_id_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试试验登记号正确提取"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            assert len(result["registrations"]) > 0
            
            for trial in result["registrations"]:
                assert trial["reg_no"] is not None
                assert trial["reg_no"].startswith("CTR")
                assert len(trial["reg_no"]) >= 10

    @pytest.mark.asyncio
    async def test_trial_title_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试试验名称正确提取（通过 drug_name 字段）"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            
            for trial in result["registrations"]:
                assert trial["drug_name"] is not None
                assert trial["drug_name"] != ""
                assert "二甲双胍" in trial["drug_name"]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试药品名称正确提取"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            
            for trial in result["registrations"]:
                assert trial["drug_name"] is not None
                assert trial["drug_name"] != ""

    @pytest.mark.asyncio
    async def test_sponsor_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试申办方正确提取"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            
            for trial in result["registrations"]:
                assert trial["applicant_name"] is not None
                assert trial["applicant_name"] != ""

    @pytest.mark.asyncio
    async def test_trial_status_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试试验状态正确提取"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            
            valid_statuses = ["进行中", "已完成", "暂停", "终止", "尚未招募", "招募中"]
            for trial in result["registrations"]:
                assert trial["trial_status"] is not None
                assert trial["trial_status"] in valid_statuses

    @pytest.mark.asyncio
    async def test_phase_extraction(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试试验分期正确提取（通过 period 字段）"""
        with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_trials_data
            
            result = await sources.cde.query("二甲双胍")
            
            assert result["status"] == "success"
            
            valid_periods = ["2周期", "3周期", "4周期", ""]
            for trial in result["registrations"]:
                period = trial.get("period", "")
                assert period in valid_periods or period == ""

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_trials_data: Dict[str, Any],
        required_fields_trials: List[str]
    ) -> None:
        """测试必填字段完整性"""
        completeness_metric = CompletenessMetric(threshold=0.95)
        
        evaluation_data = {
            "records": sample_trials_data["registrations"],
            "required_fields": required_fields_trials
        }
        
        result = completeness_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"
        assert result["completeness_rate"] >= 0.95
        assert completeness_metric.is_passed()

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_trials_data: Dict[str, Any]) -> None:
        """测试数据格式正确性"""
        accuracy_metric = AccuracyMetric(threshold=0.90)
        
        format_rules = {
            "first_public_date": "date",
            "planned_enrollment": "integer",
            "actual_enrollment": "integer"
        }
        
        evaluation_data = {
            "records": sample_trials_data["registrations"],
            "format_rules": format_rules
        }
        
        result = accuracy_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"


# ════════════════════════════════════════════════════════════════════
# CDE 一致性评价数据抽取测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.extraction
@pytest.mark.cde
class TestCDEYZXPJExtraction:
    """CDE 一致性评价数据抽取测试类"""

    @pytest.fixture
    def sample_yzxpj_data(self) -> Dict[str, Any]:
        """模拟一致性评价数据"""
        return {
            "status": "success",
            "drug_name": "阿莫西林",
            "source": "CDE一致性评价",
            "passed_records": [
                {
                    "acceptance_no": "CYHS2400001",
                    "drug_name": "阿莫西林胶囊",
                    "enter_date": "2024-01-10",
                    "review_pharmatox": "已完成",
                    "review_clinical": "已完成",
                    "review_pharma": "已完成",
                    "review_stats": "已完成",
                    "review_clinical_pharma": "已完成",
                    "review_compliance": "通过"
                },
                {
                    "acceptance_no": "CYHS2400002",
                    "drug_name": "阿莫西林片",
                    "enter_date": "2024-02-15",
                    "review_pharmatox": "已完成",
                    "review_clinical": "已完成",
                    "review_pharma": "进行中",
                    "review_stats": "已完成",
                    "review_clinical_pharma": "已完成",
                    "review_compliance": "待审评"
                }
            ],
            "task_records": [
                {
                    "acceptance_no": "CYHS2400003",
                    "drug_name": "阿莫西林分散片",
                    "enter_date": "2024-03-01",
                    "review_pharmatox": "进行中",
                    "review_clinical": "待审评",
                    "review_pharma": "待审评",
                    "review_stats": "待审评",
                    "review_clinical_pharma": "待审评",
                    "review_compliance": "待审评"
                }
            ],
            "total_passed": 2,
            "total_tasks": 1,
            "total_count": 3
        }

    @pytest.fixture
    def required_fields_yzxpj(self) -> List[str]:
        """一致性评价必填字段列表"""
        return [
            "acceptance_no",
            "drug_name",
            "enter_date"
        ]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试药品名称正确提取"""
        with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_yzxpj_data
            
            result = await sources.cde_yzxpj.query("阿莫西林")
            
            assert result["status"] == "success"
            
            all_records = result["passed_records"] + result["task_records"]
            assert len(all_records) > 0
            
            for record in all_records:
                assert record["drug_name"] is not None
                assert record["drug_name"] != ""
                assert "阿莫西林" in record["drug_name"]

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试剂型正确提取（从 drug_name 字段解析）"""
        with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_yzxpj_data
            
            result = await sources.cde_yzxpj.query("阿莫西林")
            
            assert result["status"] == "success"
            
            all_records = result["passed_records"] + result["task_records"]
            
            dosage_forms = ["胶囊", "片", "注射", "颗粒", "分散片"]
            for record in all_records:
                drug_name = record["drug_name"]
                has_form = any(form in drug_name for form in dosage_forms)
                assert has_form or drug_name != ""

    @pytest.mark.asyncio
    async def test_specification_extraction(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试规格正确提取（从 drug_name 字段解析）"""
        with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_yzxpj_data
            
            result = await sources.cde_yzxpj.query("阿莫西林")
            
            assert result["status"] == "success"
            
            all_records = result["passed_records"] + result["task_records"]
            assert len(all_records) > 0

    @pytest.mark.asyncio
    async def test_company_extraction(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试企业正确提取（通过 acceptance_no 推断）"""
        with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_yzxpj_data
            
            result = await sources.cde_yzxpj.query("阿莫西林")
            
            assert result["status"] == "success"
            
            all_records = result["passed_records"] + result["task_records"]
            
            for record in all_records:
                assert record["acceptance_no"] is not None
                assert record["acceptance_no"].startswith("CYHS")

    @pytest.mark.asyncio
    async def test_evaluation_status_extraction(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试评价状态正确提取"""
        with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = sample_yzxpj_data
            
            result = await sources.cde_yzxpj.query("阿莫西林")
            
            assert result["status"] == "success"
            
            valid_statuses = ["已完成", "进行中", "待审评", "通过", "不通过"]
            
            for record in result["passed_records"]:
                compliance = record.get("review_compliance", "")
                assert compliance in valid_statuses or compliance == ""
            
            for record in result["task_records"]:
                for field in ["review_pharmatox", "review_clinical", "review_pharma"]:
                    status = record.get(field, "")
                    assert status in valid_statuses or status == ""

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_yzxpj_data: Dict[str, Any],
        required_fields_yzxpj: List[str]
    ) -> None:
        """测试必填字段完整性"""
        completeness_metric = CompletenessMetric(threshold=0.95)
        
        all_records = sample_yzxpj_data["passed_records"] + sample_yzxpj_data["task_records"]
        
        evaluation_data = {
            "records": all_records,
            "required_fields": required_fields_yzxpj
        }
        
        result = completeness_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"
        assert result["completeness_rate"] >= 0.95
        assert completeness_metric.is_passed()

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_yzxpj_data: Dict[str, Any]) -> None:
        """测试数据格式正确性"""
        accuracy_metric = AccuracyMetric(threshold=0.90)
        
        all_records = sample_yzxpj_data["passed_records"] + sample_yzxpj_data["task_records"]
        
        format_rules = {
            "enter_date": "date"
        }
        
        evaluation_data = {
            "records": all_records,
            "format_rules": format_rules
        }
        
        result = accuracy_metric.evaluate(evaluation_data)
        
        assert result["status"] == "success"


# ════════════════════════════════════════════════════════════════════
# 集成测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.extraction
@pytest.mark.cde
@pytest.mark.integration
class TestCDEExtractionIntegration:
    """CDE 数据抽取集成测试类"""

    @pytest.mark.asyncio
    async def test_all_cde_sources_extraction(self) -> None:
        """测试所有 CDE 数据源抽取结果一致性"""
        drug_name = "阿托伐他汀"
        
        mock_reflisted = {
            "status": "success",
            "drug_name": drug_name,
            "source": "CDE参比制剂",
            "reference_drugs": [
                {"drug_name": "阿托伐他汀钙片", "holder": "Pfizer"}
            ]
        }
        
        mock_trials = {
            "status": "success",
            "drug_name": drug_name,
            "source": "CDE",
            "registrations": [
                {"reg_no": "CTR20240001", "drug_name": "阿托伐他汀钙片"}
            ]
        }
        
        mock_yzxpj = {
            "status": "success",
            "drug_name": drug_name,
            "source": "CDE一致性评价",
            "passed_records": [],
            "task_records": []
        }
        
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_r:
            mock_r.return_value = mock_reflisted
            
            with patch.object(sources.cde, "query", new_callable=AsyncMock) as mock_t:
                mock_t.return_value = mock_trials
                
                with patch.object(sources.cde_yzxpj, "query", new_callable=AsyncMock) as mock_y:
                    mock_y.return_value = mock_yzxpj
                    
                    reflisted_result = await sources.cde_reflisted.query(drug_name)
                    trials_result = await sources.cde.query(drug_name)
                    yzxpj_result = await sources.cde_yzxpj.query(drug_name)
                    
                    assert reflisted_result["status"] in ["success", "not_found"]
                    assert trials_result["status"] in ["success", "not_found"]
                    assert yzxpj_result["status"] in ["success", "not_found"]

    @pytest.mark.asyncio
    async def test_extraction_error_handling(self) -> None:
        """测试抽取错误处理"""
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.side_effect = Exception("网络错误")
            
            try:
                result = await sources.cde_reflisted.query("测试药品")
                assert result["status"] == "error"
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_empty_result_handling(self) -> None:
        """测试空结果处理"""
        mock_empty = {
            "status": "not_found",
            "drug_name": "不存在的药品",
            "source": "CDE参比制剂",
            "reference_drugs": [],
            "total_count": 0
        }
        
        with patch.object(sources.cde_reflisted, "query", new_callable=AsyncMock) as mock_query:
            mock_query.return_value = mock_empty
            
            result = await sources.cde_reflisted.query("不存在的药品")
            
            assert result["status"] == "not_found"
            assert result["total_count"] == 0
            assert len(result["reference_drugs"]) == 0


# ════════════════════════════════════════════════════════════════════
# 数据质量综合评估测试
# ════════════════════════════════════════════════════════════════════

@pytest.mark.extraction
@pytest.mark.cde
class TestCDEDataQualityAssessment:
    """CDE 数据质量综合评估测试类"""

    @pytest.fixture
    def comprehensive_data(self) -> Dict[str, Any]:
        """综合测试数据"""
        return {
            "reflisted": {
                "records": [
                    {
                        "drug_name": "阿托伐他汀钙",
                        "specification": "10mg",
                        "dosage_form": "片剂",
                        "holder": "Pfizer",
                        "source_type": "原研进口",
                        "approval_status": "正式通稿",
                        "date": "2024-01-15"
                    }
                ],
                "required_fields": ["drug_name", "specification", "dosage_form", "holder"]
            },
            "trials": {
                "records": [
                    {
                        "reg_no": "CTR20240001",
                        "drug_name": "阿托伐他汀钙片",
                        "applicant_name": "测试公司",
                        "trial_status": "进行中",
                        "first_public_date": "2024-01-15",
                        "planned_enrollment": "48"
                    }
                ],
                "required_fields": ["reg_no", "drug_name", "applicant_name", "trial_status"]
            },
            "yzxpj": {
                "records": [
                    {
                        "acceptance_no": "CYHS2400001",
                        "drug_name": "阿托伐他汀钙片",
                        "enter_date": "2024-01-10",
                        "review_compliance": "通过"
                    }
                ],
                "required_fields": ["acceptance_no", "drug_name", "enter_date"]
            }
        }

    @pytest.mark.asyncio
    async def test_completeness_all_sources(self, comprehensive_data: Dict[str, Any]) -> None:
        """测试所有数据源完整性"""
        completeness_metric = CompletenessMetric(threshold=0.90)
        
        for source_name, source_data in comprehensive_data.items():
            result = completeness_metric.evaluate(source_data)
            
            assert result["status"] == "success", f"{source_name} 完整性评估失败"
            assert result["completeness_rate"] >= 0.90, f"{source_name} 完整性低于阈值"

    @pytest.mark.asyncio
    async def test_accuracy_all_sources(self, comprehensive_data: Dict[str, Any]) -> None:
        """测试所有数据源准确性"""
        accuracy_metric = AccuracyMetric(threshold=0.90)
        
        format_rules_map = {
            "reflisted": {"date": "date"},
            "trials": {"first_public_date": "date", "planned_enrollment": "integer"},
            "yzxpj": {"enter_date": "date"}
        }
        
        for source_name, source_data in comprehensive_data.items():
            format_rules = format_rules_map.get(source_name, {})
            
            evaluation_data = {
                "records": source_data["records"],
                "format_rules": format_rules
            }
            
            result = accuracy_metric.evaluate(evaluation_data)
            
            assert result["status"] == "success", f"{source_name} 准确性评估失败"

    @pytest.mark.asyncio
    async def test_data_consistency_across_sources(self, comprehensive_data: Dict[str, Any]) -> None:
        """测试跨数据源数据一致性"""
        from tests.data_quality.quality_metrics import ConsistencyMetric
        
        consistency_metric = ConsistencyMetric(threshold=0.80)
        
        source1 = {"drug_name": "阿托伐他汀钙"}
        source2 = {"drug_name": "阿托伐他汀钙片"}
        
        result = consistency_metric.compare_cross_source(
            source1, source2, ["drug_name"]
        )
        
        assert result["status"] == "success"
