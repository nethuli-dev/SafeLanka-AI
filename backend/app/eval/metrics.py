"""Retrieval evaluation metrics (Phase 5A.3a).

Pure, deterministic functions of their arguments: no Qdrant, Gemini, FastAPI or
embedding model, no I/O, no randomness. Nothing in the application imports
this module; it is used only by evaluation code and its tests.

Ground truth is a set of relevant *pages*, identified by ``(filename, page)``,
not chunk IDs: chunk IDs change whenever documents are re-chunked or
re-ingested, but a page of a given file does not. Each retrieved chunk is
mapped to its page, and a chunk is relevant if its page is.

Definitions (``top`` = the first ``k`` retrieved chunks, in rank order;
``R`` = the relevant pages, each with grade 2 = answers the question directly
or 1 = partially relevant):

- ``recall_at_k``     = |distinct pages in ``top`` that are in R| / |R|.
  Several chunks from one relevant page count once.
- ``precision_at_k``  = (chunks in ``top`` whose page is in R) / k.
  Chunk-level, because chunks are the evidence passed to Gemini. The
  denominator is always ``k``: when fewer than ``k`` chunks were retrieved, the
  missing positions count as not relevant.
- ``reciprocal_rank`` = 1 / (1-based rank of the first chunk whose page is in
  R), or 0.0 if there is none (within ``k`` when ``k`` is given).
- ``ndcg_at_k``       = DCG / IDCG, with linear gains:
  DCG  = sum over positions i = 1..k of gain_i / log2(i + 1), where gain_i is
         the page's grade the FIRST time that page appears in ``top`` and 0
         otherwise (repeated chunks of one page cannot inflate the score);
  IDCG = the same sum over the grades in R sorted from highest to lowest,
         truncated to k (the best possible ranking of distinct pages).
- ``repeated_page_rate``           = (chunks in ``top`` whose page already
  appeared earlier in ``top``) / len(``top``).
- ``text_overlap_duplicate_rate``  = (chunks in ``top`` whose text overlaps an
  earlier chunk in ``top`` by at least ``threshold``) / len(``top``), where the
  overlap of two texts is the length of their longest common substring divided
  by the length of the shorter text (after collapsing whitespace).

The ranking metrics (recall, precision, reciprocal rank, nDCG) need at least
one relevant page; questions with no relevant page (unanswerable questions)
must be reported separately. The duplicate rates need no ground truth, and are
0.0 for an empty result list.
"""

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher


VALID_GRADES = (1, 2)
DEFAULT_OVERLAP_THRESHOLD = 0.5

PageKey = tuple[str, int]

_WHITESPACE = re.compile(r"\s+")


def _require_positive_int(value, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer.")


def _require_filename(value) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("filename must be a non-empty string.")


@dataclass(frozen=True)
class RankedChunk:
    """One retrieved chunk, as evaluation sees it. Pass chunks in rank order."""

    filename: str
    page: int | None  # None: page unknown, never relevant and never a repeated page
    text: str = ""

    def __post_init__(self):
        _require_filename(self.filename)
        if self.page is not None:
            _require_positive_int(self.page, "page")
        if not isinstance(self.text, str):
            raise ValueError("text must be a string.")

    @property
    def page_key(self) -> PageKey | None:
        return None if self.page is None else (self.filename, self.page)


@dataclass(frozen=True)
class RelevantPage:
    """A ground-truth page and how relevant it is to the question."""

    filename: str
    page: int
    grade: int  # 2 = answers the question directly, 1 = partially relevant

    def __post_init__(self):
        _require_filename(self.filename)
        _require_positive_int(self.page, "page")
        if isinstance(self.grade, bool) or self.grade not in VALID_GRADES:
            raise ValueError("grade must be 1 or 2.")

    @property
    def page_key(self) -> PageKey:
        return (self.filename, self.page)


@dataclass(frozen=True)
class QueryMetrics:
    """All per-question metrics, as computed by ``evaluate_query``."""

    recall_at_5: float
    recall_at_10: float
    precision_at_5: float
    reciprocal_rank: float
    ndcg_at_5: float
    repeated_page_rate_at_5: float
    text_overlap_duplicate_rate_at_5: float


# --- Input validation ---------------------------------------------------------

def _validate_retrieved(retrieved) -> Sequence[RankedChunk]:
    if isinstance(retrieved, (str, bytes)) or not isinstance(retrieved, Sequence):
        raise ValueError("retrieved must be a sequence of RankedChunk, in rank order.")
    for item in retrieved:
        if not isinstance(item, RankedChunk):
            raise ValueError("retrieved must contain only RankedChunk items.")
    return retrieved


def relevance_map(relevant: Iterable[RelevantPage]) -> dict[PageKey, int]:
    """Map each relevant page to its grade. Rejects an empty set and repeated pages."""
    if isinstance(relevant, (str, bytes)) or not isinstance(relevant, Iterable):
        raise ValueError("relevant must be an iterable of RelevantPage.")
    grades: dict[PageKey, int] = {}
    for item in relevant:
        if not isinstance(item, RelevantPage):
            raise ValueError("relevant must contain only RelevantPage items.")
        if item.page_key in grades:
            raise ValueError("relevant must not list the same page twice.")
        grades[item.page_key] = item.grade
    if not grades:
        raise ValueError(
            "relevant must contain at least one page; report questions "
            "without relevant pages separately."
        )
    return grades


def _top(retrieved, k) -> Sequence[RankedChunk]:
    _require_positive_int(k, "k")
    return _validate_retrieved(retrieved)[:k]


# --- Ranking metrics ----------------------------------------------------------

def recall_at_k(retrieved: Sequence[RankedChunk], relevant: Iterable[RelevantPage], k: int) -> float:
    """Share of the relevant pages that appear among the first ``k`` chunks."""
    grades = relevance_map(relevant)
    found = {chunk.page_key for chunk in _top(retrieved, k)} & grades.keys()
    return len(found) / len(grades)


def precision_at_k(retrieved: Sequence[RankedChunk], relevant: Iterable[RelevantPage], k: int) -> float:
    """Relevant chunks among the first ``k``, divided by ``k`` (even if fewer were retrieved)."""
    grades = relevance_map(relevant)
    hits = sum(1 for chunk in _top(retrieved, k) if chunk.page_key in grades)
    return hits / k


def reciprocal_rank(
    retrieved: Sequence[RankedChunk],
    relevant: Iterable[RelevantPage],
    k: int | None = None,
) -> float:
    """1 / rank of the first relevant chunk (within ``k`` if given), else 0.0."""
    grades = relevance_map(relevant)
    chunks = _validate_retrieved(retrieved) if k is None else _top(retrieved, k)
    for rank, chunk in enumerate(chunks, start=1):
        if chunk.page_key in grades:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: Sequence[RankedChunk], relevant: Iterable[RelevantPage], k: int) -> float:
    """Graded nDCG; each relevant page earns its grade only the first time it appears."""
    grades = relevance_map(relevant)
    seen: set[PageKey] = set()
    dcg = 0.0
    for position, chunk in enumerate(_top(retrieved, k), start=1):
        key = chunk.page_key
        if key in grades and key not in seen:
            seen.add(key)
            dcg += grades[key] / math.log2(position + 1)

    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(grade / math.log2(position + 1) for position, grade in enumerate(ideal, start=1))
    return dcg / idcg  # idcg > 0: at least one page, and every grade is >= 1


