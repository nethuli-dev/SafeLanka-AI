import hashlib
from unittest.mock import MagicMock

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException

from app.api import documents as documents_api
from app.main import app
from app.services import vector_service
from app.services.retrieval_service import KNOWLEDGE_BASE_UNAVAILABLE


client = TestClient(app)

UPLOAD_URL = "/api/documents/upload"
GENERIC_500 = "An unexpected error occurred while processing or storing the PDF."
NO_TEXT_422 = (
    "No selectable text was found. "
    "This may be a scanned PDF. "
    "OCR support will be added later."
)


def create_sample_pdf(text: str) -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()


def test_upload_duplicate_pdf_returns_409(monkeypatch):
    pdf_bytes = create_sample_pdf("Sri Lanka flood safety instructions.")
    expected_hash = hashlib.sha256(pdf_bytes).hexdigest()

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.return_value = True
    mock_qdrant.scroll.return_value = ([MagicMock(id="existing-point-1")], None)
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    mock_embed = MagicMock()
    monkeypatch.setattr(
        "app.api.documents.generate_document_embeddings",
        mock_embed
    )

    response = client.post(
        "/api/documents/upload",
        files={"file": ("flood_guide.pdf", pdf_bytes, "application/pdf")}
    )

    assert response.status_code == 409
    assert "duplicate" in response.json()["detail"].lower()

    mock_qdrant.scroll.assert_called_once()
    scroll_filter = mock_qdrant.scroll.call_args.kwargs["scroll_filter"]
    assert scroll_filter.must[0].key == "file_hash"
    assert scroll_filter.must[0].match.value == expected_hash

    mock_embed.assert_not_called()
    mock_qdrant.upsert.assert_not_called()


def test_upload_new_pdf_stores_file_hash(monkeypatch):
    pdf_bytes = create_sample_pdf("Cyclone preparedness guidelines for coastal districts.")
    expected_hash = hashlib.sha256(pdf_bytes).hexdigest()

    mock_qdrant = MagicMock()
    mock_qdrant.collection_exists.side_effect = [False, True]
    monkeypatch.setattr("app.services.vector_service.client", mock_qdrant)

    mock_embed = MagicMock(side_effect=lambda texts: [[0.5] * 384 for _ in texts])
    monkeypatch.setattr(
        "app.api.documents.generate_document_embeddings",
        mock_embed
    )

    response = client.post(
        "/api/documents/upload",
        files={"file": ("cyclone_guide.pdf", pdf_bytes, "application/pdf")}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "cyclone_guide.pdf"
    assert data["file_hash"] == expected_hash
    assert data["total_chunks"] >= 1
    assert data["stored_vectors"] == data["total_chunks"]

    mock_embed.assert_called_once()
    mock_qdrant.upsert.assert_called_once()

    upserted_points = mock_qdrant.upsert.call_args.kwargs["points"]
    assert len(upserted_points) == data["total_chunks"]
    for point in upserted_points:
        assert point.payload["file_hash"] == expected_hash
        assert point.payload["filename"] == "cyclone_guide.pdf"
        assert point.payload["document_id"] == data["document_id"]
        assert point.payload["page_number"] == 1


def test_upload_preserves_pdf_validation():
    non_pdf = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")}
    )
    assert non_pdf.status_code == 400

    fake_pdf = client.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")}
    )
    assert fake_pdf.status_code == 400


# --- Helpers for the Phase 3D.1 tests -----------------------------------------

def create_pdf(text="Flood safety guidance for Sri Lanka.", pages=1, **save_options) -> bytes:
    """In-memory PDF; text=None gives blank pages (no selectable text)."""
    with pymupdf.open() as doc:
        for _ in range(pages):
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        return doc.tobytes(**save_options)


def upload(filename, content, content_type="application/pdf"):
    return client.post(UPLOAD_URL, files={"file": (filename, content, content_type)})


@pytest.fixture
def mock_qdrant(monkeypatch):
    """Empty knowledge base: no duplicate found, upserts succeed."""
    qdrant = MagicMock()
    qdrant.collection_exists.return_value = False
    monkeypatch.setattr(vector_service, "client", qdrant)
    return qdrant


