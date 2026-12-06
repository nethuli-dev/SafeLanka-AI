import time

import pytest

from app.services.citation_service import CitationCheck, validate_citations


ALLOWED = [1, 2, 3]


# --- Valid citations ----------------------------------------------------------

def test_single_valid_citation():
    result = validate_citations("Move to higher ground [1].", ALLOWED)

    assert result == CitationCheck(status="valid", cited_source_ids=(1,), invalid_citations=())


def test_adjacent_citations():
    result = validate_citations("Boil water before drinking [2][3].", ALLOWED)

    assert result.status == "valid"
    assert result.cited_source_ids == (2, 3)


def test_citations_across_sentences_keep_first_appearance_order():
    result = validate_citations("First [3]. Then [1]. Finally [2].", ALLOWED)

    assert result.cited_source_ids == (3, 1, 2)


def test_duplicate_citations_are_removed_in_order():
    result = validate_citations("A [2]. B [1][2]. C [2][1].", ALLOWED)

    assert result.status == "valid"
    assert result.cited_source_ids == (2, 1)


@pytest.mark.parametrize(
    "answer",
    [
        "ගංවතුරකදී උස් ස්ථානයකට යන්න [1]. ජලය උතුරා බොන්න [2][3].",
        "வெள்ளத்தின் போது உயரமான இடத்திற்குச் செல்லுங்கள் [1]. நீரைக் கொதிக்க வைக்கவும் [2][3].",
        "ගංවතුර[1]வெள்ளம்[2]。[3]",
    ],
)
def test_citations_in_sinhala_and_tamil_text(answer):
    result = validate_citations(answer, ALLOWED)

    assert result.status == "valid"
    assert result.cited_source_ids == (1, 2, 3)


def test_citations_on_numbered_list_items():
    answer = "1. Move to higher ground [1].\n2. Switch off electricity [3].\n3. Stay informed."

    result = validate_citations(answer, ALLOWED)

    assert result.status == "valid"
    assert result.cited_source_ids == (1, 3)


# --- Gaps and unknown IDs -----------------------------------------------------

def test_gapped_allowed_ids():
    result = validate_citations("A [1]. B [3]. C [2].", {1, 3})

    assert result.status == "partially_valid"
    assert result.cited_source_ids == (1, 3)
    assert result.invalid_citations == ("[2]",)


def test_unknown_id_is_invalid():
    result = validate_citations("Move to higher ground [7].", ALLOWED)

    assert result == CitationCheck(status="invalid", cited_source_ids=(), invalid_citations=("[7]",))


@pytest.mark.parametrize(
    "citation",
    ["[0]", "[4]", "[999999]", "[1000000]", "[18446744073709551616]", "[" + "9" * 5000 + "]"],
)
def test_zero_and_large_ids_are_invalid(citation):
    result = validate_citations(f"Text {citation}.", ALLOWED)

    assert result.status == "invalid"
    assert result.invalid_citations == (citation,)


def test_very_large_id_matching_allowed_after_truncation_is_still_invalid():
    # Must never be treated as ID 1 or overflow; it is simply not a valid ID.
    result = validate_citations("Text [" + "1" * 100 + "].", [1, 11, 111])

    assert result.status == "invalid"
    assert result.cited_source_ids == ()


def test_huge_input_is_handled_quickly():
    answer = ("[" + "9" * 50_000 + "] " + "[1, " * 5_000 + "x] ") * 3
    start = time.perf_counter()

    result = validate_citations(answer, ALLOWED)

    assert time.perf_counter() - start < 2
    assert result.status == "invalid"


# --- Malformed citations ------------------------------------------------------

@pytest.mark.parametrize(
    "citation",
    [
        "[1-3]",
        "[1–3]",
        "[1, 2]",
        "[1,2]",
        "[1; 2]",
        "[1 and 2]",
        "[Source 1]",
        "[source 2]",
        "[Sources 1, 2]",
        "[ref 1]",
        "[ 1 ]",
        "[1 ]",
        "[01]",
        "[௧]",   # Tamil digit one
        "[෧]",   # Sinhala lith digit one
    ],
)
def test_malformed_citations_are_invalid(citation):
    result = validate_citations(f"Move to higher ground {citation}.", ALLOWED)

    assert result.status == "invalid"
    assert result.cited_source_ids == ()
    assert result.invalid_citations == (citation,)


