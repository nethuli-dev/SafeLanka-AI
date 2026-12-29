import logging

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator

from app.api.errors import error_responses
from app.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
)
from app.services.citation_service import CitationStatus
from app.services.qa_service import QAResult, QAStatus, answer_question
from app.services.rag_service import AnswerLanguage
from app.services.retrieval_service import RetrievalError
from app.services.source_origin import SourceOrigin


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api",
    tags=["Ask"]
)


class AskRequest(BaseModel):
    question: str = Field(max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    # Optional and off by default; same range the retrieval service accepts.
    min_score: float | None = Field(default=None, ge=-1.0, le=1.0)
    # The language the answer must be written in. Omitted (or null): the
    # behaviour before this field existed, i.e. no query translation and the
    # answer follows the question's language. The web app always sends it.
    language: AnswerLanguage | None = Field(
        default=None,
        description=(
            "Answer language: en, si or ta. Sinhala or Tamil questions are translated to "
            "English for searching the (English) knowledge base; the answer is generated "
            "from the original question. Omit to keep the answer in the question's language."
        ),
    )

    @field_validator("question")
    @classmethod
    def question_must_not_be_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        return cleaned

    @field_validator("top_k", "min_score", mode="before")
    @classmethod
    def reject_booleans(cls, value):
        # Pydantic would otherwise turn true/false into 1/0.
        if isinstance(value, bool):
            raise ValueError("Must be a number, not a boolean.")
        return value


class AskSource(BaseModel):
    source_id: int
    filename: str
    page_number: int | None
    document_id: str
    cited: bool  # True only if the answer cites this source with a valid [n]
    # Who published the document: Sri Lankan or international. None = not recorded.
    # Never a claim that the document is approved, current or reviewed.
    origin: SourceOrigin | None


class AskResponse(BaseModel):
    answer: str
    status: QAStatus
    sources: list[AskSource]
    source_ids: list[int]
    model: str | None
    # None unless status is "answered". Invalid citations are listed, never verified.
    citation_status: CitationStatus | None
    cited_source_ids: list[int]
    invalid_citations: list[str]
    # Language of ``answer``: "en" for the fixed (non-answered) messages; for an
    # answered question, the requested language, or None if none was requested.
    answer_language: AnswerLanguage | None
    # True if the knowledge base was searched with an English translation of the
    # question (machine-generated, unreviewed, never shown); False otherwise,
    # including when translation failed and the original question was used.
    query_translated: bool


def _ask_response(result: QAResult) -> AskResponse:
    cited_ids = set(result.cited_source_ids)
    return AskResponse(
        answer=result.answer,
        status=result.status,
        sources=[
            AskSource(
                source_id=source.source_id,
                filename=source.filename,
                page_number=source.page_number,
                document_id=source.document_id,
                cited=source.source_id in cited_ids,
                origin=source.origin,
            )
            for source in result.sources
        ],
        source_ids=list(result.source_ids),
        model=result.model,
        citation_status=result.citation_status,
        cited_source_ids=list(result.cited_source_ids),
        invalid_citations=list(result.invalid_citations),
        answer_language=result.answer_language,
        query_translated=result.query_translated,
    )


@router.post(
    "/ask",
    response_model=AskResponse,
    responses=error_responses(429, 500, 502, 503, 504),
)
async def ask_question(request: AskRequest):
    try:
        # Embedding, Qdrant and Gemini calls are blocking; keep them off the event loop.
        result = await run_in_threadpool(
            answer_question,
            request.question,
            top_k=request.top_k,
            min_score=request.min_score,
            language=request.language,
        )
        # Inside the try: malformed stored metadata (e.g. no filename) fails here.
        return _ask_response(result)
    except RetrievalError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except GeminiConfigurationError as error:
        # Service-defined messages only (never raw SDK text); safe for clients.
        raise HTTPException(status_code=503, detail=str(error)) from error
    except GeminiServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error
    except Exception as error:
        # Type only: the message could contain the question or document text.
        logger.error("Unexpected error answering question: %s", type(error).__name__)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while answering the question."
        ) from error
