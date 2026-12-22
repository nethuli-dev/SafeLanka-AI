"""Tests for the isolated retrieval evaluation runner (app/eval/run_retrieval_eval.py).

Nothing here uses production Qdrant, Gemini, the network, a real model or a
real corpus. PDFs are generated in memory and written to temporary
directories, embeddings come from a deterministic fake model, and vectors go
into a real ``QdrantClient(":memory:")``.

pytest's conftest.py imports the application before these tests run, so
``isolate_process()`` (which refuses after such an import) is tested in clean
subprocesses. In-process tests establish the same state the command line
does: the isolation environment, the runner's network guard, the disabled
Qdrant version check and the application's remote client for the decoy URL,
then the runner's own activation swaps in the in-memory client.

Every synthetic text below is neutral filler (no disaster guidance).
"""

import ast
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import types
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from qdrant_client import QdrantClient
from qdrant_client.qdrant_remote import QdrantRemote

from app.api import documents as documents_api
from app.api.ask import AskRequest
from app.database import qdrant_client as qdrant_client_module
from app.eval import run_retrieval_eval as runner
from app.eval.dataset import DatasetValidationError, load_questions
from app.services import embedding_service, pdf_service, retrieval_service, vector_service
from tests import isolation


BACKEND_DIR = Path(__file__).resolve().parents[1]
RUNNER_FILE = BACKEND_DIR / "app" / "eval" / "run_retrieval_eval.py"
SNAPSHOT = runner.EXPECTED_MODEL_SNAPSHOT

PAGES = {
    "alpha.pdf": [
        "Alpha page one mentions copper kettles and brass lanterns.",
        "Alpha page two mentions harbor ropes and canvas sails.",
    ],
    "beta.pdf": ["Beta page one mentions orchard ladders and wicker baskets."],
}
SINHALA_TEXT = "ශ්රී ලංකාව"  # from tests/test_eval_dataset.py (a place name)
NOTE = "private reviewer note zebra"

QUESTION_TEXTS = {
    "q-c": "Which page mentions copper kettles?",
    "q-a": "Where are orchard ladders mentioned?",
    "q-b": "What is the price of moon cheese?",
    "q-si": f"{SINHALA_TEXT}?",
}
EVIDENCE = {"q-c": "copper kettles and brass lanterns", "q-a": "orchard ladders", "q-si": "harbor ropes"}

# Text that must never reach a report or the console.
PRIVATE_TEXTS = (
    *QUESTION_TEXTS.values(),
    *EVIDENCE.values(),
    NOTE,
    *(text for pages in PAGES.values() for text in pages),
    "copper", "kettles", "orchard", "moon cheese", "harbor",
)


# --- Builders -------------------------------------------------------------------------

def make_pdf(pages) -> bytes:
    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data


def write_corpus(directory: Path, pages=PAGES) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name, texts in pages.items():
        (directory / name).write_bytes(make_pdf(texts))
    return directory


def record(question_id, *, answerable=True, relevant=None, language="en", question_type=None,
           category="general_preparedness", review=None, question=None):
    if question_type is None:
        question_type = "unanswerable" if not answerable else ("english_preparedness" if language == "en" else "sinhala")
    return {
        "id": question_id,
        "question": question if question is not None else QUESTION_TEXTS[question_id],
        "language": language,
        "category": category,
        "question_type": question_type,
        "answerable": answerable,
        "relevant": relevant if relevant is not None else [],
        "translation_review": review or ("not_applicable" if language == "en" else "needs_native_review"),
        "notes": NOTE,
    }


def evidence(filename, page, quote, grade=2):
    return {"filename": filename, "page": page, "grade": grade, "evidence": quote}


def default_records():
    # Deliberately not in id order: the report must keep file order.
    return [
        record("q-c", relevant=[evidence("alpha.pdf", 1, EVIDENCE["q-c"])]),
        record("q-a", relevant=[evidence("beta.pdf", 1, EVIDENCE["q-a"])], question_type="exact_name"),
        record("q-b", answerable=False, category="out_of_scope"),
        record("q-si", language="si", relevant=[evidence("alpha.pdf", 2, EVIDENCE["q-si"])]),
    ]


def write_dataset(path: Path, records) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    return path


def build_hf_cache(root: Path, *, refs=SNAPSHOT, snapshots=(SNAPSHOT,), files=runner.REQUIRED_MODEL_FILES) -> Path:
    repo = root / "models--intfloat--multilingual-e5-small"
    for name in snapshots:
        folder = repo / "snapshots" / name
        folder.mkdir(parents=True)
        for file_name in files:
            (folder / file_name).write_text("{}")
    if refs is not None:
        (repo / "refs").mkdir(parents=True)
        (repo / "refs" / "main").write_text(refs)
    return root


