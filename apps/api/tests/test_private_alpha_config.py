"""Deployment acceptance configuration; synthetic secrets, no provider calls."""

import json

import pytest
from pydantic import ValidationError

from orba.config import Settings


def alpha(**overrides):
    return Settings(
        _env_file=None,
        deployment_mode="private_alpha",
        database_url="postgresql+psycopg://orba_app:synthetic-deployment-password-123@database/orba_alpha",
        web_origin="https://alpha.example.test",
        cookie_secure=True,
        registration_enabled=False,
        **overrides,
    )


def test_secure_closed_alpha_configuration():
    settings = alpha()
    assert settings.cookie_secure and not settings.registration_enabled
    assert settings.artifact_download_days == 30


@pytest.mark.parametrize(
    "change",
    [
        {"cookie_secure": False},
        {"registration_enabled": True},
        {"web_origin": "http://alpha.example.test"},
        {"web_origin": "https://alpha.example.test/path"},
        {"web_origin": "https://alpha.example.test?token=synthetic"},
        {"web_origin": "https://user:synthetic@alpha.example.test"},
        {
            "database_url": "postgresql+psycopg://postgres:synthetic-deployment-password-123@db/alpha"
        },
        {"database_url": "postgresql+psycopg://orba_app:short@db/alpha"},
        {"artifact_download_days": 0},
        {"artifact_download_days": 366},
    ],
)
def test_alpha_rejects_insecure_configuration(change):
    values = alpha().model_dump()
    values.update(change)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_secret_file_injection_and_conflict(monkeypatch, tmp_path):
    path = tmp_path / "synthetic-secret"
    path.write_text("synthetic-test-value", encoding="utf8")
    monkeypatch.delenv("ORBA_IMPLEMENTATION_API_KEY", raising=False)
    monkeypatch.setenv("ORBA_IMPLEMENTATION_API_KEY_FILE", str(path))
    settings = Settings(_env_file=None)
    assert settings.implementation_api_key.get_secret_value() == "synthetic-test-value"
    monkeypatch.setenv("ORBA_IMPLEMENTATION_API_KEY", "other-synthetic")
    with pytest.raises(ValueError, match="Ambiguous secret"):
        Settings(_env_file=None)


def test_invalid_secret_file_does_not_disclose_content(monkeypatch, tmp_path):
    path = tmp_path / "synthetic-secret"
    path.write_bytes(b"synthetic-value\nunsafe-second-line")
    monkeypatch.delenv("ORBA_IMPLEMENTATION_API_KEY", raising=False)
    monkeypatch.setenv("ORBA_IMPLEMENTATION_API_KEY_FILE", str(path))
    with pytest.raises(ValueError) as error:
        Settings(_env_file=None)
    assert "synthetic-value" not in str(error.value)


def test_private_alpha_does_not_load_checkout_dotenv(monkeypatch, tmp_path):
    path = tmp_path / "environment"
    path.write_text("ORBA_IMPLEMENTATION_API_KEY=synthetic-unwanted", encoding="utf8")
    monkeypatch.setenv("ORBA_DEPLOYMENT_MODE", "private_alpha")
    monkeypatch.setenv("REGISTRATION_ENABLED", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("WEB_ORIGIN", "https://alpha.example.test")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://orba_app:synthetic-deployment-password-123@database/orba_alpha",
    )
    monkeypatch.setenv("ORBA_IMPLEMENTATION_API_KEY", "")
    settings = Settings(_env_file=path)
    assert (
        not settings.implementation_api_key
        or not settings.implementation_api_key.get_secret_value()
    )
    assert "synthetic-unwanted" not in json.dumps(settings.model_dump(), default=str)
