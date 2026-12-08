"""
Tests for data source status and configuration API endpoints.

Tests the following endpoints:
- GET /api/sources - Returns data source list
- GET /api/sources/check - Returns health check results
- GET /api/config - Returns configuration info (sanitized)
- GET /api/stats - Returns statistics info
- GET /api/tasks/recent - Returns recent tasks
"""
import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from server import create_app


@pytest.fixture
def app():
    """Create FastAPI app for testing."""
    return create_app()


@pytest.fixture
def client(app):
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def async_client(app):
    """Create async test client."""
    return httpx.AsyncClient(app=app, base_url="http://test")


class TestGetSources:
    """Tests for GET /api/sources endpoint."""

    def test_get_sources_returns_list(self, client):
        """Test that /api/sources returns a list of data sources."""
        response = client.get("/api/sources")

        assert response.status_code == 200
        data = response.json()

        assert "sources" in data
        assert isinstance(data["sources"], list)
        assert len(data["sources"]) > 0

    def test_get_sources_structure(self, client):
        """Test that each source has required fields."""
        response = client.get("/api/sources")
        data = response.json()

        required_fields = ["id", "name", "enabled", "description", "icon"]

        for source in data["sources"]:
            for field in required_fields:
                assert field in source, f"Missing field '{field}' in source {source.get('id', 'unknown')}"

    def test_get_sources_contains_expected_sources(self, client):
        """Test that expected data sources are present."""
        response = client.get("/api/sources")
        data = response.json()

        source_ids = {source["id"] for source in data["sources"]}

        expected_sources = {"fda_drugs", "fda_guidance", "ema", "pubmed"}
        assert expected_sources.issubset(source_ids)

    def test_get_sources_fda_drugs_enabled(self, client):
        """Test that FDA drugs source is enabled by default."""
        response = client.get("/api/sources")
        data = response.json()

        fda_drugs = next(
            (s for s in data["sources"] if s["id"] == "fda_drugs"),
            None
        )

        assert fda_drugs is not None
        assert fda_drugs["enabled"] is True


class TestGetSourcesCheck:
    """Tests for GET /api/sources/check endpoint."""

    def test_check_sources_returns_results(self, client):
        """Test that /api/sources/check returns health check results."""
        response = client.get("/api/sources/check")

        assert response.status_code == 200
        data = response.json()

        assert "sources" in data
        assert "summary" in data
        assert "checked_at" in data

    def test_check_sources_summary_structure(self, client):
        """Test that summary has required fields."""
        response = client.get("/api/sources/check")
        data = response.json()

        summary = data["summary"]
        required_fields = ["total", "healthy", "error", "not_configured"]

        for field in required_fields:
            assert field in summary

    def test_check_sources_each_source_has_status(self, client):
        """Test that each source has a status field."""
        response = client.get("/api/sources/check")
        data = response.json()

        valid_statuses = {"healthy", "error", "not_configured"}

        for source in data["sources"]:
            assert "id" in source
            assert "name" in source
            assert "status" in source
            assert source["status"] in valid_statuses

    def test_check_sources_has_llm_status(self, client):
        """Test that LLM status is included in health check."""
        response = client.get("/api/sources/check")
        data = response.json()

        llm_source = next(
            (s for s in data["sources"] if s["id"] == "llm"),
            None
        )

        assert llm_source is not None
        assert "status" in llm_source

    @patch("httpx.AsyncClient.get")
    def test_check_sources_handles_timeout(self, mock_get, client):
        """Test that health check handles timeout gracefully."""
        mock_get.side_effect = httpx.TimeoutException("Connection timeout")

        response = client.get("/api/sources/check")

        assert response.status_code == 200
        data = response.json()

        assert "sources" in data
        assert "summary" in data


class TestGetConfig:
    """Tests for GET /api/config endpoint."""

    def test_get_config_returns_info(self, client):
        """Test that /api/config returns configuration info."""
        response = client.get("/api/config")

        assert response.status_code == 200
        data = response.json()

        assert "llm_provider" in data
        assert "llm_configured" in data
        assert "port" in data
        assert "host" in data
        assert "features" in data

    def test_get_config_sanitized(self, client):
        """Test that config response does not contain sensitive data."""
        response = client.get("/api/config")
        data = response.json()

        response_text = response.text.lower()

        sensitive_keywords = ["api_key", "password", "secret", "token"]
        for keyword in sensitive_keywords:
            assert keyword not in response_text, f"Sensitive keyword '{keyword}' found in response"

    def test_get_config_features_structure(self, client):
        """Test that features section has expected structure."""
        response = client.get("/api/config")
        data = response.json()

        features = data["features"]
        expected_features = ["enable_cde", "enable_pubmed", "enable_ich_m13a", "enable_nmpa"]

        for feature in expected_features:
            assert feature in features
            assert isinstance(features[feature], bool)

    def test_get_config_port_is_integer(self, client):
        """Test that port is returned as integer."""
        response = client.get("/api/config")
        data = response.json()

        assert isinstance(data["port"], int)
        assert data["port"] > 0
        assert data["port"] < 65536


