"""
Test configuration and fixtures for PharmaIntel tests.
"""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_httpx_response():
    """Create a mock httpx response."""
    def _create_response(json_data: dict, status_code: int = 200):
        response = MagicMock()
        response.status_code = status_code
        response.json.return_value = json_data
        response.raise_for_status = MagicMock()
        if status_code >= 400:
            from httpx import HTTPStatusError
            response.raise_for_status.side_effect = HTTPStatusError(
                message=f"HTTP {status_code}",
                request=MagicMock(),
                response=response
            )
        return response
    return _create_response


@pytest.fixture
def mock_fda_response():
    """Sample FDA openFDA API response."""
    return {
        "meta": {
            "results": {
                "total": 1
            }
        },
        "results": [
            {
                "openfda": {
                    "brand_name": ["LIPITOR"],
                    "generic_name": ["atorvastatin calcium"],
                    "manufacturer_name": ["Pfizer"],
                    "application_number": ["NDA 020702"],
                    "product_ndc": ["0071-0155"],
                    "route": ["Oral"],
                    "product_type": ["HUMAN PRESCRIPTION DRUG"]
                },
                "pharmacokinetics": [
                    "Following oral administration, atorvastatin is rapidly absorbed. "
                    "Cmax is approximately 27 ng/mL. Tmax occurs within 1 to 2 hours. "
                    "The elimination half-life is approximately 14 hours. "
                    "Plasma protein binding is approximately 98%."
                ],
                "adverse_reactions": [
                    "The most common adverse reactions are myalgia, diarrhea, and nausea."
                ],
                "indications_and_usage": [
                    "LIPITOR is indicated for the treatment of hypercholesterolemia."
                ]
            }
        ]
    }


@pytest.fixture
def mock_ema_response():
    """Sample EMA medicines JSON response."""
    return {
        "meta": {
            "disclaimer": "Test data",
            "last_updated": "2026-03-28"
        },
        "data": [
            {
                "name_of_medicine": "Lipitor",
                "active_substance": "atorvastatin",
                "ema_product_number": "EMEA/H/C/000086",
                "medicine_status": "Authorised",
                "therapeutic_area_mesh": "Hypercholesterolemia",
                "atc_code_human": "C10AA05",
                "marketing_authorisation_developer_applicant_holder": "Pfizer",
                "european_commission_decision_date": "27/06/1997",
                "generic": "No",
                "orphan_medicine": "No",
                "biosimilar": "No"
            }
        ]
    }


@pytest.fixture
def mock_pubmed_response():
    """Sample PubMed API response."""
    return {
        "result": {
            "count": "10",
            "idlist": ["12345678", "23456789"]
        },
        "results": {
            "12345678": {
                "title": "Bioequivalence study of atorvastatin",
                "pubdate": "2024",
                "fulljournalname": "Journal of Clinical Pharmacology",
                "pmid": "12345678"
            }
        }
    }


@pytest.fixture
def temp_db(tmp_path):
    """Create a temporary database for testing."""
    from db import Database
    db_path = tmp_path / "test.db"
    db = Database(str(db_path))
    yield db
    try:
        if hasattr(db, 'conn') and db.conn:
            db.conn.close()
    except Exception:
        pass
    try:
        if db_path.exists():
            db_path.unlink()
    except PermissionError:
        pass


@pytest.fixture
def temp_output_dir(tmp_path):
    """Create a temporary output directory for testing."""
    output_dir = tmp_path / "output"
    output_dir.mkdir(exist_ok=True)
    yield output_dir


@pytest.fixture
def temp_cache_dir(tmp_path):
    """Create a temporary cache directory for testing."""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(exist_ok=True)
    yield cache_dir


@pytest.fixture
def mock_llm_response():
    """Mock LLM API response."""
    return {
        "choices": [
            {
                "message": {
                    "content": "# Atorvastatin BE Report\n\nThis is a test report."
                }
            }
        ]
    }


