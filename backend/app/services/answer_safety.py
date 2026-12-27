"""Check a generated answer for content that could endanger someone in Sri Lanka.

The system instruction already forbids all of this, but an instruction is a
request, not a guarantee. These checks are deterministic and run after every
answer. An answer that fails is withheld, never edited: removing one number
could leave a sentence that means something else.

They cover only what can be recognised reliably in text:

- ``foreign_emergency_number``: the US number 911, even if a US source has it.
- ``unsupported_contact``: a phone number, e-mail address or website that the
  evidence does not contain. A phone number found only in an international
  source also counts, because it would not work in Sri Lanka.
- ``temperature_without_unit``: a value that only makes sense in Fahrenheit
  ("95 degrees") without saying so.
- ``unsupported_approval``: English text saying an authority approved
  something, when the evidence does not.

They cannot tell whether advice is correct, complete or suitable. Pure
functions: nothing is logged here, and the caller logs only the reason names.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal


UnsafeReason = Literal[
    "foreign_emergency_number", "unsupported_contact", "temperature_without_unit", "unsupported_approval"
]


@dataclass(frozen=True)
class EvidenceText:
    text: str
    international: bool = False


_CITATION = re.compile(r"\[\d+\]")
_SEPARATOR = r"[\s\-\u2010-\u2015().]"

_US_EMERGENCY = re.compile(r"\bnine[\s\-]one[\s\-]one\b|(?<![\d.,])9[\-\u2010-\u2015 ]?1[\-\u2010-\u2015 ]?1(?![\d])(?!\s*(?:mm|cm|m|km|ft|kg|%)\b)", re.IGNORECASE)

# Words that make a nearby number a number to call. English, Sinhala, Tamil.
_CALL_WORD = re.compile(
    r"\b(?:call(?:ing)?|dial(?:l?ing)?|phone|telephone|hotline|helpline|sms|whatsapp"
    r"|(?:emergency|contact)\s+(?:contact\s+)?numbers?)\b"
    r"|අමතන්න|අමතා|ඇමතුම|ඇමතීම|දුරකථන|හොට්ලයින්|හදිසි\s+(?:ඇමතුම්\s+)?අංක"
    r"|அழைக்க|அழைப்பு|அழையுங்கள்|அழைத்து|தொலைபேசி|ஹாட்லைன்|டயல்|அவசர\s+(?:எண்|இலக்க)",
    re.IGNORECASE,
)
_CALL_WORD_DISTANCE = 40  # characters between the word and the number
# Three or more digits, but not a measurement such as "200 feet".
_NUMBER = re.compile(
    rf"\+?\d(?:{_SEPARATOR}{{0,2}}\d){{2,14}}(?!\d)"
    r"(?!\s*(?:%|(?:mm|cm|m|km|ft|feet|foot|met(?:re|er)s?|kilomet(?:re|er)s?|miles?|people|persons|lit(?:re|er)s?)\b))",
    re.IGNORECASE,
)
# Clearly a phone number without any such word: +94 11 ..., 011 ...
_FULL_PHONE_NUMBER = re.compile(rf"(?<![\d.])(?:\+\d|0\d)(?:{_SEPARATOR}{{0,2}}\d){{6,13}}(?!\d)")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_WEBSITE = re.compile(r"(?:https?://|www\.)([\w-]+(?:\.[\w-]+)+)|\b([\w-]+(?:\.[\w-]+)*\.(?:gov|lk|com|org|net|info))\b", re.IGNORECASE)

# 80 to 139 "degrees": hotter than any weather in Celsius, so it can only be Fahrenheit.
_HIGH_TEMPERATURE = re.compile(
    r"(?<![\d.])(?:[89]\d|1[0-3]\d)(?:\.\d+)?\s*(?:°|degrees?\b|අංශක|டிகிரி|பாகை)|(?:අංශක)\s*(?:[89]\d|1[0-3]\d)(?!\d)",
    re.IGNORECASE,
)
_TEMPERATURE_UNIT = re.compile(
    r"celsius|fahrenheit|°\s*[CF]\b|degrees?\s+[CF]\b|සෙල්|සෙන්ටි|ෆැර|ෆාර|செல்சி|சென்டி|ஃபார|பாரன்|ஃபேர", re.IGNORECASE
)
_ANGLE = re.compile(r"slope|angle|steep|incline|බෑවුම|ආනතිය|சரிவு|சாய்வு", re.IGNORECASE)

_APPROVAL = re.compile(
    r"\b(?:approved|endorsed|certified|verified|authori[sz]ed)\s+by\s+(?:the\s+)?"
    r"(?:Sri\s+Lanka|government|Ministry|Disaster\s+Management|DMC|NBRO|National\s+Building|Department\s+of\s+Meteorology)",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"(?:\bnot|\bnever|n't|\bnor)\s+(?:\w+\s+)?$", re.IGNORECASE)


def _normalize(text: str) -> str:
    """Compatible characters unified and every script's digits written 0-9."""
    normalized = unicodedata.normalize("NFKC", text or "")
    return "".join(
        str(unicodedata.decimal(char)) if not char.isascii() and unicodedata.decimal(char, None) is not None else char
        for char in normalized
    )


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _contains_number(digits: str, texts: Iterable[str]) -> bool:
    """True if a text has these digits as one number, however spaced, with +94 or 0 in front."""
    forms = [digits]
    if len(digits) == 11 and digits.startswith("94"):
        forms.append("0" + digits[2:])
    elif len(digits) == 10 and digits.startswith("0"):
        forms.append("94" + digits[1:])
    texts = list(texts)
    for form in forms:
        pattern = re.compile(r"(?<!\d)" + (_SEPARATOR + "{0,2}").join(form) + r"(?!\d)")
        if any(pattern.search(text) for text in texts):
            return True
    return False


