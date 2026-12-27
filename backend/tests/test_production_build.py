"""Production build: Python pin, locked CPU-only packages, and the prepared embedding model.

Nothing is downloaded or installed: Hugging Face, PyTorch and SentenceTransformer
are replaced with fakes.
"""

import logging
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

from app.database.qdrant_client import VECTOR_SIZE
from app.services import embedding_service
from scripts import prepare_production as build

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPOSITORY_DIR = BACKEND_DIR.parent
REAL_GET_EMBEDDING_MODEL = embedding_service.get_embedding_model  # before conftest.py replaces it


def pins(filename):
    """{package: version} for every `name==version` line."""
    found = re.findall(r"^([A-Za-z0-9._-]+)==(\S+)", (BACKEND_DIR / filename).read_text(), re.MULTILINE)
    return {name.lower().replace("_", "-"): version for name, version in found}


# --- Python version and locked packages -----------------------------------------

def test_python_pin_is_an_exact_3_12_version():
    assert re.fullmatch(r"3\.12\.\d+\n", (REPOSITORY_DIR / ".python-version").read_text())


def test_lock_has_every_direct_dependency_at_the_same_version():
    direct, locked = pins("requirements.txt"), pins("requirements-render.txt")
    assert direct and {name: locked.get(name) for name in direct} == direct
    assert locked["pymupdf"].startswith("1.")  # a range (>=1.24,<2) in requirements.txt


def test_lock_uses_cpu_only_torch_from_the_official_index():
    text = (BACKEND_DIR / "requirements-render.txt").read_text()
    locked = pins("requirements-render.txt")
    assert locked["torch"].endswith("+cpu")
    assert [name for name in locked if name.startswith(build.GPU_PACKAGE_PREFIXES)] == []
    options = [line for line in text.splitlines() if line.startswith("-")]
    assert options == ["--extra-index-url https://download.pytorch.org/whl/cpu"]


def test_every_locked_package_has_a_hash():
    text = (BACKEND_DIR / "requirements-render.txt").read_text()
    entries = re.split(r"^(?=[A-Za-z0-9])", text, flags=re.MULTILINE)[1:]
    assert len(entries) == len(pins("requirements-render.txt"))
    assert [entry.split()[0] for entry in entries if "--hash=sha256:" not in entry] == []


# --- Loading the prepared model ---------------------------------------------------

@pytest.fixture
def loads(monkeypatch, tmp_path):
    """Real loader, fake SentenceTransformer; returns the recorded constructor calls."""
    calls = []
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = lambda *args, **kwargs: calls.append((args, kwargs)) or object()
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    monkeypatch.setattr(embedding_service, "PREPARED_MODEL_DIR", tmp_path / "model")
    monkeypatch.setattr(embedding_service, "_cached_model_dir", lambda: tmp_path / "cached")
    REAL_GET_EMBEDDING_MODEL.cache_clear()
    yield calls
    REAL_GET_EMBEDDING_MODEL.cache_clear()


def test_prepared_model_is_loaded_from_local_files_only(loads, tmp_path):
    (tmp_path / "model").mkdir()
    REAL_GET_EMBEDDING_MODEL()
    assert loads == [((str(tmp_path / "model"),), {"local_files_only": True})]


@pytest.mark.parametrize("public, warnings", [("true", 1), ("false", 0)])
def test_without_a_prepared_model_the_cached_one_is_loaded_and_public_mode_warns(
    loads, monkeypatch, caplog, tmp_path, public, warnings
):
    monkeypatch.setenv("PUBLIC_DEPLOYMENT", public)
    with caplog.at_level(logging.WARNING, logger=embedding_service.__name__):
        REAL_GET_EMBEDDING_MODEL()
    assert loads == [((str(tmp_path / "cached"),), {"local_files_only": True})]
    assert len(caplog.records) == warnings


def test_prepared_model_is_inside_the_backend_folder_and_named_by_revision():
    directory = embedding_service.PREPARED_MODEL_DIR
    assert directory == BACKEND_DIR / ".model" / embedding_service.MODEL_REVISION


def test_prepared_model_uses_the_evaluated_revision():
    from app.eval.run_retrieval_eval import EXPECTED_MODEL_NAME, EXPECTED_MODEL_SNAPSHOT

    assert (embedding_service.MODEL_NAME, embedding_service.MODEL_REVISION) == (
        EXPECTED_MODEL_NAME, EXPECTED_MODEL_SNAPSHOT,
    )


