def create_chunks(
    pages: list[dict],
    chunk_size: int = 800,
    overlap: int = 120
) -> list[dict]:
    """
    Split extracted page text into smaller chunks.

    Each chunk keeps its original PDF page number.
    """

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be zero or greater and smaller than chunk size."
        )

    all_chunks = []

    for page in pages:

        page_number = page["page_number"]
        text = page["text"]

        if not text.strip():
            continue

        start = 0
        page_chunk_index = 0

        while start < len(text):

            end = min(start + chunk_size, len(text))

            # Prefer a natural word boundary.
            if end < len(text):
                boundary = text.rfind(" ", start, end)

                if boundary > start + int(chunk_size * 0.6):
                    end = boundary

            chunk_text = text[start:end].strip()

            if chunk_text:

                all_chunks.append({
                    "chunk_id": f"page-{page_number}-chunk-{page_chunk_index}",
                    "page_number": page_number,
                    "text": chunk_text
                })

                page_chunk_index += 1

            if end >= len(text):
                break

            start = max(end - overlap, start + 1)

    return all_chunks