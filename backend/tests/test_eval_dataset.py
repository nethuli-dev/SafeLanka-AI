"""Unit tests for the evaluation dataset loader and validator (app/eval/dataset.py).

Synthetic records and temporary files only: no production data, PDFs, model,
Qdrant or network. The Sinhala and Tamil phrases are the ones already used in
tests/test_embeddings.py; they test script handling, not translation quality.
"""

import json
from pathlib import Path

import pytest

from app.eval import dataset as ds
from app.eval.dataset import (
    DatasetValidationError,
    EvalQuestion,
    EvidenceRef,
    ValidationIssue,
    check_evidence_quotes,
    load_questions,
    normalize_for_quote_match,
    validate_dataset,
    validate_question,
)
from app.eval.metrics import RelevantPage


SINHALA_QUESTION = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
TAMIL_QUESTION = "வெள்ளத்தின் போது என்ன செய்ய வேண்டும்?"


def evidence(**overrides):
    record = {"filename": "flood_guide.pdf", "page": 3, "grade": 2, "evidence": "Move to higher ground."}
    record.update(overrides)
    return record


def english(**overrides):
    record = {
        "id": "en-flood-001",
        "question": "What should I do when floodwater rises?",
        "language": "en",
        "category": "flood",
        "question_type": "english_preparedness",
        "answerable": True,
        "relevant": [evidence()],
        "translation_review": "not_applicable",
        "notes": "",
    }
    record.update(overrides)
    return record


def sinhala(**overrides):
    record = english(
        id="si-flood-001", question=SINHALA_QUESTION, language="si",
        question_type="sinhala", translation_review="reviewed",
    )
    record.update(overrides)
    return record


def tamil(**overrides):
    record = english(
        id="ta-flood-001", question=TAMIL_QUESTION, language="ta",
        question_type="tamil", translation_review="reviewed",
    )
    record.update(overrides)
    return record


def unanswerable(**overrides):
    record = english(
        id="en-oos-001", question="What is the capital of Peru?", category="out_of_scope",
        question_type="unanswerable", answerable=False, relevant=[],
    )
    record.update(overrides)
    return record


def without(record, field):
    return {key: value for key, value in record.items() if key != field}


def issues_of(record):
    with pytest.raises(DatasetValidationError) as caught:
        validate_question(record, line=1)
    return caught.value.issues


def fields_of(record):
    return [issue.field for issue in issues_of(record)]


def write_jsonl(tmp_path, lines, name="questions.jsonl"):
    path = tmp_path / name
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def dumps(record):
    return json.dumps(record, ensure_ascii=False)


# --- Valid records ------------------------------------------------------------------

def test_valid_english_record():
    question = validate_question(english(), line=7)

    assert question == EvalQuestion(
        id="en-flood-001",
        question="What should I do when floodwater rises?",
        language="en",
        category="flood",
        question_type="english_preparedness",
        answerable=True,
        relevant=(EvidenceRef("flood_guide.pdf", 3, 2, "Move to higher ground."),),
        translation_review="not_applicable",
        notes="",
        line=7,
    )
    assert question.is_unreviewed_translation is False


def test_valid_sinhala_and_tamil_records():
    si = validate_question(sinhala())
    ta = validate_question(tamil())

    assert (si.language, si.question, si.translation_review) == ("si", SINHALA_QUESTION, "reviewed")
    assert (ta.language, ta.question, ta.translation_review) == ("ta", TAMIL_QUESTION, "reviewed")


def test_valid_unanswerable_record():
    question = validate_question(unanswerable())

    assert question.answerable is False
    assert question.relevant == ()
    assert question.relevant_pages() == ()


def test_exact_name_and_vague_questions_allow_any_language():
    assert validate_question(english(question_type="exact_name")).question_type == "exact_name"
    assert validate_question(sinhala(question_type="vague")).question_type == "vague"


def test_several_evidence_pages_and_grades():
    record = english(relevant=[evidence(page=3, grade=2), evidence(page=4, grade=1),
                               evidence(filename="landslide_guide.pdf", page=3, grade=1)])

    question = validate_question(record)

    assert question.relevant_pages() == (
        RelevantPage("flood_guide.pdf", 3, 2),
        RelevantPage("flood_guide.pdf", 4, 1),
        RelevantPage("landslide_guide.pdf", 3, 1),
    )


def test_filenames_are_kept_exactly_including_spaces_and_case():
    question = validate_question(english(relevant=[evidence(filename="Weather Guide 2024.PDF")]))

    assert question.relevant[0].filename == "Weather Guide 2024.PDF"


def test_records_are_not_modified():
    record = english(notes="  keep my spacing  ")
    before = json.loads(json.dumps(record))

    question = validate_question(record)

    assert record == before
    assert question.notes == "  keep my spacing  "


def test_every_category_and_question_type_constant_is_accepted():
    for category in ds.CATEGORIES:
        assert validate_question(english(category=category)).category == category
    for question_type, record in (
        ("english_preparedness", english()), ("exact_name", english(question_type="exact_name")),
        ("vague", english(question_type="vague")), ("sinhala", sinhala()), ("tamil", tamil()),
        ("unanswerable", unanswerable()),
    ):
        assert validate_question(record).question_type == question_type


