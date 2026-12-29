from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.api import search as search_api
from app.main import app
from app.services import embedding_service, vector_service
from app.services.retrieval_service import KNOWLEDGE_BASE_UNAVAILABLE


client = TestClient(app)


def test_search_success_and_metadata(monkeypatch):
    fake_embedding = [0.1] * 384

    mock_query_embedding = MagicMock(return_value=fake_embedding)
    monkeypatch.setattr(
        "app.api.search.generate_query_embedding",
        mock_query_embedding
    )

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.return_value = True
    mock_qdrant.query_points.return_value = SimpleNamespace(
        points=[
            SimpleNamespace(
                score=0.9125,
                payload={
                    "text": "Move to higher ground immediately during flood warnings.",
                    "filename": "dmc_flood_guide.pdf",
                    "page_number": 4,
                    "document_id": "doc-123",
                    "chunk_id": "page-4-chunk-0",
                }
            ),
            SimpleNamespace(
                score=0.8412,
                payload={
                    "text": "Keep an emergency kit with clean water and flashlight.",
                    "filename": "dmc_flood_guide.pdf",
                    "page_number": 7,
                    "document_id": "doc-123",
                    "chunk_id": "page-7-chunk-1",
                }
            ),
        ]
    )
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    response = client.post(
        "/api/search",
        json={
            "query": "What should I do during heavy rain and flooding?",
            "top_k": 5
        }
    )

    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "What should I do during heavy rain and flooding?"
    assert data["top_k"] == 5
    assert data["total_results"] == 2
    assert len(data["results"]) == 2

    first = data["results"][0]
    assert first["text"] == "Move to higher ground immediately during flood warnings."
    assert first["filename"] == "dmc_flood_guide.pdf"
    assert first["page_number"] == 4
    assert first["document_id"] == "doc-123"
    assert first["chunk_id"] == "page-4-chunk-0"
    assert first["score"] == 0.9125

    mock_query_embedding.assert_called_once_with(
        "What should I do during heavy rain and flooding?"
    )
    mock_qdrant.query_points.assert_called_once_with(
        collection_name="safelanka_knowledge",
        query=fake_embedding,
        limit=5,
        with_payload=True
    )


def test_search_default_top_k_and_bounds(monkeypatch):
    monkeypatch.setattr(
        "app.api.search.generate_query_embedding",
        lambda query: [0.2] * 384
    )

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.return_value = True
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[])
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    # Default top_k should be 5 when omitted.
    response = client.post(
        "/api/search",
        json={"query": "Landslide evacuation steps"}
    )
    assert response.status_code == 200
    assert response.json()["top_k"] == 5
    mock_qdrant.query_points.assert_called_once_with(
        collection_name="safelanka_knowledge",
        query=[0.2] * 384,
        limit=5,
        with_payload=True
    )

    # Out-of-range top_k must be rejected.
    assert client.post("/api/search", json={"query": "Floods", "top_k": 0}).status_code == 422
    assert client.post("/api/search", json={"query": "Floods", "top_k": 11}).status_code == 422


def test_search_empty_query_validation(monkeypatch):
    mock_query_embedding = MagicMock()
    monkeypatch.setattr(
        "app.api.search.generate_query_embedding",
        mock_query_embedding
    )

    for bad_query in ["", "   ", "\n\t"]:
        response = client.post(
            "/api/search",
            json={"query": bad_query, "top_k": 5}
        )
        assert response.status_code == 422

    mock_query_embedding.assert_not_called()


