"""Tests for app.eval.report: building, serializing and writing evaluation reports.

Everything is synthetic: no Qdrant, Gemini, model, Git, clock or network.
Files are written only under pytest's tmp_path.
"""

import ast
import dataclasses
import enum
import errno
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.eval import report as rp
from app.eval.dataset import validate_dataset
from app.eval.metrics import RankedChunk, evaluate_query, repeated_page_rate, text_overlap_duplicate_rate
from app.eval.report import (
    DEFAULT_MIN_GROUP_SIZE,
    EXPLORATORY_SCORE_THRESHOLDS,
    LIMITATIONS,
    REPORT_SCHEMA_VERSION,
    DocumentInfo,
    QuestionResult,
    RetrievedRef,
    RunMetadata,
    build_report,
    nearest_rank_percentile,
    serialize_report,
    summarize,
    write_report,
)


SINHALA_QUESTION = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
TAMIL_QUESTION = "வெள்ளத்தின் போது என்ன செய்ய வேண்டும்?"

GUIDE, OTHER = "flood_guide.pdf", "other.pdf"
NOW = datetime(2026, 12, 22, 10, 15, 0, tzinfo=timezone.utc)
COMMIT = "d" * 40
SNAPSHOT = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
DOCUMENTS = (DocumentInfo(OTHER, "b" * 64, 5, 8), DocumentInfo(GUIDE, "a" * 64, 10, 20))

# Markers that must never appear in a report.
QUESTION_MARKER = "QUESTION-TEXT-MARKER"
EVIDENCE_MARKER = "EVIDENCE-QUOTE-MARKER"
NOTES_MARKER = "NOTES-MARKER"
CHUNK_MARKER = "CHUNK-TEXT-MARKER"


# --- Builders ---------------------------------------------------------------------------

def metadata(**changes) -> RunMetadata:
    base = RunMetadata(
        generated_at=NOW,
        git_commit=COMMIT,
        git_branch="main",
        git_dirty=False,
        dataset_path="eval/questions.jsonl",
        dataset_sha256="c" * 64,
        documents=DOCUMENTS,
        model_name="intfloat/multilingual-e5-small",
        model_snapshot=SNAPSHOT,
        embedding_dimension=384,
        chunk_size=800,
        chunk_overlap=120,
        retrieval_k=10,
        production_top_k=5,
        min_score=None,
        qdrant_mode="local_memory",
        warmup_queries=1,
    )
    return dataclasses.replace(base, **changes)


def record(qid, *, language="en", category="flood", answerable=True, pages=((GUIDE, 3, 2),),
           review=None, question=None, question_type=None):
    if question_type is None:
        question_type = ("unanswerable" if not answerable else
                         {"en": "english_preparedness", "si": "sinhala", "ta": "tamil"}[language])
    if question is None:
        question = {"en": f"What should I do? {QUESTION_MARKER}", "si": SINHALA_QUESTION, "ta": TAMIL_QUESTION}[language]
    if review is None:
        review = "not_applicable" if language == "en" else "reviewed"
    return {
        "id": qid,
        "question": question,
        "language": language,
        "category": category,
        "question_type": question_type,
        "answerable": answerable,
        "relevant": [
            {"filename": f, "page": p, "grade": g, "evidence": f"Quote {EVIDENCE_MARKER}"}
            for f, p, g in (pages if answerable else ())
        ],
        "translation_review": review,
        "notes": f"note {NOTES_MARKER}",
    }


def result(question, hits=(), latency=1.0, texts=None):
    """Build a QuestionResult as the runner will: metrics from app.eval.metrics."""
    refs, ranked = [], []
    for rank, hit in enumerate(hits, start=1):
        filename, page, *score = hit
        score = score[0] if score else round(0.9 - 0.01 * (rank - 1), 2)
        refs.append(RetrievedRef(rank, filename, page, f"page-{page}-chunk-{rank}", score))
        text = texts[rank - 1] if texts else f"{CHUNK_MARKER} {rank}"
        ranked.append(RankedChunk(filename, page, text))
    metrics = evaluate_query(ranked, question.relevant_pages()) if question.answerable else None
    return QuestionResult(
        question=question,
        retrieved=tuple(refs),
        latency_ms=latency,
        metrics=metrics,
        repeated_page_rate_at_5=repeated_page_rate(ranked, 5),
        text_overlap_duplicate_rate_at_5=text_overlap_duplicate_rate(ranked, 5),
    )


def scenario(**dataset_options):
    """Three answerable questions, one unanswerable, with hand-checkable metrics."""
    dataset = validate_dataset([
        record("en-1"),                                                      # page 3 only
        record("en-2", category="landslide", pages=((GUIDE, 5, 2), (GUIDE, 6, 1))),
        record("si-1", language="si", pages=((OTHER, 2, 2),)),
        record("un-1", category="out_of_scope", answerable=False),
    ], **dataset_options)
    q = {question.id: question for question in dataset.questions}
    results = [
        result(q["en-1"], [(GUIDE, 3), (GUIDE, 4)], latency=1.0),           # RR 1, recall 1
        result(q["en-2"], [(GUIDE, 1), (GUIDE, 5)], latency=2.0),           # RR 1/2, recall 1/2
        result(q["si-1"], [], latency=3.0),                                  # no chunks
        result(q["un-1"], [(GUIDE, 1, 0.85), (GUIDE, 1, 0.80)], latency=4.0),
    ]
    return dataset, results


def built(**options):
    dataset, results = scenario()
    return build_report(results, dataset, metadata(), **options)


def rebuild(results, dataset, **meta):
    return build_report(results, dataset, metadata(**meta))


# --- Percentiles and summaries --------------------------------------------------------------

@pytest.mark.parametrize(("values", "p", "expected"), [
    ([5.0], 50, 5.0),
    ([5.0], 95, 5.0),
    ([1.0, 2.0], 50, 1.0),
    ([1.0, 2.0], 95, 2.0),
    (list(range(1, 21)), 50, 10),
    (list(range(1, 21)), 95, 19),      # ceil(0.95 * 20) = 19
    (list(range(1, 22)), 50, 11),      # ceil(10.5) = 11
    (list(range(1, 22)), 95, 20),      # ceil(19.95) = 20
    (list(range(1, 11)), 70, 7),
    # Exact rank boundaries, where float arithmetic would round across an integer:
    (list(range(1, 101)), 7, 7),       # 7 / 100 * 100 == 7.000000000000001 in floats
    (list(range(1, 501)), 0.2, 1),     # Fraction(0.2) (binary) * 500 / 100 is just above 1
    (list(range(1, 376)), 8.8, 33),    # 8.8 * 375 / 100 == 33.00000000000001 in floats
    (list(range(1, 11)), 100, 10),
    (list(range(1, 11)), 0.001, 1),
    ([3.0, 1.0, 2.0], 50, 2.0),        # unsorted input
    ([-0.5, 0.25], 50, -0.5),          # negative values
])
def test_nearest_rank_percentile(values, p, expected):
    assert nearest_rank_percentile(values, p) == expected


def test_p95_equals_the_maximum_below_twenty_values():
    for n in range(1, 20):
        assert nearest_rank_percentile(list(range(n)), 95) == n - 1


class OddFloat(float):
    """A float subclass whose repr() is not a number (like np.float64 in NumPy 2)."""

    def __repr__(self):
        return f"OddFloat({float(self)})"


class Level(enum.IntEnum):
    P95 = 95


@pytest.mark.parametrize(("values", "p", "expected"), [
    ([1.0, 2.0], OddFloat(50), 1.0),
    (list(range(1, 501)), OddFloat(0.2), 1),     # still read as 1/5, not the binary float
    (list(range(1, 101)), OddFloat(7.0), 7),
    (list(range(1, 21)), Level.P95, 19),          # an int subclass with its own repr()
])
def test_percentile_ignores_a_numeric_subclass_repr(values, p, expected):
    assert repr(p).startswith(("OddFloat(", "<Level."))
    assert nearest_rank_percentile(values, p) == expected


def test_percentile_does_not_modify_its_input():
    values = [3.0, 1.0, 2.0]
    nearest_rank_percentile(values, 50)
    assert values == [3.0, 1.0, 2.0]


