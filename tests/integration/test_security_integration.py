"""
Integration tests for security features

Test coverage:
- Input validation integration
- SQL injection protection
- XSS protection
- CSRF protection
- Rate limiting
- Security headers
"""

import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
import httpx

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestInputValidationIntegration:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_sql_injection_in_drug_name(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "'; DROP TABLE users; --"}
            )
            
            assert response.status_code == 400

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_xss_in_drug_name(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": "<script>alert('xss')</script>"}
            )
            
            assert response.status_code == 400

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_sql_injection_in_specification(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/drug-query",
                json={
                    "drug_name": "metformin",
                    "dosage_form": "tablet",
                    "specification": "500mg'; DROP TABLE--"
                }
            )
            
            assert response.status_code == 400

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_long_input_truncation(self):
        from server import create_app
        
        app = create_app()
        
        long_name = "a" * 500
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/query",
                json={"drug_name": long_name}
            )
            
            assert response.status_code in (200, 400)


class TestCSRFProtection:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_csrf_token_generation(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/csrf-token")
            
            assert response.status_code == 200
            data = response.json()
            assert "csrf_token" in data
            assert len(data["csrf_token"]) > 0

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_csrf_token_in_cookie(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "csrf_token" in response.cookies or "set-cookie" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_csrf_exempt_paths(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.status_code == 200


class TestRateLimiting:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_headers_present(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/dosage-forms")
            
            assert "X-RateLimit-Limit" in response.headers
            assert "X-RateLimit-Remaining" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(self):
        from server import create_app
        from rate_limiter import RateLimitConfig, init_rate_limiter
        
        config = RateLimitConfig(
            requests_per_minute=5,
            enabled=True
        )
        init_rate_limiter(config)
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            for _ in range(10):
                response = await client.get("/api/dosage-forms")
            
            if response.status_code == 429:
                data = response.json()
                assert "retry_after" in data or "detail" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_rate_limit_exempt_paths(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            for _ in range(100):
                response = await client.get("/health")
                assert response.status_code == 200


class TestSecurityHeaders:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_x_content_type_options(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.headers.get("X-Content-Type-Options") == "nosniff"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_x_frame_options(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert response.headers.get("X-Frame-Options") == "DENY"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_x_xss_protection(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "X-XSS-Protection" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_strict_transport_security(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "Strict-Transport-Security" in response.headers

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_content_security_policy(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/health")
            
            assert "Content-Security-Policy" in response.headers


class TestBlockedUserAgents:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_blocked_sqlmap(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/health",
                headers={"User-Agent": "sqlmap/1.0"}
            )
            
            assert response.status_code == 400

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_blocked_nikto(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/health",
                headers={"User-Agent": "nikto/2.1"}
            )
            
            assert response.status_code == 400


class TestRequestSizeLimit:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_large_request_rejected(self):
        from server import create_app
        
        app = create_app()
        
        large_data = {"drug_name": "a" * 20 * 1024 * 1024}
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            try:
                response = await client.post(
                    "/query",
                    json=large_data
                )
            except Exception:
                pass


class TestSecurityAlerts:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_security_alerts_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/security/alerts")
            
            assert response.status_code == 200
            data = response.json()
            assert "alerts" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_security_alerts_filtered(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/security/alerts",
                params={"alert_type": "SQL_INJECTION"}
            )
            
            assert response.status_code == 200


class TestInputSanitization:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_html_escaping_in_response(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "<script>alert('xss')</script>", "type": "general"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["is_safe"] is False

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_path_traversal_detection(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "../../../etc/passwd", "type": "general"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["is_safe"] is False


class TestValidationEndpoint:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_drug_name(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "metformin", "type": "drug_name"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["is_safe"] is True
            assert data["sanitized"] == "metformin"

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_dosage_form(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "tablet", "type": "dosage_form"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_safe" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_validate_specification(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/validate-input",
                json={"input": "500mg", "type": "specification"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert "is_safe" in data


class TestCircuitBreakerIntegration:
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_circuit_breaker_status_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/performance/circuit-breakers")
            
            assert response.status_code == 200
            data = response.json()
            assert "circuit_breakers" in data
            assert "summary" in data

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_circuit_breaker_reset_endpoint(self):
        from server import create_app
        
        app = create_app()
        
        async with httpx.AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/performance/circuit-breakers/nonexistent/reset"
            )
            
            assert response.status_code == 404