def test_search_missing_collection(monkeypatch):
    monkeypatch.setattr(
        "app.api.search.generate_query_embedding",
        lambda query: [0.3] * 384
    )

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.return_value = False
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    response = client.post(
        "/api/search",
        json={"query": "Tsunami emergency hotline", "top_k": 3}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_results"] == 0
    assert data["results"] == []
    assert "Upload a PDF document first" in data["message"]
    mock_qdrant.query_points.assert_not_called()


def test_search_no_matching_results(monkeypatch):
    monkeypatch.setattr(
        "app.api.search.generate_query_embedding",
        lambda query: [0.4] * 384
    )

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.return_value = True
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[])
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    response = client.post(
        "/api/search",
        json={"query": "Unrelated topic query", "top_k": 5}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_results"] == 0
    assert data["results"] == []
    assert data["message"] == "No matching results found."


# --- Helpers for the Phase 3D.2 tests -----------------------------------------

SEARCH_URL = "/api/search"
QUERY = "What should I do during a flood warning?"
FAKE_EMBEDDING = [0.123456] * 384
UNAVAILABLE_503 = {"detail": KNOWLEDGE_BASE_UNAVAILABLE}  # same as /api/ask
RESPONSE_KEYS = {"query", "top_k", "total_results", "results", "message"}
RESULT_KEYS = {"text", "filename", "page_number", "document_id", "chunk_id", "score", "origin"}


def search(payload):
    return client.post(SEARCH_URL, json=payload)


def make_point(score=0.9, **payload_overrides):
    payload = {
        "text": "Move to higher ground immediately during flood warnings.",
        "filename": "dmc_flood_guide.pdf",
        "page_number": 4,
        "document_id": "doc-123",
        "chunk_id": "page-4-chunk-0",
    }
    payload.update(payload_overrides)
    return SimpleNamespace(score=score, payload=payload)


@pytest.fixture
def mock_embedding(monkeypatch):
    embed = MagicMock(return_value=FAKE_EMBEDDING)
    monkeypatch.setattr(search_api, "generate_query_embedding", embed)
    return embed


@pytest.fixture
def mock_qdrant(monkeypatch):
    """Existing collection; tests set query_points results or failures."""
    qdrant = MagicMock()
    qdrant.collection_exists.return_value = True
    qdrant.query_points.return_value = SimpleNamespace(points=[make_point()])
    monkeypatch.setattr(vector_service, "client", qdrant)
    return qdrant


def qdrant_unavailable_error():
    # What qdrant-client raises when the server cannot be reached.
    return ResponseHandlingException(
        httpx.ConnectError("Connection refused: http://qdrant-user:qdrant-secret@qdrant:6333")
    )


# --- Confirmed behaviour: successful responses --------------------------------

def test_search_response_contains_only_intended_fields(mock_embedding, mock_qdrant):
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[
        make_point(0.91, file_hash="a" * 64, vector=[0.9] * 384, internal_note="debug"),
        make_point(0.84, chunk_id="page-7-chunk-1", page_number=7),
    ])

    response = search({"query": QUERY, "top_k": 2})

    assert response.status_code == 200
    data = response.json()
    assert set(data) == RESPONSE_KEYS
    assert data == {
        "query": QUERY,
        "top_k": 2,
        "total_results": 2,
        "results": data["results"],
        "message": "Search completed successfully.",
    }
    assert [result["score"] for result in data["results"]] == [0.91, 0.84]
    for result in data["results"]:
        assert set(result) == RESULT_KEYS  # no file_hash, vectors or other payload keys
    # Neither the query embedding nor stored vectors are returned.
    assert "0.123456" not in response.text
    assert "a" * 64 not in response.text and "debug" not in response.text


@pytest.mark.parametrize("filename, origin", [
    ("nbro-monsoon-landslide-preparedness-en-2021.pdf", "sri_lanka"),
    ("readygov-tsunami-info-sheet-en-2024.pdf", "international"),
    ("Unknown leaflet.pdf", None),  # never guessed
    (None, None),
    (7, None),
])
def test_search_results_say_who_published_them(mock_embedding, mock_qdrant, filename, origin):
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[make_point(filename=filename)])

    response = search({"query": QUERY})

    assert response.status_code == 200
    assert response.json()["results"][0]["origin"] == origin


def test_search_strips_query_before_embedding(mock_embedding, mock_qdrant):
    response = search({"query": f"  {QUERY}\n"})

    assert response.json()["query"] == QUERY
    mock_embedding.assert_called_once_with(QUERY)


def test_search_result_with_missing_payload_uses_defaults(mock_embedding, mock_qdrant):
    mock_qdrant.query_points.return_value = SimpleNamespace(
        points=[SimpleNamespace(score=0.5, payload=None)]
    )

    response = search({"query": QUERY})

    assert response.status_code == 200
    assert response.json()["results"] == [{
        "text": "", "filename": "", "page_number": None,
        "document_id": "", "chunk_id": "", "score": 0.5, "origin": None,
    }]


def test_search_missing_collection_response(mock_embedding, mock_qdrant):
    mock_qdrant.collection_exists.return_value = False

    response = search({"query": QUERY, "top_k": 3})

    assert response.status_code == 200
    assert response.json() == {
        "query": QUERY,
        "top_k": 3,
        "total_results": 0,
        "results": [],
        "message": "No knowledge collection found. Upload a PDF document first.",
    }
    mock_qdrant.query_points.assert_not_called()


def test_search_existing_collection_without_results(mock_embedding, mock_qdrant):
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[])

    response = search({"query": QUERY})

    assert response.status_code == 200
    assert response.json() == {
        "query": QUERY,
        "top_k": 5,
        "total_results": 0,
        "results": [],
        "message": "No matching results found.",
    }


# --- Confirmed behaviour: request validation ----------------------------------

@pytest.mark.parametrize("top_k", [1, 10])
def test_search_top_k_bounds_are_inclusive(mock_embedding, mock_qdrant, top_k):
    assert search({"query": QUERY, "top_k": top_k}).status_code == 200
    assert mock_qdrant.query_points.call_args.kwargs["limit"] == top_k


