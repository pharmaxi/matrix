import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pdf_parser_router import PDFParserRouter, ParseResult


class TestPDFParserRouter:
    def test_default_strategy_map(self):
        router = PDFParserRouter()
        assert router.get_strategy("fda_review") == "mineru"
        assert router.get_strategy("fda_label") == "regex"
        assert router.get_strategy("ema_smpc") == "mineru"

    @pytest.mark.asyncio
    async def test_parse_with_mineru(self):
        mock_result = MagicMock()
        mock_result.status = "success"
        mock_result.tables = []
        mock_result.charts = []

        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock, return_value=mock_result):
            result = await router.parse("/path/to/review.pdf", "fda_review")
            assert result.status == "success"

    @pytest.mark.asyncio
    async def test_fallback_to_pdfplumber(self):
        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock, side_effect=ConnectionError("MinerU down")):
            with patch.object(router, "_fallback_parse", new_callable=AsyncMock, return_value=ParseResult(status="success", text="fallback", tables=[], charts=[])):
                result = await router.parse("/path/to/review.pdf", "fda_review")
                assert result.status == "success"

    @pytest.mark.asyncio
    async def test_regex_strategy_skips_mineru(self):
        router = PDFParserRouter()
        with patch.object(router._mineru_client, "parse_pdf", new_callable=AsyncMock) as mock_mineru:
            result = await router.parse("/path/to/label.json", "fda_label")
            mock_mineru.assert_not_called()

    def test_strategy_for_unknown_type(self):
        router = PDFParserRouter()
        assert router.get_strategy("unknown_type") == "mineru"
