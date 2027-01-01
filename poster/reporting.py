"""Logging setup, startup config banner, GitHub step summary and safe error formatting.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import requests

from poster.ai.llm import resolve_groq_model
from poster.config import (
    MAX_IG_CAPTION_LENGTH,
    MAX_POST_LENGTH,
    should_check_meta_limits,
)
from poster.publish.media_host import describe_image_host
from poster.publish.meta import is_meta_auth_error, safe_api_error_detail
from poster.utils.text import post_weight

LOGGER = logging.getLogger(__name__)

def configure_logging() -> None:
    """Configure UTC-timestamped console logging for both local runs and GitHub Actions."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S UTC",
    )
    for handler in logging.getLogger().handlers:
        if handler.formatter is not None:
            handler.formatter.converter = time.gmtime


def log_pipeline_config(
    dry_run: str,
    enable_threads: str,
    enable_instagram: str,
    ig_format: str = "carousel",
) -> None:
    """Log non-secret runtime configuration at startup so every run is self-explanatory."""
    threads_creds = bool(os.getenv("THREADS_USER_ID", "").strip() and os.getenv("THREADS_ACCESS_TOKEN", "").strip())
    ig_creds = bool(os.getenv("IG_USER_ID", "").strip() and os.getenv("IG_ACCESS_TOKEN", "").strip())
    gemini_enabled = bool(os.getenv("GEMINI_API_KEY", "").strip())
    groq_enabled = bool(os.getenv("GROQ_API_KEY", "").strip())
    strict_mode = os.getenv("STRICT_SOURCE_MODE", "true").strip().lower() == "true"
    ai_label = (
        "disabled (strict source mode)"
        if strict_mode
        else (
            f"Gemini ({os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')})"
            if gemini_enabled
            else (f"Groq ({resolve_groq_model()})" if groq_enabled else "local viral storyboard (no AI key)")
        )
    )
    raw_fmt = os.getenv("IG_POST_FORMAT", "reel").strip().lower() or "reel"
    fmt_label = f"{ig_format} (reels-only)" if raw_fmt in {"alternate", "auto"} else ig_format
    gh_actions = os.getenv("GITHUB_ACTIONS", "").lower() == "true"
    LOGGER.info(
        "[0/6 Config] mode=%s | Threads=%s (creds=%s) | Instagram=%s (fmt=%s, creds=%s) | "
        "lookback=%sh | meta_guard=%s (min_gap=%sh, caps=T:%s/IG:%s) | AI=%s | renderer=%s | image_host=%s | github_actions=%s",
        "DRY_RUN (preview only)" if dry_run == "true" else "LIVE",
        "ON" if enable_threads == "true" else "OFF",
        "present" if threads_creds else "missing",
        "ON" if enable_instagram == "true" else "OFF",
        fmt_label,
        "present" if ig_creds else "missing",
        os.getenv("MAX_NEWS_AGE_HOURS", "72"),
        "ON" if should_check_meta_limits() else "OFF",
        os.getenv("MIN_POST_INTERVAL_HOURS", "0") or "0",
        os.getenv("MAX_THREADS_POSTS_PER_24H", "meta") or "meta",
        os.getenv("MAX_IG_POSTS_PER_24H", "meta") or "meta",
        ai_label,
        os.getenv("CARD_RENDERER", "auto"),
        describe_image_host(),
        "yes" if gh_actions else "no",
    )


def write_github_step_summary(
    *,
    dry_run: bool,
    elapsed_s: float,
    topic: dict | None,
    threads_status: str,
    ig_status: str,
    posts: list[str],
    ig_caption: str,
) -> None:
    """Append a structured Markdown run summary to $GITHUB_STEP_SUMMARY when available."""
    summary_path = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_path:
        return
    lines = [
        f"## Chrono Byte Daily Run ({'DRY RUN' if dry_run else 'LIVE'})",
        "",
        f"- **Duration:** `{elapsed_s:.2f}s`",
        f"- **Threads:** {threads_status}",
        f"- **Instagram:** {ig_status}",
    ]
    if topic is not None:
        lines.extend([
            f"- **Story:** [{topic['source']}] {topic['text']}",
            f"- **Published:** `{topic['published'].isoformat()}` | **Tag:** `{topic.get('topic_tag', '')}`",
            f"- **Source URL:** {topic['source_url']}",
        ])
        if topic.get("verification"):
            evidence = topic["verification"]
            lines.extend([
                f"- **Source checked (UTC):** `{evidence['checked_at']}`",
                f"- **Page SHA256:** `{evidence['sha256']}`",
                f"- **Date basis:** {evidence['publication_date_basis']}",
                f"- **Source images downloaded:** `{topic.get('downloaded_image_count', 0)}`",
                "- **Check scope:** Original publisher, matching headline, freshness and source wording. Publisher claims are attributed, not independently proven.",
            ])
        for price in topic.get("price_evidence", []):
            lines.append(f"- **Price context:** {price['market']} / {price['currency']} / {price['basis']} / published {topic['published']:%Y-%m-%d}; not a live retail quote.")
    if posts:
        lines.extend(["", "### Threads Preview", ""])
        for idx, part in enumerate(posts, start=1):
            lines.extend([f"**Part {idx}/{len(posts)}** ({post_weight(part)}/{MAX_POST_LENGTH} weight):", "", "```text", part, "```", ""])
    if ig_caption:
        lines.extend([
            "",
            f"### Instagram Caption ({len(ig_caption)}/{MAX_IG_CAPTION_LENGTH} chars)",
            "",
            "```text",
            ig_caption,
            "```",
            "",
        ])
    try:
        with Path(summary_path).open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError as error:
        LOGGER.warning("Could not write GITHUB_STEP_SUMMARY (%s).", type(error).__name__)


def emit_github_annotation(level: str, message: str) -> None:
    """Emit a GitHub Actions workflow annotation (::error:: / ::warning::) when running in CI."""
    if os.getenv("GITHUB_ACTIONS", "").lower() != "true":
        return
    clean_level = level.strip().lower()
    if clean_level not in {"error", "warning", "notice"}:
        clean_level = "warning"
    safe_msg = " ".join(str(message).splitlines()).strip()
    if safe_msg:
        print(f"::{clean_level}::{safe_msg}", flush=True)


def format_runtime_error(error: Exception) -> str:
    """Format HTTP/network/validation errors cleanly without leaking any tokens or keys."""
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else "unknown"
        detail = safe_api_error_detail(
            error,
            os.getenv("THREADS_ACCESS_TOKEN", "").strip(),
            os.getenv("IG_ACCESS_TOKEN", "").strip(),
            os.getenv("IMGBB_API_KEY", "").strip(),
            os.getenv("GITHUB_TOKEN", "").strip(),
            os.getenv("GEMINI_API_KEY", "").strip(),
            os.getenv("GROQ_API_KEY", "").strip(),
        )
        suffix = f" ({detail})" if detail else ""
        if is_meta_auth_error(error):
            return (
                f"Meta/API HTTP error (status {status}){suffix}. Access token expired or invalid — "
                "refresh locally with --refresh-token / --refresh-ig-token and update GitHub Secrets."
            )
        return (
            f"Meta/API HTTP error (status {status}){suffix}. Check token validity, "
            "permissions, and tester status."
        )
    if isinstance(error, requests.RequestException):
        return f"API/network request failed ({type(error).__name__})."
    return str(error)