@pytest.fixture(autouse=True)
def reset_config():
    """Reset config before each test."""
    import config
    original_values = {}
    for attr in dir(config):
        if not attr.startswith('_') and attr.isupper():
            original_values[attr] = getattr(config, attr)
    yield
    for attr, value in original_values.items():
        setattr(config, attr, value)


@pytest.fixture
def sample_drug_name():
    """Sample drug name for testing."""
    return "atorvastatin"


@pytest.fixture
def sample_pk_text():
    """Sample PK text for extraction testing."""
    return """
    Pharmacokinetics:
    Following oral administration, the drug is rapidly absorbed.
    Cmax: 150 ng/mL
    Tmax: 2 hours
    AUC0-∞: 1200 ng·h/mL
    t1/2: 12 hours
    Bioavailability: 80%
    Protein binding: 95%
    """


@pytest.fixture
def reset_cache_manager():
    """Reset cache manager before and after each test."""
    import cache_manager
    cache_manager._cache_manager = None
    yield
    cache_manager._cache_manager = None


@pytest.fixture
def reset_rate_limiter():
    """Reset rate limiter before and after each test."""
    import rate_limiter
    rate_limiter._global_rate_limiter = None
    yield
    rate_limiter._global_rate_limiter = None


@pytest.fixture
def reset_circuit_breaker_registry():
    """Reset circuit breaker registry before and after each test."""
    from circuit_breaker import CircuitBreakerRegistry
    registry = CircuitBreakerRegistry()
    registry._circuit_breakers.clear()
    yield
    registry._circuit_breakers.clear()


@pytest.fixture
def reset_health_checker():
    """Reset health checker before and after each test."""
    import health_check
    health_check._health_checker = None
    yield
    health_check._health_checker = None


@pytest.fixture
def clean_security_alerts():
    """Clean security alerts before and after each test."""
    from validation import clear_security_alerts
    clear_security_alerts()
    yield
    clear_security_alerts()


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set mock environment variables for testing."""
    test_env = {
        "ENVIRONMENT": "testing",
        "DEBUG_MODE": "true",
        "LOG_LEVEL": "DEBUG",
        "CACHE_ENABLED": "true",
        "CACHE_TYPE": "memory",
        "CACHE_TTL": "60",
        "RATE_LIMIT_ENABLED": "false",
        "CIRCUIT_BREAKER_ENABLED": "true",
    }
    for key, value in test_env.items():
        monkeypatch.setenv(key, value)
    return test_env


@pytest.fixture
def test_config():
    """Test configuration dictionary."""
    return {
        "drug_name": "metformin",
        "dosage_form": "tablet",
        "specification": "500mg",
        "sources": {
            "fda": True,
            "ema": True,
            "pubmed": True,
        }
    }


@pytest.fixture
def performance_thresholds():
    """Performance test thresholds."""
    return {
        "health_check_max_ms": 100,
        "api_endpoint_max_ms": 500,
        "query_submit_max_ms": 1000,
        "validation_max_ms": 200,
        "error_rate_max_percent": 1.0,
    }


def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "unit: mark test as a unit test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as an integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "e2e: mark test as end-to-end test"
    )
    config.addinivalue_line(
        "markers", "performance: mark test as performance test"
    )
    config.addinivalue_line(
        "markers", "security: mark test as security test"
    )


def pytest_collection_modifyitems(config, items):
    """Modify test collection based on markers."""
    skip_slow = pytest.mark.skip(reason="Skipping slow tests")
    skip_integration = pytest.mark.skip(reason="Skipping integration tests")
    
    for item in items:
        if "slow" in item.keywords and config.getoption("-m") != "slow":
            if config.getoption("-m") and "slow" not in config.getoption("-m"):
                item.add_marker(skip_slow)
        
        if "integration" in item.keywords:
            if config.getoption("-m") and "integration" not in config.getoption("-m"):
                if "not integration" in config.getoption("-m"):
                    item.add_marker(skip_integration)
