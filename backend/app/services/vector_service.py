from uuid import uuid4

from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.database.qdrant_client import (
    client,
    COLLECTION_NAME,
    VECTOR_SIZE
)


# Payload field used to find duplicate PDFs.
FILE_HASH_FIELD = "file_hash"


def ensure_file_hash_index():
    """
    Create the payload index on ``file_hash`` if the collection lacks it.

    Qdrant Cloud refuses to filter on a field without an index, and the
    duplicate check filters on this one. Adding an index changes no stored
    document. Errors are raised, never ignored: without a working duplicate
    check, nothing may be stored.
    """

    collection = client.get_collection(COLLECTION_NAME)

    if FILE_HASH_FIELD in (collection.payload_schema or {}):
        return

    client.create_payload_index(
        collection_name=COLLECTION_NAME,
        field_name=FILE_HASH_FIELD,
        field_schema=PayloadSchemaType.KEYWORD,
        wait=True
    )


def create_collection_if_not_exists():
    """
    Create the knowledge collection if it does not exist, and make sure it has
    the index the duplicate check needs. An existing collection is kept as it is.
    """

    if not client.collection_exists(COLLECTION_NAME):

        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=VECTOR_SIZE,
                distance=Distance.COSINE
            )
        )

    ensure_file_hash_index()


def document_hash_exists(file_hash: str) -> bool:
    """
    Check whether a PDF with the same SHA-256 hash already exists in Qdrant.
    """

    if not client.collection_exists(COLLECTION_NAME):
        return False

    # Also repairs a collection created before the index existed, or one whose
    # index creation failed.
    ensure_file_hash_index()

    records, _ = client.scroll(
        collection_name=COLLECTION_NAME,
        scroll_filter=Filter(
            must=[
                FieldCondition(
                    key=FILE_HASH_FIELD,
                    match=MatchValue(value=file_hash)
                )
            ]
        ),
        limit=1,
        with_payload=False,
        with_vectors=False
    )

    return len(records) > 0


def store_document_chunks(
    document_id: str,
    filename: str,
    file_hash: str,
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
                    FILE_HASH_FIELD: file_hash,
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


def search_similar_chunks(
    query_embedding: list[float],
    top_k: int = 5
) -> dict:
    """
    Search Qdrant for chunks most similar to the query embedding.
    """

    if not client.collection_exists(COLLECTION_NAME):
        return {
            "collection_exists": False,
            "results": []
        }

    response = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_embedding,
        limit=top_k,
        with_payload=True
    )

    results = []

    for point in response.points:
        payload = point.payload or {}
        results.append({
            "text": payload.get("text", ""),
            "filename": payload.get("filename", ""),
            "page_number": payload.get("page_number"),
            "document_id": payload.get("document_id", ""),
            "chunk_id": payload.get("chunk_id", ""),
            "score": float(point.score)
        })

    return {
        "collection_exists": True,
        "results": results
    }