from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
import google.genai.client as genai_client_module
from google import genai
from google.genai import Client as ImportedGeminiClient  # bound before fixtures run
from google.genai import errors as genai_errors

from app.main import app
from app.services import gemini_service


client = TestClient(app)

FAKE_API_KEY = "test-fake-gemini-key-do-not-leak"
FAKE_MODEL = "gemini-test-model"

# Captured at import, before conftest's autouse fixture replaces it.
REAL_GET_CLIENT = gemini_service._get_client


@pytest.fixture
def gemini_env(monkeypatch):
    """Configure fake credentials and a mocked Gemini client (no network calls)."""
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_API_KEY)
    monkeypatch.setenv("GEMINI_MODEL", FAKE_MODEL)

    mock_client = MagicMock()
    mock_get_client = MagicMock(return_value=mock_client)
    monkeypatch.setattr(gemini_service, "_get_client", mock_get_client)
    return SimpleNamespace(client=mock_client, get_client=mock_get_client)


def test_ai_test_success(gemini_env):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(
        text="  Prepare an emergency kit and move to higher ground.  "
    )

    response = client.post(
        "/api/ai/test",
        json={"prompt": "  Explain flood preparedness in simple English.  "}
    )

    assert response.status_code == 200
    assert response.json() == {
        "response": "Prepare an emergency kit and move to higher ground.",
        "model": FAKE_MODEL,
    }
    gemini_env.get_client.assert_called_once_with(FAKE_API_KEY)
    gemini_env.client.models.generate_content.assert_called_once_with(
        model=FAKE_MODEL,
        contents="Explain flood preparedness in simple English.",
    )
    assert FAKE_API_KEY not in response.text


def test_ai_test_missing_api_key(gemini_env, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]
    gemini_env.get_client.assert_not_called()
    gemini_env.client.models.generate_content.assert_not_called()


def test_ai_test_missing_model(gemini_env, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "   ")

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 503
    gemini_env.client.models.generate_content.assert_not_called()


@pytest.mark.parametrize("prompt", ["", "   ", "\n\t"])
def test_ai_test_empty_prompt(gemini_env, prompt):
    response = client.post("/api/ai/test", json={"prompt": prompt})

    assert response.status_code == 422
    assert "Prompt must not be empty." in response.text
    gemini_env.client.models.generate_content.assert_not_called()


