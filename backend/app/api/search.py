from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator

from app.services.embedding_service import generate_query_embedding
from app.services.vector_service import search_similar_chunks


router = APIRouter(
    prefix="/api",
    tags=["Search"]
)


class SearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def query_must_not_be_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query must not be empty.")
        return cleaned


@router.post("/search")
async def search_knowledge(request: SearchRequest):
    try:
        query_embedding = await run_in_threadpool(
            generate_query_embedding,
            request.query
        )

        search_outcome = await run_in_threadpool(
            search_similar_chunks,
            query_embedding,
            request.top_k
        )

        if not search_outcome["collection_exists"]:
            return {
                "query": request.query,
                "top_k": request.top_k,
                "total_results": 0,
                "results": [],
                "message": "No knowledge collection found. Upload a PDF document first."
            }

        results = search_outcome["results"]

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

    except Exception as error:
        print(f"Semantic search error: {error}")

        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while searching the knowledge base."
        ) from error
