"""Load and validate retrieval-evaluation questions (Phase 5A.3b.1).

Standard library only, plus the metric types from ``app.eval.metrics``. No
Qdrant, Gemini, FastAPI, embedding model, network or PDF access. Nothing in the
application imports this module.

File format: UTF-8 JSON Lines, one JSON object per line, for example::

    {"id": "en-flood-001", "question": "...", "language": "en",
     "category": "flood", "question_type": "english_preparedness",
     "answerable": true,
     "relevant": [{"filename": "guide.pdf", "page": 3, "grade": 2,
                   "evidence": "short exact quote from that page"}],
     "translation_review": "not_applicable", "notes": ""}

Every field is required and no other field is allowed. Records are never
modified, trimmed or coerced: anything that does not match the rules below is
reported as an error, and a dataset with any error is rejected as a whole.

Rules
-----
- ``id``: unique across the file; letters, digits, ".", "_" or "-", starting
  with a letter or digit, at most 64 characters.
- ``question``: a string with non-whitespace content, at most 1000 characters
  (the /api/ask limit).
- ``language``: "en", "si" (Sinhala) or "ta" (Tamil). A Sinhala question must
  contain Sinhala script (U+0D80-U+0DFF) and a Tamil question Tamil script
  (U+0B80-U+0BFF). This only checks the script, never translation quality.
- ``category``: the disaster topic, one of ``CATEGORIES``.
- ``question_type``: one of ``QUESTION_TYPES``. "unanswerable" is used exactly
  when ``answerable`` is false; "english_preparedness", "sinhala" and "tamil"
  require the matching language; "exact_name" and "vague" allow any language.
- ``answerable``: true or false (JSON booleans only, never 0 or 1).
- ``relevant``: a list of evidence records. Answerable questions need at least
  one; unanswerable questions must have none. One page may appear only once.
  Each record has:
    - ``filename``: the exact stored PDF basename (no directories, no
      surrounding whitespace, ending in ".pdf"); labels are matched exactly.
    - ``page``: 1-based page number, an integer from 1 to 300 (the upload limit).
    - ``grade``: 2 = the page answers the question directly, 1 = the page is
      partially relevant (the convention used by ``app.eval.metrics``).
    - ``evidence``: a short exact quote from that page, at most 500 characters.
- ``translation_review``: "not_applicable" for English; "reviewed" or
  "needs_native_review" for Sinhala and Tamil.
- ``notes``: a string (may be empty).

Unreviewed translations (``needs_native_review``) are valid records, but they
are excluded from the evaluation-ready dataset by default. With
``include_unreviewed=True`` they are kept and remain marked as unreviewed
(``EvalQuestion.is_unreviewed_translation`` and the summary counts).

Evidence quotes can be checked against page text that the caller has already
extracted with ``check_evidence_quotes``; this module never reads PDFs itself.
"""

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from app.eval.metrics import VALID_GRADES, RelevantPage


LANGUAGES = ("en", "si", "ta")

# Disaster topics. Extend this tuple when the corpus needs another topic.
CATEGORIES = (
    "flood",
    "landslide",
    "cyclone",
    "thunderstorm_lightning",
    "tsunami",
    "drought",
    "extreme_heat",
    "general_preparedness",
    "out_of_scope",
)

QUESTION_TYPES = (
    "english_preparedness",
    "exact_name",
    "sinhala",
    "tamil",
    "vague",
    "unanswerable",
)

# Question types that require one language.
TYPE_LANGUAGE = {"english_preparedness": "en", "sinhala": "si", "tamil": "ta"}

NOT_APPLICABLE = "not_applicable"
REVIEWED = "reviewed"
NEEDS_NATIVE_REVIEW = "needs_native_review"
TRANSLATION_REVIEW_STATUSES = (NOT_APPLICABLE, REVIEWED, NEEDS_NATIVE_REVIEW)

FIELDS = (
    "id",
    "question",
    "language",
    "category",
    "question_type",
    "answerable",
    "relevant",
    "translation_review",
    "notes",
)
EVIDENCE_FIELDS = ("filename", "page", "grade", "evidence")

