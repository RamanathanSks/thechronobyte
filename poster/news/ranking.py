"""Social-trend and people-interest ranking engine (0-100 composite score).

Combines live public demand signals — Google Trends RSS, Reddit hot discussions,
Hacker News front-page velocity, cross-outlet consensus across our 76 feeds,
native API momentum (GitHub stars/day, HF trending, Steam players, CISA KEV),
freshness decay, and publisher/category rotation — so Chrono Byte always picks
the highest-interest story rather than just the newest timestamp.
"""
from __future__ import annotations

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import requests

from poster.news.topics import story_category_key
from poster.news.trends import (
    _KNOWN_ENTITY_RE,
    ENTITY_STOPWORDS,
    extract_story_entities,
    fetch_google_trends,
)

LOGGER = logging.getLogger(__name__)

REDDIT_HOT_SUBREDDITS: tuple[str, ...] = (
    "technology",
    "LocalLLaMA",
    "gaming",
    "movies",
    "cscareerquestions",
)

_HIGH_INTEREST_HOOK_RE = re.compile(
    r"\b(?:official\s+trailer|teaser\s+trailer|release\s+date|launches?|unveils?|announces?|"
    r"open[- ]source|free\s+to\s+play|benchmark|leak(?:ed|s)?|rumou?r(?:ed|s)?|zero[- ]day|"
    r"actively\s+exploited|record[- ]breaking|breakthrough|layoffs?|hiring|salary|price|pricing|"
    r"world['’]s\s+first|major\s+update|now\s+available)\b",
    re.I,
)

# 2026 viral shareability signals: mass-consumer topics & debate/curiosity triggers people DM to friends.
_MASS_APPEAL_BRAND_RE = re.compile(
    r"\b(?:chatgpt|openai|claude|gemini|deepseek|llama|iphone|ios|android|pixel|samsung|galaxy|"
    r"apple|nvidia|rtx|gta|playstation|ps5|ps6|xbox|nintendo|switch\s*2|steam|netflix|youtube|"
    r"instagram|tiktok|whatsapp|spacex|starship|nasa|tesla|humanoid|robot|meta|microsoft|google)\b",
    re.I,
)

_VIRAL_TENSION_RE = re.compile(
    r"\b(?:vs\.?|versus|beats?|replaces?|kills?|dethrones?|free\s+(?:tool|model|app|update|ai|alternative)|"
    r"ban(?:s|ned)?|shut(?:s|ting)?\s+down|warns?|exposed|secret|hidden|surpris(?:e|ing)|"
    r"price\s+(?:drop|cut|hike)|cheaper\s+than|faster\s+than|first\s+ever|quietly|controversy|backlash)\b",
    re.I,
)

_DRY_B2B_RE = re.compile(
    r"\b(?:quarterly\s+earnings|q[1-4]\s+results|board\s+of\s+directors|appoints?\s+(?:new\s+)?(?:cfo|coo|vp)|"
    r"enterprise\s+compliance|b2b\s+saas|series\s+[a-d]\s+funding|strategic\s+partnership\s+for\s+enterprise|"
    r"annual\s+shareholder|fiscal\s+year|sec\s+filing)\b",
    re.I,
)

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gaming": ("game", "gaming", "xbox", "playstation", "ps5", "nintendo", "steam", "gta", "ign", "vgc"),
    "mobile": ("iphone", "galaxy", "pixel", "android", "ios", "smartphone", "mobile"),
    "space": ("nasa", "isro", "space", "rocket", "starship", "artemis", "spacex", "orbit"),
    "film": ("movie", "film", "trailer", "box office", "netflix", "streaming", "series", "variety", "hollywood"),
    "careers": ("career", "layoff", "hiring", "salary", "engineer", "developer job", "pragmatic engineer", "levels.fyi"),
    "security": ("cve-", "zero-day", "vulnerability", "cisa", "ransomware", "breach", "exploit"),
    "ai": ("ai", "openai", "chatgpt", "gemini", "claude", "llm", "hugging face", "arxiv", "mistral", "cohere"),
}


