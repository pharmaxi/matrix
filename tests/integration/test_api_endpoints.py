"""
Integration tests for API endpoints

Test coverage:
- Health endpoints
- Query endpoints
- Validation endpoints
- Management endpoints
- Error handling
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestHealthEndpoints:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_health_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"
            assert "version" in data
            assert "uptime" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_health_detailed_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health/detailed")
            
            assert response.status_code == 200
            data = response.json()
            assert "status" in data
            assert "checks" in data
            assert "summary" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_health_ready_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health/ready")
            
            assert response.status_code in (200, 503)
            data = response.json()
            assert "ready" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_health_live_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health/live")
            
            assert response.status_code == 200
            data = response.json()
            assert data["alive"] is True

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_health_sources_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test", timeout=30.0) as client:
            response = await client.get("/health/sources")
            
            assert response.status_code == 200
            data = response.json()
            assert "sources" in data
            assert "summary" in data


class TestQueryEndpoints:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_query_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "metformin"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data
            assert data["status"] == "PENDING"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_query_empty_drug_name(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": ""}
            )
            
            assert response.status_code == 400

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_query_missing_drug_name(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={}
            )
            
            assert response.status_code == 422

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_task_not_found(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/tasks/nonexistent_task_id")
            
            assert response.status_code == 404

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_list_tasks(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/tasks")
            
            assert response.status_code == 200
            data = response.json()
            assert "count" in data
            assert "tasks" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_drug_query_with_validation(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/drug-query",
                json={
                    "drug_name": "metformin",
                    "dosage_form": "tablet",
                    "specification": "500mg"
                }
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_drug_query_invalid_spec(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/drug-query",
                json={
                    "drug_name": "metformin",
                    "dosage_form": "tablet",
                    "specification": "invalid_spec"
                }
            )
            
            assert response.status_code == 400


class TestValidationEndpoints:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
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
            assert "errors" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_dosage_form_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate/dosage-form",
                params={"dosage_form": "tablet"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_valid" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_specification_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate/specification",
                params={"specification": "500mg"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_valid" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_dosage_forms(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/dosage-forms")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert isinstance(data["data"], list)

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_specifications(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/specifications",
                params={"dosage_form": "tablet"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_form_config(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/form-config")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"
            assert "config" in data


class TestManagementEndpoints:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_sources(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/sources")
            
            assert response.status_code == 200
            data = response.json()
            assert "sources" in data
            assert len(data["sources"]) > 0

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_config(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/config")
            
            assert response.status_code == 200
            data = response.json()
            assert "llm_provider" in data
            assert "features" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_stats(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/stats")
            
            assert response.status_code == 200
            data = response.json()
            assert "tasks" in data
            assert "storage" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_cache_stats(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/cache/stats")
            
            assert response.status_code == 200
            data = response.json()
            assert "enabled" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_clear_cache(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post("/api/cache/clear")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_rate_limit_stats(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/performance/rate-limit")
            
            assert response.status_code == 200
            data = response.json()
            assert "status" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_circuit_breakers(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/performance/circuit-breakers")
            
            assert response.status_code == 200
            data = response.json()
            assert "status" in data


class TestSecurityEndpoints:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_csrf_token(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/csrf-token")
            
            assert response.status_code == 200
            data = response.json()
            assert "csrf_token" in data
            assert "expires_in" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_get_security_alerts(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/security/alerts")
            
            assert response.status_code == 200
            data = response.json()
            assert "alerts" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_input_api(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "metformin", "type": "drug_name"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_safe" in data


class TestErrorHandling:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_404_not_found(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/nonexistent-endpoint")
            
            assert response.status_code == 404

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_invalid_json(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                content="invalid json",
                headers={"Content-Type": "application/json"}
            )
            
            assert response.status_code == 422


class TestResponseHeaders:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_security_headers(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "X-Content-Type-Options" in response.headers
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            assert "X-Frame-Options" in response.headers
            assert "X-XSS-Protection" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_headers(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/dosage-forms")
            
            assert "X-RateLimit-Limit" in response.headers
            assert "X-RateLimit-Remaining" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_response_time_header(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "X-Response-Time" in response.headers


class TestCORS:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_cors_headers(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.options(
                "/health",
                headers={"Origin": "http://localhost:3000"}
            )
            
            assert "access-control-allow-origin" in response.headers