MAX_ID_LENGTH = 64
MAX_QUESTION_LENGTH = 1000   # AskRequest.question max_length in app/api/ask.py
MAX_EVIDENCE_LENGTH = 500
MAX_PAGE = 300               # MAX_PDF_PAGES in app/services/pdf_service.py

_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SCRIPT_RANGES = {"si": ("\u0d80", "\u0dff"), "ta": ("\u0b80", "\u0bff")}
_WHITESPACE = re.compile(r"\s+")
# Text fields: no C0 control characters except tab and newline, and no surrogate
# code points (a JSON escape such as "\ud800" yields one; it cannot be written
# as UTF-8). Filenames allow no C0 control characters at all.
_TEXT_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f]")
_FILENAME_CONTROL = re.compile(r"[\x00-\x1f]")
_SURROGATE = re.compile(r"[\ud800-\udfff]")


# --- Results and errors -------------------------------------------------------

@dataclass(frozen=True)
class ValidationIssue:
    """One problem, located by line (or record number), question ID and field."""

    line: int | None
    question_id: str | None
    field: str | None
    message: str

    def __str__(self) -> str:
        parts = []
        if self.line is not None:
            parts.append(f"line {self.line}")
        if self.question_id is not None:
            parts.append(f"id {self.question_id!r}")
        if self.field is not None:
            parts.append(f"field {self.field!r}")
        location = ", ".join(parts)
        return f"{location}: {self.message}" if location else self.message


class DatasetValidationError(ValueError):
    """The dataset is invalid. ``issues`` lists every problem found, in order."""

    MAX_LISTED = 20

    def __init__(self, issues: Iterable[ValidationIssue]):
        self.issues = tuple(issues)
        listed = [str(issue) for issue in self.issues[: self.MAX_LISTED]]
        hidden = len(self.issues) - len(listed)
        if hidden > 0:
            listed.append(f"... and {hidden} more")
        count = len(self.issues)
        super().__init__(
            f"Invalid evaluation dataset ({count} problem{'s' if count != 1 else ''}):\n"
            + "\n".join(f"- {line}" for line in listed)
        )


@dataclass(frozen=True)
class EvidenceRef:
    filename: str
    page: int
    grade: int  # 2 = answers directly, 1 = partially relevant
    evidence: str


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    question: str
    language: str
    category: str
    question_type: str
    answerable: bool
    relevant: tuple[EvidenceRef, ...]
    translation_review: str
    notes: str
    line: int | None = None  # line in the JSONL file (or record number)

    @property
    def is_unreviewed_translation(self) -> bool:
        return self.translation_review == NEEDS_NATIVE_REVIEW

    def relevant_pages(self) -> tuple[RelevantPage, ...]:
        """The ground truth in the form ``app.eval.metrics`` expects."""
        return tuple(RelevantPage(ref.filename, ref.page, ref.grade) for ref in self.relevant)


@dataclass(frozen=True)
class DatasetSummary:
    total: int                   # every valid record in the file
    accepted: int                # in the evaluation-ready dataset
    excluded_unreviewed: int     # unreviewed translations left out
    accepted_unreviewed: int     # unreviewed translations kept (provisional)
    answerable: int              # among accepted
    unanswerable: int            # among accepted
    by_language: dict[str, int]  # among accepted


@dataclass(frozen=True)
class EvaluationDataset:
    questions: tuple[EvalQuestion, ...]   # evaluation-ready, in file order
    excluded: tuple[EvalQuestion, ...]    # valid but excluded (unreviewed translations)
    include_unreviewed: bool

    @property
    def summary(self) -> DatasetSummary:
        accepted = self.questions
        return DatasetSummary(
            total=len(accepted) + len(self.excluded),
            accepted=len(accepted),
            excluded_unreviewed=len(self.excluded),
            accepted_unreviewed=sum(1 for q in accepted if q.is_unreviewed_translation),
            answerable=sum(1 for q in accepted if q.answerable),
            unanswerable=sum(1 for q in accepted if not q.answerable),
            by_language=dict(sorted(Counter(q.language for q in accepted).items())),
        )


# --- Single-record validation -------------------------------------------------