def should_enable_trend_ranking(feeds_count: int) -> bool:
    """Enable 0-100 social-trend ranking automatically in live runs while keeping 5-feed tests deterministic."""
    raw = os.getenv("ENABLE_TREND_RANKING", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    return feeds_count > 5


def should_fetch_social_signals(feeds_count: int) -> bool:
    """Fetch public Reddit + HN social velocity signals in live runs (offline in <=5-feed unit tests)."""
    raw = os.getenv("ENABLE_SOCIAL_TRENDS", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    return feeds_count > 5


def _extract_terms_from_title(title: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for m in _KNOWN_ENTITY_RE.finditer(title):
        clean = " ".join(m.group(0).split())
        low = clean.lower()
        if len(clean) >= 3 and low not in seen and low not in ENTITY_STOPWORDS:
            seen.add(low)
            terms.append(clean)
    for m in re.finditer(r"\b[A-Z][a-zA-Z0-9]+(?:\s+[A-Z0-9][a-zA-Z0-9]+)?\b", title):
        words = [w for w in m.group(0).split() if len(w) >= 3 and w.lower() not in ENTITY_STOPWORDS]
        if not words:
            continue
        clean = " ".join(words)
        low = clean.lower()
        if low not in seen and low not in ENTITY_STOPWORDS:
            seen.add(low)
            terms.append(clean)
    return terms


def _fetch_single_subreddit_terms(subreddit: str, contact: str) -> dict[str, float]:
    """Fetch hot post entities from one public Reddit JSON feed weighted by upvotes & comments."""
    url = f"https://www.reddit.com/r/{subreddit}/hot.json?limit=15"
    scores: dict[str, float] = {}
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": f"TheChronoByte/1.0 ({contact})"},
            timeout=(3, 5),
        )
        resp.raise_for_status()
        children = ((resp.json() or {}).get("data") or {}).get("children") or []
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return scores

    for child in children[:15]:
        data = child.get("data") if isinstance(child, dict) else None
        if not isinstance(data, dict) or data.get("stickied"):
            continue
        title = str(data.get("title") or "").strip()
        if not title:
            continue
        ups = max(0, int(data.get("ups") or data.get("score") or 0))
        comments = max(0, int(data.get("num_comments") or 0))
        engagement = ups + comments * 2.5
        weight = min(1.0, engagement / 2500.0)
        if weight < 0.12:
            continue
        for term in _extract_terms_from_title(title):
            low = term.lower()
            scores[low] = max(scores.get(low, 0.0), round(weight, 3))
    return scores


def fetch_reddit_trend_terms(
    subreddits: tuple[str, ...] = REDDIT_HOT_SUBREDDITS,
    contact: str = "local preview",
) -> dict[str, float]:
    """Collect weighted hot-topic terms across tech/AI/gaming/film/career subreddits."""
    merged: dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=min(5, max(1, len(subreddits)))) as pool:
        for sub_scores in pool.map(lambda s: _fetch_single_subreddit_terms(s, contact), subreddits):
            for term, weight in sub_scores.items():
                merged[term] = max(merged.get(term, 0.0), weight)
    return merged


def fetch_hn_trend_terms(contact: str = "local preview", limit: int = 12) -> dict[str, float]:
    """Collect weighted hot-topic terms from Hacker News front-page stories."""
    merged: dict[str, float] = {}
    headers = {"User-Agent": f"TheChronoByte/1.0 ({contact})"}
    try:
        resp = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json", headers=headers, timeout=(3, 5))
        resp.raise_for_status()
        ids = (resp.json() or [])[:limit]
    except (requests.RequestException, ValueError, TypeError):
        return merged

    def _load_item(item_id: int) -> dict[str, Any] | None:
        try:
            r = requests.get(
                f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json",
                headers=headers,
                timeout=(3, 4),
            )
            r.raise_for_status()
            data = r.json()
            return data if isinstance(data, dict) else None
        except (requests.RequestException, ValueError, TypeError):
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for item in pool.map(_load_item, ids):
            if not item:
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            pts = max(0, int(item.get("score") or 0))
            comments = max(0, int(item.get("descendants") or 0))
            weight = min(1.0, (pts + comments * 1.5) / 600.0)
            if weight < 0.15:
                continue
            for term in _extract_terms_from_title(title):
                low = term.lower()
                merged[low] = max(merged.get(low, 0.0), round(weight, 3))
    return merged


def build_cross_feed_consensus(stories: dict[str, dict]) -> dict[str, int]:
    """Count how many distinct publishers in the scanned feeds cover each entity right now."""
    entity_sources: dict[str, set[str]] = {}
    for story in stories.values():
        title = str(story.get("text") or "")
        src = str(story.get("source") or "")
        for term in _extract_terms_from_title(title):
            entity_sources.setdefault(term.lower(), set()).add(src)
    return {k: len(srcs) for k, srcs in entity_sources.items() if len(srcs) >= 2}


def fetch_social_trend_signals(
    *,
    contact: str = "local preview",
    include_google: bool = True,
    include_social: bool = True,
) -> dict[str, Any]:
    """Fetch live Google Trends + Reddit + Hacker News trend signals concurrently."""
    google_trends: list[str] = []
    reddit_terms: dict[str, float] = {}
    hn_terms: dict[str, float] = {}

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_google = pool.submit(fetch_google_trends, ("US", "IN"), contact) if include_google else None
        f_reddit = pool.submit(fetch_reddit_trend_terms, REDDIT_HOT_SUBREDDITS, contact) if include_social else None
        f_hn = pool.submit(fetch_hn_trend_terms, contact) if include_social else None
        if f_google is not None:
            google_trends = f_google.result()
        if f_reddit is not None:
            reddit_terms = f_reddit.result()
        if f_hn is not None:
            hn_terms = f_hn.result()

    return {
        "google_trends": google_trends,
        "reddit_terms": reddit_terms,
        "hn_terms": hn_terms,
        "cross_feed_counts": {},
    }


def _classify_story_bucket(topic: dict) -> str:
    """Coarse category bucket for rotation across AI, Gaming, Film, Mobile, Space, Careers, Security."""
    base = story_category_key(topic)
    if base in {"gaming", "mobile", "space", "ai"}:
        return base
    blob = f"{topic.get('source', '')} {topic.get('topic_tag', '')} {topic.get('text', '')}".lower()
    for bucket in ("film", "careers", "security"):
        if any(k in blob for k in _CATEGORY_KEYWORDS[bucket]):
            return bucket
    return base


def extract_recent_history(recent_texts: list[str], known_sources: set[str]) -> dict[str, list[str]]:
    """Extract ordered recent publishers and category buckets from the last 6 published posts."""
    recent_sources: list[str] = []
    recent_categories: list[str] = []
    ordered_sources = sorted(known_sources, key=len, reverse=True)
    for post in (recent_texts or [])[:6]:
        first_line = post.splitlines()[0] if post else ""
        low = post.lower()
        matched_src = None
        for src in ordered_sources:
            if re.search(rf"(?<!\w){re.escape(src.lower())}(?!\w)", first_line.lower()):
                matched_src = src.lower()
                break
        if matched_src:
            recent_sources.append(matched_src)

        matched_cat = "default"
        for cat, kws in _CATEGORY_KEYWORDS.items():
            if any(k in low for k in kws):
                matched_cat = cat
                break
        recent_categories.append(matched_cat)

    return {"recent_sources": recent_sources, "recent_categories": recent_categories}


def _term_in_text(term_low: str, text_low: str) -> bool:
    if len(term_low) < 3 or term_low in ENTITY_STOPWORDS:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(term_low)}(?!\w)", text_low))


