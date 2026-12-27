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
from google.genai import types as genai_types

from app.main import app
from app.services import gemini_service
from tests.isolation import RealServiceAccessError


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


@pytest.mark.parametrize("code, status", [(503, "UNAVAILABLE"), (504, "DEADLINE_EXCEEDED")])
def test_ai_test_google_503_and_504_keep_their_status(gemini_env, code, status):
    gemini_env.client.models.generate_content.side_effect = genai_errors.ServerError(
        code, {"error": {"code": code, "message": f"raw {FAKE_API_KEY}", "status": status}}
    )

    response = client.post("/api/ai/test", json={"prompt": "Hello"})

    assert response.status_code == code
    assert "raw" not in response.text and FAKE_API_KEY not in response.text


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
    with pytest.raises(RealServiceAccessError, match="must not create a real Gemini client"):
        gemini_service._get_client("any-key")
    with pytest.raises(RealServiceAccessError, match="must not create a real Gemini client"):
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
    with pytest.raises(RealServiceAccessError, match="must not create a real Gemini client"):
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
        with pytest.raises(RealServiceAccessError, match="must not call the Gemini API"):
            http_client.get(url)


# --- generate_text(system_instruction=..., temperature=...) ---------------------

SYSTEM_INSTRUCTION = "Answer only from the provided sources."


def _generate_content_kwargs(gemini_env):
    gemini_env.client.models.generate_content.assert_called_once()
    _, kwargs = gemini_env.client.models.generate_content.call_args
    return kwargs


def test_generate_text_without_options_sends_no_config(gemini_env):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text="Hi")

    result = gemini_service.generate_text("  Hello  ")

    assert result == gemini_service.GeminiResult(text="Hi", model=FAKE_MODEL)
    # Exactly the pre-3B.1 request: no config key at all.
    assert _generate_content_kwargs(gemini_env) == {"model": FAKE_MODEL, "contents": "Hello"}


@pytest.mark.parametrize("blank", ["", "   \n"])
def test_generate_text_blank_system_instruction_is_ignored(gemini_env, blank):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text="Hi")

    gemini_service.generate_text("Hello", system_instruction=blank)

    assert "config" not in _generate_content_kwargs(gemini_env)


def test_generate_text_with_system_instruction(gemini_env):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text="Hi")

    gemini_service.generate_text("Hello", system_instruction=f"  {SYSTEM_INSTRUCTION}  ")

    config = _generate_content_kwargs(gemini_env)["config"]
    assert isinstance(config, genai_types.GenerateContentConfig)
    assert config.system_instruction == SYSTEM_INSTRUCTION
    assert config.model_dump(exclude_none=True) == {"system_instruction": SYSTEM_INSTRUCTION}


@pytest.mark.parametrize("temperature", [0.0, 0.2, 1.0])
def test_generate_text_with_temperature(gemini_env, temperature):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text="Hi")

    gemini_service.generate_text("Hello", temperature=temperature)

    config = _generate_content_kwargs(gemini_env)["config"]
    # 0.0 must be sent, not dropped as "falsy".
    assert config.model_dump(exclude_none=True) == {"temperature": temperature}


def test_generate_text_with_system_instruction_and_temperature(gemini_env):
    gemini_env.client.models.generate_content.return_value = SimpleNamespace(text="  Answer [1]  ")

    result = gemini_service.generate_text(
        "Question", system_instruction=SYSTEM_INSTRUCTION, temperature=0.2
    )

    assert result.text == "Answer [1]"
    kwargs = _generate_content_kwargs(gemini_env)
    assert kwargs["model"] == FAKE_MODEL
    assert kwargs["contents"] == "Question"
    assert kwargs["config"].model_dump(exclude_none=True) == {
        "system_instruction": SYSTEM_INSTRUCTION,
        "temperature": 0.2,
    }


def test_generate_text_with_options_keeps_error_handling(gemini_env, caplog):
    gemini_env.client.models.generate_content.side_effect = httpx2.ReadTimeout("timed out")

    with pytest.raises(gemini_service.GeminiServiceError) as error_info:
        gemini_service.generate_text(
            "private question", system_instruction=SYSTEM_INSTRUCTION, temperature=0.2
        )

    assert error_info.value.status_code == 504
    # Neither the prompt nor the system instruction is logged.
    assert "private question" not in caplog.text
    assert SYSTEM_INSTRUCTION not in caplog.text


def test_generate_text_with_options_model_not_found(gemini_env):
    gemini_env.client.models.generate_content.side_effect = genai_errors.ClientError(
        404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}}
    )

    with pytest.raises(gemini_service.GeminiConfigurationError):
        gemini_service.generate_text("Hello", system_instruction=SYSTEM_INSTRUCTION)


def test_generate_text_with_options_missing_api_key(gemini_env, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")

    with pytest.raises(gemini_service.GeminiConfigurationError):
        gemini_service.generate_text("Hello", system_instruction=SYSTEM_INSTRUCTION, temperature=0.2)

    gemini_env.client.models.generate_content.assert_not_called()


def test_generate_text_options_are_keyword_only():
    with pytest.raises(TypeError):
        gemini_service.generate_text("Hello", SYSTEM_INSTRUCTION)  # type: ignore[misc]
