"""Production build step: check the installation and prepare the embedding model.

Run from backend/ after installing the packages (see "Running the backend on
Render" in docs/deployment.md):

    pip install -r requirements-render.txt && python -m scripts.prepare_production

Any problem exits with an error, which fails the build, so the previous version
of the service keeps running. In order:

1. Python is 3.12.
2. PyTorch is a CPU-only build and no GPU packages are installed.
3. The embedding model is downloaded into PREPARED_MODEL_DIR, which the running
   app loads from (skipped if an earlier build already prepared it).
4. The app's own code loads that copy and returns vectors of the right size.

It never contacts Qdrant or Gemini, and prints no settings.
"""

import os
import shutil
import sys
from importlib import metadata
from pathlib import Path

from app.services import embedding_service

EXPECTED_PYTHON = (3, 12)
VECTOR_SIZE = 384  # a test checks this equals app.database.qdrant_client.VECTOR_SIZE
GPU_PACKAGE_PREFIXES = ("nvidia-", "cuda-", "triton")
# Only what SentenceTransformer needs: not the ONNX/OpenVINO copies or the pickled weights.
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


class BuildCheckError(RuntimeError):
    """The production build is not usable."""


def check_python(version=sys.version_info) -> None:
    if tuple(version[:2]) != EXPECTED_PYTHON:
        raise BuildCheckError(
            f"Python 3.12 is required, but this is {version[0]}.{version[1]}. "
            "Set PYTHON_VERSION to the version in .python-version."
        )


def installed_gpu_packages() -> list[str]:
    names = {(dist.metadata["Name"] or "").lower().replace("_", "-") for dist in metadata.distributions()}
    return sorted(name for name in names if name.startswith(GPU_PACKAGE_PREFIXES))


def check_cpu_only_torch() -> str:
    """Return the PyTorch version, or raise if it is a GPU build."""
    import torch

    gpu_packages = installed_gpu_packages()
    if torch.version.cuda is not None or torch.version.hip is not None or gpu_packages:
        raise BuildCheckError(
            f"PyTorch {torch.__version__} is not a CPU-only installation "
            f"(GPU packages: {', '.join(gpu_packages) or 'none'}). Install requirements-render.txt."
        )
    return torch.__version__


def missing_model_files(directory: Path) -> list[str]:
    return [name for name in MODEL_FILES if not (directory / name).is_file()]


def download_model(directory: Path) -> bool:
    """Put the model in ``directory``. Returns False if it was already there.

    The download goes to a temporary folder that is renamed only when complete,
    so an interrupted build never leaves a partial model where the app looks.
    """
    if directory.is_dir() and not missing_model_files(directory):
        return False

    from huggingface_hub import snapshot_download

    partial = directory.with_name(directory.name + ".partial")
    if directory.exists():  # incomplete
        shutil.rmtree(directory)
    # A partial folder from an interrupted run is kept: huggingface_hub checks its files and resumes.
    snapshot_download(
        embedding_service.MODEL_NAME,
        revision=embedding_service.MODEL_REVISION,
        local_dir=partial,
        allow_patterns=list(MODEL_FILES),
        token=False,  # public model: never send a token
    )
    missing = missing_model_files(partial)
    if missing:
        raise BuildCheckError(f"The downloaded model is incomplete (missing {', '.join(missing)}).")
    shutil.rmtree(partial / ".cache", ignore_errors=True)  # download bookkeeping
    partial.rename(directory)
    return True


def check_embeddings() -> None:
    """Load the prepared model through the app's own code and check its output."""
    vectors = [
        embedding_service.generate_query_embedding("flood safety"),
        *embedding_service.generate_document_embeddings(["Move to higher ground."]),
    ]
    sizes = {len(vector) for vector in vectors}
    if sizes != {VECTOR_SIZE}:
        raise BuildCheckError(f"Expected {VECTOR_SIZE}-dimensional vectors, got {sorted(sizes)}.")


def main() -> int:
    try:
        check_python()
        print(f"Python {sys.version.split()[0]}: OK")
        print(f"PyTorch {check_cpu_only_torch()}, CPU only: OK")
        downloaded = download_model(embedding_service.PREPARED_MODEL_DIR)
        print(f"Embedding model {'downloaded' if downloaded else 'already prepared'}: OK")
        check_embeddings()
        print(f"Model loads from the prepared copy, {VECTOR_SIZE} dimensions: OK")
    except BuildCheckError as error:
        print(f"Production build check failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    sys.exit(main())