def test_boundary_values_are_accepted():
    question = validate_question(english(
        id="a" * ds.MAX_ID_LENGTH,
        relevant=[evidence(page=1, evidence="q" * ds.MAX_EVIDENCE_LENGTH)],
    ))

    assert len(question.id) == 64
    assert question.relevant[0].page == 1
    assert len(question.relevant[0].evidence) == 500


def test_page_limit_matches_the_upload_limit():
    from app.services.pdf_service import MAX_PDF_PAGES

    assert ds.MAX_PAGE == MAX_PDF_PAGES
    assert validate_question(english(relevant=[evidence(page=MAX_PDF_PAGES)])).relevant[0].page == MAX_PDF_PAGES


def test_question_limit_matches_the_ask_api_limit():
    from app.api.ask import AskRequest

    assert ds.MAX_QUESTION_LENGTH == AskRequest.model_fields["question"].metadata[0].max_length
    assert validate_question(english(question="x" * ds.MAX_QUESTION_LENGTH))


def test_evidence_grades_match_the_metric_convention():
    from app.eval.metrics import VALID_GRADES

    assert set(VALID_GRADES) == {1, 2}


# --- Required fields and types ------------------------------------------------------

@pytest.mark.parametrize("field", ds.FIELDS)
def test_every_field_is_required(field):
    issues = issues_of(without(english(), field))

    assert [(issue.field, issue.message) for issue in issues] == [(field, "is required.")]


def test_unknown_fields_are_rejected():
    assert fields_of(english(source_url="https://example.invalid")) == ["source_url"]


@pytest.mark.parametrize("field", ds.EVIDENCE_FIELDS)
def test_every_evidence_field_is_required(field):
    record = english(relevant=[without(evidence(), field)])

    assert fields_of(record) == [f"relevant[0].{field}"]


def test_unknown_evidence_fields_are_rejected():
    assert fields_of(english(relevant=[evidence(chunk_id="page-3-chunk-0")])) == ["relevant[0].chunk_id"]


@pytest.mark.parametrize("record", [[], "text", 5, None, ["id"]])
def test_a_record_must_be_an_object(record):
    issues = issues_of(record)

    assert [(issue.field, issue.message) for issue in issues] == [(None, "must be a JSON object.")]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", ""), ("id", 7), ("id", None), ("id", " en-1"), ("id", "en 1"), ("id", "-en"), ("id", "x" * 65),
        ("question", ""), ("question", "   \n"), ("question", 3), ("question", None),
        ("question", "x" * (ds.MAX_QUESTION_LENGTH + 1)),
        ("language", "EN"), ("language", "fr"), ("language", ""), ("language", None),
        ("category", "Flood"), ("category", "earthquake"), ("category", 1),
        ("question_type", "english"), ("question_type", None),
        ("answerable", 1), ("answerable", 0), ("answerable", "true"), ("answerable", None),
        ("relevant", {}), ("relevant", "flood_guide.pdf"), ("relevant", None),
        ("translation_review", "approved"), ("translation_review", None),
        ("notes", None), ("notes", 0), ("notes", []),
    ],
)
def test_invalid_field_values_are_rejected(field, value):
    assert field in fields_of(english(**{field: value}))


def test_answerable_rejects_integers_explicitly():
    issues = issues_of(english(answerable=1))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("answerable", "must be true or false (not a number or string).")
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("filename", ""), ("filename", "   "), ("filename", None), ("filename", 3),
        ("filename", " flood_guide.pdf"), ("filename", "flood_guide.pdf "), ("filename", "docs/flood_guide.pdf"),
        ("filename", "C:\\docs\\flood_guide.pdf"), ("filename", "flood_guide.txt"), ("filename", ".pdf"),
        ("evidence", ""), ("evidence", "  "), ("evidence", None), ("evidence", 5),
        ("evidence", "x" * (ds.MAX_EVIDENCE_LENGTH + 1)),
    ],
)
def test_invalid_evidence_values_are_rejected(field, value):
    assert fields_of(english(relevant=[evidence(**{field: value})])) == [f"relevant[0].{field}"]


@pytest.mark.parametrize("item", ["flood_guide.pdf", 3, None, ["flood_guide.pdf", 3, 2, "quote"]])
def test_an_evidence_record_must_be_an_object(item):
    assert fields_of(english(relevant=[item])) == ["relevant[0]"]


# --- Page numbers and grades --------------------------------------------------------

@pytest.mark.parametrize("page", [0, -1, ds.MAX_PAGE + 1, 1.0, 2.5, "3", True, False, None])
def test_invalid_page_numbers_are_rejected(page):
    issues = issues_of(english(relevant=[evidence(page=page)]))

    assert [issue.field for issue in issues] == ["relevant[0].page"]
    assert "not a boolean" in issues[0].message


