"""
Tests for dosage form and specification endpoints.

Test coverage:
- GET /api/dosage-forms returns dosage form list
- GET /api/specifications returns specification list for a dosage form
- POST /api/validate validates parameters correctly
- POST /api/validate/dosage-form validates dosage form
- POST /api/validate/specification validates specification
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestDosageFormsEndpoint:
    """Tests for GET /api/dosage-forms endpoint."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    def test_get_dosage_forms_returns_list(self, client):
        """Test GET /api/dosage-forms returns dosage form list."""
        response = client.get("/api/dosage-forms")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert "data" in data
        assert isinstance(data["data"], list)
        assert len(data["data"]) > 0

    def test_get_dosage_forms_grouped_by_category(self, client):
        """Test that dosage forms are grouped by category."""
        response = client.get("/api/dosage-forms")
        
        assert response.status_code == 200
        data = response.json()
        
        groups = data["data"]
        for group in groups:
            assert "type" in group
            assert group["type"] == "group"
            assert "label" in group
            assert "options" in group
            assert isinstance(group["options"], list)

    def test_get_dosage_forms_contains_common_forms(self, client):
        """Test that common dosage forms are present."""
        response = client.get("/api/dosage-forms")
        
        assert response.status_code == 200
        data = response.json()
        
        all_codes = []
        for group in data["data"]:
            for option in group["options"]:
                all_codes.append(option["value"])
        
        assert "tablet" in all_codes
        assert "capsule" in all_codes
        assert "injection" in all_codes

    def test_get_dosage_forms_option_structure(self, client):
        """Test that each dosage form option has required fields."""
        response = client.get("/api/dosage-forms")
        
        assert response.status_code == 200
        data = response.json()
        
        for group in data["data"]:
            for option in group["options"]:
                assert "value" in option
                assert "label" in option
                assert "description" in option
                assert "common_units" in option


class TestSpecificationsEndpoint:
    """Tests for GET /api/specifications endpoint."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    def test_get_specifications_for_tablet(self, client):
        """Test GET /api/specifications returns specification list for tablet."""
        response = client.get("/api/specifications?dosage_form=tablet")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert data["dosage_form"] == "tablet"
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_get_specifications_contains_common_specs(self, client):
        """Test that common specifications are present for tablet."""
        response = client.get("/api/specifications?dosage_form=tablet")
        
        assert response.status_code == 200
        data = response.json()
        
        spec_values = [spec["value"] for spec in data["data"]]
        
        assert "10mg" in spec_values or "20mg" in spec_values or "50mg" in spec_values

    def test_get_specifications_for_injection(self, client):
        """Test GET /api/specifications returns specification list for injection."""
        response = client.get("/api/specifications?dosage_form=injection")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert data["dosage_form"] == "injection"
        assert "data" in data

    def test_get_specifications_empty_for_invalid_form(self, client):
        """Test GET /api/specifications returns empty list for unknown dosage form."""
        response = client.get("/api/specifications?dosage_form=unknown_form_xyz")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["status"] == "success"
        assert data["dosage_form"] == "unknown_form_xyz"
        assert data["data"] == []

    def test_get_specifications_missing_dosage_form(self, client):
        """Test GET /api/specifications without dosage_form parameter returns 422."""
        response = client.get("/api/specifications")
        
        assert response.status_code == 422

    def test_get_specifications_option_structure(self, client):
        """Test that each specification option has required fields."""
        response = client.get("/api/specifications?dosage_form=tablet")
        
        assert response.status_code == 200
        data = response.json()
        
        for spec in data["data"]:
            assert "value" in spec
            assert "label" in spec


class TestValidateEndpoint:
    """Tests for POST /api/validate endpoint."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    def test_validate_valid_params(self, client):
        """Test POST /api/validate validates parameters correctly."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "metformin",
                "dosage_form": "tablet",
                "specification": "500mg"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["errors"] == []
        assert data["normalized_data"] is not None
        assert data["normalized_data"]["drug_name"] == "metformin"

    def test_validate_missing_drug_name(self, client):
        """Test POST /api/validate with missing drug name returns error."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "",
                "dosage_form": "tablet",
                "specification": "500mg"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert len(data["errors"]) > 0
        assert any("药品名称" in err for err in data["errors"])

    def test_validate_missing_dosage_form(self, client):
        """Test POST /api/validate with missing dosage form returns error."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "metformin",
                "dosage_form": "",
                "specification": "500mg"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert len(data["errors"]) > 0
        assert any("剂型" in err for err in data["errors"])

    def test_validate_invalid_specification_format(self, client):
        """Test POST /api/validate with invalid specification format returns error."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "metformin",
                "dosage_form": "tablet",
                "specification": "500"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert len(data["errors"]) > 0
        assert any("单位" in err for err in data["errors"])

    def test_validate_normalizes_dosage_form(self, client):
        """Test that validation normalizes dosage form name."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "metformin",
                "dosage_form": "缓释片",
                "specification": "500mg"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["normalized_data"]["dosage_form"] == "缓释片"
        assert data["normalized_data"]["dosage_form_code"] == "sustained_release_tablet"

    def test_validate_empty_specification_optional(self, client):
        """Test that empty specification is allowed (not required)."""
        response = client.post(
            "/api/validate",
            json={
                "drug_name": "metformin",
                "dosage_form": "tablet",
                "specification": ""
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True

    def test_validate_drug_name_too_long(self, client):
        """Test POST /api/validate with too long drug name returns error."""
        long_name = "a" * 101
        response = client.post(
            "/api/validate",
            json={
                "drug_name": long_name,
                "dosage_form": "tablet",
                "specification": "500mg"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert any("100" in err for err in data["errors"])


class TestValidateDosageFormEndpoint:
    """Tests for POST /api/validate/dosage-form endpoint."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    def test_validate_dosage_form_valid(self, client):
        """Test POST /api/validate/dosage-form validates dosage form."""
        response = client.post("/api/validate/dosage-form?dosage_form=tablet")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["error"] == ""
        assert data["matched"] is not None
        assert data["matched"]["code"] == "tablet"
        assert data["matched"]["name"] == "片剂"

    def test_validate_dosage_form_by_chinese_name(self, client):
        """Test validating dosage form by Chinese name."""
        response = client.post("/api/validate/dosage-form?dosage_form=片剂")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["matched"]["code"] == "tablet"

    def test_validate_dosage_form_by_alias(self, client):
        """Test validating dosage form by alias."""
        response = client.post("/api/validate/dosage-form?dosage_form=胶囊")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["matched"]["code"] == "capsule"

    def test_validate_dosage_form_empty(self, client):
        """Test validating empty dosage form returns error."""
        response = client.post("/api/validate/dosage-form?dosage_form=")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert "空" in data["error"]
        assert data["matched"] is None

    def test_validate_dosage_form_custom(self, client):
        """Test validating custom dosage form."""
        response = client.post("/api/validate/dosage-form?dosage_form=custom_form")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["matched"] is None

    def test_validate_dosage_form_missing_param(self, client):
        """Test POST /api/validate/dosage-form without parameter returns 422."""
        response = client.post("/api/validate/dosage-form")
        
        assert response.status_code == 422


