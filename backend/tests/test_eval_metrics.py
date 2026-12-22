"""Unit tests for the retrieval evaluation metrics (app/eval/metrics.py).

Small synthetic examples only: no production data, model, Qdrant or network.
Expected values are worked out by hand in the comments.
"""

import math
from pathlib import Path

import pytest

from app.eval.metrics import (
    QueryMetrics,
    RankedChunk,
    RelevantPage,
    evaluate_query,
    mean_score,
    ndcg_at_k,
    precision_at_k,
    reciprocal_rank,
    recall_at_k,
    relevance_map,
    repeated_page_rate,
    text_overlap_duplicate_rate,
    text_overlap_ratio,
)


FLOOD = "flood_guide.pdf"
LANDSLIDE = "landslide_guide.pdf"


def chunk(filename=FLOOD, page=1, text=""):
    return RankedChunk(filename=filename, page=page, text=text)


def rel(filename=FLOOD, page=1, grade=2):
    return RelevantPage(filename=filename, page=page, grade=grade)


def log2(n):
    return math.log2(n)


# --- Perfect retrieval ----------------------------------------------------------

def test_perfect_retrieval_of_a_single_page():
    retrieved = [chunk(page=1)]
    relevant = [rel(page=1)]

    assert recall_at_k(retrieved, relevant, 5) == 1.0
    assert reciprocal_rank(retrieved, relevant) == 1.0
    assert ndcg_at_k(retrieved, relevant, 5) == 1.0
    # Only one of five positions is filled: precision is 1/5 by definition.
    assert precision_at_k(retrieved, relevant, 5) == pytest.approx(0.2)


def test_perfect_retrieval_of_five_relevant_pages():
    retrieved = [chunk(page=p) for p in range(1, 6)]
    relevant = [rel(page=p) for p in range(1, 6)]

    assert recall_at_k(retrieved, relevant, 5) == 1.0
    assert precision_at_k(retrieved, relevant, 5) == 1.0
    assert reciprocal_rank(retrieved, relevant) == 1.0
    assert ndcg_at_k(retrieved, relevant, 5) == pytest.approx(1.0)


# --- No relevant results --------------------------------------------------------

def test_no_relevant_results():
    retrieved = [chunk(page=p) for p in (7, 8, 9)]
    relevant = [rel(page=1)]

    assert recall_at_k(retrieved, relevant, 5) == 0.0
    assert precision_at_k(retrieved, relevant, 5) == 0.0
    assert reciprocal_rank(retrieved, relevant) == 0.0
    assert ndcg_at_k(retrieved, relevant, 5) == 0.0


def test_same_page_number_in_another_file_is_not_relevant():
    retrieved = [chunk(filename=LANDSLIDE, page=1)]
    relevant = [rel(filename=FLOOD, page=1)]

    assert recall_at_k(retrieved, relevant, 5) == 0.0
    assert reciprocal_rank(retrieved, relevant) == 0.0


# --- Partial retrieval ----------------------------------------------------------

def test_partial_retrieval():
    # Relevant pages 1, 2, 3, 4; retrieved order: 9, 2, 8, 4, 7.
    retrieved = [chunk(page=p) for p in (9, 2, 8, 4, 7)]
    relevant = [rel(page=p, grade=1) for p in (1, 2, 3, 4)]

    assert recall_at_k(retrieved, relevant, 5) == pytest.approx(2 / 4)
    assert precision_at_k(retrieved, relevant, 5) == pytest.approx(2 / 5)
    assert reciprocal_rank(retrieved, relevant) == pytest.approx(1 / 2)
    # DCG = 1/log2(3) + 1/log2(5); IDCG = 1/log2(2) + 1/log2(3) + 1/log2(4) + 1/log2(5).
    dcg = 1 / log2(3) + 1 / log2(5)
    idcg = 1 / log2(2) + 1 / log2(3) + 1 / log2(4) + 1 / log2(5)
    assert ndcg_at_k(retrieved, relevant, 5) == pytest.approx(dcg / idcg)


