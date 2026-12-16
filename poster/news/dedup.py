"""Avoid reposting: compare candidates with recently published posts and rank verified stories.
"""
from __future__ import annotations

import re
from datetime import timedelta

from poster.news.trends import ENTITY_STOPWORDS

_DEDUP_STOPWORDS = ENTITY_STOPWORDS | frozenset({
    "ai", "tech", "app", "apps", "rumor", "rumors", "rumoured", "rumored", "leak", "leaks",
    "leaked", "reportedly", "according", "story", "details", "shared", "full", "read",
    "would", "should", "have", "has", "are", "was", "were", "been", "being", "its", "not",
    "but", "out", "all", "can", "get", "getting", "one", "two", "make", "making", "year",
    "years", "like", "than", "then", "also", "very", "much", "some", "such", "only", "back",
    "feature", "confirm", "confirms", "confirmed", "unconfirmed", "via", "breaking", "scoop",
})


def _story_keywords(text: str) -> set[str]:
    """Extract distinctive lowercase headline tokens for cross-outlet deduplication."""
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    return {
        tok
        for tok in tokens
        if tok not in _DEDUP_STOPWORDS and (len(tok) >= 3 or any(ch.isdigit() for ch in tok))
    }


def is_duplicate_story(title: str, recent_texts: list[str]) -> bool:
    """Detect both exact headline reposts and same-story coverage from another outlet."""
    title_low = title.lower().strip()
    if not title_low or not recent_texts:
        return False
    cand_kw = _story_keywords(title_low)
    for prev in recent_texts:
        if title_low in prev:
            return True
        if len(cand_kw) < 3:
            continue
        first_line = prev.splitlines()[0] if prev else ""
        prev_kw = _story_keywords(first_line)
        if len(prev_kw) < 3:
            continue
        overlap = cand_kw & prev_kw
        if (
            len(overlap) >= 3
            and len(overlap) / min(len(cand_kw), len(prev_kw)) >= 0.55
            and len(overlap) / len(cand_kw) >= 0.50
        ):
            return True
    return False


def extract_last_posted_source(recent_texts: list[str], known_sources: set[str]) -> str | None:
    """Identify the publisher of the most recent Threads story for morning/evening variety."""
    if not recent_texts or not known_sources:
        return None
    ordered_sources = sorted(known_sources, key=len, reverse=True)
    for prev in recent_texts[:3]:
        first_line = prev.splitlines()[0] if prev else ""
        for src in ordered_sources:
            if re.search(rf"(?<!\w){re.escape(src.lower())}(?!\w)", first_line):
                return src.lower()
    return None


def is_better_verified_story(candidate: dict, current: dict | None, last_source: str | None) -> bool:
    """Rank verified stories by freshness while preferring publisher variety over back-to-back repeats."""
    if current is None:
        return True
    if last_source:
        cand_same = candidate["source"].lower() == last_source
        curr_same = current["source"].lower() == last_source
        if curr_same and not cand_same and (current["published"] - candidate["published"]) <= timedelta(hours=12):
            return True
        if cand_same and not curr_same and (candidate["published"] - current["published"]) <= timedelta(hours=12):
            return False
    return candidate["published"] > current["published"]
