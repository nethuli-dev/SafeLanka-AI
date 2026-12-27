"""Rebuild the evaluation datasets from the public files and your own copies of the PDFs.

    cd backend
    python eval/restore_quotes.py                  # writes to eval/tmp/restored/
    python eval/restore_quotes.py --output eval    # where compare_chunking.py reads them

The datasets label answers with short exact quotes from other organisations'
documents. Permission to republish that text is not confirmed, so the files in
``eval/public/`` give each quote as a position on its page plus a SHA-256
checksum. This script reads the quotes back from the PDFs.

You need exactly the same PDFs, in ``eval/corpus/``. ``eval/public/sources.json``
lists their publishers, checksums and links. Being able to download a PDF does
not mean that you may redistribute it, or the rebuilt datasets: keep both local.

Existing files are never overwritten, and nothing is written unless every PDF,
every quote and every finished dataset matches its checksum. No network, Qdrant
or Gemini. Positions count characters of the page text as the application
extracts and cleans it, after ``normalize_for_quote_match``.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL.parent))

from app.eval.dataset import normalize_for_quote_match  # noqa: E402
from app.services.pdf_service import extract_pdf_pages  # noqa: E402
from app.services.text_cleaner import clean_text  # noqa: E402


class RestoreError(Exception):
    """The datasets cannot be rebuilt exactly. Messages never contain document text."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_quote(label: dict, page_texts: dict) -> str:
    """The quote a label points to. ``page_texts`` maps (filename, page) to cleaned page text."""
    name, page = label["filename"], label["page"]
    start, end = label["position"]
    quote = normalize_for_quote_match(page_texts.get((name, page), ""))[start:end]
    if sha256(quote.encode("utf-8")) != label["evidence_sha256"]:
        raise RestoreError(
            f"The text at the labelled position on {name} page {page} is different. The PDF is the same, "
            "so PyMuPDF probably extracts it differently: try the version named in sources.json."
        )
    return quote


def load_page_texts(corpus: Path, expected: dict) -> dict:
    """Read the PDFs named in ``expected`` (filename to SHA-256), after checking each one."""
    page_texts, problems = {}, []
    for name, checksum in sorted(expected.items()):
        path = corpus / name
        if not path.is_file():
            problems.append(f"{name}: not found in {corpus}")
            continue
        data = path.read_bytes()
        if sha256(data) != checksum:
            problems.append(f"{name}: not the same file as the one the labels were written for")
            continue
        for page in extract_pdf_pages(data)["pages"]:
            page_texts[name, page["page_number"]] = clean_text(page["text"])
    if problems:
        raise RestoreError("The source PDFs do not match sources.json:\n- " + "\n- ".join(problems))
    return page_texts


def restore(public: Path, corpus: Path) -> dict[str, bytes]:
    """The rebuilt datasets by file name, each checked against its checksum. Writes nothing."""
    sources = json.loads((public / "sources.json").read_text(encoding="utf-8"))
    checksums = {document["filename"]: document["sha256"] for document in sources["documents"]}
    datasets = {
        name: [json.loads(line) for line in (public / name).read_text(encoding="utf-8").splitlines()]
        for name in sources["datasets"]
    }
    used = {label["filename"] for records in datasets.values() for record in records for label in record["relevant"]}
    if unknown := sorted(used - checksums.keys()):
        raise RestoreError(f"sources.json does not list: {', '.join(unknown)}")
    page_texts = load_page_texts(corpus, {name: checksums[name] for name in used})

    restored = {}
    for name, records in datasets.items():
        for record in records:
            record["relevant"] = [
                {"filename": label["filename"], "page": label["page"], "grade": label["grade"],
                 "evidence": read_quote(label, page_texts)}
                for label in record["relevant"]
            ]
        data = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records).encode("utf-8")
        if sha256(data) != sources["datasets"][name]["restored_sha256"]:
            raise RestoreError(f"{name}: the rebuilt dataset is not identical to the original.")
        restored[name] = data
    return restored


def write_new(files: dict[str, bytes], folder: Path) -> None:
    """Write every file, or none if any of them already exists."""
    if existing := [name for name in files if os.path.lexists(folder / name)]:
        raise RestoreError(f"Nothing was written: {folder} already contains {', '.join(existing)}.")
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        with open(folder / name, "xb") as output:  # "x" fails if the file exists
            output.write(data)


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--public", type=Path, default=EVAL / "public", help="folder with the public files")
    parser.add_argument("--corpus", type=Path, default=EVAL / "corpus", help="folder with your copies of the PDFs")
    parser.add_argument("--output", type=Path, default=EVAL / "tmp" / "restored", help="folder for the new files")
    options = parser.parse_args(arguments)
    try:
        files = restore(options.public, options.corpus)
        write_new(files, options.output)
    except (RestoreError, OSError) as error:
        raise SystemExit(str(error)) from None
    for name, data in files.items():
        print(f"{options.output / name}: {data.count(b'\n')} questions, identical to the original")


if __name__ == "__main__":
    main()
