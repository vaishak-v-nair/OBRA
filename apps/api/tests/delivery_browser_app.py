"""Test-only configuration sentinel; provider requests are denied, not simulated."""

from pydantic import SecretStr

from tests.no_generation_app import create_no_generation_app


def create_delivery_browser_app():
    app = create_no_generation_app()
    app.state.settings = app.state.settings.model_copy(
        update={
            "implementation_model": "gemini-test-explicit",
            "implementation_api_key": SecretStr("synthetic-test-sentinel-not-a-real-key"),
        }
    )
    return app
