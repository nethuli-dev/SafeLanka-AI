import logging
import os
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path


logger = logging.getLogger(__name__)

MODEL_NAME = "intfloat/multilingual-e5-small"
# The exact version of the model prepared for production: the one every local
# test and retrieval evaluation has used.
MODEL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"

# Where scripts/prepare_production.py puts the model during the production
# build. It is inside the project folder because that is what the host deploys;
# the Hugging Face cache in the home directory may not be. The revision is part
# of the path, so a model left over from an older build is never used. Ignored
# by Git, and normally absent on a development computer.
PREPARED_MODEL_DIR = Path(__file__).resolve().parents[2] / ".model" / MODEL_REVISION

# Every file SentenceTransformer needs, as in scripts/prepare_production.py.
MODEL_FILES = (
    "modules.json",
    "config.json",
    "sentence_bert_config.json",
    "1_Pooling/config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "sentencepiece.bpe.model",
)

# Longest wait for each network step (connecting, or the next piece of data).
DOWNLOAD_STEP_TIMEOUT_SECONDS = 10
# Longest time for the whole first download (about 490 MB), whatever happens.
DOWNLOAD_TIMEOUT_SECONDS = 600
# Longest wait while another request loads or downloads the model. Loading takes
# about 10 s, so only a download makes a request give up.
MODEL_WAIT_SECONDS = 45

# Runs in a separate process, because a thread stuck on the network cannot be
# stopped but a process can. Prints only the type of an error.
#
# huggingface_hub sends some requests without a time limit and repeats others
# with its own limit of 60 s, so every request gets this app's limit instead.
# The first request only checks that Hugging Face answers: without it, a dead
# connection would be tried six times before failing.
_DOWNLOAD_SCRIPT = """
import sys
import httpx2
from huggingface_hub import hf_hub_download, hf_hub_url, is_offline_mode, set_client_factory
seconds, name, revision, *files = sys.argv[1:]
limits = httpx2.Timeout(float(seconds)).as_dict()

def limit(request):
    request.extensions["timeout"] = limits

def client():
    return httpx2.Client(follow_redirects=True, event_hooks={"request": [limit]})

try:
    if is_offline_mode():
        raise ConnectionError("HF_HUB_OFFLINE is set")
    set_client_factory(client)
    with client() as check:
        check.head(hf_hub_url(name, files[0], revision=revision))
    for file in files:
        hf_hub_download(name, file, revision=revision, token=False)
except Exception as error:
    print(type(error).__name__)
    sys.exit(1)
"""

_model_lock = threading.Lock()


class EmbeddingModelError(Exception):
    """The embedding model is not available. Messages hold no user text."""


def _cached_model_dir() -> Path | None:
    """The folder of the complete pinned model in the Hugging Face cache, or None. Never uses the network."""
    from huggingface_hub import try_to_load_from_cache

    paths = [try_to_load_from_cache(MODEL_NAME, name, revision=MODEL_REVISION) for name in MODEL_FILES]
    # A missing file is None, or a marker object if it is known not to exist.
    if not all(isinstance(path, str) for path in paths):
        return None
    return Path(paths[MODEL_FILES.index("modules.json")]).parent


def _download_model() -> None:
    """Download the pinned model into the Hugging Face cache, or raise EmbeddingModelError in limited time."""
    environment = {
        **os.environ,
        # Plain HTTPS: the limit for each step does not reach the Xet downloader.
        "HF_HUB_DISABLE_XET": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
    }
    try:
        result = subprocess.run(
            [
                sys.executable, "-I", "-c", _DOWNLOAD_SCRIPT,
                str(DOWNLOAD_STEP_TIMEOUT_SECONDS), MODEL_NAME, MODEL_REVISION, *MODEL_FILES,
            ],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=DOWNLOAD_TIMEOUT_SECONDS,  # the process is stopped when time is up
        )
    except subprocess.TimeoutExpired:
        logger.error("Embedding model download stopped after %s s.", DOWNLOAD_TIMEOUT_SECONDS)
        raise EmbeddingModelError("The embedding model download took too long.") from None
    except OSError as error:
        logger.error("Embedding model download could not start: %s", type(error).__name__)
        raise EmbeddingModelError("The embedding model could not be downloaded.") from error
    if result.returncode != 0:
        logger.error("Embedding model download failed: %s", result.stdout.strip()[:100] or "unknown error")
        raise EmbeddingModelError("The embedding model could not be downloaded.")


def _local_model_dir() -> Path:
    """The model's folder on this computer. Downloads the model only if files are missing."""
    if PREPARED_MODEL_DIR.is_dir():
        return PREPARED_MODEL_DIR

    from app.core.config import is_public_deployment

    if is_public_deployment():
        logger.warning(
            "The embedding model was not prepared during the build; "
            "loading it from the Hugging Face cache or downloading it now."
        )

    directory = _cached_model_dir()
    if directory is None:
        logger.warning("The embedding model is not on this computer; downloading it now (about 490 MB).")
        _download_model()
        directory = _cached_model_dir()
        if directory is None:
            logger.error("Embedding model files are still missing after the download.")
            raise EmbeddingModelError("The downloaded embedding model is incomplete.")
    return directory


@lru_cache(maxsize=1)
def _load_embedding_model():
    directory = _local_model_dir()

    # Imported here rather than at module level: sentence-transformers pulls in
    # PyTorch (about 5 s), which only the first embedding request needs.
    from sentence_transformers import SentenceTransformer

    # A folder, not the model's name: given the name, the library asks Hugging
    # Face about it first, without a time limit, even when every file is cached.
    return SentenceTransformer(str(directory), local_files_only=True)


def get_embedding_model():
    """
    Load the embedding model once and reuse it.

    lru_cache alone does not stop two threads that miss the cache at the same
    time from each loading a model, so the cached call is made under a lock.
    A failed load raises and is not cached, so the next call tries again.
    Waiting for the lock is limited, so requests never queue up without end.
    """
    if not _model_lock.acquire(timeout=MODEL_WAIT_SECONDS):
        logger.error("Gave up waiting for the embedding model after %s s.", MODEL_WAIT_SECONDS)
        raise EmbeddingModelError("The embedding model is still being prepared.")
    try:
        return _load_embedding_model()
    finally:
        _model_lock.release()


get_embedding_model.cache_clear = _load_embedding_model.cache_clear


def generate_document_embeddings(texts: list[str]) -> list[list[float]]:
    """
    Convert document chunks into vectors.
    """

    model = get_embedding_model()

    passages = [
        f"passage: {text}"
        for text in texts
    ]

    embeddings = model.encode(
        passages,
        normalize_embeddings=True
    )

    return embeddings.tolist()


def generate_query_embedding(query: str) -> list[float]:
    """
    Convert a user's question into a vector.
    """

    model = get_embedding_model()

    embedding = model.encode(
        [f"query: {query}"],
        normalize_embeddings=True
    )

    return embedding[0].tolist()