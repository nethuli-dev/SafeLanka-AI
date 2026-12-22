"""Isolated retrieval evaluation runner.

Runs the application's real ingestion and retrieval code against a local
evaluation corpus and dataset, and writes a retrieval-only report (no answers
are generated and Gemini is never called).

Run it from the ``backend/`` directory with the virtual environment active::

    python -m app.eval.run_retrieval_eval
    python -m app.eval.run_retrieval_eval --dataset eval/questions.jsonl --corpus eval/corpus
    python -m app.eval.run_retrieval_eval --output baseline-1.json --warmup-queries 5
    python -m app.eval.run_retrieval_eval --include-unreviewed   # provisional translations too

Defaults: dataset ``backend/eval/questions.jsonl``, corpus ``backend/eval/corpus/``,
report ``backend/eval/reports/retrieval-eval-YYYYMMDDTHHMMSSZ.json``. Corpus,
reports and ``backend/eval/tmp/`` are ignored by Git; the reviewed dataset is
meant to be tracked.

Isolation (fail-closed; see ``isolate_process``):

1. Nothing from the application, ``qdrant_client`` or Hugging Face may be
   imported before isolation starts; otherwise the run is refused.
2. ``QDRANT_URL`` is set to a decoy (``http://127.0.0.1:9``), Gemini settings
   and ``CORS_ORIGINS`` to empty values, and ``HF_HUB_OFFLINE=1``. The
   application loads ``backend/.env`` with ``override=False``, which never
   replaces these. They are checked again after the import and before every
   stage.
3. A network guard on Python's ``socket`` module blocks every
   ``socket.socket`` ``connect``, ``connect_ex``, ``sendto`` and ``sendmsg``,
   whatever the address family (TCP, UDP and Unix sockets, such as a Docker
   socket), and every host-name and reverse lookup through ``socket``. It
   raises ``NetworkAccessBlocked``, a ``BaseException``, so the application's
   ``except Exception`` handlers cannot hide it. Socket pairs keep working:
   they are created already connected and use only ``send``/``recv`` (the
   asyncio event loop and the test client rely on them).
4. qdrant-client's background server-version check, started whenever a
   remote client is created (the application creates one on import), is
   replaced with a no-op before the application is imported.
5. After the import, one ``QdrantClient(":memory:")`` replaces the shared
   client in ``app.database.qdrant_client`` and ``app.services.vector_service``
   (the only references; a scan of every ``app.*`` module checks that no other
   module-level client remains). The original remote client must use REST
   only (``prefer_grpc`` off, no gRPC channel); it never connected and is
   closed. There is no remote fallback: any failure stops the run.

The embedding model is loaded only from the local Hugging Face cache, after
the cached snapshot has been checked (``verify_model_snapshot``).

Platform: macOS and Linux (POSIX). On Windows a socket pair is built with a
loopback TCP connection, which the guard blocks; Windows is not supported.

Limits of the network guard. It works at the level of Python's ``socket``
module and does not cover:

- native network stacks that never call it: gRPC (grpcio's C core) and
  Hugging Face's Xet transfer (hf-xet, Rust). gRPC is unused because the
  remote client must have ``prefer_grpc`` off and is replaced before any
  request; Xet only runs for downloads, which offline mode and
  ``local_files_only`` refuse first;
- direct use of the low-level ``_socket`` module, or a lookup function copied
  out of ``socket`` before the guard was installed (it is installed before
  qdrant-client, Hugging Face or the application are imported);
- subprocesses. The only ones are ``git`` commands reading the repository's
  metadata (local, read-only, no network).

The run therefore relies on configuration (the decoy URL, offline mode and
REST-only Qdrant) as well as the guard; each is checked before use.

The report never contains question text, evidence quotes, notes, chunk text or
PDF text, and neither does the console output.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import os
import re
import socket
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType

from app.eval.dataset import DatasetValidationError, EvaluationDataset, ValidationIssue, check_evidence_quotes, load_questions
from app.eval.metrics import RankedChunk, evaluate_query, repeated_page_rate, text_overlap_duplicate_rate
from app.eval.report import (
    EVALUATION_K,
    METRIC_DEPTH,
    DocumentInfo,
    QuestionResult,
    RetrievedRef,
    RunMetadata,
    build_report,
    write_report,
)


# --- Configuration ----------------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[2]
EVAL_DIR = BACKEND_DIR / "eval"
DEFAULT_DATASET = EVAL_DIR / "questions.jsonl"
DEFAULT_CORPUS = EVAL_DIR / "corpus"
DEFAULT_REPORTS_DIR = EVAL_DIR / "reports"

DECOY_QDRANT_URL = "http://127.0.0.1:9"  # port 9 (discard); never connected to
_DECOY_HOST, _DECOY_PORT = "127.0.0.1", 9
ISOLATION_ENVIRONMENT = MappingProxyType({
    "QDRANT_URL": DECOY_QDRANT_URL,
    "GEMINI_API_KEY": "",
    "GEMINI_MODEL": "",
    "CORS_ORIGINS": "",
    "HF_HUB_OFFLINE": "1",
})

EXPECTED_MODEL_NAME = "intfloat/multilingual-e5-small"
EXPECTED_MODEL_SNAPSHOT = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
EXPECTED_EMBEDDING_DIMENSION = 384
REQUIRED_MODEL_FILES = ("modules.json", "config.json", "model.safetensors")

QDRANT_MODE = "local_memory"
DEFAULT_WARMUP_QUERIES = 3
MAX_WARMUP_QUERIES = 100
# Fixed and not taken from any dataset; run before timing starts.
WARMUP_QUERY = "Retrieval evaluation warm-up query (not part of the dataset)."

REPORT_NAME_FORMAT = "retrieval-eval-%Y%m%dT%H%M%SZ.json"
_REPORT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json")
# Bidirectional embeddings, overrides and isolates: they can disguise a file name.
_BIDI_CONTROLS = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
_GIT_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_GIT_TIMEOUT_SECONDS = 10
# Created by macOS Finder in any folder it opens; never a corpus document.
IGNORED_CORPUS_ENTRIES = frozenset({".DS_Store"})

# Modules that must not be loaded before isolation: anything that could read
# backend/.env, create the remote Qdrant client or reach Hugging Face.
_SAFE_APP_MODULES = frozenset({
    "app", "app.eval", "app.eval.dataset", "app.eval.metrics", "app.eval.report", "app.eval.run_retrieval_eval",
})
_UNSAFE_THIRD_PARTY = ("qdrant_client", "huggingface_hub", "sentence_transformers", "transformers", "torch", "google.genai")
_QDRANT_CHECK_PARAMETERS = ["rest_uri", "rest_headers", "auth", "timeout"]


# --- Errors -------------------------------------------------------------------------

class EvaluationError(Exception):
    """The evaluation cannot run or its result cannot be trusted. Messages are safe to print."""


class IsolationError(EvaluationError):
    """Process isolation is missing or broken; nothing may touch Qdrant, Gemini or the network."""


class ModelSnapshotError(EvaluationError):
    """The expected embedding model snapshot is not in the local cache (nothing is downloaded)."""


class NetworkAccessBlocked(BaseException):
    """Network access was attempted during an isolated evaluation.

    A BaseException, so ``except Exception`` in the application cannot swallow it.
    """


# --- Network guard ----------------------------------------------------------------------

_NETWORK_ATTEMPTS: list[str] = []  # what was blocked (address or host only)


def _block(action: str, target) -> None:
    _NETWORK_ATTEMPTS.append(f"{action} {target!r}")
    raise NetworkAccessBlocked(
        f"Network access is blocked during the isolated evaluation ({action} {target!r})."
    )


# Every address family is blocked, Unix sockets included: nothing in the run
# needs to open a connection, and a Unix socket can reach local services such
# as the Docker API. Socket pairs are created connected and never call these.

def _guarded_connect(sock, address):
    _block("connect to", address)


def _guarded_connect_ex(sock, address):
    _block("connect to", address)


def _guarded_sendto(sock, data, *args):
    # sendto(data, address) or sendto(data, flags, address): UDP needs no connect.
    _block("send to", args[-1] if args else None)


def _guarded_sendmsg(sock, buffers, *args, **kwargs):
    _block("send a message to", kwargs.get("address", args[2] if len(args) > 2 else None))


def _guarded_lookup(host, *args, **kwargs):
    _block("resolve", host)


# (owner, attribute, guard). TCP, UDP, Unix-socket and SSL connections made from
# Python go through these socket.socket methods; socket.create_connection,
# urllib, httpx and asyncio resolve names with these functions. Native code
# that opens sockets itself is not covered (see the module docstring).
NETWORK_GUARDS = (
    (socket.socket, "connect", _guarded_connect),
    (socket.socket, "connect_ex", _guarded_connect_ex),
    (socket.socket, "sendto", _guarded_sendto),
    (socket.socket, "sendmsg", _guarded_sendmsg),
    (socket, "getaddrinfo", _guarded_lookup),
    (socket, "gethostbyname", _guarded_lookup),
    (socket, "gethostbyname_ex", _guarded_lookup),
    (socket, "gethostbyaddr", _guarded_lookup),
    (socket, "getnameinfo", _guarded_lookup),
)


def install_network_guard(setattr_=setattr) -> None:
    """Install the guard (``setattr_`` lets tests use ``monkeypatch.setattr``)."""
    for owner, name, guard in NETWORK_GUARDS:
        setattr_(owner, name, guard)
    if not network_guard_installed():
        raise IsolationError("The network guard could not be installed.")


def network_guard_installed() -> bool:
    return all(getattr(owner, name, None) is guard for owner, name, guard in NETWORK_GUARDS)


# --- Qdrant compatibility check --------------------------------------------------------

def _no_compatibility_check(*args, **kwargs) -> None:
    """Replaces QdrantRemote._check_compatibility: no server version request."""
    return None


_NO_COMPATIBILITY_CHECK = staticmethod(_no_compatibility_check)


def disable_qdrant_compatibility_check(remote_class=None, setattr_=setattr) -> None:
    """Replace qdrant-client's background version check with a no-op.

    Refuses (IsolationError) if the method is missing or its interface changed,
    so a qdrant-client upgrade cannot silently re-enable the request.
    """
    if remote_class is None:
        from qdrant_client.qdrant_remote import QdrantRemote as remote_class
    current = vars(remote_class).get("_check_compatibility")
    if current is _NO_COMPATIBILITY_CHECK:
        return
    if not isinstance(current, staticmethod):
        raise IsolationError(
            "qdrant-client no longer has the expected QdrantRemote._check_compatibility; "
            "its server version check cannot be disabled, so the run is refused."
        )
    try:
        parameters = list(inspect.signature(current.__func__).parameters)
    except (TypeError, ValueError) as error:
        raise IsolationError("The interface of QdrantRemote._check_compatibility cannot be inspected.") from error
    if parameters != _QDRANT_CHECK_PARAMETERS:
        raise IsolationError(
            "The interface of QdrantRemote._check_compatibility has changed "
            f"(parameters {parameters}); update the runner before evaluating."
        )
    setattr_(remote_class, "_check_compatibility", _NO_COMPATIBILITY_CHECK)
    if vars(remote_class).get("_check_compatibility") is not _NO_COMPATIBILITY_CHECK:
        raise IsolationError("The Qdrant version check could not be disabled.")


def _compatibility_check_disabled() -> bool:
    module = sys.modules.get("qdrant_client.qdrant_remote")
    remote_class = getattr(module, "QdrantRemote", None)
    return remote_class is not None and vars(remote_class).get("_check_compatibility") is _NO_COMPATIBILITY_CHECK


# --- Process isolation ----------------------------------------------------------------------

@dataclass
class _Isolation:
    client: object        # the one QdrantClient(":memory:") of this run
    closed: bool = False


_STATE: _Isolation | None = None


def _unsafe_loaded_modules() -> list[str]:
    unsafe = []
    for name in sorted(sys.modules):
        if (name == "app" or name.startswith("app.")) and name not in _SAFE_APP_MODULES:
            unsafe.append(name)
        elif any(name == prefix or name.startswith(prefix + ".") for prefix in _UNSAFE_THIRD_PARTY):
            unsafe.append(name)
    return unsafe


def _check_environment() -> None:
    changed = sorted(name for name, value in ISOLATION_ENVIRONMENT.items() if os.environ.get(name) != value)
    if changed:  # names only, never values
        raise IsolationError(f"The isolated environment was changed for: {', '.join(changed)}.")


def _check_guards() -> None:
    _check_environment()
    if not network_guard_installed():
        raise IsolationError("The network guard is not installed.")
    if not _compatibility_check_disabled():
        raise IsolationError("The Qdrant server version check is not disabled.")


def _foreign_qdrant_references(allowed) -> list[str]:
    """Module-level Qdrant clients in app.* modules other than ``allowed``."""
    from qdrant_client import QdrantClient
    from qdrant_client.qdrant_remote import QdrantRemote

    found = []
    for name, module in list(sys.modules.items()):
        if module is None or not (name == "app" or name.startswith("app.")):
            continue
        for attribute, value in list(vars(module).items()):
            if isinstance(value, (QdrantClient, QdrantRemote)) and value is not allowed:
                found.append(f"{name}.{attribute}")
    return found


def _activate_memory_client() -> _Isolation:
    """Replace the application's shared Qdrant client with one in-memory client.

    Requires the isolated environment, the network guard and the disabled
    version check. The shared client must be the remote client the
    application created for the decoy URL and must never have connected.
    """
    global _STATE
    if _STATE is not None:
        raise IsolationError("Isolation was already established in this process; start a new process for another run.")
    _check_guards()

    from qdrant_client import QdrantClient
    from qdrant_client.local.qdrant_local import QdrantLocal
    from qdrant_client.qdrant_remote import QdrantRemote

    from app.database import qdrant_client as qdrant_module
    from app.services import vector_service

    if qdrant_module.get_qdrant_url() != DECOY_QDRANT_URL:
        raise IsolationError("The application's Qdrant URL is not the isolation decoy.")
    original = qdrant_module.client
    if vector_service.client is not original:
        raise IsolationError("vector_service.client is not the application's shared client; isolation cannot be confirmed.")
    remote = getattr(original, "_client", None)
    if type(original) is not QdrantClient or type(remote) is not QdrantRemote:
        raise IsolationError("The application's shared Qdrant client is not the expected remote client.")
    if (getattr(remote, "_host", None), getattr(remote, "_port", None)) != (_DECOY_HOST, _DECOY_PORT):
        raise IsolationError("The application's shared Qdrant client does not point at the isolation decoy.")
    # gRPC runs in grpcio's C core, outside the network guard, and its default
    # port is the one the local production Qdrant publishes: require REST only.
    if getattr(remote, "_prefer_grpc", True) is not False or getattr(remote, "_grpc_channel_pool", None) != []:
        raise IsolationError("The application's Qdrant client is not REST-only (gRPC is enabled or open); the run is refused.")
    if getattr(remote, "_closed", True) or _NETWORK_ATTEMPTS:
        raise IsolationError("The application's Qdrant client may have been used; the run is refused.")

    memory = QdrantClient(location=":memory:")
    if type(getattr(memory, "_client", None)) is not QdrantLocal:
        raise IsolationError("The in-memory Qdrant client could not be created.")
    qdrant_module.client = memory
    vector_service.client = memory
    original.close()  # never connected: closing only releases its HTTP client object

    _STATE = _Isolation(client=memory)
    _verify_isolation()
    return _STATE


def _verify_isolation() -> _Isolation:
    """Raise IsolationError unless the process is still isolated. Returns the state."""
    state = _STATE
    if state is None:
        raise IsolationError(
            "Process isolation has not been established. Run the evaluation from the command line "
            "(python -m app.eval.run_retrieval_eval), which calls isolate_process() first."
        )
    if state.closed:
        raise IsolationError("This run's in-memory knowledge base is closed; start a new process for another run.")
    _check_guards()

    from qdrant_client import QdrantClient
    from qdrant_client.local.qdrant_local import QdrantLocal

    from app.database import qdrant_client as qdrant_module
    from app.services import vector_service

    if qdrant_module.get_qdrant_url() != DECOY_QDRANT_URL:
        raise IsolationError("The application's Qdrant URL is not the isolation decoy.")
    memory = state.client
    if not (vector_service.client is qdrant_module.client is memory):
        raise IsolationError("The application is not using this run's in-memory Qdrant client.")
    backend = getattr(memory, "_client", None)
    if type(memory) is not QdrantClient or type(backend) is not QdrantLocal or backend.location != ":memory:":
        raise IsolationError("The application's Qdrant client is not an in-memory client.")
    if backend.closed:
        raise IsolationError("The in-memory Qdrant client is closed.")
    foreign = _foreign_qdrant_references(memory)
    if foreign:
        raise IsolationError(f"Other Qdrant clients are still referenced: {', '.join(foreign)}.")
    if _NETWORK_ATTEMPTS:
        raise IsolationError("A network access attempt was recorded; the run is refused.")
    return state


def _close_isolation(state: _Isolation) -> None:
    """Close the in-memory client. The application keeps pointing at it (closed): no fallback."""
    if not state.closed:
        state.closed = True
        state.client.close()


def isolate_process() -> None:
    """Isolate this process before the application is imported (command-line use).

    Refuses if the application, qdrant_client or Hugging Face were already
    imported: their import-time effects could not be controlled.
    """
    if _STATE is not None:
        raise IsolationError("Isolation was already established in this process.")
    unsafe = _unsafe_loaded_modules()
    if unsafe:
        listed = ", ".join(unsafe[:5]) + (f" and {len(unsafe) - 5} more" if len(unsafe) > 5 else "")
        raise IsolationError(
            f"Modules were imported before isolation ({listed}); run the evaluation in a fresh process."
        )
    os.environ.update(ISOLATION_ENVIRONMENT)
    install_network_guard()
    disable_qdrant_compatibility_check()   # imports qdrant_client only now, behind the guard
    import app.main  # noqa: F401  (creates the remote client for the decoy URL; it never connects)
    _check_guards()                        # backend/.env must not have changed anything
    _activate_memory_client()


# --- Embedding model --------------------------------------------------------------------------

def _model_cache_dir() -> str | None:
    """Hugging Face cache to check; None is the library default (the one the app loads from)."""
    return None


def verify_model_snapshot(cache_dir: str | None = None) -> str:
    """Check that the expected model snapshot is cached locally; never downloads.

    Returns the snapshot hash. Raises ModelSnapshotError if it is missing,
    incomplete or different, and IsolationError if offline mode is not active.
    """
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        raise IsolationError("HF_HUB_OFFLINE must be 1 before Hugging Face is imported.")
    import huggingface_hub.constants as hf_constants
    from huggingface_hub import snapshot_download

    if hf_constants.HF_HUB_OFFLINE is not True:
        raise IsolationError("Hugging Face offline mode is not active (it was imported before HF_HUB_OFFLINE was set).")
    try:
        snapshot = Path(snapshot_download(EXPECTED_MODEL_NAME, local_files_only=True, cache_dir=cache_dir))
    except Exception as error:
        raise ModelSnapshotError(
            f"The embedding model {EXPECTED_MODEL_NAME} (snapshot {EXPECTED_MODEL_SNAPSHOT}) is not in the "
            f"local Hugging Face cache ({type(error).__name__}). The runner never downloads models; "
            "cache it first, outside the evaluation."
        ) from error
    if snapshot.name != EXPECTED_MODEL_SNAPSHOT:
        raise ModelSnapshotError(
            f"The cached model snapshot is {snapshot.name!r}, not the expected {EXPECTED_MODEL_SNAPSHOT}."
        )
    refs_main = snapshot.parent.parent / "refs" / "main"
    try:
        resolved = refs_main.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError) as error:
        raise ModelSnapshotError("The model cache has no readable refs/main.") from error
    if resolved != EXPECTED_MODEL_SNAPSHOT:
        raise ModelSnapshotError(
            f"The model cache's refs/main points at {resolved!r}, not the expected {EXPECTED_MODEL_SNAPSHOT}."
        )
    missing = [name for name in REQUIRED_MODEL_FILES if not (snapshot / name).is_file()]
    if missing:
        raise ModelSnapshotError(f"The cached model snapshot is incomplete (missing {', '.join(missing)}).")
    return EXPECTED_MODEL_SNAPSHOT


def load_embedding_model() -> float:
    """Load the model once through the application's loader; returns the seconds it took.

    Also embeds the warm-up query once to check the vector dimension.
    """
    from app.database.qdrant_client import VECTOR_SIZE
    from app.services import embedding_service

    if embedding_service.MODEL_NAME != EXPECTED_MODEL_NAME:
        raise EvaluationError(
            f"The application uses {embedding_service.MODEL_NAME!r}, not the expected {EXPECTED_MODEL_NAME}."
        )
    if VECTOR_SIZE != EXPECTED_EMBEDDING_DIMENSION:
        raise EvaluationError(f"The application's vector size is {VECTOR_SIZE}, not {EXPECTED_EMBEDDING_DIMENSION}.")
    start = time.perf_counter()
    embedding_service.get_embedding_model()
    seconds = time.perf_counter() - start
    dimension = len(embedding_service.generate_query_embedding(WARMUP_QUERY))
    if dimension != EXPECTED_EMBEDDING_DIMENSION:
        raise EvaluationError(f"The model produced {dimension}-dimensional vectors, not {EXPECTED_EMBEDDING_DIMENSION}.")
    return seconds


# --- Dataset ----------------------------------------------------------------------------------

def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _display(path: Path, base_dir: Path) -> str:
    """A path for messages: relative to the backend directory, else just its name."""
    try:
        return Path(path).resolve().relative_to(Path(base_dir).resolve()).as_posix()
    except ValueError:
        return Path(path).name


@dataclass(frozen=True)
class LoadedDataset:
    dataset: EvaluationDataset
    path: Path
    relative_path: str    # relative to the backend directory, for the report
    sha256: str


def load_dataset(path, *, include_unreviewed: bool, base_dir: Path = BACKEND_DIR) -> LoadedDataset:
    """Load the dataset with ``load_questions``; fail if its bytes change while loading."""
    path = Path(path)
    try:
        relative = path.resolve().relative_to(Path(base_dir).resolve()).as_posix()
    except ValueError:
        raise EvaluationError(
            "The dataset must be inside the backend directory, so the report can record a relative path."
        ) from None
    if not path.is_file():
        raise EvaluationError(f"The dataset file does not exist: {relative}.")
    before = _sha256_file(path)
    dataset = load_questions(path, include_unreviewed=include_unreviewed)
    after = _sha256_file(path)
    if before != after:
        raise EvaluationError(f"The dataset file changed while it was being loaded: {relative}.")
    return LoadedDataset(dataset, path, relative, before)


# --- Corpus -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class CorpusDocument:
    filename: str
    path: Path
    sha256: str
    page_count: int
    chunk_count: int    # what the upload route will create (same create_chunks)
    data: bytes = field(repr=False)
    page_texts: tuple[str, ...] = field(repr=False)   # cleaned text of pages 1, 2, ...


def _name_problem(name: str) -> str | None:
    if name != name.strip():
        return "has leading or trailing whitespace"
    if any(unicodedata.category(character) in ("Cc", "Cs") or character in _BIDI_CONTROLS for character in name):
        return "contains control characters or bidirectional overrides"
    if "/" in name or "\\" in name:
        return "contains a path separator"
    if name.startswith("."):
        return "is a hidden file"
    if not name.lower().endswith(".pdf") or len(name) <= 4:
        return "is not a PDF (only .pdf files are allowed in the corpus)"
    return None


def check_corpus_names(names) -> list[str]:
    """Problems with corpus file names: unsafe names and names that differ only by case or Unicode form."""
    problems = []
    seen: dict[str, str] = {}
    for name in names:
        problem = _name_problem(name)
        if problem:
            problems.append(f"{name!r} {problem}.")
            continue
        key = unicodedata.normalize("NFC", name).casefold()
        if key in seen:
            problems.append(f"{name!r} and {seen[key]!r} differ only by case or Unicode form; rename one.")
        else:
            seen[key] = name
    return problems


def load_corpus(corpus_dir, *, base_dir: Path = BACKEND_DIR) -> tuple[CorpusDocument, ...]:
    """Validate every corpus PDF with the application's own limits, extraction and cleaning.

    Files are read once; the bytes read here are the bytes uploaded later.
    """
    from app.api import documents
    from app.services import chunking_service, pdf_service, text_cleaner

    corpus_dir = Path(corpus_dir)
    shown = _display(corpus_dir, base_dir)
    if corpus_dir.is_symlink() or not corpus_dir.is_dir():
        raise EvaluationError(f"The corpus directory does not exist or is a symbolic link: {shown}.")

    with os.scandir(corpus_dir) as iterator:
        entries = sorted((entry for entry in iterator if entry.name not in IGNORED_CORPUS_ENTRIES), key=lambda e: e.name)
    problems = check_corpus_names(entry.name for entry in entries)
    for entry in entries:
        if entry.is_symlink():
            problems.append(f"{entry.name!r} is a symbolic link.")
        elif not entry.is_file(follow_symlinks=False):
            problems.append(f"{entry.name!r} is not a regular file (subdirectories are not supported).")
    if problems:
        raise EvaluationError("Invalid corpus:\n" + "\n".join(f"- {problem}" for problem in problems))
    if not entries:
        raise EvaluationError(f"The corpus directory has no PDF files: {shown}.")

    loaded: list[CorpusDocument] = []
    hashes: dict[str, str] = {}
    for entry in entries:
        name, path = entry.name, Path(entry.path)
        if entry.stat(follow_symlinks=False).st_size > documents.MAX_FILE_SIZE:
            problems.append(f"{name!r} is larger than the upload limit of {documents.MAX_FILE_SIZE} bytes.")
            continue
        data = path.read_bytes()
        if len(data) > documents.MAX_FILE_SIZE:
            problems.append(f"{name!r} is larger than the upload limit of {documents.MAX_FILE_SIZE} bytes.")
            continue
        if not data.startswith(b"%PDF-"):
            problems.append(f"{name!r} is not a valid PDF (no PDF signature).")
            continue
        sha256 = hashlib.sha256(data).hexdigest()
        if sha256 in hashes:
            problems.append(f"{name!r} has the same content as {hashes[sha256]!r}; the upload would reject it as a duplicate.")
            continue
        hashes[sha256] = name
        try:
            extracted = pdf_service.extract_pdf_pages(data)
        except ValueError as error:  # messages are written for users (encrypted, too many pages, unreadable)
            problems.append(f"{name!r}: {error}")
            continue
        cleaned = [
            {"page_number": page["page_number"], "text": text_cleaner.clean_text(page["text"])}
            for page in extracted["pages"]
        ]
        if [page["page_number"] for page in cleaned] != list(range(1, extracted["page_count"] + 1)):
            problems.append(f"{name!r}: the extracted page numbers are not 1 to {extracted['page_count']}.")
            continue
        if not any(page["text"] for page in cleaned):
            problems.append(f"{name!r} has no selectable text (scanned PDFs are not supported).")
            continue
        chunks = chunking_service.create_chunks(cleaned)
        if not chunks:
            problems.append(f"{name!r}: no text chunks could be created.")
            continue
        loaded.append(CorpusDocument(
            filename=name,
            path=path,
            sha256=sha256,
            page_count=extracted["page_count"],
            chunk_count=len(chunks),
            data=data,
            page_texts=tuple(page["text"] for page in cleaned),
        ))
    if problems:
        raise EvaluationError("Invalid corpus:\n" + "\n".join(f"- {problem}" for problem in problems))
    return tuple(loaded)


def validate_labels(dataset: EvaluationDataset, corpus) -> None:
    """Every label must name a corpus PDF and an existing page, and every quote must be on it.

    Checks evaluated and excluded questions alike. Nothing is corrected.
    """
    documents = {document.filename: document for document in corpus}
    questions = dataset.questions + dataset.excluded
    problems: list[str] = []
    flagged: set[tuple[str, int]] = set()
    for question in questions:
        for index, ref in enumerate(question.relevant):
            document = documents.get(ref.filename)
            if document is None:
                problems.append(str(ValidationIssue(
                    question.line, question.id, f"relevant[{index}].filename",
                    f"{ref.filename!r} is not a corpus PDF (file names must match exactly).",
                )))
                flagged.add((question.id, index))
            elif ref.page > document.page_count:
                problems.append(str(ValidationIssue(
                    question.line, question.id, f"relevant[{index}].page",
                    f"page {ref.page} does not exist; {ref.filename!r} has {document.page_count} pages.",
                )))
                flagged.add((question.id, index))
    page_texts = {
        (document.filename, number): text
        for document in corpus
        for number, text in enumerate(document.page_texts, start=1)
    }
    for issue in check_evidence_quotes(questions, page_texts):
        index = int(re.fullmatch(r"relevant\[(\d+)\]\.evidence", issue.field).group(1))
        if (issue.question_id, index) not in flagged:
            problems.append(str(issue))
    if problems:
        raise EvaluationError(
            f"The dataset's labels do not match the corpus ({len(problems)} problem{'s' if len(problems) != 1 else ''}):\n"
            + "\n".join(f"- {problem}" for problem in problems)
        )


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _check_warmup_query(dataset: EvaluationDataset) -> None:
    warmup = _normalized(WARMUP_QUERY)
    if any(_normalized(question.question) == warmup for question in dataset.questions + dataset.excluded):
        raise EvaluationError("A dataset question is identical to the runner's warm-up query; change that question.")


# --- Git ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class GitInfo:
    commit: str | None
    branch: str | None
    dirty: bool | None


def _git(repo_dir: Path, *args: str) -> str | None:
    environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    try:
        completed = subprocess.run(
            ["git", *args], cwd=repo_dir, env=environment, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=_GIT_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout if completed.returncode == 0 else None


def collect_git_metadata(repo_dir: Path = BACKEND_DIR) -> GitInfo:
    """Commit, branch (None when detached) and tracked-only dirty state; None when unknown.

    Read-only: GIT_OPTIONAL_LOCKS=0 stops ``git status`` from rewriting the
    index. Untracked files (such as a local CLAUDE.md) do not count as dirty.
    """
    commit = _git(repo_dir, "rev-parse", "--verify", "HEAD")
    commit = commit.strip() if commit is not None else None
    if commit is not None and not _GIT_COMMIT.fullmatch(commit):
        commit = None
    branch = _git(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = (branch.strip() or None) if branch is not None else None
    status = _git(repo_dir, "status", "--porcelain", "--untracked-files=no")
    dirty = None if status is None else bool(status.strip())
    return GitInfo(commit, branch, dirty)


# --- Output path -------------------------------------------------------------------------------

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def resolve_output_path(output, reports_dir: Path, generated_at: datetime, *, base_dir: Path = BACKEND_DIR) -> Path:
    """The report path: the timestamped default, or ``output`` inside the reports directory.

    A bare file name goes in the reports directory; a relative path with
    folders is resolved from the current directory. Either way the file must
    end up directly in the reports directory, with a simple ``.json`` name.
    An existing file is never overwritten.
    """
    reports_dir = Path(reports_dir)
    if reports_dir.is_symlink() or (reports_dir.exists() and not reports_dir.is_dir()):
        raise EvaluationError(f"The reports directory is not a plain directory: {_display(reports_dir, base_dir)}.")
    if output is None:
        candidate = reports_dir / generated_at.astimezone(timezone.utc).strftime(REPORT_NAME_FORMAT)
    else:
        if not str(output).strip():
            raise EvaluationError("--output must not be empty.")
        candidate = Path(output)
        if not candidate.is_absolute() and len(candidate.parts) == 1:
            candidate = reports_dir / candidate
    if not _REPORT_NAME.fullmatch(candidate.name):
        raise EvaluationError(
            "The report file name must use only letters, digits, '.', '_' and '-' and end with '.json'."
        )
    if candidate.resolve().parent != reports_dir.resolve():
        raise EvaluationError(
            f"Reports can only be written directly in {_display(reports_dir, base_dir)}/ (got {candidate.name!r} elsewhere)."
        )
    target = reports_dir / candidate.name
    if target.exists() or target.is_symlink():
        raise EvaluationError(
            f"The report file already exists: {_display(target, base_dir)}. Reports are never overwritten; "
            "choose another --output."
        )
    return target


# --- Evaluation ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class EvaluationOptions:
    dataset: Path = DEFAULT_DATASET
    corpus: Path = DEFAULT_CORPUS
    output: Path | None = None
    warmup_queries: int = DEFAULT_WARMUP_QUERIES
    include_unreviewed: bool = False
    reports_dir: Path = DEFAULT_REPORTS_DIR
    base_dir: Path = BACKEND_DIR    # paths in the report are relative to this
    repo_dir: Path = BACKEND_DIR    # Git repository of the evaluated code


@dataclass(frozen=True)
class EvaluationOutcome:
    report_path: Path
    report: dict = field(repr=False)
    model_load_seconds: float
    base_dir: Path


def _check_options(options: EvaluationOptions) -> None:
    if not isinstance(options, EvaluationOptions):
        raise EvaluationError("options must be an EvaluationOptions.")
    warmup = options.warmup_queries
    if isinstance(warmup, bool) or not isinstance(warmup, int) or not 0 <= warmup <= MAX_WARMUP_QUERIES:
        raise EvaluationError(f"warmup_queries must be an integer from 0 to {MAX_WARMUP_QUERIES}.")
    if not isinstance(options.include_unreviewed, bool):
        raise EvaluationError("include_unreviewed must be True or False.")


def _knowledge_base_size(client) -> int:
    from app.database.qdrant_client import COLLECTION_NAME

    if not client.collection_exists(COLLECTION_NAME):
        return 0
    return client.count(collection_name=COLLECTION_NAME, exact=True).count


_UPLOAD_FIELDS = {"message", "document_id", "filename", "file_hash", "total_pages", "total_chunks", "stored_vectors"}


def ingest_corpus(corpus) -> tuple[DocumentInfo, ...]:
    """Upload every PDF through the real POST /api/documents/upload route.

    The vectors go into this run's in-memory Qdrant client only.
    """
    from fastapi.testclient import TestClient

    from app.main import app

    state = _verify_isolation()
    if _knowledge_base_size(state.client):
        raise IsolationError("The in-memory knowledge base is not empty before ingestion.")
    infos = []
    with TestClient(app) as http:
        for document in corpus:
            _verify_isolation()
            response = http.post(
                "/api/documents/upload",
                files={"file": (document.filename, document.data, "application/pdf")},
            )
            if response.status_code != 200:
                try:
                    detail = response.json().get("detail")
                except ValueError:
                    detail = None
                reason = f": {detail}" if isinstance(detail, str) and len(detail) <= 300 else ""
                raise EvaluationError(f"Uploading {document.filename!r} failed with HTTP {response.status_code}{reason}")
            body = response.json()
            if not isinstance(body, dict) or set(body) != _UPLOAD_FIELDS:
                raise EvaluationError(f"The upload response for {document.filename!r} has unexpected fields.")
            expected = {
                "filename": document.filename,
                "file_hash": document.sha256,
                "total_pages": document.page_count,
                "total_chunks": document.chunk_count,
                "stored_vectors": document.chunk_count,
            }
            wrong = sorted(name for name, value in expected.items() if body[name] != value)
            if wrong:
                raise EvaluationError(f"The upload of {document.filename!r} returned unexpected {', '.join(wrong)}.")
            infos.append(DocumentInfo(body["filename"], body["file_hash"], body["total_pages"], body["total_chunks"]))
    state = _verify_isolation()
    stored = _knowledge_base_size(state.client)
    expected_total = sum(document.chunk_count for document in corpus)
    if stored != expected_total:
        raise EvaluationError(f"The in-memory knowledge base holds {stored} vectors, not the {expected_total} uploaded.")
    return tuple(infos)


def _retrieve(text: str):
    from app.services import retrieval_service

    result = retrieval_service.retrieve_chunks(text, top_k=EVALUATION_K, min_score=None)
    if not result.collection_exists:
        raise EvaluationError("The in-memory knowledge base has no collection during retrieval.")
    if result.top_k != EVALUATION_K or result.min_score is not None or len(result.chunks) > EVALUATION_K:
        raise EvaluationError("Retrieval did not use top_k=10 without a score filter.")
    return result


def run_warmup(count: int) -> None:
    """Unmeasured retrievals with the fixed warm-up query."""
    for _ in range(count):
        _retrieve(WARMUP_QUERY)


def evaluate_questions(dataset: EvaluationDataset) -> tuple[QuestionResult, ...]:
    """Retrieve 10 chunks for each evaluated question, in dataset order.

    Latency covers ``retrieve_chunks`` only (query embedding and Qdrant
    search). Ranking metrics come from ``evaluate_query`` for answerable
    questions; unanswerable questions get ``metrics=None``. Both duplicate
    rates are computed for every question.
    """
    results = []
    for question in dataset.questions:
        start = time.perf_counter()
        retrieval = _retrieve(question.question)
        latency_ms = (time.perf_counter() - start) * 1000.0
        chunks = retrieval.chunks
        retrieved = tuple(
            RetrievedRef(rank=c.source_id, filename=c.filename, page=c.page_number, chunk_id=c.chunk_id, score=c.score)
            for c in chunks
        )
        ranked = [RankedChunk(c.filename, c.page_number, c.text) for c in chunks]
        metrics = evaluate_query(ranked, question.relevant_pages()) if question.answerable else None
        results.append(QuestionResult(
            question=question,
            retrieved=retrieved,
            latency_ms=latency_ms,
            metrics=metrics,
            repeated_page_rate_at_5=repeated_page_rate(ranked, METRIC_DEPTH),
            text_overlap_duplicate_rate_at_5=text_overlap_duplicate_rate(ranked, METRIC_DEPTH),
        ))
    return tuple(results)


def _pipeline_settings() -> dict:
    """Chunking defaults and the production top_k, read from the application itself."""
    from app.api.ask import AskRequest
    from app.services.chunking_service import create_chunks

    parameters = inspect.signature(create_chunks).parameters
    settings = {
        "chunk_size": parameters["chunk_size"].default,
        "chunk_overlap": parameters["overlap"].default,
        "production_top_k": AskRequest.model_fields["top_k"].default,
    }
    for name, value in settings.items():
        if isinstance(value, bool) or not isinstance(value, int):
            raise EvaluationError(f"The application's {name} default could not be determined.")
    return settings


def _check_inputs_unchanged(loaded: LoadedDataset, corpus) -> None:
    if _sha256_file(loaded.path) != loaded.sha256:
        raise EvaluationError(f"The dataset file changed during the evaluation: {loaded.relative_path}.")
    for document in corpus:
        try:
            changed = _sha256_file(document.path) != document.sha256
        except OSError:
            changed = True
        if changed:
            raise EvaluationError(f"The corpus file {document.filename!r} changed or disappeared during the evaluation.")


def run_evaluation(options: EvaluationOptions = EvaluationOptions(), *, echo=print) -> EvaluationOutcome:
    """Run the evaluation in an already isolated process and write the report.

    Refuses unless ``isolate_process()`` (or the equivalent activation) put
    this run's in-memory client in place; there is no way to pass a client.
    The in-memory client is closed when the run ends, whatever happens, so a
    process runs at most one evaluation. ``echo`` receives progress lines
    (counts only, never question or document text).
    """
    state = _verify_isolation()
    try:
        _check_options(options)
        base_dir = Path(options.base_dir)
        generated_at = _utc_now()
        output_path = resolve_output_path(options.output, options.reports_dir, generated_at, base_dir=base_dir)

        loaded = load_dataset(options.dataset, include_unreviewed=options.include_unreviewed, base_dir=base_dir)
        dataset = loaded.dataset
        echo(f"Dataset {loaded.relative_path}: {len(dataset.questions)} question(s) to evaluate, "
             f"{len(dataset.excluded)} excluded (unreviewed translations).")
        corpus = load_corpus(options.corpus, base_dir=base_dir)
        validate_labels(dataset, corpus)
        _check_warmup_query(dataset)
        echo(f"Corpus: {len(corpus)} PDF(s); every label and evidence quote matches.")
        settings = _pipeline_settings()
        git = collect_git_metadata(Path(options.repo_dir))

        snapshot = verify_model_snapshot(cache_dir=_model_cache_dir())
        _verify_isolation()
        model_load_seconds = load_embedding_model()
        echo(f"Embedding model snapshot {snapshot} loaded in {model_load_seconds:.2f} s (not part of retrieval latency).")

        documents = ingest_corpus(corpus)
        echo(f"Ingested {len(documents)} document(s), {sum(d.chunk_count for d in documents)} chunk(s), "
             "into the in-memory knowledge base.")

        _verify_isolation()
        run_warmup(options.warmup_queries)
        results = evaluate_questions(dataset)
        _verify_isolation()
        echo(f"Retrieved {EVALUATION_K} candidates for each of {len(results)} question(s) "
             f"after {options.warmup_queries} warm-up quer{'y' if options.warmup_queries == 1 else 'ies'}.")

        _check_inputs_unchanged(loaded, corpus)
        metadata = RunMetadata(
            generated_at=generated_at,
            git_commit=git.commit,
            git_branch=git.branch,
            git_dirty=git.dirty,
            dataset_path=loaded.relative_path,
            dataset_sha256=loaded.sha256,
            documents=documents,
            model_name=EXPECTED_MODEL_NAME,
            model_snapshot=snapshot,
            embedding_dimension=EXPECTED_EMBEDDING_DIMENSION,
            chunk_size=settings["chunk_size"],
            chunk_overlap=settings["chunk_overlap"],
            retrieval_k=EVALUATION_K,
            production_top_k=settings["production_top_k"],
            min_score=None,
            qdrant_mode=QDRANT_MODE,
            warmup_queries=options.warmup_queries,
        )
        report = build_report(results, dataset, metadata)

        _verify_isolation()
        reports_dir = Path(options.reports_dir)
        reports_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            write_report(report, output_path, overwrite=False)
        except FileExistsError:
            raise EvaluationError(
                f"The report file already exists: {_display(output_path, base_dir)}. Reports are never overwritten."
            ) from None
        except OSError as error:
            raise EvaluationError(
                f"The report could not be written to {_display(output_path, base_dir)} "
                f"({type(error).__name__}: {error.strerror or error})."
            ) from error
        return EvaluationOutcome(output_path, report, model_load_seconds, base_dir)
    finally:
        _close_isolation(state)


# --- Console summary ----------------------------------------------------------------------------

def _value(value) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def format_summary(outcome: EvaluationOutcome) -> list[str]:
    """Counts, aggregate metrics, the report path, warnings and limitations. No text from the dataset or PDFs."""
    report = outcome.report
    aggregate = report["aggregate"]
    ranking, duplicates, latency = aggregate["ranking"], aggregate["duplicates"], aggregate["latency_ms"]
    corpus = report["corpus"]["documents"]
    summary = report["dataset"]["summary"]
    top1 = aggregate["top1_score"]
    lines = [
        "Retrieval evaluation complete (retrieval only; no answers were generated).",
        f"Questions evaluated: {aggregate['n']} (answerable {aggregate['answerable_n']}, "
        f"unanswerable {aggregate['unanswerable_n']}); excluded unreviewed translations: {summary['excluded_unreviewed']}; "
        f"provisional (unreviewed) included: {summary['accepted_unreviewed']}.",
        f"Corpus documents: {len(corpus)} ({sum(d['pages'] for d in corpus)} pages, {sum(d['chunks'] for d in corpus)} chunks).",
        f"Ranking, answerable questions only (n={ranking['n']}): Recall@5 {_value(ranking['recall_at_5'])}, "
        f"Recall@10 {_value(ranking['recall_at_10'])}, Precision@5 {_value(ranking['precision_at_5'])}, "
        f"MRR@10 {_value(ranking['mrr_at_10'])}, nDCG@5 {_value(ranking['ndcg_at_5'])}.",
        f"Duplicates at 5, all questions: repeated pages {_value(duplicates['repeated_page_rate_at_5'])}, "
        f"text overlap {_value(duplicates['text_overlap_duplicate_rate_at_5'])}.",
        f"Top-1 score mean: answerable {_value(top1['answerable']['mean'])}, unanswerable {_value(top1['unanswerable']['mean'])} "
        "(thresholds are exploratory, not calibrated).",
        f"Retrieval latency ms (after warm-up, model loading excluded): p50 {_value(latency['p50'])}, "
        f"p95 {_value(latency['p95'])}, max {_value(latency['max'])}.",
        f"Embedding model load: {outcome.model_load_seconds:.2f} s.",
        f"Report: {_display(outcome.report_path, outcome.base_dir)}",
    ]
    lines.append("Warnings:" if report["warnings"] else "Warnings: none")
    lines.extend(f"- {warning}" for warning in report["warnings"])
    lines.append("Limitations:")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return lines


# --- Command line -------------------------------------------------------------------------------

def _warmup_count(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a whole number") from None
    if not 0 <= value <= MAX_WARMUP_QUERIES:
        raise argparse.ArgumentTypeError(f"must be from 0 to {MAX_WARMUP_QUERIES}")
    return value


def _path(text: str) -> Path:
    if not text.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return Path(text)


def _output_name(text: str) -> Path:
    path = _path(text)
    if not _REPORT_NAME.fullmatch(path.name):
        raise argparse.ArgumentTypeError("the file name must use letters, digits, '.', '_' or '-' and end with .json")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.eval.run_retrieval_eval",
        description=(
            "Evaluate retrieval with the application's real upload and retrieval code, in an isolated "
            "process: an in-memory Qdrant (never the production knowledge base), no Gemini, no network, "
            "and only the locally cached embedding model. Writes a JSON report without question or document text."
        ),
        epilog=(
            "Run from the backend/ directory. Relative paths are resolved from the current directory. "
            "Exit codes: 0 success, 1 evaluation failed, 2 invalid arguments, 3 isolation refused."
        ),
    )
    parser.add_argument("--dataset", type=_path, default=DEFAULT_DATASET,
                        help="JSON Lines question file inside backend/ (default: eval/questions.jsonl)")
    parser.add_argument("--corpus", type=_path, default=DEFAULT_CORPUS,
                        help="directory of corpus PDFs (default: eval/corpus)")
    parser.add_argument("--output", type=_output_name, default=None,
                        help="report file name, written in eval/reports/ (default: retrieval-eval-<UTC time>.json); "
                             "paths outside eval/reports/ are refused and existing files are never overwritten")
    parser.add_argument("--warmup-queries", type=_warmup_count, default=DEFAULT_WARMUP_QUERIES,
                        help=f"unmeasured warm-up retrievals before timing (0-{MAX_WARMUP_QUERIES}, default {DEFAULT_WARMUP_QUERIES})")
    parser.add_argument("--include-unreviewed", action="store_true",
                        help="also evaluate Sinhala and Tamil questions whose translation is not yet reviewed "
                             "(marked provisional in the report)")
    return parser


def parse_options(argv=None) -> EvaluationOptions:
    arguments = build_parser().parse_args(argv)
    return EvaluationOptions(
        dataset=arguments.dataset,
        corpus=arguments.corpus,
        output=arguments.output,
        warmup_queries=arguments.warmup_queries,
        include_unreviewed=arguments.include_unreviewed,
    )


def main(argv=None) -> int:
    options = parse_options(argv)  # argparse exits with code 2 on invalid arguments, before any import
    try:
        isolate_process()
    except IsolationError as error:
        print(f"Isolation refused: {error}", file=sys.stderr)
        return 3
    from app.services.retrieval_service import RetrievalError

    try:
        outcome = run_evaluation(options)
    except IsolationError as error:
        print(f"Isolation failed: {error}", file=sys.stderr)
        return 3
    except (EvaluationError, DatasetValidationError, RetrievalError, ValueError, OSError) as error:
        print(f"Evaluation failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # the message could contain document text: type only
        print(f"Evaluation failed unexpectedly ({type(error).__name__}).", file=sys.stderr)
        return 1
    for line in format_summary(outcome):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
