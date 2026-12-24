"""Application settings read from environment variables.

backend/.env is loaded if present (it never overrides variables that are
already set in the environment).

Settings that affect safety are parsed strictly: an unrecognised value stops
the application at startup instead of silently falling back to a default.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

# The local Vite development server.
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")

_TRUE_VALUES = frozenset({"true", "1", "yes", "on"})
_FALSE_VALUES = frozenset({"false", "0", "no", "off"})


def parse_bool_setting(name: str, default: bool) -> bool:
    """Read a true/false environment variable. Unset or blank means ``default``.

    Accepts true/false, 1/0, yes/no and on/off (any case). Anything else raises
    ValueError naming the variable (never its value), so a typo such as
    PUBLIC_DEPLOYMENT=ture cannot quietly leave a protection switched off.
    """
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ValueError(f"{name} must be true or false.")


def parse_int_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    """Read a whole-number environment variable within [minimum, maximum]."""
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        number = int(value, 10)
    except ValueError:
        raise ValueError(f"{name} must be a whole number from {minimum} to {maximum}.") from None
    if not minimum <= number <= maximum:
        raise ValueError(f"{name} must be a whole number from {minimum} to {maximum}.")
    return number


def is_public_deployment() -> bool:
    """PUBLIC_DEPLOYMENT: true on a public server; unset or false for local development.

    When true, the document upload API and the Gemini diagnostic API are not
    registered (see app.main.create_app), and rate limiting is required.
    """
    return parse_bool_setting("PUBLIC_DEPLOYMENT", default=False)


# Settings whose built-in defaults only reach this computer (the local Vite
# server and the local Docker Qdrant). On a public server those defaults would
# start an app that passes /health but fails every browser request (CORS) and
# every question and search (Qdrant), so they must be set explicitly.
PUBLIC_REQUIRED_SETTINGS = ("CORS_ORIGINS", "QDRANT_URL")


def require_public_deployment_settings() -> None:
    """Raise ValueError naming every required setting that is unset or blank (never a value)."""
    missing = [name for name in PUBLIC_REQUIRED_SETTINGS if not os.getenv(name, "").strip()]
    if missing:
        raise ValueError(
            f"{', '.join(missing)} must be set when PUBLIC_DEPLOYMENT is true: "
            "the defaults only reach this computer."
        )


def _is_origin(value: str) -> bool:
    """An exact browser origin: http(s)://host[:port], with no path, query, fragment or credentials."""
    try:
        parts = urlsplit(value)
        port = parts.port  # raises ValueError for an invalid port
    except ValueError:
        return False
    return (
        parts.scheme in ("http", "https")
        and bool(parts.hostname)
        and parts.username is None
        and parts.password is None
        and parts.path == ""
        and not parts.query
        and not parts.fragment
        and "?" not in value
        and "#" not in value
        and (port is None or 0 < port < 65536)
    )


def get_cors_origins() -> list[str]:
    """Allowed browser origins from CORS_ORIGINS (comma-separated).

    Unset or blank means the local development defaults. Every entry must be an
    exact origin such as https://safelanka.example (a trailing slash is
    removed). "*" and anything that is not an origin are rejected.
    """
    origins = [
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    if not origins:
        return list(DEFAULT_CORS_ORIGINS)
    if "*" in origins:
        raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed.")
    invalid = sum(1 for origin in origins if not _is_origin(origin))
    if invalid:
        raise ValueError(
            f"CORS_ORIGINS has {invalid} invalid entr{'y' if invalid == 1 else 'ies'}: each must be an "
            "origin such as https://safelanka.example (scheme and host, optional port, no path)."
        )
    return list(dict.fromkeys(origins))  # drop duplicates, keep order
