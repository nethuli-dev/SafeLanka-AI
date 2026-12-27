"""A Gemini call stops at one overall deadline, whatever the network does.

The real SDK and HTTP client run here, but "the network" is a pair of connected
local sockets: host lookup and connection opening are replaced, and the network
guard stays active.
"""

import json
import logging
import socket
import threading
import time

import google.genai.client as genai_client_module
import httpcore2
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import gemini_service, request_deadline
from app.services.gemini_service import GeminiServiceError

# Captured at import, before conftest's autouse fixture replaces them.
REAL_GET_CLIENT = gemini_service._get_client
REAL_CLIENT_INIT = genai_client_module.Client.__init__

MODEL = "example-model-a"
KEY = "test-fake-key-do-not-leak"
PROMPT = "private question about my street"
ANSWER = "private generated answer"
LIMIT = 0.4  # seconds
SLACK = 0.5  # allowed above the limit on a busy computer
V6 = [f"2001:db8::{n}" for n in range(1, 5)]
V4 = "192.0.2.1"

BODY = json.dumps({
    "candidates": [{"content": {"role": "model", "parts": [{"text": ANSWER}]}, "finishReason": "STOP"}],
    "modelVersion": MODEL,
}).encode()
HEAD = b"HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: %d\r\n\r\n"


class LocalSocket(socket.socket):
    """One end of a socketpair, which does not know the TCP options set on real connections."""

    def setsockopt(self, *args):
        pass


class Network:
    """Replaces host lookup and connecting. ``serve(sock, stop)`` plays the server."""

    def __init__(self):
        self.addresses, self.dead, self.tried = [V4], set(), []
        self.serve, self.lookup_seconds = None, 0
        self.stop, self.hung_up = threading.Event(), threading.Event()
        self.threads, self.client_sockets = [], []

    def getaddrinfo(self, host, port, *args, **kwargs):
        time.sleep(self.lookup_seconds)
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port))
                for a in self.addresses]

    def create_connection(self, address, timeout=None, source_address=None):
        self.tried.append((address[0], timeout))
        if address[0] in self.dead:
            time.sleep(timeout)
            raise socket.timeout("timed out")
        ours, theirs = socket.socketpair()
        client = LocalSocket(fileno=ours.detach())
        self.client_sockets.append(client)
        thread = threading.Thread(target=self._run, args=(theirs,), daemon=True)
        self.threads.append(thread)
        thread.start()
        return client

    def _run(self, sock):
        with sock:
            try:
                self.serve(sock, self.stop)
                while sock.recv(65536):  # returns nothing once the app closes the connection
                    pass
            except OSError:
                pass
            self.hung_up.set()