class TestValidateSpecificationEndpoint:
    """Tests for POST /api/validate/specification endpoint."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        return TestClient(app)

    def test_validate_specification_valid(self, client):
        """Test POST /api/validate/specification validates specification."""
        response = client.post("/api/validate/specification?specification=500mg")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["error"] == ""
        assert data["matched"] is not None
        assert data["matched"]["value"] == "500"
        assert data["matched"]["unit"] == "mg"

    def test_validate_specification_with_dosage_form(self, client):
        """Test validating specification with dosage form context."""
        response = client.post(
            "/api/validate/specification?specification=10mg&dosage_form=tablet"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["matched"] is not None

    def test_validate_specification_missing_unit(self, client):
        """Test validating specification without unit returns error."""
        response = client.post("/api/validate/specification?specification=500")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert "单位" in data["error"]
        assert data["matched"] is None

    def test_validate_specification_invalid_format(self, client):
        """Test validating specification with invalid format returns error."""
        response = client.post("/api/validate/specification?specification=abc123")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == False
        assert data["matched"] is None

    def test_validate_specification_empty(self, client):
        """Test validating empty specification is allowed."""
        response = client.post("/api/validate/specification?specification=")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_valid"] == True
        assert data["matched"] is None

    def test_validate_specification_various_units(self, client):
        """Test validating specifications with various valid units."""
        valid_specs = ["10mg", "5ml", "100µg", "2%", "50mg/ml", "1g"]
        
        for spec in valid_specs:
            response = client.post(f"/api/validate/specification?specification={spec}")
            
            assert response.status_code == 200
            data = response.json()
            assert data["is_valid"] == True, f"Failed for spec: {spec}"

    def test_validate_specification_missing_param(self, client):
        """Test POST /api/validate/specification without parameter returns 422."""
        response = client.post("/api/validate/specification")
        
        assert response.status_code == 422


class TestDosageSpecEndpointsAsync:
    """Async tests for dosage and specification endpoints."""

    @pytest.fixture
    def app(self):
        """Create a FastAPI test app."""
        from server import create_app
        return create_app()

    @pytest.mark.asyncio
    async def test_get_dosage_forms_async(self, app):
        """Test async GET /api/dosage-forms."""
        import httpx
        from httpx._transports.asgi import ASGITransport
        
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/dosage-forms")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"

    @pytest.mark.asyncio
    async def test_get_specifications_async(self, app):
        """Test async GET /api/specifications."""
        import httpx
        from httpx._transports.asgi import ASGITransport
        
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/specifications?dosage_form=tablet")
            
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "success"

    @pytest.mark.asyncio
    async def test_validate_async(self, app):
        """Test async POST /api/validate."""
        import httpx
        from httpx._transports.asgi import ASGITransport
        
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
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
            assert data["is_valid"] == True
