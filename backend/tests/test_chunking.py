from app.services.chunking_service import create_chunks


def test_chunking_preserves_page_numbers():

    pages = [
        {
            "page_number": 3,
            "text": "Flood preparedness information. " * 60
        }
    ]

    chunks = create_chunks(
        pages,
        chunk_size=200,
        overlap=30
    )

    assert len(chunks) > 1

    for chunk in chunks:
        assert chunk["page_number"] == 3
        assert len(chunk["text"]) > 0


def test_empty_page_is_skipped():

    pages = [
        {
            "page_number": 1,
            "text": ""
        }
    ]

    chunks = create_chunks(pages)

    assert chunks == []