def score_story_candidate(
    candidate: dict,
    *,
    signals: dict[str, Any],
    now: datetime | None = None,
    recent_history: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Compute a transparent 0-100 social-trend & people-interest score for one story."""
    now = now or datetime.now(timezone.utc)
    title_low = str(candidate.get("text") or "").lower()
    summary_low = str(candidate.get("summary") or "").lower()
    body_low = f"{title_low} {summary_low} {' '.join((candidate.get('paragraphs') or [])[:2]).lower()}"
    source = str(candidate.get("source") or "")
    source_low = source.lower()
    reasons: list[str] = []

    # 1. Search & Social Trend Match (0 - 30 pts)
    google_pts = 0.0
    for term in signals.get("google_trends") or []:
        t_low = " ".join(str(term).split()).lower()
        if _term_in_text(t_low, title_low):
            google_pts = max(google_pts, 16.0)
            reasons.append(f"google_trend:{term}")
            break
        if _term_in_text(t_low, body_low):
            google_pts = max(google_pts, 8.0)

    reddit_pts = 0.0
    best_reddit = ""
    for term_low, weight in (signals.get("reddit_terms") or {}).items():
        if _term_in_text(term_low, title_low):
            pts = min(12.0, 12.0 * float(weight))
            if pts > reddit_pts:
                reddit_pts = pts
                best_reddit = term_low
        elif _term_in_text(term_low, body_low):
            pts = min(6.0, 6.0 * float(weight))
            if pts > reddit_pts:
                reddit_pts = pts
                best_reddit = term_low
    if best_reddit and reddit_pts >= 3.0:
        reasons.append(f"reddit_hot:{best_reddit}")

    hn_pts = 0.0
    best_hn = ""
    for term_low, weight in (signals.get("hn_terms") or {}).items():
        if _term_in_text(term_low, title_low):
            pts = min(8.0, 8.0 * float(weight))
            if pts > hn_pts:
                hn_pts = pts
                best_hn = term_low
    if best_hn and hn_pts >= 2.5:
        reasons.append(f"hn_hot:{best_hn}")

    trend_pts = min(30.0, round(google_pts + reddit_pts + hn_pts, 2))

    # 2. Cross-Outlet Consensus (0 - 25 pts)
    cross_counts = signals.get("cross_feed_counts") or {}
    story_terms = {t.lower() for t in _extract_terms_from_title(candidate.get("text") or "")}
    story_terms |= {e.lower() for e in extract_story_entities(candidate, max_entities=4)}
    max_outlets = 1
    consensus_term = ""
    for t_low in story_terms:
        cnt = int(cross_counts.get(t_low, 0))
        if cnt > max_outlets:
            max_outlets = cnt
            consensus_term = t_low
    if max_outlets >= 5:
        consensus_pts = 25.0
    elif max_outlets == 4:
        consensus_pts = 19.0
    elif max_outlets == 3:
        consensus_pts = 13.0
    elif max_outlets == 2:
        consensus_pts = 7.0
    else:
        consensus_pts = 0.0
    if max_outlets >= 2:
        reasons.append(f"consensus:{consensus_term}({max_outlets}x)")

    # 3. People-Interest & Engagement Velocity (0 - 20 pts)
    velocity_pts = 0.0
    is_backlog_api = False
    if isinstance(candidate.get("github_repo"), dict):
        gh = candidate["github_repo"]
        if gh.get("is_breakout") or float(gh.get("stars_per_day") or 0) >= 150:
            velocity_pts += 18.0
            reasons.append("github_breakout")
        else:
            velocity_pts += 9.0
            is_backlog_api = True
            reasons.append("github_top100")
    elif isinstance(candidate.get("hf_model"), dict):
        hf = candidate["hf_model"]
        if hf.get("is_breakout"):
            velocity_pts += 18.0
            reasons.append("hf_trending_breakout")
        else:
            velocity_pts += 9.0
            is_backlog_api = True
            reasons.append("hf_top100")
    elif source == "CISA Security":
        velocity_pts += 17.0
        reasons.append("cisa_zero_day")
    elif source == "Steam Charts":
        velocity_pts += 14.0
        is_backlog_api = True
        reasons.append("steam_live_surge")
    elif source in {"Hacker News", "Product Hunt", "arXiv AI Papers", "Spaceflight News"}:
        velocity_pts += 13.0
        reasons.append(f"api:{source_low}")

    hook_hits = len(_HIGH_INTEREST_HOOK_RE.findall(candidate.get("text") or ""))
    if hook_hits:
        velocity_pts += min(10.0, hook_hits * 5.0)
        reasons.append("high_interest_hook")
    velocity_pts = min(20.0, round(velocity_pts, 2))

    # 4. Freshness Decay (0 - 15 pts)
    pub = candidate.get("published")
    if isinstance(pub, datetime):
        age_hours = max(0.0, (now - pub.astimezone(timezone.utc)).total_seconds() / 3600.0)
    else:
        age_hours = 24.0
    if age_hours <= 4.0:
        freshness_pts = 15.0
    elif age_hours <= 12.0:
        freshness_pts = 15.0 - ((age_hours - 4.0) / 8.0) * 3.0
    elif age_hours <= 24.0:
        freshness_pts = 12.0 - ((age_hours - 12.0) / 12.0) * 3.5
    elif age_hours <= 48.0:
        freshness_pts = 8.5 - ((age_hours - 24.0) / 24.0) * 4.5
    else:
        freshness_pts = max(1.0, 4.0 - ((age_hours - 48.0) / 24.0) * 3.0)
    if is_backlog_api:
        # Synthetic 'now' timestamps on backlog APIs shouldn't beat real breaking news purely on recency.
        freshness_pts = min(freshness_pts, 8.0)
    freshness_pts = round(freshness_pts, 2)

    # 5. Anti-Repetition & Category Rotation (-20 to +10 pts)
    variety_pts = 0.0
    hist = recent_history or {}
    recent_sources = hist.get("recent_sources") or []
    recent_cats = hist.get("recent_categories") or []
    cat_bucket = _classify_story_bucket(candidate)

    if recent_sources:
        if source_low == recent_sources[0]:
            variety_pts -= 18.0
            reasons.append("repeat_last_source")
        elif source_low in recent_sources[1:4]:
            variety_pts -= 8.0
            reasons.append("recent_source")
    if recent_cats:
        if cat_bucket == recent_cats[0] and cat_bucket != "default":
            variety_pts -= 10.0
            reasons.append(f"repeat_cat:{cat_bucket}")
        elif recent_cats[:3].count(cat_bucket) >= 2 and cat_bucket != "default":
            variety_pts -= 6.0
        elif cat_bucket not in recent_cats[:3] and cat_bucket != "default":
            variety_pts += 6.0
            reasons.append(f"fresh_cat:{cat_bucket}")
    variety_pts = max(-20.0, min(10.0, round(variety_pts, 2)))

    # 6. Viral Shareability & DM-Forward Potential (-5 to +10 pts)
    shareability_pts = 0.0
    title_raw = str(candidate.get("text") or "")
    if _MASS_APPEAL_BRAND_RE.search(title_raw):
        shareability_pts += 4.0
        reasons.append("mass_appeal_topic")
    tension_hits = len(_VIRAL_TENSION_RE.findall(title_raw))
    if tension_hits:
        shareability_pts += min(6.0, tension_hits * 3.5)
        reasons.append("viral_tension_hook")
    elif re.search(r"[\$€£₹]\d|\b\d+(?:\.\d+)?\s*(?:%|x|×|billion|million|trillion)\b", title_raw, re.I):
        shareability_pts += 2.5
        reasons.append("jaw_drop_stat")
    if _DRY_B2B_RE.search(title_raw) and trend_pts < 8.0:
        shareability_pts -= 5.0
        reasons.append("dry_b2b_dampened")
    shareability_pts = max(-5.0, min(10.0, round(shareability_pts, 2)))

    total = max(
        0.0,
        min(
            100.0,
            round(trend_pts + consensus_pts + velocity_pts + freshness_pts + variety_pts + shareability_pts, 2),
        ),
    )
    return {
        "score": total,
        "trend_pts": trend_pts,
        "consensus_pts": consensus_pts,
        "velocity_pts": velocity_pts,
        "freshness_pts": freshness_pts,
        "variety_pts": variety_pts,
        "shareability_pts": shareability_pts,
        "category_bucket": cat_bucket,
        "reasons": reasons[:6],
    }
