"""Test-wide isolation from Gemini, Qdrant, the embedding model and the network.

pytest imports this file before any test module, so the setup below runs before
the application is imported:

1. A safe test environment (tests/isolation.py: TEST_ENVIRONMENT). The app
   calls load_dotenv(override=False) on import, which never replaces existing
   variables, so the real keys in backend/.env never reach the test process.
2. The network guard: connections and host-name lookups raise
   NetworkAccessBlocked (local Unix sockets are allowed).
3. qdrant-client's background server-version check (started whenever a
   QdrantClient is created, e.g. the shared client on import) is replaced with
   a no-op, so it makes no request.

Autouse fixtures then block the shared Qdrant client, the embedding model and
Gemini in every test. Guards raise RealServiceAccessError (a BaseException), so
an unmocked call fails the test instead of becoming an HTTP 500/503.
"""

import os
import sys

from tests import isolation

isolation.apply_test_environment()
isolation.install_network_guard()

from qdrant_client.qdrant_remote import QdrantRemote  # noqa: E402

if not hasattr(QdrantRemote, "_check_compatibility"):
    raise RuntimeError(
        "qdrant-client no longer has QdrantRemote._check_compatibility; "
        "update tests/conftest.py so its server version check stays disabled."
    )
QdrantRemote._check_compatibility = staticmethod(isolation.no_qdrant_compatibility_check)

import google.genai.client  # noqa: E402
import httpx  # noqa: E402
import httpx2  # noqa: E402
import pytest  # noqa: E402

from app.database import qdrant_client as qdrant_client_module  # noqa: E402
from app.services import embedding_service, gemini_service, vector_service  # noqa: E402

# Importing the app loaded backend/.env; confirm it changed none of the test values.
isolation.check_test_environment(os.environ)


# Hosts google-genai sends requests to (Gemini API and Vertex AI).
_GEMINI_HOSTS = ("generativelanguage.googleapis.com", "aiplatform.googleapis.com")


def _real_gemini_client_forbidden(*args, **kwargs):
    raise isolation.RealServiceAccessError(
        "Tests must not create a real Gemini client. "
        "Use the gemini_env fixture (tests/test_ai.py) to mock Gemini, or "
        "monkeypatch genai.Client with a MagicMock to test client construction."
    )


def _is_gemini_request(request) -> bool:
    host = request.url.host or ""
    return any(host == h or host.endswith("-" + h) for h in _GEMINI_HOSTS)


def _block_gemini_requests(monkeypatch, client_class, is_async):
    original_send = client_class.send

    def refuse(request):
        raise isolation.RealServiceAccessError(
            f"Tests must not call the Gemini API ({request.url.host})."
        )

    if is_async:
        async def send(self, request, *args, **kwargs):
            if _is_gemini_request(request):
                refuse(request)
            return await original_send(self, request, *args, **kwargs)
    else:
        def send(self, request, *args, **kwargs):
            if _is_gemini_request(request):
                refuse(request)
            return original_send(self, request, *args, **kwargs)

    monkeypatch.setattr(client_class, "send", send)


@pytest.fixture(autouse=True)
def network_guard(monkeypatch):
    """Re-apply the network guard for each test (it is also active at import)."""
    isolation.install_network_guard(monkeypatch.setattr)


@pytest.fixture(autouse=True)
def isolate_gemini(monkeypatch):
    """Keep every test away from real Gemini credentials and the API.

    GEMINI_* are removed, and creating a real client or sending a request to a
    Gemini host fails. Fixtures and tests that need Gemini override these with
    fakes after this runs (e.g. tests/test_ai.py's gemini_env).
    """
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(gemini_service, "_get_client", _real_gemini_client_forbidden)

    # Block the class itself, not just its names: references bound earlier
    # (e.g. `from google.genai import Client`) point at this same class object.
    monkeypatch.setattr(google.genai.client.Client, "__init__", _real_gemini_client_forbidden)

    # Refuse HTTP requests to Gemini hosts from either HTTP library the SDK can
    # use, with a Gemini-specific message (the network guard would also stop them).
    for client_class, is_async in (
        (httpx2.Client, False), (httpx2.AsyncClient, True),
        (httpx.Client, False), (httpx.AsyncClient, True),
    ):
        _block_gemini_requests(monkeypatch, client_class, is_async)


@pytest.fixture(autouse=True)
def isolate_qdrant(monkeypatch):
    """Replace the shared Qdrant client; tests install their own MagicMock."""
    forbidden = isolation.ForbiddenQdrantClient()
    monkeypatch.setattr(vector_service, "client", forbidden)
    monkeypatch.setattr(qdrant_client_module, "client", forbidden)


@pytest.fixture(autouse=True)
def isolate_embedding_model(request, monkeypatch):
    """Block the real SentenceTransformer unless the test is marked embedding_model.

    The model loader is replaced, and sentence_transformers in sys.modules is a
    stand-in whose SentenceTransformer fails, so neither the loader nor any
    other import can bring in the real library (and PyTorch). No test, marked or
    not, may start the model download, which runs in a process of its own that the
    network guard does not reach.
    """
    monkeypatch.setattr(embedding_service, "_download_model", isolation.forbidden_model_download)
    if request.node.get_closest_marker("embedding_model"):
        return
    monkeypatch.setattr(embedding_service, "get_embedding_model", isolation.forbidden_embedding_model)
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", isolation.forbidden_sentence_transformers_module()
    )
