"""Command-line interface for Chrono Byte daily news publishing.

Usage:
    python -m poster                         # Daily cycle (DRY_RUN=true by default)
    python -m poster --save-card out.jpg     # Save carousel slides + caption locally
    python -m poster --save-reel out.mp4     # Save 45s Reel MP4 + cover + caption locally
    python -m poster --refresh-token         # Renew long-lived Threads token (local only)
    python -m poster --refresh-ig-token      # Renew long-lived Instagram token (local only)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path

import requests

from poster.pipeline import run_daily, save_card, save_reel
from poster.publish.instagram import refresh_instagram_token
from poster.publish.threads import refresh_threads_token
from poster.reporting import configure_logging, format_runtime_error

LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poster",
        description="Chrono Byte — automated tech, gaming & space news publisher for Threads and Instagram.",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--refresh-token",
        action="store_true",
        help="Renew the long-lived Threads access token (local only; refused in CI).",
    )
    actions.add_argument(
        "--refresh-ig-token",
        action="store_true",
        help="Renew the long-lived Instagram access token (local only; refused in CI).",
    )
    actions.add_argument(
        "--save-card",
        metavar="PATH",
        type=Path,
        help="Render today's carousel slides and caption to PATH without publishing.",
    )
    actions.add_argument(
        "--save-reel",
        metavar="PATH",
        type=Path,
        help="Render today's 45s Reel MP4, cover JPEG, and caption to PATH without publishing.",
    )
    parser.add_argument(
        "--source",
        choices=(
            "all",
            "feeds",
            "github-top-repos",
            "huggingface-top-models",
            "arxiv",
            "steam-charts",
            "product-hunt",
            "hacker-news",
            "cisa-security",
            "spaceflight",
        ),
        default=None,
        help="Override news source mode (all, feeds, github-top-repos, huggingface-top-models, arxiv, steam-charts, product-hunt, hacker-news, cisa-security, or spaceflight).",
    )
    return parser


def _refresh_token(*, instagram: bool) -> int:
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        raise ValueError("Refusing to print refreshed token in GitHub Actions logs; run locally.")
    if instagram:
        refreshed = refresh_instagram_token(os.getenv("IG_ACCESS_TOKEN", ""))
    else:
        refreshed = refresh_threads_token(os.getenv("THREADS_ACCESS_TOKEN", ""))
    expires_in = refreshed.get("expires_in", "unknown")
    print(f"Refreshed token (expires_in={expires_in}s):\n{refreshed['access_token']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for both ``python -m poster`` and ``post_daily.py``."""
    configure_logging()
    started = time.monotonic()
    raw_args = argv if argv is not None else sys.argv[1:]

    try:
        args = build_parser().parse_args(raw_args)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1

    if args.source:
        os.environ["NEWS_SOURCE_MODE"] = args.source.replace("-", "_")

    try:
        if args.refresh_token or args.refresh_ig_token:
            return _refresh_token(instagram=args.refresh_ig_token)
        if args.save_card is not None:
            return save_card(args.save_card, started)
        if args.save_reel is not None:
            return save_reel(args.save_reel, started)
        return run_daily(started)
    except requests.HTTPError as error:
        LOGGER.error("%s", format_runtime_error(error))
    except requests.RequestException:
        LOGGER.error("API/network request failed. Check Meta apps before retrying.")
    except ValueError as error:
        LOGGER.error("%s", error)
    return 1
