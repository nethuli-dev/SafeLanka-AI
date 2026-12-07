from unittest.mock import MagicMock

import pytest

from app.database import qdrant_client
from app.services import vector_service

# Captured at import, before conftest.py's autouse fixture replaces both with a guard.
SHARED_CLIENT = qdrant_client.client
VECTOR_SERVICE_CLIENT = vector_service.client


@pytest.mark.parametrize("value", [None, "", "   "])
def test_qdrant_url_defaults_to_localhost(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("QDRANT_URL", raising=False)
    else:
        monkeypatch.setenv("QDRANT_URL", value)

    assert qdrant_client.get_qdrant_url() == "http://localhost:6333"


def test_qdrant_url_read_from_environment(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "  http://qdrant:6333  ")

    assert qdrant_client.get_qdrant_url() == "http://qdrant:6333"


def test_create_qdrant_client_uses_url_and_timeout(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    mock_client_class = MagicMock()
    monkeypatch.setattr(qdrant_client, "QdrantClient", mock_client_class)

    qdrant_client.create_qdrant_client()

    mock_client_class.assert_called_once_with(url="http://qdrant:6333", timeout=10)


def test_shared_client_and_collection_settings_unchanged():
    assert qdrant_client.COLLECTION_NAME == "safelanka_knowledge"
    assert qdrant_client.VECTOR_SIZE == 384
    # vector_service uses the one shared client; no second client is created.
    assert VECTOR_SERVICE_CLIENT is SHARED_CLIENT
    assert isinstance(SHARED_CLIENT, qdrant_client.QdrantClient)
