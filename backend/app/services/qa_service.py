"""Answer a question from the knowledge base (RAG orchestration).

Flow: retrieve_chunks -> prepare_rag_request -> generate_text ->
validate_citations -> result.

Gemini is called only when preparation is "ready"; every other outcome returns
a fixed message, never a generated or invented answer. Errors from the
retrieval and Gemini services (RetrievalError, GeminiConfigurationError,
GeminiServiceError) propagate unchanged so the API layer can map them.

Never log questions, document text, prompts or keys: only statuses and counts.
"""

import logging
from dataclasses import dataclass
from typing import Literal

from app.services.citation_service import CitationStatus, validate_citations
from app.services.gemini_service import generate_text
from app.services.rag_service import (
    DEFAULT_CONTEXT_MAX_CHARS,
    is_not_found_answer,
    prepare_rag_request,
)
from app.services.retrieval_service import RetrievedChunk, retrieve_chunks


logger = logging.getLogger(__name__)

# Low temperature: focused, consistent answers grounded in the evidence.
RAG_TEMPERATURE = 0.2

QAStatus = Literal[
    "answered",
    "no_documents",           # knowledge base collection does not exist yet
    "no_relevant_evidence",   # retrieval found nothing usable
    "evidence_too_large",     # chunks found, but none fit the context budget
    "insufficient_evidence",  # Gemini replied NOT_FOUND
]

QA_MESSAGES: dict[str, str] = {
    "no_documents": (
        "The knowledge base is empty. Upload official documents before asking questions."
    ),
    "no_relevant_evidence": (
        "No relevant information was found in the uploaded official documents."
    ),
    "evidence_too_large": (
        "Relevant information was found but could not be prepared for answering. "
        "Please try a more specific question."
    ),
    "insufficient_evidence": (
        "The uploaded official documents do not contain enough information to "
        "answer this question."
    ),
}


@dataclass(frozen=True)
class QASource:
    source_id: int
    filename: str
    page_number: int | None
    document_id: str


@dataclass(frozen=True)
class QAResult:
    answer: str
    status: QAStatus
    sources: tuple[QASource, ...] = ()
    source_ids: tuple[int, ...] = ()
    model: str | None = None  # set whenever Gemini was called
    # Citation check of an "answered" result; None/empty for every other status.
    citation_status: CitationStatus | None = None
    cited_source_ids: tuple[int, ...] = ()
    invalid_citations: tuple[str, ...] = ()


def _sources_sent_to_gemini(
    chunks: list[RetrievedChunk], included_source_ids: list[int]
) -> tuple[QASource, ...]:
    included = set(included_source_ids)
    return tuple(
        QASource(
            source_id=chunk.source_id,
            filename=chunk.filename,
            page_number=chunk.page_number,
            document_id=chunk.document_id,
        )
        for chunk in chunks
        if chunk.source_id in included
    )


def _not_answered(status: QAStatus, model: str | None = None) -> QAResult:
    logger.info("RAG question not answered: status=%s", status)
    return QAResult(answer=QA_MESSAGES[status], status=status, model=model)


def answer_question(
    question: str,
    top_k: int = 5,
    min_score: float | None = None,
    max_context_chars: int = DEFAULT_CONTEXT_MAX_CHARS,
) -> QAResult:
    """Retrieve evidence, ask Gemini when there is evidence, and return the result.

    Blocking (embedding model, Qdrant, Gemini): from async code, run it with
    ``fastapi.concurrency.run_in_threadpool``.
    """
    retrieval = retrieve_chunks(question, top_k=top_k, min_score=min_score)
    if retrieval.status == "collection_missing":
        return _not_answered("no_documents")

    preparation = prepare_rag_request(
        retrieval.question, retrieval.chunks, max_chars=max_context_chars
    )
    if preparation.status == "no_sources":
        return _not_answered("no_relevant_evidence")
    if preparation.status == "no_sources_fit":
        return _not_answered("evidence_too_large")

    result = generate_text(
        preparation.prompt,
        system_instruction=preparation.system_instruction,
        temperature=RAG_TEMPERATURE,
    )

    if is_not_found_answer(result.text):
        return _not_answered("insufficient_evidence", model=result.model)

    sources = _sources_sent_to_gemini(retrieval.chunks, preparation.included_source_ids)
    # Check against the exact IDs sent to Gemini (may have gaps), never 1..N.
    citations = validate_citations(result.text, preparation.included_source_ids)
    logger.info(
        "RAG question answered: sources=%d citation_status=%s cited=%d invalid=%d",
        len(sources),
        citations.status,
        len(citations.cited_source_ids),
        len(citations.invalid_citations),
    )
    return QAResult(
        answer=result.text,
        status="answered",
        sources=sources,
        source_ids=tuple(source.source_id for source in sources),
        model=result.model,
        citation_status=citations.status,
        cited_source_ids=citations.cited_source_ids,
        invalid_citations=citations.invalid_citations,
    )
