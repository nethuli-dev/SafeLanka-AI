"""Compare ways of splitting documents into passages, offline (milestone M4).

    cd backend
    venv312/bin/python eval/compare_chunking.py --output /path/to/new-results.json

Uses the real PDF extraction, cleaning, splitter and locally cached embedding
model. Passages are ranked by exact cosine similarity in memory, as Qdrant does
for a collection this small. No Qdrant, no Gemini, no network: the network
guard of the evaluation runner is installed before the application is imported.

Every question set is scored at several nearby passage sizes ("jitter"),
because moving all the cuts by a few characters changes the scores noticeably.
A single setting says little; compare the averages.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.eval import run_retrieval_eval as runner  # noqa: E402  (imports nothing unsafe)

os.environ.update(runner.ISOLATION_ENVIRONMENT)
runner.install_network_guard()

import numpy as np  # noqa: E402

from app.eval.dataset import check_evidence_quotes, load_questions, normalize_for_quote_match  # noqa: E402
from app.services.chunking_service import create_chunks  # noqa: E402
from app.services.embedding_service import generate_document_embeddings, generate_query_embedding  # noqa: E402
from app.services.pdf_service import extract_pdf_pages  # noqa: E402
from app.services.text_cleaner import clean_text  # noqa: E402
from restore_quotes import RestoreError, read_quote  # noqa: E402

DATASETS = ("questions.jsonl", "questions-multilingual-draft.jsonl", "questions-m4-draft.jsonl")
DEMO_DOCUMENTS = (
    "nbro-monsoon-landslide-preparedness-en-2021.pdf",
    "readygov-flood-info-sheet-en-2024.pdf",
    "readygov-thunderstorm-lightning-hail-info-sheet-en-2024.pdf",
    "readygov-tsunami-info-sheet-en-2024.pdf",
)
JITTER = (-20, -10, 0, 10, 20)
TOP_K = 5
SAME_TEXT_CHARS = 4000  # about five passages of 800 characters
# The end of the NBRO list of warning signs, by position: see eval/restore_quotes.py.
SIGNS_LABEL = {
    "filename": "nbro-monsoon-landslide-preparedness-en-2021.pdf", "page": 4, "position": [2234, 2313],
    "evidence_sha256": "d8cb81ed660a6bed084f137d22446272c0143adbb8e00d7b7d2981c72c55cb60",
}
SIGNS_QUESTIONS = {
    "en": ("What are the warning signs of a landslide?", "How do I know a landslide is coming?",
           "What are the signs before a landslide?"),
    "si": ("නායයෑමක අනතුරු ඇඟවීමේ සලකුණු මොනවාද?", "නායයෑමක් සිදු වීමට පෙර පෙනෙන ලක්ෂණ මොනවාද?"),
    "ta": ("நிலச்சரிவின் எச்சரிக்கை அறிகுறிகள் என்ன?", "மண்சரிவு ஏற்படுவதற்கு முன் தெரியும் அறிகுறிகள் என்ன?"),
}


def old_chunks(pages, chunk_size=800, overlap=120, whole_words=False):
    """The splitter before M3 (commit 3e7b2cc), kept here for comparison only.

    ``whole_words`` moves each start to the next word and changes nothing else.
    """
    chunks = []
    for page in pages:
        text, start, index = page["text"], 0, 0
        if not text.strip():
            continue
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start, end)
                if boundary > start + int(chunk_size * 0.6):
                    end = boundary
            piece = text[start:end].strip()
            if piece:
                chunks.append({"chunk_id": f"page-{page['page_number']}-chunk-{index}",
                               "page_number": page["page_number"], "text": piece})
                index += 1
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
            while whole_words and start < end and not text[start - 1].isspace():
                start += 1
    return chunks


def old_whole_words(pages, chunk_size, overlap):
    return old_chunks(pages, chunk_size, overlap, whole_words=True)


SPLITTERS = {"old": old_chunks, "old, whole words": old_whole_words, "M3": create_chunks}
CONFIGURATIONS = (
    ("old", 800, 120), ("old, whole words", 800, 120), ("old", 600, 90), ("old", 1000, 150),
    ("M3", 400, 60), ("M3", 500, 75), ("M3", 600, 90), ("M3", 700, 105), ("M3", 800, 120),
    ("M3", 900, 135), ("M3", 1000, 150), ("M3", 1200, 180),
    ("M3", 800, 0), ("M3", 800, 60), ("M3", 800, 200), ("M3", 800, 300),
    ("M3", 600, 0), ("M3", 600, 150), ("M3", 600, 220),
)


class Embedder:
    """Embeds each distinct text once; optionally keeps the vectors in a file."""

    def __init__(self, cache_file=None):
        self.file, self.vectors = cache_file, {}
        if cache_file and cache_file.exists():
            with np.load(cache_file) as saved:
                self.vectors = {key: saved[key] for key in saved.files}

    @staticmethod
    def key(text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def add(self, texts):
        new = sorted({t for t in texts if self.key(t) not in self.vectors}, key=len)
        for start in range(0, len(new), 64):
            batch = new[start:start + 64]
            for text, vector in zip(batch, generate_document_embeddings(batch)):
                self.vectors[self.key(text)] = np.array(vector)
        if new and self.file:
            np.savez(self.file, **self.vectors)
        return len(new)

    def matrix(self, texts):
        return np.array([self.vectors[self.key(t)] for t in texts])


def integrity(chunks, page_texts):
    """How many passages start or end inside a word, and end at a sentence."""
    starts = ends = sentences = 0
    for name, page, text in chunks:
        source = page_texts[name, page]
        at = source.index(text)
        after = at + len(text)
        starts += at > 0 and not source[at - 1].isspace()
        ends += after < len(source) and not source[after].isspace()
        sentences += text.rstrip("\"'”’)]").endswith((".", "!", "?"))
    sizes = [len(c[2]) for c in chunks]
    return {"passages": len(chunks), "start_inside_word": starts, "end_inside_word": ends,
            "end_at_sentence": round(sentences / len(chunks), 3), "median_length": float(np.median(sizes)),
            "shortest": min(sizes)}


def score(question, vector, chunks, matrix, normalized):
    """Scores of one question. Pages and passages are both checked."""
    similarity = matrix @ vector
    order = np.argsort(-similarity, kind="stable")
    result = {"top1": float(similarity[order[0]])}
    if not question.answerable:
        return result
    wanted = {(r.filename, r.page) for r in question.relevant}
    answers = [normalize_for_quote_match(r.evidence) for r in question.relevant if r.grade == 2]
    pages = [chunks[i][:2] for i in order]
    rank = next((n for n, page in enumerate(pages[:10], 1) if page in wanted), None)
    has_answer = [any(a in normalized[i] for a in answers) for i in order]
    used, shown = 0, []
    for i, found in zip(order, has_answer):
        used += len(chunks[i][2])
        if used > SAME_TEXT_CHARS and shown:
            break
        shown.append(found)
    result |= {
        "recall5": len(wanted & set(pages[:TOP_K])) / len(wanted),
        "mrr10": 1 / rank if rank else 0.0,
        "page1": float(pages[0] in wanted),
        "answer5": float(any(has_answer[:TOP_K])),
        "answer_mrr10": next((1 / n for n, f in enumerate(has_answer[:10], 1) if f), 0.0),
        "answer_same_text": float(any(shown)),
        "answer_whole": float(any(has_answer)),
    }
    return result


def evaluate(chunks, questions, query_vectors, embedder, signs):
    texts = [c[2] for c in chunks]
    matrix, normalized = embedder.matrix(texts), [normalize_for_quote_match(t) for t in texts]
    scores = {q.id: score(q, query_vectors[q.id], chunks, matrix, normalized) for q in questions}
    ranks = {}
    for language, wordings in SIGNS_QUESTIONS.items():
        ranks[language] = []
        for wording in wordings:
            order = np.argsort(-(matrix @ query_vectors[wording]), kind="stable")
            ranks[language].append(next((n for n, i in enumerate(order, 1) if signs in normalized[i]), None))
    return scores, ranks


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True, help="new JSON file (never overwritten)")
    parser.add_argument("--corpus", choices=("demo", "all"), default="demo",
                        help="the four demonstration documents, or every PDF in eval/corpus as extra distractors")
    parser.add_argument("--only", nargs="*", default=None, help='for example "M3:800:120" "old:800:120"')
    parser.add_argument("--jitter", type=int, nargs="*", default=list(JITTER))
    parser.add_argument("--cache", type=Path, default=None, help="optional .npz file that keeps the embeddings")
    options = parser.parse_args()
    if options.output.exists():
        parser.error("the output file already exists")
    configurations = CONFIGURATIONS if options.only is None else [
        (name, int(size), int(overlap)) for name, size, overlap in (item.rsplit(":", 2) for item in options.only)
    ]

    started = time.time()
    folder = BACKEND / "eval" / "corpus"
    names = DEMO_DOCUMENTS if options.corpus == "demo" else sorted(p.name for p in folder.glob("*.pdf"))
    files = {name: (folder / name).read_bytes() for name in names}
    documents = {
        name: [{"page_number": p["page_number"], "text": clean_text(p["text"])} for p in extract_pdf_pages(data)["pages"]]
        for name, data in files.items()
    }
    page_texts = {(name, p["page_number"]): p["text"] for name, pages in documents.items() for p in pages}

    questions, part = [], {}
    for file in DATASETS:
        for question in load_questions(BACKEND / "eval" / file, include_unreviewed=True).questions:
            questions.append(question)
            part[question.id] = "new" if "m4" in file else "earlier"
    problems = check_evidence_quotes(questions, page_texts)
    if problems:
        raise SystemExit("\n".join(map(str, problems)))
    try:
        signs = read_quote(SIGNS_LABEL, page_texts)
    except RestoreError as error:
        raise SystemExit(str(error)) from None

    embedder = Embedder(options.cache)
    query_vectors = {q.id: np.array(generate_query_embedding(q.question)) for q in questions}
    for wording in (w for group in SIGNS_QUESTIONS.values() for w in group):
        query_vectors[wording] = np.array(generate_query_embedding(wording))

    chunked = {}
    for name, size, overlap in configurations:
        for shift in options.jitter:
            chunked[name, size, overlap, shift] = [
                (file, c["page_number"], c["text"])
                for file, pages in documents.items() for c in SPLITTERS[name](pages, size + shift, overlap)
            ]
    embedded = embedder.add(c[2] for chunks in chunked.values() for c in chunks)

    results = []
    for (name, size, overlap, shift), chunks in chunked.items():
        scores, ranks = evaluate(chunks, questions, query_vectors, embedder, signs)
        results.append({"splitter": name, "size": size, "overlap": overlap, "shift": shift,
                        "integrity": integrity(chunks, page_texts), "signs_ranks": ranks, "scores": scores})
    report = {
        "corpus": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
        "datasets": {f: hashlib.sha256((BACKEND / "eval" / f).read_bytes()).hexdigest() for f in DATASETS},
        "splitter_sha256": hashlib.sha256((BACKEND / "app/services/chunking_service.py").read_bytes()).hexdigest(),
        "embedding_model": [runner.EXPECTED_MODEL_NAME, runner.EXPECTED_MODEL_SNAPSHOT],
        "jitter": options.jitter, "top_k": TOP_K, "same_text_chars": SAME_TEXT_CHARS,
        "questions": {q.id: {"language": q.language, "answerable": q.answerable, "category": q.category,
                             "part": part[q.id]} for q in questions},
        "results": results,
    }
    with open(options.output, "x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=None, separators=(",", ":"))
    print(f"{len(results)} settings, {embedded} passages embedded, {time.time() - started:.0f} s -> {options.output}")


if __name__ == "__main__":
    main()
