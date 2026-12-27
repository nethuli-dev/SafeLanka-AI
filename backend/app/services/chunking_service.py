"""Split page text into chunks that start and end at sensible places.

Each chunk is an unchanged piece of one page, at most ``chunk_size`` characters
long. A chunk ends after a sentence when one ends late enough in the chunk,
otherwise between two words. The next chunk repeats the last whole sentences
that fit in ``overlap`` characters. If the last sentence is longer than that,
nothing is repeated: the sentence is already complete in the chunk before, and
repeating it was measured to hide what a short chunk is about (the list of
landslide warning signs fell from 1st to 10th). Only text without sentence
endings is repeated from the middle, and then from the start of a word.

Before this, the repeated text started exactly ``overlap`` characters back,
often inside a word, so the AI could receive a passage whose first word was cut.
"""

import re
import unicodedata
from bisect import bisect_left, bisect_right


# Characters. Chosen by measurement: see docs/retrieval-evaluation-m4.md before changing them.
DEFAULT_CHUNK_SIZE = 625
DEFAULT_OVERLAP = 120

# A chunk may end early to finish a sentence, but not before this share of chunk_size.
_MIN_SENTENCE_FILL = 0.5
# The last chunk of a page should not be a scrap smaller than this share.
_MIN_LAST_FILL = 0.25
_PAGE_NUMBER_MAX_LENGTH = 10

_SENTENCE_END = re.compile(r"[.!?…]+[\"'”’)\]]*(?=\s)")
_BLANK_LINE = re.compile(r"\n[^\S\n]*\n")
_LIST_ITEM = re.compile(r"\n(?=[^\S\n]*(?:[•●▪◦‣]|[-–]\s|\d{1,2}[.)]\s))")
# "Dr." or "D. S. Senanayake", and a list number alone at the start of a line ("1.").
_NOT_AN_END = re.compile(
    r"(?:\b(?:Dr|Mr|Mrs|Ms|Prof|Rev|St|No|Fig|vs|approx|Rs|e\.g|i\.e|[A-Z])|(?:^|\n)[^\S\n]*\d{1,2})\.$"
)
# Not after a hyphen at the end of a line: "site-" + "specific" is one word.
_WORD_GAP = re.compile(r"(?<!\w-)\s+|(?<=-)[^\S\n]+(?!\n)")
_JOINERS = "\u200c\u200d"  # zero-width characters inside Sinhala and Tamil letters


def _skip_space(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def _sentence_starts(text: str) -> list[int]:
    """Where a sentence, list item or paragraph starts, in order."""
    starts = set()
    for match in _SENTENCE_END.finditer(text):
        if not _NOT_AN_END.search(text, max(0, match.start() - 12), match.end()):
            starts.add(_skip_space(text, match.end()))
    for match in _BLANK_LINE.finditer(text):
        starts.add(_skip_space(text, match.end()))
    # "etc. and" or a blank line inside a sentence: a small letter continues it.
    starts = {start for start in starts if start < len(text) and not text[start].islower()}
    starts.update(_skip_space(text, match.end()) for match in _LIST_ITEM.finditer(text))
    return sorted(start for start in starts if 0 < start < len(text))


def _safe_cut(text: str, start: int, limit: int) -> int:
    """A cut for text without spaces that does not separate a letter from its vowel sign."""
    cut = limit
    while cut > start + 1 and (
        unicodedata.category(text[cut]).startswith("M") or text[cut] in _JOINERS or text[cut - 1] in _JOINERS
    ):
        cut -= 1
    return cut if cut > start + 1 else limit


def _last_between(positions: list[int], low: int, high: int) -> int | None:
    """The largest position p with low <= p <= high."""
    index = bisect_right(positions, high) - 1
    return positions[index] if index >= 0 and positions[index] >= low else None


def _first_between(positions: list[int], low: int, high: int) -> int | None:
    """The smallest position p with low <= p < high."""
    index = bisect_left(positions, low)
    return positions[index] if index < len(positions) and positions[index] < high else None


def _split_page(text: str, chunk_size: int, overlap: int) -> list[tuple[int, int]]:
    sentences = _sentence_starts(text)
    words = [match.end() for match in _WORD_GAP.finditer(text) if match.end() < len(text)]
    spans = []
    start = _skip_space(text, 0)

    while len(text) - start > chunk_size:
        limit = start + chunk_size
        remaining = len(text) - start
        if remaining < chunk_size * (1 + _MIN_LAST_FILL):
            # Leave enough for the last chunk instead of a scrap.
            limit = start + int(remaining - chunk_size * _MIN_LAST_FILL)

        sentence_end = _last_between(sentences, start + max(1, int(chunk_size * _MIN_SENTENCE_FILL)), limit)
        end = sentence_end or _last_between(words, start + 1, limit) or _safe_cut(text, start, limit)
        spans.append((start, end))

        # Repeat whole sentences, or whole words when the text was cut inside a sentence.
        repeat_from = max(end - overlap, start + 1)
        repeated = _first_between(sentences, repeat_from, end)
        if repeated is None and sentence_end is None:
            repeated = _first_between(words, repeat_from, end)
        start = _skip_space(text, end) if repeated is None else repeated

    spans.append((start, len(text)))
    return spans


def _is_page_number(text: str) -> bool:
    return len(text) <= _PAGE_NUMBER_MAX_LENGTH and not any(char.isalpha() for char in text)


def create_chunks(
    pages: list[dict],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP
) -> list[dict]:
    """
    Split extracted page text into smaller chunks.

    Each chunk keeps its original PDF page number. A page that holds only a
    page number gives no chunk.
    """

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be zero or greater and smaller than chunk size."
        )

    all_chunks = []

    for page in pages:

        page_number = page["page_number"]
        text = page["text"].rstrip()

        if not text.strip() or _is_page_number(text.strip()):
            continue

        for index, (start, end) in enumerate(_split_page(text, chunk_size, overlap)):
            all_chunks.append({
                "chunk_id": f"page-{page_number}-chunk-{index}",
                "page_number": page_number,
                "text": text[start:end].strip()
            })

    return all_chunks
