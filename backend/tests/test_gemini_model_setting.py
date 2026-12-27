"""The suggested Gemini model lives in ``.env.example`` only, and GEMINI_MODEL decides which is used."""

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from dotenv import dotenv_values

from app.services import gemini_service, qa_service, query_translation

BACKEND = Path(__file__).resolve().parents[1]
TEMPLATE_MODEL = dotenv_values(BACKEND / ".env.example")["GEMINI_MODEL"]


@pytest.fixture
def sdk(monkeypatch):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="Hello")
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setattr(gemini_service, "_get_client", MagicMock(return_value=client))
    return client


def test_template_and_readme_suggest_the_same_model():
    assert TEMPLATE_MODEL == "gemini-3.8-flash"
    readme = (BACKEND.parent / "README.md").read_text(encoding="utf-8")
    assert set(re.findall(r"gemini-\d[\w.-]*\w", readme)) == {TEMPLATE_MODEL}


@pytest.mark.parametrize("model", [TEMPLATE_MODEL, "gemini-another-model"])
def test_environment_decides_the_model(sdk, monkeypatch, model):
    monkeypatch.setenv("GEMINI_MODEL", f" {model} ")

    assert gemini_service.generate_text("Hi").model == model
    assert sdk.models.generate_content.call_args.kwargs["model"] == model


def test_there_is_no_fallback_model_in_the_code(sdk, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    with pytest.raises(gemini_service.GeminiConfigurationError):
        gemini_service.generate_text("Hi")
    sdk.models.generate_content.assert_not_called()

    for path in (BACKEND / "app").rglob("*.py"):
        assert not re.search(r"gemini-\d", path.read_text(encoding="utf-8")), path


def test_settings_sent_are_ones_the_suggested_model_accepts(sdk, monkeypatch):
    """gemini-3.8-flash rejects MINIMAL thinking and out-of-range temperatures; neither may be sent."""
    monkeypatch.setenv("GEMINI_MODEL", TEMPLATE_MODEL)

    for temperature, thinking in (
        (qa_service.RAG_TEMPERATURE, None),
        (query_translation.TRANSLATION_TEMPERATURE, query_translation.TRANSLATION_THINKING_LEVEL),
    ):
        gemini_service.generate_text(
            "Hi", system_instruction="Rules.", temperature=temperature, thinking_level=thinking
        )
        config = sdk.models.generate_content.call_args.kwargs["config"]
        assert 0.0 <= config.temperature <= 2.0
        assert config.thinking_config is None
        assert set(config.model_dump(exclude_none=True)) <= {"system_instruction", "temperature", "http_options"}