@pytest.mark.parametrize("top_k", [0, -1, -100])
def test_search_top_k_below_minimum_rejected(mock_embedding, top_k):
    assert search({"query": QUERY, "top_k": top_k}).status_code == 422
    mock_embedding.assert_not_called()


@pytest.mark.parametrize("top_k", [11, 100, 10**9])
def test_search_top_k_above_maximum_rejected(mock_embedding, top_k):
    assert search({"query": QUERY, "top_k": top_k}).status_code == 422
    mock_embedding.assert_not_called()


@pytest.mark.parametrize("top_k", [None, 2.5, "abc"])
def test_search_top_k_invalid_types_rejected(mock_embedding, top_k):
    assert search({"query": QUERY, "top_k": top_k}).status_code == 422
    mock_embedding.assert_not_called()


def test_search_top_k_false_rejected(mock_embedding):
    # Rejected today only because False becomes 0, which is below the minimum.
    assert search({"query": QUERY, "top_k": False}).status_code == 422
    mock_embedding.assert_not_called()


def test_search_top_k_true_rejected(mock_embedding):
    # Same rule as /api/ask: Pydantic would otherwise turn true into 1.
    response = search({"query": QUERY, "top_k": True})

    assert response.status_code == 422
    assert "boolean" in response.text
    mock_embedding.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [{}, {"query": None}, {"query": 123}, {"query": ""}, {"query": "   "}, {"query": "\n\t "}],
    ids=["missing", "null", "number", "empty", "spaces", "whitespace"],
)
def test_search_invalid_queries_rejected(mock_embedding, payload):
    assert search(payload).status_code == 422
    mock_embedding.assert_not_called()


@pytest.mark.parametrize("length", [1001, 120_000])
def test_search_query_longer_than_1000_characters_rejected(mock_embedding, length):
    # Same limit as /api/ask questions.
    response = search({"query": "f" * length})

    assert response.status_code == 422
    mock_embedding.assert_not_called()


def test_search_query_of_1000_characters_accepted(mock_embedding, mock_qdrant):
    query = "f" * 1000

    response = search({"query": query})

    assert response.status_code == 200
    mock_embedding.assert_called_once_with(query)


# --- Service failures: same 503 as /api/ask ----------------------------------

@pytest.mark.parametrize("failing_call", ["collection_exists", "query_points"])
def test_search_qdrant_unavailable_returns_503(mock_embedding, mock_qdrant, failing_call):
    getattr(mock_qdrant, failing_call).side_effect = qdrant_unavailable_error()

    response = search({"query": QUERY})

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE_503
    assert "qdrant-secret" not in response.text
    assert "Connection refused" not in response.text


def test_search_embedding_failure_returns_503(mock_embedding, mock_qdrant):
    mock_embedding.side_effect = RuntimeError(f"Model failed while encoding '{QUERY}'")

    response = search({"query": QUERY})

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE_503
    assert "Model failed" not in response.text
    mock_qdrant.query_points.assert_not_called()


def test_qdrant_error_is_logged_by_type_without_details(mock_embedding, mock_qdrant, capsys, caplog):
    mock_qdrant.query_points.side_effect = qdrant_unavailable_error()

    search({"query": QUERY})

    output = capsys.readouterr()
    assert "vector_search: ResponseHandlingException" in caplog.text
    for secret in ("qdrant-secret", "qdrant-user", "Connection refused", QUERY):
        assert secret not in output.out + output.err + caplog.text


def test_embedding_error_is_logged_without_the_query(mock_embedding, mock_qdrant, capsys, caplog):
    mock_embedding.side_effect = RuntimeError(f"Model failed while encoding '{QUERY}'")

    search({"query": QUERY})

    output = capsys.readouterr()
    assert "embedding: RuntimeError" in caplog.text
    assert QUERY not in output.out + output.err + caplog.text


# --- Additional coverage: top_k, unexpected Qdrant data, other exceptions -----


def qdrant_http_error(status_code, reason, body):
    return UnexpectedResponse(status_code, reason, body, httpx.Headers())


@pytest.mark.parametrize("top_k", [2, 3, 7])
def test_search_top_k_values_passed_through(mock_embedding, mock_qdrant, top_k):
    points = [make_point(0.9 - i / 100, chunk_id=f"page-4-chunk-{i}") for i in range(top_k)]
    mock_qdrant.query_points.return_value = SimpleNamespace(points=points)

    data = search({"query": QUERY, "top_k": top_k}).json()

    mock_qdrant.query_points.assert_called_once_with(
        collection_name="safelanka_knowledge",
        query=FAKE_EMBEDDING,
        limit=top_k,
        with_payload=True,
    )
    assert data["top_k"] == top_k
    assert data["total_results"] == top_k
    # Qdrant's ranking order is preserved.
    assert [r["chunk_id"] for r in data["results"]] == [f"page-4-chunk-{i}" for i in range(top_k)]


