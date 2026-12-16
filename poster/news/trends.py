"""Trend signals: Google Trends, cross-feed entity frequency and trending topic tags.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import requests

from poster.news.topics import pick_topic_tag
from poster.utils.text import clean_text

GOOGLE_TRENDS_RSS = "https://trends.google.com/trending/rss?geo={geo}"


def fetch_google_trends(geos: tuple[str, ...] = ("US", "IN"), contact: str = "local preview") -> list[str]:
    """Best-effort fetch of live Google Trends daily RSS topics (free, zero API keys)."""
    terms: list[str] = []
    seen: set[str] = set()
    for geo in geos:
        url = GOOGLE_TRENDS_RSS.format(geo=geo)
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": f"DailyTechNewsBot/1.0 ({contact})"},
                timeout=(3, 5),
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for item in root.findall("./channel/item"):
                raw = (item.findtext("title") or "").strip()
                norm = " ".join(raw.split())
                if norm and norm.lower() not in seen:
                    seen.add(norm.lower())
                    terms.append(norm)
        except (requests.RequestException, ET.ParseError, ValueError):
            continue
    return terms


ENTITY_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "into", "over", "after", "before", "about",
    "that", "this", "these", "those", "here", "what", "when", "where", "your", "their",
    "more", "most", "just", "now", "today", "new", "next", "first", "latest", "best",
    "how", "why", "will", "could", "might", "may", "comes", "coming", "update", "report",
    "reports", "says", "announces", "announced", "launches", "launched", "introducing",
    "official", "news", "video", "game", "games", "version", "release", "features",
    "support", "india", "global", "world", "ways", "watch", "together", "makes",
    "pro", "max", "ultra", "plus", "air", "mini", "lite", "edition", "series", "model",
    "leaves", "gives", "takes", "gets", "hits", "drops", "shows", "brings", "sets",
    "adds", "runs", "goes", "keeps", "holds", "wants", "needs", "faces", "wins", "loses",
    "production", "delay", "delays", "little", "time", "still", "even", "big", "huge",
})


_KNOWN_ENTITY_RE = re.compile(
    r"\b(?:PlayStation\s*\d?|PS[456]|Xbox(?:\s+Series\s+[XS])?|Nintendo\s+Switch\s*\d?|"
    r"Steam\s+Deck|GTA\s*(?:VI|6)|iPhone\s*\d+\s*(?:Pro|Max|Air|Ultra)?|"
    r"Apple\s+Watch(?:\s+Ultra\s*\d*|\s+Series\s*\d*)?|"
    r"Galaxy\s*(?:Watch|Ring|Buds|S|Z\s*Fold|Z\s*Flip|Tab)\s*\d*\s*(?:Ultra|FE|Plus|Classic)?|"
    r"Pixel\s*(?:Watch\s*\d*|\d+\s*(?:Pro|Fold|a)?)|iOS\s*\d+|Android\s*\d+|macOS|Windows\s*\d+|"
    r"RTX\s*\d{4}\s*(?:Ti|Super)?|GeForce\s+NOW|Radeon\s+RX\s*\d+|Ryzen\s*\d+|"
    r"Snapdragon\s*\d+(?:\s*Elite|\s*Gen\s*\d)?|ChatGPT|GPT-\d\w*|Claude\s*\d*(?:\.\d)?|"
    r"Gemini\s*\d*(?:\.\d)?|Apple\s+Vision\s+Pro|Starship|Artemis|Blackwell|Rubin)\b",
    re.I,
)


def extract_cross_feed_trends(stories: dict[str, dict]) -> list[str]:
    """Identify recurring hot entities/topics appearing across 2+ distinct publishers right now."""
    entity_sources: dict[str, set[str]] = {}
    display_form: dict[str, str] = {}
    for story in stories.values():
        title = story.get("text", "")
        src = story.get("source", "")
        hits = [m.group(0).strip() for m in _KNOWN_ENTITY_RE.finditer(title)]
        hits += re.findall(r"\b[A-Z][a-zA-Z0-9]+(?:\s+[A-Z0-9][a-zA-Z0-9]+){0,1}\b", title)
        for term in hits:
            clean = " ".join(term.split())
            low = clean.lower()
            if len(clean) < 3 or low in ENTITY_STOPWORDS or all(w in ENTITY_STOPWORDS for w in low.split()):
                continue
            entity_sources.setdefault(low, set()).add(src)
            display_form.setdefault(low, clean)
    ranked = sorted(
        ((len(srcs), display_form[k]) for k, srcs in entity_sources.items() if len(srcs) >= 2),
        key=lambda pair: (-pair[0], -len(pair[1]), pair[1]),
    )
    return [term for _, term in ranked[:25]]


def extract_story_entities(topic: dict, max_entities: int = 4) -> list[str]:
    """Extract clean named tech/game/product entities from a story title for trend matching & hashtags."""
    title = clean_text(topic.get("text", ""))
    found: list[str] = []
    seen: set[str] = set()
    for match in _KNOWN_ENTITY_RE.finditer(title):
        term = " ".join(match.group(0).split())
        if term.lower() not in seen:
            seen.add(term.lower())
            found.append(term)
    for match in re.finditer(r"\b[A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+)?\b", title):
        kept_words = [w for w in match.group(0).split() if len(w) >= 3 and w.lower() not in ENTITY_STOPWORDS]
        if not kept_words:
            continue
        term = " ".join(kept_words)
        if any(term.lower() in existing.lower() for existing in found):
            continue
        if term.lower() not in seen:
            seen.add(term.lower())
            found.append(term)
        if len(found) >= max_entities:
            break
    return found[:max_entities]


def resolve_trending_topic_tag(topic: dict, trending_terms: list[str]) -> tuple[str, list[str]]:
    """Match live Google Trends + cross-feed buzz to this story for Threads topic_tag & IG hashtags."""
    title_low = str(topic.get("text", "")).lower()
    haystack = f"{title_low} {' '.join((topic.get('paragraphs') or [])[:2]).lower()}"
    matched_trends: list[str] = []
    title_matched_trends: list[str] = []
    seen: set[str] = set()
    for term in trending_terms:
        clean = re.sub(r"[.&]+", "", " ".join(term.split())).strip()
        low = clean.lower()
        if len(clean) < 3 or low in seen or low in ENTITY_STOPWORDS:
            continue
        pat = rf"(?<!\w){re.escape(low)}(?!\w)"
        if re.search(pat, haystack):
            seen.add(low)
            matched_trends.append(clean)
            if re.search(pat, title_low):
                title_matched_trends.append(clean)

    base_tag = pick_topic_tag(topic)
    if title_matched_trends:
        # Only override the primary cover/Threads topic_tag when the trending phrase is in the headline itself.
        chosen = title_matched_trends[0][:50]
    else:
        known_hit = _KNOWN_ENTITY_RE.search(topic.get("text", ""))
        chosen = re.sub(r"[.&]+", "", known_hit.group(0)).strip()[:50] if known_hit else base_tag
    return chosen or base_tag, matched_trends[:5]
