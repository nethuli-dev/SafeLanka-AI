from app.services.embedding_service import (
    generate_document_embeddings,
    generate_query_embedding
)


def test_document_embedding_dimension():

    texts = [
        "Flood preparedness information."
    ]

    embeddings = generate_document_embeddings(texts)

    assert len(embeddings) == 1
    assert len(embeddings[0]) == 384


def test_query_embedding_dimension():

    query = "How can I prepare for floods?"

    embedding = generate_query_embedding(query)

    assert len(embedding) == 384