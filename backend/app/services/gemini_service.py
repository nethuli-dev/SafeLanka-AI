"""Google Gemini text generation service (official ``google-genai`` SDK).

Configuration is read from environment variables (``backend/.env`` is loaded
automatically if present):

- ``GEMINI_API_KEY``: Gemini API key. Never logged or returned to clients.
- ``GEMINI_MODEL``: Gemini model name, e.g. the model you enabled in Google AI Studio.
"""

import logging
import os
import re
import threading
import traceback
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.services.request_deadline import enforce_deadlines, request_deadline


# backend/.env (does not override variables already set in the environment)
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

logger = logging.getLogger(__name__)

# Longest time one Gemini call may take in total, in milliseconds (SDK unit).
# The SDK alone would apply it to each network step; see request_deadline.py.
GEMINI_TIMEOUT_MS = 30_000

# google-genai sends requests with httpx2 (a required dependency) by default and
# with httpx only when given a custom httpx client. Their exception classes are
# unrelated, so catch both.
_TIMEOUT_ERRORS: tuple[type[BaseException], ...] = (httpx2.TimeoutException, TimeoutError)
_NETWORK_ERRORS: tuple[type[BaseException], ...] = (httpx2.TransportError, OSError)
try:
    import httpx
except ImportError:
    pass
else:
    _TIMEOUT_ERRORS += (httpx.TimeoutException,)
    _NETWORK_ERRORS += (httpx.TransportError,)


# Logged as the reported model when there is no response, or it names no model.
MODEL_UNAVAILABLE = "unavailable"
_MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]{0,199}")


class GeminiConfigurationError(Exception):
    """Gemini is not configured correctly (missing key/model or unknown model).

    Messages are safe to show to API clients.
    """


