import logging
import threading
from functools import lru_cache
from pathlib import Path


logger = logging.getLogger(__name__)

MODEL_NAME = "intfloat/multilingual-e5-small"
# The exact version of the model prepared for production: the one every local
# test and retrieval evaluation has used.
MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"

# Where scripts/prepare_production.py puts the model during the production
# build. It is inside the project folder because that is what the host deploys;
# the Hugging Face cache in the home directory may not be. The revision is part
# of the path, so a model left over from an older build is never used. Ignored
# by Git, and normally absent on a development computer.
PREPARED_MODEL_DIR = Path(__file__).resolve().parents[2] / ".model" / MODEL_REVISION

_model_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load_embedding_model():
    # Imported here rather than at module level: sentence-transformers pulls in
    # PyTorch (about 5 s), which only the first embedding request needs.
    from sentence_transformers import SentenceTransformer

    if PREPARED_MODEL_DIR.is_dir():
        # Local files only: never contacts Hugging Face.
        return SentenceTransformer(str(PREPARED_MODEL_DIR), local_files_only=True)

    # Development: the Hugging Face cache, or a download on first use.
    from app.core.config import is_public_deployment

    if is_public_deployment():
        logger.warning(
            "The embedding model was not prepared during the build; "
            "loading it from the Hugging Face cache or downloading it now."
        )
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