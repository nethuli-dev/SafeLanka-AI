"""CORS, health endpoint, route registration and OpenAPI documentation tests.

/health and / are static liveness endpoints: they check no dependencies, so
they must answer without Qdrant, the embedding model or Gemini.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core import config
from app.main import app
from app.services import qa_service, vector_service
from app.services.retrieval_service import RetrievalError
from tests import isolation


client = TestClient(app)

FRONTEND_ORIGIN = "http://localhost:5173"
ALLOWED_ORIGINS = [FRONTEND_ORIGIN, "http://127.0.0.1:5173"]
UNTRUSTED_ORIGINS = [
    "https://evil.example",
    "http://localhost:3000",
    "http://localhost:5173/",   # trailing slash: not an exact match
    "http://localhost:5174",
    "https://localhost:5173",   # different scheme
    "null",                      # sandboxed iframes, file:// pages
]
API_ENDPOINTS = {
    ("/api/documents/upload", "post"),
    ("/api/search", "post"),
    ("/api/ai/test", "post"),
    ("/api/ask", "post"),
    ("/", "get"),
    ("/health", "get"),
}
FAKE_API_KEY = "test-fake-gemini-key-do-not-leak"
FAKE_QDRANT_URL = "http://qdrant-user:qdrant-secret@qdrant.internal:6333"


def preflight(path="/api/ask", origin=FRONTEND_ORIGIN, method="POST", headers=None):
    request_headers = {"Origin": origin, "Access-Control-Request-Method": method}
    if headers:
        request_headers["Access-Control-Request-Headers"] = headers
    return client.options(path, headers=request_headers)


def openapi():
    return client.get("/openapi.json").json()


def operation(path, method="post"):
    return openapi()["paths"][path][method]


def registered_routes():
    """(path, method) of every API route, including routes of included routers.

    Relies on FastAPI internals: in the installed FastAPI (0.165), each
    include_router() adds a private _IncludedRouter wrapper to app.routes whose
    routes live on .original_router. This may need updating after a FastAPI
    upgrade; if it breaks, test_openapi_paths_match_registered_routes fails
    rather than passing silently.
    """
    found = set()
    for route in app.routes:
        router = getattr(route, "original_router", None)  # private _IncludedRouter
        for candidate in (router.routes if router is not None else [route]):
            if isinstance(candidate, APIRoute):
                found.update((candidate.path, method.lower()) for method in candidate.methods)
    return found


# --- CORS: preflight requests -------------------------------------------------

@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
def test_preflight_from_allowed_origin(origin):
    response = preflight(origin=origin, headers="Content-Type")

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin  # echoed, never "*"
    # Credentialed requests (cookies, HTTP authentication) are not allowed.
    assert "access-control-allow-credentials" not in response.headers
    assert response.headers["access-control-max-age"] == "600"
    assert "Origin" in response.headers["vary"]


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
def test_preflight_allows_all_methods(method):
    response = preflight(method=method)

    assert response.status_code == 200
    allowed = {m.strip() for m in response.headers["access-control-allow-methods"].split(",")}
    assert {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"} <= allowed


def test_preflight_echoes_requested_headers():
    # allow_headers=["*"] with explicit origins: the requested headers are echoed back.
    response = preflight(headers="Content-Type, Authorization, X-Request-ID")

    assert response.status_code == 200
    assert response.headers["access-control-allow-headers"] == "Content-Type, Authorization, X-Request-ID"


@pytest.mark.parametrize(
    "path", ["/", "/health", "/api/documents/upload", "/api/search", "/api/ai/test", "/api/ask"]
)
def test_preflight_works_for_every_endpoint(path):
    response = preflight(path=path)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


@pytest.mark.parametrize("origin", UNTRUSTED_ORIGINS)
def test_preflight_from_untrusted_origin_is_refused(origin):
    response = preflight(origin=origin)

    # Starlette answers 400; what matters to the browser is the missing
    # Access-Control-Allow-Origin header, which blocks the real request.
    assert response.status_code == 400
    assert response.text == "Disallowed CORS origin"
    assert "access-control-allow-origin" not in response.headers


def test_options_without_origin_is_not_a_preflight():
    response = client.options("/health")

    assert response.status_code == 405
    assert "access-control-allow-origin" not in response.headers


# --- CORS: actual requests ----------------------------------------------------

@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
def test_simple_request_from_allowed_origin(origin):
    response = client.get("/health", headers={"Origin": origin})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers
    assert "Origin" in response.headers["vary"]


@pytest.mark.parametrize("origin", UNTRUSTED_ORIGINS)
def test_simple_request_from_untrusted_origin_gets_no_allow_origin(origin):
    response = client.get("/health", headers={"Origin": origin})

    # The server still answers (CORS is enforced by the browser), but without
    # Access-Control-Allow-Origin the browser hides the response from the page.
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_request_without_origin_gets_no_cors_headers():
    response = client.get("/health")

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers


def test_validation_error_response_keeps_cors_headers():
    response = client.post("/api/search", json={}, headers={"Origin": FRONTEND_ORIGIN})

    assert response.status_code == 422
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_handled_service_error_response_keeps_cors_headers(monkeypatch):
    def unavailable(*args, **kwargs):
        raise RetrievalError("The knowledge base is temporarily unavailable.", stage="vector_search")
    monkeypatch.setattr(qa_service, "retrieve_chunks", unavailable)

    response = client.post("/api/ask", json={"question": "Flood?"}, headers={"Origin": FRONTEND_ORIGIN})

    # The browser can read the 503 and show its message to the user.
    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


# --- Health endpoints (liveness only) -----------------------------------------

def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"message": "Welcome to SafeLanka AI", "status": "running"}


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "healthy", "application": "SafeLanka AI"}


def test_health_is_independent_of_qdrant_embeddings_and_gemini():
    # conftest.py makes any Qdrant, embedding-model, Gemini or network use fail.
    assert client.get("/health").json() == {"status": "healthy", "application": "SafeLanka AI"}
    assert client.get("/").json() == {"message": "Welcome to SafeLanka AI", "status": "running"}


@pytest.mark.parametrize("method", ["post", "put", "delete", "head"])
def test_health_only_supports_get(method):
    response = client.request(method.upper(), "/health")

    assert response.status_code == 405


def test_api_health_path_is_not_registered():
    # The health endpoint lives at /health (README documents it there).
    assert client.get("/api/health").status_code == 404


# --- Route registration and OpenAPI ------------------------------------------

def test_openapi_json_is_served():
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    spec = response.json()
    assert spec["openapi"].startswith("3.")
    assert spec["info"] == {
        "title": "SafeLanka AI API",
        "description": "Disaster Preparedness and Emergency Knowledge Assistant",
        "version": "1.0.0",
    }


@pytest.mark.parametrize("path, marker", [("/docs", "swagger-ui"), ("/redoc", "redoc")])
def test_interactive_docs_are_served(path, marker):
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert marker in response.text.lower()
    assert "/openapi.json" in response.text


def test_openapi_paths_match_registered_routes():
    documented = {(path, method) for path, methods in openapi()["paths"].items() for method in methods}

    assert registered_routes() == API_ENDPOINTS
    assert documented == API_ENDPOINTS


@pytest.mark.parametrize(
    "path, method, operation_id, tags",
    [
        ("/api/documents/upload", "post", "upload_document_api_documents_upload_post", ["Documents"]),
        ("/api/search", "post", "search_knowledge_api_search_post", ["Search"]),
        ("/api/ai/test", "post", "test_gemini_api_ai_test_post", ["AI"]),
        ("/api/ask", "post", "ask_question_api_ask_post", ["Ask"]),
        ("/", "get", "home__get", None),
        ("/health", "get", "health_check_health_get", None),
    ],
)
def test_operation_ids_and_tags(path, method, operation_id, tags):
    op = operation(path, method)

    assert op["operationId"] == operation_id
    assert op.get("tags") == tags


def test_operation_ids_are_unique():
    ids = [op["operationId"] for methods in openapi()["paths"].values() for op in methods.values()]

    assert len(ids) == len(set(ids))


def test_upload_request_schema_documents_pdf_file():
    op = operation("/api/documents/upload")
    body = op["requestBody"]
    spec = openapi()
    schema_ref = body["content"]["multipart/form-data"]["schema"]["$ref"]
    schema = spec["components"]["schemas"][schema_ref.split("/")[-1]]

    assert body["required"] is True
    assert schema["required"] == ["file"]
    assert schema["properties"]["file"]["type"] == "string"
    assert schema["properties"]["file"]["contentMediaType"] == "application/octet-stream"


def test_search_request_schema():
    schema = openapi()["components"]["schemas"]["SearchRequest"]

    assert schema["required"] == ["query"]
    assert schema["properties"]["query"]["type"] == "string"
    top_k = schema["properties"]["top_k"]
    assert top_k["type"] == "integer"
    assert top_k["minimum"] == 1
    assert top_k["maximum"] == 10
    assert top_k["default"] == 5


def test_ask_request_and_response_schemas():
    schemas = openapi()["components"]["schemas"]
    request, response, source = schemas["AskRequest"], schemas["AskResponse"], schemas["AskSource"]

    assert request["required"] == ["question"]
    assert request["properties"]["question"]["maxLength"] == 1000
    assert request["properties"]["top_k"]["minimum"] == 1
    assert request["properties"]["top_k"]["maximum"] == 10
    assert set(request["properties"]["min_score"]["anyOf"][0].items()) >= {
        ("type", "number"), ("minimum", -1.0), ("maximum", 1.0),
    }
    assert set(response["properties"]) == {
        "answer", "status", "sources", "source_ids", "model",
        "citation_status", "cited_source_ids", "invalid_citations",
        "answer_language", "query_translated",
    }
    assert set(request["properties"]) == {"question", "top_k", "min_score", "language"}
    assert request["properties"]["language"]["anyOf"] == [
        {"type": "string", "enum": ["en", "si", "ta"]}, {"type": "null"},
    ]
    assert "language" not in request["required"]  # optional; omitted = the previous behaviour
    assert request["properties"]["language"].get("default") is None
    assert "translated to English" in request["properties"]["language"]["description"]
    assert response["properties"]["answer_language"]["anyOf"] == [
        {"type": "string", "enum": ["en", "si", "ta"]}, {"type": "null"},
    ]
    assert response["properties"]["query_translated"]["type"] == "boolean"
    assert set(response["required"]) == set(response["properties"])
    assert response["properties"]["status"]["enum"] == [
        "answered", "no_documents", "no_relevant_evidence", "evidence_too_large", "insufficient_evidence",
    ]
    assert response["properties"]["citation_status"]["anyOf"] == [
        {"type": "string", "enum": ["valid", "partially_valid", "invalid", "missing"]},
        {"type": "null"},
    ]
    assert set(source["properties"]) == {"source_id", "filename", "page_number", "document_id", "cited", "origin"}
    assert operation("/api/ask")["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/AskResponse"
    }


def test_ai_test_request_and_response_schemas():
    schemas = openapi()["components"]["schemas"]

    assert schemas["AITestRequest"]["required"] == ["prompt"]
    assert schemas["AITestRequest"]["properties"]["prompt"]["maxLength"] == 8000
    assert set(schemas["AITestResponse"]["properties"]) == {"response", "model"}
    assert operation("/api/ai/test")["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/AITestResponse"
    }


@pytest.mark.parametrize("path", ["/api/documents/upload", "/api/search", "/api/ai/test", "/api/ask"])
def test_validation_error_response_is_documented(path):
    responses = operation(path)["responses"]

    assert responses["422"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/HTTPValidationError"
    }


def test_openapi_exposes_no_secrets_or_environment_values(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_API_KEY)
    monkeypatch.setenv("QDRANT_URL", FAKE_QDRANT_URL)
    app.openapi_schema = None  # regenerate with these values present
    try:
        text = client.get("/openapi.json").text
        docs = client.get("/docs").text + client.get("/redoc").text
    finally:
        app.openapi_schema = None

    for value in (FAKE_API_KEY, "qdrant-secret", "qdrant.internal", "6333", "GEMINI_API_KEY",
                  "QDRANT_URL", "/Users/", "safelanka_knowledge"):
        assert value not in text
        assert value not in docs


# --- Documented responses -------------------------------------------------------
# A strict xfail marks a remaining defect: remove the marker when fixing it.

def test_search_success_response_schema_is_documented():
    schema = operation("/api/search")["responses"]["200"]["content"]["application/json"]["schema"]

    assert schema == {"$ref": "#/components/schemas/SearchResponse"}
    item = openapi()["components"]["schemas"]["SearchResultItem"]
    assert set(item["properties"]) == {"text", "filename", "page_number", "document_id", "chunk_id", "score", "origin"}


@pytest.mark.parametrize(
    "path, status_codes",
    [
        ("/api/documents/upload", {"400", "409", "413", "500", "503"}),
        ("/api/search", {"429", "500", "503"}),
        ("/api/ai/test", {"429", "500", "502", "503", "504"}),
        ("/api/ask", {"429", "500", "502", "503", "504"}),
    ],
)
def test_error_responses_are_documented(path, status_codes):
    documented = set(operation(path)["responses"])

    assert status_codes <= documented


@pytest.mark.parametrize("path, body", [
    ("/api/ask", {"question": "PRIVATE " + "x" * 1000}),
    ("/api/search", {"query": "PRIVATE " + "x" * 1000}),
    ("/api/ai/test", {"prompt": "PRIVATE " + "x" * 8000}),
    ("/api/ask", ["PRIVATE"]),
])
def test_validation_errors_never_repeat_what_was_sent(path, body):
    response = client.post(path, json=body)

    assert response.status_code == 422
    assert "PRIVATE" not in response.text
    # Everything else FastAPI normally returns is kept.
    for issue in response.json()["detail"]:
        assert {"type", "loc", "msg"} <= set(issue)
        assert "input" not in issue


def _schema_types(schema):
    """JSON types a (possibly anyOf/oneOf) schema allows."""
    types = {schema.get("type")}
    for option in schema.get("anyOf", []) + schema.get("oneOf", []):
        types.add(option.get("type"))
    return types - {None}


@pytest.mark.xfail(strict=True, reason=(
    "Documentation defect: /api/documents/upload documents 422 only as FastAPI's "
    "HTTPValidationError (detail = array of errors), but its own invalid-PDF 422 "
    "responses return {'detail': '<message>'} with a string detail"
))
def test_defect_upload_application_422_shape_should_be_documented(monkeypatch):
    # Empty knowledge base, so the duplicate check passes and the PDF is parsed.
    qdrant = MagicMock()
    qdrant.collection_exists.return_value = False
    monkeypatch.setattr(vector_service, "client", qdrant)

    request_validation = client.post("/api/documents/upload", files={})
    invalid_pdf = client.post(
        "/api/documents/upload", files={"file": ("broken.pdf", b"%PDF-1.7\n", "application/pdf")}
    )

    # Two different 422 bodies from the same endpoint (actual behaviour).
    assert request_validation.status_code == 422
    assert isinstance(request_validation.json()["detail"], list)
    assert invalid_pdf.status_code == 422
    assert invalid_pdf.json() == {"detail": "Unable to read this PDF document."}
    qdrant.upsert.assert_not_called()

    # The documented 422 schema must also allow the string detail.
    spec = openapi()
    schema_ref = operation("/api/documents/upload")["responses"]["422"]["content"]["application/json"]["schema"]["$ref"]
    detail_schema = spec["components"]["schemas"][schema_ref.split("/")[-1]]["properties"]["detail"]
    assert "string" in _schema_types(detail_schema), (
        f"documented 422 detail allows {sorted(_schema_types(detail_schema))}, "
        "but invalid-PDF errors return a string"
    )


# --- Upload response schema ----------------------------------------------------

def test_upload_success_response_schema_is_documented():
    schema = operation("/api/documents/upload")["responses"]["200"]["content"]["application/json"]["schema"]
    model = openapi()["components"]["schemas"]["DocumentUploadResponse"]

    assert schema == {"$ref": "#/components/schemas/DocumentUploadResponse"}
    assert set(model["properties"]) == {
        "message", "document_id", "filename", "file_hash", "total_pages", "total_chunks", "stored_vectors",
    }
    assert set(model["required"]) == set(model["properties"])
    assert "chunks" not in model["properties"]


# --- CORS configuration (CORS_ORIGINS) -----------------------------------------

def test_app_uses_the_configured_cors_origins():
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")

    # The test environment leaves CORS_ORIGINS blank, so the defaults apply.
    assert cors.kwargs["allow_origins"] == config.get_cors_origins() == ALLOWED_ORIGINS
    # The frontend sends no cookies or HTTP authentication.
    assert cors.kwargs["allow_credentials"] is False


@pytest.mark.parametrize("value", [None, "", "   ", " , ,"])
def test_cors_origins_default_to_local_development(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("CORS_ORIGINS", value)

    assert config.get_cors_origins() == ["http://localhost:5173", "http://127.0.0.1:5173"]


def test_cors_origins_support_multiple_values(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        " https://safelanka.example , https://www.safelanka.example/,http://localhost:5173,"
        "https://safelanka.example",
    )

    # Trimmed, trailing slash removed (browsers send origins without one), deduplicated.
    assert config.get_cors_origins() == [
        "https://safelanka.example", "https://www.safelanka.example", "http://localhost:5173",
    ]


@pytest.mark.parametrize("value", ["*", "https://safelanka.example,*"])
def test_cors_wildcard_is_rejected(monkeypatch, value):
    # Only listed sites may call the API from a browser; a wildcard would allow any site.
    monkeypatch.setenv("CORS_ORIGINS", value)

    with pytest.raises(ValueError, match="explicit origins"):
        config.get_cors_origins()


@pytest.mark.parametrize("value", [
    "safelanka.example",                      # no scheme
    "ftp://safelanka.example",                # not http(s)
    "https://safelanka.example/app",          # a path is not part of an origin
    "https://safelanka.example?x=1",
    "https://safelanka.example#top",
    "https://user:secret@safelanka.example",  # credentials
    "https://",                               # no host
    "https://safelanka.example:99999",        # invalid port
    "null",
    "https://safelanka.example,not-an-origin",
])
def test_cors_origins_must_be_exact_origins(monkeypatch, value):
    monkeypatch.setenv("CORS_ORIGINS", value)

    with pytest.raises(ValueError, match="CORS_ORIGINS has 1 invalid entr") as caught:
        config.get_cors_origins()
    assert "secret" not in str(caught.value)  # entries are counted, never echoed


def test_cors_origins_accept_a_production_frontend_and_local_development(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://safelanka-ai.vercel.app,https://safelanka.example:8443,http://localhost:5173,http://[::1]:5173",
    )

    assert config.get_cors_origins() == [
        "https://safelanka-ai.vercel.app", "https://safelanka.example:8443",
        "http://localhost:5173", "http://[::1]:5173",
    ]


# Starts the app in a fresh interpreter (CORS is configured at import time),
# with the same protections as conftest.py, and sends preflight requests.
_CORS_PROBE = """
import json
from tests import isolation
isolation.install_network_guard()
from qdrant_client.qdrant_remote import QdrantRemote
QdrantRemote._check_compatibility = staticmethod(isolation.no_qdrant_compatibility_check)
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
results = {}
for origin in ("https://safelanka.example", "https://admin.safelanka.example", "http://localhost:5173"):
    response = client.options("/api/ask", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    results[origin] = [response.status_code, response.headers.get("access-control-allow-origin")]
print(json.dumps(results))
"""


def test_custom_cors_origins_are_applied_by_the_app():
    environment = {
        **os.environ,
        **isolation.TEST_ENVIRONMENT,
        "PYTHONDONTWRITEBYTECODE": "1",
        "CORS_ORIGINS": "https://safelanka.example, https://admin.safelanka.example/",
    }

    result = subprocess.run(
        [sys.executable, "-c", _CORS_PROBE], cwd=Path(__file__).resolve().parents[1],
        env=environment, capture_output=True, text=True, timeout=120,
    )

    assert result.returncode == 0, result.stderr[-2000:]
    preflights = json.loads(result.stdout.strip().splitlines()[-1])
    assert preflights == {
        "https://safelanka.example": [200, "https://safelanka.example"],
        "https://admin.safelanka.example": [200, "https://admin.safelanka.example"],
        # Custom origins replace the development defaults.
        "http://localhost:5173": [400, None],
    }
