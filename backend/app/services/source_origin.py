"""Where a knowledge-base document comes from: Sri Lanka or elsewhere.

The knowledge base stores only file names, so origin is looked up by name. The
two directions are deliberately not symmetrical:

- "sri_lanka" needs the exact name of a document whose publisher was checked.
- "international" is also given to any name that starts like a FEMA, Ready.gov
  or UNESCO document, because wrongly calling a document foreign is the safer mistake.

Anything else is None: the origin is not recorded, and nobody may guess it.
An origin says who published a document. It is never a claim that the document
was approved, is current, or was reviewed for emergency use.
"""

from typing import Literal


SourceOrigin = Literal["sri_lanka", "international"]

_SRI_LANKAN_DOCUMENTS = {
    "nbro-monsoon-landslide-preparedness-en-2021.pdf": "National Building Research Organisation",
    "dmc-national-emergency-operation-plan-en.pdf": "Disaster Management Centre",
    "ndcu-national-strategic-plan-dengue-2024-2030-en.pdf": "National Dengue Control Unit",
}
_INTERNATIONAL_PREFIXES = ("readygov", "ready-gov", "ready_gov", "fema", "unesco")


def source_origin(filename: str | None) -> SourceOrigin | None:
    # Stored metadata is not validated, so a name may not even be text.
    name = filename.strip().lower() if isinstance(filename, str) else ""
    if name in _SRI_LANKAN_DOCUMENTS:
        return "sri_lanka"
    if name.startswith(_INTERNATIONAL_PREFIXES):
        return "international"
    return None


def origin_note(filename: str | None) -> str | None:
    """The origin as told to the model with the evidence, or None when not recorded."""
    origin = source_origin(filename)
    if origin == "sri_lanka":
        return f"Sri Lanka ({_SRI_LANKAN_DOCUMENTS[(filename or '').strip().lower()]})"
    if origin == "international":
        return "International reference, NOT Sri Lankan guidance"
    return None