# --- Redundancy metrics -------------------------------------------------------

def repeated_page_rate(retrieved: Sequence[RankedChunk], k: int = 5) -> float:
    """Share of the first ``k`` chunks whose page already appeared earlier in them."""
    top = _top(retrieved, k)
    if not top:
        return 0.0
    seen: set[PageKey] = set()
    repeats = 0
    for chunk in top:
        key = chunk.page_key
        if key is None:
            continue  # unknown page: cannot be compared
        if key in seen:
            repeats += 1
        seen.add(key)
    return repeats / len(top)


def _normalize(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def text_overlap_ratio(first: str, second: str) -> float:
    """Longest common substring length / length of the shorter text (whitespace collapsed).

    0.0 if either text is empty after normalization.
    """
    if not isinstance(first, str) or not isinstance(second, str):
        raise ValueError("texts must be strings.")
    a, b = _normalize(first), _normalize(second)
    shorter = min(len(a), len(b))
    if shorter == 0:
        return 0.0
    # autojunk=False: otherwise characters that are common in long texts are
    # ignored and the longest match is under-reported.
    match = SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    return match.size / shorter


def text_overlap_duplicate_rate(
    retrieved: Sequence[RankedChunk],
    k: int = 5,
    threshold: float = DEFAULT_OVERLAP_THRESHOLD,
) -> float:
    """Share of the first ``k`` chunks that overlap an earlier one by at least ``threshold``."""
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= 1:
        raise ValueError("threshold must be a number greater than 0 and at most 1.")
    top = _top(retrieved, k)
    if not top:
        return 0.0
    duplicates = sum(
        1
        for index, chunk in enumerate(top)
        if any(text_overlap_ratio(earlier.text, chunk.text) >= threshold for earlier in top[:index])
    )
    return duplicates / len(top)


# --- Per-question summary and aggregation -------------------------------------

def evaluate_query(retrieved: Sequence[RankedChunk], relevant: Iterable[RelevantPage]) -> QueryMetrics:
    """Every per-question metric for one answerable question."""
    # Same check as relevance_map, made before tuple() so bad input is a ValueError.
    if isinstance(relevant, (str, bytes)) or not isinstance(relevant, Iterable):
        raise ValueError("relevant must be an iterable of RelevantPage.")
    relevant = tuple(relevant)
    return QueryMetrics(
        recall_at_5=recall_at_k(retrieved, relevant, 5),
        recall_at_10=recall_at_k(retrieved, relevant, 10),
        precision_at_5=precision_at_k(retrieved, relevant, 5),
        reciprocal_rank=reciprocal_rank(retrieved, relevant),
        ndcg_at_5=ndcg_at_k(retrieved, relevant, 5),
        repeated_page_rate_at_5=repeated_page_rate(retrieved, 5),
        text_overlap_duplicate_rate_at_5=text_overlap_duplicate_rate(retrieved, 5),
    )


def mean_score(values: Iterable[float]) -> float:
    """Arithmetic mean of per-question scores in [0, 1] (e.g. MRR from reciprocal ranks)."""
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        raise ValueError("values must be an iterable of numbers.")
    scores = list(values)
    if not scores:
        raise ValueError("Cannot average an empty list of scores.")
    for score in scores:
        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 0.0 <= score <= 1.0
        ):
            raise ValueError("Each score must be a number between 0 and 1.")
    return math.fsum(scores) / len(scores)