def test_app_and_build_step_need_the_same_model_files():
    assert embedding_service.MODEL_FILES == build.MODEL_FILES


def test_model_weights_are_ignored_by_git():
    result = subprocess.run(
        ["git", "check-ignore", "-q", "backend/.model/revision/model.safetensors"], cwd=REPOSITORY_DIR
    )
    assert result.returncode == 0


# --- The build step -----------------------------------------------------------------

def test_only_python_3_12_is_accepted():
    build.check_python((3, 12, 0))
    for version in ((3, 11, 9), (3, 13, 0), (3, 14, 10)):
        with pytest.raises(build.BuildCheckError, match="Python 3.12 is required"):
            build.check_python(version)


@pytest.mark.parametrize(
    "cuda, hip, packages, accepted",
    [(None, None, [], True), ("12.8", None, [], False), (None, "6.4", [], False), (None, None, ["nvidia-cublas"], False)],
)
def test_gpu_installations_are_refused(monkeypatch, cuda, hip, packages, accepted):
    torch = types.ModuleType("torch")
    torch.__version__ = "2.15.0"
    torch.version = types.SimpleNamespace(cuda=cuda, hip=hip)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setattr(build, "installed_gpu_packages", lambda: packages)
    if accepted:
        assert build.check_cpu_only_torch() == "2.15.0"
    else:
        with pytest.raises(build.BuildCheckError, match="not a CPU-only installation"):
            build.check_cpu_only_torch()


@pytest.fixture
def downloads(monkeypatch):
    """Fake huggingface_hub.snapshot_download that writes the requested files."""
    calls = []
    skipped = []

    def snapshot_download(name, **options):
        calls.append((name, options))
        for file in options["allow_patterns"]:
            if file not in skipped:
                path = Path(options["local_dir"]) / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("new")

    module = types.ModuleType("huggingface_hub")
    module.snapshot_download = snapshot_download
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    return types.SimpleNamespace(calls=calls, skipped=skipped)


def test_download_uses_the_pinned_revision_without_a_token_and_is_reused(downloads, tmp_path):
    directory = tmp_path / "model"
    assert build.download_model(directory) is True
    assert build.download_model(directory) is False

    [(name, options)] = downloads.calls
    assert name == embedding_service.MODEL_NAME
    assert options["revision"] == embedding_service.MODEL_REVISION
    assert options["token"] is False
    assert build.missing_model_files(directory) == []
    assert [path.name for path in tmp_path.iterdir()] == ["model"]  # no partial folder left


def test_incomplete_download_fails_and_is_never_used(downloads, tmp_path):
    downloads.skipped.append("model.safetensors")
    with pytest.raises(build.BuildCheckError, match="missing model.safetensors"):
        build.download_model(tmp_path / "model")
    assert not (tmp_path / "model").exists()


def test_interrupted_download_is_resumed(downloads, tmp_path):
    downloads.skipped.append("model.safetensors")
    with pytest.raises(build.BuildCheckError):
        build.download_model(tmp_path / "model")
    downloads.skipped.clear()
    marker = tmp_path / "model.partial" / "already-downloaded"
    marker.write_text("kept")

    assert build.download_model(tmp_path / "model") is True
    assert (tmp_path / "model" / "already-downloaded").exists()


def test_damaged_prepared_model_is_downloaded_again(downloads, tmp_path):
    directory = tmp_path / "model"
    directory.mkdir()
    (directory / "config.json").write_text("old")
    assert build.download_model(directory) is True
    assert (directory / "config.json").read_text() == "new"


def test_wrong_vector_size_fails_the_build(monkeypatch):
    assert build.VECTOR_SIZE == VECTOR_SIZE
    monkeypatch.setattr(embedding_service, "generate_query_embedding", lambda text: [0.0] * VECTOR_SIZE)
    monkeypatch.setattr(embedding_service, "generate_document_embeddings", lambda texts: [[0.0] * 768])
    with pytest.raises(build.BuildCheckError, match="Expected 384"):
        build.check_embeddings()


def test_a_failed_check_gives_a_failing_exit_code(monkeypatch, capsys):
    def fail():
        raise build.BuildCheckError("reason")

    monkeypatch.setattr(build, "check_python", fail)
    assert build.main() == 1
    assert "Production build check failed: reason" in capsys.readouterr().err
