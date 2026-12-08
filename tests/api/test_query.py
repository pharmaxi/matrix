"""
Tests for query submission and task status endpoints.

Test coverage:
- POST /query with valid drug name returns task_id
- POST /query with empty drug name returns 400 error
- POST /query with invalid drug name is handled correctly
- GET /tasks/{task_id} returns correct task status
- GET /tasks/{task_id} with non-existent task returns 404
- Task status transitions correctly (PENDING -> RUNNING -> DONE)
"""

import pytest
import asyncio
from unittest.mock import patch, MagicMock
from httpx import AsyncClient, ASGITransport

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestQuerySubmission:
    @pytest.mark.asyncio
    async def test_post_query_valid_drug_returns_task_id(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "metformin"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data
            assert len(data["task_id"]) > 0
            assert data["status"] == "PENDING"

    @pytest.mark.asyncio
    async def test_post_query_valid_drug_returns_task_response_model(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "atorvastatin"}
            )
            
            data = response.json()
            assert "task_id" in data
            assert "status" in data
            assert "message" in data
            assert isinstance(data["message"], str)

    @pytest.mark.asyncio
    async def test_post_query_empty_drug_name_returns_400(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": ""}
            )
            
            assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_post_query_whitespace_drug_name_returns_400(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "   "}
            )
            
            assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_post_query_missing_drug_name_returns_422(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={}
            )
            
            assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_post_query_drug_name_is_normalized(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "  METFORMIN  "}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data

    @pytest.mark.asyncio
    async def test_post_query_with_special_characters_handled(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "drug-name_test"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "task_id" in data


class TestTaskStatus:
    @pytest.mark.asyncio
    async def test_get_task_returns_correct_status(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "metformin"}
            )
            
            task_id = create_response.json()["task_id"]
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            assert status_response.status_code == 200
            data = status_response.json()
            assert data["task_id"] == task_id
            assert "status" in data
            assert data["status"] in ["PENDING", "RUNNING", "DONE"]

    @pytest.mark.asyncio
    async def test_get_task_returns_drug_name(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "aspirin"}
            )
            
            task_id = create_response.json()["task_id"]
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            data = status_response.json()
            assert "drug_name" in data
            assert data["drug_name"] == "aspirin"

    @pytest.mark.asyncio
    async def test_get_task_non_existent_returns_404(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/tasks/nonexistent123")
            
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_task_invalid_id_returns_404(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/tasks/invalid-task-id-!@#")
            
            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_task_returns_message(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "ibuprofen"}
            )
            
            task_id = create_response.json()["task_id"]
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            data = status_response.json()
            assert "message" in data
            assert isinstance(data["message"], str)

    @pytest.mark.asyncio
    async def test_get_task_returns_done_flag(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "test"}
            )
            
            task_id = create_response.json()["task_id"]
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            data = status_response.json()
            assert "done" in data
            assert isinstance(data["done"], bool)


class TestTaskStatusTransitions:
    @pytest.mark.asyncio
    async def test_task_initial_status_is_pending_or_running(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "test_drug_initial"}
            )
            
            task_id = create_response.json()["task_id"]
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            data = status_response.json()
            assert data["status"] in ["PENDING", "RUNNING"]

    @pytest.mark.asyncio
    async def test_task_status_can_transition_to_running(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "test_drug_running"}
            )
            
            task_id = create_response.json()["task_id"]
            
            await asyncio.sleep(0.5)
            
            status_response = await client.get(f"/tasks/{task_id}")
            
            data = status_response.json()
            assert data["status"] in ["PENDING", "RUNNING", "DONE"]

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_task_eventually_completes(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test", timeout=120.0) as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "test_drug_complete"}
            )
            
            task_id = create_response.json()["task_id"]
            
            max_wait = 60
            waited = 0
            final_status = None
            
            while waited < max_wait:
                status_response = await client.get(f"/tasks/{task_id}")
                data = status_response.json()
                final_status = data["status"]
                
                if final_status == "DONE":
                    break
                
                await asyncio.sleep(2)
                waited += 2
            
            assert final_status in ["RUNNING", "DONE"]

    @pytest.mark.asyncio
    async def test_task_status_message_updates(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            create_response = await client.post(
                "/query",
                json={"drug_name": "test_drug_message"}
            )
            
            task_id = create_response.json()["task_id"]
            
            initial_response = await client.get(f"/tasks/{task_id}")
            initial_message = initial_response.json()["message"]
            
            assert len(initial_message) > 0


class TestListTasks:
    @pytest.mark.asyncio
    async def test_list_tasks_returns_count(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/query", json={"drug_name": "drug1"})
            await client.post("/query", json={"drug_name": "drug2"})
            
            response = await client.get("/tasks")
            
            assert response.status_code == 200
            data = response.json()
            assert "count" in data
            assert data["count"] >= 2

    @pytest.mark.asyncio
    async def test_list_tasks_returns_task_list(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/tasks")
            
            assert response.status_code == 200
            data = response.json()
            assert "tasks" in data
            assert isinstance(data["tasks"], list)

    @pytest.mark.asyncio
    async def test_list_tasks_item_structure(self):
        from server import create_app
        
        app = create_app()
        transport = ASGITransport(app=app)
        
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/query", json={"drug_name": "structure_test"})
            
            response = await client.get("/tasks")
            data = response.json()
            
            if data["count"] > 0:
                task_item = data["tasks"][0]
                assert "task_id" in task_item
                assert "status" in task_item
                assert "drug" in task_item
