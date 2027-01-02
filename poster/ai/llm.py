"""Thin JSON/text clients for Gemini and Groq with model fallback.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import requests

from poster.config import HTTP_TIMEOUT

LOGGER = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODELS = ("llama-3.3-70b-versatile", "llama-3.1-8b-instant")
AI_HTTP_TIMEOUT = (10, 45)
GROQ_MODEL = "llama-3.1-8b-instant"


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("AI response did not contain a JSON object.")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("AI JSON root must be an object.")
    return parsed


def call_gemini_json(
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    *,
    max_output_tokens: int = 3400,
    temperature: float = 0.85,
) -> tuple[dict[str, Any], str]:
    configured = os.getenv("GEMINI_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GEMINI_MODELS)))
    last_error: Exception | None = None
    timeout = (10, 95) if max_output_tokens > 4000 else AI_HTTP_TIMEOUT

    for model in models:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        try:
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": temperature,
                        "maxOutputTokens": max_output_tokens,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=timeout,
            )
            if resp.status_code in {404, 429, 500, 503}:
                last_error = requests.HTTPError(f"Gemini {model} HTTP {resp.status_code}", response=resp)
                LOGGER.warning("[AI Director] Gemini model '%s' returned HTTP %s; trying next fallback.", model, resp.status_code)
                continue
            resp.raise_for_status()
            payload = resp.json()
            candidates = payload.get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
            if not text:
                raise ValueError(f"Gemini {model} returned an empty response.")
            return _extract_json_object(text), f"gemini:{model}"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            last_error = error
            LOGGER.warning("[AI Director] Gemini model '%s' failed (%s); trying next.", model, type(error).__name__)

    raise last_error or ValueError("All Gemini models failed.")


def call_groq_json(
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    *,
    max_output_tokens: int = 2800,
    temperature: float = 0.8,
) -> tuple[dict[str, Any], str]:
    configured = os.getenv("GROQ_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GROQ_MODELS)))
    last_error: Exception | None = None
    timeout = (10, 90) if max_output_tokens > 4000 else AI_HTTP_TIMEOUT

    for model in models:
        try:
            resp = requests.post(
                GROQ_API_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "max_completion_tokens": max_output_tokens,
                    "response_format": {"type": "json_object"},
                },
                timeout=timeout,
            )
            if resp.status_code in {404, 429, 500, 503}:
                last_error = requests.HTTPError(f"Groq {model} HTTP {resp.status_code}", response=resp)
                continue
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty Groq JSON response.")
            return _extract_json_object(content), f"groq:{model}"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            last_error = error
            LOGGER.warning("[AI Director] Groq model '%s' failed (%s); trying next.", model, type(error).__name__)

    raise last_error or ValueError("All Groq models failed.")


def resolve_groq_model(default: str = DEFAULT_GROQ_MODELS[0]) -> str:
    """Return the configured GROQ_MODEL env override or the given default."""
    return os.getenv("GROQ_MODEL", "").strip() or default


def call_groq(api_key: str, system_prompt: str, user_content: str, max_tokens: int = 360) -> str:
    """Call Groq chat completions and return validated raw message text."""
    model = resolve_groq_model(GROQ_MODEL)
    response = requests.post(
        GROQ_API_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.65,
            "max_completion_tokens": max_tokens,
        },
        timeout=HTTP_TIMEOUT,
    )
    response.raise_for_status()
    choice = response.json()["choices"][0]
    content = choice["message"]["content"]
    if not isinstance(content, str) or choice.get("finish_reason") != "stop":
        raise ValueError("Incomplete or non-text Groq response.")
    return content