@pytest.fixture
def mock_embed(monkeypatch):
    embed = MagicMock(side_effect=lambda texts: [[0.5] * 384 for _ in texts])
    monkeypatch.setattr(documents_api, "generate_document_embeddings", embed)
    return embed


def qdrant_unavailable_error():
    # What qdrant-client raises when the server cannot be reached.
    return ResponseHandlingException(
        httpx.ConnectError("Connection refused: http://qdrant-user:qdrant-secret@qdrant:6333")
    )


def assert_nothing_stored(qdrant, embed):
    embed.assert_not_called()
    qdrant.upsert.assert_not_called()


# --- Confirmed behaviour: file size -------------------------------------------

def test_upload_larger_than_15_mb_returns_413(mock_qdrant, mock_embed):
    too_large = b"%PDF-" + b"0" * documents_api.MAX_FILE_SIZE  # 15 MB + 5 bytes

    response = upload("large.pdf", too_large)

    assert response.status_code == 413
    assert response.json() == {"detail": "PDF file is too large. Maximum size is 15 MB."}
    # Rejected before hashing, the duplicate check or any processing.
    mock_qdrant.collection_exists.assert_not_called()
    mock_qdrant.scroll.assert_not_called()
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_upload_exactly_15_mb_is_not_rejected_for_size(mock_qdrant, mock_embed):
    at_limit = b"%PDF-" + b"0" * (documents_api.MAX_FILE_SIZE - 5)

    response = upload("limit.pdf", at_limit)

    # Passes the size check; fails later only because it is not a real PDF.
    assert response.status_code == 422
    assert response.json() == {"detail": "Unable to read this PDF document."}
    assert_nothing_stored(mock_qdrant, mock_embed)


# --- Confirmed behaviour: unreadable or unsupported PDFs ----------------------

def test_upload_password_protected_pdf_returns_422(mock_qdrant, mock_embed):
    encrypted = create_pdf(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="user-pw", owner_pw="owner-pw"
    )

    response = upload("encrypted.pdf", encrypted)

    assert response.status_code == 422
    assert response.json() == {"detail": "Password-protected PDFs are not supported."}
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_upload_owner_password_only_pdf_returns_422(mock_qdrant, mock_embed):
    # Encrypted (permissions/owner password) but openable without a password.
    # Requirement: every encrypted PDF is rejected.
    restricted = create_pdf(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="", owner_pw="owner-pw"
    )
    with pymupdf.open(stream=restricted, filetype="pdf") as doc:
        assert doc.metadata["encryption"]  # the fixture really is encrypted
        assert not doc.is_encrypted        # ...which is_encrypted alone misses

    response = upload("restricted.pdf", restricted)

    assert response.status_code == 422
    assert response.json() == {"detail": "Password-protected PDFs are not supported."}
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_upload_more_than_300_pages_returns_422(mock_qdrant, mock_embed):
    response = upload("long.pdf", create_pdf(pages=301))

    assert response.status_code == 422
    assert response.json() == {"detail": "PDF exceeds the maximum of 300 pages."}
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_upload_exactly_300_pages_is_accepted(mock_qdrant, mock_embed):
    response = upload("max_pages.pdf", create_pdf(pages=300))

    assert response.status_code == 200
    assert response.json()["total_pages"] == 300
    mock_qdrant.upsert.assert_called_once()


