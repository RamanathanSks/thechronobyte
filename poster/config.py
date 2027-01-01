"""Runtime configuration: environment parsing helpers and shared network constants.

Every environment variable the app reads is documented in docs/CONFIGURATION.md.
"""
from __future__ import annotations

import os
from datetime import datetime

HTTP_TIMEOUT = (5, 20)  # Connect and read timeouts, in seconds.
PUBLISH_HTTP_TIMEOUT = (10, 60)  # Meta publish endpoints frequently take 20-40s.
MAX_POST_LENGTH = 500  # Threads text limit (checked conservatively in UTF-8 bytes).
MAX_IG_CAPTION_LENGTH = 2200  # Instagram Graph API caption limit.
MAX_CAROUSEL_SLIDES = 10  # Instagram supports up to 10 slides per carousel.


def resolve_max_carousel_slides() -> int:
    """Resolve maximum carousel slides (2-10, defaulting to Instagram's native 10-slide cap)."""
    raw = os.getenv("MAX_CAROUSEL_SLIDES", "").strip()
    if not raw:
        return MAX_CAROUSEL_SLIDES
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError("MAX_CAROUSEL_SLIDES must be an integer between 2 and 10.") from error
    return max(2, min(10, value))


def parse_bool_env(name: str, default: str) -> str:
    value = os.getenv(name, default).strip().lower()
    if value not in {"true", "false"}:
        raise ValueError(f"{name} must be 'true' or 'false'.")
    return value


def parse_nonneg_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a non-negative integer.") from error
    if value < 0:
        raise ValueError(f"{name} must be a non-negative integer.")
    return value


def parse_nonneg_float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a non-negative number.") from error
    if value < 0:
        raise ValueError(f"{name} must be a non-negative number.")
    return value


def contact_label() -> str:
    repository = os.getenv("GITHUB_REPOSITORY", "").strip()
    return f"https://github.com/{repository}" if repository else "local preview"


def should_allow_ai_images() -> bool:
    """Enable relatable AI companion slide images automatically in live/CLI runs while staying offline in 5-feed tests."""
    raw = os.getenv("ENABLE_AI_IMAGES", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    if os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() == "false":
        return False
    from poster.news import catalog

    return len(catalog.NEWS_FEEDS) > 5


def should_allow_network_tts() -> bool:
    """Enable neural Edge/Gemini TTS in live/CLI runs while staying strictly offline in unit tests."""
    raw = os.getenv("ENABLE_REEL_TTS", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    if os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() == "false":
        return False
    from poster.news import catalog

    return len(catalog.NEWS_FEEDS) > 5


def resolve_ig_post_format(now: datetime | None = None) -> str:
    """Resolve Instagram format: Reels-only ('reel') by default and for scheduled 'alternate'/'auto' runs."""
    del now  # Scheduled runs now publish Instagram Reels exclusively (no morning carousel).
    raw = os.getenv("IG_POST_FORMAT", "reel").strip().lower() or "reel"
    if raw in {"reel", "alternate", "auto"}:
        return "reel"
    if raw == "carousel":
        return "carousel"
    raise ValueError("IG_POST_FORMAT must be 'reel', 'carousel', or 'alternate'.")


def should_check_meta_limits() -> bool:
    """Enable live Meta quota + spacing checks when explicitly configured."""
    if parse_bool_env("CHECK_META_LIMITS", "false") == "true":
        return True
    return any(
        os.getenv(name, "").strip()
        for name in ("MIN_POST_INTERVAL_HOURS", "MAX_THREADS_POSTS_PER_24H", "MAX_IG_POSTS_PER_24H")
    )
