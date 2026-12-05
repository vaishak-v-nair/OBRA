"""Explicit local dotenv selection; synthetic keys only, no database/provider calls."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from orba import config
from orba.config import Settings


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch, tmp_path):
    for name in list(config.os.environ):
        if name.startswith("ORBA_") or name in {
            "GEMINI_API_KEY",
            "DATABASE_URL",
            "DATABASE_URL_FILE",
            "WEB_ORIGIN",
            "COOKIE_SECURE",
            "REGISTRATION_ENABLED",
        }:
            monkeypatch.delenv(name, raising=False)
    # Never inherit the operator's real checkout dotenv while exercising selection.
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / "checkout.env")


def select_runtime(monkeypatch, tmp_path, content):
    path = tmp_path / "runtime.env"
    path.write_text(content, encoding="utf-8")
    monkeypatch.setenv("ORBA_RUNTIME_ENV_FILE", str(path))
    return path


def test_local_runtime_file_loads_supported_gemini_without_copy_or_nvidia_adapter(
    monkeypatch, tmp_path
):
    path = select_runtime(
        monkeypatch,
        tmp_path,
        "GEMINI_API_KEY=synthetic-gemini\nORBA_PM_MODEL=gemini-3.8-flash\n"
        "NVIDIA_NIM_KEY=synthetic-unused-nvidia\n",
    )
    original = path.read_bytes()
    settings = Settings()
    assert settings.pm_configured
    assert settings.pm_api_key.get_secret_value() == "synthetic-gemini"
    assert settings.pm_model == "gemini-3.8-flash"
    assert settings.architect_model is None
    # Local mode reuses the Gemini key/model for delivery unless set separately.
    assert settings.implementation_model == "gemini-3.8-flash"
    assert settings.implementation_api_key.get_secret_value() == "synthetic-gemini"
    assert not hasattr(settings, "nvidia_nim_key")
    # Architecture reuses the PM model when no separate model is configured.
    assert settings.effective_architect_model == "gemini-3.8-flash"
    assert settings.architect_settings().pm_configured
    assert path.read_bytes() == original


def test_selected_file_replaces_implicit_checkout_dotenv(monkeypatch, tmp_path):
    Path(Settings.model_config["env_file"]).write_text(
        "ORBA_IMPLEMENTATION_API_KEY=synthetic-implicit\n", encoding="utf-8"
    )
    select_runtime(monkeypatch, tmp_path, "ORBA_PM_MODEL=gemini-3.8-flash\n")
    assert Settings().implementation_api_key is None


@pytest.mark.parametrize("alias", ["ORBA_PM_API_KEY", "GEMINI_API_KEY"])
def test_process_environment_overrides_selected_file_and_fixed_database(
    monkeypatch, tmp_path, alias
):
    select_runtime(
        monkeypatch,
        tmp_path,
        "ORBA_PM_API_KEY=synthetic-file-key\nORBA_PM_MODEL=gemini-3.8-flash\n"
        "DATABASE_URL=postgresql+psycopg://synthetic:synthetic@unused.invalid/unused\n",
    )
    database = "postgresql+psycopg://orba:orba_local@127.0.0.1:54329/orba"
    monkeypatch.setenv("DATABASE_URL", database)
    monkeypatch.setenv(alias, "synthetic-process-key")
    settings = Settings()
    assert settings.database_url == database
    assert settings.pm_api_key.get_secret_value() == "synthetic-process-key"
    assert Settings(pm_api_key="synthetic-explicit-key").pm_api_key.get_secret_value() == (
        "synthetic-explicit-key"
    )


def test_empty_process_provider_overrides_prevent_dotenv_generation_configuration(
    monkeypatch, tmp_path
):
    select_runtime(
        monkeypatch,
        tmp_path,
        "GEMINI_API_KEY=synthetic-file-key\nORBA_PM_MODEL=gemini-3.8-flash\n",
    )
    for name in ("ORBA_PM_API_KEY", "GEMINI_API_KEY", "ORBA_PM_MODEL"):
        monkeypatch.setenv(name, "")
    assert not Settings().pm_configured


def test_protected_secret_file_still_overrides_selected_dotenv(monkeypatch, tmp_path):
    select_runtime(monkeypatch, tmp_path, "ORBA_PM_API_KEY=synthetic-dotenv-key\n")
    secret = tmp_path / "protected-key"
    secret.write_text("synthetic-protected-key", encoding="utf-8")
    monkeypatch.setenv("ORBA_PM_API_KEY_FILE", str(secret))
    assert Settings().pm_api_key.get_secret_value() == "synthetic-protected-key"


def test_explicit_no_dotenv_disables_local_selection(monkeypatch, tmp_path):
    select_runtime(
        monkeypatch,
        tmp_path,
        "GEMINI_API_KEY=synthetic-file-key\nORBA_PM_MODEL=gemini-3.8-flash\n",
    )
    settings = Settings(_env_file=None)
    assert settings.pm_api_key is None and settings.pm_model is None


@pytest.mark.parametrize("kind", ["relative", "missing", "directory", "empty", "unc"])
def test_invalid_selected_path_fails_without_echoing_input(monkeypatch, tmp_path, kind):
    paths = {
        "relative": "synthetic-private-marker.env",
        "missing": str(tmp_path / "synthetic-private-marker.env"),
        "directory": str(tmp_path / "synthetic-private-marker"),
        "empty": "",
        "unc": r"\\synthetic-private-marker\share\runtime.env",
    }
    if kind == "directory":
        Path(paths[kind]).mkdir()
    monkeypatch.setenv("ORBA_RUNTIME_ENV_FILE", paths[kind])
    with pytest.raises(ValueError, match="readable absolute local file") as error:
        Settings()
    assert "synthetic-private-marker" not in str(error.value)


def test_invalid_selected_encoding_fails_without_echoing_file_contents(monkeypatch, tmp_path):
    path = tmp_path / "runtime.env"
    path.write_bytes(b"GEMINI_API_KEY=synthetic-private-value\xff")
    monkeypatch.setenv("ORBA_RUNTIME_ENV_FILE", str(path))
    with pytest.raises(ValueError, match="readable absolute local file") as error:
        Settings()
    assert "synthetic-private-value" not in str(error.value)


@pytest.mark.parametrize("mode_source", ["process", "init"])
def test_private_alpha_refuses_selected_file_before_read(monkeypatch, tmp_path, mode_source):
    monkeypatch.setenv("ORBA_RUNTIME_ENV_FILE", str(tmp_path / "not-read.env"))
    arguments = {}
    if mode_source == "process":
        monkeypatch.setenv("ORBA_DEPLOYMENT_MODE", "private_alpha")
    else:
        arguments["deployment_mode"] = "private_alpha"

    def forbidden_source(*args, **kwargs):
        pytest.fail("private_alpha must not read the selected runtime dotenv")

    monkeypatch.setattr(config, "DotEnvSettingsSource", forbidden_source)
    with pytest.raises(ValueError, match="only in local mode"):
        Settings(**arguments)


def test_selected_file_cannot_enable_private_alpha(monkeypatch, tmp_path):
    select_runtime(monkeypatch, tmp_path, "ORBA_DEPLOYMENT_MODE=private_alpha\n")
    with pytest.raises(ValueError, match="only in local mode"):
        Settings()


def test_unsupported_model_stays_rejected_without_secret_echo(monkeypatch, tmp_path):
    select_runtime(
        monkeypatch,
        tmp_path,
        "GEMINI_API_KEY=synthetic-private-value\nORBA_PM_MODEL=gemini-unreviewed\n",
    )
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "synthetic-private-value" not in str(error.value)
