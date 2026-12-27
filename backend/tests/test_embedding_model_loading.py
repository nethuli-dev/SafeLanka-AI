"""Finding, downloading and waiting for the embedding model.

Hugging Face is never contacted. Tests of the real download process point it at
a small server on this computer (HF_ENDPOINT), with invented model files.
"""

import logging
import socket
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingTCPServer

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import embedding_service as service
from app.services.retrieval_service import KNOWLEDGE_BASE_UNAVAILABLE

# Captured at import, before conftest.py's autouse fixture replaces them.
REAL_GET_EMBEDDING_MODEL = service.get_embedding_model
REAL_DOWNLOAD_MODEL = service._download_model

CACHE_FOLDER = "models--intfloat--multilingual-e5-small"


@pytest.fixture
def cache(monkeypatch, tmp_path):
    """An empty Hugging Face cache, no prepared model, and the real loader."""
    from huggingface_hub import constants

    folder = tmp_path / "hub"
    monkeypatch.setattr(constants, "HF_HUB_CACHE", str(folder))
    monkeypatch.setenv("HF_HUB_CACHE", str(folder))  # for the download process
    monkeypatch.setattr(service, "PREPARED_MODEL_DIR", tmp_path / "not-prepared")
    monkeypatch.setattr(service, "get_embedding_model", REAL_GET_EMBEDDING_MODEL)
    REAL_GET_EMBEDDING_MODEL.cache_clear()
    yield folder
    REAL_GET_EMBEDDING_MODEL.cache_clear()


@pytest.fixture
def loads(monkeypatch):
    """Fake SentenceTransformer; returns the recorded constructor calls."""
    calls = []
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = lambda *args, **options: calls.append((args, options)) or object()
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return calls


def put_model_in(cache, revision=service.MODEL_REVISION, without=()):
    snapshot = cache / CACHE_FOLDER / "snapshots" / revision
    for name in service.MODEL_FILES:
        if name not in without:
            (snapshot / name).parent.mkdir(parents=True, exist_ok=True)
            (snapshot / name).write_text("{}")
    return snapshot


# --- A model that is already on this computer -----------------------------------

def test_cached_model_is_loaded_from_its_folder_without_downloading(cache, loads):
    # conftest.py: starting a download, or any network use, fails the test.
    snapshot = put_model_in(cache)

    REAL_GET_EMBEDDING_MODEL()

    assert loads == [((str(snapshot),), {"local_files_only": True})]


@pytest.mark.parametrize("missing", service.MODEL_FILES)
def test_a_model_with_any_file_missing_is_not_used(cache, missing):
    put_model_in(cache, without=(missing,))
    assert service._cached_model_dir() is None


def test_only_the_pinned_version_is_used(cache):
    put_model_in(cache, revision="f" * 40)
    refs = cache / CACHE_FOLDER / "refs"
    refs.mkdir()
    (refs / "main").write_text("f" * 40)
    assert service._cached_model_dir() is None


# --- A model that is missing ----------------------------------------------------

def test_missing_model_is_downloaded_once_and_then_loaded(cache, loads, monkeypatch, caplog):
    downloads = []
    monkeypatch.setattr(service, "_download_model", lambda: downloads.append(put_model_in(cache)))

    with caplog.at_level(logging.WARNING, logger=service.__name__):
        first = REAL_GET_EMBEDDING_MODEL()
    assert REAL_GET_EMBEDDING_MODEL() is first
    REAL_GET_EMBEDDING_MODEL.cache_clear()  # like a restart: the files are there now
    REAL_GET_EMBEDDING_MODEL()

    assert len(downloads) == 1
    assert loads == [((str(downloads[0]),), {"local_files_only": True})] * 2
    assert "downloading it now" in caplog.text


def test_incomplete_download_is_an_error_and_loads_nothing(cache, loads, monkeypatch):
    monkeypatch.setattr(service, "_download_model", lambda: put_model_in(cache, without=("tokenizer.json",)))
    with pytest.raises(service.EmbeddingModelError, match="incomplete"):
        REAL_GET_EMBEDDING_MODEL()
    assert loads == []


def test_failed_download_releases_the_lock_and_is_tried_again(cache, loads, monkeypatch):
    def fail():
        raise service.EmbeddingModelError("The embedding model could not be downloaded.")

    monkeypatch.setattr(service, "_download_model", fail)
    with pytest.raises(service.EmbeddingModelError):
        REAL_GET_EMBEDDING_MODEL()
    assert not service._model_lock.locked()

    monkeypatch.setattr(service, "_download_model", lambda: put_model_in(cache))
    REAL_GET_EMBEDDING_MODEL()
    assert len(loads) == 1


def test_waiting_for_another_request_is_limited(cache, loads, monkeypatch):
    monkeypatch.setattr(service, "MODEL_WAIT_SECONDS", 0.2)
    with service._model_lock:  # another request is downloading
        started = time.monotonic()
        with pytest.raises(service.EmbeddingModelError, match="still being prepared"):
            REAL_GET_EMBEDDING_MODEL()
        assert time.monotonic() - started < 5
        assert service._model_lock.locked()  # the other request still holds it
    assert loads == []


def test_limits_are_finite_and_waiting_ends_before_the_web_app_gives_up():
    assert 0 < service.DOWNLOAD_STEP_TIMEOUT_SECONDS <= 30
    assert 0 < service.DOWNLOAD_TIMEOUT_SECONDS <= 600
    assert 0 < service.MODEL_WAIT_SECONDS < 60  # frontend/src/api/client.ts


# --- The real download process, against a server on this computer ----------------

