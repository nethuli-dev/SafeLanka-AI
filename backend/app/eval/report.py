"""Build and write the JSON report of a retrieval evaluation run.

This module is pure: it imports only the standard library and ``app.eval``,
never reads the clock, calls Git, touches the network, loads a model or runs a
search. The evaluation runner collects every fact about the run (timestamp,
Git state, model snapshot, corpus, retrieved chunks, timings, metrics) and
passes it in, so identical inputs always give an identical report.

Reports identify questions by ID only: question text, evidence quotes, notes
and chunk text are never written. Metrics come from ``app.eval.metrics``
(computed by the runner with ``evaluate_query``); this module checks them
against the retrieved pages and aggregates them, and never redefines them.

Serialization is ASCII-only JSON (``ensure_ascii=True``, ``allow_nan=False``),
so writing a report cannot fail on any character, including a lone surrogate
from a rejected record, and every report is valid UTF-8. Sinhala and Tamil
come back unchanged when the JSON is read.

Typical use by the runner::

    report = build_report(results, dataset, metadata)
    write_report(report, "eval/reports/run.json")
"""

import errno
import json
import math
import os
import re
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path, PurePosixPath, PureWindowsPath

from app.eval.dataset import (
    CATEGORIES,
    LANGUAGES,
    QUESTION_TYPES,
    TRANSLATION_REVIEW_STATUSES,
    EvalQuestion,
    EvaluationDataset,
)
from app.eval.metrics import (
    QueryMetrics,
    RankedChunk,
    mean_score,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    repeated_page_rate,
)


REPORT_SCHEMA_VERSION = 1

# Recall@10 and MRR@10 need ten candidates; the @5 metrics use the first five.
EVALUATION_K = 10
METRIC_DEPTH = 5

# Exploratory analysis only: NOT calibrated relevance or safety thresholds.
EXPLORATORY_SCORE_THRESHOLDS = (0.80, 0.82, 0.84, 0.86, 0.88)
DEFAULT_MIN_GROUP_SIZE = 5

# Cosine similarity of normalized vectors, allowing for float32 rounding.
SCORE_RANGE = (-1.0, 1.0)
SCORE_TOLERANCE = 1e-6

QDRANT_MODES = ("local_memory",)  # an in-memory store built for the run

THRESHOLD_NOTE = (
    "Exploratory analysis only. These thresholds are NOT calibrated relevance or "
    "safety thresholds. A question counts at a threshold when its top-1 score is "
    "greater than or equal to it, i.e. it would still return a chunk if min_score "
    "were set to that value."
)