@pytest.mark.parametrize("grade", [0, 3, -1, 1.0, 2.0, "2", True, False, None])
def test_invalid_grades_are_rejected(grade):
    issues = issues_of(english(relevant=[evidence(grade=grade)]))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("relevant[0].grade", "must be 2 (answers directly) or 1 (partially relevant).")
    ]


def test_the_same_page_twice_in_one_question_is_rejected():
    record = english(relevant=[evidence(page=3, grade=2), evidence(page=3, grade=1, evidence="Other quote.")])

    issues = issues_of(record)

    assert [issue.field for issue in issues] == ["relevant[1]"]
    assert "already in relevant[0]" in issues[0].message


def test_the_same_page_number_in_different_files_is_allowed():
    record = english(relevant=[evidence(filename="a.pdf", page=1), evidence(filename="b.pdf", page=1)])

    assert len(validate_question(record).relevant) == 2


# --- Answerable and unanswerable consistency ----------------------------------------

def test_answerable_question_needs_evidence():
    issues = issues_of(english(relevant=[]))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("relevant", "must list at least one evidence page for an answerable question.")
    ]


def test_unanswerable_question_must_not_claim_evidence():
    issues = issues_of(unanswerable(relevant=[evidence()]))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("relevant", "must be empty for an unanswerable question.")
    ]


def test_unanswerable_type_requires_answerable_false():
    issues = issues_of(english(question_type="unanswerable"))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("question_type", "must not be 'unanswerable' for an answerable question.")
    ]


def test_answerable_false_requires_the_unanswerable_type():
    issues = issues_of(unanswerable(question_type="vague"))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("question_type", "must be 'unanswerable' when answerable is false.")
    ]


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (english(question_type="sinhala", language="en"), "'sinhala' requires language 'si'."),
        (sinhala(question_type="tamil"), "'tamil' requires language 'ta'."),
        (tamil(question_type="english_preparedness"), "'english_preparedness' requires language 'en'."),
    ],
)
def test_language_specific_question_types_require_their_language(record, expected):
    messages = [(issue.field, issue.message) for issue in issues_of(record)]

    assert ("question_type", expected) in messages


def test_unanswerable_sinhala_question_is_valid():
    record = sinhala(id="si-oos-001", question_type="unanswerable", answerable=False, relevant=[],
                     category="out_of_scope")

    assert validate_question(record).answerable is False


# --- Translation review -------------------------------------------------------------

@pytest.mark.parametrize("review", ["reviewed", "needs_native_review"])
def test_english_requires_not_applicable(review):
    issues = issues_of(english(translation_review=review))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("translation_review", "must be 'not_applicable' for English questions.")
    ]


@pytest.mark.parametrize("make", [sinhala, tamil])
def test_sinhala_and_tamil_require_an_explicit_review_status(make):
    issues = issues_of(make(translation_review="not_applicable"))

    assert [(issue.field, issue.message) for issue in issues] == [
        ("translation_review", "must be 'reviewed' or 'needs_native_review' for Sinhala and Tamil questions.")
    ]


@pytest.mark.parametrize("make", [sinhala, tamil])
def test_unreviewed_translations_are_valid_records(make):
    question = validate_question(make(translation_review="needs_native_review"))

    assert question.is_unreviewed_translation is True


@pytest.mark.parametrize(
    ("record", "script"),
    [
        (sinhala(question="What should I do during a flood?"), "Sinhala"),
        (tamil(question="What should I do during a flood?"), "Tamil"),
        (sinhala(question=TAMIL_QUESTION), "Sinhala"),
        (tamil(question=SINHALA_QUESTION), "Tamil"),
    ],
)
def test_sinhala_and_tamil_questions_must_use_their_script(record, script):
    issues = issues_of(record)

    assert [(issue.field, issue.message) for issue in issues] == [
        ("question", f"must contain {script} script for language {record['language']!r}.")
    ]


# --- Whole datasets, duplicates and exclusion ---------------------------------------

def test_validate_dataset_accepts_a_mixed_dataset():
    records = [english(), sinhala(), tamil(), unanswerable()]

    result = validate_dataset(records)

    assert [q.id for q in result.questions] == ["en-flood-001", "si-flood-001", "ta-flood-001", "en-oos-001"]
    assert [q.line for q in result.questions] == [1, 2, 3, 4]
    assert result.excluded == ()
    assert result.summary == ds.DatasetSummary(
        total=4, accepted=4, excluded_unreviewed=0, accepted_unreviewed=0,
        answerable=3, unanswerable=1, by_language={"en": 2, "si": 1, "ta": 1},
    )


def test_duplicate_ids_are_rejected_with_both_lines():
    with pytest.raises(DatasetValidationError) as caught:
        validate_dataset([english(), tamil(), english(question="A different question?")])

    assert caught.value.issues == (
        ValidationIssue(3, "en-flood-001", "id", "is a duplicate (first used on line 1)."),
    )


def test_duplicate_ids_are_found_even_when_a_record_is_invalid():
    with pytest.raises(DatasetValidationError) as caught:
        validate_dataset([english(), english(language="fr")])

    assert {issue.field for issue in caught.value.issues} == {"language", "id"}