def test_recall_at_10_counts_pages_beyond_position_5():
    # Relevant pages 1 and 2; page 2 is retrieved at position 7.
    retrieved = [chunk(page=1)] + [chunk(page=p) for p in (20, 21, 22, 23, 24)] + [chunk(page=2)]
    relevant = [rel(page=1), rel(page=2)]

    assert recall_at_k(retrieved, relevant, 5) == pytest.approx(0.5)
    assert recall_at_k(retrieved, relevant, 10) == 1.0


def test_reciprocal_rank_beyond_k_is_zero_when_k_is_given():
    retrieved = [chunk(page=p) for p in (9, 9, 9, 9, 9, 9, 1)]
    relevant = [rel(page=1)]

    assert reciprocal_rank(retrieved, relevant) == pytest.approx(1 / 7)
    assert reciprocal_rank(retrieved, relevant, k=5) == 0.0
    assert reciprocal_rank(retrieved, relevant, k=7) == pytest.approx(1 / 7)


# --- Several chunks from the same relevant page ---------------------------------

def test_several_chunks_from_one_relevant_page_count_once_for_recall():
    retrieved = [chunk(page=1, text="a"), chunk(page=1, text="b"), chunk(page=1, text="c")]
    relevant = [rel(page=1), rel(page=2)]

    assert recall_at_k(retrieved, relevant, 5) == pytest.approx(0.5)


def test_several_chunks_from_one_relevant_page_each_count_for_precision():
    # Chunk-level: every chunk from a relevant page is relevant evidence.
    retrieved = [chunk(page=1), chunk(page=1), chunk(page=9)]
    relevant = [rel(page=1)]

    assert precision_at_k(retrieved, relevant, 5) == pytest.approx(2 / 5)


def test_several_chunks_from_one_relevant_page_do_not_inflate_ndcg():
    relevant = [rel(page=1, grade=2), rel(page=2, grade=2)]
    repeated = [chunk(page=1), chunk(page=1), chunk(page=1)]
    once = [chunk(page=1)]

    # Repeats earn nothing: DCG = 2/log2(2) = 2; IDCG = 2 + 2/log2(3).
    expected = 2 / (2 + 2 / log2(3))
    assert ndcg_at_k(repeated, relevant, 5) == pytest.approx(expected)
    assert ndcg_at_k(once, relevant, 5) == pytest.approx(expected)
    assert ndcg_at_k(repeated, relevant, 5) <= 1.0


def test_ndcg_never_exceeds_one_with_many_repeats():
    relevant = [rel(page=1, grade=2)]
    retrieved = [chunk(page=1)] * 10

    assert ndcg_at_k(retrieved, relevant, 5) == 1.0


# --- Multiple relevant pages and documents --------------------------------------

def test_multiple_relevant_pages_across_documents():
    retrieved = [chunk(LANDSLIDE, 3), chunk(FLOOD, 2), chunk(FLOOD, 9)]
    relevant = [rel(FLOOD, 2), rel(LANDSLIDE, 3), rel(LANDSLIDE, 4)]

    assert recall_at_k(retrieved, relevant, 5) == pytest.approx(2 / 3)
    assert precision_at_k(retrieved, relevant, 5) == pytest.approx(2 / 5)
    assert reciprocal_rank(retrieved, relevant) == 1.0


def test_more_relevant_pages_than_k_limits_recall_at_k():
    # 6 relevant pages, all retrieved in the first 6 positions: only 5 fit in the top 5.
    retrieved = [chunk(page=p) for p in range(1, 7)]
    relevant = [rel(page=p) for p in range(1, 7)]

    assert recall_at_k(retrieved, relevant, 5) == pytest.approx(5 / 6)
    assert recall_at_k(retrieved, relevant, 10) == 1.0
    # IDCG is truncated to k, so a perfect top 5 still scores 1.0.
    assert ndcg_at_k(retrieved, relevant, 5) == pytest.approx(1.0)


# --- Graded relevance -----------------------------------------------------------

def test_graded_ndcg_prefers_the_directly_answering_page_first():
    relevant = [rel(page=1, grade=2), rel(page=2, grade=1)]
    best = [chunk(page=1), chunk(page=2)]
    swapped = [chunk(page=2), chunk(page=1)]

    assert ndcg_at_k(best, relevant, 5) == pytest.approx(1.0)
    # DCG = 1/log2(2) + 2/log2(3); IDCG = 2/log2(2) + 1/log2(3).
    expected = (1 + 2 / log2(3)) / (2 + 1 / log2(3))
    assert ndcg_at_k(swapped, relevant, 5) == pytest.approx(expected)
    assert ndcg_at_k(swapped, relevant, 5) < 1.0