def _fake_vector(text: str, dimension: int) -> np.ndarray:
    for prefix in ("query: ", "passage: "):
        if text.startswith(prefix):
            text = text[len(prefix):]
    vector = np.zeros(dimension)
    vector[0] = 0.01
    for word in re.findall(r"[a-z]+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % dimension] += 1.0
    return vector / np.linalg.norm(vector)


class FakeModel:
    """Deterministic bag-of-words embeddings, shaped like SentenceTransformer.encode output."""

    def __init__(self, dimension=384):
        self.dimension = dimension

    def encode(self, texts, normalize_embeddings=True):
        return np.array([_fake_vector(text, self.dimension) for text in texts])


# --- Fixtures -------------------------------------------------------------------------

@pytest.fixture
def prepared(monkeypatch):
    """What isolate_process() establishes before activation, inside pytest."""
    for name, value in runner.ISOLATION_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(runner, "_STATE", None)
    monkeypatch.setattr(runner, "_NETWORK_ATTEMPTS", [])
    runner.install_network_guard(monkeypatch.setattr)
    monkeypatch.setattr(QdrantRemote, "_check_compatibility", runner._NO_COMPATIBILITY_CHECK)
    # The application's shared client as created on import: remote, for the decoy URL.
    original = QdrantClient(url=runner.DECOY_QDRANT_URL, timeout=10)
    monkeypatch.setattr(qdrant_client_module, "client", original)
    monkeypatch.setattr(vector_service, "client", original)
    yield original
    if not original._client._closed:
        original.close()


@pytest.fixture
def isolated(prepared):
    state = runner._activate_memory_client()
    yield state
    if not state.closed:
        state.client.close()


@pytest.fixture
def fake_model(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(embedding_service, "get_embedding_model", lambda: model)
    return model


class Harness:
    def __init__(self, base: Path, monkeypatch):
        self.base = base
        self.monkeypatch = monkeypatch
        self.corpus = write_corpus(base / "eval" / "corpus")
        self.dataset = write_dataset(base / "eval" / "questions.jsonl", default_records())
        self.reports = base / "eval" / "reports"
        self.cache = build_hf_cache(base.parent / "hf-cache")
        self.calls = []
        self.echoed = []
        monkeypatch.setattr(runner, "_model_cache_dir", lambda: str(self.cache))
        real = retrieval_service.retrieve_chunks

        def spy(question, top_k=5, min_score=None):
            self.calls.append((question, top_k, min_score))
            return real(question, top_k=top_k, min_score=min_score)

        monkeypatch.setattr(retrieval_service, "retrieve_chunks", spy)

    def options(self, **changes):
        values = dict(
            dataset=self.dataset, corpus=self.corpus, reports_dir=self.reports,
            base_dir=self.base, repo_dir=self.base, warmup_queries=2,
        )
        values.update(changes)
        return runner.EvaluationOptions(**values)

    def run(self, **changes):
        return runner.run_evaluation(self.options(**changes), echo=self.echoed.append)


@pytest.fixture
def harness(isolated, fake_model, tmp_path, monkeypatch):
    base = tmp_path / "backend"
    base.mkdir()
    # A Git repository ceiling, so the temporary directory is never inside another repository.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return Harness(base, monkeypatch)


# --- Clean-process (subprocess) tests ---------------------------------------------------------

CHILD_PRELUDE = r"""
import json, os, socket, sys
sys.path.insert(0, BACKEND)
RECORD = {}

class _Recorder:
    # Records the isolation state when each watched module is first imported.
    WATCHED = ("qdrant_client", "app.database.qdrant_client", "app.main")

    def find_spec(self, name, path=None, target=None):
        if name in self.WATCHED and name not in RECORD and "app.eval.run_retrieval_eval" in sys.modules:
            r = sys.modules["app.eval.run_retrieval_eval"]
            RECORD[name] = {
                "env": all(os.environ.get(k) == v for k, v in r.ISOLATION_ENVIRONMENT.items()),
                "guard": r.network_guard_installed(),
                "compat_disabled": r._compatibility_check_disabled(),
            }
        return None

sys.meta_path.insert(0, _Recorder())
"""


def run_child(code: str, tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    """Run ``code`` in a fresh interpreter (-I: no user site, no PYTHON* variables)."""
    environment = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "LC_ALL": "C.UTF-8"}
    source = f"BACKEND = {str(BACKEND_DIR)!r}\n" + CHILD_PRELUDE + code
    return subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", source, *args],
        cwd=tmp_path, env=environment, capture_output=True, text=True, timeout=180,
    )


def child_json(completed: subprocess.CompletedProcess) -> dict:
    assert completed.returncode == 0, completed.stderr[-3000:]
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_importing_the_runner_loads_no_application_service_qdrant_hf_or_model(tmp_path):
    completed = run_child(r"""
import app.eval.run_retrieval_eval as r
heavy = ("qdrant_client", "huggingface_hub", "sentence_transformers", "transformers", "torch",
         "fastapi", "starlette", "pymupdf", "numpy", "dotenv", "google", "httpx", "httpx2")
loaded = sorted(m for m in sys.modules if m.split(".")[0] in heavy or (m.startswith("app.") and m not in r._SAFE_APP_MODULES))
print(json.dumps({
    "loaded": loaded,
    "unsafe": r._unsafe_loaded_modules(),
    "env_untouched": all(k not in os.environ for k in r.ISOLATION_ENVIRONMENT),
    "guard_installed": r.network_guard_installed(),
    "state": r._STATE is None,
}))
""", tmp_path)
    result = child_json(completed)
    assert result == {"loaded": [], "unsafe": [], "env_untouched": True, "guard_installed": False, "state": True}


def test_runner_module_imports_only_the_standard_library_and_pure_eval_modules():
    tree = ast.parse(RUNNER_FILE.read_text(encoding="utf-8"))
    top_level = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_level.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            top_level.add(node.module)
    assert top_level == {
        "__future__", "argparse", "hashlib", "inspect", "os", "re", "socket", "subprocess", "sys", "time",
        "unicodedata", "dataclasses", "datetime", "pathlib", "types",
        "app.eval.dataset", "app.eval.metrics", "app.eval.report",
    }


def test_clean_process_isolation_end_to_end(tmp_path):
    completed = run_child(r"""
import urllib.request
import app.eval.run_retrieval_eval as r
r.isolate_process()
import httpx, httpx2
from qdrant_client import QdrantClient
from app.database import qdrant_client as q
from app.services import vector_service as v
out = {
    "record": RECORD,
    "same_client": q.client is v.client is r._STATE.client,
    "backend": type(q.client._client).__name__,
    "location": q.client._client.location,
    "url_is_decoy": q.get_qdrant_url() == r.DECOY_QDRANT_URL,
    "env": all(os.environ.get(k) == val for k, val in r.ISOLATION_ENVIRONMENT.items()),
    "foreign": r._foreign_qdrant_references(r._STATE.client),
    "attempts_before": list(r._NETWORK_ATTEMPTS),
}
r._verify_isolation()
out["memory_search"] = v.search_similar_chunks([0.1] * 384, 3)

def attempt(fn):
    try:
        fn()
        return "NOT BLOCKED"
    except r.NetworkAccessBlocked:
        return "blocked"
    except Exception as error:
        return "other " + type(error).__name__

def swallowed():
    try:
        socket.create_connection(("127.0.0.1", 6333), timeout=1)
    except Exception:
        return "swallowed"

def udp():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(b"x", ("127.0.0.1", 9))

def unix():
    # A path that does not exist: without the guard this fails with FileNotFoundError.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect("/nonexistent-safelanka-eval/service.sock")

import asyncio
asyncio.run(asyncio.sleep(0))  # the event loop's socket pair still works
out["asyncio_attempts"] = len(r._NETWORK_ATTEMPTS)

out["blocked"] = {
    "tcp": attempt(lambda: socket.create_connection(("127.0.0.1", 9), timeout=1)),
    "production_port": attempt(lambda: socket.create_connection(("127.0.0.1", 6333), timeout=1)),
    "dns": attempt(lambda: socket.getaddrinfo("example.com", 443)),
    "udp": attempt(udp),
    "unix_socket": attempt(unix),
    "urllib": attempt(lambda: urllib.request.urlopen("http://127.0.0.1:9/", timeout=1)),
    "httpx": attempt(lambda: httpx.get("http://127.0.0.1:9/")),
    "httpx2": attempt(lambda: httpx2.get("http://127.0.0.1:9/")),
    "qdrant_decoy": attempt(lambda: QdrantClient(url=r.DECOY_QDRANT_URL, check_compatibility=False).get_collections()),
    "except_exception": attempt(swallowed),
}
out["attempts_after"] = len(r._NETWORK_ATTEMPTS)
try:
    r._verify_isolation()
    out["refused_after_attempt"] = False
except r.IsolationError:
    out["refused_after_attempt"] = True
try:
    r.isolate_process()
    out["second_isolation"] = "allowed"
except r.IsolationError:
    out["second_isolation"] = "refused"
print(json.dumps(out))
""", tmp_path)
    result = child_json(completed)
    watched = {"env": True, "guard": True}
    # Environment and guard were in place before qdrant_client was first imported...
    assert {k: result["record"]["qdrant_client"][k] for k in watched} == watched
    # ...and the version check was disabled before the application created its client.
    for module in ("app.main", "app.database.qdrant_client"):
        assert result["record"][module] == {"env": True, "guard": True, "compat_disabled": True}
    assert result["same_client"] is True
    assert (result["backend"], result["location"]) == ("QdrantLocal", ":memory:")
    assert result["url_is_decoy"] is True and result["env"] is True  # backend/.env changed nothing
    assert result["foreign"] == [] and result["attempts_before"] == []
    assert result["asyncio_attempts"] == 0
    assert result["memory_search"] == {"collection_exists": False, "results": []}
    assert result["blocked"] == dict.fromkeys(result["blocked"], "blocked")
    assert result["attempts_after"] >= len(result["blocked"])
    assert result["refused_after_attempt"] is True
    assert result["second_isolation"] == "refused"


@pytest.mark.parametrize("preimported", ["qdrant_client", "app.services.text_cleaner"])
def test_isolation_refuses_when_modules_were_imported_first(tmp_path, preimported):
    completed = run_child(f"""
import importlib
importlib.import_module({preimported!r})
import app.eval.run_retrieval_eval as r
try:
    r.isolate_process()
    outcome = "allowed"
except r.IsolationError as error:
    outcome = str(error)
code = r.main([])
print(json.dumps({{
    "outcome": outcome,
    "main": code,
    "app_imported": "app.database.qdrant_client" in sys.modules or "app.main" in sys.modules,
    "env_untouched": all(k not in os.environ for k in r.ISOLATION_ENVIRONMENT),
    "guard_installed": r.network_guard_installed(),
    "state": r._STATE is None,
}}))
""", tmp_path)
    result = child_json(completed)
    assert preimported in result["outcome"] and "fresh process" in result["outcome"]
    assert result["main"] == 3
    assert "Isolation refused" in completed.stderr
    # Refused before changing anything: no app import, no environment change, no remote fallback.
    assert result == {**result, "app_imported": False, "env_untouched": True, "guard_installed": False, "state": True}


def test_clean_process_full_evaluation_writes_a_private_report(tmp_path):
    work = tmp_path / "work"
    base = work / "backend"
    write_corpus(base / "eval" / "corpus")
    write_dataset(base / "eval" / "questions.jsonl", default_records())
    build_hf_cache(work / "hf-cache")
    completed = run_child(r"""
import hashlib, re
import app.eval.run_retrieval_eval as r
r.isolate_process()
from pathlib import Path
import numpy as np
from app.services import embedding_service
work = Path(sys.argv[1])
base = work / "backend"

def vector(text):
    text = text.split(": ", 1)[1]
    x = np.zeros(384)
    x[0] = 0.01
    for word in re.findall(r"[a-z]+", text.lower()):
        x[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 384] += 1
    return x / np.linalg.norm(x)

class Model:
    def encode(self, texts, normalize_embeddings=True):
        return np.array([vector(t) for t in texts])

model = Model()
embedding_service.get_embedding_model = lambda: model
r._model_cache_dir = lambda: str(work / "hf-cache")
options = r.EvaluationOptions(
    dataset=base / "eval" / "questions.jsonl", corpus=base / "eval" / "corpus",
    reports_dir=base / "eval" / "reports", base_dir=base, repo_dir=work,
)
outcome = r.run_evaluation(options)
for line in r.format_summary(outcome):
    print(line)
print(json.dumps({
    "path": str(outcome.report_path),
    "attempts": r._NETWORK_ATTEMPTS,
    "closed": r._STATE.closed and r._STATE.client._client.closed,
}))
""", tmp_path, str(work))
    result = child_json(completed)
    report_path = Path(result["path"])
    assert result["attempts"] == [] and result["closed"] is True
    assert report_path.parent == base / "eval" / "reports"
    assert re.fullmatch(r"retrieval-eval-\d{8}T\d{6}Z\.json", report_path.name)
    data = report_path.read_bytes()
    assert data.isascii()
    report = json.loads(data)
    assert [q["id"] for q in report["questions"]] == ["q-c", "q-a", "q-b"]
    assert report["configuration"]["qdrant_mode"] == "local_memory"
    for text in PRIVATE_TEXTS:
        assert text not in data.decode("ascii")
        assert text not in completed.stdout and text not in completed.stderr


# --- Network guard -------------------------------------------------------------------------------

@pytest.fixture
def guard(monkeypatch):
    monkeypatch.setattr(runner, "_NETWORK_ATTEMPTS", [])
    runner.install_network_guard(monkeypatch.setattr)
    return runner._NETWORK_ATTEMPTS


def test_network_guard_blocks_tcp_and_connect_ex(guard):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.connect(("127.0.0.1", 9))
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.connect_ex(("127.0.0.1", 6333))
    with pytest.raises(runner.NetworkAccessBlocked):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    assert len(guard) == 3


def test_network_guard_blocks_udp_without_connect(guard):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.sendto(b"x", ("127.0.0.1", 9))
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.sendto(b"x", 0, ("127.0.0.1", 9))
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.sendmsg([b"x"], [], 0, ("127.0.0.1", 9))
    assert len(guard) == 3


@pytest.mark.parametrize("lookup", ["getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"])
def test_network_guard_blocks_host_name_lookups(guard, lookup):
    with pytest.raises(runner.NetworkAccessBlocked):
        getattr(socket, lookup)("example.com")
    assert guard == ["resolve 'example.com'"]


def test_network_guard_blocks_reverse_lookups(guard):
    with pytest.raises(runner.NetworkAccessBlocked):
        socket.getnameinfo(("127.0.0.1", 80), 0)


def test_network_guard_cannot_be_swallowed_by_except_exception(guard):
    assert not issubclass(runner.NetworkAccessBlocked, Exception)
    with pytest.raises(runner.NetworkAccessBlocked):
        try:
            socket.create_connection(("127.0.0.1", 9))
        except Exception:  # what the application's handlers catch
            pytest.fail("the guard's exception was caught by 'except Exception'")


def test_network_guard_allows_socket_pairs_and_asyncio(guard):
    import asyncio

    first, second = socket.socketpair()
    with first, second:
        first.sendall(b"ping")
        assert second.recv(4) == b"ping"
    asyncio.run(asyncio.sleep(0))  # the event loop's self-pipe is a Unix socket pair
    assert guard == []


UNIX_PATH = "/nonexistent-safelanka-eval/service.sock"  # never created; FileNotFoundError without the guard


def test_network_guard_blocks_unix_socket_connections(guard):
    # A Unix socket can reach local services such as the Docker API.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.connect(UNIX_PATH)
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.connect_ex(UNIX_PATH)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.sendto(b"x", UNIX_PATH)
        with pytest.raises(runner.NetworkAccessBlocked):
            sock.sendmsg([b"x"], [], 0, UNIX_PATH)
    assert guard == [f"{action} {UNIX_PATH!r}" for action in
                     ("connect to", "connect to", "send to", "send a message to")]


def test_unguarded_unix_connect_would_reach_the_operating_system():
    # Control for the test above: the same call without the guard is a real OS call.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        with pytest.raises(FileNotFoundError):
            sock.connect(UNIX_PATH)


def test_install_network_guard_reports_success(guard):
    assert runner.network_guard_installed() is True


# --- Qdrant compatibility check ------------------------------------------------------------------

def _remote_class(attribute=None):
    namespace = {} if attribute is None else {"_check_compatibility": attribute}
    return type("FakeRemote", (), namespace)


def test_compatibility_check_is_replaced_with_a_no_op():
    def check(rest_uri, rest_headers, auth, timeout):
        raise AssertionError("must not run")

    fake = _remote_class(staticmethod(check))
    runner.disable_qdrant_compatibility_check(fake)
    assert vars(fake)["_check_compatibility"] is runner._NO_COMPATIBILITY_CHECK
    assert fake._check_compatibility("http://127.0.0.1:9", {}, None, 10) is None
    runner.disable_qdrant_compatibility_check(fake)  # already disabled: unchanged
    assert vars(fake)["_check_compatibility"] is runner._NO_COMPATIBILITY_CHECK


@pytest.mark.parametrize("attribute", [
    None,                                                          # removed in a new version
    lambda rest_uri, rest_headers, auth, timeout: None,            # no longer a staticmethod
    staticmethod(lambda rest_uri, headers, auth, timeout: None),   # renamed parameter
    staticmethod(lambda rest_uri, rest_headers, auth: None),       # fewer parameters
])
def test_compatibility_check_with_an_unexpected_interface_is_refused(attribute):
    fake = _remote_class(attribute)
    with pytest.raises(runner.IsolationError, match="_check_compatibility"):
        runner.disable_qdrant_compatibility_check(fake)
    assert vars(fake).get("_check_compatibility") is not runner._NO_COMPATIBILITY_CHECK


# --- Activation and re-verification ---------------------------------------------------------------

def test_activation_swaps_both_references_for_one_in_memory_client(isolated, prepared):
    from qdrant_client.local.qdrant_local import QdrantLocal

    assert vector_service.client is qdrant_client_module.client is isolated.client
    assert type(isolated.client._client) is QdrantLocal and isolated.client._client.location == ":memory:"
    assert prepared._client._closed is True              # the original remote client is closed
    assert qdrant_client_module.get_qdrant_url() == runner.DECOY_QDRANT_URL
    assert runner._foreign_qdrant_references(isolated.client) == []
    assert runner._verify_isolation() is isolated
    assert runner._NETWORK_ATTEMPTS == []


def test_run_evaluation_refuses_without_isolation(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "_STATE", None)
    with pytest.raises(runner.IsolationError, match="has not been established"):
        runner.run_evaluation(runner.EvaluationOptions(reports_dir=tmp_path))


def _break_environment(monkeypatch, state):
    monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")


def _break_gemini(monkeypatch, state):
    monkeypatch.setenv("GEMINI_API_KEY", "restored-by-dotenv")


def _remove_guard(monkeypatch, state):
    monkeypatch.setattr(socket.socket, "connect", isolation.guarded_connect)


def _restore_compatibility_check(monkeypatch, state):
    monkeypatch.setattr(QdrantRemote, "_check_compatibility", staticmethod(isolation.no_qdrant_compatibility_check))


def _other_memory_client(monkeypatch, state):
    other = QdrantClient(":memory:")
    monkeypatch.setattr(vector_service, "client", other)
    monkeypatch.setattr(qdrant_client_module, "client", other)


def _split_references(monkeypatch, state):
    monkeypatch.setattr(vector_service, "client", QdrantClient(":memory:"))


def _non_client_references(monkeypatch, state):
    # Not a QdrantClient, so only the identity check (not the client scan) can catch it.
    stand_in = types.SimpleNamespace(collection_exists=lambda name: False)
    monkeypatch.setattr(vector_service, "client", stand_in)
    monkeypatch.setattr(qdrant_client_module, "client", stand_in)


def _extra_reference(monkeypatch, state):
    monkeypatch.setattr(vector_service, "spare_client", QdrantClient(":memory:"), raising=False)


def _recorded_attempt(monkeypatch, state):
    runner._NETWORK_ATTEMPTS.append("connect to ('127.0.0.1', 6333)")


def _closed_client(monkeypatch, state):
    state.client.close()


@pytest.mark.parametrize("breakage", [
    _break_environment, _break_gemini, _remove_guard, _restore_compatibility_check,
    _other_memory_client, _split_references, _non_client_references, _extra_reference, _recorded_attempt, _closed_client,
])
def test_broken_isolation_is_refused_before_evaluation(isolated, monkeypatch, tmp_path, breakage):
    breakage(monkeypatch, isolated)
    with pytest.raises(runner.IsolationError):
        runner._verify_isolation()
    with pytest.raises(runner.IsolationError):
        runner.run_evaluation(runner.EvaluationOptions(reports_dir=tmp_path / "reports"))
    assert not (tmp_path / "reports").exists()


def test_activation_refuses_a_client_for_another_url(prepared, monkeypatch):
    production_like = QdrantClient(url="http://localhost:6333", timeout=10)
    monkeypatch.setattr(qdrant_client_module, "client", production_like)
    monkeypatch.setattr(vector_service, "client", production_like)
    with pytest.raises(runner.IsolationError, match="decoy"):
        runner._activate_memory_client()
    # No fallback: nothing was swapped and no state exists.
    assert vector_service.client is production_like and runner._STATE is None
    production_like.close()


def test_activation_refuses_split_references(prepared, monkeypatch):
    monkeypatch.setattr(vector_service, "client", QdrantClient(":memory:"))
    with pytest.raises(runner.IsolationError, match="shared client"):
        runner._activate_memory_client()
    assert qdrant_client_module.client is prepared and runner._STATE is None


def test_activation_refuses_a_non_remote_shared_client(prepared, monkeypatch):
    memory = QdrantClient(":memory:")
    monkeypatch.setattr(qdrant_client_module, "client", memory)
    monkeypatch.setattr(vector_service, "client", memory)
    with pytest.raises(runner.IsolationError, match="expected remote client"):
        runner._activate_memory_client()


class _FakeChannel:
    def close(self):
        pass


@pytest.mark.parametrize("attribute, value", [
    ("_prefer_grpc", True),
    ("_grpc_channel_pool", [_FakeChannel()]),
])
def test_activation_refuses_a_client_that_could_use_grpc(prepared, monkeypatch, attribute, value):
    # gRPC bypasses the network guard and defaults to the port production Qdrant publishes.
    monkeypatch.setattr(prepared._client, attribute, value)
    with pytest.raises(runner.IsolationError, match="REST-only"):
        runner._activate_memory_client()
    assert qdrant_client_module.client is vector_service.client is prepared and runner._STATE is None


def test_activation_accepts_the_application_client_as_rest_only(prepared):
    remote = prepared._client
    assert remote._prefer_grpc is False and remote._grpc_channel_pool == []


def test_activation_refuses_after_a_network_attempt(prepared):
    runner._NETWORK_ATTEMPTS.append("resolve 'example.com'")
    with pytest.raises(runner.IsolationError, match="may have been used"):
        runner._activate_memory_client()
    assert vector_service.client is prepared


def test_activation_refuses_without_the_isolation_environment(prepared, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    with pytest.raises(runner.IsolationError, match="HF_HUB_OFFLINE"):
        runner._activate_memory_client()
    assert vector_service.client is prepared


def test_activation_happens_once_per_process(isolated):
    with pytest.raises(runner.IsolationError, match="already"):
        runner._activate_memory_client()


def test_main_refuses_in_a_process_that_already_imported_the_application(monkeypatch, capsys):
    monkeypatch.setattr(runner, "_STATE", None)
    before = {name: os.environ.get(name) for name in runner.ISOLATION_ENVIRONMENT}
    connect = socket.socket.connect
    assert runner.main(["--warmup-queries", "1"]) == 3
    assert "Isolation refused" in capsys.readouterr().err
    assert {name: os.environ.get(name) for name in runner.ISOLATION_ENVIRONMENT} == before
    assert socket.socket.connect is connect and runner._STATE is None


# --- Model snapshot ----------------------------------------------------------------------------------

@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")


def test_snapshot_check_accepts_the_expected_cached_snapshot(offline, tmp_path):
    assert runner.verify_model_snapshot(str(build_hf_cache(tmp_path))) == SNAPSHOT


def test_missing_snapshot_fails_clearly_without_downloading(offline, tmp_path):
    with pytest.raises(runner.ModelSnapshotError, match="never downloads"):
        runner.verify_model_snapshot(str(tmp_path))


def test_refs_main_pointing_elsewhere_is_refused(offline, tmp_path):
    other = "a" * 40
    with pytest.raises(runner.ModelSnapshotError, match="not the expected"):
        runner.verify_model_snapshot(str(build_hf_cache(tmp_path, refs=other, snapshots=(SNAPSHOT, other))))


def test_refs_main_naming_a_missing_snapshot_is_refused(offline, tmp_path):
    with pytest.raises(runner.ModelSnapshotError, match="not in the local Hugging Face cache"):
        runner.verify_model_snapshot(str(build_hf_cache(tmp_path, refs="b" * 40)))


def test_snapshot_folder_must_be_the_expected_one(offline, tmp_path, monkeypatch):
    import huggingface_hub

    other = "c" * 40
    cache = build_hf_cache(tmp_path, snapshots=(SNAPSHOT, other))  # refs/main names the expected snapshot
    folder = cache / "models--intfloat--multilingual-e5-small" / "snapshots" / other
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda *args, **kwargs: str(folder))
    with pytest.raises(runner.ModelSnapshotError, match=f"is '{other}', not the expected"):
        runner.verify_model_snapshot(str(cache))


def test_incomplete_snapshot_is_refused(offline, tmp_path):
    cache = build_hf_cache(tmp_path, files=("modules.json", "config.json"))
    with pytest.raises(runner.ModelSnapshotError, match="model.safetensors"):
        runner.verify_model_snapshot(str(cache))


def test_snapshot_check_requires_offline_mode(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    with pytest.raises(runner.IsolationError, match="HF_HUB_OFFLINE"):
        runner.verify_model_snapshot(str(build_hf_cache(tmp_path)))


def test_model_name_and_dimension_are_checked(isolated, monkeypatch):
    monkeypatch.setattr(embedding_service, "get_embedding_model", lambda: FakeModel(383))
    with pytest.raises(runner.EvaluationError, match="383-dimensional"):
        runner.load_embedding_model()
    monkeypatch.setattr(embedding_service, "MODEL_NAME", "some/other-model")
    with pytest.raises(runner.EvaluationError, match="not the expected"):
        runner.load_embedding_model()


# --- Dataset ---------------------------------------------------------------------------------------------

def test_dataset_is_loaded_with_its_hash_and_relative_path(tmp_path):
    path = write_dataset(tmp_path / "eval" / "questions.jsonl", default_records())
    loaded = runner.load_dataset(path, include_unreviewed=False, base_dir=tmp_path)
    assert loaded.relative_path == "eval/questions.jsonl"
    assert loaded.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert [q.id for q in loaded.dataset.questions] == ["q-c", "q-a", "q-b"]
    assert [q.id for q in loaded.dataset.excluded] == ["q-si"]   # unreviewed Sinhala excluded by default
    included = runner.load_dataset(path, include_unreviewed=True, base_dir=tmp_path)
    assert [q.id for q in included.dataset.questions] == ["q-c", "q-a", "q-b", "q-si"]


def test_dataset_change_during_loading_is_detected(tmp_path, monkeypatch):
    path = write_dataset(tmp_path / "questions.jsonl", default_records())

    def load_then_change(*args, **kwargs):
        dataset = load_questions(*args, **kwargs)
        with open(path, "ab") as handle:
            handle.write(b" ")
        return dataset

    monkeypatch.setattr(runner, "load_questions", load_then_change)
    with pytest.raises(runner.EvaluationError, match="changed while it was being loaded"):
        runner.load_dataset(path, include_unreviewed=False, base_dir=tmp_path)


def test_dataset_outside_the_backend_directory_or_missing_is_refused(tmp_path):
    outside = write_dataset(tmp_path / "outside.jsonl", default_records())
    with pytest.raises(runner.EvaluationError, match="inside the backend directory"):
        runner.load_dataset(outside, include_unreviewed=False, base_dir=tmp_path / "backend")
    with pytest.raises(runner.EvaluationError, match="does not exist"):
        runner.load_dataset(tmp_path / "missing.jsonl", include_unreviewed=False, base_dir=tmp_path)


def test_invalid_dataset_is_reported_by_the_existing_validator(tmp_path):
    path = write_dataset(tmp_path / "questions.jsonl", [record("q-c", relevant=[])])
    with pytest.raises(DatasetValidationError):
        runner.load_dataset(path, include_unreviewed=False, base_dir=tmp_path)


# --- Corpus ------------------------------------------------------------------------------------------------

def test_corpus_uses_the_application_extraction_cleaning_and_chunking(tmp_path):
    from app.services.chunking_service import create_chunks
    from app.services.text_cleaner import clean_text

    corpus = write_corpus(tmp_path / "corpus")
    (corpus / ".DS_Store").write_bytes(b"\x00")  # Finder metadata is ignored
    loaded = runner.load_corpus(corpus, base_dir=tmp_path)
    assert [d.filename for d in loaded] == ["alpha.pdf", "beta.pdf"]
    for document in loaded:
        data = (corpus / document.filename).read_bytes()
        pages = pdf_service.extract_pdf_pages(data)["pages"]
        cleaned = [{"page_number": p["page_number"], "text": clean_text(p["text"])} for p in pages]
        assert document.data == data and document.sha256 == hashlib.sha256(data).hexdigest()
        assert document.page_count == len(pages)
        assert document.page_texts == tuple(p["text"] for p in cleaned)
        assert document.chunk_count == len(create_chunks(cleaned))
        assert "copper" not in repr(document)  # text is kept out of the repr


def test_empty_or_missing_corpus_is_refused(tmp_path):
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty" / ".DS_Store").write_bytes(b"")
    with pytest.raises(runner.EvaluationError, match="no PDF files"):
        runner.load_corpus(tmp_path / "empty", base_dir=tmp_path)
    with pytest.raises(runner.EvaluationError, match="does not exist"):
        runner.load_corpus(tmp_path / "missing", base_dir=tmp_path)


def test_symlinked_corpus_directory_is_refused(tmp_path):
    write_corpus(tmp_path / "real")
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    with pytest.raises(runner.EvaluationError, match="symbolic link"):
        runner.load_corpus(tmp_path / "link", base_dir=tmp_path)


@pytest.mark.parametrize("make, message", [
    (lambda c: (c / "notes.txt").write_text("x"), "is not a PDF"),
    (lambda c: (c / ".hidden.pdf").write_bytes(make_pdf(["x"])), "hidden file"),
    (lambda c: (c / "folder.pdf").mkdir(), "not a regular file"),
    (lambda c: (c / "link.pdf").symlink_to(c / "alpha.pdf"), "symbolic link"),
    (lambda c: (c / "copy.pdf").write_bytes((c / "alpha.pdf").read_bytes()), "same content as 'alpha.pdf'"),
    (lambda c: (c / "fake.pdf").write_bytes(b"not a pdf"), "no PDF signature"),
    (lambda c: (c / "broken.pdf").write_bytes(b"%PDF-1.7 broken"), "Unable to read this PDF"),
    (lambda c: (c / "blank.pdf").write_bytes(make_pdf([""])), "no selectable text"),
    (lambda c: (c / " padded.pdf").write_bytes(make_pdf(["x"])), "whitespace"),
])
def test_invalid_corpus_entries_are_refused(tmp_path, make, message):
    corpus = write_corpus(tmp_path / "corpus")
    make(corpus)
    with pytest.raises(runner.EvaluationError, match=re.escape(message)):
        runner.load_corpus(corpus, base_dir=tmp_path)


def test_corpus_files_over_the_upload_limits_are_refused(tmp_path, monkeypatch):
    corpus = write_corpus(tmp_path / "corpus")
    monkeypatch.setattr(pdf_service, "MAX_PDF_PAGES", 1)
    with pytest.raises(runner.EvaluationError, match="maximum of 1 pages"):
        runner.load_corpus(corpus, base_dir=tmp_path)
    monkeypatch.setattr(documents_api, "MAX_FILE_SIZE", 100)
    with pytest.raises(runner.EvaluationError, match="larger than the upload limit"):
        runner.load_corpus(corpus, base_dir=tmp_path)


def test_uppercase_pdf_extension_is_accepted_like_the_upload_route(tmp_path):
    corpus = write_corpus(tmp_path / "corpus", {"GUIDE.PDF": ["Gamma page one."]})
    assert [d.filename for d in runner.load_corpus(corpus, base_dir=tmp_path)] == ["GUIDE.PDF"]


def test_ambiguous_and_unsafe_corpus_names_are_refused():
    nfc, nfd = "caf\u00e9.pdf", "cafe\u0301.pdf"
    problems = runner.check_corpus_names([
        "Guide.pdf", "guide.pdf", nfc, nfd, "back\\slash.pdf", "tab\t.pdf", "rtl\u202efdp.pdf", ".pdf", "ok.pdf",
    ])
    assert len(problems) == 6
    assert "differ only by case" in problems[0] and "differ only by case" in problems[1]
    assert "path separator" in problems[2]
    assert "control characters" in problems[3] and "control characters" in problems[4]
    assert "hidden file" in problems[5]


def test_sinhala_file_names_with_a_zero_width_joiner_are_allowed():
    assert runner.check_corpus_names(["ශ්\u200dරී ලංකාව.pdf"]) == []


# --- Labels and evidence -------------------------------------------------------------------------------------

def _labels_dataset(tmp_path, records):
    path = write_dataset(tmp_path / "questions.jsonl", records)
    return runner.load_dataset(path, include_unreviewed=False, base_dir=tmp_path).dataset


def test_matching_labels_and_quotes_pass(tmp_path):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    runner.validate_labels(_labels_dataset(tmp_path, default_records()), corpus)


@pytest.mark.parametrize("relevant, message", [
    ([evidence("gamma.pdf", 1, "copper")], "'gamma.pdf' is not a corpus PDF"),
    ([evidence("Alpha.pdf", 1, "copper")], "'Alpha.pdf' is not a corpus PDF"),       # no case correction
    ([evidence("beta.pdf", 2, "orchard")], "page 2 does not exist; 'beta.pdf' has 1 pages"),
    ([evidence("alpha.pdf", 1, "harbor ropes")], "the quote was not found on 'alpha.pdf' page 1"),
    ([evidence("alpha.pdf", 1, "Copper kettles")], "the quote was not found"),         # case-sensitive
])
def test_label_and_evidence_mismatches_are_refused(tmp_path, relevant, message):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    dataset = _labels_dataset(tmp_path, [record("q-c", relevant=relevant)])
    with pytest.raises(runner.EvaluationError, match=re.escape(message)) as caught:
        runner.validate_labels(dataset, corpus)
    assert "id 'q-c'" in str(caught.value)
    assert "1 problem)" in str(caught.value)  # a missing page is reported once, not twice
    assert QUESTION_TEXTS["q-c"] not in str(caught.value) and NOTE not in str(caught.value)


def test_excluded_questions_quotes_are_checked_too(tmp_path):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    records = default_records()
    records[3] = record("q-si", language="si", relevant=[evidence("alpha.pdf", 2, "not on the page")])
    dataset = _labels_dataset(tmp_path, records)
    assert "q-si" in [q.id for q in dataset.excluded]
    with pytest.raises(runner.EvaluationError, match="id 'q-si'"):
        runner.validate_labels(dataset, corpus)


# --- Ingestion through the real upload route ------------------------------------------------------------------

def test_ingestion_uses_the_upload_route_and_only_the_in_memory_client(isolated, fake_model, prepared, tmp_path, monkeypatch):
    from app.database.qdrant_client import COLLECTION_NAME

    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    upload_calls = []
    real_store = vector_service.store_document_chunks

    def store(*args):
        upload_calls.append(args[1])
        return real_store(*args)

    monkeypatch.setattr(documents_api, "store_document_chunks", store)
    infos = runner.ingest_corpus(corpus)
    assert upload_calls == ["alpha.pdf", "beta.pdf"]          # stored by the route itself
    assert [(i.filename, i.sha256, i.page_count, i.chunk_count) for i in infos] == [
        (d.filename, d.sha256, d.page_count, d.chunk_count) for d in corpus
    ]
    memory = isolated.client
    assert memory.count(COLLECTION_NAME, exact=True).count == sum(d.chunk_count for d in corpus)
    points, _ = memory.scroll(COLLECTION_NAME, limit=100, with_payload=True)
    assert sorted({p.payload["filename"] for p in points}) == ["alpha.pdf", "beta.pdf"]
    assert prepared._client._closed is True and runner._NETWORK_ATTEMPTS == []


def test_duplicate_upload_is_rejected_by_the_existing_protection(isolated, fake_model, tmp_path):
    from fastapi.testclient import TestClient

    from app.database.qdrant_client import COLLECTION_NAME
    from app.main import app

    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    runner.ingest_corpus(corpus)
    before = isolated.client.count(COLLECTION_NAME, exact=True).count
    with TestClient(app) as client:
        response = client.post("/api/documents/upload", files={"file": ("renamed.pdf", corpus[0].data, "application/pdf")})
    assert response.status_code == 409
    assert isolated.client.count(COLLECTION_NAME, exact=True).count == before
    with pytest.raises(runner.IsolationError, match="not empty"):
        runner.ingest_corpus(corpus)


def test_unexpected_upload_results_are_refused(isolated, fake_model, tmp_path):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    wrong = (replace(corpus[0], chunk_count=corpus[0].chunk_count + 1),)
    with pytest.raises(runner.EvaluationError, match="unexpected stored_vectors, total_chunks"):
        runner.ingest_corpus(wrong)


def test_vectors_missing_from_the_in_memory_store_are_detected(isolated, fake_model, tmp_path, monkeypatch):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    # A store that reports success without storing: the route alone cannot notice.
    monkeypatch.setattr(documents_api, "store_document_chunks", lambda *args: len(args[3]))
    with pytest.raises(runner.EvaluationError, match="holds 0 vectors, not the 3 uploaded"):
        runner.ingest_corpus(corpus)


def test_failed_upload_reports_the_status_and_safe_detail(isolated, fake_model, tmp_path):
    corpus = runner.load_corpus(write_corpus(tmp_path / "corpus"), base_dir=tmp_path)
    broken = (replace(corpus[0], data=b"%PDF-1.7 broken"),)
    with pytest.raises(runner.EvaluationError, match="HTTP 422: Unable to read this PDF document"):
        runner.ingest_corpus(broken)


# --- Full evaluation -------------------------------------------------------------------------------------------

def _report(outcome):
    return json.loads(outcome.report_path.read_bytes())


def test_retrieval_uses_top_k_10_without_a_score_filter(harness):
    harness.run()
    assert harness.calls and {(top_k, min_score) for _, top_k, min_score in harness.calls} == {(10, None)}


def test_warmup_calls_come_first_and_are_excluded(harness):
    outcome = harness.run(warmup_queries=3)
    questions = [text for text, _, _ in harness.calls]
    assert questions[:3] == [runner.WARMUP_QUERY] * 3
    assert questions[3:] == [QUESTION_TEXTS[i] for i in ("q-c", "q-a", "q-b")]
    report = _report(outcome)
    assert report["configuration"]["warmup_queries"] == 3
    assert report["aggregate"]["latency_ms"]["n"] == 3 == len(report["questions"])


def test_zero_warmup_queries_are_allowed(harness):
    outcome = harness.run(warmup_queries=0)
    assert runner.WARMUP_QUERY not in [text for text, _, _ in harness.calls]
    assert _report(outcome)["configuration"]["warmup_queries"] == 0


def test_retrieval_latency_excludes_model_loading(harness, monkeypatch):
    clock = {"offset": 0.0}
    real_counter = runner.time.perf_counter
    monkeypatch.setattr(runner, "time", types.SimpleNamespace(perf_counter=lambda: real_counter() + clock["offset"]))
    model = FakeModel()

    def slow_loader():
        clock["offset"] += 1000.0   # loading "takes" 1000 s
        return model

    monkeypatch.setattr(embedding_service, "get_embedding_model", slow_loader)
    loads = []
    real_load = runner.load_embedding_model

    def load():
        seconds = real_load()
        loads.append(seconds)
        monkeypatch.setattr(embedding_service, "get_embedding_model", lambda: model)  # later calls are cached
        return seconds

    monkeypatch.setattr(runner, "load_embedding_model", load)
    outcome = harness.run()
    assert outcome.model_load_seconds >= 1000.0 and loads == [outcome.model_load_seconds]
    assert all(q["latency_ms"] < 1000.0 for q in _report(outcome)["questions"])


def test_answerable_questions_get_ranking_metrics_and_unanswerable_do_not(harness):
    report = _report(harness.run())
    by_id = {q["id"]: q for q in report["questions"]}
    for question_id in ("q-c", "q-a"):
        assert set(by_id[question_id]["ranking"]) == {
            "recall_at_5", "recall_at_10", "precision_at_5", "reciprocal_rank_at_10", "ndcg_at_5",
        }
    assert by_id["q-c"]["ranking"]["recall_at_10"] == 1.0   # the fake model ranks the labelled page
    assert by_id["q-b"]["ranking"] is None
    assert by_id["q-b"]["duplicates"] is not None and by_id["q-b"]["top1_score"] is not None
    aggregate = report["aggregate"]
    assert aggregate["ranking"]["n"] == 2 and aggregate["duplicates"]["n"] == 3
    assert aggregate["top1_score"]["unanswerable"]["n"] == 1 and aggregate["top1_score"]["answerable"]["n"] == 2
    assert aggregate["exploratory_score_thresholds"]["unanswerable_n"] == 1


def test_dataset_order_is_preserved_and_excluded_questions_are_never_retrieved(harness):
    report = _report(harness.run())
    assert [q["id"] for q in report["questions"]] == ["q-c", "q-a", "q-b"]
    assert QUESTION_TEXTS["q-si"] not in [text for text, _, _ in harness.calls]
    assert report["scope"]["excluded_questions"] == 1
    assert report["dataset"]["summary"]["excluded_unreviewed"] == 1


def test_include_unreviewed_evaluates_provisional_questions(harness):
    report = _report(harness.run(include_unreviewed=True))
    assert [q["id"] for q in report["questions"]] == ["q-c", "q-a", "q-b", "q-si"]
    assert report["questions"][3]["provisional"] is True
    assert report["dataset"]["include_unreviewed"] is True
    assert report["dataset"]["summary"]["accepted_unreviewed"] == 1


def test_report_metadata_comes_from_the_run_and_the_application(harness):
    outcome = harness.run()
    report = _report(outcome)
    configuration = report["configuration"]
    assert configuration == {
        "embedding_model": runner.EXPECTED_MODEL_NAME,
        "model_snapshot": SNAPSHOT,
        "embedding_dimension": 384,
        "chunk_size": 800,
        "chunk_overlap": 120,
        "retrieval_k": 10,
        "metric_depth": 5,
        "production_top_k": AskRequest.model_fields["top_k"].default,
        "min_score": None,
        "qdrant_mode": "local_memory",
        "warmup_queries": 2,
    }
    assert report["dataset"]["path"] == "eval/questions.jsonl"
    assert report["dataset"]["sha256"] == hashlib.sha256(harness.dataset.read_bytes()).hexdigest()
    assert report["corpus"]["documents"] == [
        {"filename": name, "sha256": hashlib.sha256((harness.corpus / name).read_bytes()).hexdigest(),
         "pages": len(PAGES[name]), "chunks": len(PAGES[name])}
        for name in ("alpha.pdf", "beta.pdf")
    ]
    assert report["code"] == {"git_commit": None, "git_branch": None, "git_dirty": None}  # not a repository
    assert any("Git commit is unknown" in warning for warning in report["warnings"])


def test_production_top_k_follows_the_ask_request_default(harness, monkeypatch):
    monkeypatch.setattr(AskRequest.model_fields["top_k"], "default", 3)
    assert _report(harness.run())["configuration"]["production_top_k"] == 3


def test_reports_and_console_output_contain_no_private_text(harness):
    outcome = harness.run(include_unreviewed=True)
    data = outcome.report_path.read_bytes()
    assert data.isascii()
    console = "\n".join(harness.echoed + runner.format_summary(outcome))
    decoded = json.dumps(json.loads(data), ensure_ascii=False)
    for text in PRIVATE_TEXTS:
        assert text not in decoded and text not in console
    assert SINHALA_TEXT not in decoded and SINHALA_TEXT not in console
    assert str(harness.base) not in console   # paths are shown relative to the backend directory
    assert "eval/reports/" in console


def test_summary_lists_counts_metrics_path_warnings_and_limitations(harness):
    outcome = harness.run()
    lines = runner.format_summary(outcome)
    text = "\n".join(lines)
    assert "Questions evaluated: 3 (answerable 2, unanswerable 1)" in text
    assert "excluded unreviewed translations: 1" in text
    assert "Corpus documents: 2 (3 pages, 3 chunks)" in text
    assert "Recall@10 1.0000" in text and "MRR@10" in text
    assert f"Report: eval/reports/{outcome.report_path.name}" in text
    assert "Warnings:" in text and "Limitations:" in text
    assert "Retrieval only: no answers were generated and Gemini was not called." in text


def test_reports_directory_is_created_when_needed(harness):
    assert not harness.reports.exists()
    outcome = harness.run()
    assert harness.reports.is_dir() and outcome.report_path.parent == harness.reports
    assert outcome.report_path.stat().st_mode & 0o777 == 0o600
    assert [p.name for p in harness.reports.iterdir()] == [outcome.report_path.name]  # no temporary files left


def test_default_report_name_uses_the_utc_start_time(harness, monkeypatch):
    monkeypatch.setattr(runner, "_utc_now", lambda: datetime(2026, 12, 22, 18, 30, 0, tzinfo=timezone.utc))
    outcome = harness.run()
    assert outcome.report_path.name == "retrieval-eval-20261222T183000Z.json"
    assert _report(outcome)["generated_at"] == "2026-12-22T18:30:00.000000Z"


def test_custom_output_name_is_written_in_the_reports_directory(harness):
    outcome = harness.run(output=Path("baseline-1.json"))
    assert outcome.report_path == harness.reports / "baseline-1.json"


def test_existing_report_is_refused_before_the_model_loads(harness, monkeypatch):
    harness.reports.mkdir(parents=True)
    existing = harness.reports / "baseline.json"
    existing.write_bytes(b"keep me\n")
    monkeypatch.setattr(runner, "load_embedding_model", lambda: pytest.fail("the model must not load"))
    with pytest.raises(runner.EvaluationError, match="never overwritten"):
        harness.run(output=Path("baseline.json"))
    assert existing.read_bytes() == b"keep me\n" and harness.calls == []


def test_report_created_during_the_run_is_never_overwritten(harness, monkeypatch):
    target = harness.reports / "baseline.json"
    real_warmup = runner.run_warmup

    def warmup_then_collide(count):
        real_warmup(count)
        harness.reports.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"another run\n")

    monkeypatch.setattr(runner, "run_warmup", warmup_then_collide)
    with pytest.raises(runner.EvaluationError, match="never overwritten"):
        harness.run(output=Path("baseline.json"))
    assert target.read_bytes() == b"another run\n"
    assert [p.name for p in harness.reports.iterdir()] == ["baseline.json"]


def test_corpus_change_during_the_run_stops_before_writing(harness, monkeypatch):
    real_warmup = runner.run_warmup

    def warmup_then_modify(count):
        real_warmup(count)
        with open(harness.corpus / "beta.pdf", "ab") as handle:
            handle.write(b"\n%changed")

    monkeypatch.setattr(runner, "run_warmup", warmup_then_modify)
    with pytest.raises(runner.EvaluationError, match="'beta.pdf' changed"):
        harness.run()
    assert not harness.reports.exists()


def test_dataset_change_during_the_run_stops_before_writing(harness, monkeypatch):
    real_warmup = runner.run_warmup

    def warmup_then_modify(count):
        real_warmup(count)
        with open(harness.dataset, "ab") as handle:
            handle.write(b"\n")

    monkeypatch.setattr(runner, "run_warmup", warmup_then_modify)
    with pytest.raises(runner.EvaluationError, match="dataset file changed during the evaluation"):
        harness.run()
    assert not harness.reports.exists()


def test_warmup_query_must_not_be_a_dataset_question(harness):
    write_dataset(harness.dataset, [record("q-c", question=runner.WARMUP_QUERY.upper(),
                                           relevant=[evidence("alpha.pdf", 1, EVIDENCE["q-c"])])])
    with pytest.raises(runner.EvaluationError, match="warm-up query"):
        harness.run()


@pytest.mark.parametrize("warmup", [-1, 101, True, 1.0])
def test_invalid_options_are_refused(harness, warmup):
    with pytest.raises(runner.EvaluationError, match="warmup_queries"):
        harness.run(warmup_queries=warmup)


def test_in_memory_client_is_closed_when_the_evaluation_fails(harness):
    write_dataset(harness.dataset, [record("q-c", relevant=[evidence("missing.pdf", 1, "x")])])
    with pytest.raises(runner.EvaluationError):
        harness.run()
    state = runner._STATE
    assert state.closed is True and state.client._client.closed is True
    # No fallback: the application still points at the closed in-memory client...
    assert vector_service.client is qdrant_client_module.client is state.client
    # ...and the process cannot start another run.
    with pytest.raises(runner.IsolationError, match="closed"):
        harness.run()


def test_in_memory_client_is_closed_when_retrieval_fails(harness, monkeypatch):
    def failing(question, top_k=5, min_score=None):
        raise retrieval_service.RetrievalError(retrieval_service.KNOWLEDGE_BASE_UNAVAILABLE, stage="vector_search")

    monkeypatch.setattr(retrieval_service, "retrieve_chunks", failing)
    with pytest.raises(retrieval_service.RetrievalError):
        harness.run()
    assert runner._STATE.client._client.closed is True and not harness.reports.exists()


def test_in_memory_client_is_closed_after_a_successful_run(harness):
    harness.run()
    assert runner._STATE.closed is True and runner._STATE.client._client.closed is True


# --- Output path --------------------------------------------------------------------------------------------------

START = datetime(2026, 12, 22, 18, 30, 0, tzinfo=timezone.utc)


def test_output_path_default_and_custom_forms(tmp_path, monkeypatch):
    reports = tmp_path / "eval" / "reports"
    resolve = runner.resolve_output_path
    assert resolve(None, reports, START, base_dir=tmp_path) == reports / "retrieval-eval-20261222T183000Z.json"
    assert resolve(Path("run.json"), reports, START, base_dir=tmp_path) == reports / "run.json"
    assert resolve(reports / "abs.json", reports, START, base_dir=tmp_path) == reports / "abs.json"
    monkeypatch.chdir(tmp_path)
    assert resolve(Path("eval/reports/rel.json"), reports, START, base_dir=tmp_path) == reports / "rel.json"
    assert resolve(Path("eval/./reports/../reports/dots.json"), reports, START, base_dir=tmp_path) == reports / "dots.json"
    assert not reports.exists()   # resolving creates nothing


@pytest.mark.parametrize("output, message", [
    ("../outside.json", "only be written directly in"),
    ("eval/outside.json", "only be written directly in"),
    ("eval/reports/sub/nested.json", "only be written directly in"),
    ("/tmp/elsewhere.json", "only be written directly in"),
    ("report.txt", "end with '.json'"),
    ("-dash.json", "end with '.json'"),
    ("spa ce.json", "end with '.json'"),
    ("   ", "must not be empty"),
])
def test_output_paths_outside_the_reports_directory_or_badly_named_are_refused(tmp_path, monkeypatch, output, message):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(runner.EvaluationError, match=re.escape(message)):
        runner.resolve_output_path(Path(output) if output.strip() else output, tmp_path / "eval" / "reports", START,
                                   base_dir=tmp_path)


def test_existing_or_dangling_symlink_report_paths_are_refused(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "kept.json").write_text("{}")
    (reports / "dangling.json").symlink_to(reports / "nowhere.json")
    for name in ("kept.json", "dangling.json"):
        with pytest.raises(runner.EvaluationError):
            runner.resolve_output_path(Path(name), reports, START, base_dir=tmp_path)
    assert (reports / "kept.json").read_text() == "{}"


def test_reports_directory_must_be_a_plain_directory(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "linked").symlink_to(tmp_path / "real", target_is_directory=True)
    (tmp_path / "file").write_text("")
    for reports in (tmp_path / "linked", tmp_path / "file"):
        with pytest.raises(runner.EvaluationError, match="not a plain directory"):
            runner.resolve_output_path(None, reports, START, base_dir=tmp_path)


# --- Git metadata ---------------------------------------------------------------------------------------------------

@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    # Ignore the user's Git configuration (hooks, signing) for the repository built here.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
                       cwd=repo, check=True, capture_output=True, timeout=30)

    git("init", "-q", "-b", "main")
    (repo / "tracked.txt").write_text("one\n")
    git("add", "tracked.txt")
    git("commit", "-q", "-m", "initial")
    return repo, git


