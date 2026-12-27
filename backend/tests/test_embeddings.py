"""Embedding service tests.

Unit tests (default run) replace SentenceTransformer with a deterministic fake.
embedding_service imports it inside its loader (lazy loading), so the fake is
installed as the sentence_transformers module in sys.modules.

Real-model tests are marked ``embedding_model`` and excluded by default. They
use the locally cached Hugging Face model and never download it; the network
guard in conftest.py stays active. Run them with:

    HF_HUB_OFFLINE=1 venv312/bin/python -m pytest -v -m embedding_model

They are skipped if the model is not in the local cache.
"""

import json
import math
import os
import subprocess
import sys
import threading
import types
from pathlib import Path

import numpy as np
import pytest

from app.database.qdrant_client import VECTOR_SIZE
from app.services import embedding_service
from app.services.chunking_service import create_chunks
from app.services.embedding_service import generate_document_embeddings, generate_query_embedding
from tests import isolation
from tests.isolation import RealServiceAccessError
from tests.test_chunking import INVENTED_PAGE


# Captured at import, before conftest.py's autouse fixture replaces them.
REAL_GET_EMBEDDING_MODEL = embedding_service.get_embedding_model

SINHALA_QUESTION = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
TAMIL_QUESTION = "வெள்ளத்தின் போது என்ன செய்ய வேண்டும்?"


# --- Unit tests with a fake SentenceTransformer -------------------------------

class FakeSentenceTransformer:
    """Records how it is built and called; returns fixed, distinct vectors."""

    instances = []

    def __init__(self, model_name, *, local_files_only=False):
        self.model_name = model_name
        self.local_files_only = local_files_only
        self.encode_calls = []
        FakeSentenceTransformer.instances.append(self)

    def encode(self, texts, normalize_embeddings=False):
        self.encode_calls.append((list(texts), normalize_embeddings))
        return np.array([[float(i + 1)] * VECTOR_SIZE for i in range(len(texts))], dtype=np.float32)


def install_sentence_transformer(monkeypatch, model_class):
    """Make `from sentence_transformers import SentenceTransformer` return model_class."""
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = model_class
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)


@pytest.fixture
def real_loader(monkeypatch, tmp_path):
    """Use the real (locked, cached) get_embedding_model with an empty cache.

    No prepared production model, even if this computer has one (test_production_build.py
    covers that case). The model's files are "found" in an empty folder, so the
    result does not depend on what this computer has downloaded.
    """
    monkeypatch.setattr(embedding_service, "PREPARED_MODEL_DIR", tmp_path / "not-prepared")
    monkeypatch.setattr(embedding_service, "_cached_model_dir", lambda: tmp_path / "cached-model")
    monkeypatch.setattr(embedding_service, "get_embedding_model", REAL_GET_EMBEDDING_MODEL)
    REAL_GET_EMBEDDING_MODEL.cache_clear()
    yield REAL_GET_EMBEDDING_MODEL
    # Never leave a fake in the cache for later tests (e.g. real-model tests).
    REAL_GET_EMBEDDING_MODEL.cache_clear()


@pytest.fixture
def fake_model(monkeypatch, real_loader):
    """The real get_embedding_model, building the fake instead of the model."""
    FakeSentenceTransformer.instances = []
    install_sentence_transformer(monkeypatch, FakeSentenceTransformer)
    return FakeSentenceTransformer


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


def test_model_is_loaded_once_from_its_folder_and_reused(fake_model, tmp_path):
    generate_document_embeddings(["a"])
    generate_query_embedding("b")
    generate_query_embedding("c")

    model = only_model(fake_model)
    assert embedding_service.MODEL_NAME == "intfloat/multilingual-e5-small"
    # The folder, never the name: a name makes the library contact Hugging Face.
    assert model.model_name == str(tmp_path / "cached-model")
    assert model.local_files_only is True
    assert len(model.encode_calls) == 3


def test_clearing_the_cache_loads_a_new_model(fake_model):
    first = REAL_GET_EMBEDDING_MODEL()
    assert REAL_GET_EMBEDDING_MODEL() is first

    REAL_GET_EMBEDDING_MODEL.cache_clear()

    assert REAL_GET_EMBEDDING_MODEL() is not first
    assert len(fake_model.instances) == 2


def test_real_model_is_blocked_by_default():
    # conftest.py replaces the model loader and the sentence_transformers module.
    import sentence_transformers

    with pytest.raises(RealServiceAccessError, match="must not load the real embedding model"):
        generate_query_embedding("flood")
    with pytest.raises(RealServiceAccessError, match="must not load the real embedding model"):
        sentence_transformers.SentenceTransformer(embedding_service.MODEL_NAME)


def test_real_loader_is_blocked_by_default(real_loader):
    # Even the real loader only reaches conftest.py's stand-in module.
    with pytest.raises(RealServiceAccessError, match="must not load the real embedding model"):
        real_loader()


