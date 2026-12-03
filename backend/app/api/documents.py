from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.services.pdf_service import extract_pdf_pages
from app.services.text_cleaner import clean_text
from app.services.chunking_service import create_chunks


router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

MAX_FILE_SIZE = 15 * 1024 * 1024  # 15 MB


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):

    # Sanitize and validate the filename (strip both '/' and '\' path components).
    safe_filename = Path(file.filename.replace("\\", "/")).name if file.filename else ""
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

        # Check the actual PDF file signature.
        if not pdf_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF."
            )

        # Extract PDF text off the event loop so large files don't block other requests.
        extracted_document = await run_in_threadpool(extract_pdf_pages, pdf_bytes)

        pages = extracted_document["pages"]

        # Clean text page by page.
        cleaned_pages = []

        for page in pages:

            cleaned_pages.append({
                "page_number": page["page_number"],
                "text": clean_text(page["text"])
            })

        # Reject scanned or image-only documents for now.
        if not any(page["text"] for page in cleaned_pages):
            raise HTTPException(
                status_code=422,
                detail=(
                    "No selectable text was found. "
                    "This may be a scanned PDF. OCR support will be added later."
                )
            )

        # Create chunks.
        chunks = create_chunks(cleaned_pages)

        # Generate a document identifier.
        document_id = str(uuid4())

        return {
            "message": "PDF processed successfully.",
            "document_id": document_id,
            "filename": safe_filename,
            "total_pages": extracted_document["page_count"],
            "total_chunks": len(chunks),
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
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while processing the PDF."
        ) from error

    finally:
        await file.close()