def test_untracked_files_such_as_claude_md_do_not_make_the_run_dirty(git_repo):
    repo, _ = git_repo
    (repo / "CLAUDE.md").write_text("local notes\n")
    info = runner.collect_git_metadata(repo)
    assert info.dirty is False and info.branch == "main"
    assert re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", info.commit)


def test_tracked_changes_make_the_run_dirty(git_repo):
    repo, git = git_repo
    (repo / "tracked.txt").write_text("two\n")
    assert runner.collect_git_metadata(repo).dirty is True
    git("checkout", "--", "tracked.txt")
    (repo / "staged.txt").write_text("new\n")
    git("add", "staged.txt")
    assert runner.collect_git_metadata(repo).dirty is True


def test_detached_head_has_no_branch(git_repo):
    repo, git = git_repo
    git("checkout", "-q", "--detach")
    info = runner.collect_git_metadata(repo)
    assert info.branch is None and info.commit is not None


def test_git_metadata_reading_does_not_change_the_repository(git_repo):
    repo, _ = git_repo
    index = repo / ".git" / "index"
    before = (index.read_bytes(), index.stat().st_mtime_ns)
    (repo / "tracked.txt").touch()  # stale stat data would normally make git status rewrite the index
    runner.collect_git_metadata(repo)
    assert (index.read_bytes(), index.stat().st_mtime_ns) == before


