import hashlib
import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.api.errors import error_responses
from app.api.knowledge_base import call_knowledge_base
from app.services.pdf_service import extract_pdf_pages
from app.services.text_cleaner import clean_text
from app.services.chunking_service import create_chunks
from app.services.embedding_service import generate_document_embeddings
from app.services.vector_service import (
    document_hash_exists,
    store_document_chunks,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

MAX_FILE_SIZE = 15 * 1024 * 1024  # 15 MB

UNEXPECTED_UPLOAD_ERROR = "An unexpected error occurred while processing or storing the PDF."


class DocumentUploadResponse(BaseModel):
    """Summary of a stored document (chunk text stays in the knowledge base)."""

    message: str
    document_id: str
    filename: str
    file_hash: str  # SHA-256 of the uploaded file, used for duplicate detection
    total_pages: int
    total_chunks: int
    stored_vectors: int


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    responses=error_responses(400, 409, 413, 500, 503),
)
async def upload_document(file: UploadFile = File(...)):

    # Sanitize and validate the filename.
    safe_filename = (
        Path(file.filename.replace("\\", "/")).name
        if file.filename else ""
    )

    if (
        not safe_filename
        or not safe_filename.lower().endswith(".pdf")
        or len(safe_filename) <= 4
    ):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported."
        )

    try:
        # Read at most 15 MB + 1 byte.
        pdf_bytes = await file.read(MAX_FILE_SIZE + 1)

        if len(pdf_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="PDF file is too large. Maximum size is 15 MB."
            )

        # Validate the PDF signature.
        if not pdf_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF."
            )

        # Hash the PDF bytes before parsing or generating embeddings.
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()

        if await call_knowledge_base(
            logger, "Document upload", "duplicate_check", document_hash_exists, file_hash
        ):
            raise HTTPException(
                status_code=409,
                detail="Duplicate document: this PDF has already been uploaded."
            )

        # Extract PDF text without blocking the event loop. The PDF reader's
        # ValueError messages are written for users (encrypted, too many pages,
        # unreadable), so they are returned as they are.
        try:
            extracted_document = await run_in_threadpool(
                extract_pdf_pages,
                pdf_bytes
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

        pages = extracted_document["pages"]

        # Clean text page by page.
        cleaned_pages = []

        for page in pages:
            cleaned_pages.append({
                "page_number": page["page_number"],
                "text": clean_text(page["text"])
            })

        # Reject scanned or image-only PDFs.
        if not any(page["text"] for page in cleaned_pages):
            raise HTTPException(
                status_code=422,
                detail=(
                    "No selectable text was found. "
                    "This may be a scanned PDF. "
                    "OCR support will be added later."
                )
            )

        # Split the cleaned text into chunks.
        chunks = create_chunks(cleaned_pages)

        if not chunks:
            raise HTTPException(
                status_code=422,
                detail="No usable text chunks could be created."
            )

        # Generate a unique document ID.
        document_id = str(uuid4())

        # Extract chunk text for embedding generation.
        chunk_texts = [
            chunk["text"]
            for chunk in chunks
        ]

        # Convert document chunks into numerical vectors.
        embeddings = await call_knowledge_base(
            logger,
            "Document upload",
            "embedding",
            generate_document_embeddings,
            chunk_texts
        )

        if len(embeddings) != len(chunks):
            logger.error(
                "Document upload failed: %d embeddings for %d chunks",
                len(embeddings), len(chunks),
            )
            raise HTTPException(status_code=500, detail=UNEXPECTED_UPLOAD_ERROR)

        # Save vectors and their metadata in Qdrant.
        stored_count = await call_knowledge_base(
            logger,
            "Document upload",
            "vector_storage",
            store_document_chunks,
            document_id,
            safe_filename,
            file_hash,
            chunks,
            embeddings
        )

        if stored_count != len(chunks):
            raise HTTPException(
                status_code=500,
                detail="Not all document chunks were stored successfully."
            )

        return DocumentUploadResponse(
            message="PDF processed and stored successfully.",
            document_id=document_id,
            filename=safe_filename,
            file_hash=file_hash,
            total_pages=extracted_document["page_count"],
            total_chunks=len(chunks),
            stored_vectors=stored_count,
        )

    except HTTPException:
        raise

    except Exception as error:
        # Type only: the message could contain document text or connection details.
        logger.error("Document upload failed: %s", type(error).__name__)
        raise HTTPException(status_code=500, detail=UNEXPECTED_UPLOAD_ERROR) from error

    finally:
        await file.close()
