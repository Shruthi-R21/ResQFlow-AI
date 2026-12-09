"""Secure Google Gemini API client with structured validation and automatic fallback."""

import os
import re
import time
from typing import Callable, Generic, Literal, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
PLACEHOLDER_KEYS = {"", "your_gemini_api_key_here", "REPLACE_ME"}


class GeminiCallResult(BaseModel, Generic[T]):
    """Result wrapper clearly distinguishing LIVE_GEMINI from RULE_BASED_FALLBACK."""

    data: T
    execution_mode: Literal["LIVE_GEMINI", "RULE_BASED_FALLBACK"]
    model_name: str
    fallback_reason: Optional[str] = None
    latency_ms: int = 0


def _sanitize_error_message(message: str, api_key: str) -> str:
    """Ensure no API key or secret token ever leaks into error messages or logs."""
    cleaned = message
    if api_key and len(api_key) >= 6:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED_KEY]", cleaned)
    return cleaned[:240]


def get_gemini_api_key() -> str:
    """Return configured Gemini API key from environment (or empty string)."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def is_gemini_configured() -> bool:
    """Return True only when a non-placeholder GEMINI_API_KEY is present."""
    return get_gemini_api_key() not in PLACEHOLDER_KEYS


def _invoke_google_genai(
    prompt: str,
    system_instruction: str,
    response_schema: Type[T],
    model_name: str,
    api_key: str,
) -> str:
    """Invoke the official google-genai SDK requesting strict JSON schema output."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.2,
        ),
    )
    return response.text or ""


def generate_structured_with_fallback(
    *,
    prompt: str,
    system_instruction: str,
    response_schema: Type[T],
    fallback_fn: Callable[[], T],
    raw_caller: Optional[Callable[[str, str, Type[T], str, str], str]] = None,
) -> GeminiCallResult[T]:
    """
    Call Gemini for a Pydantic-validated JSON response, automatically falling back
    to deterministic rule-based logic if the key is missing, Gemini fails, or output
    fails schema validation.
    """
    start = time.perf_counter()
    model_name = (
        os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    )
    api_key = get_gemini_api_key()

    if api_key in PLACEHOLDER_KEYS:
        fallback_data = response_schema.model_validate(fallback_fn())
        elapsed = int((time.perf_counter() - start) * 1000)
        return GeminiCallResult[T](
            data=fallback_data,
            execution_mode="RULE_BASED_FALLBACK",
            model_name=model_name,
            fallback_reason="GEMINI_API_KEY is not configured.",
            latency_ms=elapsed,
        )

    caller = raw_caller or _invoke_google_genai

    try:
        raw_json = caller(prompt, system_instruction, response_schema, model_name, api_key)
        validated = response_schema.model_validate_json(raw_json)
        elapsed = int((time.perf_counter() - start) * 1000)
        return GeminiCallResult[T](
            data=validated,
            execution_mode="LIVE_GEMINI",
            model_name=model_name,
            fallback_reason=None,
            latency_ms=elapsed,
        )
    except (ValidationError, ValueError, Exception) as exc:
        safe_reason = _sanitize_error_message(str(exc), api_key)
        fallback_data = response_schema.model_validate(fallback_fn())
        elapsed = int((time.perf_counter() - start) * 1000)
        return GeminiCallResult[T](
            data=fallback_data,
            execution_mode="RULE_BASED_FALLBACK",
            model_name=model_name,
            fallback_reason=f"Gemini validation/API fallback: {safe_reason}",
            latency_ms=elapsed,
        )
