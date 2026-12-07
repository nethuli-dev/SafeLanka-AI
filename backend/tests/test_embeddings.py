"""Embedding service tests.

Unit tests (default run) replace SentenceTransformer with a deterministic fake.

Real-model tests are marked ``embedding_model`` and excluded by default. They
use the locally cached Hugging Face model and never download it; the network
guard in conftest.py stays active. Run them with:

    HF_HUB_OFFLINE=1 venv312/bin/python -m pytest -v -m embedding_model

They are skipped if the model is not in the local cache.
"""

import math

import numpy as np
import pytest

from app.database.qdrant_client import VECTOR_SIZE
from app.services import embedding_service
from app.services.embedding_service import generate_document_embeddings, generate_query_embedding


# Captured at import, before conftest.py's autouse fixture replaces them.
REAL_GET_EMBEDDING_MODEL = embedding_service.get_embedding_model

SINHALA_QUESTION = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
TAMIL_QUESTION = "வெள்ளத்தின் போது என்ன செய்ய வேண்டும்?"


# --- Unit tests with a fake SentenceTransformer -------------------------------

class FakeSentenceTransformer:
    """Records how it is built and called; returns fixed, distinct vectors."""

    instances = []

    def __init__(self, model_name):
        self.model_name = model_name
        self.encode_calls = []
        FakeSentenceTransformer.instances.append(self)

    def encode(self, texts, normalize_embeddings=False):
        self.encode_calls.append((list(texts), normalize_embeddings))
        return np.array([[float(i + 1)] * VECTOR_SIZE for i in range(len(texts))], dtype=np.float32)


@pytest.fixture
def fake_model(monkeypatch):
    """The real (cached) get_embedding_model, building the fake instead of the model."""
    FakeSentenceTransformer.instances = []
    monkeypatch.setattr(embedding_service, "SentenceTransformer", FakeSentenceTransformer)
    monkeypatch.setattr(embedding_service, "get_embedding_model", REAL_GET_EMBEDDING_MODEL)
    REAL_GET_EMBEDDING_MODEL.cache_clear()
    yield FakeSentenceTransformer
    # Never leave the fake in the cache for later tests (e.g. real-model tests).
    REAL_GET_EMBEDDING_MODEL.cache_clear()


def only_model(fake):
    assert len(fake.instances) == 1
    return fake.instances[0]


def test_document_embeddings_use_passage_prefix_and_normalization(fake_model):
    generate_document_embeddings(["Move to higher ground.", "Boil water."])

    assert only_model(fake_model).encode_calls == [
        (["passage: Move to higher ground.", "passage: Boil water."], True)
    ]


def test_query_embedding_uses_query_prefix_and_normalization(fake_model):
    generate_query_embedding("How can I prepare for floods?")

    assert only_model(fake_model).encode_calls == [(["query: How can I prepare for floods?"], True)]


def test_document_embeddings_are_plain_lists_one_per_text(fake_model):
    embeddings = generate_document_embeddings(["first", "second"])

    assert isinstance(embeddings, list) and len(embeddings) == 2
    for index, vector in enumerate(embeddings, start=1):
        assert isinstance(vector, list) and len(vector) == VECTOR_SIZE
        assert all(type(value) is float for value in vector)  # not numpy types
        assert vector[0] == float(index)  # order preserved


def test_query_embedding_is_one_flat_list(fake_model):
    embedding = generate_query_embedding("flood")

    assert isinstance(embedding, list) and len(embedding) == VECTOR_SIZE
    assert all(type(value) is float for value in embedding)


def test_document_embeddings_for_no_texts(fake_model):
    assert generate_document_embeddings([]) == []
    assert only_model(fake_model).encode_calls == [([], True)]


def test_sinhala_and_tamil_text_is_passed_unchanged(fake_model):
    generate_document_embeddings([SINHALA_QUESTION])
    generate_query_embedding(TAMIL_QUESTION)

    assert only_model(fake_model).encode_calls == [
        ([f"passage: {SINHALA_QUESTION}"], True),
        ([f"query: {TAMIL_QUESTION}"], True),
    ]