def test_git_metadata_is_unknown_outside_a_repository_or_without_git(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "plain").mkdir()
    assert runner.collect_git_metadata(tmp_path / "plain") == runner.GitInfo(None, None, None)
    monkeypatch.setenv("PATH", str(tmp_path / "no-binaries"))
    assert runner.collect_git_metadata(tmp_path / "plain") == runner.GitInfo(None, None, None)


# --- Command line -------------------------------------------------------------------------------------------------------

def test_cli_defaults():
    options = runner.parse_options([])
    assert options == runner.EvaluationOptions()
    assert options.dataset == BACKEND_DIR / "eval" / "questions.jsonl"
    assert options.corpus == BACKEND_DIR / "eval" / "corpus"
    assert options.reports_dir == BACKEND_DIR / "eval" / "reports"
    assert options.output is None and options.warmup_queries == 3 and options.include_unreviewed is False


def test_cli_parses_every_option():
    options = runner.parse_options([
        "--dataset", "d.jsonl", "--corpus", "pdfs", "--output", "x.json", "--warmup-queries", "0", "--include-unreviewed",
    ])
    assert (options.dataset, options.corpus, options.output) == (Path("d.jsonl"), Path("pdfs"), Path("x.json"))
    assert options.warmup_queries == 0 and options.include_unreviewed is True


