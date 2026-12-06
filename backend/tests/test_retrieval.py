from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from qdrant_client.http.exceptions import ResponseHandlingException

from app.services import embedding_service, retrieval_service
from app.services.retrieval_service import (
    RetrievalError,
    RetrievedChunk,
    retrieve_chunks,
)


FAKE_EMBEDDING = [0.1] * 384

FAKE_RESULTS = [
    {
        "text": "Move to higher ground immediately during flood warnings.",
        "filename": "dmc_flood_guide.pdf",
        "page_number": 4,
        "document_id": "doc-123",
        "chunk_id": "page-4-chunk-0",
        "score": 0.9125,
    },
    {
        "text": "Keep an emergency kit with clean water and a flashlight.",
        "filename": "dmc_flood_guide.pdf",
        "page_number": 7,
        "document_id": "doc-123",
        "chunk_id": "page-7-chunk-1",
        "score": 0.8412,
    },
    {
        "text": "Landslide warning signs include cracks in walls and tilting trees.",
        "filename": "nbro_landslide_guide.pdf",
        "page_number": 2,
        "document_id": "doc-456",
        "chunk_id": "page-2-chunk-0",
        "score": 0.7903,
    },
]


@pytest.fixture(autouse=True)
def block_real_embedding_model(monkeypatch):
    """These tests must never download or load the real E5 model."""
    def forbidden():
        raise AssertionError("Tests must not load the real embedding model.")
    monkeypatch.setattr(embedding_service, "get_embedding_model", forbidden)


@pytest.fixture
def mock_embedding(monkeypatch):
    mock = MagicMock(return_value=FAKE_EMBEDDING)
    monkeypatch.setattr(retrieval_service, "generate_query_embedding", mock)
    return mock


@pytest.fixture
def mock_search(monkeypatch):
    """Replace search_similar_chunks (the service boundary) with a mock."""
    mock = MagicMock(return_value={"collection_exists": True, "results": list(FAKE_RESULTS)})
    monkeypatch.setattr(retrieval_service, "search_similar_chunks", mock)
    return mock


@pytest.fixture
def mock_qdrant(monkeypatch):
    """Keep the real search_similar_chunks but replace the shared Qdrant client."""
    mock = MagicMock()
    mock.collection_exists.return_value = True
    mock.query_points.return_value = SimpleNamespace(points=[])
    monkeypatch.setattr("app.services.vector_service.client", mock)
    return mock


def _qdrant_points(results):
    return SimpleNamespace(points=[
        SimpleNamespace(score=r["score"], payload={k: v for k, v in r.items() if k != "score"})
        for r in results
    ])


def test_retrieve_multiple_chunks(mock_embedding, mock_search):
    result = retrieve_chunks("  What should I do during a flood?  ", top_k=5)

    assert result.status == "ok"
    assert result.collection_exists is True
    assert result.question == "What should I do during a flood?"
    assert result.top_k == 5
    assert result.min_score is None
    assert result.candidates_found == 3
    assert len(result.chunks) == 3
    mock_embedding.assert_called_once_with("What should I do during a flood?")
    mock_search.assert_called_once_with(FAKE_EMBEDDING, 5)


def test_source_ids_are_sequential_from_one(mock_embedding, mock_search):
    result = retrieve_chunks("Flood safety")

    assert [chunk.source_id for chunk in result.chunks] == [1, 2, 3]


def test_metadata_and_scores_are_preserved(mock_embedding, mock_search):
    result = retrieve_chunks("Flood safety")

    for chunk, original in zip(result.chunks, FAKE_RESULTS):
        assert isinstance(chunk, RetrievedChunk)
        assert chunk.text == original["text"]
        assert chunk.filename == original["filename"]
        assert chunk.page_number == original["page_number"]
        assert chunk.document_id == original["document_id"]
        assert chunk.chunk_id == original["chunk_id"]
        assert chunk.score == original["score"]


def test_retrieve_through_real_search_function(mock_embedding, mock_qdrant):
    """End to end through vector_service.search_similar_chunks with a mocked client."""
    mock_qdrant.query_points.return_value = _qdrant_points(FAKE_RESULTS[:2])

    result = retrieve_chunks("Flood safety", top_k=2)

    assert result.status == "ok"
    assert [(c.source_id, c.chunk_id, c.score) for c in result.chunks] == [
        (1, "page-4-chunk-0", 0.9125),
        (2, "page-7-chunk-1", 0.8412),
    ]
    mock_qdrant.query_points.assert_called_once_with(
        collection_name="safelanka_knowledge",
        query=FAKE_EMBEDDING,
        limit=2,
        with_payload=True,
    )


