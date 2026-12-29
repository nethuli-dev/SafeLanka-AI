"""Error responses shared by the endpoints: their documentation and their safe content."""

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str


_DESCRIPTIONS = {
    400: "The file is not a PDF.",
    409: "This PDF has already been uploaded.",
    413: "The PDF is too large.",
    429: "Too many requests, or the Gemini quota is used up.",
    500: "Unexpected server error.",
    502: "The Gemini request failed.",
    503: "The knowledge base or Gemini is unavailable or not configured.",
    504: "Gemini took too long to respond.",
}


def error_responses(*status_codes: int) -> dict[int | str, dict]:
    """OpenAPI entries for the errors an endpoint returns. Documentation only."""
    return {
        code: {"model": ErrorResponse, "description": _DESCRIPTIONS[code]}
        for code in status_codes
    }


async def validation_error_response(request: Request, error: RequestValidationError) -> JSONResponse:
    """FastAPI's usual 422 body without ``input``.

    ``input`` repeats what the client sent: a question, or a whole uploaded file.
    """
    issues = [
        {key: value for key, value in issue.items() if key != "input"}
        for issue in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(issues)})
