"""
API 数据源连接测试

测试各数据源 API 的可连接性、响应时间和基本功能：
- FDA openFDA API
- EMA EPAR API
- DailyMed API
- PubMed API

使用 pytest mark 标记：
- @pytest.mark.api: API 测试
- @pytest.mark.connection: 连接测试
"""

import time
import pytest
import httpx
from unittest.mock import MagicMock, patch, AsyncMock

from sources.fda_drugs import query as fda_query, get_source_name as fda_get_source_name
from sources.ema import query as ema_query, get_source_name as ema_get_source_name
from sources.dailymed import query as dailymed_query, get_source_name as dailymed_get_source_name
from sources.pubmed import query as pubmed_query, get_source_name as pubmed_get_source_name


@pytest.mark.api
@pytest.mark.connection
class TestFDAOpenFDAConnection:
    """FDA openFDA API 连接测试"""

    FDA_API_BASE = "https://api.fda.gov/drug/label.json"

    @pytest.mark.asyncio
    async def test_api_connectivity(self) -> None:
        """测试 API 可连接性（返回 200）"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.FDA_API_BASE,
                params={"search": "openfda.generic_name:metformin", "limit": 1}
            )
            assert response.status_code == 200, f"FDA API 返回非 200 状态码: {response.status_code}"

    @pytest.mark.asyncio
    async def test_response_time(self) -> None:
        """测试响应时间 < 5秒"""
        start_time = time.time()
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.FDA_API_BASE,
                params={"search": "openfda.generic_name:metformin", "limit": 1}
            )
        elapsed_time = time.time() - start_time
        assert elapsed_time < 5.0, f"FDA API 响应时间过长: {elapsed_time:.2f}秒"
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_json_structure(self) -> None:
        """测试返回 JSON 结构有效"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.FDA_API_BASE,
                params={"search": "openfda.generic_name:metformin", "limit": 1}
            )
            data = response.json()
            assert "results" in data, "FDA API 响应缺少 'results' 字段"
            assert isinstance(data["results"], list), "'results' 应为列表类型"
            if data["results"]:
                result = data["results"][0]
                assert "openfda" in result or "pharmacokinetics" in result, "结果缺少关键字段"

    @pytest.mark.asyncio
    async def test_drug_search(self) -> None:
        """测试药品搜索功能"""
        result = await fda_query("metformin")
        assert result["status"] in ("success", "not_found", "error"), f"无效的 status: {result['status']}"
        assert result["source"] == "FDA", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "metformin", f"错误的 drug_name: {result['drug_name']}"

        if result["status"] == "success":
            assert "brand_name" in result, "成功结果缺少 brand_name"
            assert "generic_name" in result, "成功结果缺少 generic_name"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert fda_get_source_name() == "FDA"


@pytest.mark.api
@pytest.mark.connection
class TestEMAConnection:
    """EMA EPAR API 连接测试"""

    EMA_JSON_URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"

    @pytest.mark.asyncio
    async def test_api_connectivity(self) -> None:
        """测试 API 可连接性"""
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(self.EMA_JSON_URL)
            assert response.status_code == 200, f"EMA API 返回非 200 状态码: {response.status_code}"

    @pytest.mark.asyncio
    async def test_response_time(self) -> None:
        """测试响应时间"""
        start_time = time.time()
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(self.EMA_JSON_URL)
        elapsed_time = time.time() - start_time
        assert elapsed_time < 30.0, f"EMA API 响应时间过长: {elapsed_time:.2f}秒"
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_json_structure(self) -> None:
        """测试返回 JSON 结构有效"""
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(self.EMA_JSON_URL)
            data = response.json()
            assert "data" in data, "EMA API 响应缺少 'data' 字段"
            assert isinstance(data["data"], list), "'data' 应为列表类型"
            assert len(data["data"]) > 0, "EMA 数据库为空"

    @pytest.mark.asyncio
    async def test_product_search(self) -> None:
        """测试产品搜索功能"""
        result = await ema_query("dapagliflozin")
        assert result["status"] in ("success", "not_found", "error"), f"无效的 status: {result['status']}"
        assert result["source"] == "EMA", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "dapagliflozin", f"错误的 drug_name: {result['drug_name']}"

        if result["status"] == "success":
            assert "products" in result, "成功结果缺少 products"
            assert isinstance(result["products"], list), "products 应为列表类型"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert ema_get_source_name() == "EMA"


