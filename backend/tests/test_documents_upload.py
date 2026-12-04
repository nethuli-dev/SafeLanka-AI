import hashlib
from unittest.mock import MagicMock

import pymupdf
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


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
