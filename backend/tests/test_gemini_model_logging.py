"""Gemini logs name the requested model and the one Google reports, and nothing private."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.main import app
from app.services import gemini_service
from app.services.gemini_service import GeminiEmptyResponseError, GeminiServiceError

REQUESTED = "example-model-a"
REPORTED = "example-model-b"
KEY = "test-fake-key-do-not-leak"
PROMPT = "private question about my street"
RULES = "private system rules"
ANSWER = "private generated answer"


@pytest.fixture
def generate(monkeypatch):
    sdk = MagicMock()
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setenv("GEMINI_MODEL", REQUESTED)
    monkeypatch.setattr(gemini_service, "_get_client", MagicMock(return_value=sdk))
    return sdk.models.generate_content


def reply(text=ANSWER, finish_reason="STOP", **fields):
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=finish_reason)], **fields)


def call():
    return gemini_service.generate_text(PROMPT, system_instruction=RULES)


def only_record(caplog):
    records = [r for r in caplog.records if r.name == gemini_service.logger.name]
    assert len(records) == 1
    for private in (KEY, PROMPT, RULES, ANSWER):
        assert private not in caplog.text
    return records[0]


@pytest.mark.parametrize("reported, level", [(REPORTED, logging.WARNING), (REQUESTED, logging.INFO),
                                             (f"models/{REQUESTED}", logging.INFO)])
def test_success_logs_both_names(generate, caplog, reported, level):
    generate.return_value = reply(model_version=reported)

    with caplog.at_level("DEBUG"):
        result = call()

    record = only_record(caplog)
    assert record.getMessage() == (
        f"Gemini request succeeded: requested_model={REQUESTED} reported_model={reported}"
    )
    assert record.levelno == level
    # Callers still receive the requested name.
    assert (result.text, result.model) == (ANSWER, REQUESTED)


@pytest.mark.parametrize("fields", [
    {}, {"model_version": None}, {"model_version": ""}, {"model_version": "  "},
    {"model_version": 7}, {"model_version": MagicMock()},
    {"model_version": "example\nERROR forged line"}, {"model_version": ANSWER}, {"model_version": "a" * 201},
])
def test_missing_or_unusable_reported_name_is_unavailable(generate, caplog, fields):
    generate.return_value = reply(**fields)

    with caplog.at_level("DEBUG"):
        assert call().text == ANSWER

    record = only_record(caplog)
    assert record.getMessage() == (
        f"Gemini request succeeded: requested_model={REQUESTED} reported_model=unavailable"
    )
    assert record.levelno == logging.WARNING


@pytest.mark.parametrize("error, start", [
    (genai_errors.ServerError(503, {"error": {"status": "UNAVAILABLE", "message": PROMPT}}), "Gemini API error: code=503"),
    (genai_errors.ClientError(404, {"error": {"status": "NOT_FOUND", "message": KEY}}), "Gemini API error: code=404"),
    (genai_errors.ClientError(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}), "Gemini API error: code=429"),
    (httpx2.ReadTimeout(PROMPT), "Gemini request timed out after 30.0s"),
    (httpx2.ConnectError(KEY), "Gemini network error: ConnectError"),
    (TypeError(ANSWER), "Unexpected error calling Gemini: TypeError"),
])
def test_failed_request_does_not_invent_a_reported_name(generate, caplog, error, start):
    generate.side_effect = error

    with caplog.at_level("DEBUG"), pytest.raises(Exception) as raised:
        call()

    assert isinstance(raised.value, (GeminiServiceError, gemini_service.GeminiConfigurationError))
    message = only_record(caplog).getMessage()
    assert message.startswith(start)
    assert message.endswith(f"requested_model={REQUESTED} reported_model=unavailable")


@pytest.mark.parametrize("response, error, start", [
    (reply(text=" ", model_version=REPORTED), GeminiEmptyResponseError, "Gemini returned an empty response:"),
    (reply(finish_reason="MAX_TOKENS", model_version=REPORTED), GeminiServiceError, "Gemini stopped early: reason=MAX_TOKENS"),
])
def test_unusable_reply_logs_the_reported_name(generate, caplog, response, error, start):
    generate.return_value = response

    with caplog.at_level("DEBUG"), pytest.raises(error):
        call()

    message = only_record(caplog).getMessage()
    assert message.startswith(start)
    assert message.endswith(f"requested_model={REQUESTED} reported_model={REPORTED}")
    assert "succeeded" not in caplog.text


def test_reported_name_is_read_from_a_real_sdk_response(generate, caplog):
    """The SDK's own response type, so a renamed field would be noticed."""
    generate.return_value = genai_types.GenerateContentResponse.model_validate({
        "candidates": [{"content": {"role": "model", "parts": [{"text": ANSWER}]}, "finishReason": "STOP"}],
        "modelVersion": REPORTED,
    })

    with caplog.at_level("DEBUG"):
        assert call().text == ANSWER

    assert only_record(caplog).getMessage().endswith(f"reported_model={REPORTED}")


def test_api_response_does_not_include_the_reported_name(generate):
    generate.return_value = reply(model_version=REPORTED)

    response = TestClient(app).post("/api/ai/test", json={"prompt": PROMPT})

    assert response.json() == {"response": ANSWER, "model": REQUESTED}