class _IssueCollector:
    """Records issues for one record, all with the same line and question ID."""

    def __init__(self, line: int | None, question_id: str | None, issues: list[ValidationIssue]):
        self.line, self.question_id, self.issues = line, question_id, issues
        self.count = 0

    def __call__(self, field: str | None, message: str) -> None:
        self.issues.append(ValidationIssue(self.line, self.question_id, field, message))
        self.count += 1


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _has_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _character_problem(text: str, control: re.Pattern) -> str | None:
    """Describe the first forbidden character in ``text``, or return None.

    The character is named by code point and position, never echoed.
    """
    for pattern, kind in ((_SURROGATE, "a surrogate code point"), (control, "a control character")):
        found = pattern.search(text)
        if found:
            return f"must not contain {kind} (U+{ord(found.group()):04X} at position {found.start()})."
    return None


def _has_script(text: str, language: str) -> bool:
    low, high = _SCRIPT_RANGES[language]
    return any(low <= char <= high for char in text)


def _validate_evidence(item, index: int, issue: _IssueCollector) -> EvidenceRef | None:
    path = f"relevant[{index}]"
    if not isinstance(item, Mapping):
        issue(path, "must be an object with filename, page, grade and evidence.")
        return None

    missing = [name for name in EVIDENCE_FIELDS if name not in item]
    unknown = sorted(str(name) for name in item if name not in EVIDENCE_FIELDS)
    for name in missing:
        issue(f"{path}.{name}", "is required.")
    for name in unknown:
        issue(f"{path}.{name}", "is not a recognised field.")

    errors_before = issue.count
    filename, page, grade, evidence = (item.get(name) for name in EVIDENCE_FIELDS)

    if "filename" in item:
        if not _has_text(filename):
            issue(f"{path}.filename", "must be a non-empty string.")
        elif problem := _character_problem(filename, _FILENAME_CONTROL):
            issue(f"{path}.filename", problem)
        elif filename != filename.strip():
            issue(f"{path}.filename", "must not start or end with whitespace.")
        elif "/" in filename or "\\" in filename:
            issue(f"{path}.filename", "must be a file name without directories.")
        elif not filename.lower().endswith(".pdf") or len(filename) <= 4:
            issue(f"{path}.filename", "must be a PDF file name ending in .pdf.")

    if "page" in item and (not _is_int(page) or not 1 <= page <= MAX_PAGE):
        issue(f"{path}.page", f"must be an integer from 1 to {MAX_PAGE} (not a boolean).")

    if "grade" in item and (not _is_int(grade) or grade not in VALID_GRADES):
        issue(f"{path}.grade", "must be 2 (answers directly) or 1 (partially relevant).")

    if "evidence" in item:
        if not _has_text(evidence):
            issue(f"{path}.evidence", "must be a non-empty quote.")
        elif len(evidence) > MAX_EVIDENCE_LENGTH:
            issue(f"{path}.evidence", f"must be at most {MAX_EVIDENCE_LENGTH} characters.")
        elif problem := _character_problem(evidence, _TEXT_CONTROL):
            issue(f"{path}.evidence", problem)

    if missing or issue.count > errors_before:
        return None
    return EvidenceRef(filename=filename, page=page, grade=grade, evidence=evidence)


