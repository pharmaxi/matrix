import pytest
from exceptions import classify_http_error


class TestClassifyHttpError:
    def test_429_rate_limit(self):
        result = classify_http_error(429, "FDA")
        assert result["category"] == "rate_limit"
        assert result["retryable"] is True

    def test_500_server_error(self):
        result = classify_http_error(500, "EMA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_502_server_error(self):
        result = classify_http_error(502, "FDA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_503_server_error(self):
        result = classify_http_error(503, "PMDA")
        assert result["category"] == "server_error"
        assert result["retryable"] is True

    def test_404_not_found(self):
        result = classify_http_error(404, "PubMed")
        assert result["category"] == "not_found"
        assert result["retryable"] is False

    def test_401_auth_error(self):
        result = classify_http_error(401, "FDA")
        assert result["category"] == "auth_error"
        assert result["retryable"] is False

    def test_403_auth_error(self):
        result = classify_http_error(403, "CDE")
        assert result["category"] == "auth_error"
        assert result["retryable"] is False

    def test_200_success(self):
        result = classify_http_error(200, "FDA")
        assert result["category"] == "success"
        assert result["retryable"] is False

    def test_unknown_status_code(self):
        result = classify_http_error(418, "Unknown")
        assert result["category"] == "unknown"
        assert result["retryable"] is False

    def test_source_in_result(self):
        result = classify_http_error(429, "FDA")
        assert result["source"] == "FDA"

    def test_suggestion_present(self):
        result = classify_http_error(429, "FDA")
        assert "suggestion" in result
        assert len(result["suggestion"]) > 0