def test_search_total_results_counts_returned_points_not_top_k(mock_embedding, mock_qdrant):
    mock_qdrant.query_points.return_value = SimpleNamespace(points=[make_point()])

    data = search({"query": QUERY, "top_k": 10}).json()

    assert data["top_k"] == 10
    assert data["total_results"] == 1


def test_search_sinhala_and_tamil_queries(mock_embedding, mock_qdrant):
    for query in ["ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?", "வெள்ளத்தின் போது என்ன செய்ய வேண்டும்?"]:
        response = search({"query": query})

        assert response.status_code == 200
        assert response.json()["query"] == query
        mock_embedding.assert_called_with(query)


@pytest.mark.parametrize(
    "query_response",
    [
        SimpleNamespace(),                                                    # no .points
        SimpleNamespace(points=None),
        SimpleNamespace(points=[SimpleNamespace(score=None, payload={})]),
        SimpleNamespace(points=[SimpleNamespace(score="high", payload={})]),
        SimpleNamespace(points=[SimpleNamespace(score=0.5, payload=["not", "a", "dict"])]),
    ],
    ids=["no-points-attribute", "points-none", "score-none", "score-not-numeric", "payload-not-dict"],
)
def test_search_malformed_qdrant_result_returns_503(mock_embedding, mock_qdrant, query_response):
    # Like /api/ask: any failure inside the vector search is "unavailable".
    mock_qdrant.query_points.return_value = query_response

    response = search({"query": QUERY})

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE_503


def test_search_payload_values_are_returned_without_type_checks(mock_embedding, mock_qdrant):
    # Current behaviour: /api/search has no response model, so payload values
    # are passed through as stored. Ingestion always writes the right types.
    mock_qdrant.query_points.return_value = SimpleNamespace(
        points=[SimpleNamespace(score=0.5, payload={"text": 5, "filename": None, "page_number": "4"})]
    )

    response = search({"query": QUERY})

    assert response.status_code == 200
    assert response.json()["results"] == [{
        "text": 5, "filename": None, "page_number": "4",
        "document_id": "", "chunk_id": "", "score": 0.5, "origin": None,
    }]


@pytest.mark.parametrize(
    "error, leaked_text",
    [
        (ResponseHandlingException(httpx.ReadTimeout("timed out after 10s")), "timed out"),
        (qdrant_http_error(500, "Internal Server Error", b"internal qdrant detail"), "internal qdrant detail"),
        (
            qdrant_http_error(400, "Bad Request", b'{"status":{"error":"Vector dimension error: expected dim: 384"}}'),
            "dimension",
        ),
        (
            # Collection deleted between collection_exists() and query_points().
            qdrant_http_error(404, "Not Found", b'{"status":{"error":"Collection safelanka_knowledge doesn\'t exist!"}}'),
            "doesn't exist",
        ),
    ],
    ids=["timeout", "qdrant-500", "qdrant-400-dimension", "qdrant-404-collection-deleted"],
)
def test_search_other_qdrant_errors_return_503(mock_embedding, mock_qdrant, error, leaked_text):
    mock_qdrant.query_points.side_effect = error

    response = search({"query": QUERY})

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE_503
    assert leaked_text not in response.text


def test_search_model_load_failure_through_real_embedding_service(mock_qdrant, monkeypatch):
    # Real generate_query_embedding; only model loading is replaced (and fails).
    monkeypatch.setattr(search_api, "generate_query_embedding", embedding_service.generate_query_embedding)
    monkeypatch.setattr(
        embedding_service, "get_embedding_model",
        MagicMock(side_effect=OSError("Can't load model from /Users/someone/.cache/huggingface")),
    )

    response = search({"query": QUERY})

    assert response.status_code == 503
    assert response.json() == UNAVAILABLE_503
    assert "huggingface" not in response.text
    mock_qdrant.collection_exists.assert_not_called()
    mock_qdrant.query_points.assert_not_called()


def test_search_error_responses_have_only_detail(mock_embedding, mock_qdrant):
    mock_qdrant.query_points.side_effect = qdrant_unavailable_error()

    response = search({"query": QUERY})

    assert set(response.json()) == {"detail"}
    assert QUERY not in response.text
    assert "0.123456" not in response.text


def test_unexpected_search_error_returns_json_500_and_logs_type_only(mock_embedding, monkeypatch, caplog):
    # A bug outside the embedding/Qdrant calls (here: a malformed service result).
    monkeypatch.setattr(
        search_api, "search_similar_chunks",
        MagicMock(return_value={"collection_exists": True}),  # no "results" key
    )

    response = search({"query": QUERY})

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred while searching the knowledge base."}
    assert "Semantic search failed: KeyError" in caplog.text
    assert QUERY not in caplog.text
