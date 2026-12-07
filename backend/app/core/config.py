"""Application settings read from environment variables.

backend/.env is loaded if present (it never overrides variables that are
already set in the environment).
"""

import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

# The local Vite development server.
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def get_cors_origins() -> list[str]:
    """Allowed browser origins from CORS_ORIGINS (comma-separated).

    Unset or blank means the local development defaults. "*" is rejected:
    the API allows credentials, so every origin must be listed explicitly.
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
    return list(dict.fromkeys(origins))  # drop duplicates, keep order
