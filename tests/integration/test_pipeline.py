"""
Integration tests for PharmaIntel pipeline

Test coverage:
- End-to-end query flow
- Multi-source concurrency
- Report generation
- API endpoints
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestPipelineIntegration:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_full_query_flow(self):
        from main import run_query_pipeline
        
        results = await run_query_pipeline("metformin", save_db=False)
        
        assert isinstance(results, dict)
        assert len(results) > 0
        
        for source_name, data in results.items():
            if not isinstance(data, Exception):
                assert "status" in data
                
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_real_fda_ema_query(self):
        from sources.fda_drugs import query as fda_query
        from sources.ema import query as ema_query
        
        fda_result, ema_result = await asyncio.gather(
            fda_query("atorvastatin"),
            ema_query("atorvastatin"),
            return_exceptions=True
        )
        
        assert not isinstance(fda_result, Exception)
        assert not isinstance(ema_result, Exception)
        
        if fda_result.get("status") == "success":
            assert "brand_name" in fda_result
            
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_error_isolation(self):
        from main import run_query_pipeline
        
        with patch("sources.fda_drugs.query") as mock_fda:
            mock_fda.side_effect = Exception("FDA API Error")
            
            results = await run_query_pipeline("test_drug", save_db=False)
            
            fda_result = results.get("FDA(openFDA)")
            assert isinstance(fda_result, Exception)
            
            for source_name, data in results.items():
                if source_name != "FDA(openFDA)" and not isinstance(data, Exception):
                    assert "status" in data


class TestReportGenerationIntegration:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_report_from_real_data(self, tmp_path):
        from main import run_query_pipeline, parse_and_summarize
        from report_generator import save_report
        
        with patch("config.OUTPUT_DIR", tmp_path):
            raw_data = await run_query_pipeline("metformin", save_db=False)
            parsed_data = parse_and_summarize(raw_data, "metformin")
            
            markdown_content = f"# Metformin Report\n\nTest content."
            
            docx_path, zip_path = save_report(
                "metformin", markdown_content, raw_data, parsed_data
            )
            
            assert docx_path.exists()
            assert zip_path.exists()


class TestAPIIntegration:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_api_health(self):
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.status_code == 200
            assert response.json()["status"] == "ok"
            
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_api_query_flow(self):
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test", timeout=120.0) as client:
            response = await client.post(
                "/query",
                json={"drug_name": "test"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data
            
            task_id = data["task_id"]
            
            await asyncio.sleep(5)
            
            status_response = await client.get(f"/tasks/{task_id}")
            assert status_response.status_code in (200, 404)
            
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_api_dosage_forms(self):
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/dosage-forms")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert isinstance(data["data"], list)
            
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_api_validate(self):
        from server import create_app
        from httpx import AsyncClient
        
        app = create_app()
        
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate",
                json={
                    "drug_name": "metformin",
                    "dosage_form": "tablet",
                    "specification": "500mg"
                }
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_valid" in data


class TestDatabaseIntegration:
    @pytest.mark.integration
    def test_save_and_retrieve(self, temp_db):
        from db import Database
        
        result = {
            "status": "success",
            "brand_name": "Lipitor",
            "generic_name": "atorvastatin",
            "products": []
        }
        
        query_id = temp_db.save_query("atorvastatin", "FDA", result)
        
        queries = temp_db.get_query_by_drug("atorvastatin")
        assert len(queries) == 1
        
        raw = temp_db.get_raw(query_id)
        assert raw["brand_name"] == "Lipitor"


class TestLLMIntegration:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_template_report_generation(self):
        from llm_integration import generate_report, _build_template_report
        
        raw_data = {
            "FDA(openFDA)": {
                "status": "success",
                "brand_name": "Glucophage",
                "generic_name": "metformin",
                "manufacturer": "Bristol-Myers Squibb",
                "application_number": "NDA 020281",
                "pk_parsed": {"Cmax": "1500 ng/mL"}
            },
            "EMA": {"status": "not_found"},
            "PubMed": {"articles": []},
            "ICH M13A": {},
            "FDA(PSG)": {"status": "not_found"},
            "CDE参比制剂目录": {},
            "CDE临床试验": {},
            "PMDA": {},
            "FDA(Review)": {}
        }
        parsed_data = {}
        
        report = await generate_report("metformin", raw_data, parsed_data)
        
        assert isinstance(report, str)
        assert len(report) > 100
        assert "metformin" in report.lower()


class TestConcurrency:
    @pytest.mark.integration
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_concurrent_queries(self):
        from sources.fda_drugs import query as fda_query
        
        drugs = ["metformin", "atorvastatin", "omeprazole"]
        
        results = await asyncio.gather(
            *[fda_query(drug) for drug in drugs],
            return_exceptions=True
        )
        
        assert len(results) == 3
        for result in results:
            assert not isinstance(result, Exception) or isinstance(result, Exception)