@pytest.mark.parametrize(
    "content",
    [
        b"%PDF-1.7\n",
        b"%PDF-1.7\n" + b"\x00garbage\xff" * 100,
    ],
    ids=["header-only", "garbage-body"],
)
def test_upload_corrupt_pdf_returns_422(mock_qdrant, mock_embed, content):
    response = upload("corrupt.pdf", content)

    assert response.status_code == 422
    assert response.json() == {"detail": "Unable to read this PDF document."}
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_upload_truncated_pdf_returns_422(mock_qdrant, mock_embed):
    # MuPDF may repair a truncated file instead of failing; depending on where
    # it is cut it is reported as unreadable or as having no selectable text.
    pdf_bytes = create_pdf()

    response = upload("truncated.pdf", pdf_bytes[: len(pdf_bytes) // 2])

    assert response.status_code == 422
    assert response.json()["detail"] in ("Unable to read this PDF document.", NO_TEXT_422)
    assert_nothing_stored(mock_qdrant, mock_embed)


@pytest.mark.parametrize(
    "pdf_bytes",
    [create_pdf(text=None), create_pdf(text=None, pages=3), create_pdf(text="   ")],
    ids=["blank-page", "blank-pages", "whitespace-only"],
)
def test_upload_pdf_without_text_returns_422(mock_qdrant, mock_embed, pdf_bytes):
    response = upload("scanned.pdf", pdf_bytes)

    assert response.status_code == 422
    assert response.json() == {"detail": NO_TEXT_422}
    assert_nothing_stored(mock_qdrant, mock_embed)


# --- Service failures: same 503 as /api/ask ----------------------------------

def test_qdrant_unavailable_during_duplicate_check_returns_503(mock_qdrant, mock_embed):
    mock_qdrant.collection_exists.side_effect = qdrant_unavailable_error()

    response = upload("guide.pdf", create_pdf())

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    assert "qdrant-secret" not in response.text
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_qdrant_unavailable_during_scroll_returns_503(mock_qdrant, mock_embed):
    mock_qdrant.collection_exists.return_value = True
    mock_qdrant.scroll.side_effect = qdrant_unavailable_error()

    response = upload("guide.pdf", create_pdf())

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    assert_nothing_stored(mock_qdrant, mock_embed)


def test_qdrant_unavailable_during_storage_returns_503(mock_qdrant, mock_embed):
    mock_qdrant.upsert.side_effect = qdrant_unavailable_error()

    response = upload("guide.pdf", create_pdf())

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    assert "qdrant-secret" not in response.text
    mock_embed.assert_called_once()  # failure happened at the storage step
    mock_qdrant.upsert.assert_called_once()


def test_embedding_failure_returns_503(mock_qdrant, monkeypatch):
    monkeypatch.setattr(
        documents_api, "generate_document_embeddings",
        MagicMock(side_effect=RuntimeError("Model failed on: Unique flood guidance text")),
    )

    response = upload("guide.pdf", create_pdf(text="Unique flood guidance text"))

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
    mock_qdrant.upsert.assert_not_called()


def test_service_errors_are_logged_without_details(mock_qdrant, mock_embed, capsys, caplog):
    mock_qdrant.upsert.side_effect = qdrant_unavailable_error()

    upload("guide.pdf", create_pdf(text="Unique flood guidance text"))

    output = capsys.readouterr()
    logged = output.out + output.err + caplog.text
    assert "ResponseHandlingException" in caplog.text  # the error type is logged
    for secret in ("qdrant-secret", "qdrant-user", "Unique flood guidance text", "guide.pdf"):
        assert secret not in logged


def test_unexpected_error_returns_generic_500_and_logs_type_only(mock_qdrant, mock_embed, monkeypatch, caplog):
    monkeypatch.setattr(
        documents_api, "create_chunks",
        MagicMock(side_effect=KeyError("internal detail with Unique flood guidance text")),
    )

    response = upload("guide.pdf", create_pdf(text="Unique flood guidance text"))

    assert response.status_code == 500
    assert response.json() == {"detail": GENERIC_500}
    assert "KeyError" in caplog.text
    assert "Unique flood guidance text" not in caplog.text + response.text


def test_embedding_count_mismatch_returns_generic_500(mock_qdrant, monkeypatch):
    monkeypatch.setattr(documents_api, "generate_document_embeddings", MagicMock(return_value=[]))

    response = upload("guide.pdf", create_pdf())

    assert response.status_code == 500
    assert response.json() == {"detail": GENERIC_500}
    assert "embedding" not in response.text.lower()
    mock_qdrant.upsert.assert_not_called()


def test_stored_vector_count_mismatch_returns_500(mock_qdrant, mock_embed, monkeypatch):
    stored = {}

    def store_all_but_one(document_id, filename, file_hash, chunks, embeddings):
        stored["expected"] = len(chunks)
        return len(chunks) - 1
    monkeypatch.setattr(documents_api, "store_document_chunks", store_all_but_one)

    response = upload("guide.pdf", create_pdf())

    assert stored["expected"] >= 1
    assert response.status_code == 500
    assert response.json() == {"detail": "Not all document chunks were stored successfully."}


# --- Confirmed behaviour: filenames -------------------------------------------

@pytest.mark.parametrize(
    "filename, stored_name",
    [
        ("../../x.pdf", "x.pdf"),
        ("..\\..\\x.pdf", "x.pdf"),
        ("/etc/x.pdf", "x.pdf"),
        ("C:\\x.pdf", "x.pdf"),
        ("C:\\Users\\dmc\\flood guide.pdf", "flood guide.pdf"),
    ],
)
def test_upload_strips_directories_from_filename(mock_qdrant, mock_embed, filename, stored_name):
    response = upload(filename, create_pdf(text=f"Guidance stored as {stored_name}."))

    assert response.status_code == 200
    assert response.json()["filename"] == stored_name
    for point in mock_qdrant.upsert.call_args.kwargs["points"]:
        assert point.payload["filename"] == stored_name


@pytest.mark.parametrize("filename", ["GUIDE.PDF", "Guide.Pdf"])
def test_upload_accepts_case_insensitive_pdf_extension(mock_qdrant, mock_embed, filename):
    response = upload(filename, create_pdf(text=f"Guidance in {filename}."))

    assert response.status_code == 200
    assert response.json()["filename"] == filename  # original case preserved


@pytest.mark.parametrize("filename", [".pdf", "../.pdf", "C:\\.pdf", "guide.pdf.exe", "guide"])
def test_upload_rejects_invalid_pdf_filenames(filename):
    # Rejected before Qdrant is touched (conftest.py's Qdrant guard would fail otherwise).
    response = upload(filename, create_pdf())

    assert response.status_code == 400
    assert response.json() == {"detail": "Only PDF files are supported."}


def test_upload_with_empty_filename_is_rejected_by_request_validation():
    # With an empty filename the part is not treated as a file at all, so
    # FastAPI rejects it (422) before the endpoint's own filename check runs.
    response = upload("", create_pdf())

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "file"]


def test_upload_without_file_field_returns_422():
    response = client.post(UPLOAD_URL, files={})

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["type"] == "missing" and error["loc"] == ["body", "file"]


# --- Upload response -----------------------------------------------------------

UPLOAD_RESPONSE_KEYS = {
    "message", "document_id", "filename", "file_hash", "total_pages", "total_chunks", "stored_vectors",
}


def test_success_response_is_a_summary_without_chunk_text(mock_qdrant, mock_embed):
    text = "Unique chunk text that should stay in the knowledge base."
    pdf_bytes = create_pdf(text=text, pages=2)

    response = upload("guide.pdf", pdf_bytes)

    assert response.status_code == 200
    data = response.json()
    assert set(data) == UPLOAD_RESPONSE_KEYS
    assert "chunks" not in data
    assert text not in response.text
    assert data["message"] == "PDF processed and stored successfully."
    assert data["filename"] == "guide.pdf"
    assert data["file_hash"] == hashlib.sha256(pdf_bytes).hexdigest()
    assert data["total_pages"] == 2
    assert data["total_chunks"] == data["stored_vectors"] == 2
    # The chunk text is still stored in Qdrant.
    stored_texts = [point.payload["text"] for point in mock_qdrant.upsert.call_args.kwargs["points"]]
    assert stored_texts == [text, text]


# --- Defects revealed (strict xfail: they fail loudly once fixed) -------------
# Each test asserts the desired behaviour. Remove the marker when fixing.

@pytest.mark.xfail(strict=True, reason="Defect: 422 for an empty filename echoes the whole uploaded file back")
def test_defect_empty_filename_error_should_not_echo_file_content():
    marker = "Confidential document body that must not be echoed."

    response = upload("", create_pdf(text=marker))

    assert response.status_code == 422
    assert "%PDF-" not in response.text
