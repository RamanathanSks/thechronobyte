"""Turn verified article paragraphs into clean context blocks and crisp fact points.
"""
from __future__ import annotations

import re

from poster.news.topics import pick_topic_tag
from poster.news.trends import ENTITY_STOPWORDS
from poster.utils.text import shorten

_PR_FLUFF_PATTERN = re.compile(
    r"\b(a global leader in|reinforces (?:our|its) commitment|as part of (?:our|its) vision|"
    r"we are (?:thrilled|excited|proud) to announce|for more information,? visit|"
    r"continues to innovate|stay tuned for more)\b",
    re.I,
)


_HIGH_SIGNAL_FACT_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?(?:x|%|gb|tb|hz|fps|mah|nm|w|m|b|k)?|launch(?:es|ing)?|available|"
    r"ships?|starting|supports?|introduces?|adds?|features?|leaks?|rumou?red|ps5|ps6|"
    r"xbox|switch|iphone|galaxy|pixel|android|ios|rtx|ryzen|snapdragon|blackwell|rubin)\b",
    re.I,
)


def _trim_incomplete_tail(text: str) -> str:
    """Drop trailing truncated RSS words when a summary was cut mid-sentence."""
    text = re.sub(r"\s*(?:\[\u2026\]|\[\.\.\.\]|…)$", "", text.strip())
    if text and text[-1] not in ".!?\"'”’":
        for sep in (". ", "! ", "? "):
            idx = text.rfind(sep)
            if idx >= max(40, len(text) // 2):
                return text[: idx + 1].strip()
    return text


def _collect_context_blocks(topic: dict) -> list[str]:
    """Collect deduplicated article paragraphs + RSS summary without overlap."""
    title_low = topic["text"].lower()
    blocks: list[str] = []
    raw_summary = _trim_incomplete_tail(topic.get("summary") or "")
    # Prefer complete article <p>/<li> blocks first, then RSS <content:encoded> blocks, then RSS summary.
    candidates = (
        list(topic.get("paragraphs") or [])
        + list(topic.get("content_blocks") or [])
        + ([raw_summary] if raw_summary else [])
    )
    if topic.get("verification"):
        # Verified article paragraphs only: RSS blurbs may be stale or truncated.
        candidates = list(topic.get("paragraphs") or [])
    for candidate in candidates:
        cleaned = candidate.strip()
        if not cleaned or len(cleaned) < 25:
            continue
        low = cleaned.lower()
        if low == title_low:
            continue
        joined_low = " ".join(blocks).lower()
        if low in joined_low or low[:60] in joined_low:
            continue
        if any(existing.lower() in low or existing.lower()[:60] == low[:60] for existing in blocks):
            # Replace shorter existing block if the new block is a fuller version.
            for idx, existing in enumerate(blocks):
                if existing.lower() in low or existing.lower()[:60] == low[:60]:
                    if len(cleaned) > len(existing):
                        blocks[idx] = cleaned
                    break
            continue
        blocks.append(cleaned)
    return blocks


def _prepare_context_blocks(topic: dict) -> list[str]:
    """Collect context blocks and strip any leading headline echo from block 0."""
    blocks = _collect_context_blocks(topic)
    title = topic["text"].strip()
    if blocks and blocks[0].lower().startswith(title.lower()) and len(blocks[0]) > len(title) + 20:
        first_detail = blocks[0][len(title):].lstrip(" ,:—-")
        if first_detail:
            blocks[0] = first_detail[0].upper() + first_detail[1:]
    return blocks


def extract_crisp_points(topic: dict, max_points: int = 7) -> list[str]:
    """Turn long article paragraphs into sharp, scannable, non-fluff fact points without cutting off context."""
    blocks = _prepare_context_blocks(topic)
    if not blocks:
        return []
    # When blocks are already concise (<= 4 blocks, all <= 260 chars), keep them crisp in order.
    if len(blocks) <= 4 and all(len(b) <= 260 for b in blocks):
        return blocks[:max_points]

    title_words = {w for w in re.findall(r"[a-z0-9]{3,}", topic.get("text", "").lower()) if w not in ENTITY_STOPWORDS}
    scored: list[tuple[float, int, str]] = []
    seen: set[str] = set()
    idx = 0
    for block in blocks:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", block) if len(s.strip()) >= 32]
        if not sentences:
            sentences = [block]
        for sent in sentences:
            low = sent.lower()
            if low[:55] in seen:
                continue
            seen.add(low[:55])
            score = 1.0
            if 50 <= len(sent) <= 210:
                score += 1.2
            elif len(sent) > 260:
                score -= 0.6
            if _HIGH_SIGNAL_FACT_PATTERN.search(sent):
                score += 1.2
            if title_words:
                overlap = sum(1 for w in title_words if w in low)
                score += min(2.0, overlap * 0.7)
            if _PR_FLUFF_PATTERN.search(sent):
                score -= 2.2
            # Boost early story paragraphs so the lede stays grounded in the actual article.
            if idx < 3:
                score += 1.0
            scored.append((score, idx, shorten(sent, 240)))
            idx += 1

    top = sorted(scored, key=lambda item: (-item[0], item[1]))[:max_points]
    top.sort(key=lambda item: item[1])  # Preserve chronological article flow.
    return [text for _, _, text in top]


def story_source_material(topic: dict, max_context_chars: int = 1600) -> str:
    """Format sanitized RSS/article details as data for LLM prompts."""
    blocks = _collect_context_blocks(topic)
    context_text = "\n\n".join(blocks)[:max_context_chars]
    return (
        f"Source: {topic['source']}\n"
        f"Topic: {topic.get('topic_tag') or pick_topic_tag(topic)}\n"
        f"Headline: {topic['text']}\n"
        f"Details:\n{context_text}"
    )
