import pymupdf


MAX_PDF_PAGES = 300


def extract_pdf_pages(pdf_bytes: bytes) -> dict:
    """
    Extract text from a PDF while preserving original page numbers.
    """

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf_document:
            if pdf_document.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported.")

            page_count = len(pdf_document)

            if page_count > MAX_PDF_PAGES:
                raise ValueError(
                    f"PDF exceeds the maximum of {MAX_PDF_PAGES} pages."
                )

            extracted_pages = []

            for page_index, page in enumerate(pdf_document):
                page_text = page.get_text("text")

                extracted_pages.append({
                    "page_number": page_index + 1,
                    "text": page_text
                })

            return {
                "page_count": page_count,
                "pages": extracted_pages
            }

    except ValueError:
        raise

    except Exception as error:
        raise ValueError(
            "Unable to read this PDF document."
        ) from error