@pytest.mark.parametrize("top_k", [1, 3, 10])
def test_top_k_is_passed_to_qdrant(mock_embedding, mock_qdrant, top_k):
    result = retrieve_chunks("Flood safety", top_k=top_k)

    assert result.top_k == top_k
    assert mock_qdrant.query_points.call_args.kwargs["limit"] == top_k


def test_default_top_k_is_five(mock_embedding, mock_qdrant):
    result = retrieve_chunks("Flood safety")

    assert result.top_k == 5
    assert mock_qdrant.query_points.call_args.kwargs["limit"] == 5


def test_collection_missing(mock_embedding, mock_qdrant):
    mock_qdrant.collection_exists.return_value = False

    result = retrieve_chunks("Tsunami hotline")

    assert result.status == "collection_missing"
    assert result.collection_exists is False
    assert result.chunks == []
    assert result.candidates_found == 0
    mock_qdrant.query_points.assert_not_called()


def test_no_matching_results(mock_embedding, mock_qdrant):
    result = retrieve_chunks("Unrelated topic")

    assert result.status == "no_results"
    assert result.collection_exists is True
    assert result.chunks == []
    assert result.candidates_found == 0


def test_default_applies_no_score_filtering(mock_embedding, mock_search):
    low_scores = [dict(r, score=s) for r, s in zip(FAKE_RESULTS, [0.31, 0.05, -0.2])]
    mock_search.return_value = {"collection_exists": True, "results": low_scores}

    result = retrieve_chunks("Flood safety")

    assert [chunk.score for chunk in result.chunks] == [0.31, 0.05, -0.2]
    assert result.status == "ok"


def test_min_score_filters_and_renumbers(mock_embedding, mock_search):
    result = retrieve_chunks("Flood safety", min_score=0.8412)

    # 0.8412 is kept (inclusive); 0.7903 is dropped.
    assert [(c.source_id, c.chunk_id) for c in result.chunks] == [
        (1, "page-4-chunk-0"),
        (2, "page-7-chunk-1"),
    ]
    assert [c.score for c in result.chunks] == [0.9125, 0.8412]  # unchanged
    assert result.min_score == 0.8412
    assert result.candidates_found == 3


def test_min_score_filters_everything(mock_embedding, mock_search):
    result = retrieve_chunks("Flood safety", min_score=0.95)

    assert result.status == "no_results"
    assert result.chunks == []
    assert result.candidates_found == 3


def test_embedding_failure(mock_embedding, mock_search, caplog):
    question = "my private family evacuation plan"
    mock_embedding.side_effect = RuntimeError(f"model crashed on: {question}")

    with pytest.raises(RetrievalError) as error_info:
        retrieve_chunks(question)

    assert error_info.value.stage == "embedding"
    assert str(error_info.value) == "The knowledge base is temporarily unavailable."
    assert "RuntimeError" in caplog.text
    assert question not in caplog.text
    mock_search.assert_not_called()


@pytest.mark.parametrize("failing_call", ["collection_exists", "query_points"])
def test_qdrant_search_failure(mock_embedding, mock_qdrant, caplog, failing_call):
    getattr(mock_qdrant, failing_call).side_effect = ResponseHandlingException(
        httpx.ConnectError("Connection refused")
    )

    with pytest.raises(RetrievalError) as error_info:
        retrieve_chunks("Flood safety")

    assert error_info.value.stage == "vector_search"
    assert str(error_info.value) == "The knowledge base is temporarily unavailable."
    assert "ResponseHandlingException" in caplog.text
    assert "Connection refused" not in str(error_info.value)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"question": ""},
        {"question": "   \n"},
        {"question": "Flood", "top_k": 0},
        {"question": "Flood", "top_k": -1},
        {"question": "Flood", "top_k": True},
        {"question": "Flood", "min_score": 1.5},
        {"question": "Flood", "min_score": -1.5},
    ],
)
def test_invalid_arguments(mock_embedding, mock_search, kwargs):
    with pytest.raises(ValueError):
        retrieve_chunks(**kwargs)

    mock_embedding.assert_not_called()
    mock_search.assert_not_called()


def test_real_embedding_model_is_blocked():
    with pytest.raises(AssertionError, match="must not load the real embedding model"):
        embedding_service.generate_query_embedding("Flood")
