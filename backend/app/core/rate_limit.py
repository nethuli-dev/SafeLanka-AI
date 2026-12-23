"""In-memory rate limiting for the public question and search APIs.

Dependency-free: a sliding-window limiter and a small ASGI middleware.

Scope and limits (read before relying on it):

- State lives in this process's memory. Each worker process and each server
  instance has its own counters, so N processes allow up to N times the
  configured rate, and a restart resets every counter. That is enough for one
  instance with one worker; several instances need a shared limiter (for
  example a gateway or Redis-backed limiter), which this is not.
- Only POST /api/ask and POST /api/search are limited. Every request counts,
  including ones later rejected as invalid; CORS preflight (OPTIONS) does not.
- Clients are told apart by IP address (see ``client_address``). Users behind
  one shared address (a mobile carrier, a school) share one allowance. IPv6
  clients are grouped by /64 network, since one connection usually controls a
  whole /64.
- Nothing about the request body is read or logged, and client addresses are
  never logged.

Settings (environment variables, read when the app is created):

- RATE_LIMIT_ENABLED: true or false. Unset follows PUBLIC_DEPLOYMENT (on for a
  public deployment, off for local development). It cannot be turned off when
  PUBLIC_DEPLOYMENT is true.
- RATE_LIMIT_WINDOW_SECONDS (default 60), RATE_LIMIT_ASK_REQUESTS (default 10)
  and RATE_LIMIT_SEARCH_REQUESTS (default 30): requests allowed per client in
  any sliding window of that many seconds.
- TRUSTED_PROXY_HOPS (default 0): how many reverse proxies you control sit in
  front of the app. 0 uses the address of the connection itself. With N > 0,
  the client is the Nth address from the right of X-Forwarded-For (each proxy
  appends the address it received the request from, so entries further left
  can be forged by the client and are never used). Set it to the real number
  of proxies: too high lets clients choose their own address, too low makes
  every client share the proxy's address.
"""

import ipaddress
import json
import logging
import math
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from types import MappingProxyType

from app.core.config import parse_bool_setting, parse_int_setting


logger = logging.getLogger(__name__)

LIMITED_METHOD = "POST"
DEFAULT_WINDOW_SECONDS = 60
DEFAULT_ASK_REQUESTS = 10
DEFAULT_SEARCH_REQUESTS = 30
DEFAULT_MAX_TRACKED_CLIENTS = 10_000
MAX_TRUSTED_PROXY_HOPS = 5

RATE_LIMITED_DETAIL = "Too many requests. Please wait a moment and try again."
UNKNOWN_CLIENT = "unknown"


@dataclass(frozen=True)
class RateLimitSettings:
    enabled: bool
    window_seconds: int = DEFAULT_WINDOW_SECONDS
    # path -> requests allowed per window
    limits: MappingProxyType = field(default_factory=lambda: MappingProxyType({}))
    trusted_proxy_hops: int = 0
    max_tracked_clients: int = DEFAULT_MAX_TRACKED_CLIENTS


def load_rate_limit_settings(public_deployment: bool) -> RateLimitSettings:
    """Read the settings above. Raises ValueError (naming the variable) for invalid values."""
    enabled = parse_bool_setting("RATE_LIMIT_ENABLED", default=public_deployment)
    if public_deployment and not enabled:
        raise ValueError("RATE_LIMIT_ENABLED cannot be false when PUBLIC_DEPLOYMENT is true.")
    return RateLimitSettings(
        enabled=enabled,
        window_seconds=parse_int_setting("RATE_LIMIT_WINDOW_SECONDS", DEFAULT_WINDOW_SECONDS, 1, 86_400),
        limits=MappingProxyType({
            "/api/ask": parse_int_setting("RATE_LIMIT_ASK_REQUESTS", DEFAULT_ASK_REQUESTS, 1, 10_000),
            "/api/search": parse_int_setting("RATE_LIMIT_SEARCH_REQUESTS", DEFAULT_SEARCH_REQUESTS, 1, 10_000),
        }),
        trusted_proxy_hops=parse_int_setting("TRUSTED_PROXY_HOPS", 0, 0, MAX_TRUSTED_PROXY_HOPS),
    )


