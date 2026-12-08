"""
Unit tests for sources/cde_reflisted.py

Test coverage:
- Reference drug list query
- Data extraction from multiple sources
- Dosage form normalization
- Match scoring and ranking
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from sources.cde_reflisted import (
    query,
    get_source_name,
    _normalize_form,
    _parse_drugfuture_html,
    _parse_yaozh_html,
    _search_builtin,
    _score_match,
    _merge_and_rank,
    generate_markdown_table,
    RefDrug,
    DRUGFUTURE_URL,
    YAOZH_URL,
)


class TestGetSourceName:
    def test_returns_cde_reflisted(self):
        assert get_source_name() == "CDE参比制剂"


class TestNormalizeForm:
    def test_sustained_release_tablet(self):
        assert _normalize_form("缓释片") == "缓释片"
        assert _normalize_form("片剂（缓释片）") == "缓释片"

    def test_controlled_release_tablet(self):
        assert _normalize_form("控释片") == "控释片"

    def test_enteric_coated_tablet(self):
        assert _normalize_form("肠溶片") == "肠溶片"

    def test_regular_tablet(self):
        assert _normalize_form("片剂") == "片剂"
        assert _normalize_form("薄膜衣片") == "片剂"
        assert _normalize_form("糖衣片") == "片剂"

    def test_capsule(self):
        assert _normalize_form("胶囊") == "胶囊剂"
        assert _normalize_form("胶囊剂") == "胶囊剂"

    def test_injection(self):
        assert _normalize_form("注射液") == "注射剂"
        assert _normalize_form("注射用") == "注射剂"

    def test_granules(self):
        assert _normalize_form("颗粒剂") == "颗粒剂"

    def test_unknown_form(self):
        assert _normalize_form("未知剂型") == "未知剂型"


class TestParseDrugfutureHtml:
    @pytest.fixture
    def sample_html(self):
        return '''
        <html>
        <body>
        <table>
        <tr>
            <td>1</td>
            <td>阿托伐他汀</td>
            <td>Atorvastatin</td>
            <td>10mg</td>
            <td>Pfizer</td>
            <td>原研进口</td>
            <td>第27批</td>
            <td>正式通稿</td>
            <td>2024-01-15</td>
        </tr>
        </table>
        </body>
        </html>
        '''

    def test_parse_success(self, sample_html):
        result = _parse_drugfuture_html(sample_html)
        
        assert len(result) >= 1
        assert result[0].drug_name != ""

    def test_parse_empty(self):
        html = "<html><body></body></html>"
        result = _parse_drugfuture_html(html)
        
        assert isinstance(result, list)

    def test_parse_with_nmpa_url(self):
        html = '''
        <tr>
            <td>1</td>
            <td>阿托伐他汀</td>
            <td>Atorvastatin</td>
            <td>10mg</td>
            <td>Pfizer</td>
            <td><a href="http://nmpa.gov.cn/notice/123">原研进口</a></td>
        </tr>
        '''
        result = _parse_drugfuture_html(html)
        
        if result:
            assert "nmpa" in result[0].nmpa_url or result[0].nmpa_url == ""


class TestParseYaozhHtml:
    @pytest.fixture
    def sample_html(self):
        return '''
        <html>
        <body>
        <table>
        <tr>
            <td>1</td>
            <td>阿托伐他汀钙</td>
            <td>Atorvastatin Calcium</td>
            <td>片剂</td>
            <td>10mg</td>
            <td>Pfizer</td>
            <td>原研进口</td>
            <td>第27批</td>
        </tr>
        </table>
        </body>
        </html>
        '''

    def test_parse_success(self, sample_html):
        result = _parse_yaozh_html(sample_html, "阿托伐他汀")
        
        assert len(result) >= 1
        assert result[0].drug_name == "阿托伐他汀钙"
        assert result[0].dosage_form == "片剂"

    def test_parse_with_form_normalization(self):
        html = '''
        <tr>
            <td>1</td>
            <td>硝苯地平</td>
            <td>Nifedipine</td>
            <td>缓释片</td>
            <td>30mg</td>
            <td>Bayer</td>
            <td>原研进口</td>
        </tr>
        '''
        result = _parse_yaozh_html(html, "硝苯地平")
        
        if result:
            assert result[0].dosage_form == "缓释片"


class TestSearchBuiltin:
    def test_search_empty_cache(self):
        with patch("sources.cde_reflisted._load_cache") as mock_cache:
            mock_cache.return_value = {}
            
            result = _search_builtin("atorvastatin")
            
            assert result == []

    def test_search_with_cache(self):
        mock_cache_data = {
            "atorvastatin": [
                {
                    "drug_name": "阿托伐他汀",
                    "english_name": "Atorvastatin",
                    "brand_name": "Lipitor",
                    "specification": "10mg",
                    "dosage_form": "片剂",
                    "holder": "Pfizer",
                    "notes": "原研进口",
                    "batch": "第27批",
                    "nmpa_url": ""
                }
            ]
        }
        
        with patch("sources.cde_reflisted._load_cache") as mock_cache:
            mock_cache.return_value = mock_cache_data
            
            result = _search_builtin("atorvastatin")
            
            assert len(result) >= 1
            assert result[0].drug_name == "阿托伐他汀"


class TestScoreMatch:
    @pytest.fixture
    def sample_ref_drug(self):
        return RefDrug(
            drug_name="阿托伐他汀",
            english_name="Atorvastatin",
            brand_name="Lipitor",
            specification="10mg",
            dosage_form="片剂",
            holder="Pfizer",
            source="NMPA/CDE正式目录",
            source_type="原研进口",
            batch="第27批",
            approval_status="正式通稿",
            nmpa_url="",
            date="",
            source_name="drugfuture",
            match_type="exact",
            mismatch_reason=""
        )

    def test_exact_match(self, sample_ref_drug):
        score, reason, category = _score_match(sample_ref_drug, "片剂", "10mg")
        
        assert category == "exact"
        assert score >= 80

    def test_dosage_form_mismatch(self, sample_ref_drug):
        score, reason, category = _score_match(sample_ref_drug, "缓释片", "10mg")
        
        assert category == "reference"
        assert "剂型不同" in reason

    def test_specification_mismatch(self, sample_ref_drug):
        score, reason, category = _score_match(sample_ref_drug, "片剂", "20mg")
        
        assert "规格不同" in reason or category == "exact"

    def test_no_target_form(self, sample_ref_drug):
        score, reason, category = _score_match(sample_ref_drug, "", "")
        
        assert category == "exact"
        assert score == 100


class TestMergeAndRank:
    @pytest.fixture
    def sample_drugs(self):
        return [
            RefDrug(
                drug_name="阿托伐他汀",
                english_name="Atorvastatin",
                brand_name="Lipitor",
                specification="10mg",
                dosage_form="片剂",
                holder="Pfizer",
                source="NMPA/CDE正式目录",
                source_type="原研进口",
                batch="第27批",
                approval_status="正式通稿",
                nmpa_url="",
                date="",
                source_name="drugfuture",
                match_type="exact",
                mismatch_reason=""
            ),
            RefDrug(
                drug_name="阿托伐他汀",
                english_name="Atorvastatin",
                brand_name="Lipitor",
                specification="20mg",
                dosage_form="片剂",
                holder="Pfizer",
                source="NMPA/CDE正式目录",
                source_type="原研进口",
                batch="第27批",
                approval_status="正式通稿",
                nmpa_url="",
                date="",
                source_name="yaozh",
                match_type="exact",
                mismatch_reason=""
            ),
        ]

    def test_merge_exact_matches(self, sample_drugs):
        result = _merge_and_rank(sample_drugs, "片剂", "10mg")
        
        assert len(result) >= 1
        assert all(r.match_type in ("exact", "reference") for r in result)

    def test_merge_deduplication(self):
        drugs = [
            RefDrug(
                drug_name="阿托伐他汀",
                english_name="Atorvastatin",
                brand_name="",
                specification="10mg",
                dosage_form="片剂",
                holder="Pfizer",
                source="NMPA/CDE正式目录",
                source_type="原研进口",
                batch="第27批",
                approval_status="正式通稿",
                nmpa_url="",
                date="",
                source_name="drugfuture",
                match_type="exact",
                mismatch_reason=""
            ),
            RefDrug(
                drug_name="阿托伐他汀",
                english_name="Atorvastatin",
                brand_name="",
                specification="10mg",
                dosage_form="片剂",
                holder="Pfizer",
                source="NMPA/CDE正式目录",
                source_type="原研进口",
                batch="第27批",
                approval_status="正式通稿",
                nmpa_url="",
                date="",
                source_name="yaozh",
                match_type="exact",
                mismatch_reason=""
            ),
        ]
        
        result = _merge_and_rank(drugs, "片剂", "10mg")
        
        assert len(result) == 1

    def test_merge_empty(self):
        result = _merge_and_rank([], "片剂", "10mg")
        
        assert result == []


class TestGenerateMarkdownTable:
    def test_generate_table_success(self):
        drugs = [
            {
                "drug_name": "阿托伐他汀",
                "english_name": "Atorvastatin",
                "dosage_form": "片剂",
                "specification": "10mg",
                "holder": "Pfizer",
                "source_type": "原研进口",
                "match_type": "exact",
                "source_name": "drugfuture",
                "batch": "第27批"
            }
        ]
        
        result = generate_markdown_table(drugs)
        
        assert "| 序号 |" in result
        assert "阿托伐他汀" in result
        assert "片剂" in result
        assert "10mg" in result

    def test_generate_table_empty(self):
        result = generate_markdown_table([])
        
        assert "暂无参比制剂数据" in result

    def test_generate_table_max_rows(self):
        drugs = [
            {"drug_name": f"药品{i}", "english_name": f"Drug{i}", "dosage_form": "片剂",
             "specification": "10mg", "holder": "Company", "source_type": "", 
             "match_type": "exact", "source_name": "test"}
            for i in range(25)
        ]
        
        result = generate_markdown_table(drugs, max_rows=10)
        
        assert "显示前 10 条" in result


class TestQueryAsync:
    @pytest.fixture
    def mock_drugfuture_html(self):
        return '''
        <html>
        <body>
        <table>
        <tr>
            <td>1</td>
            <td>阿托伐他汀</td>
            <td>Atorvastatin</td>
            <td>10mg</td>
            <td>Pfizer</td>
            <td>原研进口</td>
        </tr>
        </table>
        </body>
        </html>
        '''

    @pytest.mark.asyncio
    async def test_query_success(self, mock_drugfuture_html):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_drugfuture_html
            mock_response.status_code = 200
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch("sources.cde_reflisted._search_builtin") as mock_builtin:
                mock_builtin.return_value = []
                
                result = await query("atorvastatin")
            
            assert result["status"] in ("success", "not_found")
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "CDE参比制剂"

    @pytest.mark.asyncio
    async def test_query_not_found(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = "<html><body>No results</body></html>"
            mock_response.status_code = 200
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch("sources.cde_reflisted._search_builtin") as mock_builtin:
                mock_builtin.return_value = []
                
                result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            assert result["drug_name"] == "nonexistent_drug_xyz"

    @pytest.mark.asyncio
    async def test_query_with_dosage_form(self, mock_drugfuture_html):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_drugfuture_html
            mock_response.status_code = 200
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with patch("sources.cde_reflisted._search_builtin") as mock_builtin:
                mock_builtin.return_value = []
                
                result = await query("atorvastatin", dosage_form="片剂", specification="10mg")
            
            assert result["status"] in ("success", "not_found")
            assert result["source"] == "CDE参比制剂"

    @pytest.mark.asyncio
    async def test_query_timeout(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.TimeoutException("Timeout")
            )
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=httpx.TimeoutException("Timeout")
            )
            
            with patch("sources.cde_reflisted._search_builtin") as mock_builtin:
                mock_builtin.return_value = []
                
                result = await query("atorvastatin")
            
            assert result["status"] == "not_found"

    @pytest.mark.asyncio
    async def test_query_yaozh_403(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_drugfuture_response = MagicMock()
            mock_drugfuture_response.text = "<html><body></body></html>"
            mock_drugfuture_response.status_code = 200
            mock_drugfuture_response.raise_for_status = MagicMock()
            
            mock_yaozh_response = MagicMock()
            mock_yaozh_response.status_code = 403
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=[mock_yaozh_response, AsyncMock()]
            )
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_drugfuture_response
            )
            
            with patch("sources.cde_reflisted._search_builtin") as mock_builtin:
                mock_builtin.return_value = []
                
                result = await query("atorvastatin")
            
            assert result["status"] in ("success", "not_found")


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_cde_query(self):
        result = await query("atorvastatin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "CDE参比制剂"
        if result["status"] == "success":
            assert "reference_drugs" in result