def _validate_record(record, line: int | None, issues: list[ValidationIssue]) -> EvalQuestion | None:
    """Validate one parsed record. Appends to ``issues``; returns None if invalid."""
    raw_id = record.get("id") if isinstance(record, Mapping) else None
    question_id = raw_id if isinstance(raw_id, str) and raw_id else None

    issue = _IssueCollector(line, question_id, issues)

    if not isinstance(record, Mapping):
        issue(None, "must be a JSON object.")
        return None

    for name in FIELDS:
        if name not in record:
            issue(name, "is required.")
    for name in sorted(str(name) for name in record if name not in FIELDS):
        issue(name, "is not a recognised field.")

    values = {name: record.get(name) for name in FIELDS}

    # id
    if "id" in record:
        value = values["id"]
        if not isinstance(value, str) or not value:
            issue("id", "must be a non-empty string.")
        elif len(value) > MAX_ID_LENGTH or not _ID_PATTERN.fullmatch(value):
            issue(
                "id",
                f"must be at most {MAX_ID_LENGTH} characters: letters, digits, '.', '_' "
                "or '-', starting with a letter or digit.",
            )

    # question
    if "question" in record:
        value = values["question"]
        if not _has_text(value):
            issue("question", "must be a non-empty string.")
        elif len(value) > MAX_QUESTION_LENGTH:
            issue("question", f"must be at most {MAX_QUESTION_LENGTH} characters.")
        elif problem := _character_problem(value, _TEXT_CONTROL):
            issue("question", problem)

    # language
    language = values["language"]
    language_ok = isinstance(language, str) and language in LANGUAGES
    if "language" in record and not language_ok:
        issue("language", f"must be one of {', '.join(LANGUAGES)}.")

    # category
    if "category" in record and not (isinstance(values["category"], str) and values["category"] in CATEGORIES):
        issue("category", f"must be one of {', '.join(CATEGORIES)}.")

    # question_type
    question_type = values["question_type"]
    type_ok = isinstance(question_type, str) and question_type in QUESTION_TYPES
    if "question_type" in record and not type_ok:
        issue("question_type", f"must be one of {', '.join(QUESTION_TYPES)}.")

    # answerable
    answerable = values["answerable"]
    answerable_ok = isinstance(answerable, bool)
    if "answerable" in record and not answerable_ok:
        issue("answerable", "must be true or false (not a number or string).")

    # relevant
    relevant = values["relevant"]
    evidence_refs: list[EvidenceRef] = []
    relevant_ok = isinstance(relevant, list)
    if "relevant" in record:
        if not relevant_ok:
            issue("relevant", "must be a list of evidence records.")
        else:
            pages_seen: dict[tuple[str, int], int] = {}
            for index, item in enumerate(relevant):
                ref = _validate_evidence(item, index, issue)
                if ref is None:
                    relevant_ok = False
                    continue
                key = (ref.filename, ref.page)
                if key in pages_seen:
                    relevant_ok = False
                    issue(
                        f"relevant[{index}]",
                        f"repeats {ref.filename!r} page {ref.page} (already in relevant[{pages_seen[key]}]).",
                    )
                else:
                    pages_seen[key] = index
                    evidence_refs.append(ref)

    # translation_review
    review = values["translation_review"]
    review_ok = isinstance(review, str) and review in TRANSLATION_REVIEW_STATUSES
    if "translation_review" in record and not review_ok:
        issue("translation_review", f"must be one of {', '.join(TRANSLATION_REVIEW_STATUSES)}.")

    # notes
    if "notes" in record:
        if not isinstance(values["notes"], str):
            issue("notes", "must be a string (it may be empty).")
        elif problem := _character_problem(values["notes"], _TEXT_CONTROL):
            issue("notes", problem)

    # Rules that combine fields (only when each field is itself valid).
    if answerable_ok and isinstance(relevant, list):
        if answerable and not relevant:
            issue("relevant", "must list at least one evidence page for an answerable question.")
        if not answerable and relevant:
            issue("relevant", "must be empty for an unanswerable question.")

    if answerable_ok and type_ok and (question_type == "unanswerable") != (not answerable):
        if answerable:
            issue("question_type", "must not be 'unanswerable' for an answerable question.")
        else:
            issue("question_type", "must be 'unanswerable' when answerable is false.")

    if type_ok and language_ok and question_type in TYPE_LANGUAGE and TYPE_LANGUAGE[question_type] != language:
        issue("question_type", f"{question_type!r} requires language {TYPE_LANGUAGE[question_type]!r}.")

    if language_ok and review_ok:
        if language == "en" and review != NOT_APPLICABLE:
            issue("translation_review", "must be 'not_applicable' for English questions.")
        if language != "en" and review == NOT_APPLICABLE:
            issue("translation_review", "must be 'reviewed' or 'needs_native_review' for Sinhala and Tamil questions.")

    if language_ok and language in _SCRIPT_RANGES and _has_text(values["question"]):
        if not _has_script(values["question"], language):
            script = "Sinhala" if language == "si" else "Tamil"
            issue("question", f"must contain {script} script for language {language!r}.")

    if issue.count:
        return None
    return EvalQuestion(
        id=values["id"],
        question=values["question"],
        language=language,
        category=values["category"],
        question_type=question_type,
        answerable=answerable,
        relevant=tuple(evidence_refs),
        translation_review=review,
        notes=values["notes"],
        line=line,
    )


