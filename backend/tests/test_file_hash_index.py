"""The ``file_hash`` payload index that Qdrant Cloud needs for the duplicate check.

Qdrant Cloud's default strict mode refuses to filter on a payload field that has
no index. ``StrictQdrant`` is an in-memory stand-in with that rule; nothing here
connects to a real Qdrant.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from qdrant_client.models import Distance, PayloadSchemaType

from app.api import documents as documents_api
from app.database.qdrant_client import COLLECTION_NAME
from app.main import app
from app.services import vector_service
from app.services.retrieval_service import KNOWLEDGE_BASE_UNAVAILABLE

client = TestClient(app)


def bad_request(message: str) -> UnexpectedResponse:
    return UnexpectedResponse(400, "Bad Request", message.encode(), httpx.Headers())


class StrictQdrant:
    """Only the calls vector_service may make; any other (such as a delete) is an AttributeError."""

    def __init__(self, exists=False, points=(), indexes=()):
        self.exists = exists
        self.points = list(points)
        self.indexes = dict.fromkeys(indexes, PayloadSchemaType.KEYWORD)
        self.created, self.index_calls = [], []
        self.index_error = None

    def collection_exists(self, name):
        assert name == COLLECTION_NAME
        return self.exists

    def create_collection(self, collection_name, vectors_config):
        if self.exists:
            raise bad_request("Collection already exists")
        self.exists = True
        self.created.append((collection_name, vectors_config.size, vectors_config.distance))

    def get_collection(self, name):
        assert name == COLLECTION_NAME and self.exists
        return SimpleNamespace(payload_schema=dict(self.indexes))

    def create_payload_index(self, collection_name, field_name, field_schema, wait):
        assert collection_name == COLLECTION_NAME and self.exists
        self.index_calls.append((field_name, field_schema, wait))
        if self.index_error:
            raise self.index_error
        self.indexes[field_name] = field_schema

    def scroll(self, collection_name, scroll_filter, limit, with_payload, with_vectors):
        condition = scroll_filter.must[0]
        if condition.key not in self.indexes:
            raise bad_request(f"Index required but not found for {condition.key}")
        return [p for p in self.points if p.payload[condition.key] == condition.match.value][:limit], None

    def upsert(self, collection_name, points, wait):
        assert self.exists and wait is True
        self.points.extend(points)


FILE_HASH_INDEX = ("file_hash", PayloadSchemaType.KEYWORD, True)


@pytest.fixture
def use(monkeypatch):
    monkeypatch.setattr(
        documents_api, "generate_document_embeddings", lambda texts: [[0.5] * 384 for _ in texts]
    )

    def install(qdrant):
        monkeypatch.setattr(vector_service, "client", qdrant)
        return qdrant

    return install


def pdf(text: str) -> bytes:
    with pymupdf.open() as document:
        document.new_page().insert_text((72, 72), text)
        # no_new_id: the same text always gives the same bytes.
        return document.tobytes(no_new_id=True)


def upload(content: bytes, name="guide.pdf"):
    return client.post("/api/documents/upload", files={"file": (name, content, "application/pdf")})


FLOOD, LANDSLIDE = pdf("Flood guidance."), pdf("Landslide guidance.")


def test_the_stand_in_refuses_an_unindexed_filter_like_qdrant_cloud(use, monkeypatch):
    """Without the index the duplicate check fails, which is the defect being fixed."""
    use(StrictQdrant(exists=True))
    monkeypatch.setattr(vector_service, "ensure_file_hash_index", lambda: None)

    with pytest.raises(UnexpectedResponse):
        vector_service.document_hash_exists("abc")


def test_first_upload_creates_the_collection_and_its_index(use):
    qdrant = use(StrictQdrant())

    assert upload(FLOOD).status_code == 200

    assert qdrant.created == [(COLLECTION_NAME, 384, Distance.COSINE)]
    assert qdrant.index_calls == [FILE_HASH_INDEX]
    assert len(qdrant.points) == 1


def test_second_different_pdf_is_stored_and_re_uploads_are_duplicates(use):
    qdrant = use(StrictQdrant())
    assert upload(FLOOD).status_code == 200

    assert upload(LANDSLIDE).status_code == 200
    assert len({point.payload["file_hash"] for point in qdrant.points}) == 2
    stored = list(qdrant.points)

    for content in (FLOOD, LANDSLIDE):
        response = upload(content, name="renamed.pdf")
        assert response.status_code == 409
        assert "duplicate" in response.json()["detail"].lower()
    assert qdrant.points == stored
    assert len(qdrant.created) == 1 and qdrant.index_calls == [FILE_HASH_INDEX]


def test_existing_collection_without_the_index_is_repaired_and_kept(use):
    # As left by the version without the index: its documents are still found.
    before = use(StrictQdrant())
    assert upload(FLOOD).status_code == 200
    old = list(before.points)
    qdrant = use(StrictQdrant(exists=True, points=old))

    assert upload(FLOOD).status_code == 409
    assert qdrant.index_calls == [FILE_HASH_INDEX]
    assert upload(LANDSLIDE).status_code == 200

    assert qdrant.created == []
    assert qdrant.points[: len(old)] == old and len(qdrant.points) == len(old) + 1


def test_repeated_initialisation_changes_nothing(use):
    qdrant = use(StrictQdrant())

    for _ in range(3):
        vector_service.create_collection_if_not_exists()
        vector_service.ensure_file_hash_index()

    assert len(qdrant.created) == 1 and qdrant.index_calls == [FILE_HASH_INDEX]


def test_an_existing_index_is_not_created_again(use):
    qdrant = use(StrictQdrant(exists=True, indexes=["file_hash"]))

    vector_service.create_collection_if_not_exists()

    assert qdrant.created == [] and qdrant.index_calls == []


def test_no_index_information_counts_as_no_index(use, monkeypatch):
    qdrant = use(StrictQdrant(exists=True))
    monkeypatch.setattr(qdrant, "get_collection", lambda name: SimpleNamespace(payload_schema=None))

    vector_service.ensure_file_hash_index()

    assert qdrant.index_calls == [FILE_HASH_INDEX]


@pytest.mark.parametrize("exists", [False, True])
@pytest.mark.parametrize("error", [
    bad_request("secret-host: index limit reached"),
    ResponseHandlingException(httpx.ConnectError("secret-host refused")),
])
def test_index_creation_error_stores_nothing_and_the_next_upload_recovers(use, caplog, exists, error):
    qdrant = use(StrictQdrant(exists=exists))
    qdrant.index_error = error

    response = upload(FLOOD)

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    assert "secret-host" not in response.text + caplog.text
    assert qdrant.points == []

    qdrant.index_error = None
    assert upload(FLOOD).status_code == 200
    assert upload(FLOOD).status_code == 409


@pytest.mark.parametrize("exists", [False, True])
def test_index_lookup_error_returns_503_and_stores_nothing(use, monkeypatch, caplog, exists):
    """Qdrant fails while the app checks whether the index exists.

    With an existing collection this is before the duplicate check; with a new
    one it is after creating the collection, before storing.
    """
    qdrant = use(StrictQdrant(exists=exists))
    lookup = MagicMock(side_effect=ResponseHandlingException(httpx.ConnectError("secret-host refused")))
    scroll = MagicMock(wraps=qdrant.scroll)
    embed = MagicMock(wraps=documents_api.generate_document_embeddings)
    monkeypatch.setattr(documents_api, "generate_document_embeddings", embed)

    with monkeypatch.context() as failing:
        failing.setattr(qdrant, "get_collection", lookup)
        failing.setattr(qdrant, "scroll", scroll)
        response = upload(FLOOD)

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    assert "secret-host" not in response.text + caplog.text
    lookup.assert_called_once_with(COLLECTION_NAME)
    scroll.assert_not_called()  # no duplicate check without a confirmed index
    assert qdrant.index_calls == [] and qdrant.points == []
    if exists:
        embed.assert_not_called()

    # Once Qdrant answers again, uploads and the duplicate check work.
    assert upload(FLOOD).status_code == 200
    assert upload(FLOOD).status_code == 409


def test_search_never_creates_an_index(use, monkeypatch):
    qdrant = use(StrictQdrant(exists=True))
    monkeypatch.setattr(
        qdrant, "query_points", lambda **kwargs: SimpleNamespace(points=[]), raising=False
    )

    vector_service.search_similar_chunks([0.5] * 384)

    assert qdrant.index_calls == []
