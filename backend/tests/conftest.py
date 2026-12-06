import google.genai.client
import httpx
import httpx2
import pytest

from app.services import gemini_service


# Hosts google-genai sends requests to (Gemini API and Vertex AI).
_GEMINI_HOSTS = ("generativelanguage.googleapis.com", "aiplatform.googleapis.com")


def _real_gemini_client_forbidden(*args, **kwargs):
    raise AssertionError(
        "Tests must not create a real Gemini client. "
        "Use the gemini_env fixture (tests/test_ai.py) to mock Gemini, or "
        "monkeypatch genai.Client with a MagicMock to test client construction."
    )


def _is_gemini_request(request) -> bool:
    host = request.url.host or ""
    return any(host == h or host.endswith("-" + h) for h in _GEMINI_HOSTS)


def _block_gemini_requests(monkeypatch, client_class, is_async):
    original_send = client_class.send

    if is_async:
        async def send(self, request, *args, **kwargs):
            if _is_gemini_request(request):
                raise AssertionError(f"Tests must not call the Gemini API ({request.url.host}).")
            return await original_send(self, request, *args, **kwargs)
    else:
        def send(self, request, *args, **kwargs):
            if _is_gemini_request(request):
                raise AssertionError(f"Tests must not call the Gemini API ({request.url.host}).")
            return original_send(self, request, *args, **kwargs)

    monkeypatch.setattr(client_class, "send", send)


@pytest.fixture(autouse=True)
def isolate_gemini(monkeypatch):
    """Keep every test away from real Gemini credentials and the network.

    gemini_service loads backend/.env on import, which puts the developer's real
    GEMINI_API_KEY into os.environ. Remove it, and make creating a real client an
    error, so a test that forgets to mock Gemini fails instead of calling the API.
    Fixtures and tests that need Gemini override these with fakes after this runs
    (e.g. monkeypatch genai.Client with a MagicMock).
    """
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini_service, "_get_client", _real_gemini_client_forbidden)

    # Block the class itself, not just its names: references bound earlier
    # (e.g. `from google.genai import Client`) point at this same class object.
    monkeypatch.setattr(google.genai.client.Client, "__init__", _real_gemini_client_forbidden)

    # Last line of defence: refuse HTTP requests to Gemini hosts from either
    # HTTP library the SDK can use. Other hosts (e.g. Hugging Face) are unaffected.
    for client_class, is_async in (
        (httpx2.Client, False), (httpx2.AsyncClient, True),
        (httpx.Client, False), (httpx.AsyncClient, True),
    ):
        _block_gemini_requests(monkeypatch, client_class, is_async)
