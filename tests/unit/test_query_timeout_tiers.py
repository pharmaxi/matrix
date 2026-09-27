import pytest
from unittest.mock import AsyncMock


@pytest.mark.asyncio
async def test_fast_source_gets_short_timeout():
    import main
    mock_fn = AsyncMock(return_value={"status": "success", "drug_name": "test", "source": "FDA"})
    result = await main.safe_query("FDA", mock_fn, "metformin", timeout_seconds=10)
    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_slow_source_gets_long_timeout():
    import main
    mock_fn = AsyncMock(return_value={"status": "success", "drug_name": "test", "source": "CDE"})
    result = await main.safe_query("CDE临床试验", mock_fn, "metformin", timeout_seconds=60)
    assert result["status"] == "success"


def test_timeout_tier_config_exists():
    import config
    assert hasattr(config, "DATASOURCE_TIMEOUT_TIERS"), "config missing DATASOURCE_TIMEOUT_TIERS"


def test_timeout_tier_has_fast_medium_slow():
    import config
    tiers = getattr(config, "DATASOURCE_TIMEOUT_TIERS", {})
    assert "fast" in tiers, "missing 'fast' tier"
    assert "medium" in tiers, "missing 'medium' tier"
    assert "slow" in tiers, "missing 'slow' tier"