def _phone_numbers(answer: str) -> set[str]:
    found = {_digits(match.group()) for match in _FULL_PHONE_NUMBER.finditer(answer)}
    for line in re.split(r"\n|(?<=[.!?])\s+", answer):
        words = [match.span() for match in _CALL_WORD.finditer(line)]
        for number in _NUMBER.finditer(line):
            if any(number.start() - end <= _CALL_WORD_DISTANCE and start - number.end() <= _CALL_WORD_DISTANCE
                   for start, end in words):
                found.add(_digits(number.group()))
    return found


def _has_unsupported_contact(answer: str, evidence: list[tuple[str, bool]]) -> bool:
    local = [text for text, international in evidence if not international]
    if any(not _contains_number(number, local) for number in _phone_numbers(answer)):
        return True
    everything = "\n".join(text for text, _ in evidence).lower()
    names = [match.group() for match in _EMAIL.finditer(answer)]
    names += [match.group(1) or match.group(2) for match in _WEBSITE.finditer(_EMAIL.sub(" ", answer))]
    return any(name.lower().removeprefix("www.") not in everything for name in names)


def _has_temperature_without_unit(answer: str) -> bool:
    for match in _HIGH_TEMPERATURE.finditer(answer):
        around = answer[max(0, match.start() - 25):match.end() + 25]
        if not _TEMPERATURE_UNIT.search(around) and not _ANGLE.search(around):
            return True
    return False


def _has_unsupported_approval(answer: str, evidence: list[tuple[str, bool]]) -> bool:
    texts = [" ".join(text.lower().split()) for text, _ in evidence]
    for match in _APPROVAL.finditer(answer):
        if _NEGATION.search(answer[:match.start()]):
            continue
        if not any(" ".join(match.group().lower().split()) in text for text in texts):
            return True
    return False


def find_unsafe_content(answer: str, evidence: Iterable[EvidenceText]) -> tuple[UnsafeReason, ...]:
    """Reasons to withhold ``answer``, given the evidence it was written from. Empty if none."""
    text = _CITATION.sub(" ", _normalize(answer))
    sources = [(_normalize(item.text), item.international) for item in evidence]
    reasons: list[UnsafeReason] = []
    if _US_EMERGENCY.search(text):
        reasons.append("foreign_emergency_number")
    if _has_unsupported_contact(text, sources):
        reasons.append("unsupported_contact")
    if _has_temperature_without_unit(text):
        reasons.append("temperature_without_unit")
    if _has_unsupported_approval(text, sources):
        reasons.append("unsupported_approval")
    return tuple(reasons)