# --- Lazy loading ---------------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Runs in a fresh interpreter with the same protections as conftest.py (test
# environment, network guard, no Qdrant version check), then reports which
# heavy modules importing the application loaded.
_IMPORT_PROBE = """
import json, sys
from tests import isolation
isolation.apply_test_environment()
isolation.install_network_guard()
from qdrant_client.qdrant_remote import QdrantRemote
QdrantRemote._check_compatibility = staticmethod(isolation.no_qdrant_compatibility_check)
import {module}
isolation.check_test_environment()
print(json.dumps({{name: name in sys.modules for name in ("sentence_transformers", "torch", "transformers")}}))
"""


def modules_loaded_by_importing(module):
    environment = dict(os.environ, **isolation.TEST_ENVIRONMENT, PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_PROBE.format(module=module)],
        cwd=BACKEND_DIR, env=environment, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("module", ["app.main", "app.services.embedding_service"])
def test_importing_the_app_does_not_load_sentence_transformers_or_torch(module):
    assert modules_loaded_by_importing(module) == {
        "sentence_transformers": False, "torch": False, "transformers": False,
    }


def test_sentence_transformer_is_imported_on_first_use(fake_model):
    # No module-level import: the name is looked up only when a model is needed.
    assert not hasattr(embedding_service, "SentenceTransformer")
    assert fake_model.instances == []

    generate_query_embedding("flood")

    assert len(fake_model.instances) == 1


def test_later_requests_reuse_the_same_model(fake_model, real_loader):
    first = real_loader()
    generate_document_embeddings(["a"])
    generate_query_embedding("b")

    assert real_loader() is first
    assert fake_model.instances == [first]


THREAD_TIMEOUT = 10  # seconds; generous, a passing run needs well under one


def call_with_timeout(function):
    """Call function in a daemon thread; fail instead of hanging if it never returns.

    A daemon thread cannot keep pytest alive, so a stuck call (e.g. a model lock
    left held) becomes a clear test failure.
    """
    outcome = {}

    def run():
        try:
            outcome["value"] = function()
        except BaseException as error:  # re-raised in the test thread below
            outcome["error"] = error

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(THREAD_TIMEOUT)
    assert not thread.is_alive(), f"call did not finish within {THREAD_TIMEOUT}s (model lock still held?)"
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


def test_concurrent_first_requests_build_one_model(monkeypatch, real_loader):
    started = threading.Event()
    instances = []

    class SlowSentenceTransformer:
        def __init__(self, model_name, **options):
            instances.append(self)
            started.set()
            # Stay "loading" long enough for the other thread to ask for the model.
            threading.Event().wait(0.3)

    install_sentence_transformer(monkeypatch, SlowSentenceTransformer)
    barrier = threading.Barrier(2)
    results = []
    errors = []

    def request_model():
        try:
            barrier.wait(timeout=THREAD_TIMEOUT)
            results.append(real_loader())
        except BaseException as error:  # reported by the assertions below
            errors.append(error)

    threads = [threading.Thread(target=request_model, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=THREAD_TIMEOUT)

    assert not any(thread.is_alive() for thread in threads), "a model request did not finish"
    assert errors == []
    assert started.is_set()
    assert len(instances) == 1
    assert len(results) == 2 and results[0] is results[1] is instances[0]


def test_failed_model_load_is_retried(monkeypatch, real_loader):
    attempts = []

    class FlakySentenceTransformer:
        def __init__(self, model_name, **options):
            attempts.append(model_name)
            if len(attempts) == 1:
                raise OSError("model files temporarily unavailable")

    install_sentence_transformer(monkeypatch, FlakySentenceTransformer)

    with pytest.raises(OSError, match="temporarily unavailable"):
        call_with_timeout(real_loader)
    assert not embedding_service._model_lock.locked()  # released after the failure

    model = call_with_timeout(real_loader)  # the failure was not cached

    assert isinstance(model, FlakySentenceTransformer)
    assert call_with_timeout(real_loader) is model
    assert len(attempts) == 2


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
@pytest.mark.parametrize("question", [
    "What are the warning signs of a landslide?", "What are the signs before a landslide?",
])
def test_real_search_finds_the_list_of_landslide_warning_signs(real_model, question):
    # Repeating the long sentence before the list once pushed it far down the results.
    chunks = [item["text"] for item in create_chunks([{"page_number": 4, "text": INVENTED_PAGE}])]
    vectors = generate_document_embeddings(chunks)
    query = generate_query_embedding(question)

    ranked = sorted(range(len(chunks)), key=lambda index: cosine(query, vectors[index]), reverse=True)
    top_two = [chunks[index] for index in ranked[:2]]
    assert any("leaning scarecrows" in item and "way to Tumbledown." in item for item in top_two)


@pytest.mark.embedding_model
def test_real_model_loads_without_network(real_model):
    # The conftest.py network guard is active here too: loading succeeded offline.
    from tests.isolation import network_guard_installed

    assert network_guard_installed()
    assert REAL_GET_EMBEDDING_MODEL() is real_model  # cached, not reloaded
