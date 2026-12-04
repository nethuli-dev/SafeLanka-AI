
import hashlib
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.services.pdf_service import extract_pdf_pages
from app.services.text_cleaner import clean_text
from app.services.chunking_service import create_chunks
from app.services.embedding_service import generate_document_embeddings
from app.services.vector_service import (
    document_hash_exists,
    store_document_chunks,
)


router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

MAX_FILE_SIZE = 15 * 1024 * 1024  # 15 MB


@router.post("/upload")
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

        if await run_in_threadpool(document_hash_exists, file_hash):
            raise HTTPException(
                status_code=409,
                detail="Duplicate document: this PDF has already been uploaded."
            )

        # Extract PDF text without blocking the event loop.
        extracted_document = await run_in_threadpool(
            extract_pdf_pages,
            pdf_bytes
        )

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
        embeddings = await run_in_threadpool(
            generate_document_embeddings,
            chunk_texts
        )

        # Save vectors and their metadata in Qdrant.
        stored_count = await run_in_threadpool(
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

        return {
            "message": "PDF processed and stored successfully.",
            "document_id": document_id,
            "filename": safe_filename,
            "file_hash": file_hash,
            "total_pages": extracted_document["page_count"],
            "total_chunks": len(chunks),
            "stored_vectors": stored_count,
            "chunks": chunks
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        ) from error

    except Exception as error:
        # Log the actual error on the server for debugging.
        print(f"Document processing error: {error}")

        raise HTTPException(
            status_code=500,
            detail=(
                "An unexpected error occurred while processing "
                "or storing the PDF."
            )
        ) from error

    finally:
        await file.close()