def test_unreviewed_translations_are_excluded_by_default():
    records = [english(), sinhala(translation_review="needs_native_review"), tamil()]

    result = validate_dataset(records)

    assert [q.id for q in result.questions] == ["en-flood-001", "ta-flood-001"]
    assert [q.id for q in result.excluded] == ["si-flood-001"]
    assert result.include_unreviewed is False
    assert result.summary.total == 3
    assert result.summary.accepted == 2
    assert result.summary.excluded_unreviewed == 1
    assert result.summary.accepted_unreviewed == 0
    assert result.summary.by_language == {"en": 1, "ta": 1}


def test_unreviewed_translations_can_be_included_and_stay_marked():
    records = [english(), sinhala(translation_review="needs_native_review"),
               tamil(translation_review="needs_native_review")]

    result = validate_dataset(records, include_unreviewed=True)

    assert [q.id for q in result.questions] == ["en-flood-001", "si-flood-001", "ta-flood-001"]
    assert [q.is_unreviewed_translation for q in result.questions] == [False, True, True]
    assert result.excluded == ()
    assert result.include_unreviewed is True
    assert result.summary.accepted_unreviewed == 2
    assert result.summary.excluded_unreviewed == 0


def test_a_dataset_of_only_unreviewed_questions_is_valid_but_empty_by_default():
    result = validate_dataset([sinhala(translation_review="needs_native_review")])

    assert result.questions == ()
    assert result.summary.accepted == 0
    assert result.summary.excluded_unreviewed == 1


def test_every_problem_in_a_dataset_is_reported_with_its_record_number():
    with pytest.raises(DatasetValidationError) as caught:
        validate_dataset([english(), english(id="en-2", answerable=1), english(id="en-3", language="fr")])

    assert [(issue.line, issue.question_id, issue.field) for issue in caught.value.issues] == [
        (2, "en-2", "answerable"),
        (3, "en-3", "language"),
    ]


def test_an_empty_dataset_is_rejected():
    with pytest.raises(DatasetValidationError, match="contains no questions"):
        validate_dataset([])


@pytest.mark.parametrize("records", ["text", b"bytes", {"id": "x"}, None, 5])
def test_validate_dataset_needs_an_iterable_of_records(records):
    with pytest.raises(ValueError, match="iterable of question records"):
        validate_dataset(records)


@pytest.mark.parametrize("flag", [1, "yes", None])
def test_include_unreviewed_must_be_a_boolean(flag):
    with pytest.raises(ValueError, match="include_unreviewed"):
        validate_dataset([english()], include_unreviewed=flag)


def test_validate_dataset_accepts_a_generator():
    assert len(validate_dataset(r for r in [english(), tamil()]).questions) == 2


# --- JSONL files --------------------------------------------------------------------

def test_load_a_valid_jsonl_file(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english()), dumps(sinhala()), dumps(unanswerable())])

    result = load_questions(path)

    assert [q.id for q in result.questions] == ["en-flood-001", "si-flood-001", "en-oos-001"]
    assert result.questions[1].question == SINHALA_QUESTION
    assert [q.line for q in result.questions] == [1, 2, 3]


def test_load_accepts_a_string_path_and_a_file_without_final_newline(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_text(dumps(english()), encoding="utf-8")

    assert len(load_questions(str(path)).questions) == 1


def test_load_reports_line_numbers(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english()), dumps(english(id="en-2", relevant=[evidence(page=0)]))])

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.question_id, issue.field) for issue in caught.value.issues] == [
        (2, "en-2", "relevant[0].page")
    ]


def test_load_excludes_unreviewed_by_default_and_includes_on_request(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english()), dumps(tamil(translation_review="needs_native_review"))])

    assert [q.id for q in load_questions(path).questions] == ["en-flood-001"]
    included = load_questions(path, include_unreviewed=True)
    assert [q.id for q in included.questions] == ["en-flood-001", "ta-flood-001"]
    assert included.questions[1].is_unreviewed_translation is True


@pytest.mark.parametrize(
    ("bad_line", "expected"),
    [
        ('{"id": "en-1",', "Invalid JSON"),
        ("not json", "Invalid JSON"),
        ('{"id": "a", "id": "b"}', "duplicate key 'id'"),
        ('{"page": NaN}', "NaN is not valid JSON"),
        ('{"page": Infinity}', "Infinity is not valid JSON"),
    ],
)
def test_malformed_jsonl_lines_are_reported(tmp_path, bad_line, expected):
    path = write_jsonl(tmp_path, [dumps(english()), bad_line])

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [issue.line for issue in caught.value.issues] == [2]
    assert expected in caught.value.issues[0].message


@pytest.mark.parametrize("line", ["[]", '"text"', "5", "null"])
def test_jsonl_lines_must_hold_objects(tmp_path, line):
    path = write_jsonl(tmp_path, [line])

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.message) for issue in caught.value.issues] == [(1, "must be a JSON object.")]


def test_blank_lines_are_rejected(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english()), "", dumps(tamil())])

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.message) for issue in caught.value.issues] == [(2, "Blank lines are not allowed.")]


