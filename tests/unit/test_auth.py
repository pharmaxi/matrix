import os
import secrets
from pathlib import Path
from unittest.mock import patch

import pytest


def _load_or_create_hmac_secret(secret_file: Path) -> str:
    env_secret = os.getenv("REPORT_HMAC_SECRET") or os.getenv("JWT_SECRET")
    if env_secret:
        return env_secret
    try:
        if secret_file.exists():
            stored = secret_file.read_text().strip()
            if stored:
                return stored
    except OSError:
        pass
    secret = secrets.token_hex(32)
    try:
        secret_file.write_text(secret)
    except OSError:
        pass
    return secret


class TestHmacSecretPersistence:
    def test_env_variable_takes_precedence(self, tmp_path):
        env_val = "env_secret_" + secrets.token_hex(8)
        secret_file = tmp_path / ".hmac_secret"
        secret_file.write_text("file_secret_should_be_ignored")

        with patch.dict(os.environ, {"REPORT_HMAC_SECRET": env_val}):
            result = _load_or_create_hmac_secret(secret_file)

        assert result == env_val

    def test_jwt_secret_fallback(self, tmp_path):
        jwt_val = "jwt_secret_" + secrets.token_hex(8)
        secret_file = tmp_path / ".hmac_secret"
        secret_file.write_text("file_secret_should_be_ignored")

        env = {"JWT_SECRET": jwt_val}
        if "REPORT_HMAC_SECRET" in os.environ:
            env["REPORT_HMAC_SECRET"] = ""

        with patch.dict(os.environ, env, clear=False):
            result = _load_or_create_hmac_secret(secret_file)

        assert result == jwt_val

    def test_loads_from_file(self, tmp_path):
        file_val = "file_secret_" + secrets.token_hex(16)
        secret_file = tmp_path / ".hmac_secret"
        secret_file.write_text(file_val)

        env = {}
        for k in ("REPORT_HMAC_SECRET", "JWT_SECRET"):
            if k in os.environ:
                env[k] = ""

        with patch.dict(os.environ, env, clear=False):
            result = _load_or_create_hmac_secret(secret_file)

        assert result == file_val

    def test_generates_and_saves_to_file(self, tmp_path):
        secret_file = tmp_path / ".hmac_secret"

        env = {}
        for k in ("REPORT_HMAC_SECRET", "JWT_SECRET"):
            if k in os.environ:
                env[k] = ""

        with patch.dict(os.environ, env, clear=False):
            result = _load_or_create_hmac_secret(secret_file)

        assert secret_file.exists()
        saved = secret_file.read_text().strip()
        assert saved == result
        assert len(saved) == 64

    def test_persists_across_reloads(self, tmp_path):
        secret_file = tmp_path / ".hmac_secret"

        env = {}
        for k in ("REPORT_HMAC_SECRET", "JWT_SECRET"):
            if k in os.environ:
                env[k] = ""

        with patch.dict(os.environ, env, clear=False):
            first = _load_or_create_hmac_secret(secret_file)

        with patch.dict(os.environ, env, clear=False):
            second = _load_or_create_hmac_secret(secret_file)

        assert first == second

    def test_empty_file_triggers_regeneration(self, tmp_path):
        secret_file = tmp_path / ".hmac_secret"
        secret_file.write_text("")

        env = {}
        for k in ("REPORT_HMAC_SECRET", "JWT_SECRET"):
            if k in os.environ:
                env[k] = ""

        with patch.dict(os.environ, env, clear=False):
            result = _load_or_create_hmac_secret(secret_file)

        assert len(result) == 64
        assert secret_file.read_text().strip() == result

    def test_whitespace_file_stripped(self, tmp_path):
        file_val = "whitespace_secret_" + secrets.token_hex(8)
        secret_file = tmp_path / ".hmac_secret"
        secret_file.write_text(f"  {file_val}  \n")

        env = {}
        for k in ("REPORT_HMAC_SECRET", "JWT_SECRET"):
            if k in os.environ:
                env[k] = ""

        with patch.dict(os.environ, env, clear=False):
            result = _load_or_create_hmac_secret(secret_file)

        assert result == file_val

    def test_report_hmac_secret_overrides_jwt_secret(self, tmp_path):
        report_val = "report_" + secrets.token_hex(8)
        jwt_val = "jwt_" + secrets.token_hex(8)
        secret_file = tmp_path / ".hmac_secret"

        with patch.dict(os.environ, {
            "REPORT_HMAC_SECRET": report_val,
            "JWT_SECRET": jwt_val,
        }):
            result = _load_or_create_hmac_secret(secret_file)

        assert result == report_val
