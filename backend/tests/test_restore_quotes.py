"""eval/restore_quotes.py rebuilds the datasets exactly, or writes nothing.

The PDFs are made here from invented text. The last test uses the real PDFs and
original datasets, which are not in the repository; it is skipped without them.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

import pymupdf
import pytest

from app.eval.dataset import FIELDS, load_questions

EVAL = Path(__file__).resolve().parents[1] / "eval"
PUBLIC = EVAL / "public"

_spec = importlib.util.spec_from_file_location("restore_quotes", EVAL / "restore_quotes.py")
restore_quotes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(restore_quotes)
RestoreError = restore_quotes.RestoreError

QUOTE = "the wooden villagers ring a bell"
PAGE = f"In the toy village\n{QUOTE.replace(' a ', chr(10) + 'a ')} when it rains."  # the quote crosses a line end
SOURCES = json.loads((PUBLIC / "sources.json").read_text(encoding="utf-8"))
DATASETS = tuple(SOURCES["datasets"])


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def lines(records):
    return "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records).encode("utf-8")


class Project:
    """A small public folder, its PDF and the dataset that must come back."""

    def __init__(self, folder):
        self.public, self.corpus, self.output = folder / "public", folder / "corpus", folder / "output"
        self.public.mkdir()
        self.corpus.mkdir()
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), PAGE)
            self.pdf = document.tobytes()
        (self.corpus / "toy.pdf").write_bytes(self.pdf)

        start = " ".join(PAGE.split()).index(QUOTE)
        self.label = {"filename": "toy.pdf", "page": 1, "grade": 2, "position": [start, start + len(QUOTE)],
                      "evidence_sha256": sha256(QUOTE.encode())}
        base = {"id": "si-1", "question": "ගංවතුර?", "relevant": [self.label], "notes": "kept"}
        self.original = lines([
            base | {"relevant": [{"filename": "toy.pdf", "page": 1, "grade": 2, "evidence": QUOTE}]},
            base | {"id": "si-2", "relevant": []},
        ])
        self.records = [base, base | {"id": "si-2", "relevant": []}]
        self.sources = {
            "datasets": {"toy.jsonl": {"questions": 2, "restored_sha256": sha256(self.original)}},
            "documents": [{"filename": "toy.pdf", "sha256": sha256(self.pdf)},
                          {"filename": "not-needed.pdf", "sha256": "0" * 64}],
        }
        self.save()

    def save(self):
        (self.public / "toy.jsonl").write_bytes(lines(self.records))
        (self.public / "sources.json").write_text(json.dumps(self.sources), encoding="utf-8")

    def run(self):
        restore_quotes.main(
            ["--public", str(self.public), "--corpus", str(self.corpus), "--output", str(self.output)]
        )


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path)


def test_dataset_is_rebuilt_byte_for_byte(project, capsys):
    project.run()

    assert (project.output / "toy.jsonl").read_bytes() == project.original
    assert QUOTE not in capsys.readouterr().out


def test_existing_file_is_never_overwritten(project):
    project.output.mkdir()
    (project.output / "toy.jsonl").write_bytes(b"mine")

    with pytest.raises(SystemExit, match="Nothing was written"):
        project.run()
    assert (project.output / "toy.jsonl").read_bytes() == b"mine"


def test_one_existing_file_stops_all_of_them(tmp_path):
    (tmp_path / "b.jsonl").write_bytes(b"mine")

    with pytest.raises(RestoreError, match="b.jsonl"):
        restore_quotes.write_new({"a.jsonl": b"new", "b.jsonl": b"new"}, tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["b.jsonl"]
    assert (tmp_path / "b.jsonl").read_bytes() == b"mine"


def test_link_to_a_file_elsewhere_is_not_followed(tmp_path):
    (tmp_path / "a.jsonl").symlink_to(tmp_path / "elsewhere.jsonl")

    with pytest.raises(RestoreError, match="a.jsonl"):
        restore_quotes.write_new({"a.jsonl": b"new"}, tmp_path)
    assert not (tmp_path / "elsewhere.jsonl").exists()


def test_file_that_appears_while_writing_is_not_overwritten(tmp_path, monkeypatch):
    (tmp_path / "a.jsonl").write_bytes(b"mine")
    monkeypatch.setattr(restore_quotes.os.path, "lexists", lambda path: False)

    with pytest.raises(FileExistsError):
        restore_quotes.write_new({"a.jsonl": b"new"}, tmp_path)
    assert (tmp_path / "a.jsonl").read_bytes() == b"mine"


def _missing_pdf(project):
    (project.corpus / "toy.pdf").unlink()


def _other_pdf(project):
    (project.corpus / "toy.pdf").write_bytes(project.pdf + b"\n")


def _unlisted_pdf(project):
    del project.sources["documents"][0]


def _moved_position(project):
    project.label["position"] = [value + 1 for value in project.label["position"]]


def _missing_page(project):
    project.label["page"] = 2


def _changed_question(project):
    project.records[1]["question"] = "Something else?"


@pytest.mark.parametrize("change, message", [
    (_missing_pdf, "toy.pdf: not found"),
    (_other_pdf, "toy.pdf: not the same file"),
    (_unlisted_pdf, "does not list: toy.pdf"),
    (_moved_position, "toy.pdf page 1 is different"),
    (_missing_page, "toy.pdf page 2 is different"),
    (_changed_question, "toy.jsonl: the rebuilt dataset is not identical"),
])
def test_any_mismatch_stops_the_run_before_anything_is_written(project, change, message):
    change(project)
    project.save()

    with pytest.raises(SystemExit) as stopped:
        project.run()
    assert message in str(stopped.value)
    assert "wooden" not in str(stopped.value)
    assert not project.output.exists()


# --- The published files ----------------------------------------------------------

def public_records(name):
    return [json.loads(line) for line in (PUBLIC / name).read_text(encoding="utf-8").splitlines()]


def test_public_files_hold_171_questions_and_189_labels_without_quotes():
    records = [record for name in DATASETS for record in public_records(name)]
    labels = [label for record in records for label in record["relevant"]]

    assert (len(records), len(labels)) == (171, 189)
    assert len({record["id"] for record in records}) == 171
    assert all(tuple(record) == FIELDS for record in records)
    for label in labels:
        assert set(label) == {"filename", "page", "grade", "position", "evidence_sha256"}
        start, end = label["position"]
        assert 0 <= start < end


def test_sources_describe_every_document_and_dataset():
    assert {name: entry["questions"] for name, entry in SOURCES["datasets"].items()} == {
        name: len(public_records(name)) for name in DATASETS
    }
    labelled = {label["filename"] for name in DATASETS for record in public_records(name) for label in record["relevant"]}
    assert labelled == {document["filename"] for document in SOURCES["documents"] if document["has_labels"]}
    for document in SOURCES["documents"]:
        assert len(document["sha256"]) == 64
        assert document["url"].startswith("https://")
        assert all(document[field] for field in ("title", "publisher", "reuse"))
        assert document["link_check"]["date"] and document["link_check"]["result"]


def test_real_datasets_are_rebuilt_byte_for_byte(tmp_path):
    needed = [EVAL / "corpus" / d["filename"] for d in SOURCES["documents"] if d["has_labels"]]
    originals = [EVAL / name for name in DATASETS]
    if missing := [path.name for path in needed + originals if not path.is_file()]:
        pytest.skip(f"not in the repository: {', '.join(missing)}")
    before = [path.read_bytes() for path in originals]

    restore_quotes.main(["--output", str(tmp_path / "restored")])

    assert [(tmp_path / "restored" / name).read_bytes() for name in DATASETS] == before
    assert [path.read_bytes() for path in originals] == before
    for name in DATASETS:
        load_questions(tmp_path / "restored" / name, include_unreviewed=True)