def validate_question(record, line: int | None = None) -> EvalQuestion:
    """Validate one record. Raises ``DatasetValidationError`` listing every problem."""
    issues: list[ValidationIssue] = []
    question = _validate_record(record, line, issues)
    if question is None:
        raise DatasetValidationError(issues)
    return question


# --- Whole-dataset validation -------------------------------------------------

def _build_dataset(numbered_records, include_unreviewed: bool, issues: list[ValidationIssue]) -> EvaluationDataset:
    if not isinstance(include_unreviewed, bool):
        raise ValueError("include_unreviewed must be True or False.")

    valid: list[EvalQuestion] = []
    first_line_of_id: dict[str, int | None] = {}
    any_records = False
    for line, record in numbered_records:
        any_records = True
        question = _validate_record(record, line, issues)
        raw_id = record.get("id") if isinstance(record, Mapping) else None
        if isinstance(raw_id, str) and raw_id:
            if raw_id in first_line_of_id:
                first = first_line_of_id[raw_id]
                where = f" (first used on line {first})" if first is not None else ""
                issues.append(ValidationIssue(line, raw_id, "id", f"is a duplicate{where}."))
                question = None
            else:
                first_line_of_id[raw_id] = line
        if question is not None:
            valid.append(question)

    if not any_records and not issues:
        issues.append(ValidationIssue(None, None, None, "The dataset contains no questions."))
    if issues:
        raise DatasetValidationError(issues)

    if include_unreviewed:
        accepted, excluded = valid, []
    else:
        accepted = [q for q in valid if not q.is_unreviewed_translation]
        excluded = [q for q in valid if q.is_unreviewed_translation]
    return EvaluationDataset(tuple(accepted), tuple(excluded), include_unreviewed)


def validate_dataset(records: Iterable, *, include_unreviewed: bool = False) -> EvaluationDataset:
    """Validate already-parsed records (numbered 1, 2, ... in error messages).

    Raises ``DatasetValidationError`` if any record is invalid, any ID is
    repeated, or there are no records.
    """
    if isinstance(records, (str, bytes, Mapping)) or not isinstance(records, Iterable):
        raise ValueError("records must be an iterable of question records.")
    return _build_dataset(enumerate(records, start=1), include_unreviewed, [])


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _reject_constant(name):
    raise ValueError(f"{name} is not valid JSON")


def _physical_lines(text: str) -> list[str]:
    """Split on "\n" only, dropping one trailing "\r" per line (CRLF files).

    Not ``str.splitlines()``: that also splits at U+2028, U+2029, U+0085 and
    other characters that JSON allows raw inside strings, which would break a
    valid record in two and shift every later line number. The empty piece
    after a final newline is not a line.
    """
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def load_questions(path, *, include_unreviewed: bool = False) -> EvaluationDataset:
    """Read and validate a UTF-8 JSON Lines file of questions.

    Lines end with "\n" (or "\r\n"); line numbers in errors are physical
    lines of the file. Each line must hold one JSON object. A file with no
    content (or only whitespace) is reported as empty; inside a non-empty
    file, blank lines, duplicate keys in an object, NaN/Infinity and a
    byte-order mark are errors. Raises ``DatasetValidationError`` for any
    problem, and ``OSError`` if the file cannot be read.
    """
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise DatasetValidationError(
            [ValidationIssue(1, None, None, "The file starts with a UTF-8 byte-order mark; save it without one.")]
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DatasetValidationError(
            [ValidationIssue(None, None, None, f"The file is not valid UTF-8 (byte {error.start}).")]
        ) from error

    if not text.strip():
        raise DatasetValidationError([ValidationIssue(None, None, None, "The dataset file is empty.")])

    issues: list[ValidationIssue] = []
    parsed: list[tuple[int, object]] = []
    for line_number, line in enumerate(_physical_lines(text), start=1):
        if not line.strip():
            issues.append(ValidationIssue(line_number, None, None, "Blank lines are not allowed."))
            continue
        try:
            record = json.loads(
                line, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant
            )
        except ValueError as error:  # json.JSONDecodeError is a ValueError
            issues.append(ValidationIssue(line_number, None, None, f"Invalid JSON: {error}."))
            continue
        parsed.append((line_number, record))

    return _build_dataset(parsed, include_unreviewed, issues)


# --- Evidence quotes ----------------------------------------------------------

def normalize_for_quote_match(text: str) -> str:
    """NFKC, then every run of whitespace becomes one space, then strip.

    The upload pipeline applies NFKC to page text (app/services/text_cleaner.py)
    and PDF extraction breaks lines arbitrarily, so both sides are normalized
    the same way. Matching stays case-sensitive and exact otherwise.
    """
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text)).strip()


