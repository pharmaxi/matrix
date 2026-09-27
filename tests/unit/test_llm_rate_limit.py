import pytest


def test_llm_rate_limit_config_exists():
    import config
    assert hasattr(config, "LLM_RATE_LIMIT_PER_HOUR"), "config missing LLM_RATE_LIMIT_PER_HOUR"


def test_llm_rate_limit_enabled_config_exists():
    import config
    assert hasattr(config, "LLM_RATE_LIMIT_ENABLED"), "config missing LLM_RATE_LIMIT_ENABLED"


def test_llm_rate_limit_burst_config_exists():
    import config
    assert hasattr(config, "LLM_RATE_LIMIT_BURST"), "config missing LLM_RATE_LIMIT_BURST"
