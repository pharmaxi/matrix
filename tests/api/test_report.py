"""
Tests for report download endpoint.

Test coverage:
- GET /tasks/{task_id}/report downloads Word file successfully
- GET /tasks/{task_id}/report with non-existent report returns 404
"""

import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestReportDownloadEndpoint:
    """Tests for the report download endpoint."""

    @pytest.fixture
    def mock_tasks(self):
        """Create a mock tasks dictionary."""
        return {}

    @pytest.fixture
    def app(self, mock_tasks):
        """Create a FastAPI test app with mocked tasks."""
        from server import create_app
        app = create_app()
        return app

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    @pytest.fixture
    def sample_task_with_report(self, tmp_path):
        """Create a sample task with a mock report file."""
        report_file = tmp_path / "test_report.docx"
        report_file.write_bytes(b"PK\x03\x04" + b"\x00" * 100)
        
        return {
            "status": "DONE",
            "message": "查询完成",
            "drug_name": "metformin",
            "result": {
                "task_id": "test1234",
                "drug_name": "metformin",
                "status": "DONE",
                "report_path": str(report_file),
                "report_text": "Test report content",
            }
        }

    def test_download_report_success(self, client, mock_tasks, sample_task_with_report):
        """Test GET /tasks/{task_id}/report downloads Word file successfully."""
        task_id = "test1234"
        mock_tasks[task_id] = sample_task_with_report
        
        with patch.dict("server.tasks", {task_id: sample_task_with_report}):
            response = client.get(f"/tasks/{task_id}/report")
            
            assert response.status_code == 200
            assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            assert "attachment" in response.headers.get("content-disposition", "")
            assert len(response.content) > 0

    def test_download_report_task_not_found(self, client):
        """Test GET /tasks/{task_id}/report with non-existent task returns 404."""
        response = client.get("/tasks/nonexistent123/report")
        
        assert response.status_code == 404
        assert "任务不存在" in response.json()["detail"]

    def test_download_report_no_report_path(self, client):
        """Test GET /tasks/{task_id}/report when task has no report_path returns 404."""
        task_id = "task_no_report"
        task_data = {
            "status": "DONE",
            "message": "查询完成",
            "drug_name": "metformin",
            "result": {
                "task_id": task_id,
                "drug_name": "metformin",
                "status": "DONE",
                "report_path": None,
            }
        }
        
        with patch.dict("server.tasks", {task_id: task_data}):
            response = client.get(f"/tasks/{task_id}/report")
            
            assert response.status_code == 404
            assert "报告文件不存在" in response.json()["detail"]

    def test_download_report_file_not_exists(self, client):
        """Test GET /tasks/{task_id}/report when report file doesn't exist returns 404."""
        task_id = "task_missing_file"
        task_data = {
            "status": "DONE",
            "message": "查询完成",
            "drug_name": "metformin",
            "result": {
                "task_id": task_id,
                "drug_name": "metformin",
                "status": "DONE",
                "report_path": "/nonexistent/path/report.docx",
            }
        }
        
        with patch.dict("server.tasks", {task_id: task_data}):
            response = client.get(f"/tasks/{task_id}/report")
            
            assert response.status_code == 404
            assert "报告文件不存在" in response.json()["detail"]

    def test_download_report_pending_task(self, client):
        """Test GET /tasks/{task_id}/report for pending task returns 404."""
        task_id = "pending_task"
        task_data = {
            "status": "PENDING",
            "message": "任务已排队",
            "drug_name": "metformin",
            "result": None,
        }
        
        with patch.dict("server.tasks", {task_id: task_data}):
            response = client.get(f"/tasks/{task_id}/report")
            
            assert response.status_code == 404
            assert "报告文件不存在" in response.json()["detail"]

    def test_download_report_running_task(self, client):
        """Test GET /tasks/{task_id}/report for running task returns 404."""
        task_id = "running_task"
        task_data = {
            "status": "RUNNING",
            "message": "正在查询数据源...",
            "drug_name": "metformin",
            "result": None,
        }
        
        with patch.dict("server.tasks", {task_id: task_data}):
            response = client.get(f"/tasks/{task_id}/report")
            
            assert response.status_code == 404
            assert "报告文件不存在" in response.json()["detail"]


class TestReportDownloadEndpointAsync:
    """Async tests for the report download endpoint using httpx."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.mark.asyncio
    async def test_download_report_async(self, app, tmp_path):
        """Test async report download."""
        import httpx
        
        report_file = tmp_path / "async_report.docx"
        report_file.write_bytes(b"PK\x03\x04" + b"\x00" * 100)
        
        task_id = "async_test"
        task_data = {
            "status": "DONE",
            "message": "查询完成",
            "drug_name": "atorvastatin",
            "result": {
                "task_id": task_id,
                "drug_name": "atorvastatin",
                "status": "DONE",
                "report_path": str(report_file),
            }
        }
        
        from httpx._transports.asgi import ASGITransport
        transport = ASGITransport(app=app)
        
        with patch.dict("server.tasks", {task_id: task_data}):
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get(f"/tasks/{task_id}/report")
                
                assert response.status_code == 200
                assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    @pytest.mark.asyncio
    async def test_download_report_not_found_async(self, app):
        """Test async report download for non-existent task."""
        import httpx
        from httpx._transports.asgi import ASGITransport
        
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/tasks/nonexistent_async/report")
            
            assert response.status_code == 404
