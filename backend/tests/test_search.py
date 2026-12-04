from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import app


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
