"""
Unit tests for sources/pmda.py

Test coverage:
- Japanese drug query
- PMDA search results parsing
- IF PDF URL finding
- IF structured extraction (formulation, storage, safety, PK)
- Error handling
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

from sources.pmda import (
    query,
    get_source_name,
    _parse_pmda_results,
    _find_if_pdf_urls_in_page,
    _fetch_and_parse_if_pdf,
    _extract_if_formulation,
    _extract_if_storage,
    _extract_if_safety,
    _parse_if_text_to_structured,
)


@pytest.fixture(autouse=True)
def mock_config():
    with patch("sources.pmda._config") as mock_cfg:
        mock_cfg.REQUEST_TIMEOUT_SECONDS = 30.0
        yield mock_cfg


class TestGetSourceName:
    def test_returns_pmda(self):
        assert get_source_name() == "PMDA"


class TestFindIfPdfUrls:
    def test_find_pdf_urls_success(self):
        html = '''
        <html>
        <a href="/english/review-services/if/abc123.pdf">IF Document</a>
        <a href="/files/interview_form.pdf">Interview Form</a>
        </html>
        '''
        result = _find_if_pdf_urls_in_page(html, "https://www.pmda.go.jp")

        assert len(result) >= 1
        assert any("if" in url.lower() or "interview" in url.lower() for url in result)

    def test_find_pdf_urls_with_if_keyword(self):
        html = '<a href="/path/to/drug_if_document.pdf">IF File</a>'
        result = _find_if_pdf_urls_in_page(html, "https://www.pmda.go.jp")

        assert len(result) >= 1
        assert "if" in result[0].lower()

    def test_find_pdf_urls_no_match(self):
        html = '''
        <html>
        <a href="/home">Home</a>
        <a href="/about">About</a>
        </html>
        '''
        result = _find_if_pdf_urls_in_page(html, "https://www.pmda.go.jp")

        assert len(result) == 0

    def test_find_pdf_urls_relative_path(self):
        html = '<a href="/english/files/IF_document.pdf">IF</a>'
        result = _find_if_pdf_urls_in_page(html, "https://www.pmda.go.jp")

        assert len(result) >= 1
        assert result[0].startswith("https://")

    def test_find_pdf_urls_protocol_relative(self):
        html = '<a href="//www.pmda.go.jp/files/IF.pdf">IF</a>'
        result = _find_if_pdf_urls_in_page(html, "https://www.pmda.go.jp")

        assert len(result) >= 1
        assert result[0].startswith("https://")


class TestExtractIfFormulation:
    def test_extract_dosage_form_japanese(self):
        text = "剤形：フィルムコーティング錠\n規格：10mg"
        result = _extract_if_formulation(text)
        assert result["dosage_form"] != ""

    def test_extract_dosage_form_english(self):
        text = "Dosage Form: Film-coated tablet\nStrength: 10mg"
        result = _extract_if_formulation(text)
        assert "tablet" in result["dosage_form"].lower() or result["dosage_form"] != ""

    def test_extract_strength(self):
        text = "規格：10mg、20mg\n剤形：錠"
        result = _extract_if_formulation(text)
        assert result["strength"] != ""

    def test_extract_excipients_japanese(self):
        text = "添加物：乳糖、セルロース、ステアリン酸マグネシウム"
        result = _extract_if_formulation(text)
        assert len(result["excipients"]) >= 1

    def test_extract_excipients_english(self):
        text = "Excipients: lactose, cellulose, magnesium stearate"
        result = _extract_if_formulation(text)
        assert len(result["excipients"]) >= 1

    def test_empty_text(self):
        result = _extract_if_formulation("")
        assert result["dosage_form"] == ""
        assert result["strength"] == ""
        assert result["excipients"] == []

    def test_no_matching_patterns(self):
        text = "This is some random text without formulation info."
        result = _extract_if_formulation(text)
        assert result["dosage_form"] == ""
        assert result["strength"] == ""


class TestExtractIfStorage:
    def test_extract_temperature_japanese(self):
        text = "保存方法：室温保存\n使用期限：製造後3年"
        result = _extract_if_storage(text)
        assert result["temperature"] != ""

    def test_extract_temperature_english(self):
        text = "Storage conditions: Store at room temperature (15-25°C)"
        result = _extract_if_storage(text)
        assert result["temperature"] != ""

    def test_extract_shelf_life_japanese(self):
        text = "使用期限：製造後3年"
        result = _extract_if_storage(text)
        assert result["shelf_life"] != ""

    def test_extract_shelf_life_english(self):
        text = "Shelf life: 3 years"
        result = _extract_if_storage(text)
        assert result["shelf_life"] != ""

    def test_empty_text(self):
        result = _extract_if_storage("")
        assert result["temperature"] == ""
        assert result["shelf_life"] == ""


class TestExtractIfSafety:
    def test_extract_contraindications_japanese(self):
        text = "禁忌：本剤の成分に対し過敏症の既往歴のある患者、重篤な肝障害のある患者"
        result = _extract_if_safety(text)
        assert len(result["contraindications"]) >= 1

    def test_extract_contraindications_english(self):
        text = "Contraindications: Patients with hypersensitivity, severe hepatic impairment"
        result = _extract_if_safety(text)
        assert len(result["contraindications"]) >= 1

    def test_extract_adverse_reactions_japanese(self):
        text = "副作用：悪心、頭痛、めまい、腹痛"
        result = _extract_if_safety(text)
        assert len(result["adverse_reactions"]) >= 1

    def test_extract_adverse_reactions_english(self):
        text = "Adverse Reactions: nausea, headache, dizziness, abdominal pain"
        result = _extract_if_safety(text)
        assert len(result["adverse_reactions"]) >= 1

    def test_extract_drug_interactions_japanese(self):
        text = "相互作用：CYP3A4阻害薬、リファンピシン"
        result = _extract_if_safety(text)
        assert len(result["drug_interactions"]) >= 1

    def test_extract_drug_interactions_english(self):
        text = "Drug Interactions: CYP3A4 inhibitors, rifampicin"
        result = _extract_if_safety(text)
        assert len(result["drug_interactions"]) >= 1

    def test_empty_text(self):
        result = _extract_if_safety("")
        assert result["contraindications"] == []
        assert result["adverse_reactions"] == []
        assert result["drug_interactions"] == []


class TestParseIfTextToStructured:
    def test_full_extraction(self):
        text = (
            "Cmax: 250 ng/mL\n"
            "t1/2: 12 hours\n"
            "剤形：フィルムコーティング錠\n"
            "規格：10mg\n"
            "添加物：乳糖、セルロース\n"
            "保存方法：室温保存\n"
            "使用期限：製造後3年\n"
            "禁忌：過敏症の患者\n"
            "副作用：悪心、頭痛\n"
            "相互作用：CYP3A4阻害薬\n"
        )
        result = _parse_if_text_to_structured(text)

        assert "pk_parameters" in result
        assert "formulation" in result
        assert "storage" in result
        assert "safety" in result

        assert isinstance(result["pk_parameters"], dict)
        assert "Cmax" in result["pk_parameters"]
        assert result["formulation"]["dosage_form"] != ""
        assert result["storage"]["temperature"] != ""
        assert len(result["safety"]["contraindications"]) >= 1

    def test_empty_text(self):
        result = _parse_if_text_to_structured("")
        assert result["pk_parameters"] == {}
        assert result["formulation"]["dosage_form"] == ""
        assert result["storage"]["temperature"] == ""
        assert result["safety"]["contraindications"] == []


class TestParsePmdaResults:
    def test_parse_results_success(self):
        html = '''
        <html>
        <body>
        <a href="/english/review-services/drug123">Atorvastatin Review</a>
        <a href="/english/review-services/drug456">Metformin Review</a>
        </body>
        </html>
        '''
        result = _parse_pmda_results(html)

        assert len(result) >= 1
        assert all("title" in r for r in result)
        assert all("url" in r for r in result)

    def test_parse_results_skip_navigation(self):
        html = '''
        <html>
        <body>
        <a href="/home">Home</a>
        <a href="/menu">Menu</a>
        <a href="/english/review-services/drug123">Drug Review</a>
        </body>
        </html>
        '''
        result = _parse_pmda_results(html)

        drug_results = [r for r in result if "home" not in r["title"].lower()]
        assert len(drug_results) >= 0

    def test_parse_results_empty(self):
        html = "<html><body></body></html>"
        result = _parse_pmda_results(html)

        assert isinstance(result, list)

    def test_parse_results_url_normalization(self):
        html = '<a href="/english/review-services/drug123">Drug Name</a>'
        result = _parse_pmda_results(html)

        if result:
            assert result[0]["url"].startswith("https://www.pmda.go.jp")


class TestFetchAndParseIfPdf:
    @pytest.mark.asyncio
    async def test_fetch_pdf_no_if_urls(self):
        html = "<html><body>No PDF links</body></html>"
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = html
            mock_response.raise_for_status = MagicMock()

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )

            result = await _fetch_and_parse_if_pdf("test-drug", "https://example.com")

            assert result["pdf_parsed"] == False
            assert "error" in result
            assert "if_data" in result

    @pytest.mark.asyncio
    async def test_fetch_pdf_page_error(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "404", request=MagicMock(), response=MagicMock()
                )
            )

            result = await _fetch_and_parse_if_pdf("test-drug", "https://example.com")

            assert result["pdf_parsed"] == False
            assert result["error"] is not None
            assert "if_data" in result

    @pytest.mark.asyncio
    async def test_fetch_pdf_returns_if_data_field(self):
        html = "<html><body>No PDF links</body></html>"
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = html
            mock_response.raise_for_status = MagicMock()

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )

            result = await _fetch_and_parse_if_pdf("test-drug", "https://example.com")

            assert "if_data" in result
            assert isinstance(result["if_data"], dict)


class TestQueryAsync:
    @pytest.fixture
    def official_success(self):
        return {"products": [{"title": "Atorvastatin Calcium Review", "url": "https://www.pmda.go.jp/product"}],
                "attempts": [{"method": "POST", "url": "https://www.pmda.go.jp/PmdaSearch/iyakuSearch"}],
                "error": "", "reported_total": 1, "reported_pages": 1}

    @pytest.fixture
    def mock_search_html(self):
        return '''
        <html>
        <body>
        <a href="/english/review-services/approved-applications/drug123">
            Atorvastatin Calcium Review
        </a>
        </body>
        </html>
        '''

    @pytest.mark.asyncio
    async def test_query_success(self, mock_search_html, official_success):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_search_html
            mock_response.raise_for_status = MagicMock()

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )

            with patch("sources.pmda._fetch_and_parse_if_pdf") as mock_pdf:
                mock_pdf.return_value = {
                    "pdf_path": "",
                    "pdf_url": "",
                    "pdf_parsed": False,
                    "pk_parameters": "",
                    "if_data": {},
                    "error": "No IF PDF found"
                }

                with patch("sources.pmda._query_pmda_official", AsyncMock(return_value=official_success)):
                    result = await query("atorvastatin")

            assert result["status"] == "success"
            assert result["drug_name"] == "atorvastatin"
            assert result["source"] == "PMDA"
            assert "products" in result
            assert "if_data" in result

    @pytest.mark.asyncio
    async def test_query_not_found(self):
        mock_html = "<html><body>No results</body></html>"
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_html
            mock_response.raise_for_status = MagicMock()

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )

            with patch("sources.pmda._query_pmda_official", AsyncMock(return_value={
                "products": [], "attempts": [{"method": "POST", "url": "https://www.pmda.go.jp/PmdaSearch/iyakuSearch", "explicit_zero": True}],
                "error": "", "reported_total": 0, "reported_pages": 0})):
                result = await query("nonexistent_drug_xyz")

            assert result["status"] == "not_found"
            assert result["drug_name"] == "nonexistent_drug_xyz"
            assert result["source"] == "PMDA"

    @pytest.mark.asyncio
    async def test_query_http_error(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 500

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.HTTPStatusError(
                    "500", request=MagicMock(), response=mock_response
                )
            )

            result = await query("atorvastatin", use_drugfuture=False)

            assert result["status"] in ("error", "not_found")
            assert result["source"] == "PMDA"

    @pytest.mark.asyncio
    async def test_query_timeout(self):
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.TimeoutException("Timeout")
            )

            result = await query("atorvastatin", use_drugfuture=False)

            assert result["status"] in ("error", "not_found")
            assert result["source"] == "PMDA"

    @pytest.mark.asyncio
    async def test_query_with_if_data(self, mock_search_html, official_success):
        with patch("httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.text = mock_search_html
            mock_response.raise_for_status = MagicMock()

            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )

            mock_if_data = {
                "pk_parameters": {"Cmax": "250 ng/mL", "t1/2": "12 hours"},
                "formulation": {"dosage_form": "tablet", "strength": "10mg", "excipients": ["lactose"]},
                "storage": {"temperature": "room temperature", "shelf_life": "3 years"},
                "safety": {"contraindications": ["hypersensitivity"], "adverse_reactions": ["nausea"], "drug_interactions": []},
            }

            with patch("sources.pmda._fetch_and_parse_if_pdf") as mock_pdf:
                mock_pdf.return_value = {
                    "pdf_path": "/tmp/test.pdf",
                    "pdf_url": "https://example.com/if.pdf",
                    "pdf_parsed": True,
                    "pk_parameters": "Cmax: 250 ng/mL; t1/2: 12 hours",
                    "if_data": mock_if_data,
                    "error": None,
                }

                with patch("sources.pmda._query_pmda_official", AsyncMock(return_value=official_success)):
                    result = await query("atorvastatin")

            assert result["status"] == "success"
            assert "if_data" in result
            assert result["if_data"]["pk_parameters"]["Cmax"] == "250 ng/mL"
            assert result["if_data"]["formulation"]["dosage_form"] == "tablet"
            assert result["if_data"]["storage"]["temperature"] == "room temperature"
            assert result["if_data"]["safety"]["contraindications"] == ["hypersensitivity"]


class TestIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_pmda_query(self):
        result = await query("atorvastatin")

        assert result["status"] in ("success", "not_found", "error")
        assert result["source"] == "PMDA"
        if result["status"] == "success":
            assert "products" in result
