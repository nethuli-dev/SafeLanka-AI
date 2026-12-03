from uuid import uuid4

from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct
)

from app.database.qdrant_client import (
    client,
    COLLECTION_NAME,
    VECTOR_SIZE
)


def create_collection_if_not_exists():
    """
    Create the knowledge collection if it does not exist.
    """

    if not client.collection_exists(COLLECTION_NAME):

        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=VECTOR_SIZE,
                distance=Distance.COSINE
            )
        )


def store_document_chunks(
    document_id: str,
    filename: str,
    chunks: list[dict],
    embeddings: list[list[float]]
):
    """
    Store document vectors and their metadata in Qdrant.
    """

    if len(chunks) != len(embeddings):
        raise ValueError(
            "Each chunk must have exactly one embedding."
        )

    create_collection_if_not_exists()

    points = []

    for chunk, embedding in zip(chunks, embeddings):

        points.append(
            PointStruct(
                id=str(uuid4()),
                vector=embedding,
                payload={
                    "document_id": document_id,
                    "filename": filename,
                    "chunk_id": chunk["chunk_id"],
                    "page_number": chunk["page_number"],
                    "text": chunk["text"]
                }
            )
        )

    if points:
        client.upsert(
            collection_name=COLLECTION_NAME,
            points=points,
            wait=True
        )

    return len(points)