@pytest.mark.parametrize("arguments", [
    ["--warmup-queries", "-1"], ["--warmup-queries", "101"], ["--warmup-queries", "two"],
    ["--output", "report.txt"], ["--dataset", ""], ["--unknown"],
])
def test_cli_rejects_invalid_arguments_before_isolation(arguments, monkeypatch, capsys):
    monkeypatch.setattr(runner, "isolate_process", lambda: pytest.fail("must not isolate"))
    with pytest.raises(SystemExit) as caught:
        runner.main(arguments)
    assert caught.value.code == 2


def test_cli_help_explains_the_isolation(capsys):
    with pytest.raises(SystemExit) as caught:
        runner.build_parser().parse_args(["--help"])
    assert caught.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    for phrase in ("in-memory Qdrant", "no Gemini", "no network", "Run from the backend/ directory",
                   "--include-unreviewed", "never overwritten"):
        assert phrase in text


@pytest.mark.parametrize("error, code, shown", [
    (runner.EvaluationError("The corpus directory has no PDF files: eval/corpus."), 1, "no PDF files"),
    (runner.IsolationError("The isolated environment was changed for: QDRANT_URL."), 3, "QDRANT_URL"),
    (DatasetValidationError([]), 1, "Invalid evaluation dataset"),
])
def test_main_maps_failures_to_exit_codes(monkeypatch, capsys, error, code, shown):
    monkeypatch.setattr(runner, "isolate_process", lambda: None)

    def fail(options):
        raise error

    monkeypatch.setattr(runner, "run_evaluation", fail)
    assert runner.main([]) == code
    assert shown in capsys.readouterr().err


def test_main_shows_only_the_type_of_unexpected_errors(monkeypatch, capsys):
    monkeypatch.setattr(runner, "isolate_process", lambda: None)

    def fail(options):
        raise RuntimeError(QUESTION_TEXTS["q-c"])

    monkeypatch.setattr(runner, "run_evaluation", fail)
    assert runner.main([]) == 1
    err = capsys.readouterr().err
    assert "RuntimeError" in err and QUESTION_TEXTS["q-c"] not in err


def test_main_does_not_catch_the_network_guard(monkeypatch):
    monkeypatch.setattr(runner, "isolate_process", lambda: None)

    def fail(options):
        raise runner.NetworkAccessBlocked("blocked")

    monkeypatch.setattr(runner, "run_evaluation", fail)
    with pytest.raises(runner.NetworkAccessBlocked):
        runner.main([])