class TestGetStats:
    """Tests for GET /api/stats endpoint."""

    def test_get_stats_returns_info(self, client):
        """Test that /api/stats returns statistics info."""
        response = client.get("/api/stats")

        assert response.status_code == 200
        data = response.json()

        assert "tasks" in data
        assert "storage" in data
        assert "recent_drugs" in data
        assert "server_time" in data

    def test_get_stats_tasks_structure(self, client):
        """Test that tasks section has expected structure."""
        response = client.get("/api/stats")
        data = response.json()

        tasks = data["tasks"]
        expected_fields = ["total", "pending", "running", "completed"]

        for field in expected_fields:
            assert field in tasks
            assert isinstance(tasks[field], int)
            assert tasks[field] >= 0

    def test_get_stats_storage_structure(self, client):
        """Test that storage section has expected structure."""
        response = client.get("/api/stats")
        data = response.json()

        storage = data["storage"]
        expected_fields = ["output_dir", "output_size_bytes", "output_size_mb"]

        for field in expected_fields:
            assert field in storage

    def test_get_stats_server_time_is_float(self, client):
        """Test that server_time is a valid timestamp."""
        response = client.get("/api/stats")
        data = response.json()

        assert isinstance(data["server_time"], (int, float))
        assert data["server_time"] > 0

    def test_get_stats_recent_drugs_is_list(self, client):
        """Test that recent_drugs is a list."""
        response = client.get("/api/stats")
        data = response.json()

        assert isinstance(data["recent_drugs"], list)


class TestGetRecentTasks:
    """Tests for GET /api/tasks/recent endpoint."""

    def test_get_recent_tasks_returns_list(self, client):
        """Test that /api/tasks/recent returns a list."""
        response = client.get("/api/tasks/recent")

        assert response.status_code == 200
        data = response.json()

        assert isinstance(data, list)

    def test_get_recent_tasks_default_limit(self, client):
        """Test that default limit is 20."""
        response = client.get("/api/tasks/recent")
        data = response.json()

        assert len(data) <= 20

    def test_get_recent_tasks_custom_limit(self, client):
        """Test that custom limit parameter works."""
        response = client.get("/api/tasks/recent?limit=5")
        data = response.json()

        assert len(data) <= 5

    def test_get_recent_tasks_limit_max(self, client):
        """Test that limit cannot exceed 100."""
        response = client.get("/api/tasks/recent?limit=200")

        assert response.status_code == 422

    def test_get_recent_tasks_limit_min(self, client):
        """Test that limit cannot be less than 1."""
        response = client.get("/api/tasks/recent?limit=0")

        assert response.status_code == 422

    def test_get_recent_tasks_structure(self, client):
        """Test that each task has required fields."""
        response = client.get("/api/tasks/recent")
        data = response.json()

        expected_fields = ["task_id", "drug_name", "status", "created_at", "updated_at"]

        if len(data) > 0:
            for task in data:
                for field in expected_fields:
                    assert field in task


class TestSourcesIntegration:
    """Integration tests for sources API."""

    def test_sources_and_check_consistency(self, client):
        """Test that /api/sources and /api/sources/check have consistent source IDs."""
        sources_response = client.get("/api/sources")
        check_response = client.get("/api/sources/check")

        sources_data = sources_response.json()
        check_data = check_response.json()

        source_ids = {s["id"] for s in sources_data["sources"]}
        check_ids = {s["id"] for s in check_data["sources"]}

        check_ids_without_llm = check_ids - {"llm"}
        assert source_ids.issuperset(check_ids_without_llm)

    def test_config_features_match_sources(self, client):
        """Test that config features match source enabled status."""
        config_response = client.get("/api/config")
        sources_response = client.get("/api/sources")

        config_data = config_response.json()
        sources_data = sources_response.json()

        feature_to_source = {
            "enable_cde": "cde",
            "enable_pubmed": "pubmed",
            "enable_ich_m13a": "ich_m13a",
            "enable_nmpa": "nmpa"
        }

        for feature, source_id in feature_to_source.items():
            source = next(
                (s for s in sources_data["sources"] if s["id"] == source_id),
                None
            )
            if source:
                assert source["enabled"] == config_data["features"][feature]

    def test_stats_tasks_consistent_with_tasks_endpoint(self, client):
        """Test that stats task counts are consistent."""
        stats_response = client.get("/api/stats")
        tasks_response = client.get("/tasks")

        stats_data = stats_response.json()
        tasks_data = tasks_response.json()

        assert stats_data["tasks"]["total"] == tasks_data["count"]
