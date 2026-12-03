from functools import lru_cache

from sentence_transformers import SentenceTransformer


MODEL_NAME = "intfloat/multilingual-e5-small"


@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Load the embedding model once and reuse it.
    """
    return SentenceTransformer(MODEL_NAME)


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