@pytest.mark.parametrize("values", [[], [math.nan], [math.inf], [-math.inf], [True], [1.0, "2"], [None]])
def test_percentile_rejects_bad_values(values):
    with pytest.raises(ValueError):
        nearest_rank_percentile(values, 50)


@pytest.mark.parametrize("values", [None, "123", b"12", {"a": 1}, 5])
def test_percentile_rejects_values_that_are_not_a_list(values):
    with pytest.raises(ValueError, match="list or tuple"):
        nearest_rank_percentile(values, 50)


@pytest.mark.parametrize("p", [0, -1, 100.0001, 101, math.nan, math.inf, True, "50", None])
def test_percentile_rejects_bad_p(p):
    with pytest.raises(ValueError, match="p must be"):
        nearest_rank_percentile([1.0, 2.0], p)


def test_summarize():
    assert summarize([3.0, 1.0, 2.0]) == {"n": 3, "min": 1.0, "p50": 2.0, "p95": 3.0, "max": 3.0, "mean": 2.0}


def test_summarize_uses_an_exact_sum():
    assert summarize([0.1] * 10)["mean"] == math.fsum([0.1] * 10) / 10 == 0.1


def test_summarize_of_nothing_is_null_not_zero():
    assert summarize([]) == {"n": 0, "min": None, "p50": None, "p95": None, "max": None, "mean": None}


@pytest.mark.parametrize("values", [[math.nan], [True, 1.0], ["x"]])
def test_summarize_rejects_bad_values(values):
    with pytest.raises(ValueError, match="finite numbers"):
        summarize(values)


# --- Report structure ---------------------------------------------------------------------

def test_top_level_keys_are_in_a_fixed_order():
    assert list(built()) == [
        "schema_version", "generated_at", "scope", "code", "dataset", "corpus", "configuration",
        "aggregate", "breakdowns", "questions", "warnings", "limitations",
    ]


def test_header_sections():
    report = built()

    assert report["schema_version"] == REPORT_SCHEMA_VERSION == 1
    assert report["generated_at"] == "2026-12-22T10:15:00.000000Z"
    assert report["scope"] == {"kind": "retrieval_only", "answer_generation": False,
                               "evaluated_questions": 4, "excluded_questions": 0}
    assert report["code"] == {"git_commit": COMMIT, "git_branch": "main", "git_dirty": False}
    assert report["dataset"] == {
        "path": "eval/questions.jsonl", "sha256": "c" * 64, "include_unreviewed": False,
        "summary": {"total": 4, "accepted": 4, "excluded_unreviewed": 0, "accepted_unreviewed": 0,
                    "answerable": 3, "unanswerable": 1, "by_language": {"en": 3, "si": 1}},
    }


def test_corpus_documents_are_sorted_by_filename():
    assert built()["corpus"]["documents"] == [
        {"filename": GUIDE, "sha256": "a" * 64, "pages": 10, "chunks": 20},
        {"filename": OTHER, "sha256": "b" * 64, "pages": 5, "chunks": 8},
    ]


def test_configuration():
    assert built()["configuration"] == {
        "embedding_model": "intfloat/multilingual-e5-small", "model_snapshot": SNAPSHOT,
        "embedding_dimension": 384, "chunk_size": 800, "chunk_overlap": 120,
        "retrieval_k": 10, "metric_depth": 5, "production_top_k": 5, "min_score": None,
        "qdrant_mode": "local_memory", "warmup_queries": 1,
    }


def test_timestamps_are_converted_to_utc():
    sri_lanka = timezone(timedelta(hours=5, minutes=30))
    dataset, results = scenario()

    report = rebuild(results, dataset, generated_at=datetime(2026, 12, 22, 15, 45, 0, 123456, tzinfo=sri_lanka))

    assert report["generated_at"] == "2026-12-22T10:15:00.123456Z"


def test_limitations_are_fixed_and_state_the_scope():
    limitations = built()["limitations"]

    assert limitations == list(LIMITATIONS)
    assert any(text.startswith("Retrieval only") for text in limitations)
    assert any("uncalibrated" in text for text in limitations)


# --- Aggregate metrics ----------------------------------------------------------------------