class FakeHub(BaseHTTPRequestHandler):
    """Serves small invented files the way Hugging Face does."""

    requests = []
    status = 200
    silent = ()  # numbers of the requests that get no answer (the first is 1)

    def _headers(self):
        name = self.path.split(f"/resolve/{service.MODEL_REVISION}/")[-1]
        FakeHub.requests.append((self.command, name, self.headers.get("Authorization")))
        if len(FakeHub.requests) in self.silent:
            threading.Event().wait(30)
        body = f"invented {name}".encode()
        self.send_response(self.status)
        self.send_header("ETag", f'"{name.replace("/", "-")}"')
        self.send_header("X-Repo-Commit", service.MODEL_REVISION)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        return body

    def do_HEAD(self):
        self._headers()

    def do_GET(self):
        self.wfile.write(self._headers())

    def log_message(self, *args):
        pass


@pytest.fixture
def hub(monkeypatch):
    """Point the download process at a server on this computer."""
    monkeypatch.setattr(FakeHub, "requests", [])
    # Not HTTPServer: it looks up this computer's name, which the network guard blocks.
    server = ThreadingTCPServer(("127.0.0.1", 0), FakeHub)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("HF_ENDPOINT", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    monkeypatch.setattr(service, "DOWNLOAD_TIMEOUT_SECONDS", 60)
    yield FakeHub
    server.shutdown()
    server.server_close()


def test_download_process_fetches_exactly_the_needed_files_without_a_token(cache, hub, monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "invented-token")

    REAL_DOWNLOAD_MODEL()

    folder = service._cached_model_dir()
    assert folder == cache / CACHE_FOLDER / "snapshots" / service.MODEL_REVISION
    assert (folder / "model.safetensors").read_text() == "invented model.safetensors"
    assert {name for method, name, _ in hub.requests if method == "GET"} == set(service.MODEL_FILES)
    assert {authorization for *_, authorization in hub.requests} == {None}


def test_refused_download_is_a_clear_error(cache, hub, monkeypatch, caplog):
    monkeypatch.setattr(hub, "status", 404)
    with pytest.raises(service.EmbeddingModelError, match="could not be downloaded"):
        REAL_DOWNLOAD_MODEL()
    assert "Embedding model download failed: " in caplog.text
    assert "unknown error" not in caplog.text  # the kind of error is logged
    assert "127.0.0.1" not in caplog.text


@pytest.fixture
def silent_server(monkeypatch):
    """Accepts connections and never answers: what once blocked every question."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setenv("HF_ENDPOINT", f"http://127.0.0.1:{server.getsockname()[1]}")
        monkeypatch.setenv("HF_HUB_OFFLINE", "0")
        yield server


def test_a_server_that_never_answers_fails_after_one_step_timeout(cache, silent_server, monkeypatch, caplog):
    monkeypatch.setattr(service, "DOWNLOAD_STEP_TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(service, "DOWNLOAD_TIMEOUT_SECONDS", 60)
    started = time.monotonic()
    with pytest.raises(service.EmbeddingModelError, match="could not be downloaded"):
        REAL_DOWNLOAD_MODEL()
    assert time.monotonic() - started < 15
    assert "Embedding model download failed: ReadTimeout" in caplog.text


def test_the_step_timeout_also_replaces_the_librarys_own_longer_one(cache, hub, monkeypatch):
    # The library's first try and its repeat get no answer; its own limit for the repeat is 60 s.
    monkeypatch.setattr(hub, "silent", (2, 3))
    monkeypatch.setattr(service, "DOWNLOAD_STEP_TIMEOUT_SECONDS", 1)
    started = time.monotonic()
    REAL_DOWNLOAD_MODEL()
    assert time.monotonic() - started < 25
    assert service._cached_model_dir() is not None  # it recovered and finished


def test_offline_mode_never_connects(cache, hub, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(service.EmbeddingModelError, match="could not be downloaded"):
        REAL_DOWNLOAD_MODEL()
    assert hub.requests == []


def test_the_overall_limit_stops_the_download_process(cache, silent_server, monkeypatch, caplog):
    processes = []
    real_popen = service.subprocess.Popen

    class RecordedPopen(real_popen):
        def __init__(self, *args, **options):
            super().__init__(*args, **options)
            processes.append(self)

    monkeypatch.setattr(service.subprocess, "Popen", RecordedPopen)
    monkeypatch.setattr(service, "DOWNLOAD_STEP_TIMEOUT_SECONDS", 600)
    monkeypatch.setattr(service, "DOWNLOAD_TIMEOUT_SECONDS", 2)

    started = time.monotonic()
    with pytest.raises(service.EmbeddingModelError, match="took too long"):
        REAL_DOWNLOAD_MODEL()

    assert time.monotonic() - started < 20
    assert [process.poll() is not None for process in processes] == [True]  # nothing keeps running
    assert "download stopped after 2 s" in caplog.text


def test_download_that_cannot_start_is_a_clear_error(cache, monkeypatch):
    monkeypatch.setattr(service.sys, "executable", "/does/not/exist")
    with pytest.raises(service.EmbeddingModelError, match="could not be downloaded"):
        REAL_DOWNLOAD_MODEL()


# --- What users see -------------------------------------------------------------

@pytest.mark.parametrize("path, body", [("/api/ask", {"question": "flood?"}), ("/api/search", {"query": "flood"})])
def test_api_answers_503_with_a_safe_message_when_the_model_is_unavailable(cache, loads, monkeypatch, path, body):
    def fail():
        raise service.EmbeddingModelError("internal detail")

    monkeypatch.setattr(service, "_download_model", fail)

    response = TestClient(app).post(path, json=body)

    assert response.status_code == 503
    assert response.json() == {"detail": KNOWLEDGE_BASE_UNAVAILABLE}
