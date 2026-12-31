"""Optional Google AI Studio generative AI B-roll video clip helper (Gemini Omni 1.2 Flash).

Disabled by default (ENABLE_AI_VIDEO_BROLL=false) so free-tier GEMINI_API_KEY
deployments remain $0/month. When enabled on a paid Google AI Studio key,
generates a crisp 9:16 vertical MP4 B-roll hook clip via ``gemini-omni-1.2-flash``
on the Interactions API, falling back gracefully to HyperFrames motion imagery
whenever unavailable.
"""
from __future__ import annotations

import base64
import logging
import os
from pathlib import Path
from typing import Any

import requests

from poster.ai.images import GEMINI_INTERACTIONS_URL
from poster.utils.text import HIGHLIGHT_ENTITY_RE, clean_line, shorten_clean

LOGGER = logging.getLogger(__name__)

DEFAULT_GEMINI_VIDEO_MODEL = "gemini-omni-1.2-flash"
AI_VIDEO_HTTP_TIMEOUT = (15, 240)


def should_enable_ai_video_broll() -> bool:
    """Return True only when ENABLE_AI_VIDEO_BROLL=true and a GEMINI_API_KEY is configured."""
    if os.getenv("ENABLE_AI_VIDEO_BROLL", "false").strip().lower() != "true":
        return False
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def build_reel_broll_prompt(topic: dict[str, Any]) -> str:
    """Build a crisp 9:16 vertical visual hook prompt (no dialogue, no text) for Omni Flash."""
    headline = clean_line(topic.get("text", "")).replace("==", "")
    entities = [m.group(0).strip() for m in HIGHLIGHT_ENTITY_RE.finditer(headline)]
    subject = ", ".join(dict.fromkeys(entities[:2])) or str(topic.get("topic_tag") or topic.get("source") or "modern technology")
    focus = shorten_clean(headline, 110)
    return (
        f"Vertical 9:16 cinematic tech B-roll showcasing {subject}: {focus}. "
        "Single continuous smooth camera push-in, dramatic rim lighting, sleek dark studio aesthetics, "
        "high contrast shallow depth of field. No text, no words, no logos, no dialogue, no subtitles."
    )


def _extract_interaction_video_b64(payload: dict[str, Any]) -> str | None:
    steps = payload.get("steps")
    if isinstance(steps, list):
        for step in reversed(steps):
            if not isinstance(step, dict):
                continue
            for item in reversed(step.get("content") or []):
                if isinstance(item, dict) and item.get("type") == "video" and isinstance(item.get("data"), str) and item["data"]:
                    return item["data"]
    return None


def generate_ai_broll_clip(
    topic: dict[str, Any],
    out_mp4: str | Path,
    *,
    duration_seconds: int = 5,
    resolution: str = "720p",
) -> Path | None:
    """Generate a short 9:16 vertical B-roll clip via Google AI Studio (gemini-omni-1.2-flash).

    Returns the written MP4 Path on success, or None if disabled/unavailable on the current key tier.
    """
    if not should_enable_ai_video_broll():
        return None

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_VIDEO_MODEL", "").strip() or DEFAULT_GEMINI_VIDEO_MODEL
    prompt = build_reel_broll_prompt(topic)
    clamped_dur = max(3, min(15, int(duration_seconds)))
    res = resolution if resolution in {"360p", "720p", "1080p", "4k"} else "720p"

    try:
        resp = requests.post(
            GEMINI_INTERACTIONS_URL,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
                "Api-Revision": "2026-05-20",
            },
            json={
                "model": model,
                "input": [{"type": "text", "text": prompt}],
                "response_modalities": ["video"],
                "response_format": {
                    "type": "video",
                    "aspect_ratio": "9:16",
                    "resolution": res,
                    "duration_seconds": clamped_dur,
                },
            },
            timeout=AI_VIDEO_HTTP_TIMEOUT,
        )
        if resp.status_code in {400, 403, 404, 429}:
            LOGGER.info(
                "[AI Video] Gemini video model '%s' unavailable on current tier (HTTP %s); keeping HyperFrames motion visuals.",
                model,
                resp.status_code,
            )
            return None
        resp.raise_for_status()
        b64_video = _extract_interaction_video_b64(resp.json())
        if not b64_video:
            LOGGER.info("[AI Video] Model '%s' returned no inline video data; skipping B-roll clip.", model)
            return None
        raw = base64.b64decode(b64_video)
        if len(raw) < 1024:
            return None
        target = Path(out_mp4)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        LOGGER.info("[AI Video] Generated %ds %s 9:16 B-roll clip via %s (%d KB).", clamped_dur, res, model, len(raw) // 1024)
        return target
    except Exception as error:
        LOGGER.info("[AI Video] B-roll generation skipped (%s); falling back cleanly.", type(error).__name__)
        return None
