import re
import unicodedata


def clean_text(text: str) -> str:
    """
    Clean extracted PDF text without removing meaningful content.
    """

    # Normalize Unicode characters.
    text = unicodedata.normalize("NFKC", text)

    # Remove null characters.
    text = text.replace("\x00", "")

    # Replace multiple spaces and tabs.
    text = re.sub(r"[ \t]+", " ", text)

    # Reduce excessive blank lines.
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()