@pytest.mark.parametrize("content", ["", "\n", "  \n\n", "\r\n", "\t \r\n\n", "\u2028"])
def test_empty_and_whitespace_only_files_are_reported_as_empty(tmp_path, content):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(content.encode("utf-8"))

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert caught.value.issues == (ValidationIssue(None, None, None, "The dataset file is empty."),)


def test_blank_lines_in_a_non_empty_file_are_still_rejected(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(("\n" + dumps(english()) + "\n   \n" + dumps(tamil()) + "\n\n").encode("utf-8"))

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.message) for issue in caught.value.issues] == [
        (1, "Blank lines are not allowed."),
        (3, "Blank lines are not allowed."),
        (5, "Blank lines are not allowed."),
    ]


def test_a_completely_empty_file_has_a_clear_message(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(b"")

    with pytest.raises(DatasetValidationError, match="The dataset file is empty."):
        load_questions(path)


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\u0085"])
def test_unicode_line_separators_inside_json_strings_are_accepted(tmp_path, separator):
    text = f"Copied from a PDF{separator}with a separator."
    first = dumps(english(notes=text))
    assert separator in first  # written raw, as json.dumps(ensure_ascii=False) does
    path = tmp_path / "questions.jsonl"
    path.write_bytes(f"{first}\n{dumps(sinhala())}\n{dumps(tamil())}\n".encode("utf-8"))

    result = load_questions(path)

    assert [(q.id, q.line) for q in result.questions] == [
        ("en-flood-001", 1), ("si-flood-001", 2), ("ta-flood-001", 3)
    ]
    assert result.questions[0].notes == text


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\u0085"])
def test_line_numbers_after_a_unicode_separator_stay_physical(tmp_path, separator):
    first = dumps(english(question=f"Where should I go?{separator}Before the flood?"))
    third = dumps(tamil(answerable=1))
    path = tmp_path / "questions.jsonl"
    path.write_bytes(f"{first}\n{dumps(sinhala())}\n{third}\n".encode("utf-8"))

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.question_id, issue.field) for issue in caught.value.issues] == [
        (3, "ta-flood-001", "answerable")
    ]


def test_windows_line_endings_are_accepted(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(f"{dumps(english(notes='a note'))}\r\n{dumps(tamil())}\r\n".encode("utf-8"))

    result = load_questions(path)

    assert [(q.id, q.line) for q in result.questions] == [("en-flood-001", 1), ("ta-flood-001", 2)]
    assert result.questions[0].notes == "a note"


def test_windows_line_endings_without_a_final_newline(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(f"{dumps(english())}\r\n{dumps(tamil())}".encode("utf-8"))

    assert [q.line for q in load_questions(path).questions] == [1, 2]


def test_blank_lines_are_rejected_in_windows_files(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(f"{dumps(english())}\r\n\r\n{dumps(tamil())}\r\n".encode("utf-8"))

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.message) for issue in caught.value.issues] == [(2, "Blank lines are not allowed.")]


def test_physical_lines_split_on_newline_only():
    # A trailing "\r" is also harmless to json.loads, so the CRLF handling is
    # pinned here directly rather than through load_questions.
    assert ds._physical_lines("a\r\nb\u2028c\r\n\r\nd\x85e\n") == ["a", "b\u2028c", "", "d\x85e"]
    assert ds._physical_lines("a\nb") == ["a", "b"]
    assert ds._physical_lines("a\r\r\n") == ["a\r"]  # only one "\r" is removed


def test_load_validates_include_unreviewed(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english())])

    with pytest.raises(ValueError, match="include_unreviewed"):
        load_questions(path, include_unreviewed="yes")


def test_a_byte_order_mark_is_rejected(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + dumps(english()).encode("utf-8") + b"\n")

    with pytest.raises(DatasetValidationError, match="byte-order mark"):
        load_questions(path)


def test_invalid_utf8_is_rejected(tmp_path):
    path = tmp_path / "questions.jsonl"
    path.write_bytes(b'{"id": "\xff"}\n')

    with pytest.raises(DatasetValidationError, match="not valid UTF-8"):
        load_questions(path)


def test_a_missing_file_raises_os_error(tmp_path):
    with pytest.raises(OSError):
        load_questions(tmp_path / "missing.jsonl")


def test_duplicate_ids_across_file_lines(tmp_path):
    path = write_jsonl(tmp_path, [dumps(english()), dumps(sinhala()), dumps(english())])

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [str(issue) for issue in caught.value.issues] == [
        "line 3, id 'en-flood-001', field 'id': is a duplicate (first used on line 1)."
    ]


# --- Error messages -----------------------------------------------------------------

def test_issue_text_names_line_id_and_field():
    issue = ValidationIssue(4, "en-flood-001", "relevant[0].page", "must be an integer from 1 to 300 (not a boolean).")

    assert str(issue) == "line 4, id 'en-flood-001', field 'relevant[0].page': must be an integer from 1 to 300 (not a boolean)."