class SlidingWindowRateLimiter:
    """Allows at most ``limit`` hits per key in any ``window_seconds`` interval.

    Memory is bounded: at most ``limit`` timestamps per key and at most
    ``max_keys`` keys (the least recently seen key is dropped first, which only
    forgets clients that have been idle longest).
    """

    def __init__(self, window_seconds: float, max_keys: int = DEFAULT_MAX_TRACKED_CLIENTS, clock=time.monotonic):
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive.")
        if max_keys < 1:
            raise ValueError("max_keys must be at least 1.")
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._hits: OrderedDict[object, deque] = OrderedDict()
        self._lock = threading.Lock()

    def hit(self, key, limit: int) -> float | None:
        """Record a hit. Returns None if allowed, else the seconds until the next hit is allowed."""
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = self._hits[key] = deque()
                while len(self._hits) > self.max_keys:
                    self._hits.popitem(last=False)
            else:
                self._hits.move_to_end(key)
            cutoff = now - self.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= limit:
                return max(hits[len(hits) - limit] + self.window_seconds - now, 0.0)
            hits.append(now)
            return None

    def __len__(self) -> int:
        return len(self._hits)


def _normalize_address(value: str) -> str | None:
    """A valid IP address as a rate-limit key (IPv6 grouped by /64), or None."""
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network(f"{address}/64", strict=False))
    return str(address)


def client_address(scope, trusted_proxy_hops: int) -> str:
    """The client identity used for rate limiting. Never trusts more than ``trusted_proxy_hops`` proxies."""
    peer = scope.get("client")
    peer_key = _normalize_address(peer[0]) if peer else None
    if trusted_proxy_hops > 0:
        forwarded = [
            value.decode("latin-1")
            for name, value in scope.get("headers") or ()
            if name.lower() == b"x-forwarded-for"
        ]
        # Several X-Forwarded-For headers are one list, in order (RFC 9110 field combination).
        entries = [entry.strip() for header in forwarded for entry in header.split(",") if entry.strip()]
        if len(entries) >= trusted_proxy_hops:
            key = _normalize_address(entries[-trusted_proxy_hops])
            if key is not None:
                return key
        # Fewer entries than proxies, or a malformed entry: the header cannot be
        # trusted, so fall back to the connection's own address.
    return peer_key or UNKNOWN_CLIENT


class RateLimitMiddleware:
    """ASGI middleware: answers 429 with Retry-After when a client exceeds its limit.

    Add it before CORSMiddleware (so CORS wraps it): browsers can then read the
    429 response.
    """

    def __init__(self, app, settings: RateLimitSettings, clock=time.monotonic):
        self.app = app
        self.settings = settings
        self.limiter = SlidingWindowRateLimiter(settings.window_seconds, settings.max_tracked_clients, clock)
        self._clock = clock
        self._last_logged: dict[str, float] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.settings.enabled or scope.get("method") != LIMITED_METHOD:
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        limit = self.settings.limits.get(path)
        if limit is None:
            await self.app(scope, receive, send)
            return
        client = client_address(scope, self.settings.trusted_proxy_hops)
        retry_after = self.limiter.hit((path, client), limit)
        if retry_after is None:
            await self.app(scope, receive, send)
            return
        self._log_rejection(path)
        await _send_too_many_requests(send, max(1, math.ceil(retry_after)))

    def _log_rejection(self, path: str) -> None:
        # The path only (no address, no body), at most once per window per path.
        now = self._clock()
        last = self._last_logged.get(path)
        if last is None or now - last >= self.settings.window_seconds:
            self._last_logged[path] = now
            logger.warning("Rate limit exceeded for %s (further rejections are not logged for %d s)",
                           path, self.settings.window_seconds)


async def _send_too_many_requests(send, retry_after_seconds: int) -> None:
    body = json.dumps({"detail": RATE_LIMITED_DETAIL}).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": 429,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"retry-after", str(retry_after_seconds).encode("ascii")),
        ],
    })
    await send({"type": "http.response.body", "body": body})