class GeminiServiceError(Exception):
    """Gemini request failed. Messages are safe to show to API clients."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class GeminiEmptyResponseError(GeminiServiceError):
    """Gemini returned no usable text (e.g. blocked by safety filters)."""


@dataclass(frozen=True)
class GeminiResult:
    text: str
    model: str


def get_gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "").strip()


def _get_api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


# Held only while getting the client, never during a Gemini request. lru_cache
# alone lets simultaneous first calls each create a client.
_client_lock = threading.Lock()


@lru_cache(maxsize=1)
def _get_client(api_key: str) -> genai.Client:
    """Create the Gemini client once and reuse it (re-created only if the key changes).

    Call it with ``_client_lock`` held, and keep the returned client in a
    variable until the request ends: the SDK closes a client's connections as
    soon as nothing refers to the client, even if its ``models`` is in use.
    """
    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
    )
    # The SDK's own HTTP client, so its certificates and proxies stay the same.
    enforce_deadlines(client._api_client._httpx_client)
    return client


# Accepted values for generate_text(thinking_level=...), as named by the SDK's
# ThinkingLevel enum. Which levels a model accepts is decided by the API.
THINKING_LEVELS = ("MINIMAL", "LOW", "MEDIUM", "HIGH")


def _build_generation_config(
    system_instruction: str | None,
    temperature: float | None,
    thinking_level: str | None = None,
    timeout_ms: int | None = None,
) -> genai_types.GenerateContentConfig | None:
    """Return a config holding only the settings that were provided, or None."""
    config_fields = {}
    if system_instruction is not None and system_instruction.strip():
        config_fields["system_instruction"] = system_instruction.strip()
    if temperature is not None:  # 0.0 is a valid temperature
        config_fields["temperature"] = temperature
    if thinking_level is not None:
        config_fields["thinking_config"] = genai_types.ThinkingConfig(
            thinking_level=genai_types.ThinkingLevel(thinking_level)
        )
    if timeout_ms is not None:
        # Per-request override of the client's GEMINI_TIMEOUT_MS (SDK unit: ms).
        config_fields["http_options"] = genai_types.HttpOptions(timeout=timeout_ms)
    if not config_fields:
        return None
    return genai_types.GenerateContentConfig(**config_fields)


def _reported_model(response) -> str:
    """The model name Gemini says it used (``model_version``), or MODEL_UNAVAILABLE.

    For logs only. The field is optional, and the value comes from outside the
    app, so anything that does not look like a model name is not logged.
    """
    name = getattr(response, "model_version", None)
    if not isinstance(name, str) or not _MODEL_NAME.fullmatch(name.strip()):
        return MODEL_UNAVAILABLE
    return name.strip()


def _incomplete_reason(response) -> str | None:
    """Why Gemini stopped before finishing (e.g. MAX_TOKENS, SAFETY), or None if it finished.

    Part of a safety instruction must never be shown as if it were all of it.
    A response that does not report a reason is accepted.
    """
    candidates = getattr(response, "candidates", None)
    if not isinstance(candidates, (list, tuple)) or not candidates:
        return None
    reason = getattr(candidates[0], "finish_reason", None)
    if not isinstance(reason, str):  # the SDK's FinishReason is a str enum
        return None
    name = str(getattr(reason, "value", reason))
    return None if name in ("STOP", "FINISH_REASON_UNSPECIFIED") else name


def generate_text(
    prompt: str,
    *,
    system_instruction: str | None = None,
    temperature: float | None = None,
    thinking_level: str | None = None,
    timeout_ms: int | None = None,
) -> GeminiResult:
    """Send ``prompt`` to Gemini and return the generated text.

    ``system_instruction`` (rules the model must follow, e.g. "answer only from
    the provided sources") and ``temperature`` (lower = more focused and
    consistent) are optional. When neither is given, no ``config`` is sent and
    the request is the same as before these options existed.

    ``thinking_level`` (one of THINKING_LEVELS) limits the model's internal
    reasoning, and ``timeout_ms`` replaces the default GEMINI_TIMEOUT_MS for
    this request only. Both are optional and sent only when given.

    This is a blocking call: from async code, run it with
    ``fastapi.concurrency.run_in_threadpool``.
    """
    cleaned_prompt = (prompt or "").strip()
    if not cleaned_prompt:
        raise ValueError("Prompt must not be empty.")
    if thinking_level is not None and thinking_level not in THINKING_LEVELS:
        raise ValueError(f"thinking_level must be one of {', '.join(THINKING_LEVELS)}.")
    if timeout_ms is not None and (
        isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or timeout_ms < 1
    ):
        raise ValueError("timeout_ms must be a positive whole number of milliseconds.")

    api_key = _get_api_key()
    if not api_key:
        raise GeminiConfigurationError(
            "Gemini AI is not configured on the server: GEMINI_API_KEY is not set."
        )

    model = get_gemini_model()
    if not model:
        raise GeminiConfigurationError(
            "Gemini AI is not configured on the server: GEMINI_MODEL is not set."
        )

    request = {"model": model, "contents": cleaned_prompt}
    config = _build_generation_config(system_instruction, temperature, thinking_level, timeout_ms)
    if config is not None:
        request["config"] = config

    try:
        with request_deadline((timeout_ms or GEMINI_TIMEOUT_MS) / 1000):
            with _client_lock:
                client = _get_client(api_key)
            response = client.models.generate_content(**request)
    except genai_errors.APIError as error:
        # Log only the status code/status: never the request, headers or key.
        logger.error(
            "Gemini API error: code=%s status=%s requested_model=%s reported_model=%s",
            error.code, error.status, model, MODEL_UNAVAILABLE,
        )
        if error.code == 404:
            raise GeminiConfigurationError(
                "Gemini AI is misconfigured on the server: "
                "the model set in GEMINI_MODEL is not available."
            ) from error
        if error.code == 429:
            raise GeminiServiceError(
                "Gemini API rate limit or quota exceeded. Please try again later.",
                status_code=429,
            ) from error
        if error.code == 503:  # UNAVAILABLE: Google is overloaded or down
            raise GeminiServiceError(
                "The Gemini API is temporarily unavailable. Please try again later.",
                status_code=503,
            ) from error
        if error.code == 504:  # DEADLINE_EXCEEDED: Google ran out of time, not this app
            raise GeminiServiceError(
                "The Gemini API took too long to respond. Please try again later.",
                status_code=504,
            ) from error
        raise GeminiServiceError("The Gemini API request failed.") from error
    except _TIMEOUT_ERRORS as error:
        logger.error(
            "Gemini request timed out after %ss: %s requested_model=%s reported_model=%s",
            (timeout_ms or GEMINI_TIMEOUT_MS) / 1000, type(error).__name__, model, MODEL_UNAVAILABLE,
        )
        raise GeminiServiceError(
            "The Gemini API request timed out. Please try again later.",
            status_code=504,
        ) from error
    except _NETWORK_ERRORS as error:
        logger.error(
            "Gemini network error: %s requested_model=%s reported_model=%s",
            type(error).__name__, model, MODEL_UNAVAILABLE,
        )
        raise GeminiServiceError("Could not reach the Gemini API.") from error
    except Exception as error:
        # Likely a bug or SDK change. Log the type and where it was raised, but
        # not the message, which may contain the prompt or credentials.
        frame = traceback.extract_tb(error.__traceback__)[-1]
        logger.error(
            "Unexpected error calling Gemini: %s at %s:%s in %s() requested_model=%s reported_model=%s",
            type(error).__name__, frame.filename, frame.lineno, frame.name, model, MODEL_UNAVAILABLE,
        )
        raise GeminiServiceError(
            "An unexpected error occurred while calling Gemini.",
            status_code=500,
        ) from error

    reported_model = _reported_model(response)
    text = getattr(response, "text", None)
    if not text or not text.strip():
        logger.warning(
            "Gemini returned an empty response: requested_model=%s reported_model=%s",
            model, reported_model,
        )
        raise GeminiEmptyResponseError("Gemini returned an empty response.")

    stop_reason = _incomplete_reason(response)
    if stop_reason is not None:
        logger.warning(
            "Gemini stopped early: reason=%s requested_model=%s reported_model=%s",
            stop_reason, model, reported_model,
        )
        raise GeminiServiceError("Gemini returned an incomplete response.")

    # Google may answer with another model than the one requested. That, or an
    # unconfirmed model, is a warning so it shows with default log settings.
    confirmed = reported_model.removeprefix("models/") == model.removeprefix("models/")
    logger.log(
        logging.INFO if confirmed else logging.WARNING,
        "Gemini request succeeded: requested_model=%s reported_model=%s",
        model, reported_model,
    )

    return GeminiResult(text=text.strip(), model=model)