def read_request(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        data += sock.recv(65536)
    head, _, body = data.partition(b"\r\n\r\n")
    length = next(int(line.split(b":")[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length"))
    while len(body) < length:
        body += sock.recv(65536)


def answers(sock, stop):
    read_request(sock)
    sock.sendall(HEAD % len(BODY) + BODY)


def stays_silent(sock, stop):
    read_request(sock)


def trickles(prefix):
    """Sends something every 50 ms for as long as the connection is open."""
    def serve(sock, stop):
        if prefix.startswith(b"HTTP"):
            read_request(sock)
        sock.sendall(prefix)
        while not stop.wait(0.05):
            sock.sendall(b" ")
    return serve


@pytest.fixture
def network(monkeypatch):
    fake = Network()
    monkeypatch.setattr(socket, "getaddrinfo", fake.getaddrinfo)
    monkeypatch.setattr(socket, "create_connection", fake.create_connection)
    monkeypatch.setattr(genai_client_module.Client, "__init__", REAL_CLIENT_INIT)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.setenv("GEMINI_MODEL", MODEL)
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "http://gemini.test")
    client = REAL_GET_CLIENT.__wrapped__(KEY)
    monkeypatch.setattr(gemini_service, "_get_client", lambda key: client)
    fake.client = client
    yield fake
    fake.stop.set()
    client.close()
    for thread in fake.threads:
        thread.join(2)
        assert not thread.is_alive()


def use_https(network, monkeypatch):
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "https://gemini.test")
    client = REAL_GET_CLIENT.__wrapped__(KEY)
    monkeypatch.setattr(gemini_service, "_get_client", lambda key: client)


def assert_times_out(limit=LIMIT):
    started = time.monotonic()
    with pytest.raises(GeminiServiceError) as raised:
        gemini_service.generate_text(PROMPT, timeout_ms=int(limit * 1000))
    elapsed = time.monotonic() - started
    assert raised.value.status_code == 504
    assert str(raised.value) == "The Gemini API request timed out. Please try again later."
    assert limit * 0.9 <= elapsed < limit + SLACK
    return raised.value


def test_answer_before_the_deadline(network):
    network.serve = answers

    assert gemini_service.generate_text(PROMPT, timeout_ms=2000).text == ANSWER
    # No deadline is left behind for whatever this thread does next.
    assert request_deadline._deadline.get() is None


def test_each_call_gets_its_own_deadline_on_a_reused_connection(network):
    def serve(sock, stop):
        for _ in range(3):
            read_request(sock)
            time.sleep(LIMIT * 0.6)
            sock.sendall(HEAD % len(BODY) + BODY)
    network.serve = serve

    for _ in range(3):  # 1.8 times the limit in total
        assert gemini_service.generate_text(PROMPT, timeout_ms=int(LIMIT * 1000)).text == ANSWER
    assert len(network.tried) == 1


def test_silent_server_is_stopped_at_the_deadline(network):
    network.serve = stays_silent
    assert_times_out()


@pytest.mark.parametrize("prefix", [
    b"HTTP/1.1 200 OK\r\nx-slow: ",  # headers never finish
    HEAD % 1_000_000,                # body never finishes
], ids=["headers", "body"])
def test_constant_activity_does_not_extend_the_deadline(network, prefix):
    network.serve = trickles(prefix)
    assert_times_out()


@pytest.mark.parametrize("serve", [
    lambda sock, stop: None,
    trickles(b"\x16\x03\x03\x3f\xff"),  # a TLS record that never finishes
], ids=["silent", "trickle"])
def test_stalled_tls_handshake_is_stopped_at_the_deadline(network, monkeypatch, serve):
    use_https(network, monkeypatch)
    network.serve = serve
    error = assert_times_out()
    assert isinstance(error.__cause__, httpx2.ConnectTimeout)
    assert network.hung_up.wait(2)


def test_large_request_to_a_server_that_stops_reading(network):
    network.serve = lambda sock, stop: stop.wait(5)
    started = time.monotonic()
    with pytest.raises(GeminiServiceError) as raised:
        gemini_service.generate_text("x" * 5_000_000, timeout_ms=int(LIMIT * 1000))
    assert time.monotonic() - started < LIMIT + SLACK
    assert isinstance(raised.value.__cause__, httpx2.WriteTimeout)


def test_all_addresses_unreachable_share_one_deadline(network):
    """The failure seen live: every address used to get the whole time limit."""
    network.addresses = [*V6, V4]
    network.dead = {*V6, V4}

    error = assert_times_out()

    assert isinstance(error.__cause__, httpx2.ConnectTimeout)
    assert {address for address, _ in network.tried} == {*V6, V4}
    assert sum(timeout for _, timeout in network.tried) <= LIMIT * 1.05


def test_working_ipv4_is_reached_when_ipv6_is_broken(network):
    network.addresses, network.dead, network.serve = [*V6, V4], set(V6), answers

    assert gemini_service.generate_text(PROMPT, timeout_ms=1500).text == ANSWER
    assert [address for address, _ in network.tried] == [V6[0], V4]


def test_time_spent_on_the_host_lookup_counts(network):
    """The lookup itself cannot be interrupted, but no connection is tried after it."""
    network.lookup_seconds = LIMIT + 0.1

    with pytest.raises(GeminiServiceError) as raised:
        gemini_service.generate_text(PROMPT, timeout_ms=int(LIMIT * 1000))

    assert raised.value.status_code == 504
    assert network.tried == []


def test_failed_host_lookup_is_a_network_error(network, monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror("unknown host")
    monkeypatch.setattr(socket, "getaddrinfo", fail)

    with pytest.raises(GeminiServiceError, match="Could not reach the Gemini API"):
        gemini_service.generate_text(PROMPT)


def test_timeout_closes_the_connection_and_leaves_nothing_running(network):
    network.serve = trickles(HEAD % 1_000_000)
    before = set(threading.enumerate())

    assert_times_out()

    # The server sees the connection close, although it is still sending.
    assert network.hung_up.wait(2)
    assert all(sock.fileno() == -1 for sock in network.client_sockets)
    assert set(threading.enumerate()) - before - set(network.threads) == set()
    assert network.client._api_client._httpx_client._transport._pool.connections == []


def test_next_call_works_after_a_timeout(network):
    network.serve = stays_silent
    assert_times_out()

    network.serve = answers
    assert gemini_service.generate_text(PROMPT, timeout_ms=2000).text == ANSWER


def test_default_limit_is_thirty_seconds_in_total(network, monkeypatch):
    limits = []
    real = gemini_service.request_deadline
    monkeypatch.setattr(gemini_service, "request_deadline", lambda seconds: limits.append(seconds) or real(seconds))
    network.serve = answers

    gemini_service.generate_text(PROMPT)

    assert limits == [30.0]


def test_api_response_and_log_are_safe(network, monkeypatch, caplog):
    monkeypatch.setattr(gemini_service, "GEMINI_TIMEOUT_MS", int(LIMIT * 1000))
    network.serve = trickles(HEAD % 1_000_000 + ANSWER.encode())

    with caplog.at_level(logging.DEBUG):
        response = TestClient(app).post("/api/ai/test", json={"prompt": PROMPT})

    assert response.status_code == 504
    assert response.json() == {"detail": "The Gemini API request timed out. Please try again later."}
    messages = [r.getMessage() for r in caplog.records if r.name == gemini_service.logger.name]
    assert messages == [
        f"Gemini request timed out after 0.4s: ReadTimeout requested_model={MODEL} reported_model=unavailable"
    ]
    for private in (KEY, PROMPT, ANSWER):
        assert private not in caplog.text


class RecordingStream(httpcore2.NetworkStream):
    """Notes the timeout each step is given."""

    def __init__(self):
        self.timeouts, self.closed = [], False

    def read(self, max_bytes, timeout=None):
        self.timeouts.append(timeout)
        return b"x"

    def write(self, buffer, timeout=None):
        self.timeouts.append(timeout)
        time.sleep(0.01)

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        self.timeouts.append(timeout)
        return self

    def close(self):
        self.closed = True


def test_every_step_gets_only_the_time_left():
    inner = RecordingStream()
    stream = request_deadline._DeadlineStream(inner)

    with request_deadline.request_deadline(0.5):
        stream = stream.start_tls(None, "gemini.test", 30)
        time.sleep(0.02)
        stream.write(b"x" * 40_000, 30)  # sent in three pieces
        time.sleep(0.02)
        stream.read(10, 30)

    assert len(inner.timeouts) == 5
    assert inner.timeouts[0] <= 0.5
    # Each step has clearly less time than the one before.
    assert all(later < earlier - 0.005 for earlier, later in zip(inner.timeouts, inner.timeouts[1:]))


def test_no_step_starts_after_the_deadline():
    inner = RecordingStream()
    stream = request_deadline._DeadlineStream(inner)

    with request_deadline.request_deadline(0):
        with pytest.raises(httpcore2.ReadTimeout):
            stream.read(10, 30)
        with pytest.raises(httpcore2.WriteTimeout):
            stream.write(b"x", 30)
        assert not inner.closed
        with pytest.raises(httpcore2.ConnectTimeout):
            stream.start_tls(None, "gemini.test", 30)

    assert inner.timeouts == [] and inner.closed


def test_proxy_connections_also_obey_the_deadline(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.test:3128")
    monkeypatch.setenv("NO_PROXY", "internal.test")
    with httpx2.Client() as client:
        request_deadline.enforce_deadlines(client)
        transports = [client._transport, *(t for t in client._mounts.values() if t is not None)]
        assert len(transports) > 1
        for transport in transports:
            assert isinstance(transport._pool._network_backend, request_deadline._DeadlineBackend)


def test_an_incompatible_http_library_is_an_error_not_a_lost_limit():
    class Pool:  # no _network_backend
        pass

    class Transport:
        _pool = Pool()

    class Client:
        _transport, _mounts = Transport(), {}

    with pytest.raises(AttributeError):
        request_deadline.enforce_deadlines(Client())
