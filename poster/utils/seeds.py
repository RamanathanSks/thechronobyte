"""Deterministic per-story seeds so layout/copy choices vary across stories but stay reproducible.
"""
from __future__ import annotations

import hashlib


def story_seed(topic: dict) -> int:
    key = f"{topic.get('published', '')}|{topic.get('source_url', '')}|{topic.get('text', '')}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], 16)


def rotation_seed(topic: dict) -> int:
    """Deterministic per-story hash so formatting varies cleanly across stories/days."""
    key = f"{topic['published']:%Y-%m-%d}|{topic['source_url']}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)
