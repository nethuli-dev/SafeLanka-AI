"""One Gemini client is created, shared and kept open, however many calls start at once."""

import json
import threading
import time
from types import SimpleNamespace

import google.genai.client as genai_client_module
import pytest

from app.services import gemini_service
from app.services.gemini_service import GeminiServiceError
from tests.test_gemini_deadline import BODY, HEAD, Network

# Captured at import, before conftest's autouse fixture replaces them.
REAL_GET_CLIENT = gemini_service._get_client
REAL_CLIENT_INIT = genai_client_module.Client.__init__

KEY = "test-fake-key-do-not-leak"
MODEL = "example-model-a"


class FakeSdk:
    """Creates clients that, like the SDK's, close when nothing refers to them."""

    def __init__(self):
        self.created, self.closed = [], []
        self.asked = []  # one entry for each generate_content call
        self.failures = 0
        self.on_generate = lambda key: None
        sdk = self

        class Models:
            def __init__(self, key):
                self.key, self.is_closed = key, False

            def generate_content(self, *, model, contents, config=None):
                sdk.asked.append(contents)
                for step in (lambda: None, lambda: sdk.on_generate(self.key)):
                    step()
                    if self.is_closed:
                        raise RuntimeError("Cannot send a request, as the client has been closed.")
                return SimpleNamespace(text=f"{self.key} answers {contents}", model_version=model)

        class Client:
            def __init__(self, api_key, http_options):
                sdk.created.append(api_key)
                time.sleep(0.05)  # long enough for simultaneous calls to overlap
                if sdk.failures:
                    sdk.failures -= 1
                    raise ValueError(f"could not start with {api_key}")
                self.models = Models(api_key)
                self._api_client = SimpleNamespace(
                    _httpx_client=SimpleNamespace(_transport=None, _mounts={})
                )

            def __del__(self):
                if hasattr(self, "models"):
                    self.models.is_closed = True
                    sdk.closed.append(self.models.key)

        self.Client = Client


class CountingServer:
    """Answers every request on a connection, like a real server, and notes each question."""

    def __init__(self):
        self.asked = []

    def serve(self, sock, stop):
        data = b""
        while True:
            while b"\r\n\r\n" not in data:
                data += self._receive(sock)
            head, _, data = data.partition(b"\r\n\r\n")
            headers = dict(line.lower().split(b": ", 1) for line in head.split(b"\r\n")[1:])
            length = int(headers[b"content-length"])
            while len(data) < length:
                data += self._receive(sock)
            body, data = data[:length], data[length:]
            self.asked.append(json.loads(body)["contents"][0]["parts"][0]["text"])
            sock.sendall(HEAD % len(BODY) + BODY)

    @staticmethod
    def _receive(sock):
        data = sock.recv(65536)
        if not data:
            raise OSError("The app closed the connection.")
        return data


@pytest.fixture
def real_get_client(monkeypatch):
    REAL_GET_CLIENT.cache_clear()
    monkeypatch.setattr(gemini_service, "_get_client", REAL_GET_CLIENT)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setenv("GEMINI_MODEL", MODEL)
    yield
    REAL_GET_CLIENT.cache_clear()


@pytest.fixture
def sdk(monkeypatch, real_get_client):
    fake = FakeSdk()
    monkeypatch.setattr(gemini_service.genai, "Client", fake.Client)
    return fake