def test_model_is_loaded_once_by_name_and_reused(fake_model):
    generate_document_embeddings(["a"])
    generate_query_embedding("b")
    generate_query_embedding("c")

    model = only_model(fake_model)
    assert model.model_name == "intfloat/multilingual-e5-small" == embedding_service.MODEL_NAME
    assert len(model.encode_calls) == 3


def test_clearing_the_cache_loads_a_new_model(fake_model):
    first = REAL_GET_EMBEDDING_MODEL()
    assert REAL_GET_EMBEDDING_MODEL() is first

    REAL_GET_EMBEDDING_MODEL.cache_clear()

    assert REAL_GET_EMBEDDING_MODEL() is not first
    assert len(fake_model.instances) == 2


def test_real_model_is_blocked_by_default():
    # conftest.py blocks the model loader and the SentenceTransformer class.
    from tests.isolation import RealServiceAccessError

    with pytest.raises(RealServiceAccessError, match="must not load the real embedding model"):
        generate_query_embedding("flood")
    with pytest.raises(RealServiceAccessError, match="must not load the real embedding model"):
        embedding_service.SentenceTransformer(embedding_service.MODEL_NAME)


# --- Optional real-model integration tests ------------------------------------

def _model_is_cached():
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        snapshot_download(embedding_service.MODEL_NAME, local_files_only=True)
    except LocalEntryNotFoundError:
        return False
    return True


@pytest.fixture(scope="module")
def real_model():
    if not _model_is_cached():
        pytest.skip(f"{embedding_service.MODEL_NAME} is not in the local Hugging Face cache")
    return REAL_GET_EMBEDDING_MODEL()


def norm(vector):
    return math.sqrt(sum(value * value for value in vector))


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))  # vectors are normalized


@pytest.mark.embedding_model
def test_real_document_embeddings_match_qdrant_vector_size(real_model):
    embeddings = generate_document_embeddings(["Flood preparedness information.", "Keep an emergency kit."])

    assert len(embeddings) == 2
    for vector in embeddings:
        assert len(vector) == VECTOR_SIZE
        assert norm(vector) == pytest.approx(1.0, abs=1e-3)


@pytest.mark.embedding_model
@pytest.mark.parametrize(
    "query",
    ["How can I prepare for floods?", SINHALA_QUESTION, TAMIL_QUESTION],
    ids=["english", "sinhala", "tamil"],
)
def test_real_query_embeddings_are_normalized(real_model, query):
    vector = generate_query_embedding(query)

    assert len(vector) == VECTOR_SIZE
    assert norm(vector) == pytest.approx(1.0, abs=1e-3)


@pytest.mark.embedding_model
def test_real_multilingual_queries_give_distinct_vectors(real_model):
    vectors = [generate_query_embedding(q) for q in ("Flood safety", SINHALA_QUESTION, TAMIL_QUESTION)]

    for i in range(len(vectors)):
        for j in range(i + 1, len(vectors)):
            assert vectors[i] != vectors[j]


@pytest.mark.embedding_model
def test_real_query_is_closer_to_relevant_passage(real_model):
    query = generate_query_embedding("What should I do during a flood?")
    relevant, unrelated = generate_document_embeddings([
        "During a flood, move to higher ground and avoid walking through flood water.",
        "Mix the flour and sugar, then bake the cake for forty minutes.",
    ])

    assert cosine(query, relevant) > cosine(query, unrelated)


@pytest.mark.embedding_model
def test_real_model_loads_without_network(real_model):
    # The conftest.py network guard is active here too: loading succeeded offline.
    from tests.isolation import network_guard_installed

    assert network_guard_installed()
    assert REAL_GET_EMBEDDING_MODEL() is real_model  # cached, not reloaded