def test_ai_test_gemini_api_failure(gemini_env):
    gemini_env.client.models.generate_content.side_effect = genai_errors.ClientError(
        400,
        {"error": {
            "code": 400,
            "message": f"API key not valid: {FAKE_API_KEY}",
            "status": "INVALID_ARGUMENT",
        }},
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 502
    assert response.json() == {"detail": "The Gemini API request failed."}
    assert FAKE_API_KEY not in response.text


def test_ai_test_gemini_rate_limited(gemini_env):
    gemini_env.client.models.generate_content.side_effect = genai_errors.ClientError(
        429,
        {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 429


def test_ai_test_network_failure(gemini_env):
    gemini_env.client.models.generate_content.side_effect = ConnectionError(
        f"connection failed for key={FAKE_API_KEY}"
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 502
    assert FAKE_API_KEY not in response.text


@pytest.mark.parametrize("empty_text", [None, "", "   \n"])
def test_ai_test_empty_gemini_response(gemini_env, empty_text):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text=empty_text)

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 502
    assert response.json() == {"detail": "Gemini returned an empty response."}


def test_api_key_never_logged(gemini_env, caplog):
    gemini_env.client.models.generate_content.side_effect = genai_errors.ServerError(
        500,
        {"error": {"code": 500, "message": f"internal {FAKE_API_KEY}", "status": "INTERNAL"}},
    )

    with caplog.at_level("DEBUG"):
        response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 502
    assert FAKE_API_KEY not in caplog.text


def test_gemini_client_uses_timeout(monkeypatch):
    mock_client_class = MagicMock()
    monkeypatch.setattr(gemini_service.genai, "Client", mock_client_class)

    # __wrapped__ bypasses lru_cache so no client is cached across tests.
    REAL_GET_CLIENT.__wrapped__(FAKE_API_KEY)

    _, kwargs = mock_client_class.call_args
    assert kwargs["api_key"] == FAKE_API_KEY
    assert kwargs["http_options"].timeout == 30_000


@pytest.mark.parametrize(
    "timeout_error",
    [
        # httpx2 is what google-genai uses by default; httpx only with a custom client.
        httpx2.ReadTimeout("read timed out"),
        httpx2.ConnectTimeout("connect timed out"),
        httpx.ReadTimeout("read timed out"),
        TimeoutError(),
    ],
)
def test_ai_test_gemini_timeout(gemini_env, timeout_error, caplog):
    gemini_env.client.models.generate_content.side_effect = timeout_error

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 504
    assert response.json() == {
        "detail": "The Gemini API request timed out. Please try again later."
    }
    assert "timed out" in caplog.text


@pytest.mark.parametrize("error_class", [httpx2.ConnectError, httpx.ConnectError])
def test_ai_test_httpx_network_failure(gemini_env, error_class):
    gemini_env.client.models.generate_content.side_effect = error_class(
        f"connection refused key={FAKE_API_KEY}"
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 502
    assert response.json() == {"detail": "Could not reach the Gemini API."}
    assert FAKE_API_KEY not in response.text


def test_ai_test_model_not_found(gemini_env, caplog):
    sdk_message = "This model models/gemini-test-model is no longer available to new users."
    gemini_env.client.models.generate_content.side_effect = genai_errors.ClientError(
        404,
        {"error": {"code": 404, "message": sdk_message, "status": "NOT_FOUND"}},
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == 503
    assert "GEMINI_MODEL" in response.json()["detail"]
    assert sdk_message not in response.text
    assert "code=404" in caplog.text


def test_ai_test_unexpected_error(gemini_env, caplog):
    secret_prompt = "my private medical details"
    gemini_env.client.models.generate_content.side_effect = TypeError(
        f"bad argument {FAKE_API_KEY} {secret_prompt}"
    )

    response = client.post("/api/ai/test", json={"prompt": secret_prompt})

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred while calling Gemini."}
    assert "TypeError" in caplog.text
    for sensitive in (FAKE_API_KEY, secret_prompt):
        assert sensitive not in response.text
        assert sensitive not in caplog.text


def test_tests_never_see_real_gemini_credentials():
    """conftest's autouse fixture hides the real .env key and blocks real clients."""
    assert gemini_service._get_api_key() == ""
    assert gemini_service.get_gemini_model() == ""
    with pytest.raises(AssertionError, match="must not create a real Gemini client"):
        gemini_service._get_client("any-key")
    with pytest.raises(AssertionError, match="must not create a real Gemini client"):
        REAL_GET_CLIENT.__wrapped__("any-key")

    response = client.post("/api/ai/test", json={"prompt": "Hello"})
    assert response.status_code == 503


@pytest.mark.parametrize(
    "client_factory",
    [
        lambda: genai.Client(api_key="any-key"),
        lambda: genai_client_module.Client(api_key="any-key"),
        lambda: ImportedGeminiClient(api_key="any-key"),
    ],
    ids=["google.genai.Client", "google.genai.client.Client", "imported Client alias"],
)
def test_real_gemini_client_construction_blocked(client_factory):
    with pytest.raises(AssertionError, match="must not create a real Gemini client"):
        client_factory()


@pytest.mark.parametrize(
    "url",
    [
        "https://generativelanguage.googleapis.com/v1beta/models",
        "https://us-central1-aiplatform.googleapis.com/v1/projects",
    ],
)
@pytest.mark.parametrize("http_client_class", [httpx2.Client, httpx.Client])
def test_http_requests_to_gemini_blocked(http_client_class, url):
    with http_client_class() as http_client:
        with pytest.raises(AssertionError, match="must not call the Gemini API"):
            http_client.get(url)
