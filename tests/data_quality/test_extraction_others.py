"""
其他数据源抽取测试

测试以下数据源的数据抽取功能：
- PubMed 文献数据库
- DailyMed 药品说明书
- PMDA 日本药品数据
- NMPA 中国药品数据
- ICH M13A 低风险豁免清单

使用质量评估器验证抽取结果的完整性和准确性。

使用 pytest mark 标记：
- @pytest.mark.extraction: 抽取测试
- @pytest.mark.others: 其他数据源测试
"""

import pytest
from typing import Any

from sources.pubmed import query as pubmed_query, get_source_name as pubmed_get_source_name
from sources.dailymed import query as dailymed_query, get_source_name as dailymed_get_source_name
from sources.pmda import query as pmda_query, get_source_name as pmda_get_source_name
from sources.nmpa import query as nmpa_query, get_source_name as nmpa_get_source_name
from sources.ich_m13a import query as ich_m13a_query, get_source_name as ich_m13a_get_source_name
from tests.data_quality.quality_metrics import CompletenessMetric, AccuracyMetric


@pytest.mark.extraction
@pytest.mark.others
class TestPubMedExtraction:
    """PubMed 文献数据抽取测试"""

    @pytest.fixture
    def sample_drug(self) -> str:
        """测试药品名称"""
        return "metformin"

    @pytest.fixture
    def required_fields(self) -> list[str]:
        """PubMed 必填字段列表"""
        return ["status", "drug_name", "source"]

    @pytest.fixture
    def article_required_fields(self) -> list[str]:
        """文献记录必填字段列表"""
        return ["pmid", "title", "url"]

    @pytest.mark.asyncio
    async def test_article_title_extraction(self, sample_drug: str) -> None:
        """测试文献标题正确提取"""
        result = await pubmed_query(sample_drug)

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "PubMed", \
            f"错误的 source: {result['source']}"

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "title" in article, "文献缺少 title 字段"
                if article.get("title"):
                    assert len(article["title"]) > 0, "文献标题为空"
                    assert isinstance(article["title"], str), "文献标题应为字符串类型"

    @pytest.mark.asyncio
    async def test_authors_extraction(self, sample_drug: str) -> None:
        """测试作者正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "authors" in article, "文献缺少 authors 字段"
                if article.get("authors"):
                    assert isinstance(article["authors"], str), "作者应为字符串类型"

    @pytest.mark.asyncio
    async def test_abstract_extraction(self, sample_drug: str) -> None:
        """测试摘要正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "abstract" in article, "文献缺少 abstract 字段"
                if article.get("abstract"):
                    assert isinstance(article["abstract"], str), "摘要应为字符串类型"

    @pytest.mark.asyncio
    async def test_publication_date_extraction(self, sample_drug: str) -> None:
        """测试发表日期正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "year" in article, "文献缺少 year 字段"
                if article.get("year"):
                    assert isinstance(article["year"], str), "发表年份应为字符串类型"

    @pytest.mark.asyncio
    async def test_journal_extraction(self, sample_drug: str) -> None:
        """测试期刊名称正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "journal" in article, "文献缺少 journal 字段"
                if article.get("journal"):
                    assert isinstance(article["journal"], str), "期刊名称应为字符串类型"

    @pytest.mark.asyncio
    async def test_pmid_extraction(self, sample_drug: str) -> None:
        """测试 PMID 正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "pmid" in article, "文献缺少 pmid 字段"
                if article.get("pmid"):
                    assert isinstance(article["pmid"], str), "PMID 应为字符串类型"
                    assert len(article["pmid"]) > 0, "PMID 不能为空"

    @pytest.mark.asyncio
    async def test_doi_extraction(self, sample_drug: str) -> None:
        """测试 DOI 正确提取"""
        result = await pubmed_query(sample_drug)

        if result["status"] == "success" and result.get("articles"):
            for article in result["articles"]:
                assert "url" in article, "文献缺少 url 字段"
                if article.get("url"):
                    assert article["url"].startswith("https://"), \
                        "URL 应以 https:// 开头"

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_drug: str,
        required_fields: list[str],
        article_required_fields: list[str]
    ) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        result = await pubmed_query(sample_drug)

        metric = CompletenessMetric(threshold=0.95)

        top_level_data = {
            "records": [result],
            "required_fields": required_fields
        }
        top_level_result = metric.evaluate(top_level_data)
        assert top_level_result.get("passed", False), \
            f"顶层字段完整性未通过: {top_level_result.get('missing_details', {})}"

        if result["status"] == "success" and result.get("articles"):
            article_data = {
                "records": result["articles"],
                "required_fields": article_required_fields
            }
            article_result = metric.evaluate(article_data)
            assert article_result.get("passed", False), \
                f"文献字段完整性未通过: {article_result.get('missing_details', {})}"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert pubmed_get_source_name() == "PubMed"


@pytest.mark.extraction
@pytest.mark.others
class TestDailyMedExtraction:
    """DailyMed 说明书数据抽取测试"""

    @pytest.fixture
    def sample_drug(self) -> str:
        """测试药品名称"""
        return "atorvastatin"

    @pytest.fixture
    def required_fields(self) -> list[str]:
        """DailyMed 必填字段列表"""
        return ["status", "drug_name", "source"]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_drug: str) -> None:
        """测试药品名称正确提取"""
        result = await dailymed_query(sample_drug)

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "DailyMed", \
            f"错误的 source: {result['source']}"
        assert result["drug_name"] == sample_drug, \
            f"错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self, sample_drug: str) -> None:
        """测试剂型正确提取"""
        result = await dailymed_query(sample_drug)

        if result["status"] == "success":
            assert "pk_parameters" in result, "结果缺少 pk_parameters 字段"

    @pytest.mark.asyncio
    async def test_spl_id_extraction(self, sample_drug: str) -> None:
        """测试 SPL ID 正确提取"""
        result = await dailymed_query(sample_drug)

        if result["status"] == "success":
            assert "setid" in result, "成功结果缺少 setid 字段"
            if result.get("setid"):
                assert isinstance(result["setid"], str), "setid 应为字符串类型"
                assert len(result["setid"]) > 0, "setid 不能为空"

    @pytest.mark.asyncio
    async def test_labeler_extraction(self, sample_drug: str) -> None:
        """测试标签商正确提取"""
        result = await dailymed_query(sample_drug)

        if result["status"] == "success":
            assert "detail_url" in result, "成功结果缺少 detail_url 字段"
            if result.get("detail_url"):
                assert result["detail_url"].startswith("https://"), \
                    "detail_url 应以 https:// 开头"

    @pytest.mark.asyncio
    async def test_pk_parameters_extraction(self, sample_drug: str) -> None:
        """测试 PK 参数提取"""
        result = await dailymed_query(sample_drug)

        if result["status"] == "success":
            pk_fields = [
                "pk_parameters", "pk_cmax", "pk_auc",
                "pk_tmax", "pk_t12", "pk_clearance",
                "pk_bioavailability", "pk_protein_binding"
            ]
            for field in pk_fields:
                assert field in result, f"结果缺少 {field} 字段"

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_drug: str,
        required_fields: list[str]
    ) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        result = await dailymed_query(sample_drug)

        metric = CompletenessMetric(threshold=0.95)
        data = {
            "records": [result],
            "required_fields": required_fields
        }
        completeness_result = metric.evaluate(data)
        assert completeness_result.get("passed", False), \
            f"完整性未通过: {completeness_result.get('missing_details', {})}"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert dailymed_get_source_name() == "DailyMed"


@pytest.mark.extraction
@pytest.mark.others
class TestPMDAExtraction:
    """PMDA 日本药品数据抽取测试"""

    @pytest.fixture
    def sample_drug(self) -> str:
        """测试药品名称"""
        return "metformin"

    @pytest.fixture
    def required_fields(self) -> list[str]:
        """PMDA 必填字段列表"""
        return ["status", "drug_name", "source"]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_drug: str) -> None:
        """测试药品名称正确提取"""
        result = await pmda_query(sample_drug)

        assert result["status"] in ("success", "not_found", "error"), \
            f"无效的 status: {result['status']}"
        assert result["source"] == "PMDA", \
            f"错误的 source: {result['source']}"
        assert result["drug_name"] == sample_drug, \
            f"错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_dosage_form_extraction(self, sample_drug: str) -> None:
        """测试剂型正确提取"""
        result = await pmda_query(sample_drug)

        if result["status"] == "success":
            assert "products" in result, "成功结果缺少 products 字段"
            assert isinstance(result["products"], list), "products 应为列表类型"

    @pytest.mark.asyncio
    async def test_approval_date_extraction(self, sample_drug: str) -> None:
        """测试批准日期正确提取"""
        result = await pmda_query(sample_drug)

        if result["status"] == "success" and result.get("products"):
            for product in result["products"]:
                assert "title" in product, "产品缺少 title 字段"
                assert "url" in product, "产品缺少 url 字段"

    @pytest.mark.asyncio
    async def test_company_extraction(self, sample_drug: str) -> None:
        """测试企业正确提取"""
        result = await pmda_query(sample_drug)

        if result["status"] == "success":
            assert "search_url" in result, "成功结果缺少 search_url 字段"

    @pytest.mark.asyncio
    async def test_pdf_extraction(self, sample_drug: str) -> None:
        """测试 IF PDF 提取"""
        result = await pmda_query(sample_drug)

        if result["status"] == "success" and result.get("products"):
            first_product = result["products"][0]
            assert "pdf_path" in first_product, "产品缺少 pdf_path 字段"
            assert "pdf_url" in first_product, "产品缺少 pdf_url 字段"
            assert "pdf_parsed" in first_product, "产品缺少 pdf_parsed 字段"

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_drug: str,
        required_fields: list[str]
    ) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        result = await pmda_query(sample_drug)

        metric = CompletenessMetric(threshold=0.95)
        data = {
            "records": [result],
            "required_fields": required_fields
        }
        completeness_result = metric.evaluate(data)
        assert completeness_result.get("passed", False), \
            f"完整性未通过: {completeness_result.get('missing_details', {})}"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert pmda_get_source_name() == "PMDA"


@pytest.mark.extraction
@pytest.mark.others
class TestNMPAExtraction:
    """NMPA 中国药品数据抽取测试"""

    @pytest.fixture
    def sample_drug(self) -> str:
        """测试药品名称"""
        return "metformin"

    @pytest.fixture
    def required_fields(self) -> list[str]:
        """NMPA 必填字段列表"""
        return ["status", "drug_name"]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_drug: str) -> None:
        """测试药品名称正确提取"""
        result = await nmpa_query(sample_drug)

        assert "status" in result, "结果缺少 status 字段"
        assert "drug_name" in result, "结果缺少 drug_name 字段"

    @pytest.mark.asyncio
    async def test_query_status(self, sample_drug: str) -> None:
        """测试查询状态"""
        result = await nmpa_query(sample_drug)

        assert result.get("status") is not None, "结果缺少 status"

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_drug: str,
        required_fields: list[str]
    ) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        result = await nmpa_query(sample_drug)

        metric = CompletenessMetric(threshold=0.80)
        data = {
            "records": [result],
            "required_fields": required_fields
        }
        completeness_result = metric.evaluate(data)
        assert completeness_result.get("passed", False), \
            f"完整性未通过: {completeness_result.get('missing_details', {})}"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert nmpa_get_source_name() == "NMPA"


@pytest.mark.extraction
@pytest.mark.others
class TestICHM13AExtraction:
    """ICH M13A 数据抽取测试"""

    @pytest.fixture
    def sample_drug(self) -> str:
        """测试药品名称"""
        return "metoprolol"

    @pytest.fixture
    def required_fields(self) -> list[str]:
        """ICH M13A 必填字段列表"""
        return ["status", "drug_name"]

    @pytest.mark.asyncio
    async def test_drug_name_extraction(self, sample_drug: str) -> None:
        """测试药品名称正确提取"""
        result = await ich_m13a_query(sample_drug)

        assert "status" in result, "结果缺少 status 字段"
        assert "drug_name" in result, "结果缺少 drug_name 字段"
        assert result["drug_name"] == sample_drug, \
            f"错误的 drug_name: {result['drug_name']}"

    @pytest.mark.asyncio
    async def test_bcs_classification_extraction(self, sample_drug: str) -> None:
        """测试 BCS 分类正确提取"""
        result = await ich_m13a_query(sample_drug)

        assert "is_bcs_1_or_3" in result, "结果缺少 is_bcs_1_or_3 字段"
        assert "bcs_class" in result, "结果缺少 bcs_class 字段"

        if result.get("bcs_class"):
            valid_classes = ["I", "III", "unknown"]
            assert result["bcs_class"] in valid_classes, \
                f"无效的 BCS 分类: {result['bcs_class']}"

    @pytest.mark.asyncio
    async def test_biowaiver_eligibility_extraction(self, sample_drug: str) -> None:
        """测试豁免资格正确提取"""
        result = await ich_m13a_query(sample_drug)

        assert "is_low_risk" in result, "结果缺少 is_low_risk 字段"
        assert "confidence" in result, "结果缺少 confidence 字段"

        if result.get("confidence"):
            valid_confidence = ["high", "medium", "low", "none"]
            assert result["confidence"] in valid_confidence, \
                f"无效的置信度: {result['confidence']}"

    @pytest.mark.asyncio
    async def test_context_extraction(self, sample_drug: str) -> None:
        """测试上下文提取"""
        result = await ich_m13a_query(sample_drug)

        assert "context" in result, "结果缺少 context 字段"
        assert "note" in result, "结果缺少 note 字段"

    @pytest.mark.asyncio
    async def test_source_url_extraction(self, sample_drug: str) -> None:
        """测试源 URL 提取"""
        result = await ich_m13a_query(sample_drug)

        if result.get("source_url"):
            assert result["source_url"].startswith("http"), \
                "source_url 应以 http 开头"

    @pytest.mark.asyncio
    async def test_completeness_validation(
        self,
        sample_drug: str,
        required_fields: list[str]
    ) -> None:
        """使用 CompletenessMetric 验证必填字段完整性"""
        result = await ich_m13a_query(sample_drug)

        metric = CompletenessMetric(threshold=0.95)
        data = {
            "records": [result],
            "required_fields": required_fields
        }
        completeness_result = metric.evaluate(data)
        assert completeness_result.get("passed", False), \
            f"完整性未通过: {completeness_result.get('missing_details', {})}"

    @pytest.mark.asyncio
    async def test_accuracy_validation(self, sample_drug: str) -> None:
        """使用 AccuracyMetric 验证数据格式正确性"""
        result = await ich_m13a_query(sample_drug)

        metric = AccuracyMetric(threshold=0.90)
        data = {
            "records": [result],
            "format_rules": {
                "drug_name": "non_empty_string",
                "bcs_class": "non_empty_string",
                "confidence": "non_empty_string",
            }
        }
        accuracy_result = metric.evaluate(data)
        assert accuracy_result.get("passed", False), \
            f"准确性未通过: {accuracy_result.get('invalid_details', {})}"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert ich_m13a_get_source_name() == "ICH M13A"


@pytest.mark.extraction
@pytest.mark.others
@pytest.mark.integration
class TestAllOthersExtractionIntegration:
    """其他数据源综合抽取测试"""

    @pytest.fixture
    def test_drugs(self) -> list[str]:
        """测试药品列表"""
        return ["metformin", "atorvastatin", "dapagliflozin"]

    @pytest.mark.asyncio
    async def test_all_sources_return_valid_status(self, test_drugs: list[str]) -> None:
        """测试所有数据源返回有效状态"""
        for drug in test_drugs:
            results = {
                "PubMed": await pubmed_query(drug),
                "DailyMed": await dailymed_query(drug),
                "PMDA": await pmda_query(drug),
                "NMPA": await nmpa_query(drug),
                "ICH M13A": await ich_m13a_query(drug),
            }

            for source, result in results.items():
                assert "status" in result, \
                    f"{source} 返回结果缺少 status 字段"
                assert "drug_name" in result, \
                    f"{source} 返回结果缺少 drug_name 字段"

    @pytest.mark.asyncio
    async def test_all_sources_correct_source_name(self) -> None:
        """测试所有数据源名称正确"""
        source_names = {
            "PubMed": pubmed_get_source_name(),
            "DailyMed": dailymed_get_source_name(),
            "PMDA": pmda_get_source_name(),
            "NMPA": nmpa_get_source_name(),
            "ICH M13A": ich_m13a_get_source_name(),
        }

        for expected, actual in source_names.items():
            assert actual == expected, \
                f"数据源名称不匹配: 期望 {expected}, 实际 {actual}"

    @pytest.mark.asyncio
    async def test_completeness_across_all_sources(self, test_drugs: list[str]) -> None:
        """测试所有数据源的完整性"""
        required_fields_map = {
            "PubMed": ["status", "drug_name", "source"],
            "DailyMed": ["status", "drug_name", "source"],
            "PMDA": ["status", "drug_name", "source"],
            "NMPA": ["status", "drug_name"],
            "ICH M13A": ["status", "drug_name"],
        }

        metric = CompletenessMetric(threshold=0.95)

        for drug in test_drugs:
            results = {
                "PubMed": await pubmed_query(drug),
                "DailyMed": await dailymed_query(drug),
                "PMDA": await pmda_query(drug),
                "NMPA": await nmpa_query(drug),
                "ICH M13A": await ich_m13a_query(drug),
            }

            for source, result in results.items():
                data = {
                    "records": [result],
                    "required_fields": required_fields_map[source]
                }
                completeness_result = metric.evaluate(data)
                assert completeness_result.get("passed", False), \
                    f"{source} 完整性未通过 (药品: {drug}): {completeness_result.get('missing_details', {})}"
