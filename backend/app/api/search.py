import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.api.errors import error_responses
from app.api.knowledge_base import call_knowledge_base
from app.services.embedding_service import generate_query_embedding
from app.services.source_origin import SourceOrigin, source_origin
from app.services.vector_service import search_similar_chunks


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api",
    tags=["Search"]
)

UNEXPECTED_SEARCH_ERROR = "An unexpected error occurred while searching the knowledge base."


class SearchRequest(BaseModel):
    # Same limits and checks as /api/ask.
    query: str = Field(max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def query_must_not_be_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")
        return cleaned

    @field_validator("top_k", mode="before")
    @classmethod
    def reject_booleans(cls, value):
        # Pydantic would otherwise turn true/false into 1/0.
        if isinstance(value, bool):
            raise ValueError("Must be a number, not a boolean.")
        return value


class SearchResultItem(BaseModel):
    text: str
    filename: str
    page_number: int | None
    document_id: str
    chunk_id: str
    score: float  # cosine similarity
    # Who published the document, as in /api/ask. None = not recorded. Never a claim of approval.
    origin: SourceOrigin | None


class SearchResponse(BaseModel):
    """Describes the response in the API docs; the endpoint does not validate against it."""

    query: str
    top_k: int
    total_results: int
    results: list[SearchResultItem]
    message: str


@router.post(
    "/search",
    responses={200: {"model": SearchResponse}, **error_responses(429, 500, 503)},
)
async def search_knowledge(request: SearchRequest):
    query_embedding = await call_knowledge_base(
        logger, "Semantic search", "embedding", generate_query_embedding, request.query
    )
    search_outcome = await call_knowledge_base(
        logger, "Semantic search", "vector_search", search_similar_chunks, query_embedding, request.top_k
    )

    try:
        return _search_response(request, search_outcome)
    except Exception as error:
        # Type only: the message could contain the query or document text.
        logger.error("Semantic search failed: %s", type(error).__name__)
        raise HTTPException(status_code=500, detail=UNEXPECTED_SEARCH_ERROR) from error


def _search_response(request: SearchRequest, search_outcome: dict) -> dict:
    if not search_outcome["collection_exists"]:
        return {
            "query": request.query,
            "top_k": request.top_k,
            "total_results": 0,
            "results": [],
            "message": "No knowledge collection found. Upload a PDF document first."
        }

    results = [
        {**result, "origin": source_origin(result["filename"])}
        for result in search_outcome["results"]
    ]

    if not results:
        return {
            "query": request.query,
            "top_k": request.top_k,
            "total_results": 0,
            "results": [],
            "message": "No matching results found."
        }

    return {
        "query": request.query,
        "top_k": request.top_k,
        "total_results": len(results),
        "results": results,
        "message": "Search completed successfully."
    }