@pytest.mark.api
@pytest.mark.connection
class TestDailyMedConnection:
    """DailyMed API 连接测试"""

    DAILYMED_SEARCH_URL = "https://dailymed.nlm.nih.gov/dailymed/search.cfm"

    @pytest.mark.asyncio
    async def test_api_connectivity(self) -> None:
        """测试 API 可连接性"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(
                self.DAILYMED_SEARCH_URL,
                params={"search": "atorvastatin", "type": "brand"}
            )
            assert response.status_code == 200, f"DailyMed API 返回非 200 状态码: {response.status_code}"

    @pytest.mark.asyncio
    async def test_response_time(self) -> None:
        """测试响应时间"""
        start_time = time.time()
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(
                self.DAILYMED_SEARCH_URL,
                params={"search": "atorvastatin", "type": "brand"}
            )
        elapsed_time = time.time() - start_time
        assert elapsed_time < 10.0, f"DailyMed API 响应时间过长: {elapsed_time:.2f}秒"
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_spl_search(self) -> None:
        """测试 SPL 搜索功能"""
        result = await dailymed_query("atorvastatin")
        assert result["status"] in ("success", "not_found", "error"), f"无效的 status: {result['status']}"
        assert result["source"] == "DailyMed", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "atorvastatin", f"错误的 drug_name: {result['drug_name']}"

        if result["status"] == "success":
            assert "setid" in result, "成功结果缺少 setid"
            assert "detail_url" in result, "成功结果缺少 detail_url"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert dailymed_get_source_name() == "DailyMed"


@pytest.mark.api
@pytest.mark.connection
class TestPubMedConnection:
    """PubMed API 连接测试"""

    PUBMED_SEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"

    @pytest.mark.asyncio
    async def test_api_connectivity(self) -> None:
        """测试 API 可连接性"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.PUBMED_SEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": "metformin bioequivalence",
                    "retmax": 1,
                    "retmode": "json"
                }
            )
            assert response.status_code == 200, f"PubMed API 返回非 200 状态码: {response.status_code}"

    @pytest.mark.asyncio
    async def test_response_time(self) -> None:
        """测试响应时间"""
        start_time = time.time()
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.PUBMED_SEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": "metformin bioequivalence",
                    "retmax": 1,
                    "retmode": "json"
                }
            )
        elapsed_time = time.time() - start_time
        assert elapsed_time < 5.0, f"PubMed API 响应时间过长: {elapsed_time:.2f}秒"
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_json_structure(self) -> None:
        """测试返回 JSON 结构有效"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                self.PUBMED_SEARCH_URL,
                params={
                    "db": "pubmed",
                    "term": "metformin bioequivalence",
                    "retmax": 5,
                    "retmode": "json"
                }
            )
            data = response.json()
            assert "esearchresult" in data, "PubMed API 响应缺少 'esearchresult' 字段"
            assert "idlist" in data["esearchresult"], "'esearchresult' 缺少 'idlist' 字段"
            assert isinstance(data["esearchresult"]["idlist"], list), "'idlist' 应为列表类型"

    @pytest.mark.asyncio
    async def test_article_search(self) -> None:
        """测试文献搜索功能"""
        result = await pubmed_query("metformin")
        assert result["status"] in ("success", "not_found", "error"), f"无效的 status: {result['status']}"
        assert result["source"] == "PubMed", f"错误的 source: {result['source']}"
        assert result["drug_name"] == "metformin", f"错误的 drug_name: {result['drug_name']}"

        if result["status"] == "success":
            assert "articles" in result, "成功结果缺少 articles"
            assert "count" in result, "成功结果缺少 count"
            assert isinstance(result["articles"], list), "articles 应为列表类型"

            if result["articles"]:
                article = result["articles"][0]
                assert "pmid" in article, "文章缺少 pmid"
                assert "title" in article, "文章缺少 title"
                assert "url" in article, "文章缺少 url"

    @pytest.mark.asyncio
    async def test_get_source_name(self) -> None:
        """测试数据源名称"""
        assert pubmed_get_source_name() == "PubMed"


@pytest.mark.api
@pytest.mark.connection
@pytest.mark.integration
class TestAllAPIsConnectivity:
    """所有 API 综合连接测试"""

    @pytest.mark.asyncio
    async def test_all_apis_accessible(self) -> None:
        """测试所有 API 可访问"""
        apis = [
            ("FDA", "https://api.fda.gov/drug/label.json"),
            ("EMA", "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"),
            ("DailyMed", "https://dailymed.nlm.nih.gov/dailymed/search.cfm"),
            ("PubMed", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"),
        ]

        results = {}
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            for name, url in apis:
                try:
                    if name == "FDA":
                        response = await client.get(url, params={"search": "openfda.generic_name:metformin", "limit": 1})
                    elif name == "PubMed":
                        response = await client.get(url, params={"db": "pubmed", "term": "test", "retmax": 1, "retmode": "json"})
                    elif name == "DailyMed":
                        response = await client.get(url, params={"search": "test", "type": "brand"})
                    else:
                        response = await client.get(url)
                    results[name] = response.status_code == 200
                except Exception as e:
                    results[name] = False

        failed = [name for name, success in results.items() if not success]
        assert not failed, f"以下 API 连接失败: {', '.join(failed)}"

    @pytest.mark.asyncio
    async def test_all_sources_return_valid_status(self) -> None:
        """测试所有数据源返回有效状态"""
        test_drug = "metformin"

        results = {
            "FDA": await fda_query(test_drug),
            "EMA": await ema_query(test_drug),
            "DailyMed": await dailymed_query(test_drug),
            "PubMed": await pubmed_query(test_drug),
        }

        for source, result in results.items():
            assert result["status"] in ("success", "not_found", "error"), \
                f"{source} 返回无效 status: {result['status']}"
            assert result["source"] == source, \
                f"{source} 返回错误的 source: {result['source']}"
            assert result["drug_name"] == test_drug, \
                f"{source} 返回错误的 drug_name: {result['drug_name']}"