def test_graded_ndcg_with_only_the_partial_page_found():
    relevant = [rel(page=1, grade=2), rel(page=2, grade=1)]
    retrieved = [chunk(page=9), chunk(page=2)]

    # DCG = 1/log2(3); IDCG = 2/log2(2) + 1/log2(3).
    expected = (1 / log2(3)) / (2 + 1 / log2(3))
    assert ndcg_at_k(retrieved, relevant, 5) == pytest.approx(expected)


def test_grades_do_not_change_recall_precision_or_reciprocal_rank():
    retrieved = [chunk(page=9), chunk(page=2)]
    strong = [rel(page=2, grade=2)]
    weak = [rel(page=2, grade=1)]

    assert recall_at_k(retrieved, strong, 5) == recall_at_k(retrieved, weak, 5) == 1.0
    assert precision_at_k(retrieved, strong, 5) == precision_at_k(retrieved, weak, 5)
    assert reciprocal_rank(retrieved, strong) == reciprocal_rank(retrieved, weak) == 0.5


def test_ndcg_only_counts_the_first_k_positions():
    relevant = [rel(page=1)]
    retrieved = [chunk(page=p) for p in (9, 9, 9, 9, 9, 1)]

    assert ndcg_at_k(retrieved, relevant, 5) == 0.0
    assert ndcg_at_k(retrieved, relevant, 6) == pytest.approx(1 / log2(7))


# --- Empty and short result lists -----------------------------------------------

def test_empty_retrieved_results():
    relevant = [rel(page=1)]

    assert recall_at_k([], relevant, 5) == 0.0
    assert precision_at_k([], relevant, 5) == 0.0
    assert reciprocal_rank([], relevant) == 0.0
    assert ndcg_at_k([], relevant, 5) == 0.0
    assert repeated_page_rate([]) == 0.0
    assert text_overlap_duplicate_rate([]) == 0.0


def test_fewer_than_five_results_keep_k_as_the_precision_denominator():
    relevant = [rel(page=1), rel(page=2)]
    retrieved = [chunk(page=1), chunk(page=2)]

    assert precision_at_k(retrieved, relevant, 5) == pytest.approx(2 / 5)
    assert precision_at_k(retrieved, relevant, 2) == 1.0


def test_tuples_are_accepted_as_retrieved_results():
    assert recall_at_k((chunk(page=1),), (rel(page=1),), 5) == 1.0


# --- Repeated pages -------------------------------------------------------------

def test_repeated_page_rate():
    # Pages 1, 1, 2, 1, 3: the 2nd and 4th chunks repeat page 1.
    retrieved = [chunk(page=p) for p in (1, 1, 2, 1, 3)]

    assert repeated_page_rate(retrieved) == pytest.approx(2 / 5)


def test_repeated_page_rate_with_no_repeats():
    assert repeated_page_rate([chunk(page=p) for p in (1, 2, 3)]) == 0.0


def test_repeated_page_rate_uses_the_number_of_results_when_fewer_than_k():
    assert repeated_page_rate([chunk(page=1), chunk(page=1)]) == pytest.approx(1 / 2)
    assert repeated_page_rate([chunk(page=1)]) == 0.0


def test_repeated_page_rate_only_looks_at_the_first_k():
    retrieved = [chunk(page=p) for p in (1, 2, 3, 4, 5, 1)]

    assert repeated_page_rate(retrieved, k=5) == 0.0
    assert repeated_page_rate(retrieved, k=6) == pytest.approx(1 / 6)


def test_same_page_number_in_different_files_is_not_a_repeat():
    assert repeated_page_rate([chunk(FLOOD, 1), chunk(LANDSLIDE, 1)]) == 0.0


def test_unknown_pages_are_never_repeats_or_relevant():
    retrieved = [chunk(page=None), chunk(page=None)]

    assert repeated_page_rate(retrieved) == 0.0
    assert reciprocal_rank(retrieved, [rel(page=1)]) == 0.0