def call_together(count):
    """Start ``count`` calls at the same moment. Returns each answer or error, in order."""
    start, results = threading.Barrier(count), [None] * count

    def call(index):
        start.wait(5)
        try:
            results[index] = gemini_service.generate_text(f"question {index}", timeout_ms=5000).text
        except Exception as error:
            results[index] = error

    threads = [threading.Thread(target=call, args=(index,), daemon=True) for index in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    return results


def questions(count):
    return [f"question {index}" for index in range(count)]


def expected(count, key=KEY):
    return [f"{key} answers question {index}" for index in range(count)]


@pytest.mark.parametrize("count", [2, 5])
def test_simultaneous_first_calls_share_one_client(sdk, count):
    assert call_together(count) == expected(count)
    assert sdk.created == [KEY]
    assert sdk.closed == []
    assert sorted(sdk.asked) == questions(count)  # one generation call each, no duplicates

    # The same client is kept for later calls, one at a time or together.
    assert gemini_service.generate_text("later").text == f"{KEY} answers later"
    assert call_together(count) == expected(count)
    assert sdk.created == [KEY] and sdk.closed == []
    assert sorted(sdk.asked) == sorted([*questions(count), "later", *questions(count)])


@pytest.mark.parametrize("count", [2, 5])
def test_simultaneous_first_calls_with_the_real_sdk_client(real_get_client, monkeypatch, count):
    """The failure found in review: all but one call used a client the SDK had closed."""
    network, server = Network(), CountingServer()
    network.serve = server.serve
    monkeypatch.setattr("socket.getaddrinfo", network.getaddrinfo)
    monkeypatch.setattr("socket.create_connection", network.create_connection)
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "http://gemini.test")
    created = []

    def counted_init(self, *args, **kwargs):
        created.append(self)
        REAL_CLIENT_INIT(self, *args, **kwargs)

    monkeypatch.setattr(genai_client_module.Client, "__init__", counted_init)

    results = call_together(count)

    assert [r for r in results if isinstance(r, Exception)] == []
    assert len(created) == 1
    assert sorted(server.asked) == questions(count)  # one HTTP request each, no duplicates

    # Later calls use the same client and its open connections.
    connections = len(network.tried)
    assert connections <= count
    for _ in range(3):
        gemini_service.generate_text("later", timeout_ms=5000)
    assert len(created) == 1
    assert len(network.tried) == connections
    assert sorted(server.asked) == ["later"] * 3 + questions(count)

    created[0].close()
    for thread in network.threads:
        thread.join(2)
        assert not thread.is_alive()


def test_generation_calls_are_not_serialised(sdk):
    """Five calls must all be inside generate_content at once, or the barrier breaks."""
    together = threading.Barrier(5)
    sdk.on_generate = lambda key: together.wait(3)

    assert call_together(5) == expected(5)
    assert sorted(sdk.asked) == questions(5)
    assert not gemini_service._client_lock.locked()


def test_replacing_the_client_does_not_close_one_in_use(sdk, monkeypatch):
    """Changing the key replaces the client; a call still using the old one must finish."""
    old_is_running, new_is_done = threading.Event(), threading.Event()

    def on_generate(key):
        if key == KEY:
            old_is_running.set()
            assert new_is_done.wait(5)

    sdk.on_generate = on_generate
    results = []
    thread = threading.Thread(target=lambda: results.extend(call_together(1)), daemon=True)
    thread.start()
    assert old_is_running.wait(5)

    monkeypatch.setenv("GEMINI_API_KEY", "second-fake-key")
    assert gemini_service.generate_text("hello").text == "second-fake-key answers hello"
    assert sdk.closed == []
    new_is_done.set()
    thread.join(10)

    assert results == expected(1)
    assert sdk.closed == [KEY]  # closed once nothing uses it, as before
    assert sdk.created == [KEY, "second-fake-key"]


def test_failed_creation_is_safe_and_the_next_call_recovers(sdk, caplog):
    sdk.failures = 1

    with caplog.at_level("DEBUG"), pytest.raises(GeminiServiceError) as raised:
        gemini_service.generate_text("private question")

    assert raised.value.status_code == 500
    assert str(raised.value) == "An unexpected error occurred while calling Gemini."
    assert "ValueError" in caplog.text
    assert f"requested_model={MODEL} reported_model=unavailable" in caplog.text
    assert KEY not in caplog.text and "private question" not in caplog.text
    assert not gemini_service._client_lock.locked()

    assert gemini_service.generate_text("again").text == f"{KEY} answers again"
    assert gemini_service.generate_text("more").text == f"{KEY} answers more"
    assert sdk.created == [KEY, KEY]


def test_failed_creation_during_simultaneous_calls_affects_only_one(sdk):
    sdk.failures = 1

    results = call_together(5)

    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1 and isinstance(errors[0], GeminiServiceError)
    assert sum(isinstance(r, str) for r in results) == 4
    assert sdk.created == [KEY, KEY] and sdk.closed == []