LIMITATIONS = (
    "Retrieval only: no answers were generated and Gemini was not called.",
    "Relevance labels are by page, not by chunk: a retrieved chunk counts as relevant "
    "when its document page is labelled.",
    "Search ran on an in-memory Qdrant store built for this run; the production "
    "collection was not used.",
    "Results describe this corpus and dataset only. Small samples give unstable "
    "averages, and with fewer than 20 values p95 equals the maximum.",
    "Latency covers query embedding and vector search on this machine; it excludes "
    "answer generation and network time.",
    "text_overlap_duplicate_rate_at_5 was computed by the runner from chunk text, "
    "which this report does not contain, so it cannot be re-checked from the report.",
    "The score thresholds in exploratory_score_thresholds are exploratory and "
    "uncalibrated; they are not relevance or safety thresholds.",
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
_GIT_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")  # SHA-1 or SHA-256 repositories
_MODEL_SNAPSHOT = re.compile(r"[0-9a-f]{40}")             # Hugging Face snapshot (commit hash)

_RANKING_FIELDS = (
    # (report name, QueryMetrics attribute)
    ("recall_at_5", "recall_at_5"),
    ("recall_at_10", "recall_at_10"),
    ("precision_at_5", "precision_at_5"),
    ("mrr_at_10", "reciprocal_rank"),
    ("ndcg_at_5", "ndcg_at_5"),
)
_DUPLICATE_FIELDS = ("repeated_page_rate_at_5", "text_overlap_duplicate_rate_at_5")

_BREAKDOWNS = (
    ("language", LANGUAGES),
    ("category", CATEGORIES),
    ("question_type", QUESTION_TYPES),
    ("translation_review", TRANSLATION_REVIEW_STATUSES),
)


# --- Input structures ---------------------------------------------------------

@dataclass(frozen=True)
class RetrievedRef:
    """One retrieved chunk, as the report keeps it (no text)."""

    rank: int            # 1-based position in the results
    filename: str
    page: int | None     # None: page unknown
    chunk_id: str
    score: float         # raw cosine similarity from Qdrant


@dataclass(frozen=True)
class DocumentInfo:
    """One corpus document ingested for the run."""

    filename: str
    sha256: str
    page_count: int
    chunk_count: int


@dataclass(frozen=True)
class QuestionResult:
    """Everything measured for one evaluated question.

    ``metrics`` is ``evaluate_query(...)`` for an answerable question and None
    for an unanswerable one. The two duplicate rates are given for every
    question (``repeated_page_rate`` and ``text_overlap_duplicate_rate`` at 5);
    for an answerable question they must equal the values in ``metrics``.
    """

    question: EvalQuestion
    retrieved: tuple[RetrievedRef, ...]
    latency_ms: float
    metrics: QueryMetrics | None
    repeated_page_rate_at_5: float
    text_overlap_duplicate_rate_at_5: float


@dataclass(frozen=True)
class RunMetadata:
    """Facts about the run, collected by the runner."""

    generated_at: datetime        # timezone-aware; written as UTC
    git_commit: str | None        # None: unknown
    git_branch: str | None        # None: unknown or detached HEAD
    git_dirty: bool | None        # None: unknown
    dataset_path: str             # relative path (absolute paths can reveal user names)
    dataset_sha256: str           # of the dataset file's bytes
    documents: tuple[DocumentInfo, ...]
    model_name: str
    model_snapshot: str | None    # None: unknown
    embedding_dimension: int
    chunk_size: int
    chunk_overlap: int
    retrieval_k: int              # must be EVALUATION_K
    production_top_k: int         # the API's default top_k, for comparison
    min_score: float | None       # None: no score filtering
    qdrant_mode: str              # one of QDRANT_MODES
    warmup_queries: int           # unmeasured queries run before timing


# --- Validation helpers ---------------------------------------------------------

def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _number(value, name: str, low: float | None = None, high: float | None = None) -> float:
    if not _is_number(value):
        raise ValueError(f"{name} must be a finite number (not a boolean).")
    if (low is not None and value < low) or (high is not None and value > high):
        bounds = f"from {low} to {high}" if high is not None else f"at least {low}"
        raise ValueError(f"{name} must be {bounds}.")
    return value


def _integer(value, name: str, minimum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum} (not a boolean).")
    return value


def _text(value, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a non-empty string without surrounding whitespace.")
    return value


def _file_name(value, name: str) -> str:
    _text(value, name)
    if "/" in value or "\\" in value:
        raise ValueError(f"{name} must be a file name without directories.")
    return value


def _pattern(value, name: str, pattern: re.Pattern, description: str, optional: bool = False):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{name} must be {description}{' or None' if optional else ''}.")
    return value


def _sequence(value, name: str) -> tuple:
    if isinstance(value, (str, bytes, Mapping)) or not isinstance(value, Iterable):
        raise ValueError(f"{name} must be a list or tuple.")
    return tuple(value)


def _utc_timestamp(value) -> str:
    if not isinstance(value, datetime):
        raise ValueError("generated_at must be a datetime.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware (for example datetime.now(timezone.utc)).")
    utc = value.astimezone(timezone.utc).replace(tzinfo=None)
    return utc.isoformat(timespec="microseconds") + "Z"


def _relative_path(value) -> str:
    _text(value, "dataset_path")
    if (
        PurePosixPath(value).is_absolute()
        or PureWindowsPath(value).is_absolute()
        or PureWindowsPath(value).drive
        or value.startswith("~")
    ):
        raise ValueError("dataset_path must be a relative path (absolute paths can reveal user names).")
    if ".." in PureWindowsPath(value).parts:
        raise ValueError("dataset_path must not contain '..'.")
    return value


def _validate_metadata(metadata) -> dict[str, DocumentInfo]:
    """Check every metadata field. Returns the documents by filename."""
    if not isinstance(metadata, RunMetadata):
        raise ValueError("metadata must be a RunMetadata.")
    _utc_timestamp(metadata.generated_at)
    _pattern(metadata.git_commit, "git_commit", _GIT_COMMIT, "a full lowercase hex commit hash", optional=True)
    if metadata.git_branch is not None:
        _text(metadata.git_branch, "git_branch")
    if metadata.git_dirty is not None and not isinstance(metadata.git_dirty, bool):
        raise ValueError("git_dirty must be True, False or None.")
    _relative_path(metadata.dataset_path)
    _pattern(metadata.dataset_sha256, "dataset_sha256", _SHA256, "64 lowercase hex characters")

    documents: dict[str, DocumentInfo] = {}
    hashes: set[str] = set()
    for index, document in enumerate(_sequence(metadata.documents, "documents")):
        name = f"documents[{index}]"
        if not isinstance(document, DocumentInfo):
            raise ValueError(f"{name} must be a DocumentInfo.")
        _file_name(document.filename, f"{name}.filename")
        _pattern(document.sha256, f"{name}.sha256", _SHA256, "64 lowercase hex characters")
        _integer(document.page_count, f"{name}.page_count", 1)
        _integer(document.chunk_count, f"{name}.chunk_count", 1)
        if document.filename in documents:
            raise ValueError(f"{name}.filename {document.filename!r} is listed twice; labels match by filename.")
        if document.sha256 in hashes:
            raise ValueError(f"{name}.sha256 is listed twice; the same file was ingested twice.")
        documents[document.filename] = document
        hashes.add(document.sha256)
    if not documents:
        raise ValueError("documents must list at least one corpus document.")

    _text(metadata.model_name, "model_name")
    _pattern(metadata.model_snapshot, "model_snapshot", _MODEL_SNAPSHOT, "a 40-character lowercase hex snapshot hash", optional=True)
    _integer(metadata.embedding_dimension, "embedding_dimension", 1)
    _integer(metadata.chunk_size, "chunk_size", 1)
    _integer(metadata.chunk_overlap, "chunk_overlap", 0)
    if metadata.chunk_overlap >= metadata.chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")
    if not isinstance(metadata.retrieval_k, int) or isinstance(metadata.retrieval_k, bool) or metadata.retrieval_k != EVALUATION_K:
        raise ValueError(f"retrieval_k must be {EVALUATION_K}: Recall@10 and MRR@10 need {EVALUATION_K} candidates.")
    _integer(metadata.production_top_k, "production_top_k", 1)
    if metadata.production_top_k > metadata.retrieval_k:
        raise ValueError("production_top_k must not exceed retrieval_k.")
    if metadata.min_score is not None:
        _number(metadata.min_score, "min_score", *SCORE_RANGE)
    if metadata.qdrant_mode not in QDRANT_MODES or not isinstance(metadata.qdrant_mode, str):
        raise ValueError(f"qdrant_mode must be one of {', '.join(QDRANT_MODES)}.")
    _integer(metadata.warmup_queries, "warmup_queries", 0)
    return documents


def _validate_result(result, index: int, metadata: RunMetadata, documents: Mapping[str, DocumentInfo]) -> None:
    if not isinstance(result, QuestionResult):
        raise ValueError(f"results[{index}] must be a QuestionResult.")
    question = result.question
    if not isinstance(question, EvalQuestion):
        raise ValueError(f"results[{index}].question must be an EvalQuestion.")
    where = f"results[{index}] (id {question.id!r})"

    _number(result.latency_ms, f"{where}: latency_ms", 0.0)

    retrieved = _sequence(result.retrieved, f"{where}: retrieved")
    if len(retrieved) > metadata.retrieval_k:
        raise ValueError(f"{where}: retrieved has {len(retrieved)} chunks, more than retrieval_k={metadata.retrieval_k}.")
    seen_chunks: set[tuple[str, str]] = set()
    previous_score = None
    low, high = SCORE_RANGE
    for position, ref in enumerate(retrieved, start=1):
        name = f"{where}: retrieved[{position - 1}]"
        if not isinstance(ref, RetrievedRef):
            raise ValueError(f"{name} must be a RetrievedRef.")
        if not isinstance(ref.rank, int) or isinstance(ref.rank, bool) or ref.rank != position:
            raise ValueError(f"{name}.rank must be {position}: ranks run 1, 2, 3, ... in order.")
        _file_name(ref.filename, f"{name}.filename")
        if ref.filename not in documents:
            raise ValueError(f"{name}.filename {ref.filename!r} is not a corpus document.")
        if ref.page is not None:
            _integer(ref.page, f"{name}.page", 1)
            if ref.page > documents[ref.filename].page_count:
                raise ValueError(f"{name}.page {ref.page} is beyond the document's {documents[ref.filename].page_count} pages.")
        _text(ref.chunk_id, f"{name}.chunk_id")
        if (ref.filename, ref.chunk_id) in seen_chunks:
            raise ValueError(f"{name}: chunk {ref.chunk_id!r} of {ref.filename!r} is retrieved twice.")
        seen_chunks.add((ref.filename, ref.chunk_id))
        _number(ref.score, f"{name}.score", low - SCORE_TOLERANCE, high + SCORE_TOLERANCE)
        if metadata.min_score is not None and ref.score < metadata.min_score:
            raise ValueError(f"{name}.score is below min_score={metadata.min_score}.")
        if previous_score is not None and ref.score > previous_score:
            raise ValueError(f"{name}.score is higher than the previous rank's; results must be sorted by score.")
        previous_score = ref.score

    for field in _DUPLICATE_FIELDS:
        _number(getattr(result, field), f"{where}: {field}", 0.0, 1.0)

    ranked = [RankedChunk(ref.filename, ref.page) for ref in retrieved]
    if repeated_page_rate(ranked, METRIC_DEPTH) != result.repeated_page_rate_at_5:
        raise ValueError(f"{where}: repeated_page_rate_at_5 does not match the retrieved pages.")

    if not question.answerable:
        if result.metrics is not None:
            raise ValueError(f"{where}: an unanswerable question must not have ranking metrics (metrics must be None).")
        return

    metrics = result.metrics
    if not isinstance(metrics, QueryMetrics):
        raise ValueError(f"{where}: an answerable question needs metrics from evaluate_query().")
    for field in ("recall_at_5", "recall_at_10", "precision_at_5", "reciprocal_rank", "ndcg_at_5", *_DUPLICATE_FIELDS):
        _number(getattr(metrics, field), f"{where}: metrics.{field}", 0.0, 1.0)
    for field in _DUPLICATE_FIELDS:
        if getattr(metrics, field) != getattr(result, field):
            raise ValueError(f"{where}: {field} differs from metrics.{field}.")

    relevant = question.relevant_pages()
    for ref in question.relevant:
        if ref.filename not in documents:
            raise ValueError(f"{where}: labelled file {ref.filename!r} is not a corpus document.")
        if ref.page > documents[ref.filename].page_count:
            raise ValueError(f"{where}: labelled page {ref.page} of {ref.filename!r} is beyond the document's pages.")
    expected = {
        "recall_at_5": recall_at_k(ranked, relevant, 5),
        "recall_at_10": recall_at_k(ranked, relevant, 10),
        "precision_at_5": precision_at_k(ranked, relevant, 5),
        "reciprocal_rank": reciprocal_rank(ranked, relevant, EVALUATION_K),
        "ndcg_at_5": ndcg_at_k(ranked, relevant, 5),
    }
    for field, value in expected.items():
        if getattr(metrics, field) != value:
            raise ValueError(f"{where}: metrics.{field} does not match the retrieved and labelled pages.")


def _check_results_cover_dataset(results: Sequence[QuestionResult], dataset: EvaluationDataset) -> None:
    """Exactly one result per evaluated question, in dataset order; none for excluded ones."""
    expected_ids = [question.id for question in dataset.questions]
    given_ids = [result.question.id for result in results]
    seen: set[str] = set()
    for question_id in given_ids:
        if question_id in seen:
            raise ValueError(f"question id {question_id!r} has more than one result.")
        seen.add(question_id)
    expected = set(expected_ids)
    missing = [qid for qid in expected_ids if qid not in seen]
    if missing:
        raise ValueError(f"{len(missing)} evaluated question(s) have no result, starting with {missing[0]!r}.")
    extra = [qid for qid in given_ids if qid not in expected]
    if extra:
        raise ValueError(
            f"{len(extra)} result(s) are for questions that were not evaluated (excluded or unknown), "
            f"starting with {extra[0]!r}."
        )
    if given_ids != expected_ids:
        raise ValueError("results must be in the same order as dataset.questions.")
    for result, question in zip(results, dataset.questions):
        if result.question != question:
            raise ValueError(f"the result for {question.id!r} is for a different version of that question.")


# --- Statistics -----------------------------------------------------------------

def _numbers(values, name: str) -> list:
    numbers = list(_sequence(values, name))
    for value in numbers:
        if not _is_number(value):
            raise ValueError(f"{name} must contain only finite numbers (not booleans).")
    return numbers


def nearest_rank_percentile(values: Iterable[float], p: float) -> float:
    """The nearest-rank percentile: the smallest value with at least p% of values at or below it.

    ``p`` is in (0, 100]. Returns an element of ``values``, never an interpolation;
    with fewer than 20 values, p95 is the maximum.
    """
    numbers = _numbers(values, "values")
    if not numbers:
        raise ValueError("Cannot take a percentile of no values.")
    if not _is_number(p) or not 0 < p <= 100:
        raise ValueError("p must be a number greater than 0 and at most 100 (not a boolean).")
    # Exact arithmetic on p as written: a float is read by its shortest decimal form
    # (0.2 means 1/5, not the binary float just above it), so no rank boundary is
    # crossed by rounding. float()/int() first, so a numeric subclass's own repr()
    # (np.float64(...), an IntEnum, ...) is never parsed.
    exact_p = Fraction(repr(float(p))) if isinstance(p, float) else Fraction(int(p))
    rank = math.ceil(exact_p * len(numbers) / 100)
    return sorted(numbers)[rank - 1]


def summarize(values: Iterable[float]) -> dict:
    """``n``, min, p50, p95, max and mean (``math.fsum``). With no values, all but n are None."""
    numbers = _numbers(values, "values")
    if not numbers:
        return {"n": 0, "min": None, "p50": None, "p95": None, "max": None, "mean": None}
    return {
        "n": len(numbers),
        "min": min(numbers),
        "p50": nearest_rank_percentile(numbers, 50),
        "p95": nearest_rank_percentile(numbers, 95),
        "max": max(numbers),
        "mean": math.fsum(numbers) / len(numbers),
    }


def _mean_or_none(values: list[float]) -> float | None:
    return mean_score(values) if values else None


def _top1(results: Sequence[QuestionResult]) -> list[float]:
    return [result.retrieved[0].score for result in results if result.retrieved]


def _group_summary(results: Sequence[QuestionResult]) -> dict:
    answerable = [r for r in results if r.question.answerable]
    unanswerable = [r for r in results if not r.question.answerable]
    return {
        "n": len(results),
        "answerable_n": len(answerable),
        "unanswerable_n": len(unanswerable),
        "ranking": {
            "n": len(answerable),
            **{name: _mean_or_none([getattr(r.metrics, attr) for r in answerable]) for name, attr in _RANKING_FIELDS},
        },
        "duplicates": {
            "n": len(results),
            **{field: _mean_or_none([getattr(r, field) for r in results]) for field in _DUPLICATE_FIELDS},
        },
        "latency_ms": summarize([r.latency_ms for r in results]),
        "top1_score": {
            "answerable": summarize(_top1(answerable)),
            "unanswerable": summarize(_top1(unanswerable)),
            "answerable_without_results": sum(1 for r in answerable if not r.retrieved),
            "unanswerable_without_results": sum(1 for r in unanswerable if not r.retrieved),
        },
    }


def _threshold_analysis(results: Sequence[QuestionResult], thresholds: tuple[float, ...]) -> dict:
    answerable = _top1([r for r in results if r.question.answerable])
    unanswerable = _top1([r for r in results if not r.question.answerable])
    n_answerable = sum(1 for r in results if r.question.answerable)
    n_unanswerable = len(results) - n_answerable
    rows = []
    for threshold in thresholds:
        a = sum(1 for score in answerable if score >= threshold)
        u = sum(1 for score in unanswerable if score >= threshold)
        rows.append({
            "threshold": threshold,
            "unanswerable_at_or_above": u,
            "unanswerable_rate": u / n_unanswerable if n_unanswerable else None,
            "answerable_at_or_above": a,
            "answerable_rate": a / n_answerable if n_answerable else None,
        })
    return {
        "calibrated": False,
        "note": THRESHOLD_NOTE,
        "comparison": "top-1 score >= threshold",
        "unanswerable_n": n_unanswerable,
        "answerable_n": n_answerable,
        "rows": rows,
    }


def _validate_thresholds(thresholds) -> tuple[float, ...]:
    values = tuple(_numbers(thresholds, "score_thresholds"))
    for value in values:
        _number(value, "score_thresholds", *SCORE_RANGE)
    if any(later <= earlier for earlier, later in zip(values, values[1:])):
        raise ValueError("score_thresholds must be strictly increasing.")
    return values


# --- Report ---------------------------------------------------------------------

def _question_entry(result: QuestionResult) -> dict:
    question = result.question
    ranking = None
    if result.metrics is not None:
        ranking = {name: getattr(result.metrics, attr) for name, attr in _RANKING_FIELDS}
        ranking["reciprocal_rank_at_10"] = ranking.pop("mrr_at_10")
    return {
        # Never the question text, evidence quotes, notes or chunk text.
        "id": question.id,
        "line": question.line,
        "language": question.language,
        "category": question.category,
        "question_type": question.question_type,
        "answerable": question.answerable,
        "translation_review": question.translation_review,
        "provisional": question.is_unreviewed_translation,
        "latency_ms": result.latency_ms,
        "ranking": ranking,
        "duplicates": {field: getattr(result, field) for field in _DUPLICATE_FIELDS},
        "top1_score": result.retrieved[0].score if result.retrieved else None,
        "relevant": [{"filename": ref.filename, "page": ref.page, "grade": ref.grade} for ref in question.relevant],
        "retrieved": [
            {"rank": ref.rank, "filename": ref.filename, "page": ref.page, "chunk_id": ref.chunk_id, "score": ref.score}
            for ref in result.retrieved
        ],
    }


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _warnings(results, dataset, metadata, breakdowns, min_group_size) -> list[str]:
    warnings: list[str] = []
    total = len(results)
    answerable = sum(1 for r in results if r.question.answerable)
    unanswerable = total - answerable
    summary = dataset.summary

    if total == 0:
        warnings.append("No questions were evaluated; every metric is null.")
    elif total < min_group_size:
        warnings.append(f"Only {_count(total, 'question')} evaluated (fewer than {min_group_size}); averages and percentiles are not reliable.")
    if total and answerable == 0:
        warnings.append("No answerable questions were evaluated; ranking metrics are null.")
    elif 0 < answerable < min_group_size:
        warnings.append(f"Only {_count(answerable, 'answerable question')} evaluated (fewer than {min_group_size}); ranking metrics are not reliable.")
    if total and unanswerable == 0:
        warnings.append("No unanswerable questions were evaluated; the exploratory threshold analysis has no unanswerable data.")
    elif 0 < unanswerable < min_group_size:
        warnings.append(f"Only {_count(unanswerable, 'unanswerable question')} evaluated (fewer than {min_group_size}); score statistics for them are not reliable.")

    if summary.accepted_unreviewed:
        warnings.append(
            f"{_count(summary.accepted_unreviewed, 'unreviewed translation')} (needs_native_review) included; "
            "results involving them are provisional."
        )
    if summary.excluded_unreviewed:
        warnings.append(f"{_count(summary.excluded_unreviewed, 'unreviewed translation')} excluded from the evaluation.")

    for dimension, groups in breakdowns.items():
        for value, group in groups.items():
            if group["n"] < min_group_size:
                warnings.append(
                    f"{dimension} {value!r} has {_count(group['n'], 'question')} "
                    f"(fewer than {min_group_size}); its metrics are not reliable."
                )

    without_results = sum(1 for r in results if not r.retrieved)
    if without_results:
        warnings.append(f"{_count(without_results, 'question')} returned no chunks.")
    if metadata.min_score is not None:
        warnings.append(f"min_score={metadata.min_score} filtering was applied; metrics reflect the filtered results.")
    if metadata.git_commit is None:
        warnings.append("The Git commit is unknown; the code version cannot be reproduced from this report.")
    if metadata.git_branch is None:
        warnings.append("The Git branch is unknown (or HEAD was detached).")
    if metadata.git_dirty is None:
        warnings.append("It is unknown whether the working tree had uncommitted changes.")
    elif metadata.git_dirty:
        warnings.append("The working tree had uncommitted changes; the code may differ from the recorded commit.")
    if metadata.model_snapshot is None:
        warnings.append("The embedding model snapshot is unknown; the model version cannot be reproduced from this report.")
    return warnings


def build_report(
    results: Iterable[QuestionResult],
    dataset: EvaluationDataset,
    metadata: RunMetadata,
    *,
    score_thresholds: Iterable[float] = EXPLORATORY_SCORE_THRESHOLDS,
    min_group_size: int = DEFAULT_MIN_GROUP_SIZE,
) -> dict:
    """Validate the run's results and build the report as a plain dict.

    ``results`` must hold exactly one ``QuestionResult`` per question in
    ``dataset.questions``, in the same order, and none for excluded questions.
    Raises ``ValueError`` with an actionable message for any inconsistency.
    Deterministic: identical inputs give an identical dict (and JSON).
    """
    if not isinstance(dataset, EvaluationDataset):
        raise ValueError("dataset must be an EvaluationDataset.")
    documents = _validate_metadata(metadata)
    thresholds = _validate_thresholds(score_thresholds)
    _integer(min_group_size, "min_group_size", 1)

    results = _sequence(results, "results")
    for index, result in enumerate(results):
        _validate_result(result, index, metadata, documents)
    _check_results_cover_dataset(results, dataset)

    breakdowns = {}
    for dimension, values in _BREAKDOWNS:
        groups = {}
        for value in values:
            members = [r for r in results if getattr(r.question, dimension) == value]
            if members:
                groups[value] = _group_summary(members)
        breakdowns[dimension] = groups

    summary = dataset.summary
    aggregate = _group_summary(results)
    aggregate["exploratory_score_thresholds"] = _threshold_analysis(results, thresholds)

    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": _utc_timestamp(metadata.generated_at),
        "scope": {
            "kind": "retrieval_only",
            "answer_generation": False,
            "evaluated_questions": len(results),
            "excluded_questions": len(dataset.excluded),
        },
        "code": {
            "git_commit": metadata.git_commit,
            "git_branch": metadata.git_branch,
            "git_dirty": metadata.git_dirty,
        },
        "dataset": {
            "path": metadata.dataset_path,
            "sha256": metadata.dataset_sha256,
            "include_unreviewed": dataset.include_unreviewed,
            "summary": {
                "total": summary.total,
                "accepted": summary.accepted,
                "excluded_unreviewed": summary.excluded_unreviewed,
                "accepted_unreviewed": summary.accepted_unreviewed,
                "answerable": summary.answerable,
                "unanswerable": summary.unanswerable,
                "by_language": dict(summary.by_language),
            },
        },
        "corpus": {
            "documents": [
                {"filename": d.filename, "sha256": d.sha256, "pages": d.page_count, "chunks": d.chunk_count}
                for d in sorted(documents.values(), key=lambda d: d.filename)
            ],
        },
        "configuration": {
            "embedding_model": metadata.model_name,
            "model_snapshot": metadata.model_snapshot,
            "embedding_dimension": metadata.embedding_dimension,
            "chunk_size": metadata.chunk_size,
            "chunk_overlap": metadata.chunk_overlap,
            "retrieval_k": metadata.retrieval_k,
            "metric_depth": METRIC_DEPTH,
            "production_top_k": metadata.production_top_k,
            "min_score": metadata.min_score,
            "qdrant_mode": metadata.qdrant_mode,
            "warmup_queries": metadata.warmup_queries,
        },
        "aggregate": aggregate,
        "breakdowns": breakdowns,
        "questions": [_question_entry(result) for result in results],
        "warnings": _warnings(results, dataset, metadata, breakdowns, min_group_size),
        "limitations": list(LIMITATIONS),
    }


# --- Serialization and writing -------------------------------------------------------

def serialize_report(report: Mapping) -> str:
    """ASCII-only JSON with a final newline.

    Every non-ASCII character, including lone surrogates and U+2028/U+2029, is
    written as a ``\\uXXXX`` escape, so the result is always valid UTF-8.
    Key order is the dict's own order. NaN and infinity are rejected.
    """
    if not isinstance(report, Mapping):
        raise ValueError("report must be a dict.")
    try:
        text = json.dumps(report, ensure_ascii=True, allow_nan=False, indent=2)
    except ValueError as error:
        if "ircular" in str(error):
            raise ValueError("The report contains a circular reference.") from error
        raise ValueError("The report contains NaN or infinity, which JSON cannot represent.") from error
    except (TypeError, RecursionError) as error:
        raise ValueError(f"The report contains a value that is not JSON-serializable ({type(error).__name__}).") from error
    if not text.isascii():  # guaranteed by ensure_ascii; checked so it can never be silently lost
        raise ValueError("The serialized report is not ASCII.")
    return text + "\n"


def _read_back(path: Path) -> bytes:
    return path.read_bytes()


def _verify_before_publishing(temporary: Path, data: bytes) -> None:
    """Check the temporary file holds exactly ``data`` and parses as JSON."""
    try:
        written = _read_back(temporary)
        verified = written == data
        if verified:
            json.loads(written.decode("ascii"))
    except (OSError, ValueError):
        verified = False
    if not verified:
        raise OSError("The report could not be verified before publishing; the destination was not changed.")


# os.link errors that mean "hard links are not supported here". Any other error
# (no space, I/O error, access denied, ...) is raised, never worked around.
_LINK_UNSUPPORTED_ERRNOS = frozenset(
    code
    for code in (getattr(errno, name, None) for name in ("EPERM", "ENOTSUP", "EOPNOTSUPP", "ENOSYS", "EMLINK"))
    if code is not None
)


def _remove_if_ours(target: Path, ours: os.stat_result) -> None:
    """Delete ``target`` only if it is still the file this call created."""
    try:
        current = os.stat(target, follow_symlinks=False)
    except FileNotFoundError:
        return
    if (current.st_dev, current.st_ino) == (ours.st_dev, ours.st_ino):
        target.unlink(missing_ok=True)


def _publish_without_overwrite(temporary: Path, target: Path, data: bytes) -> None:
    """Make ``target`` hold ``data`` only if it does not exist, even if created concurrently.

    Normally a hard link from the verified temporary file: atomic, and it fails
    if ``target`` exists. Where hard links are unsupported, falls back to
    exclusive creation (``open(..., "xb")``) and writes the verified bytes. The
    fallback still refuses an existing destination, but it is NOT atomic: the
    file is visible under its final name while it is written, and a crash
    during the write can leave it incomplete. If the fallback write fails, the
    file is removed only if it is still the one this call created.
    """
    try:
        os.link(temporary, target)
        return
    except FileExistsError:
        raise
    except (AttributeError, NotImplementedError):
        pass  # no os.link on this platform
    except OSError as error:
        if error.errno not in _LINK_UNSUPPORTED_ERRNOS:
            raise
    with open(target, "xb") as handle:
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            ours = os.fstat(handle.fileno())
            handle.close()
            _remove_if_ours(target, ours)
            raise


def write_report(report: Mapping, path, *, overwrite: bool = False) -> Path:
    """Write ``serialize_report(report)`` to ``path``.

    Steps: serialize; write a temporary file in the destination directory and
    sync it; read it back and check the bytes match exactly and parse as JSON;
    only then publish it. ``overwrite=True`` publishes with ``os.replace``
    (atomic). ``overwrite=False`` publishes with a hard link, which refuses an
    existing destination even if it was created concurrently (see
    ``_publish_without_overwrite`` for the non-atomic fallback used where hard
    links are unsupported).

    The destination is never deleted or changed when anything fails before
    publishing, and never deleted after publishing. The temporary file is
    always removed. The parent directory must already exist (none is
    created). A destination symlink is refused when ``overwrite=False`` (even
    a dangling one) and replaced by a regular file when ``overwrite=True``;
    the file it pointed to is not touched.

    Reports are created with owner-only permissions (0600, from
    ``tempfile.mkstemp``); overwriting a report also gives it 0600. Error
    messages name the path, never the report's content. Returns the path.
    """
    if not isinstance(overwrite, bool):
        raise ValueError("overwrite must be True or False.")
    data = serialize_report(report).encode("ascii")  # fails before touching the disk

    target = Path(path)
    if not target.parent.is_dir():
        raise FileNotFoundError(f"The report directory does not exist: {str(target.parent)!r}.")
    if target.is_dir():
        raise IsADirectoryError(f"The report path is a directory: {str(target)!r}.")
    if (target.exists() or target.is_symlink()) and not overwrite:
        raise FileExistsError(f"The report file already exists: {str(target)!r}. Pass overwrite=True to replace it.")

    descriptor, temporary_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        _verify_before_publishing(temporary, data)
        if overwrite:
            os.replace(temporary, target)
        else:
            try:
                _publish_without_overwrite(temporary, target, data)
            except FileExistsError as error:
                raise FileExistsError(
                    f"The report file already exists: {str(target)!r}. Pass overwrite=True to replace it."
                ) from error
    finally:
        temporary.unlink(missing_ok=True)  # after os.replace it is already gone
    return target