def test_issue_text_without_location():
    assert str(ValidationIssue(None, None, None, "The dataset file is empty.")) == "The dataset file is empty."


def test_error_message_lists_every_problem():
    with pytest.raises(DatasetValidationError) as caught:
        validate_question(english(answerable=1, language="fr"), line=2)

    message = str(caught.value)
    assert message.startswith("Invalid evaluation dataset (2 problems):\n")
    assert "- line 2, id 'en-flood-001', field 'language': must be one of en, si, ta." in message
    assert "- line 2, id 'en-flood-001', field 'answerable': must be true or false (not a number or string)." in message


def test_error_message_is_shortened_after_twenty_problems():
    error = DatasetValidationError(ValidationIssue(n, None, None, "bad") for n in range(1, 26))

    assert len(error.issues) == 25
    assert "- line 20: bad" in str(error)
    assert "- line 21: bad" not in str(error)
    assert str(error).endswith("- ... and 5 more")


def test_dataset_validation_error_is_a_value_error():
    assert issubclass(DatasetValidationError, ValueError)


def test_invalid_id_does_not_appear_as_the_question_id():
    issues = issues_of(english(id=7))

    assert issues[0].question_id is None
    assert issues[0].field == "id"


# --- Evidence quotes ----------------------------------------------------------------

PAGE_TEXT = "Flood safety\nMove to higher\nground   immediately. Never walk through moving water."


def test_quote_found_across_line_breaks_and_spacing():
    question = validate_question(english(relevant=[evidence(evidence="Move to higher ground immediately.")]))

    assert check_evidence_quotes([question], {("flood_guide.pdf", 3): PAGE_TEXT}) == []


def test_quote_matching_is_case_sensitive_and_exact():
    question = validate_question(english(relevant=[evidence(evidence="move to higher ground")]), line=1)

    issues = check_evidence_quotes([question], {("flood_guide.pdf", 3): PAGE_TEXT})

    assert [str(issue) for issue in issues] == [
        "line 1, id 'en-flood-001', field 'relevant[0].evidence': "
        "the quote was not found on 'flood_guide.pdf' page 3."
    ]


def test_quote_on_another_page_is_not_found():
    question = validate_question(english(relevant=[evidence(page=4)]))

    issues = check_evidence_quotes(
        [question], {("flood_guide.pdf", 3): PAGE_TEXT, ("flood_guide.pdf", 4): "Landslide warning signs."}
    )

    assert [issue.field for issue in issues] == ["relevant[0].evidence"]


def test_missing_page_text_is_reported():
    question = validate_question(english())

    issues = check_evidence_quotes([question], {})

    assert [issue.message for issue in issues] == ["no extracted text was supplied for 'flood_guide.pdf' page 3."]


def test_quote_matching_applies_nfkc_like_the_upload_cleaner():
    # The upload pipeline NFKC-normalizes page text: the "ﬁ" ligature becomes "fi".
    question = validate_question(english(relevant=[evidence(evidence="Keep a first-aid kit.")]))

    assert check_evidence_quotes([question], {("flood_guide.pdf", 3): "Keep a \ufb01rst-aid kit."}) == []


def test_quote_matching_works_for_sinhala_text():
    question = validate_question(sinhala(relevant=[evidence(evidence=SINHALA_QUESTION)]))

    assert check_evidence_quotes([question], {("flood_guide.pdf", 3): f"Intro\n{SINHALA_QUESTION}\nEnd"}) == []


def test_unanswerable_questions_have_no_quotes_to_check():
    assert check_evidence_quotes([validate_question(unanswerable())], {}) == []


def test_normalize_for_quote_match():
    assert normalize_for_quote_match("  Move\n to\t\thigher  ground \n") == "Move to higher ground"


@pytest.mark.parametrize("bad", [None, 3, b"text"])
def test_normalize_rejects_non_strings(bad):
    with pytest.raises(ValueError, match="text must be a string"):
        normalize_for_quote_match(bad)


def test_check_evidence_quotes_rejects_bad_arguments():
    with pytest.raises(ValueError, match="page_texts"):
        check_evidence_quotes([], [("flood_guide.pdf", 3)])
    with pytest.raises(ValueError, match="EvalQuestion"):
        check_evidence_quotes([english()], {})


@pytest.mark.parametrize("questions", [None, 5, "en-flood-001", b"x", {"id": "en-flood-001"}])
def test_check_evidence_quotes_rejects_questions_that_are_not_an_iterable(questions):
    with pytest.raises(ValueError, match="questions must be an iterable of EvalQuestion items."):
        check_evidence_quotes(questions, {})


def test_check_evidence_quotes_rejects_a_dataset_object_and_explains_what_to_pass():
    dataset = validate_dataset([english(), sinhala(translation_review="needs_native_review")])

    with pytest.raises(ValueError) as caught:
        check_evidence_quotes(dataset, {})

    assert "not an EvaluationDataset" in str(caught.value)
    assert "dataset.questions" in str(caught.value) and "dataset.excluded" in str(caught.value)


