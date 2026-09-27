"""
Tests for health check endpoint.

Test coverage:
- GET /health returns 200 status code
- GET /health returns correct JSON structure with status and version
"""

import pytest
from httpx import AsyncClient, ASGITransport

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health_returns_200_status_code(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_health_returns_correct_json_structure(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            
            data = response.json()
            
            assert "status" in data
            assert "version" in data

    @pytest.mark.asyncio
    async def test_health_returns_ok_status(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            
            data = response.json()
            
            assert data["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health_returns_version_string(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
            
            data = response.json()
            
            assert isinstance(data["version"], str)
            assert len(data["version"]) > 0
            assert data["version"] == "1.0.0"

    @pytest.mark.asyncio
    async def test_health_endpoint_is_get_only(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            post_response = await client.post("/health")
            assert post_response.status_code == 405
            
            put_response = await client.put("/health")
            assert put_response.status_code == 405
            
            delete_response = await client.delete("/health")
            assert delete_response.status_code == 405