def test_ranking_metrics_use_answerable_questions_only():
    ranking = built()["aggregate"]["ranking"]

    # en-1: recall 1, P@5 1/5, RR 1, nDCG 1.  en-2: page 5 (grade 2) at rank 2 of pages {5: 2, 6: 1}.
    # si-1: nothing retrieved, all 0.  un-1 is not included.
    ndcg_en2 = (2 / math.log2(3)) / (2 / math.log2(2) + 1 / math.log2(3))
    assert ranking["n"] == 3
    assert ranking["recall_at_5"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert ranking["recall_at_10"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert ranking["precision_at_5"] == pytest.approx((0.2 + 0.2 + 0) / 3)
    assert ranking["mrr_at_10"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert ranking["ndcg_at_5"] == pytest.approx((1 + ndcg_en2 + 0) / 3)


def test_ranking_means_are_exactly_the_mean_of_the_per_question_values():
    report = built()
    per_question = [q["ranking"] for q in report["questions"] if q["ranking"] is not None]

    for name in ("recall_at_5", "recall_at_10", "precision_at_5", "ndcg_at_5"):
        assert report["aggregate"]["ranking"][name] == math.fsum(q[name] for q in per_question) / 3
    assert report["aggregate"]["ranking"]["mrr_at_10"] == math.fsum(q["reciprocal_rank_at_10"] for q in per_question) / 3


def test_mrr_is_labelled_at_10():
    report = built()

    assert "mrr_at_10" in report["aggregate"]["ranking"]
    assert not {"mrr", "reciprocal_rank"} & report["aggregate"]["ranking"].keys()
    assert "reciprocal_rank_at_10" in report["questions"][0]["ranking"]


def test_duplicates_and_latency_include_unanswerable_questions():
    dataset, results = scenario()
    aggregate = build_report(results, dataset, metadata())["aggregate"]

    assert aggregate["duplicates"]["n"] == 4
    for field in ("repeated_page_rate_at_5", "text_overlap_duplicate_rate_at_5"):
        assert aggregate["duplicates"][field] == math.fsum(getattr(r, field) for r in results) / 4
    assert aggregate["duplicates"]["repeated_page_rate_at_5"] > 0  # un-1 repeats page 1
    assert aggregate["latency_ms"] == {"n": 4, "min": 1.0, "p50": 2.0, "p95": 4.0, "max": 4.0, "mean": 2.5}


def test_text_overlap_duplicates_are_aggregated():
    question = validate_dataset([record("en-1")]).questions[0]
    same = "Move to higher ground before the water rises."
    one = result(question, [(GUIDE, 3), (GUIDE, 4)], texts=[same, same])

    report = build_report([one], validate_dataset([record("en-1")]), metadata())

    assert one.text_overlap_duplicate_rate_at_5 > 0
    assert report["aggregate"]["duplicates"]["text_overlap_duplicate_rate_at_5"] == one.text_overlap_duplicate_rate_at_5


def test_top1_score_summaries():
    top1 = built()["aggregate"]["top1_score"]

    assert top1["answerable"] == {"n": 2, "min": 0.9, "p50": 0.9, "p95": 0.9, "max": 0.9, "mean": 0.9}
    assert top1["unanswerable"] == {"n": 1, "min": 0.85, "p50": 0.85, "p95": 0.85, "max": 0.85, "mean": 0.85}
    assert top1["answerable_without_results"] == 1
    assert top1["unanswerable_without_results"] == 0


def test_counts_in_the_aggregate():
    aggregate = built()["aggregate"]

    assert (aggregate["n"], aggregate["answerable_n"], aggregate["unanswerable_n"]) == (4, 3, 1)


# --- Exploratory score thresholds -----------------------------------------------------------

def test_default_thresholds_are_the_approved_exploratory_values():
    assert EXPLORATORY_SCORE_THRESHOLDS == (0.80, 0.82, 0.84, 0.86, 0.88)
    assert DEFAULT_MIN_GROUP_SIZE == 5


def test_threshold_analysis_is_labelled_uncalibrated():
    analysis = built()["aggregate"]["exploratory_score_thresholds"]

    assert analysis["calibrated"] is False
    assert "NOT calibrated relevance or safety thresholds" in analysis["note"]
    assert analysis["comparison"] == "top-1 score >= threshold"
    assert [row["threshold"] for row in analysis["rows"]] == [0.80, 0.82, 0.84, 0.86, 0.88]


def test_threshold_counts_and_rates():
    analysis = built()["aggregate"]["exploratory_score_thresholds"]

    # Unanswerable top-1: 0.85. Answerable top-1: 0.9, 0.9 (si-1 has none) of 3 answerable.
    assert (analysis["unanswerable_n"], analysis["answerable_n"]) == (1, 3)
    assert [(r["unanswerable_at_or_above"], r["unanswerable_rate"]) for r in analysis["rows"]] == [
        (1, 1.0), (1, 1.0), (1, 1.0), (0, 0.0), (0, 0.0)
    ]
    assert [(r["answerable_at_or_above"], r["answerable_rate"]) for r in analysis["rows"]] == [(2, 2 / 3)] * 5


def test_a_score_equal_to_a_threshold_counts_as_at_or_above():
    dataset = validate_dataset([record("un-1", category="out_of_scope", answerable=False)])
    results = [result(dataset.questions[0], [(GUIDE, 1, 0.84)])]

    rows = build_report(results, dataset, metadata())["aggregate"]["exploratory_score_thresholds"]["rows"]

    assert [row["unanswerable_at_or_above"] for row in rows] == [1, 1, 1, 0, 0]


def test_custom_and_empty_thresholds():
    assert [r["threshold"] for r in built(score_thresholds=[0.5])["aggregate"]["exploratory_score_thresholds"]["rows"]] == [0.5]
    assert built(score_thresholds=())["aggregate"]["exploratory_score_thresholds"]["rows"] == []


@pytest.mark.parametrize("thresholds", [[0.8, 0.8], [0.9, 0.8], [1.5], [-1.5], [math.nan], [True], ["0.8"], None, "0.8"])
def test_bad_thresholds_are_rejected(thresholds):
    with pytest.raises(ValueError, match="score_thresholds"):
        built(score_thresholds=thresholds)


# --- Breakdowns -----------------------------------------------------------------------------

def test_breakdowns_cover_every_dimension_in_canonical_order():
    breakdowns = built()["breakdowns"]

    assert list(breakdowns) == ["language", "category", "question_type", "translation_review"]
    assert list(breakdowns["language"]) == ["en", "si"]
    assert list(breakdowns["category"]) == ["flood", "landslide", "out_of_scope"]
    assert list(breakdowns["question_type"]) == ["english_preparedness", "sinhala", "unanswerable"]
    assert list(breakdowns["translation_review"]) == ["not_applicable", "reviewed"]


def test_breakdown_group_values():
    language = built()["breakdowns"]["language"]

    assert (language["en"]["n"], language["en"]["answerable_n"], language["en"]["unanswerable_n"]) == (3, 2, 1)
    assert language["en"]["ranking"]["recall_at_5"] == pytest.approx(0.75)
    assert language["en"]["latency_ms"]["n"] == 3
    assert language["si"]["ranking"] == {"n": 1, "recall_at_5": 0.0, "recall_at_10": 0.0, "precision_at_5": 0.0,
                                         "mrr_at_10": 0.0, "ndcg_at_5": 0.0}


def test_a_group_without_answerable_questions_has_null_ranking_metrics():
    out_of_scope = built()["breakdowns"]["category"]["out_of_scope"]

    assert out_of_scope["ranking"] == {"n": 0, "recall_at_5": None, "recall_at_10": None,
                                       "precision_at_5": None, "mrr_at_10": None, "ndcg_at_5": None}
    assert out_of_scope["duplicates"]["n"] == 1  # still measured
    assert out_of_scope["top1_score"]["answerable"]["n"] == 0


def test_breakdowns_do_not_include_the_threshold_analysis():
    assert "exploratory_score_thresholds" not in built()["breakdowns"]["language"]["en"]


# --- Per-question entries -------------------------------------------------------------------

def test_question_entries():
    questions = built()["questions"]

    assert [q["id"] for q in questions] == ["en-1", "en-2", "si-1", "un-1"]
    first = questions[0]
    assert list(first) == ["id", "line", "language", "category", "question_type", "answerable",
                           "translation_review", "provisional", "latency_ms", "ranking", "duplicates",
                           "top1_score", "relevant", "retrieved"]
    assert first["line"] == 1
    assert first["relevant"] == [{"filename": GUIDE, "page": 3, "grade": 2}]
    assert first["retrieved"][0] == {"rank": 1, "filename": GUIDE, "page": 3, "chunk_id": "page-3-chunk-1", "score": 0.9}
    assert questions[2]["top1_score"] is None and questions[2]["retrieved"] == []
    assert questions[3]["ranking"] is None and questions[3]["relevant"] == []
    assert questions[3]["duplicates"]["repeated_page_rate_at_5"] > 0


def test_every_metric_of_every_question_is_reported():
    dataset, results = scenario()
    questions = build_report(results, dataset, metadata())["questions"]

    for entry, one in zip(questions, results):
        if one.metrics is None:
            assert entry["ranking"] is None
            continue
        assert entry["ranking"] == {
            "recall_at_5": one.metrics.recall_at_5, "recall_at_10": one.metrics.recall_at_10,
            "precision_at_5": one.metrics.precision_at_5, "ndcg_at_5": one.metrics.ndcg_at_5,
            "reciprocal_rank_at_10": one.metrics.reciprocal_rank,
        }
        assert entry["duplicates"] == {
            "repeated_page_rate_at_5": one.metrics.repeated_page_rate_at_5,
            "text_overlap_duplicate_rate_at_5": one.metrics.text_overlap_duplicate_rate_at_5,
        }


def test_full_float_precision_is_kept():
    dataset = validate_dataset([record("en-1")])
    precise = result(dataset.questions[0], [(GUIDE, 3, 0.8765432109876543)], latency=12.345678901234567)

    report = build_report([precise], dataset, metadata())
    reread = json.loads(serialize_report(report))

    assert reread["questions"][0]["retrieved"][0]["score"] == 0.8765432109876543
    assert reread["questions"][0]["latency_ms"] == 12.345678901234567


# --- Empty and one-sided datasets ---------------------------------------------------------------

def test_a_dataset_with_no_evaluated_questions():
    dataset = validate_dataset([record("si-1", language="si", review="needs_native_review")])
    assert dataset.questions == ()

    report = build_report([], dataset, metadata())

    assert report["scope"]["evaluated_questions"] == 0 and report["scope"]["excluded_questions"] == 1
    assert report["aggregate"]["ranking"]["recall_at_5"] is None
    assert report["aggregate"]["duplicates"]["repeated_page_rate_at_5"] is None
    assert report["aggregate"]["latency_ms"]["p50"] is None
    assert all(row["unanswerable_rate"] is None and row["answerable_rate"] is None
               for row in report["aggregate"]["exploratory_score_thresholds"]["rows"])
    assert report["breakdowns"] == {"language": {}, "category": {}, "question_type": {}, "translation_review": {}}
    assert report["questions"] == []
    assert report["warnings"][0] == "No questions were evaluated; every metric is null."


def test_an_unanswerable_only_dataset():
    dataset = validate_dataset([record(f"un-{i}", category="out_of_scope", answerable=False) for i in range(5)])
    results = [result(q, [(GUIDE, 1, 0.81)]) for q in dataset.questions]

    report = build_report(results, dataset, metadata())

    assert report["aggregate"]["ranking"]["n"] == 0 and report["aggregate"]["ranking"]["mrr_at_10"] is None
    assert report["aggregate"]["duplicates"]["n"] == 5
    assert "No answerable questions were evaluated; ranking metrics are null." in report["warnings"]
    assert report["aggregate"]["exploratory_score_thresholds"]["rows"][0]["answerable_rate"] is None


def test_an_answerable_only_dataset_warns_about_the_threshold_analysis():
    dataset = validate_dataset([record("en-1")])
    report = build_report([result(dataset.questions[0], [(GUIDE, 3)])], dataset, metadata())

    assert ("No unanswerable questions were evaluated; the exploratory threshold analysis "
            "has no unanswerable data.") in report["warnings"]
    assert report["aggregate"]["exploratory_score_thresholds"]["rows"][0]["unanswerable_rate"] is None


# --- Warnings -----------------------------------------------------------------------------

def test_small_group_warnings():
    warnings = built()["warnings"]

    assert "Only 4 questions evaluated (fewer than 5); averages and percentiles are not reliable." in warnings
    assert "language 'si' has 1 question (fewer than 5); its metrics are not reliable." in warnings
    assert "language 'en' has 3 questions (fewer than 5); its metrics are not reliable." in warnings
    assert "category 'out_of_scope' has 1 question (fewer than 5); its metrics are not reliable." in warnings
    assert "translation_review 'reviewed' has 1 question (fewer than 5); its metrics are not reliable." in warnings
    assert "Only 3 answerable questions evaluated (fewer than 5); ranking metrics are not reliable." in warnings
    assert ("Only 1 unanswerable question evaluated (fewer than 5); score statistics for them "
            "are not reliable.") in warnings
    assert "1 question returned no chunks." in warnings


def test_min_group_size_controls_the_warnings():
    warnings = built(min_group_size=1)["warnings"]

    assert not any("fewer than" in warning for warning in warnings)


@pytest.mark.parametrize("size", [0, -1, True, 2.0, None])
def test_bad_min_group_size_is_rejected(size):
    with pytest.raises(ValueError, match="min_group_size"):
        built(min_group_size=size)


def test_a_clean_run_has_no_git_or_model_warnings():
    warnings = built()["warnings"]

    assert not any("Git" in w or "working tree" in w or "snapshot" in w or "min_score" in w for w in warnings)


@pytest.mark.parametrize(("changes", "expected"), [
    ({"git_commit": None}, "The Git commit is unknown; the code version cannot be reproduced from this report."),
    ({"git_branch": None}, "The Git branch is unknown (or HEAD was detached)."),
    ({"git_dirty": None}, "It is unknown whether the working tree had uncommitted changes."),
    ({"git_dirty": True}, "The working tree had uncommitted changes; the code may differ from the recorded commit."),
    ({"model_snapshot": None}, "The embedding model snapshot is unknown; the model version cannot be reproduced from this report."),
])
def test_git_and_model_warnings(changes, expected):
    dataset, results = scenario()

    assert expected in rebuild(results, dataset, **changes)["warnings"]


def test_min_score_filtering_is_warned_about():
    dataset, results = scenario()

    report = rebuild(results, dataset, min_score=0.8)

    assert "min_score=0.8 filtering was applied; metrics reflect the filtered results." in report["warnings"]
    assert report["configuration"]["min_score"] == 0.8


def test_included_unreviewed_translations_are_provisional():
    dataset = validate_dataset([record("en-1"), record("si-1", language="si", pages=((OTHER, 2, 2),),
                                                      review="needs_native_review")],
                               include_unreviewed=True)
    results = [result(dataset.questions[0], [(GUIDE, 3)]), result(dataset.questions[1], [(OTHER, 2)])]

    report = build_report(results, dataset, metadata())

    assert ("1 unreviewed translation (needs_native_review) included; "
            "results involving them are provisional.") in report["warnings"]
    assert [q["provisional"] for q in report["questions"]] == [False, True]
    assert report["dataset"]["include_unreviewed"] is True
    assert "needs_native_review" in report["breakdowns"]["translation_review"]


def test_excluded_unreviewed_translations_are_reported():
    dataset = validate_dataset([record("en-1"), record("si-1", language="si", review="needs_native_review")])
    report = build_report([result(dataset.questions[0], [(GUIDE, 3)])], dataset, metadata())

    assert "1 unreviewed translation excluded from the evaluation." in report["warnings"]
    assert report["scope"]["excluded_questions"] == 1
    assert not any("provisional" in warning for warning in report["warnings"])


def test_warnings_are_in_a_deterministic_order():
    dataset, results = scenario()
    meta = dict(git_commit=None, git_dirty=True, model_snapshot=None)

    assert rebuild(results, dataset, **meta)["warnings"] == rebuild(results, dataset, **meta)["warnings"]


# --- Metadata validation ---------------------------------------------------------------------

@pytest.mark.parametrize(("changes", "message"), [
    ({"generated_at": datetime(2026, 12, 22, 10, 15)}, "timezone-aware"),
    ({"generated_at": "2026-12-22T10:15:00Z"}, "must be a datetime"),
    ({"generated_at": None}, "must be a datetime"),
    ({"git_commit": "abc1234"}, "git_commit"),
    ({"git_commit": "D" * 40}, "git_commit"),
    ({"git_commit": "d" * 41}, "git_commit"),
    ({"git_branch": ""}, "git_branch"),
    ({"git_branch": " main"}, "git_branch"),
    ({"git_branch": 1}, "git_branch"),
    ({"git_dirty": "no"}, "git_dirty"),
    ({"git_dirty": 0}, "git_dirty"),
    ({"dataset_path": "/Users/someone/questions.jsonl"}, "relative path"),
    ({"dataset_path": "C:\\data\\questions.jsonl"}, "relative path"),
    ({"dataset_path": "~/questions.jsonl"}, "relative path"),
    ({"dataset_path": "../questions.jsonl"}, "'..'"),
    ({"dataset_path": "eval\\..\\questions.jsonl"}, "'..'"),
    ({"dataset_path": ""}, "dataset_path"),
    ({"dataset_sha256": "c" * 63}, "dataset_sha256"),
    ({"dataset_sha256": "C" * 64}, "dataset_sha256"),
    ({"dataset_sha256": "g" * 64}, "dataset_sha256"),
    ({"dataset_sha256": None}, "dataset_sha256"),
    ({"documents": ()}, "at least one corpus document"),
    ({"documents": None}, "documents must be a list"),
    ({"documents": ({"filename": GUIDE},)}, "must be a DocumentInfo"),
    ({"documents": (DocumentInfo(GUIDE, "a" * 64, 10, 20), DocumentInfo(GUIDE, "b" * 64, 5, 8))}, "listed twice; labels"),
    ({"documents": (DocumentInfo(GUIDE, "a" * 64, 10, 20), DocumentInfo(OTHER, "a" * 64, 5, 8))}, "same file was ingested twice"),
    ({"documents": (DocumentInfo("dir/guide.pdf", "a" * 64, 10, 20),)}, "without directories"),
    ({"documents": (DocumentInfo(GUIDE, "a" * 64, 0, 20),)}, "page_count"),
    ({"documents": (DocumentInfo(GUIDE, "a" * 64, True, 20),)}, "page_count"),
    ({"documents": (DocumentInfo(GUIDE, "a" * 64, 10, 0),)}, "chunk_count"),
    ({"documents": (DocumentInfo(GUIDE, "x", 10, 20),)}, "sha256"),
    ({"model_name": ""}, "model_name"),
    ({"model_snapshot": "abc"}, "model_snapshot"),
    ({"embedding_dimension": 0}, "embedding_dimension"),
    ({"embedding_dimension": True}, "embedding_dimension"),
    ({"chunk_size": 0}, "chunk_size"),
    ({"chunk_overlap": -1}, "chunk_overlap"),
    ({"chunk_overlap": 800}, "smaller than chunk_size"),
    ({"retrieval_k": 5}, "retrieval_k must be 10"),
    ({"retrieval_k": 11}, "retrieval_k must be 10"),
    ({"retrieval_k": 10.0}, "retrieval_k must be 10"),
    ({"production_top_k": 0}, "production_top_k"),
    ({"production_top_k": 11}, "must not exceed retrieval_k"),
    ({"min_score": 1.5}, "min_score"),
    ({"min_score": math.nan}, "min_score"),
    ({"min_score": True}, "min_score"),
    ({"qdrant_mode": "server"}, "qdrant_mode"),
    ({"qdrant_mode": "production"}, "qdrant_mode"),
    ({"warmup_queries": -1}, "warmup_queries"),
    ({"warmup_queries": True}, "warmup_queries"),
])
def test_malformed_metadata_is_rejected(changes, message):
    dataset, results = scenario()

    with pytest.raises(ValueError, match=message.replace("\\", "\\\\").replace("(", "\\(")):
        rebuild(results, dataset, **changes)


def test_valid_metadata_variants_are_accepted():
    dataset, results = scenario()

    for changes in ({"git_commit": "e" * 64}, {"git_commit": None, "git_branch": None, "git_dirty": None},
                    {"model_snapshot": None}, {"chunk_overlap": 0}, {"production_top_k": 10},
                    {"min_score": -1.0}, {"warmup_queries": 0}, {"dataset_path": "eval/sub/q.jsonl"}):
        rebuild(results, dataset, **changes)


def test_metadata_and_dataset_must_have_the_right_types():
    dataset, results = scenario()

    with pytest.raises(ValueError, match="metadata must be a RunMetadata"):
        build_report(results, dataset, {"generated_at": NOW})
    with pytest.raises(ValueError, match="dataset must be an EvaluationDataset"):
        build_report(results, list(dataset.questions), metadata())


# --- Result validation -------------------------------------------------------------------------

def replace_first(results, **changes):
    return [dataclasses.replace(results[0], **changes), *results[1:]]


def ref(rank, page=3, score=0.9, filename=GUIDE, chunk=None):
    return RetrievedRef(rank, filename, page, chunk or f"page-{page}-chunk-{rank}", score)


@pytest.mark.parametrize("latency", [-0.001, math.nan, math.inf, True, "1.0", None])
def test_bad_latency_is_rejected(latency):
    dataset, results = scenario()

    with pytest.raises(ValueError, match="latency_ms"):
        build_report(replace_first(results, latency_ms=latency), dataset, metadata())


def test_zero_latency_is_accepted():
    dataset, results = scenario()
    build_report(replace_first(results, latency_ms=0), dataset, metadata())


def check_rejected(dataset, results, message):
    with pytest.raises(ValueError, match=message):
        build_report(results, dataset, metadata())


@pytest.mark.parametrize(("retrieved", "message"), [
    ((ref(0),), r"rank must be 1"),
    ((ref(2),), r"rank must be 1"),
    ((ref(1), ref(3, page=4)), r"retrieved\[1\]\.rank must be 2"),
    ((ref(1), ref(1, page=4)), r"retrieved\[1\]\.rank must be 2"),
    ((RetrievedRef(True, GUIDE, 3, "c", 0.9),), r"rank must be 1"),
    ((ref(1, score=1.5),), r"score must be from"),
    ((ref(1, score=-1.1),), r"score must be from"),
    ((ref(1, score=math.nan),), r"score must be a finite number"),
    ((ref(1, score=True),), r"score must be a finite number"),
    ((ref(1, score=0.5), ref(2, page=4, score=0.6)), r"higher than the previous rank"),
    ((ref(1, filename="missing.pdf"),), r"'missing.pdf' is not a corpus document"),
    ((ref(1, page=11),), r"beyond the document's 10 pages"),
    ((ref(1, page=0),), r"page must be an integer"),
    ((ref(1, chunk=" "),), r"chunk_id must be"),
    ((ref(1, chunk="c"), ref(2, page=4, chunk="c")), r"retrieved twice"),
    (("not a ref",), r"must be a RetrievedRef"),
    ("page-3", r"retrieved must be a list or tuple"),
])
def test_bad_retrieved_chunks_are_rejected(retrieved, message):
    dataset, results = scenario()
    # Metrics are checked after the chunks, so only the chunk problem is reported.
    check_rejected(dataset, replace_first(results, retrieved=retrieved), message)


def test_more_chunks_than_retrieval_k_are_rejected():
    dataset, results = scenario()
    eleven = tuple(ref(i, page=1 + i % 10, chunk=f"c{i}") for i in range(1, 12))

    check_rejected(dataset, replace_first(results, retrieved=eleven), "more than retrieval_k=10")


def test_scores_within_rounding_tolerance_and_ties_are_accepted():
    dataset = validate_dataset([record("en-1")])
    question = dataset.questions[0]
    build_report([result(question, [(GUIDE, 3, 1.0000001), (GUIDE, 4, 1.0000001)])], dataset, metadata())
    build_report([result(question, [(GUIDE, 3, -1.0)])], dataset, metadata())


def test_a_page_of_none_is_accepted():
    dataset = validate_dataset([record("en-1")])
    build_report([result(dataset.questions[0], [(GUIDE, None), (GUIDE, 3)])], dataset, metadata())


def test_scores_below_min_score_are_rejected():
    dataset, results = scenario()  # un-1 has a chunk scored 0.80

    with pytest.raises(ValueError, match="below min_score=0.81"):
        rebuild(results, dataset, min_score=0.81)


def test_answerable_questions_need_metrics():
    dataset, results = scenario()

    check_rejected(dataset, replace_first(results, metrics=None), "needs metrics from evaluate_query")


def test_unanswerable_questions_must_not_have_ranking_metrics():
    dataset, results = scenario()
    results[3] = dataclasses.replace(results[3], metrics=results[0].metrics)

    check_rejected(dataset, results, "must not have ranking metrics")


def test_metrics_must_match_the_retrieved_pages():
    dataset, results = scenario()
    # en-2's metrics (RR 1/2) attached to en-1's results (RR 1) and duplicate rates kept consistent.
    wrong = dataclasses.replace(results[1].metrics,
                                repeated_page_rate_at_5=results[0].repeated_page_rate_at_5,
                                text_overlap_duplicate_rate_at_5=results[0].text_overlap_duplicate_rate_at_5)

    check_rejected(dataset, replace_first(results, metrics=wrong), "does not match the retrieved and labelled pages")


@pytest.mark.parametrize("field", ["recall_at_5", "recall_at_10", "precision_at_5", "reciprocal_rank", "ndcg_at_5"])
def test_each_ranking_metric_is_checked(field):
    dataset, results = scenario()
    original = getattr(results[0].metrics, field)
    wrong = dataclasses.replace(results[0].metrics, **{field: 0.5 if original != 0.5 else 0.25})

    check_rejected(dataset, replace_first(results, metrics=wrong), f"metrics.{field} does not match")


@pytest.mark.parametrize("value", [math.nan, 1.5, -0.1, True])
def test_metric_values_must_be_finite_scores(value):
    dataset, results = scenario()
    wrong = dataclasses.replace(results[0].metrics, recall_at_5=value)

    check_rejected(dataset, replace_first(results, metrics=wrong), "metrics.recall_at_5 must be")


def test_metrics_must_be_query_metrics():
    dataset, results = scenario()

    check_rejected(dataset, replace_first(results, metrics={"recall_at_5": 1.0}), "needs metrics from evaluate_query")


def test_duplicate_rates_must_match_the_metrics():
    dataset, results = scenario()

    actual = results[0].text_overlap_duplicate_rate_at_5
    different = 0.25 if actual != 0.25 else 0.75

    check_rejected(dataset, replace_first(results, text_overlap_duplicate_rate_at_5=different),
                   "text_overlap_duplicate_rate_at_5 differs from metrics")


def test_repeated_page_rate_must_match_the_retrieved_pages():
    dataset, results = scenario()
    results[3] = dataclasses.replace(results[3], repeated_page_rate_at_5=0.0)  # unanswerable: no metrics

    check_rejected(dataset, results, "repeated_page_rate_at_5 does not match the retrieved pages")


@pytest.mark.parametrize("value", [math.nan, 1.5, -0.1, True, None])
def test_duplicate_rates_must_be_scores(value):
    dataset, results = scenario()
    results[3] = dataclasses.replace(results[3], text_overlap_duplicate_rate_at_5=value)

    check_rejected(dataset, results, "text_overlap_duplicate_rate_at_5 must be")


def test_labels_must_name_corpus_documents_and_pages():
    dataset = validate_dataset([record("en-1", pages=((GUIDE, 3, 2), ("unknown.pdf", 1, 1)))])
    check_rejected(dataset, [result(dataset.questions[0], [(GUIDE, 3)])], "labelled file 'unknown.pdf' is not a corpus document")

    dataset = validate_dataset([record("en-1", pages=((OTHER, 6, 2),))])
    check_rejected(dataset, [result(dataset.questions[0], [(GUIDE, 3)])], "labelled page 6 of 'other.pdf' is beyond")


def test_results_must_be_question_results():
    dataset, results = scenario()

    check_rejected(dataset, ["x", *results[1:]], r"results\[0\] must be a QuestionResult")
    check_rejected(dataset, replace_first(results, question={"id": "en-1"}), r"question must be an EvalQuestion")
    for bad in (None, "results", {"en-1": results[0]}):
        check_rejected(dataset, bad, "results must be a list or tuple")


def test_results_may_be_any_iterable():
    dataset, results = scenario()

    assert build_report(iter(results), dataset, metadata()) == build_report(tuple(results), dataset, metadata())


# --- Results must cover the dataset exactly ------------------------------------------------------

def test_duplicate_question_ids_are_rejected():
    dataset, results = scenario()

    check_rejected(dataset, [*results, results[0]], "question id 'en-1' has more than one result")


def test_a_missing_result_is_rejected():
    dataset, results = scenario()

    check_rejected(dataset, results[:3], r"1 evaluated question\(s\) have no result, starting with 'un-1'")


def test_results_for_excluded_questions_are_rejected():
    dataset = validate_dataset([record("en-1"), record("si-9", language="si", review="needs_native_review")])
    excluded = result(dataset.excluded[0], [])

    check_rejected(dataset, [result(dataset.questions[0], [(GUIDE, 3)]), excluded],
                   r"1 result\(s\) are for questions that were not evaluated .*'si-9'")


def test_results_must_follow_the_dataset_order():
    dataset, results = scenario()

    check_rejected(dataset, [results[1], results[0], *results[2:]], "same order as dataset.questions")


def test_a_result_for_a_different_version_of_a_question_is_rejected():
    dataset, results = scenario()
    other_version = dataclasses.replace(results[0].question, line=99)

    check_rejected(dataset, replace_first(results, question=other_version), "different version of that question")


# --- Text exclusion and determinism ----------------------------------------------------------------

FORBIDDEN_KEYS = {"question", "question_text", "text", "evidence", "quote", "notes", "chunk_text", "content"}


def all_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from all_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from all_keys(item)


def test_question_evidence_notes_and_chunk_text_never_appear():
    text = serialize_report(built())
    report = json.loads(text)

    assert not set(all_keys(report)) & FORBIDDEN_KEYS
    for entry in report["questions"]:
        assert set(entry) == {"id", "line", "language", "category", "question_type", "answerable",
                              "translation_review", "provisional", "latency_ms", "ranking", "duplicates",
                              "top1_score", "relevant", "retrieved"}
        assert all(set(label) == {"filename", "page", "grade"} for label in entry["relevant"])
        assert all(set(chunk) == {"rank", "filename", "page", "chunk_id", "score"} for chunk in entry["retrieved"])
    # And none of the marker strings appear anywhere, as keys or values.
    for marker in (QUESTION_MARKER, EVIDENCE_MARKER, NOTES_MARKER, CHUNK_MARKER):
        assert marker not in text


def test_sinhala_and_tamil_question_text_does_not_appear_even_escaped():
    report = built()
    text = serialize_report(report)

    for phrase in (SINHALA_QUESTION, TAMIL_QUESTION):
        assert phrase not in text
        assert json.dumps(phrase)[1:-1] not in text  # the \\u-escaped form


def test_identical_inputs_give_identical_output():
    first = serialize_report(built())
    second = serialize_report(built())

    assert first == second


def test_building_a_report_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    built()

    assert list(tmp_path.iterdir()) == []


# --- Serialization -------------------------------------------------------------------------------

def test_serialization_is_ascii_json_with_one_final_newline():
    report = built()
    text = serialize_report(report)

    assert text.isascii()
    assert text.endswith("}\n") and not text.endswith("\n\n")
    assert text == json.dumps(report, ensure_ascii=True, allow_nan=False, indent=2) + "\n"
    assert json.loads(text) == report
    text.encode("utf-8")


def test_key_order_is_preserved_not_sorted():
    assert serialize_report({"b": 1, "a": 2}) == '{\n  "b": 1,\n  "a": 2\n}\n'


def test_lone_surrogates_in_report_metadata_serialize_safely():
    dataset, results = scenario()
    surrogate_results = replace_first(results, retrieved=(ref(1, chunk="chunk-\ud800"), ref(2, page=4)))
    report = build_report(surrogate_results, dataset, metadata(git_branch="feature-\udfff", model_name="model-\ud83c"))

    text = serialize_report(report)
    data = text.encode("utf-8")  # cannot fail: the text is ASCII

    assert data.isascii()
    assert "chunk-\\ud800" in text and "feature-\\udfff" in text and "model-\\ud83c" in text
    assert json.loads(text)["code"]["git_branch"] == "feature-\udfff"


def test_lone_surrogates_in_any_dict_serialize_safely():
    text = serialize_report({"id \ud800": "\udc00 value", "list": ["\ud83c"]})

    assert text.isascii()
    assert json.loads(text) == {"id \ud800": "\udc00 value", "list": ["\ud83c"]}


@pytest.mark.parametrize("char", ["\u2028", "\u2029", "\u0085", "\x00", "\x1b"])
def test_line_separators_and_control_characters_are_escaped(char):
    text = serialize_report({"model": f"a{char}b"})

    assert char not in text
    assert json.loads(text) == {"model": f"a{char}b"}


def test_sinhala_and_tamil_round_trip():
    sinhala_file, tamil_file = "ගංවතුර_මාර්ගෝපදේශය.pdf", "வெள்ள_வழிகாட்டி.pdf"
    documents = (DocumentInfo(sinhala_file, "a" * 64, 10, 20), DocumentInfo(tamil_file, "b" * 64, 5, 8))
    dataset = validate_dataset([record("si-1", language="si", pages=((sinhala_file, 2, 2),)),
                                record("ta-1", language="ta", pages=((tamil_file, 1, 2),))])
    results = [result(dataset.questions[0], [(sinhala_file, 2)]), result(dataset.questions[1], [(tamil_file, 1)])]

    text = serialize_report(build_report(results, dataset, metadata(documents=documents)))
    reread = json.loads(text)

    assert text.isascii() and sinhala_file not in text
    assert [d["filename"] for d in reread["corpus"]["documents"]] == sorted([sinhala_file, tamil_file])
    assert reread["questions"][0]["relevant"][0]["filename"] == sinhala_file
    assert reread["questions"][1]["retrieved"][0]["filename"] == tamil_file


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_nan_and_infinity_are_rejected(value):
    with pytest.raises(ValueError, match="NaN or infinity"):
        serialize_report({"score": value})


@pytest.mark.parametrize("value", [object(), {1, 2}, b"bytes"])
def test_values_that_are_not_json_are_rejected(value):
    with pytest.raises(ValueError, match="not JSON-serializable"):
        serialize_report({"value": value})


def test_a_circular_report_is_rejected_clearly():
    looped = {"a": []}
    looped["a"].append(looped)

    with pytest.raises(ValueError, match="circular reference"):
        serialize_report(looped)


@pytest.mark.parametrize("report", [None, [], "report", 5])
def test_serialize_needs_a_dict(report):
    with pytest.raises(ValueError, match="report must be a dict"):
        serialize_report(report)


# --- Writing -------------------------------------------------------------------------------------

def leftovers(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.iterdir() if p.name.endswith(".tmp"))


def test_write_report(tmp_path):
    report = built()
    target = tmp_path / "run.json"

    written = write_report(report, target)

    assert written == target
    assert target.read_bytes() == serialize_report(report).encode("ascii")
    assert json.loads(target.read_text(encoding="utf-8")) == report
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.json"]


def test_write_report_accepts_a_string_path(tmp_path):
    assert write_report({"a": 1}, str(tmp_path / "run.json")) == tmp_path / "run.json"


def test_an_existing_file_is_not_overwritten(tmp_path):
    target = tmp_path / "run.json"
    target.write_text("original", encoding="utf-8")

    with pytest.raises(FileExistsError, match="overwrite=True"):
        write_report({"a": 1}, target)

    assert target.read_text(encoding="utf-8") == "original"
    assert leftovers(tmp_path) == []


def test_overwrite_replaces_an_existing_file(tmp_path):
    target = tmp_path / "run.json"
    target.write_text("original", encoding="utf-8")

    write_report({"a": 1}, target, overwrite=True)

    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert leftovers(tmp_path) == []


def test_a_missing_directory_is_not_created(tmp_path):
    target = tmp_path / "reports" / "run.json"

    with pytest.raises(FileNotFoundError, match="directory does not exist"):
        write_report({"a": 1}, target)

    assert not (tmp_path / "reports").exists()


def test_a_directory_path_is_rejected(tmp_path):
    with pytest.raises(IsADirectoryError):
        write_report({"a": 1}, tmp_path)


@pytest.mark.parametrize("overwrite", [1, "yes", None])
def test_overwrite_must_be_a_boolean(tmp_path, overwrite):
    with pytest.raises(ValueError, match="overwrite"):
        write_report({"a": 1}, tmp_path / "run.json", overwrite=overwrite)


def test_an_invalid_report_touches_nothing(tmp_path):
    with pytest.raises(ValueError, match="NaN"):
        write_report({"a": math.nan}, tmp_path / "run.json")

    assert list(tmp_path.iterdir()) == []


def test_a_failed_replace_leaves_no_temporary_file(tmp_path, monkeypatch):
    target = tmp_path / "run.json"
    target.write_text("original", encoding="utf-8")

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(rp.os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        write_report({"a": 1}, target, overwrite=True)

    assert target.read_text(encoding="utf-8") == "original"
    assert leftovers(tmp_path) == []


def test_a_failed_write_leaves_no_files(tmp_path, monkeypatch):
    def fail(descriptor):
        raise OSError("fsync failed")

    monkeypatch.setattr(rp.os, "fsync", fail)
    with pytest.raises(OSError, match="fsync failed"):
        write_report({"a": 1}, tmp_path / "run.json")

    assert list(tmp_path.iterdir()) == []


def test_a_file_created_concurrently_is_not_overwritten(tmp_path, monkeypatch):
    """Simulated race (not real concurrency): the file appears just before the hard link."""
    target = tmp_path / "run.json"
    real_link = os.link

    def racing_link(source, destination):
        Path(destination).write_text("created by someone else", encoding="utf-8")
        return real_link(source, destination)

    monkeypatch.setattr(rp.os, "link", racing_link)
    with pytest.raises(FileExistsError, match="already exists"):
        write_report({"a": 1}, target)

    assert target.read_text(encoding="utf-8") == "created by someone else"
    assert leftovers(tmp_path) == []


# --- Verification happens before publishing (IMP-1) --------------------------------------

def test_the_temporary_file_is_verified_not_the_destination(tmp_path, monkeypatch):
    read = []
    real = rp._read_back
    monkeypatch.setattr(rp, "_read_back", lambda path: read.append(Path(path)) or real(path))

    write_report({"a": 1}, tmp_path / "run.json")

    assert len(read) == 1
    assert read[0].parent == tmp_path and read[0].name.startswith(".run.json.") and read[0].suffix == ".tmp"


@pytest.mark.parametrize("bad_bytes", [b"{not json", b'{"a": 2}\n', b""])
def test_a_failed_verification_with_overwrite_keeps_the_existing_report(tmp_path, monkeypatch, bad_bytes):
    target = tmp_path / "run.json"
    original = b'{"previous": "report"}\n'
    target.write_bytes(original)
    monkeypatch.setattr(rp, "_read_back", lambda path: bad_bytes)

    with pytest.raises(OSError, match="could not be verified before publishing; the destination was not changed"):
        write_report({"a": 1}, target, overwrite=True)

    assert target.read_bytes() == original
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.json"]


def test_a_failed_verification_without_overwrite_leaves_no_destination(tmp_path, monkeypatch):
    monkeypatch.setattr(rp, "_read_back", lambda path: b"{not json")

    with pytest.raises(OSError, match="could not be verified before publishing"):
        write_report({"a": 1}, tmp_path / "run.json")

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("overwrite", [True, False])
def test_an_unreadable_temporary_file_leaves_the_destination_unchanged(tmp_path, monkeypatch, overwrite):
    target = tmp_path / "run.json"
    if overwrite:
        target.write_bytes(b"original")

    def unreadable(path):
        raise OSError("read failed")

    monkeypatch.setattr(rp, "_read_back", unreadable)
    with pytest.raises(OSError, match="could not be verified before publishing"):
        write_report({"a": 1}, target, overwrite=overwrite)

    assert (target.read_bytes() == b"original") if overwrite else not target.exists()
    assert leftovers(tmp_path) == []


def record_unlinks(monkeypatch):
    unlinked = []
    real_unlink = Path.unlink

    def spy(self, missing_ok=False):
        unlinked.append(Path(self))
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", spy)
    return unlinked


@pytest.mark.parametrize("overwrite", [True, False])
def test_a_successful_write_never_unlinks_the_destination(tmp_path, monkeypatch, overwrite):
    target = tmp_path / "run.json"
    if overwrite:
        target.write_bytes(b"original")
    unlinked = record_unlinks(monkeypatch)

    write_report({"a": 1}, target, overwrite=overwrite)

    assert target not in unlinked
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}


def test_a_failure_after_replace_does_not_delete_the_destination(tmp_path, monkeypatch):
    """Simulated: os.replace succeeds, then reports an error."""
    target = tmp_path / "run.json"
    target.write_bytes(b"original")
    real_replace = os.replace
    unlinked = record_unlinks(monkeypatch)

    def replace_then_fail(source, destination):
        real_replace(source, destination)
        raise OSError(errno.EIO, "I/O error after replace")

    monkeypatch.setattr(rp.os, "replace", replace_then_fail)
    with pytest.raises(OSError, match="I/O error after replace"):
        write_report({"a": 1}, target, overwrite=True)

    assert target not in unlinked
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert leftovers(tmp_path) == []


def test_a_failure_after_linking_does_not_delete_the_destination(tmp_path, monkeypatch):
    """Simulated: the hard link succeeds, then an unrelated error is reported."""
    target = tmp_path / "run.json"
    real_link = os.link
    unlinked = record_unlinks(monkeypatch)

    def link_then_fail(source, destination):
        real_link(source, destination)
        raise OSError(errno.EIO, "I/O error after link")

    monkeypatch.setattr(rp.os, "link", link_then_fail)
    with pytest.raises(OSError, match="I/O error after link"):
        write_report({"a": 1}, target)

    assert target not in unlinked
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert leftovers(tmp_path) == []


def test_another_writers_file_after_publishing_is_left_alone(tmp_path, monkeypatch):
    """Simulated race: another writer replaces the report right after it is published."""
    target = tmp_path / "run.json"
    real_replace = os.replace

    def replace_then_other_writer(source, destination):
        real_replace(source, destination)
        Path(destination).write_text("another writer", encoding="utf-8")

    monkeypatch.setattr(rp.os, "replace", replace_then_other_writer)
    write_report({"a": 1}, target, overwrite=True)

    assert target.read_text(encoding="utf-8") == "another writer"


# --- Hard-link fallback (MIN-1) --------------------------------------------------------------------

UNSUPPORTED_LINK_ERRORS = [
    PermissionError(errno.EPERM, "Operation not permitted"),
    OSError(errno.ENOTSUP, "Operation not supported"),
    OSError(getattr(errno, "EOPNOTSUPP", errno.ENOTSUP), "Operation not supported on socket"),
    OSError(errno.ENOSYS, "Function not implemented"),
    OSError(errno.EMLINK, "Too many links"),
    AttributeError("module 'os' has no attribute 'link'"),
    NotImplementedError("link"),
]
UNRELATED_LINK_ERRORS = [
    OSError(errno.ENOSPC, "No space left on device"),
    OSError(errno.EIO, "Input/output error"),
    PermissionError(errno.EACCES, "Permission denied"),
    OSError("an error without an errno"),
]


def failing_link(error):
    def link(source, destination):
        raise error
    return link


@pytest.mark.parametrize("error", UNSUPPORTED_LINK_ERRORS, ids=lambda e: f"{type(e).__name__}-{getattr(e, 'errno', None)}")
def test_unsupported_hard_links_use_exclusive_creation(tmp_path, monkeypatch, error):
    monkeypatch.setattr(rp.os, "link", failing_link(error))

    target = write_report({"a": 1}, tmp_path / "run.json")

    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["run.json"]


@pytest.mark.parametrize("error", UNRELATED_LINK_ERRORS, ids=lambda e: f"{type(e).__name__}-{e.errno}")
def test_unrelated_link_errors_are_raised_without_fallback(tmp_path, monkeypatch, error):
    monkeypatch.setattr(rp.os, "link", failing_link(error))
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda *a, **k: opened.append(a) or real_open(*a, **k))

    with pytest.raises(type(error)) as caught:
        write_report({"a": 1}, tmp_path / "run.json")

    assert caught.value is error
    assert opened == []  # the exclusive-create fallback was not attempted
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("error", UNSUPPORTED_LINK_ERRORS[:2], ids=["EPERM", "ENOTSUP"])
def test_without_hard_links_a_concurrent_file_is_still_not_overwritten(tmp_path, monkeypatch, error):
    """Simulated race: the file appears, then the link reports itself unsupported."""
    target = tmp_path / "run.json"

    def unsupported_after_race(source, destination):
        Path(destination).write_text("created by someone else", encoding="utf-8")
        raise error

    monkeypatch.setattr(rp.os, "link", unsupported_after_race)
    with pytest.raises(FileExistsError, match="already exists"):
        write_report({"a": 1}, target)

    assert target.read_text(encoding="utf-8") == "created by someone else"
    assert leftovers(tmp_path) == []


def fail_on_fsync_call(monkeypatch, number, before_failing=None):
    calls = []
    real_fsync = os.fsync

    def fsync(descriptor):
        calls.append(descriptor)
        if len(calls) == number:
            if before_failing:
                before_failing()
            raise OSError(errno.EIO, "fsync failed")
        return real_fsync(descriptor)

    monkeypatch.setattr(rp.os, "fsync", fsync)


def test_a_failed_fallback_write_removes_only_its_own_file(tmp_path, monkeypatch):
    target = tmp_path / "run.json"
    monkeypatch.setattr(rp.os, "link", failing_link(PermissionError(errno.EPERM, "unsupported")))
    fail_on_fsync_call(monkeypatch, 2)  # 1: temporary file, 2: the fallback's own write

    with pytest.raises(OSError, match="fsync failed"):
        write_report({"a": 1}, target)

    assert list(tmp_path.iterdir()) == []


def test_a_failed_fallback_write_keeps_a_file_another_writer_put_there(tmp_path, monkeypatch):
    """Simulated race: another writer replaces the half-written fallback file, then the write fails."""
    target = tmp_path / "run.json"
    monkeypatch.setattr(rp.os, "link", failing_link(PermissionError(errno.EPERM, "unsupported")))
    other = tmp_path / "other.json"
    real_replace = os.replace

    def other_writer():
        other.write_text("another writer", encoding="utf-8")
        real_replace(other, target)

    fail_on_fsync_call(monkeypatch, 2, before_failing=other_writer)
    with pytest.raises(OSError, match="fsync failed"):
        write_report({"a": 1}, target)

    assert target.read_text(encoding="utf-8") == "another writer"
    assert leftovers(tmp_path) == []


# --- Symlinks (MIN-3) --------------------------------------------------------------------------------

def test_a_symlink_to_an_existing_file_is_refused_without_overwrite(tmp_path):
    real = tmp_path / "real.json"
    real.write_bytes(b"keep")
    link = tmp_path / "link.json"
    link.symlink_to(real)

    with pytest.raises(FileExistsError, match="already exists"):
        write_report({"a": 1}, link)

    assert link.is_symlink() and real.read_bytes() == b"keep"
    assert leftovers(tmp_path) == []


def test_a_dangling_symlink_is_refused_without_overwrite(tmp_path):
    link = tmp_path / "link.json"
    link.symlink_to(tmp_path / "nowhere.json")

    with pytest.raises(FileExistsError, match="already exists"):
        write_report({"a": 1}, link)

    assert link.is_symlink() and not (tmp_path / "nowhere.json").exists()
    assert leftovers(tmp_path) == []


def test_a_dangling_symlink_created_concurrently_is_refused(tmp_path, monkeypatch):
    """Simulated race: a dangling symlink appears after the early existence check."""
    link = tmp_path / "link.json"
    real_link = os.link

    def racing_link(source, destination):
        Path(destination).symlink_to(tmp_path / "nowhere.json")
        return real_link(source, destination)

    monkeypatch.setattr(rp.os, "link", racing_link)
    with pytest.raises(FileExistsError, match="already exists"):
        write_report({"a": 1}, link)

    assert link.is_symlink() and not (tmp_path / "nowhere.json").exists()


def test_overwrite_replaces_a_symlink_and_leaves_its_target_untouched(tmp_path):
    real = tmp_path / "real.json"
    real.write_bytes(b"keep")
    link = tmp_path / "link.json"
    link.symlink_to(real)

    write_report({"a": 1}, link, overwrite=True)

    assert not link.is_symlink()
    assert json.loads(link.read_text(encoding="utf-8")) == {"a": 1}
    assert real.read_bytes() == b"keep"


# --- Permissions ---------------------------------------------------------------------------------

def test_reports_are_owner_only(tmp_path):
    created = write_report({"a": 1}, tmp_path / "new.json")
    existing = tmp_path / "old.json"
    existing.write_bytes(b"x")
    existing.chmod(0o644)
    write_report({"a": 1}, existing, overwrite=True)

    assert created.stat().st_mode & 0o777 == 0o600
    assert existing.stat().st_mode & 0o777 == 0o600


def test_error_messages_do_not_contain_report_content(tmp_path):
    target = tmp_path / "run.json"
    target.write_text("x", encoding="utf-8")

    with pytest.raises(FileExistsError) as caught:
        write_report({"secret": QUESTION_MARKER}, target)

    assert QUESTION_MARKER not in str(caught.value)


# --- Isolation from the application ----------------------------------------------------------------

ALLOWED_IMPORTS = {
    "errno", "json", "math", "os", "re", "tempfile", "collections.abc", "dataclasses", "datetime",
    "fractions", "pathlib", "app.eval.dataset", "app.eval.metrics",
}


def report_source_tree():
    return ast.parse(Path(rp.__file__).read_text(encoding="utf-8"))


def test_report_module_imports_only_the_standard_library_and_app_eval():
    imported = set()
    for node in ast.walk(report_source_tree()):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)

    assert imported <= ALLOWED_IMPORTS, imported - ALLOWED_IMPORTS


def test_report_module_does_not_read_the_clock_or_run_commands():
    forbidden_attributes = {"now", "utcnow", "today", "time", "time_ns", "perf_counter", "monotonic",
                            "system", "popen", "getenv", "environ"}
    used = {node.attr for node in ast.walk(report_source_tree()) if isinstance(node, ast.Attribute)}

    assert not used & forbidden_attributes


def test_importing_the_report_module_loads_no_application_services():
    backend = Path(__file__).resolve().parents[1]
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import app.eval.report; "
        "prefixes = ('app.services', 'app.api', 'app.database', 'app.core', 'app.main', 'qdrant_client', "
        "'google', 'sentence_transformers', 'torch', 'fastapi', 'subprocess', 'socket', 'http'); "
        "print(sorted(m for m in sys.modules if m.startswith(prefixes)))"
    )
    completed = subprocess.run([sys.executable, "-I", "-c", code, str(backend)],
                               capture_output=True, text=True, timeout=60, check=True)

    assert completed.stdout.strip() == "[]"
