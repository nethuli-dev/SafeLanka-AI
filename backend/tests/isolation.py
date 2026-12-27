"""Guards that keep the test suite away from real external services.

Used by tests/conftest.py, and imported by tests that check the guards.

Every guard raises RealServiceAccessError, a BaseException subclass. The
application turns ordinary exceptions into HTTP 500/502/503 responses
(``except Exception``), which would hide a test that forgot to mock a service;
a BaseException is not caught there, so the test fails loudly instead.
"""

import os
import socket
import types


# Test-only values set before the application is imported (see conftest.py).
# load_dotenv(override=False) never replaces a variable that already exists,
# even an empty one, so backend/.env cannot restore real credentials.
TEST_QDRANT_URL = "http://qdrant.test-isolation.invalid:6333"  # .invalid never resolves
PRODUCTION_SETTINGS = (
    "PUBLIC_DEPLOYMENT",
    "RATE_LIMIT_ENABLED",
    "RATE_LIMIT_WINDOW_SECONDS",
    "RATE_LIMIT_ASK_REQUESTS",
    "RATE_LIMIT_SEARCH_REQUESTS",
    "TRUSTED_PROXY_HOPS",
    "QDRANT_API_KEY",
)
TEST_ENVIRONMENT = {
    "GEMINI_API_KEY": "",   # empty = "not configured" for gemini_service
    "GEMINI_MODEL": "",
    "QDRANT_URL": TEST_QDRANT_URL,
    "HF_HUB_OFFLINE": "1",  # read by huggingface_hub at import time
    "CORS_ORIGINS": "",     # empty = the documented local development defaults
    # Production-only settings. Empty = unset for app.core.config and
    # app.core.rate_limit (local development defaults), so a value in the shell
    # or in backend/.env (e.g. PUBLIC_DEPLOYMENT=true, a typo such as
    # TRUSTED_PROXY_HOPS=abc, or a real QDRANT_API_KEY) never reaches the tests.
    # Tests that need one set it with monkeypatch.
    **{name: "" for name in PRODUCTION_SETTINGS},
}


class RealServiceAccessError(BaseException):
    """A test reached a real external service (network, Qdrant, Gemini, model)."""


class NetworkAccessBlocked(RealServiceAccessError):
    """A test tried to open a network connection or resolve a host name."""


def apply_test_environment(environ=os.environ):
    environ.update(TEST_ENVIRONMENT)


def check_test_environment(environ=os.environ):
    """Raise if any test value was changed (e.g. by load_dotenv). Never prints values."""
    changed = sorted(name for name, value in TEST_ENVIRONMENT.items() if environ.get(name) != value)
    if changed:
        raise RuntimeError(f"Test environment was overridden for: {', '.join(changed)}")


# --- Network guard ------------------------------------------------------------

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_UNIX_FAMILY = getattr(socket, "AF_UNIX", None)


def _blocked(action, target):
    raise NetworkAccessBlocked(
        f"Tests must not use the network ({action} {target!r}). "
        "Mock the external service instead."
    )


def guarded_connect(sock, address):
    # Local Unix sockets (e.g. asyncio's internal socketpair) are not network access.
    if _UNIX_FAMILY is not None and sock.family == _UNIX_FAMILY:
        return _real_connect(sock, address)
    _blocked("connect to", address)


def guarded_connect_ex(sock, address):
    if _UNIX_FAMILY is not None and sock.family == _UNIX_FAMILY:
        return _real_connect_ex(sock, address)
    _blocked("connect to", address)


def guarded_getaddrinfo(host, *args, **kwargs):
    _blocked("resolve", host)


def guarded_gethostbyname(host, *args, **kwargs):
    _blocked("resolve", host)


# (owner, attribute, guard). Every TCP/UDP connection goes through
# socket.socket.connect (also for SSL and asyncio); host names through these
# resolver functions (socket.create_connection and asyncio use getaddrinfo).
NETWORK_GUARDS = (
    (socket.socket, "connect", guarded_connect),
    (socket.socket, "connect_ex", guarded_connect_ex),
    (socket, "getaddrinfo", guarded_getaddrinfo),
    (socket, "gethostbyname", guarded_gethostbyname),
    (socket, "gethostbyname_ex", guarded_gethostbyname),
    (socket, "gethostbyaddr", guarded_gethostbyname),
)


def install_network_guard(setattr_=setattr):
    for owner, name, guard in NETWORK_GUARDS:
        setattr_(owner, name, guard)


def network_guard_installed():
    return all(getattr(owner, name) is guard for owner, name, guard in NETWORK_GUARDS)


# --- Qdrant and embedding-model guards ---------------------------------------

class ForbiddenQdrantClient:
    """Stands in for the shared Qdrant client; any use fails the test."""

    def __getattr__(self, name):
        raise RealServiceAccessError(
            f"Tests must not use the real Qdrant client (client.{name}). "
            "Monkeypatch app.services.vector_service.client with a MagicMock."
        )


def forbidden_embedding_model(*args, **kwargs):
    raise RealServiceAccessError(
        "Tests must not load the real embedding model. Mock it, or mark the test "
        "with @pytest.mark.embedding_model to use the locally cached model."
    )


def forbidden_model_download():
    raise RealServiceAccessError("Tests must not download the embedding model.")


def forbidden_sentence_transformers_module():
    """Stand-in for the sentence_transformers package in sys.modules.

    embedding_service imports SentenceTransformer inside its loader, so putting
    this module in sys.modules makes that import (and any other) get a class
    whose construction fails, without ever importing PyTorch.
    """
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = forbidden_embedding_model
    return module


def no_qdrant_compatibility_check(*args, **kwargs):
    """Replaces QdrantRemote._check_compatibility: no server version request."""
    return None
