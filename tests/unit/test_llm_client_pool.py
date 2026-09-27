import pytest
from unittest.mock import patch, MagicMock
import sys


@pytest.fixture(autouse=True)
def _reset_clients():
    import llm_integration
    llm_integration._anthropic_client = None
    llm_integration._openai_client = None
    llm_integration._openai_compatible_client = None
    yield
    llm_integration._anthropic_client = None
    llm_integration._openai_client = None
    llm_integration._openai_compatible_client = None


def test_anthropic_client_is_singleton():
    import config
    config.ANTHROPIC_API_KEY = "test-key-for-singleton-check"
    mock_anthropic_cls = MagicMock()
    mock_instance = MagicMock()
    mock_anthropic_cls.return_value = mock_instance
    with patch.dict(sys.modules, {"anthropic": MagicMock(Anthropic=mock_anthropic_cls)}):
        import llm_integration
        llm_integration._anthropic_client = None
        client_a = llm_integration._get_anthropic_client()
        client_b = llm_integration._get_anthropic_client()
        assert client_a is client_b, "Anthropic client should be reused (singleton)"
        assert mock_anthropic_cls.call_count == 1, "Anthropic() should be called only once"


def test_openai_client_is_singleton():
    import config
    config.OPENAI_API_KEY = "test-key-for-singleton-check"
    import llm_integration
    client_a = llm_integration._get_openai_client()
    client_b = llm_integration._get_openai_client()
    assert client_a is client_b, "OpenAI client should be reused (singleton)"


def test_anthropic_client_raises_without_key():
    import config
    config.ANTHROPIC_API_KEY = ""
    import llm_integration
    llm_integration._anthropic_client = None
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        llm_integration._get_anthropic_client()


def test_openai_client_raises_without_key():
    import config
    config.OPENAI_API_KEY = ""
    import llm_integration
    llm_integration._openai_client = None
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        llm_integration._get_openai_client()