# --- Text-overlap duplicates ----------------------------------------------------

def test_text_overlap_ratio_of_identical_texts_is_one():
    assert text_overlap_ratio("Move to higher ground.", "Move to higher ground.") == 1.0


def test_text_overlap_ratio_of_unrelated_texts():
    assert text_overlap_ratio("aaaa", "bbbb") == 0.0


def test_text_overlap_ratio_uses_the_shorter_text():
    # "ground" (6 chars) is fully contained in the longer text.
    assert text_overlap_ratio("Move to higher ground now", "ground") == 1.0


def test_text_overlap_ratio_collapses_whitespace():
    assert text_overlap_ratio("Move  to\nhigher\tground", "Move to higher ground") == 1.0


def test_text_overlap_ratio_of_empty_text_is_zero():
    assert text_overlap_ratio("", "anything") == 0.0
    assert text_overlap_ratio("   \n", "anything") == 0.0


def test_text_overlap_ratio_finds_a_long_overlap_in_long_texts():
    # Mirrors the chunker: the second chunk starts with the last 120 characters of the first.
    first = "".join(f"word{i} " for i in range(120))[:800]
    second = first[-120:] + "".join(f"next{i} " for i in range(120))[:680]

    assert text_overlap_ratio(first, second) == pytest.approx(120 / 800)


def test_text_overlap_duplicate_rate():
    retrieved = [
        chunk(page=1, text="Keep drinking water and a first-aid kit ready."),
        chunk(page=1, text="Keep drinking water and a first-aid kit ready."),  # duplicate of 1
        chunk(page=2, text="Avoid isolated trees during thunderstorms."),
    ]

    assert text_overlap_duplicate_rate(retrieved) == pytest.approx(1 / 3)


def test_text_overlap_duplicates_are_independent_of_pages():
    retrieved = [chunk(FLOOD, 1, "same text here"), chunk(LANDSLIDE, 7, "same text here")]

    assert text_overlap_duplicate_rate(retrieved) == pytest.approx(1 / 2)
    assert repeated_page_rate(retrieved) == 0.0


def test_text_overlap_duplicate_rate_counts_each_chunk_once():
    # Chunk 3 overlaps both earlier chunks but is one duplicate; chunk 2 is also one.
    retrieved = [chunk(text="abcdefgh"), chunk(text="abcdefgh"), chunk(text="abcdefgh")]

    assert text_overlap_duplicate_rate(retrieved) == pytest.approx(2 / 3)


def test_text_overlap_duplicate_rate_only_looks_at_the_first_k():
    retrieved = [chunk(page=p, text=f"unique text {p}" * 3) for p in range(1, 6)]
    retrieved.append(chunk(page=6, text=retrieved[0].text))

    assert text_overlap_duplicate_rate(retrieved, k=5) == 0.0
    assert text_overlap_duplicate_rate(retrieved, k=6) == pytest.approx(1 / 6)


# --- The 50% overlap boundary ---------------------------------------------------

def test_overlap_of_exactly_half_is_a_duplicate():
    # Shorter text "abcdwxyz" (8 chars); longest common substring "abcd" (4 chars) = 0.5.
    first, second = "abcdefghij", "abcdwxyz"
    assert text_overlap_ratio(first, second) == 0.5

    assert text_overlap_duplicate_rate([chunk(text=first), chunk(text=second)]) == pytest.approx(1 / 2)


def test_overlap_just_below_half_is_not_a_duplicate():
    # Shorter text "abcwxyzq" (8 chars); longest common substring "abc" (3 chars) = 0.375.
    first, second = "abcdefghij", "abcwxyzq"
    assert text_overlap_ratio(first, second) == pytest.approx(3 / 8)

    assert text_overlap_duplicate_rate([chunk(text=first), chunk(text=second)]) == 0.0


def test_overlap_one_character_below_half_with_long_texts():
    # Shorter text 200 chars; common run 99 chars (49.5%) is not a duplicate, 100 chars (50%) is.
    shared = "s" * 100
    below = [chunk(text=shared[:99] + "a" * 101), chunk(text=shared[:99] + "b" * 101)]
    at = [chunk(text=shared + "a" * 100), chunk(text=shared + "b" * 100)]

    assert text_overlap_duplicate_rate(below) == 0.0
    assert text_overlap_duplicate_rate(at) == pytest.approx(1 / 2)


