import threading
from functools import lru_cache


MODEL_NAME = "intfloat/multilingual-e5-small"

_model_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load_embedding_model():
    # Imported here rather than at module level: sentence-transformers pulls in
    # PyTorch (about 5 s), which only the first embedding request needs.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME)


def get_embedding_model():
    """
    Load the embedding model once and reuse it.

    lru_cache alone does not stop two threads that miss the cache at the same
    time from each loading a model, so the cached call is made under a lock.
    A failed load raises and is not cached, so the next call tries again.
    """
    with _model_lock:
        return _load_embedding_model()


get_embedding_model.cache_clear = _load_embedding_model.cache_clear


def generate_document_embeddings(texts: list[str]) -> list[list[float]]:
    """
    Convert document chunks into vectors.
    """

    model = get_embedding_model()

    passages = [
        f"passage: {text}"
        for text in texts
    ]

    embeddings = model.encode(
        passages,
        normalize_embeddings=True
    )

    return embeddings.tolist()


def generate_query_embedding(query: str) -> list[float]:
    """
    Convert a user's question into a vector.
    """

    model = get_embedding_model()

    embedding = model.encode(
        [f"query: {query}"],
        normalize_embeddings=True
    )

    return embedding[0].tolist()