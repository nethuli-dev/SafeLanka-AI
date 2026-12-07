"""Checks that the conftest.py isolation guards actually work.

None of these tests reach a real service: every network target below is
refused by the guard before any packet is sent (127.0.0.1:9 and [::1]:9 are
the "discard" port, which would not reach Qdrant even if the guard failed).
"""

import asyncio
import os
import socket
import threading

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from qdrant_client.qdrant_remote import QdrantRemote

from app.database import qdrant_client as qdrant_client_module
from app.main import app
from app.services import gemini_service, vector_service
from tests import isolation
from tests.isolation import NetworkAccessBlocked, RealServiceAccessError


client = TestClient(app)

# Captured at import, before the autouse fixtures replace them with guards.
SHARED_QDRANT_CLIENT = qdrant_client_module.client


# --- Test environment ---------------------------------------------------------

def test_test_environment_replaces_real_configuration():
    import huggingface_hub.constants

    assert os.environ["QDRANT_URL"] == isolation.TEST_QDRANT_URL
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert huggingface_hub.constants.HF_HUB_OFFLINE is True
    # isolate_gemini removes them for each test; .env did not fill them in.
    assert "GEMINI_API_KEY" not in os.environ and "GEMINI_MODEL" not in os.environ
    assert gemini_service._get_api_key() == "" and gemini_service.get_gemini_model() == ""


def test_shared_qdrant_client_points_at_the_test_url():
    assert qdrant_client_module.get_qdrant_url() == isolation.TEST_QDRANT_URL
    assert SHARED_QDRANT_CLIENT.init_options["url"] == isolation.TEST_QDRANT_URL


def test_environment_check_reports_names_but_never_values():
    environ = dict(isolation.TEST_ENVIRONMENT, GEMINI_API_KEY="leaked-secret-value")

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY") as error:
        isolation.check_test_environment(environ)

    assert "leaked-secret-value" not in str(error.value)


def test_empty_variable_is_not_replaced_by_load_dotenv(tmp_path, monkeypatch):
    # Why conftest sets GEMINI_* to "" instead of deleting them.
    from dotenv import load_dotenv

    env_file = tmp_path / ".env"
    env_file.write_text("ISOLATION_PROBE=from-dotenv\n")
    monkeypatch.setenv("ISOLATION_PROBE", "")

    load_dotenv(env_file, override=False)

    assert os.environ["ISOLATION_PROBE"] == ""


# --- Network guard ------------------------------------------------------------

def test_network_guard_is_installed():
    assert isolation.network_guard_installed()


@pytest.mark.parametrize(
    "family, address",
    [(socket.AF_INET, ("93.184.216.34", 80)), (socket.AF_INET, ("127.0.0.1", 9)), (socket.AF_INET6, ("::1", 9))],
    ids=["public-ip", "ipv4-loopback", "ipv6-loopback"],
)
def test_tcp_connections_are_blocked(family, address):
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        with pytest.raises(NetworkAccessBlocked, match="must not use the network"):
            sock.connect(address)
        with pytest.raises(NetworkAccessBlocked):
            sock.connect_ex(address)


def test_udp_connect_is_blocked():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        with pytest.raises(NetworkAccessBlocked):
            sock.connect(("8.8.8.8", 53))


@pytest.mark.parametrize(
    "resolve",
    [
        lambda: socket.getaddrinfo("example.com", 443),
        lambda: socket.gethostbyname("example.com"),
        lambda: socket.gethostbyname_ex("example.com"),
        lambda: socket.gethostbyaddr("93.184.216.34"),
        lambda: socket.create_connection(("example.com", 443), timeout=1),
    ],
    ids=["getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "create_connection"],
)
def test_host_name_resolution_is_blocked(resolve):
    with pytest.raises(NetworkAccessBlocked, match="resolve"):
        resolve()


@pytest.mark.parametrize("http_client_class", [httpx.Client, httpx2.Client])
@pytest.mark.parametrize("url", ["https://huggingface.co/api/models", "http://127.0.0.1:9/collections"])
def test_http_clients_are_blocked(http_client_class, url):
    with http_client_class(timeout=1) as http_client:
        with pytest.raises(NetworkAccessBlocked):
            http_client.get(url)


def test_asyncio_connections_are_blocked():
    async def connect():
        await asyncio.open_connection("example.com", 80)

    with pytest.raises(NetworkAccessBlocked):
        asyncio.run(connect())


def test_local_unix_sockets_still_work():
    # asyncio and anyio (used by TestClient) rely on local socket pairs.
    left, right = socket.socketpair()
    with left, right:
        left.sendall(b"ping")
        assert right.recv(4) == b"ping"


def test_in_process_test_client_still_works():
    assert client.get("/health").json() == {"status": "healthy", "application": "SafeLanka AI"}


def test_file_operations_still_work(tmp_path):
    path = tmp_path / "evidence.txt"
    path.write_text("ගංවතුර", encoding="utf-8")

    assert path.read_text(encoding="utf-8") == "ගංවතුර"


# --- Qdrant guard -------------------------------------------------------------

def test_shared_qdrant_client_is_replaced_by_a_guard():
    assert isinstance(vector_service.client, isolation.ForbiddenQdrantClient)
    assert qdrant_client_module.client is vector_service.client

    with pytest.raises(RealServiceAccessError, match="real Qdrant client"):
        vector_service.client.query_points(collection_name="safelanka_knowledge", query=[0.0] * 384)
    with pytest.raises(RealServiceAccessError, match="real Qdrant client"):
        vector_service.search_similar_chunks([0.0] * 384)


def test_unmocked_qdrant_use_fails_the_test_instead_of_returning_500():
    # /api/search turns ordinary errors into HTTP 500; the guard must not be swallowed.
    from unittest.mock import MagicMock

    from app.api import search as search_api

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(search_api, "generate_query_embedding", MagicMock(return_value=[0.0] * 384))
        with pytest.raises(RealServiceAccessError):
            client.post("/api/search", json={"query": "flood"})


def test_qdrant_server_version_check_is_disabled():
    assert QdrantRemote._check_compatibility is isolation.no_qdrant_compatibility_check
    # The real check would contact the server; the no-op returns at once.
    assert QdrantRemote._check_compatibility(isolation.TEST_QDRANT_URL, {}, None, 10) is None


def test_creating_a_qdrant_client_makes_no_request(monkeypatch):
    # The real check runs in a background thread; a request there would hit the
    # network guard and end the thread with NetworkAccessBlocked.
    thread_errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: thread_errors.append(args.exc_type))
    threads_before = set(threading.enumerate())

    test_client = QdrantClient(url=isolation.TEST_QDRANT_URL, timeout=1)
    for thread in set(threading.enumerate()) - threads_before:
        thread.join(timeout=5)
    test_client.close()

    assert thread_errors == []


# --- Gemini guard -------------------------------------------------------------

def test_unmocked_gemini_call_fails_loudly(monkeypatch):
    # With credentials but no mock, the guard must not be turned into a
    # GeminiServiceError (HTTP 500) by generate_text's catch-all handler.
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")

    with pytest.raises(RealServiceAccessError, match="real Gemini client"):
        gemini_service.generate_text("Hello")
    with pytest.raises(RealServiceAccessError, match="real Gemini client"):
        client.post("/api/ai/test", json={"prompt": "Hello"})


# --- pytest configuration -----------------------------------------------------

def test_pytest_configuration(request):
    config = request.config

    assert any(marker.startswith("embedding_model:") for marker in config.getini("markers"))
    assert config.getini("xfail_strict") is True
    assert "--strict-markers" in config.getini("addopts")
    assert "not embedding_model" in config.getini("addopts")