def test_custom_overlap_threshold():
    first, second = "abcdefghij", "abcwxyzq"  # overlap 0.375

    assert text_overlap_duplicate_rate([chunk(text=first), chunk(text=second)], threshold=0.375) == 0.5
    assert text_overlap_duplicate_rate([chunk(text=first), chunk(text=second)], threshold=0.4) == 0.0


def test_empty_texts_are_never_text_duplicates():
    assert text_overlap_duplicate_rate([chunk(text=""), chunk(text="")]) == 0.0


# --- Per-question summary and aggregation ---------------------------------------

def test_evaluate_query_combines_every_metric():
    retrieved = [
        chunk(page=9, text="unrelated passage about something else"),
        chunk(page=1, text="Move to higher ground when flooding starts."),
        chunk(page=1, text="Move to higher ground when flooding starts."),
    ]
    relevant = [rel(page=1, grade=2)]

    result = evaluate_query(retrieved, relevant)

    assert result == QueryMetrics(
        recall_at_5=1.0,
        recall_at_10=1.0,
        precision_at_5=pytest.approx(2 / 5),
        reciprocal_rank=0.5,
        ndcg_at_5=pytest.approx(1 / log2(3)),
        repeated_page_rate_at_5=pytest.approx(1 / 3),
        text_overlap_duplicate_rate_at_5=pytest.approx(1 / 3),
    )


def test_evaluate_query_accepts_a_one_shot_iterable_of_relevant_pages():
    relevant = (r for r in [rel(page=1)])

    assert evaluate_query([chunk(page=1)], relevant).recall_at_10 == 1.0


def test_evaluate_query_gives_the_same_result_for_a_generator_and_a_list():
    retrieved = [chunk(page=9, text="other"), chunk(page=1, text="flood"), chunk(page=2, text="kit")]
    relevant = [rel(page=1, grade=2), rel(page=2, grade=1)]

    assert evaluate_query(retrieved, (r for r in relevant)) == evaluate_query(retrieved, relevant)


@pytest.mark.parametrize("relevant", [None, 5, "flood_guide.pdf", b"flood_guide.pdf"])
def test_evaluate_query_rejects_relevant_that_is_not_an_iterable_of_pages(relevant):
    with pytest.raises(ValueError, match="relevant must be an iterable of RelevantPage"):
        evaluate_query([chunk(page=1)], relevant)


def test_mean_score_gives_mrr():
    assert mean_score([1.0, 0.5, 0.0, 0.25]) == pytest.approx(0.4375)


def test_mean_score_of_one_value():
    assert mean_score([0.2]) == pytest.approx(0.2)


def test_metrics_are_deterministic():
    retrieved = [chunk(page=p, text=f"text {p % 3}") for p in (3, 1, 2, 1, 5, 4)]
    relevant = [rel(page=1, grade=2), rel(page=4, grade=1)]

    assert evaluate_query(retrieved, relevant) == evaluate_query(list(retrieved), list(relevant))


def test_inputs_are_not_modified():
    retrieved = [chunk(page=2), chunk(page=1)]
    relevant = [rel(page=1)]
    before = (list(retrieved), list(relevant))

    evaluate_query(retrieved, relevant)

    assert (retrieved, relevant) == before


# --- Invalid input --------------------------------------------------------------

@pytest.mark.parametrize("grade", [0, 3, -1, 1.5, "2", None, True, False])
def test_invalid_grades_are_rejected(grade):
    with pytest.raises(ValueError, match="grade"):
        RelevantPage(filename=FLOOD, page=1, grade=grade)


@pytest.mark.parametrize("page", [0, -1, 1.0, "1", True, None])
def test_invalid_relevant_pages_are_rejected(page):
    with pytest.raises(ValueError, match="page"):
        RelevantPage(filename=FLOOD, page=page, grade=2)


@pytest.mark.parametrize("page", [0, -3, 2.0, "2", True])
def test_invalid_retrieved_pages_are_rejected(page):
    with pytest.raises(ValueError, match="page"):
        RankedChunk(filename=FLOOD, page=page)