def test_check_evidence_quotes_on_accepted_and_excluded_questions():
    dataset = validate_dataset([
        english(),
        sinhala(translation_review="needs_native_review", relevant=[evidence(page=4, evidence="Not there.")]),
    ])
    pages = {("flood_guide.pdf", 3): "Move to higher ground.", ("flood_guide.pdf", 4): "Other text."}

    assert check_evidence_quotes(dataset.questions, pages) == []
    issues = check_evidence_quotes(dataset.questions + dataset.excluded, pages)
    assert [(issue.question_id, issue.field) for issue in issues] == [("si-flood-001", "relevant[0].evidence")]


def test_check_evidence_quotes_accepts_a_generator_and_a_tuple():
    question = validate_question(english())
    pages = {("flood_guide.pdf", 3): "Move to higher ground."}

    assert check_evidence_quotes((q for q in [question]), pages) == []
    assert check_evidence_quotes((question,), pages) == []


@pytest.mark.parametrize(("text", "type_name"), [(None, "NoneType"), (b"Move to higher ground.", "bytes"), (3, "int")])
def test_page_text_that_is_not_a_string_names_the_file_and_page(text, type_name):
    question = validate_question(english())

    with pytest.raises(ValueError) as caught:
        check_evidence_quotes([question], {("flood_guide.pdf", 3): text})

    assert str(caught.value) == f"page_texts value for 'flood_guide.pdf' page 3 must be a string, not {type_name}."


def test_page_text_values_are_checked_even_for_pages_no_quote_uses():
    with pytest.raises(ValueError, match="'other.pdf' page 9 must be a string"):
        check_evidence_quotes([validate_question(english())],
                              {("flood_guide.pdf", 3): "Move to higher ground.", ("other.pdf", 9): None})


@pytest.mark.parametrize("key", ["flood_guide.pdf", ("flood_guide.pdf",), ("flood_guide.pdf", "3"),
                                 ("flood_guide.pdf", True), (3, "flood_guide.pdf"), ("a.pdf", 3, "x")])
def test_page_text_keys_must_be_filename_page_pairs(key):
    with pytest.raises(ValueError, match="page_texts keys must be"):
        check_evidence_quotes([], {key: "text"})


def test_hyphenation_across_a_line_break_does_not_match():
    # Documented limitation: quotes must be copied from the extracted text, not a PDF viewer.
    question = validate_question(english(relevant=[evidence(evidence="non-perishable food")]))
    page = {("flood_guide.pdf", 3): "drinking water, non-\nperishable food, and a first-aid kit"}

    issues = check_evidence_quotes([question], page)

    assert [issue.message for issue in issues] == ["the quote was not found on 'flood_guide.pdf' page 3."]
    # Copied from the extracted text, the same quote matches.
    copied = validate_question(english(relevant=[evidence(evidence="non-\nperishable food")]))
    assert check_evidence_quotes([copied], page) == []


def test_sinhala_zero_width_joiner_is_not_normalized():
    # "ශ්‍රී" (with U+200D ZWJ) and "ශ්රී" (without) render alike but differ in code points.
    with_zwj, without_zwj = "ශ්\u200dරී ලංකාව", "ශ්රී ලංකාව"
    assert normalize_for_quote_match(with_zwj) != normalize_for_quote_match(without_zwj)

    quote_without = validate_question(sinhala(relevant=[evidence(evidence=without_zwj)]))
    quote_with = validate_question(sinhala(relevant=[evidence(evidence=with_zwj)]))
    page_with = {("flood_guide.pdf", 3): f"ශ්‍රී ලංකාවේ ගංවතුර. {with_zwj}."}
    page_without = {("flood_guide.pdf", 3): f"{without_zwj}."}

    assert [i.message for i in check_evidence_quotes([quote_without], page_with)] == [
        "the quote was not found on 'flood_guide.pdf' page 3."
    ]
    assert [i.message for i in check_evidence_quotes([quote_with], page_without)] == [
        "the quote was not found on 'flood_guide.pdf' page 3."
    ]
    assert check_evidence_quotes([quote_with], page_with) == []
    assert check_evidence_quotes([quote_without], page_without) == []


def test_quote_matching_does_not_normalize_soft_hyphens_or_apostrophes():
    soft = validate_question(english(relevant=[evidence(evidence="perishable")]))
    curly = validate_question(english(relevant=[evidence(evidence="don't")]))

    assert len(check_evidence_quotes([soft], {("flood_guide.pdf", 3): "peri\u00adshable"})) == 1
    assert len(check_evidence_quotes([curly], {("flood_guide.pdf", 3): "don\u2019t"})) == 1


# --- Forbidden characters in text fields ---------------------------------------------

def _set_text(record, field, value):
    if field in ("filename", "evidence"):
        record["relevant"][0][field] = value
        return "relevant[0]." + field
    record[field] = value
    return field


TEXT_FIELDS = ["question", "notes", "evidence", "filename"]


