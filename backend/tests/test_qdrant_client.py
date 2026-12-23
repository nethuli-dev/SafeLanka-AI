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


@pytest.mark.parametrize("value", [None, "", "   "])
def test_qdrant_api_key_is_optional(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("QDRANT_API_KEY", raising=False)
    else:
        monkeypatch.setenv("QDRANT_API_KEY", value)
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    mock_client_class = MagicMock()
    monkeypatch.setattr(qdrant_client, "QdrantClient", mock_client_class)

    qdrant_client.create_qdrant_client()

    assert qdrant_client.get_qdrant_api_key() is None
    # Exactly as before the setting existed: no api_key argument at all.
    mock_client_class.assert_called_once_with(url="http://qdrant:6333", timeout=10)


def test_qdrant_api_key_is_passed_to_the_client(monkeypatch):
    monkeypatch.setenv("QDRANT_API_KEY", "  test-fake-qdrant-key  ")
    monkeypatch.setenv("QDRANT_URL", "https://qdrant.example:6333")
    mock_client_class = MagicMock()
    monkeypatch.setattr(qdrant_client, "QdrantClient", mock_client_class)

    qdrant_client.create_qdrant_client()

    mock_client_class.assert_called_once_with(
        url="https://qdrant.example:6333", timeout=10, api_key="test-fake-qdrant-key",
    )


def test_qdrant_api_key_reaches_the_real_client_only_as_a_request_header(monkeypatch):
    # A real QdrantClient (its version check is disabled by conftest.py, and
    # nothing is sent): the key is configured, but not exposed in its repr.
    monkeypatch.setenv("QDRANT_API_KEY", "test-fake-qdrant-key")
    monkeypatch.setenv("QDRANT_URL", "https://qdrant.example:6333")

    created = qdrant_client.create_qdrant_client()
    try:
        remote = created._client
        assert remote._rest_headers["api-key"] == "test-fake-qdrant-key"
        assert remote._https is True and remote._prefer_grpc is False
        assert "test-fake-qdrant-key" not in repr(created) + repr(remote)
    finally:
        created.close()


def test_qdrant_api_key_is_never_logged(monkeypatch, caplog):
    monkeypatch.setenv("QDRANT_API_KEY", "test-fake-qdrant-key")
    monkeypatch.setattr(qdrant_client, "QdrantClient", MagicMock())

    with caplog.at_level("DEBUG"):
        qdrant_client.create_qdrant_client()

    assert "test-fake-qdrant-key" not in caplog.text


def test_shared_client_and_collection_settings_unchanged():
    assert qdrant_client.COLLECTION_NAME == "safelanka_knowledge"
    assert qdrant_client.VECTOR_SIZE == 384
    # vector_service uses the one shared client; no second client is created.
    assert VECTOR_SERVICE_CLIENT is SHARED_CLIENT
    assert isinstance(SHARED_CLIENT, qdrant_client.QdrantClient)
