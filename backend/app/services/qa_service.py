"""Answer a question from the knowledge base (RAG orchestration).

Flow: [translate_query_to_english] -> retrieve_chunks -> prepare_rag_request
-> generate_text -> find_unsafe_content -> validate_citations -> result.

Languages: when the caller passes ``language`` ("en", "si" or "ta") and the
question contains Sinhala or Tamil script, an English translation of the
question is used for retrieval only (the knowledge base is English); the
original question is always the one sent to Gemini for the answer, with a rule
to answer in ``language``. If translation fails, retrieval uses the original
question. Without ``language`` the flow is exactly as before (no translation,
unchanged system instruction).

Gemini is called only when preparation is "ready"; every other outcome returns
a fixed message, never a generated or invented answer. Errors from the
retrieval and Gemini services (RetrievalError, GeminiConfigurationError,
GeminiServiceError) propagate unchanged so the API layer can map them.

An answer that fails the safety checks (answer_safety: foreign emergency
numbers, contact details the evidence does not contain, ...) is withheld and
reported as "insufficient_evidence".

Never log questions, document text, prompts or keys: only statuses and counts.
"""

import logging
from dataclasses import dataclass
from typing import Literal

from app.services.answer_safety import EvidenceText, find_unsafe_content
from app.services.citation_service import CitationStatus, validate_citations
from app.services.gemini_service import generate_text
from app.services.query_translation import detect_source_script, translate_query_to_english
from app.services.rag_service import (
    DEFAULT_CONTEXT_MAX_CHARS,
    AnswerLanguage,
    is_not_found_answer,
    prepare_rag_request,
)
from app.services.retrieval_service import RetrievedChunk, retrieve_chunks
from app.services.source_origin import SourceOrigin, source_origin


logger = logging.getLogger(__name__)

# Low temperature: focused, consistent answers grounded in the evidence.
RAG_TEMPERATURE = 0.2

QAStatus = Literal[
    "answered",
    "no_documents",           # knowledge base collection does not exist yet
    "no_relevant_evidence",   # retrieval found nothing usable
    "evidence_too_large",     # chunks found, but none fit the context budget
    "insufficient_evidence",  # Gemini replied NOT_FOUND, or its answer failed a safety check
]

QA_MESSAGES: dict[str, str] = {
    "no_documents": (
        "No documents are available in the knowledge base yet."
    ),
    "no_relevant_evidence": (
        "No relevant information was found in the available documents."
    ),
    "evidence_too_large": (
        "Relevant information was found but could not be prepared for answering. "
        "Please try a more specific question."
    ),
    "insufficient_evidence": (
        "The available documents do not contain enough information to "
        "answer this question reliably."
    ),
}


@dataclass(frozen=True)
class QASource:
    source_id: int
    filename: str
    page_number: int | None
    document_id: str
    origin: SourceOrigin | None = None  # None = not recorded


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
    # Language of ``answer``: "en" for the fixed messages above; for a generated
    # answer, the language the caller asked for, or None if it asked for none
    # (Gemini then follows the question's language, as before).
    answer_language: AnswerLanguage | None = "en"
    # True if retrieval searched with an English translation of the question.
    query_translated: bool = False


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
            origin=source_origin(chunk.filename),
        )
        for chunk in chunks
        if chunk.source_id in included
    )


def _not_answered(status: QAStatus, model: str | None = None, query_translated: bool = False) -> QAResult:
    logger.info("RAG question not answered: status=%s", status)
    return QAResult(answer=QA_MESSAGES[status], status=status, model=model,
                    answer_language="en", query_translated=query_translated)


def answer_question(
    question: str,
    top_k: int = 5,
    min_score: float | None = None,
    max_context_chars: int = DEFAULT_CONTEXT_MAX_CHARS,
    language: AnswerLanguage | None = None,
) -> QAResult:
    """Retrieve evidence, ask Gemini when there is evidence, and return the result.

    ``language`` is the answer language the user chose, or None (see module docstring).

    Blocking (embedding model, Qdrant, Gemini): from async code, run it with
    ``fastapi.concurrency.run_in_threadpool``.
    """
    retrieval_question = question
    query_translated = False
    if language is not None:
        source_script = detect_source_script(question)
        if source_script is not None:  # English-only text never costs a translation call
            translation = translate_query_to_english(question.strip(), source_script)
            if translation.text is not None:
                retrieval_question = translation.text
                query_translated = True

    retrieval = retrieve_chunks(retrieval_question, top_k=top_k, min_score=min_score)
    if retrieval.status == "collection_missing":
        return _not_answered("no_documents", query_translated=query_translated)

    # The answer is always generated from the user's own question.
    answer_question_text = question.strip() if query_translated else retrieval.question
    preparation_options = {"max_chars": max_context_chars}
    if language is not None:
        preparation_options["answer_language"] = language
    preparation = prepare_rag_request(answer_question_text, retrieval.chunks, **preparation_options)
    if preparation.status == "no_sources":
        return _not_answered("no_relevant_evidence", query_translated=query_translated)
    if preparation.status == "no_sources_fit":
        return _not_answered("evidence_too_large", query_translated=query_translated)

    result = generate_text(
        preparation.prompt,
        system_instruction=preparation.system_instruction,
        temperature=RAG_TEMPERATURE,
    )

    if is_not_found_answer(result.text):
        return _not_answered("insufficient_evidence", model=result.model, query_translated=query_translated)

    included_ids = set(preparation.included_source_ids)
    unsafe = find_unsafe_content(
        result.text,
        [
            EvidenceText(chunk.text, international=source_origin(chunk.filename) == "international")
            for chunk in retrieval.chunks
            if chunk.source_id in included_ids
        ],
    )
    if unsafe:
        # Reason names only, never the answer.
        logger.warning("Generated answer withheld by safety checks: %s", ", ".join(unsafe))
        return _not_answered("insufficient_evidence", model=result.model, query_translated=query_translated)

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
        answer_language=language,
        query_translated=query_translated,
    )