def test_invalid_citations_preserve_exact_text_and_are_deduplicated():
    answer = "A [Source 1]. B [1-3]. C [Source 1]. D [ 2 ]. E [9]."

    result = validate_citations(answer, ALLOWED)

    assert result.invalid_citations == ("[Source 1]", "[1-3]", "[ 2 ]", "[9]")


# --- Text that is not a citation ----------------------------------------------

@pytest.mark.parametrize(
    "answer",
    [
        "See [read more](https://example.com) for details.",
        "Guide: [Flood guide 2024](https://example.com/flood.pdf).",
        "Footnote link [1](https://example.com/1) and image ![map 2](map.png).",
        "1. Move to higher ground.\n2. Switch off electricity.\n3. Stay informed.",
        "Steps: 1) leave, 2) call family.",
        "Ordinary [note] and [see page 4 of the guide] and [2024 floods].",
        "Empty brackets [] and a lone [ bracket.",
        "Footnote [^1] style.",
        "No citations at all.",
    ],
)
def test_non_citations_are_ignored(answer):
    result = validate_citations(answer, ALLOWED)

    assert result == CitationCheck(status="missing", cited_source_ids=(), invalid_citations=())


def test_markdown_link_next_to_valid_citation():
    result = validate_citations("Move [1]. Details [here](https://example.com).", ALLOWED)

    assert result.status == "valid"
    assert result.cited_source_ids == (1,)


def test_nested_brackets_use_inner_citation():
    result = validate_citations("Move to higher ground [[1]].", ALLOWED)

    assert result.cited_source_ids == (1,)


def test_citation_split_across_lines_is_not_a_citation():
    assert validate_citations("Text [\n1].", ALLOWED).status == "missing"


# --- Statuses and edge cases --------------------------------------------------

def test_mixture_of_valid_and_invalid():
    result = validate_citations("A [1]. B [5]. C [1-2]. D [3].", ALLOWED)

    assert result.status == "partially_valid"
    assert result.cited_source_ids == (1, 3)
    assert result.invalid_citations == ("[5]", "[1-2]")


def test_only_invalid_citations():
    result = validate_citations("A [0]. B [Source 2]. C [4].", ALLOWED)

    assert result.status == "invalid"
    assert result.cited_source_ids == ()
    assert result.invalid_citations == ("[0]", "[Source 2]", "[4]")


@pytest.mark.parametrize("answer", ["", "   ", None])
def test_empty_answer(answer):
    assert validate_citations(answer, ALLOWED) == CitationCheck(status="missing")


def test_empty_allowed_set():
    result = validate_citations("A [1]. B [2].", [])

    assert result.status == "invalid"
    assert result.invalid_citations == ("[1]", "[2]")


def test_empty_allowed_set_and_no_citations():
    assert validate_citations("No citations.", set()).status == "missing"


def test_allowed_ids_accept_any_iterable():
    answer = "A [1]. B [3]."
    expected = validate_citations(answer, [1, 3])

    assert validate_citations(answer, (1, 3)) == expected
    assert validate_citations(answer, {1, 3}) == expected
    assert validate_citations(answer, iter([1, 3])) == expected


def test_original_answer_is_not_modified():
    answer = "Move [1]. Bad [Source 2]. Link [x](https://e.com). ගංවතුර [9]."
    snapshot = str(answer)
    allowed = [1, 2]

    validate_citations(answer, allowed)

    assert answer == snapshot
    assert allowed == [1, 2]


def test_result_is_immutable():
    result = validate_citations("A [1].", ALLOWED)

    with pytest.raises(AttributeError):
        result.status = "invalid"
    assert isinstance(result.cited_source_ids, tuple)
    assert isinstance(result.invalid_citations, tuple)
