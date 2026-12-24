"""PUBLIC_DEPLOYMENT mode and rate limiting, tested on apps built by create_app().

Each test builds its own app from the environment it sets, so the shared
app.main.app used by other tests is never changed. Rate-limit tests send
invalid bodies (answered 422 by validation), so no request reaches the
knowledge base, the embedding model or Gemini.
"""

import logging

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.core.rate_limit import RATE_LIMITED_DETAIL
from app.main import create_app


SETTINGS = (
    "PUBLIC_DEPLOYMENT", "RATE_LIMIT_ENABLED", "RATE_LIMIT_WINDOW_SECONDS",
    "RATE_LIMIT_ASK_REQUESTS", "RATE_LIMIT_SEARCH_REQUESTS", "TRUSTED_PROXY_HOPS",
)
DISABLED_IN_PUBLIC = ("/api/documents/upload", "/api/ai/test")
ALWAYS_AVAILABLE = ("/api/ask", "/api/search", "/", "/health")
FRONTEND_ORIGIN = "http://localhost:5173"


@pytest.fixture
def environment(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    # A public deployment must name its frontend origin (it may not rely on the
    # local default); QDRANT_URL is already set by the test isolation.
    monkeypatch.setenv("CORS_ORIGINS", FRONTEND_ORIGIN)
    return monkeypatch


def build(environment, **settings) -> TestClient:
    for name, value in settings.items():
        environment.setenv(name, value)
    return TestClient(create_app())


def route_paths(application) -> set[str]:
    """Paths of every route, including routes of included routers.

    Same FastAPI internals as test_api_configuration.registered_routes: each
    include_router() adds a private wrapper whose routes are on .original_router.
    The OpenAPI assertions below check the same thing through the public schema.
    """
    paths = set()
    for route in application.routes:
        router = getattr(route, "original_router", None)
        for candidate in (router.routes if router is not None else [route]):
            paths.add(getattr(candidate, "path", None))
    return paths


# --- Settings a public deployment must set explicitly -------------------------------

@pytest.mark.parametrize("missing", [("CORS_ORIGINS",), ("QDRANT_URL",), ("CORS_ORIGINS", "QDRANT_URL")])
@pytest.mark.parametrize("blank", [None, "", "   "])
def test_public_deployment_refuses_to_start_on_local_defaults(environment, missing, blank):
    # Without them the app would start, pass /health, and fail every browser
    # request (CORS allows only localhost) and every question (Qdrant on localhost).
    for name in missing:
        if blank is None:
            environment.delenv(name, raising=False)
        else:
            environment.setenv(name, blank)
    environment.setenv("PUBLIC_DEPLOYMENT", "true")

    with pytest.raises(ValueError) as error:
        create_app()

    message = str(error.value)
    for name in ("CORS_ORIGINS", "QDRANT_URL"):
        assert (name in message) == (name in missing)
    assert "PUBLIC_DEPLOYMENT" in message


def test_the_required_settings_error_never_echoes_values(environment):
    environment.setenv("QDRANT_URL", "https://secret-cluster.example:6333")
    environment.delenv("CORS_ORIGINS", raising=False)
    environment.setenv("QDRANT_API_KEY", "not-a-real-key-123")
    environment.setenv("PUBLIC_DEPLOYMENT", "true")

    with pytest.raises(ValueError) as error:
        create_app()

    assert "secret-cluster" not in str(error.value)
    assert "not-a-real-key-123" not in str(error.value)


def test_local_development_still_starts_on_the_defaults(environment):
    environment.delenv("CORS_ORIGINS", raising=False)
    environment.delenv("QDRANT_URL", raising=False)

    client = TestClient(create_app())

    assert client.get("/health").status_code == 200
    assert client.options(
        "/api/ask", headers={"Origin": FRONTEND_ORIGIN, "Access-Control-Request-Method": "POST"},
    ).headers.get("access-control-allow-origin") == FRONTEND_ORIGIN


def test_public_deployment_starts_when_the_required_settings_are_set(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", CORS_ORIGINS="https://safelanka.example")

    assert client.get("/health").status_code == 200
    preflight = client.options(
        "/api/ask", headers={"Origin": "https://safelanka.example", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.headers.get("access-control-allow-origin") == "https://safelanka.example"


# --- PUBLIC_DEPLOYMENT -------------------------------------------------------------

@pytest.mark.parametrize("value, expected", [
    (None, False), ("", False), ("false", False), ("0", False), ("no", False), ("off", False),
    ("true", True), ("TRUE", True), (" 1 ", True), ("yes", True), ("On", True),
])
def test_public_deployment_setting(environment, value, expected):
    if value is not None:
        environment.setenv("PUBLIC_DEPLOYMENT", value)
    assert config.is_public_deployment() is expected


def test_local_development_keeps_every_route(environment):
    client = build(environment)

    assert set(DISABLED_IN_PUBLIC + ALWAYS_AVAILABLE) <= route_paths(client.app)
    assert set(DISABLED_IN_PUBLIC) <= set(client.get("/openapi.json").json()["paths"])
    assert client.app.state.public_deployment is False
    assert client.app.state.rate_limits.enabled is False


def test_public_deployment_does_not_register_upload_or_the_gemini_diagnostic(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true")

    paths = route_paths(client.app)
    assert not set(DISABLED_IN_PUBLIC) & paths
    assert set(ALWAYS_AVAILABLE) <= paths
    documented = set(client.get("/openapi.json").json()["paths"])
    assert documented == {"/api/ask", "/api/search", "/", "/health"}


@pytest.mark.parametrize("path", DISABLED_IN_PUBLIC)
@pytest.mark.parametrize("method", ["post", "get", "put"])
def test_disabled_routes_answer_not_found(environment, path, method):
    client = build(environment, PUBLIC_DEPLOYMENT="true")

    response = client.request(method.upper(), path, files={"file": ("guide.pdf", b"%PDF-1.4")} if method == "post" else None)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_public_deployment_keeps_ask_search_and_health_working(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true")

    assert client.get("/health").json() == {"status": "healthy", "application": "SafeLanka AI"}
    # Validation runs (422), so the routes are live; no service is reached.
    assert client.post("/api/ask", json={}).status_code == 422
    assert client.post("/api/search", json={}).status_code == 422


@pytest.mark.parametrize("value", ["ture", "enabled", "2", "public"])
def test_an_unrecognised_public_deployment_value_stops_startup(environment, value):
    environment.setenv("PUBLIC_DEPLOYMENT", value)

    with pytest.raises(ValueError, match="PUBLIC_DEPLOYMENT must be true or false"):
        create_app()


def test_public_deployment_refuses_to_start_without_rate_limiting(environment):
    environment.setenv("PUBLIC_DEPLOYMENT", "true")
    environment.setenv("RATE_LIMIT_ENABLED", "false")

    with pytest.raises(ValueError, match="RATE_LIMIT_ENABLED"):
        create_app()


def test_invalid_cors_origins_stop_startup(environment):
    environment.setenv("CORS_ORIGINS", "https://safelanka.example/app")

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        create_app()


# --- Rate limiting through the app ---------------------------------------------------

def test_requests_over_the_limit_get_429_with_retry_after(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="3")

    statuses = [client.post("/api/ask", json={}).status_code for _ in range(3)]
    limited = client.post("/api/ask", json={"question": "a private question that must not be logged"})

    assert statuses == [422, 422, 422]
    assert limited.status_code == 429
    assert limited.json() == {"detail": RATE_LIMITED_DETAIL}
    assert 1 <= int(limited.headers["retry-after"]) <= 60


def test_429_responses_carry_cors_headers_for_the_browser(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1")
    client.post("/api/ask", json={}, headers={"Origin": FRONTEND_ORIGIN})

    limited = client.post("/api/ask", json={}, headers={"Origin": FRONTEND_ORIGIN})

    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_preflight_requests_are_not_counted(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1")
    for _ in range(5):
        preflight = client.options(
            "/api/ask", headers={"Origin": FRONTEND_ORIGIN, "Access-Control-Request-Method": "POST"},
        )
        assert preflight.status_code == 200

    assert client.post("/api/ask", json={}).status_code == 422


def test_ask_and_search_have_separate_limits(environment):
    client = build(
        environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1", RATE_LIMIT_SEARCH_REQUESTS="2",
    )

    assert client.post("/api/ask", json={}).status_code == 422
    assert client.post("/api/ask", json={}).status_code == 429
    assert [client.post("/api/search", json={}).status_code for _ in range(3)] == [422, 422, 429]


def test_other_endpoints_are_not_limited(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1")
    client.post("/api/ask", json={})

    assert all(client.get("/health").status_code == 200 for _ in range(20))
    assert client.get("/api/ask").status_code == 405  # not a POST: not counted, not limited


def test_clients_behind_a_trusted_proxy_are_limited_separately(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1", TRUSTED_PROXY_HOPS="1")

    def ask(forwarded):
        return client.post("/api/ask", json={}, headers={"X-Forwarded-For": forwarded}).status_code

    assert ask("198.51.100.1") == 422
    assert ask("198.51.100.1") == 429
    # A forged left-hand entry does not give the same client a new allowance.
    assert ask("1.2.3.4, 198.51.100.1") == 429
    assert ask("198.51.100.2") == 422


def test_forwarded_headers_are_ignored_without_trusted_proxies(environment):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1")

    assert client.post("/api/ask", json={}, headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 422
    # Changing the header does not escape the limit: the connection address is used.
    assert client.post("/api/ask", json={}, headers={"X-Forwarded-For": "198.51.100.2"}).status_code == 429


def test_rate_limiting_is_off_by_default_for_local_development(environment):
    client = build(environment, RATE_LIMIT_ASK_REQUESTS="1")

    assert [client.post("/api/ask", json={}).status_code for _ in range(5)] == [422] * 5


def test_rate_limiting_can_be_enabled_for_local_development(environment):
    client = build(environment, RATE_LIMIT_ENABLED="true", RATE_LIMIT_ASK_REQUESTS="1")

    assert [client.post("/api/ask", json={}).status_code for _ in range(2)] == [422, 429]
    assert "/api/documents/upload" in route_paths(client.app)  # only PUBLIC_DEPLOYMENT removes routes


def test_rejections_log_neither_the_question_nor_the_client_address(environment, caplog):
    client = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1", TRUSTED_PROXY_HOPS="1")
    # top_k=0 is invalid, so the one request that is let through stops at validation (422).
    question = {"question": "Where is my family sheltering tonight?", "top_k": 0}
    headers = {"X-Forwarded-For": "198.51.100.77"}

    with caplog.at_level(logging.DEBUG):
        client.post("/api/ask", json=question, headers=headers)
        for _ in range(3):
            assert client.post("/api/ask", json=question, headers=headers).status_code == 429

    assert "sheltering" not in caplog.text and "198.51.100.77" not in caplog.text
    rejections = [record for record in caplog.records if "Rate limit exceeded" in record.getMessage()]
    assert len(rejections) == 1  # logged once per window, not once per request
    assert "/api/ask" in rejections[0].getMessage()


def test_each_app_has_its_own_counters(environment):
    first = build(environment, PUBLIC_DEPLOYMENT="true", RATE_LIMIT_ASK_REQUESTS="1")
    second = TestClient(create_app())

    assert first.post("/api/ask", json={}).status_code == 422
    assert first.post("/api/ask", json={}).status_code == 429
    assert second.post("/api/ask", json={}).status_code == 422  # in-memory, per process and per app