@pytest.mark.parametrize("filename", ["", "   ", None, 5])
def test_invalid_filenames_are_rejected(filename):
    with pytest.raises(ValueError, match="filename"):
        RankedChunk(filename=filename, page=1)
    with pytest.raises(ValueError, match="filename"):
        RelevantPage(filename=filename, page=1, grade=1)


@pytest.mark.parametrize("text", [None, 12, b"bytes"])
def test_invalid_chunk_text_is_rejected(text):
    with pytest.raises(ValueError, match="text"):
        RankedChunk(filename=FLOOD, page=1, text=text)


@pytest.mark.parametrize(
    "metric", [recall_at_k, precision_at_k, ndcg_at_k, lambda r, rel_, k: reciprocal_rank(r, rel_)]
)
def test_ranking_metrics_require_at_least_one_relevant_page(metric):
    with pytest.raises(ValueError, match="at least one page"):
        metric([chunk(page=1)], [], 5)


def test_repeated_relevant_pages_are_rejected():
    with pytest.raises(ValueError, match="same page twice"):
        relevance_map([rel(page=1, grade=2), rel(page=1, grade=1)])


@pytest.mark.parametrize("relevant", ["flood_guide.pdf", [("flood_guide.pdf", 1, 2)], [None], 5])
def test_malformed_relevant_pages_are_rejected(relevant):
    with pytest.raises(ValueError, match="relevant"):
        recall_at_k([chunk(page=1)], relevant, 5)


@pytest.mark.parametrize(
    "retrieved", ["text", b"text", {chunk(page=1)}, [("flood_guide.pdf", 1)], [None], [rel(page=1)], 5, None]
)
def test_malformed_retrieved_results_are_rejected(retrieved):
    with pytest.raises(ValueError, match="retrieved"):
        recall_at_k(retrieved, [rel(page=1)], 5)
    with pytest.raises(ValueError, match="retrieved"):
        repeated_page_rate(retrieved)


@pytest.mark.parametrize("k", [0, -1, 2.5, "5", True, None])
def test_invalid_k_is_rejected(k):
    retrieved, relevant = [chunk(page=1)], [rel(page=1)]
    for call in (
        lambda: recall_at_k(retrieved, relevant, k),
        lambda: precision_at_k(retrieved, relevant, k),
        lambda: ndcg_at_k(retrieved, relevant, k),
        lambda: repeated_page_rate(retrieved, k),
        lambda: text_overlap_duplicate_rate(retrieved, k),
    ):
        with pytest.raises(ValueError, match="k must be"):
            call()


@pytest.mark.parametrize("k", [0, -1, 2.5, True])
def test_invalid_k_is_rejected_by_reciprocal_rank(k):
    with pytest.raises(ValueError, match="k must be"):
        reciprocal_rank([chunk(page=1)], [rel(page=1)], k=k)


@pytest.mark.parametrize("threshold", [0, -0.1, 1.01, "0.5", None, True, float("nan")])
def test_invalid_overlap_threshold_is_rejected(threshold):
    with pytest.raises(ValueError, match="threshold"):
        text_overlap_duplicate_rate([chunk(text="a")], threshold=threshold)


@pytest.mark.parametrize("texts", [(None, "a"), ("a", 3), (b"a", "a")])
def test_text_overlap_ratio_rejects_non_strings(texts):
    with pytest.raises(ValueError, match="strings"):
        text_overlap_ratio(*texts)


@pytest.mark.parametrize(
    "values", [[], [1.5], [-0.1], [float("nan")], [float("inf")], [True], ["0.5"], [None], "0.5", None]
)
def test_mean_score_rejects_empty_or_invalid_scores(values):
    with pytest.raises(ValueError):
        mean_score(values)


# --- Independence from the application -------------------------------------------

def test_metrics_module_does_not_import_application_services():
    import app.eval.metrics as metrics

    source = Path(metrics.__file__).read_text(encoding="utf-8")
    for forbidden in ("qdrant", "gemini", "fastapi", "sentence_transformers", "app.services", "app.api"):
        assert f"import {forbidden}" not in source and f"from {forbidden}" not in source