def check_evidence_quotes(
    questions: Iterable[EvalQuestion],
    page_texts: Mapping[tuple[str, int], str],
) -> list[ValidationIssue]:
    """Check that each evidence quote appears in the text of its labelled page.

    ``questions`` is a list (or other iterable) of ``EvalQuestion``. To check an
    ``EvaluationDataset``, pass ``dataset.questions``, and also
    ``dataset.excluded`` if the quotes of excluded questions should be checked;
    the dataset object itself is rejected so that nothing is left out silently.

    ``page_texts`` maps ``(filename, page)`` to the text of that page, as a
    string. A quote matches if its normalized form
    (``normalize_for_quote_match``: NFKC, whitespace collapsed) is a substring
    of the normalized page text. Matching is otherwise exact and
    case-sensitive.

    Copy evidence quotes from the application's extracted and cleaned page
    text (``pdf_service.extract_pdf_pages`` then ``text_cleaner.clean_text``),
    not from a PDF viewer. A viewer may join words that the extracted text
    splits: a word hyphenated across a line break, such as "non-\nperishable",
    does not match the quote "non-perishable". Soft hyphens, zero-width
    joiners and curly apostrophes are not normalized either.

    Returns one issue per missing page text or unmatched quote; an empty list
    means every quote was found. Raises ``ValueError`` for invalid arguments,
    naming the file and page when a page text is not a string.
    """
    if isinstance(questions, EvaluationDataset):
        raise ValueError(
            "questions must be EvalQuestion items, not an EvaluationDataset: pass "
            "dataset.questions (and dataset.excluded to check excluded questions too)."
        )
    if isinstance(questions, (str, bytes, Mapping)) or not isinstance(questions, Iterable):
        raise ValueError("questions must be an iterable of EvalQuestion items.")
    if not isinstance(page_texts, Mapping):
        raise ValueError("page_texts must map (filename, page) to page text.")
    for key, text in page_texts.items():
        if (
            not isinstance(key, tuple)
            or len(key) != 2
            or not isinstance(key[0], str)
            or not _is_int(key[1])
        ):
            raise ValueError(f"page_texts keys must be (filename, page) pairs, not {key!r}.")
        if not isinstance(text, str):
            raise ValueError(
                f"page_texts value for {key[0]!r} page {key[1]} must be a string, "
                f"not {type(text).__name__}."
            )

    normalized_pages: dict[tuple[str, int], str] = {}
    issues: list[ValidationIssue] = []
    for question in questions:
        if not isinstance(question, EvalQuestion):
            raise ValueError("questions must contain only EvalQuestion items.")
        for index, ref in enumerate(question.relevant):
            key = (ref.filename, ref.page)
            field = f"relevant[{index}].evidence"
            if key not in page_texts:
                issues.append(ValidationIssue(
                    question.line, question.id, field,
                    f"no extracted text was supplied for {ref.filename!r} page {ref.page}.",
                ))
                continue
            if key not in normalized_pages:
                normalized_pages[key] = normalize_for_quote_match(page_texts[key])
            if normalize_for_quote_match(ref.evidence) not in normalized_pages[key]:
                issues.append(ValidationIssue(
                    question.line, question.id, field,
                    f"the quote was not found on {ref.filename!r} page {ref.page}.",
                ))
    return issues
