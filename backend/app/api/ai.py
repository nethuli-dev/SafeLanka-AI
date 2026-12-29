from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator

from app.api.errors import error_responses
from app.services.gemini_service import (
    GeminiConfigurationError,
    GeminiServiceError,
    generate_text,
)


router = APIRouter(
    prefix="/api/ai",
    tags=["AI"]
)


class AITestRequest(BaseModel):
    prompt: str = Field(max_length=8000)

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Prompt must not be empty.")
        return cleaned


class AITestResponse(BaseModel):
    response: str
    model: str


@router.post(
    "/test",
    response_model=AITestResponse,
    responses=error_responses(429, 500, 502, 503, 504),
)
async def test_gemini(request: AITestRequest):
    try:
        # The google-genai client is synchronous; keep it off the event loop.
        result = await run_in_threadpool(generate_text, request.prompt)
    except GeminiConfigurationError as error:
        # Service-defined messages only (never raw SDK text); safe for clients.
        raise HTTPException(status_code=503, detail=str(error)) from error
    except GeminiServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from error

    return AITestResponse(response=result.text, model=result.model)
