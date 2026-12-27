"""One overall time limit for a whole HTTP request made with httpx2.

httpx2 timeouts apply to each network step: every address tried, every read and
every write starts again from the full timeout, so one request can last many
times longer than its timeout. Here every step gets only the time left before a
single deadline.

``enforce_deadlines(client)`` prepares an ``httpx2.Client`` once. Requests made
inside ``with request_deadline(seconds):`` then share that deadline. Everything
runs in the calling thread: when time is up, the step in progress stops, the
connection is closed, and a normal httpx2 timeout error is raised. No other
thread is used, so nothing keeps running.

Limitations. The deadline is not enforced in every network configuration:

- The operating system's host-name lookup cannot be interrupted. Its time
  counts, and the request stops as soon as the lookup returns.
- A proxy whose own address starts with ``https://`` can make a request exceed
  the deadline: httpcore2 runs the second TLS layer in a loop that restarts the
  timeout whenever data arrives, which this module does not control. Direct
  connections and ``http://`` proxies do not use that code.
- With ``GOOGLE_GENAI_HTTP_CLIENT=httpx`` the SDK uses httpx instead of httpx2.
  Its connection errors are not recognised here, so the request can fail after
  the first unreachable address instead of trying the next (IPv4 or IPv6).

This module depends on private attributes of google-genai, httpx2 and httpcore2
(see ``enforce_deadlines``). Checked with google-genai 3.7.0, httpx2 2.17.0 and
httpcore2 2.17.0: check it again after upgrading any of them.
"""

import socket
import time
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import chain, zip_longest

import httpcore2


# time.monotonic() value at which the current request must stop, or None.
_deadline: ContextVar[float | None] = ContextVar("request_deadline", default=None)

# One TLS record: the stream sends this much in one timed step.
_WRITE_SIZE = 16 * 1024


@contextmanager
def request_deadline(seconds: float):
    """Limit everything sent inside this block to ``seconds`` in total."""
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def _time_left(timeout: float | None, error: type[Exception]) -> float | None:
    """The step's own timeout or the time left, whichever is shorter. Raises ``error`` if none is left."""
    deadline = _deadline.get()
    if deadline is None:
        return timeout
    left = deadline - time.monotonic()
    if left <= 0:
        raise error("The overall request deadline was reached.")
    return left if timeout is None else min(timeout, left)


def _addresses(host: str, port: int) -> list[str]:
    """The host's IP addresses, alternating between IPv6 and IPv4.

    Without alternating, several unreachable IPv6 addresses could use up the
    time before a working IPv4 address is tried.
    """
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise httpcore2.ConnectError(str(error)) from error
    first_family = found[0][0] if found else None
    preferred = [item[4][0] for item in found if item[0] == first_family]
    others = [item[4][0] for item in found if item[0] != first_family]
    mixed = chain.from_iterable(zip_longest(preferred, others))
    return list(dict.fromkeys(address for address in mixed if address is not None))


class _DeadlineStream(httpcore2.NetworkStream):
    def __init__(self, stream: httpcore2.NetworkStream):
        self._stream = stream

    def read(self, max_bytes, timeout=None):
        return self._stream.read(max_bytes, _time_left(timeout, httpcore2.ReadTimeout))

    def write(self, buffer, timeout=None):
        for start in range(0, len(buffer), _WRITE_SIZE):
            left = _time_left(timeout, httpcore2.WriteTimeout)
            self._stream.write(buffer[start:start + _WRITE_SIZE], left)

    def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        try:
            left = _time_left(timeout, httpcore2.ConnectTimeout)
        except httpcore2.ConnectTimeout:
            self.close()
            raise
        return _DeadlineStream(self._stream.start_tls(ssl_context, server_hostname, left))

    def close(self):
        self._stream.close()

    def get_extra_info(self, info):
        return self._stream.get_extra_info(info)


class _DeadlineBackend(httpcore2.NetworkBackend):
    def __init__(self, backend: httpcore2.NetworkBackend):
        self._backend = backend

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if _deadline.get() is None:
            stream = self._backend.connect_tcp(host, port, timeout, local_address, socket_options)
            return _DeadlineStream(stream)

        addresses = _addresses(host, port)
        failure: Exception = httpcore2.ConnectError("The host has no address.")
        for index, address in enumerate(addresses):
            # An equal share of the time left, so every address gets a turn.
            share = _time_left(timeout, httpcore2.ConnectTimeout) / (len(addresses) - index)
            try:
                stream = self._backend.connect_tcp(address, port, share, local_address, socket_options)
            except (httpcore2.ConnectError, httpcore2.ConnectTimeout) as error:
                failure = error
            else:
                return _DeadlineStream(stream)
        raise failure


def enforce_deadlines(client) -> None:
    """Make every connection of this ``httpx2.Client`` (and its proxies) obey ``request_deadline``.

    httpx2 has no public setting for the network backend, so this replaces an
    internal attribute. Reading it first makes an incompatible httpx2 version
    fail with an error instead of silently losing the time limit.
    """
    for transport in (client._transport, *client._mounts.values()):
        if transport is not None:  # None: a host excluded from the proxy settings
            pool = transport._pool
            pool._network_backend = _DeadlineBackend(pool._network_backend)
