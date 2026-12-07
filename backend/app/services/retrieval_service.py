"""Retrieve the knowledge-base chunks most relevant to a user's question.

This is the "retrieve" step of RAG. It reuses the existing services:

- ``generate_query_embedding`` (multilingual E5, ``query:`` prefix, normalized)
- ``search_similar_chunks`` (shared Qdrant client, ``safelanka_knowledge``)

and returns numbered chunks (``source_id`` 1, 2, 3, ...) with their original
metadata and Qdrant scores, ready for the RAG service to cite as [1], [2], ...
"""

import logging
from dataclasses import dataclass, field
from typing import Literal

from app.services.embedding_service import generate_query_embedding
from app.services.vector_service import search_similar_chunks


logger = logging.getLogger(__name__)

RetrievalStatus = Literal["collection_missing", "no_results", "ok"]

# Safe for API clients; shared by every endpoint that needs embeddings or Qdrant.
KNOWLEDGE_BASE_UNAVAILABLE = "The knowledge base is temporarily unavailable."


class RetrievalError(Exception):
    """Embedding or Qdrant search failed. Messages are safe to show to API clients.

    ``stage`` is ``"embedding"`` or ``"vector_search"``.
    """

    def __init__(self, message: str, stage: str):
        super().__init__(message)
        self.stage = stage


@dataclass(frozen=True)
class RetrievedChunk:
    source_id: int  # 1-based position in the results, used for [n] citations
    text: str
    filename: str
    page_number: int | None
    document_id: str
    chunk_id: str
    score: float  # original Qdrant cosine similarity, never modified


@dataclass(frozen=True)
class RetrievalResult:
    question: str
    top_k: int
    min_score: float | None  # None = no score filtering
    collection_exists: bool
    chunks: list[RetrievedChunk] = field(default_factory=list)
    # Chunks Qdrant returned before min_score filtering (for threshold calibration).
    candidates_found: int = 0

    @property
    def status(self) -> RetrievalStatus:
        if not self.collection_exists:
            return "collection_missing"
        if not self.chunks:
            return "no_results"
        return "ok"


def retrieve_chunks(
    question: str,
    top_k: int = 5,
    min_score: float | None = None,
) -> RetrievalResult:
    """Embed ``question``, search Qdrant and return up to ``top_k`` numbered chunks.

    ``min_score`` is optional and off by default: when given, chunks scoring
    below it are dropped (source IDs are assigned after filtering). It has not
    been calibrated yet, so callers should leave it as None for now.

    Raises ``ValueError`` for invalid arguments and ``RetrievalError`` when the
    embedding model or Qdrant fails. This is a blocking call: from async code,
    run it with ``fastapi.concurrency.run_in_threadpool``.
    """
    cleaned_question = (question or "").strip()
    if not cleaned_question:
        raise ValueError("Question must not be empty.")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise ValueError("top_k must be a positive integer.")
    if min_score is not None and not -1.0 <= min_score <= 1.0:
        raise ValueError("min_score must be between -1.0 and 1.0.")

    try:
        query_embedding = generate_query_embedding(cleaned_question)
    except Exception as error:
        # Log the type only: the message could contain the user's question.
        logger.error("Query embedding failed: %s", type(error).__name__)
        raise RetrievalError(KNOWLEDGE_BASE_UNAVAILABLE, stage="embedding") from error

    try:
        search_outcome = search_similar_chunks(query_embedding, top_k)
    except Exception as error:
        logger.error("Qdrant search failed: %s", type(error).__name__)
        raise RetrievalError(KNOWLEDGE_BASE_UNAVAILABLE, stage="vector_search") from error

    if not search_outcome["collection_exists"]:
        return RetrievalResult(
            question=cleaned_question,
            top_k=top_k,
            min_score=min_score,
            collection_exists=False,
        )

    candidates = search_outcome["results"]
    if min_score is not None:
        kept = [result for result in candidates if result["score"] >= min_score]
    else:
        kept = candidates

    chunks = [
        RetrievedChunk(
            source_id=source_id,
            text=result["text"],
            filename=result["filename"],
            page_number=result["page_number"],
            document_id=result["document_id"],
            chunk_id=result["chunk_id"],
            score=result["score"],
        )
        for source_id, result in enumerate(kept, start=1)
    ]

    return RetrievalResult(
        question=cleaned_question,
        top_k=top_k,
        min_score=min_score,
        collection_exists=True,
        chunks=chunks,
        candidates_found=len(candidates),
    )
