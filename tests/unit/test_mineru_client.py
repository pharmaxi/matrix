import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from mineru_client import MinerUClient, MinerUParseResult, PKTable, PKChart


class TestMinerUClient:
    def test_default_url(self):
        client = MinerUClient()
        assert client.base_url == "http://localhost:18766"

    def test_custom_url(self):
        client = MinerUClient(base_url="http://mineru:18766")
        assert client.base_url == "http://mineru:18766"

    @pytest.mark.asyncio
    async def test_parse_pdf_success(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [{"page": 1, "text": "Test text"}],
            "tables": [{"page": 5, "csv": "Cmax,114 ng/mL", "caption": "Table 2"}],
            "charts": [],
            "metadata": {"total_pages": 10},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            result = await client.parse_pdf("/path/to/test.pdf")
            assert isinstance(result, MinerUParseResult)
            assert result.status == "success"
            assert len(result.tables) == 1
            assert result.tables[0].caption == "Table 2"

    @pytest.mark.asyncio
    async def test_parse_pdf_connection_error(self):
        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, side_effect=ConnectionError("MinerU unavailable")):
            with pytest.raises(ConnectionError):
                await client.parse_pdf("/path/to/test.pdf")

    @pytest.mark.asyncio
    async def test_extract_pk_tables(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [],
            "tables": [
                {"page": 12, "csv": "Cmax,114 ng/mL\nAUC,3240 ng·h/mL", "caption": "Table 2.7.2: PK Parameters"},
                {"page": 15, "csv": "Dose,10mg", "caption": "Table 3: Dosing"},
            ],
            "charts": [],
            "metadata": {"total_pages": 45},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            tables = await client.extract_pk_tables("/path/to/review.pdf")
            assert len(tables) >= 1
            assert any("PK" in t.caption or "Cmax" in t.csv for t in tables)

    @pytest.mark.asyncio
    async def test_extract_pk_charts(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "success",
            "text_blocks": [],
            "tables": [],
            "charts": [
                {"page": 7, "image_base64": "iVBOR...", "type": "line_chart", "caption": "Figure 3: Mean Plasma Concentration"},
            ],
            "metadata": {"total_pages": 45},
        }
        mock_response.raise_for_status = MagicMock()

        client = MinerUClient()
        with patch.object(client._client, "post", new_callable=AsyncMock, return_value=mock_response):
            charts = await client.extract_pk_charts("/path/to/review.pdf")
            assert len(charts) == 1
            assert charts[0].chart_type == "line_chart"

    @pytest.mark.asyncio
    async def test_health_check(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        client = MinerUClient()
        with patch.object(client._client, "get", new_callable=AsyncMock, return_value=mock_response):
            is_healthy = await client.health_check()
            assert is_healthy is True


class TestMinerUParseResult:
    def test_from_api_response(self):
        data = {
            "status": "success",
            "text_blocks": [{"page": 1, "text": "Test"}],
            "tables": [{"page": 5, "csv": "a,b", "caption": "T1"}],
            "charts": [{"page": 7, "image_base64": "abc", "type": "line", "caption": "F1"}],
            "metadata": {"total_pages": 10},
        }
        result = MinerUParseResult.from_api_response(data)
        assert result.status == "success"
        assert len(result.tables) == 1
        assert len(result.charts) == 1
        assert result.metadata["total_pages"] == 10
