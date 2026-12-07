"""Shared error handling for endpoints that use the embedding model or Qdrant."""

import logging

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool

from app.services.retrieval_service import KNOWLEDGE_BASE_UNAVAILABLE


async def call_knowledge_base(logger: logging.Logger, operation: str, stage: str, function, *args):
    """Run a blocking embedding or Qdrant call off the event loop.

    Any failure becomes the same safe 503 that /api/ask returns. Only the
    exception type is logged: its message could contain user text (a query or
    document content) or connection details.
    """
    try:
        return await run_in_threadpool(function, *args)
    except Exception as error:
        logger.error("%s failed at %s: %s", operation, stage, type(error).__name__)
        raise HTTPException(status_code=503, detail=KNOWLEDGE_BASE_UNAVAILABLE) from error