@pytest.mark.parametrize("field", TEXT_FIELDS)
@pytest.mark.parametrize(("char", "kind"), [
    ("\ud800", "a surrogate code point"),   # lone high surrogate
    ("\udfff", "a surrogate code point"),   # lone low surrogate
    ("\x00", "a control character"),        # NUL
    ("\x07", "a control character"),        # BEL
    ("\x0b", "a control character"),        # vertical tab
    ("\x0c", "a control character"),        # form feed
    ("\r", "a control character"),          # carriage return
    ("\x1b", "a control character"),        # escape
    ("\x1f", "a control character"),        # unit separator
])
def test_forbidden_characters_are_rejected_in_text_fields(field, char, kind):
    record = english()
    value = "abc.pdf" if field == "filename" else "Move to higher ground."
    value = value[:2] + char + value[2:]
    path = _set_text(record, field, value)

    with pytest.raises(DatasetValidationError) as caught:
        validate_question(record)

    assert [(issue.field, issue.message) for issue in caught.value.issues] == [
        (path, f"must not contain {kind} (U+{ord(char):04X} at position 2).")
    ]
    assert char not in str(caught.value)  # the character is described, never echoed


def test_forbidden_characters_arrive_through_json_escapes(tmp_path):
    path = tmp_path / "questions.jsonl"
    line = dumps(english(notes="PLACEHOLDER")).replace("PLACEHOLDER", "\\ud800")
    assert "\\ud800" in line
    path.write_bytes((line + "\n").encode("utf-8"))

    with pytest.raises(DatasetValidationError) as caught:
        load_questions(path)

    assert [(issue.line, issue.field, issue.message) for issue in caught.value.issues] == [
        (1, "notes", "must not contain a surrogate code point (U+D800 at position 0).")
    ]


@pytest.mark.parametrize("field", ["question", "notes", "evidence"])
@pytest.mark.parametrize("char", ["\t", "\n"])
def test_tab_and_newline_are_allowed_in_ordinary_text(field, char):
    record = english()
    _set_text(record, field, f"Move to{char}higher ground.")

    question = validate_question(record)

    values = {"question": question.question, "notes": question.notes, "evidence": question.relevant[0].evidence}
    assert values[field] == f"Move to{char}higher ground."  # kept exactly, not sanitized


@pytest.mark.parametrize("char", ["\t", "\n"])
def test_tab_and_newline_are_rejected_in_filenames(char):
    record = english()
    record["relevant"][0]["filename"] = f"flood{char}guide.pdf"

    with pytest.raises(DatasetValidationError) as caught:
        validate_question(record)

    assert [(issue.field, issue.message) for issue in caught.value.issues] == [
        ("relevant[0].filename", f"must not contain a control character (U+{ord(char):04X} at position 5).")
    ]


def test_each_field_reports_its_own_forbidden_character():
    record = english(question="a\x00b", notes="\udc00")
    record["relevant"][0]["evidence"] = "x\x01"
    record["relevant"][0]["filename"] = "a\tb.pdf"

    assert [(issue.field, issue.message) for issue in issues_of(record)] == [
        ("question", "must not contain a control character (U+0000 at position 1)."),
        ("relevant[0].filename", "must not contain a control character (U+0009 at position 1)."),
        ("relevant[0].evidence", "must not contain a control character (U+0001 at position 1)."),
        ("notes", "must not contain a surrogate code point (U+DC00 at position 0)."),
    ]


@pytest.mark.parametrize("text", [
    SINHALA_QUESTION,
    "ශ්\u200dරී ලංකාව",                   # Sinhala conjunct with zero-width joiner
    TAMIL_QUESTION,
    "க்ஷ",                                  # Tamil conjunct
    "e\u0301 — “quoted” · 🌊 \u00a0 \u2028 \u0085 \u007f \u200b",  # combining mark, punctuation, emoji, C1, DEL, ZWSP
])
def test_valid_unicode_is_still_accepted_unchanged(text):
    record = english(notes=text)
    record["relevant"][0]["evidence"] = text
    record["relevant"][0]["filename"] = "ගංවතුර_வெள்ளம்_guide.pdf"

    question = validate_question(record)

    assert question.notes == text and question.relevant[0].evidence == text
    assert question.relevant[0].filename == "ගංවතුර_வெள்ளம்_guide.pdf"


def test_sinhala_and_tamil_questions_with_newlines_are_accepted():
    assert validate_question(sinhala(question=f"{SINHALA_QUESTION}\n")).question.endswith("\n")
    assert validate_question(tamil(question=f"{TAMIL_QUESTION}\t")).question.endswith("\t")


def test_validation_does_not_modify_the_input_record():
    record = english(notes="a\x00b")
    before = json.loads(json.dumps(record))

    with pytest.raises(DatasetValidationError):
        validate_question(record)

    assert record == before


# --- Independence from the application ----------------------------------------------

def test_dataset_module_does_not_import_application_services():
    source = Path(ds.__file__).read_text(encoding="utf-8")

    for forbidden in ("qdrant", "gemini", "fastapi", "sentence_transformers", "pymupdf",
                      "app.services", "app.api", "app.database"):
        assert f"import {forbidden}" not in source and f"from {forbidden}" not in source
