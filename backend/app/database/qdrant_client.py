import os
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient


# This module can be imported before anything else loads backend/.env, so load
# it here too (does not override variables already set in the environment).
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

DEFAULT_QDRANT_URL = "http://localhost:6333"

# Explicit HTTP timeout for every Qdrant request (search, upsert, ...).
# Previously the implicit httpx default of 5 s applied; uploads send all of a
# document's chunks in one upsert, so allow a little more.
QDRANT_TIMEOUT_SECONDS = 10


def get_qdrant_url() -> str:
    """QDRANT_URL from the environment, or the local Docker Compose default."""
    return os.getenv("QDRANT_URL", "").strip() or DEFAULT_QDRANT_URL


def create_qdrant_client() -> QdrantClient:
    return QdrantClient(
        url=get_qdrant_url(),
        timeout=QDRANT_TIMEOUT_SECONDS
    )


client = create_qdrant_client()


COLLECTION_NAME = "safelanka_knowledge"
VECTOR_SIZE = 384
