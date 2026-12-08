"""
Unit tests for sources/dailymed.py

Test coverage:
- Drug label query
- Label data extraction
- setid finding
- HTML parsing
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from sources.dailymed import (
    query,
    get_source_name,
    _find_setid,
    _strip_html,
    _extract_all_fields,
    _extract_section,
    DAILYMED_SEARCH,
    DAILYMED_DRUG_PAGE,
)


class TestGetSourceName:
    def test_returns_dailymed(self):
        assert get_source_name() == "DailyMed"


class TestStripHtml:
    def test_basic_html_removal(self):
        html = "<p>Hello <b>World</b></p>"
        result = _strip_html(html)
        assert "Hello" in result
        assert "World" in result
        assert "<p>" not in result
        assert "<b>" not in result

    def test_script_removal(self):
        html = "<script>alert('test')</script><p>Content</p>"
        result = _strip_html(html)
        assert "alert" not in result
        assert "Content" in result

    def test_style_removal(self):
        html = "<style>.test { color: red; }</style><p>Text</p>"
        result = _strip_html(html)
        assert "color" not in result
        assert "Text" in result

    def test_whitespace_normalization(self):
        html = "<p>Multiple   spaces   and\n\nnewlines</p>"
        result = _strip_html(html)
        assert "Multiple spaces and newlines" in result


class TestExtractSection:
    def test_extract_pharmacokinetics(self):
        text = """
        Some text before.
        12.3 Pharmacokinetics
        Following oral administration, the drug is rapidly absorbed.
        Cmax: 150 ng/mL
        Tmax: 2 hours
        Some more text here.
        """
        result = _extract_section(text, ["12.3 pharmacokinetics", "pharmacokinetics"])
        assert "Pharmacokinetics" in result
        assert "Cmax" in result

    def test_extract_adverse_reactions(self):
        text = """
        6 Adverse Reactions
        The most common adverse reactions are headache, nausea, and dizziness.
        """
        result = _extract_section(text, ["6 adverse reactions", "adverse reactions"])
        assert "Adverse Reactions" in result
        assert "headache" in result

    def test_no_match(self):
        text = "Some random text without keywords"
        result = _extract_section(text, ["pharmacokinetics", "pk"])
        assert result == ""

    def test_case_insensitive(self):
        text = "PHARMACOKINETICS: The drug is absorbed quickly."
        result = _extract_section(text, ["pharmacokinetics"])
        assert "PHARMACOKINETICS" in result


class TestExtractAllFields:
    @pytest.fixture
    def sample_html(self):
        return """
        <html>
        <body>
        <h1>Drug Label</h1>
        <p>12.3 Pharmacokinetics</p>
        <p>Cmax: 150 ng/mL</p>
        <p>AUC: 1200 ng·h/L</p>
        <p>tmax: 2 hours</p>
        <p>t1/2: 12 hours</p>
        <p>Clearance: 5 L/h</p>
        <p>Bioavailability: 80%</p>
        <p>Protein binding: 95%</p>
        <p>6 Adverse Reactions</p>
        <p>The most common adverse reactions are headache and nausea.</p>
        <p>12.1 Mechanism of Action</p>
        <p>The drug works by inhibiting an enzyme.</p>
        </body>
        </html>
        """

    def test_extract_pk_parameters(self, sample_html):
        text = _strip_html(sample_html)
        result = _extract_all_fields(text, sample_html, "https://example.com")
        
        assert "pk_parameters" in result
        assert "pk_cmax" in result
        assert "pk_auc" in result
        assert "pk_tmax" in result
        assert "pk_t12" in result

    def test_extract_pk_section(self, sample_html):
        text = _strip_html(sample_html)
        result = _extract_all_fields(text, sample_html, "https://example.com")
        assert "Pharmacokinetics" in result["pk_parameters"] or len(result["pk_parameters"]) > 0

    def test_extract_adverse_reactions(self, sample_html):
        text = _strip_html(sample_html)
        result = _extract_all_fields(text, sample_html, "https://example.com")
        assert "headache" in result["adverse_reactions"].lower() or "Adverse" in result["adverse_reactions"]

    def test_extract_mechanism(self, sample_html):
        text = _strip_html(sample_html)
        result = _extract_all_fields(text, sample_html, "https://example.com")
        assert "inhibiting" in result["mechanism"].lower() or "Mechanism" in result["mechanism"]


class TestFindSetid:
    @pytest.mark.asyncio
    async def test_find_setid_success(self):
        mock_html = '''
        <html>
        <a href="dailymed/fda/fdaDrugXsl.cfm?setid=abc123&type=brand">Lipitor</a>
        </html>
        '''
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_html
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            result = await _find_setid("Lipitor")
            assert result == "abc123"

    @pytest.mark.asyncio
    async def test_find_setid_not_found(self):
        mock_html = "<html><body>No results found</body></html>"
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_html
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            result = await _find_setid("NonExistentDrug")
            assert result == ""

    @pytest.mark.asyncio
    async def test_find_setid_timeout(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.TimeoutException("Timeout")
            )
            
            with pytest.raises(httpx.TimeoutException):
                await _find_setid("Lipitor")


class TestQueryAsync:
    @pytest.fixture
    def mock_search_html(self):
        return '''
        <html>
        <a href="dailymed/fda/fdaDrugXsl.cfm?setid=test-setid-123&type=brand">Atorvastatin</a>
        </html>
        '''

    @pytest.fixture
    def mock_detail_html(self):
        return '''
        <html>
        <body>
        <h1>Label: <span id="drug-label">Atorvastatin</span></h1>
        <p>12.3 Pharmacokinetics</p>
        <p>Cmax: 27 ng/mL</p>
        <p>6 Adverse Reactions</p>
        <p>Common adverse reactions include myalgia.</p>
        </body>
        </html>
        '''

    @pytest.mark.asyncio
    async def test_query_success(self, mock_search_html, mock_detail_html):
        with patch("sources.dailymed.retry_http_request", new_callable=AsyncMock) as mock_retry:
            mock_retry.side_effect = [mock_search_html, mock_detail_html]
            
            result = await query("atorvastatin")
            
            assert result["status"] == "success"
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "DailyMed"
            assert "setid" in result
            assert "detail_url" in result

    @pytest.mark.asyncio
    async def test_query_not_found(self):
        mock_html = "<html><body>No results found</body></html>"
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_html
            mock_response.raise_for_status = MagicMock()
            
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            result = await query("nonexistent_drug_xyz")
            
            assert result["status"] == "not_found"
            assert result["drug_name"] == "nonexistent_drug_xyz"
            assert result["source"] == "DailyMed"

    @pytest.mark.asyncio
    async def test_query_http_error(self):
        with patch("sources.dailymed._find_setid") as mock_find:
            mock_find.side_effect = httpx.HTTPStatusError(
                "500", request=MagicMock(), response=MagicMock(status_code=500)
            )
            
            result = await query("atorvastatin")
            
            assert result["status"] in ("error", "not_found")
            assert result["source"] == "DailyMed"

    @pytest.mark.asyncio
    async def test_query_timeout(self):
        with patch("sources.dailymed._find_setid") as mock_find:
            mock_find.side_effect = httpx.TimeoutException("Timeout")
            
            result = await query("atorvastatin")
            
            assert result["status"] in ("error", "not_found")
            assert result["source"] == "DailyMed"


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_dailymed_query(self):
        result = await query("atorvastatin")
        
        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "DailyMed"
        if result["status"] == "success":
            assert "detail_url" in result
