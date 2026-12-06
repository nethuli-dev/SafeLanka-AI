"""Check the [n] citations in a generated answer against the evidence sent.

The RAG prompt asks Gemini to cite sources as ``[1]`` or ``[2][3]`` using the
``source_id`` values in the evidence. This module finds those citations and
checks each one against the exact source IDs that were sent, which may have
gaps (e.g. ``{1, 3}`` when source 2 did not fit the context budget).

Pure and side-effect free: the answer is only read, never rewritten.

How a bracketed span ``[...]`` is classified:

- Followed directly by ``(`` -> a Markdown link such as ``[text](url)``: ignored.
- Exactly ``[n]`` (ASCII digits, no spaces, no leading zero) -> a well-formed
  citation; valid only if ``n`` is an allowed source ID, otherwise invalid.
- Citation-like but not ``[n]``, e.g. ``[1-3]``, ``[1, 2]``, ``[Source 1]``,
  ``[ 1 ]``, ``[01]`` -> invalid (malformed).
- Anything else, e.g. ``[see page 4]`` or ``[note]`` -> ordinary text: ignored.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal


CitationStatus = Literal["valid", "partially_valid", "invalid", "missing"]

# Longer numbers cannot be a real source ID; they are rejected without int().
MAX_SOURCE_ID_DIGITS = 6

# One bracketed span on a single line, without nested brackets. Linear-time.
_BRACKETED = re.compile(r"\[([^\[\]\n]*)\]")

# The exact format the prompt asks for: [n].
_WELL_FORMED = re.compile(r"0|[1-9][0-9]*")

# Text that is clearly meant as a citation: optional "source"/"ref" label,
# then one or more numbers joined by separators. Every repetition must
# consume a separator, so there is no catastrophic backtracking.
_CITATION_LIKE = re.compile(
    r"\s*(?:(?:sources?|src|refs?|references?|citations?)\s*#?\s*)?"
    r"\d+(?:\s*(?:[,;&/\-–—]|and|to)\s*\d+)*\s*",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CitationCheck:
    status: CitationStatus
    # Allowed source IDs cited in the answer, first appearance first, no duplicates.
    cited_source_ids: tuple[int, ...] = ()
    # Exact text of each invalid citation (e.g. "[7]", "[1-3]"), no duplicates.
    invalid_citations: tuple[str, ...] = ()


def _cited_id(content: str, allowed: frozenset[int]) -> int | None:
    """Return the source ID if ``content`` is a valid citation, else None."""
    if not _WELL_FORMED.fullmatch(content) or len(content) > MAX_SOURCE_ID_DIGITS:
        return None
    source_id = int(content)
    return source_id if source_id in allowed else None


def validate_citations(answer: str, allowed_source_ids: Iterable[int]) -> CitationCheck:
    """Find the citations in ``answer`` and check them against ``allowed_source_ids``."""
    text = answer or ""
    allowed = frozenset(allowed_source_ids)
    cited: dict[int, None] = {}   # dicts keep insertion order: de-duplicated, ordered
    invalid: dict[str, None] = {}

    for match in _BRACKETED.finditer(text):
        if text.startswith("(", match.end()):
            continue  # Markdown link [text](url)
        content = match.group(1)
        if not _CITATION_LIKE.fullmatch(content):
            continue  # ordinary bracketed text, not a citation

        source_id = _cited_id(content, allowed)
        if source_id is None:
            invalid[match.group(0)] = None
        else:
            cited[source_id] = None

    if cited and invalid:
        status = "partially_valid"
    elif cited:
        status = "valid"
    elif invalid:
        status = "invalid"
    else:
        status = "missing"

    return CitationCheck(
        status=status,
        cited_source_ids=tuple(cited),
        invalid_citations=tuple(invalid),
    )
