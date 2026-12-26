"""Pick today's story: scan all sources concurrently, verify candidates, return the best one.
"""
from __future__ import annotations

import logging
import os
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import unescape

import requests

from poster.config import contact_label
from poster.content.discussion import pick_discussion_question
from poster.news import catalog
from poster.news.catalog import (
    NEWSROOM_PATHS,
    REQUIRES_TECH_MATCH,
    SOURCE_CATEGORIES,
)
from poster.news.dedup import (
    extract_last_posted_source,
    is_better_verified_story,
    is_duplicate_story,
)
from poster.news.github_repos import GITHUB_SOURCE_NAME, fetch_github_top_repo_story
from poster.news.http import approved_url, fetch_source
from poster.news.huggingface_models import HF_SOURCE_NAME, fetch_hf_top_model_story
from poster.news.parsing import (
    CONTENT_ENCODED_TAG,
    MAX_ARTICLE_BYTES,
    ArticleParagraphExtractor,
    extract_feed_image_urls,
    feed_items,
    load_newsroom,
    parse_date,
)
from poster.news.special_sources import (
    SPECIAL_SOURCE_MODES,
    SPECIAL_SOURCE_NAMES,
    fetch_all_special_sources,
    fetch_single_special_source,
)
from poster.news.topics import FINANCIAL_PATTERN, TOPIC_PATTERN, pick_topic_tag
from poster.news.trends import (
    extract_cross_feed_trends,
    fetch_google_trends,
    resolve_trending_topic_tag,
)
from poster.news.verify import DEALS_SPAM_PATTERN, is_rumor_story, verify_article
from poster.publish.threads import fetch_recent_thread_texts
from poster.utils.text import clean_text, extract_plain_text

LOGGER = logging.getLogger(__name__)

SOURCE_FETCH_WORKERS = 12  # Bounded parallel reads keep the expanded 76-source scan fast.


def _should_scan_github_top_repos(feeds_count: int) -> bool:
    raw = os.getenv("ENABLE_GITHUB_TOP_REPOS", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    return feeds_count > 5


def _should_scan_hf_top_models(feeds_count: int) -> bool:
    raw = os.getenv("ENABLE_HF_TOP_MODELS", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    return feeds_count > 5


def _should_scan_special_sources(feeds_count: int) -> bool:
    raw = os.getenv("ENABLE_SPECIAL_SOURCES", "").strip().lower()
    if raw in {"true", "false"}:
        return raw == "true"
    return feeds_count > 5


def _load_news_source(config: tuple, contact: str) -> dict:
    """Fetch/normalize one publisher; errors stay isolated from other sources."""
    source, url, host = config
    started = time.monotonic()
    try:
        content, final_url, _ = fetch_source(url, host, contact)
        if source in NEWSROOM_PATHS:
            items, cache = load_newsroom(source, content, final_url, host, contact)
        else:
            items, cache = feed_items(content), {}
        return {"config": config, "items": items, "cache": cache,
                "size": len(content), "elapsed": time.monotonic() - started}
    except (requests.RequestException, ET.ParseError, ValueError) as error:
        return {"config": config, "error": type(error).__name__, "elapsed": time.monotonic() - started}


def get_topic_of_the_day(now: datetime | None = None) -> dict | None:
    """Choose fresh, unposted news with verified context from all feeds & structured API sources."""
    now = now or datetime.now(timezone.utc)
    hours = int(os.getenv("MAX_NEWS_AGE_HOURS", "72"))
    if not 1 <= hours <= 168:
        raise ValueError("MAX_NEWS_AGE_HOURS must be between 1 and 168.")
    cutoff = now - timedelta(hours=hours)
    contact = contact_label()
    source_mode = os.getenv("NEWS_SOURCE_MODE", "all").strip().lower().replace("-", "_") or "all"
    valid_modes = {"all", "feeds", "github_top_repos", "huggingface_top_models"} | set(SPECIAL_SOURCE_MODES)
    if source_mode not in valid_modes:
        raise ValueError("NEWS_SOURCE_MODE must be one of: " + ", ".join(sorted(valid_modes)))

    if source_mode == "github_top_repos":
        LOGGER.info("[1/6 Feeds] Dedicated GitHub Top 100 & breakout repo scan enabled.")
        recent_texts = fetch_recent_thread_texts()
        gh_story = fetch_github_top_repo_story(recent_texts, contact=contact, now=now)
        if gh_story is None:
            LOGGER.info("No unexplained GitHub Top 100 or breakout repo available; skipping today.")
            return None
        gh_story["discussion_prompt"] = pick_discussion_question(gh_story)
        return gh_story

    if source_mode == "huggingface_top_models":
        LOGGER.info("[1/6 Feeds] Dedicated Hugging Face Top 100 & trending model scan enabled.")
        recent_texts = fetch_recent_thread_texts()
        hf_story = fetch_hf_top_model_story(recent_texts, contact=contact, now=now)
        if hf_story is None:
            LOGGER.info("No unexplained Hugging Face Top 100 or trending model available; skipping today.")
            return None
        hf_story["discussion_prompt"] = pick_discussion_question(hf_story)
        return hf_story

    if source_mode in SPECIAL_SOURCE_MODES:
        LOGGER.info("[1/6 Feeds] Dedicated structured source scan enabled: %s", source_mode)
        recent_texts = fetch_recent_thread_texts()
        sp_story = fetch_single_special_source(source_mode, recent_texts, contact=contact, now=now)
        if sp_story is None:
            LOGGER.info("No unexplained story available from %s; skipping today.", source_mode)
            return None
        sp_story["discussion_prompt"] = pick_discussion_question(sp_story)
        return sp_story

    stories = {}
    successful_feeds = 0
    article_cache = {}
    feeds = catalog.NEWS_FEEDS

    LOGGER.info(
        "[1/6 Feeds] Scanning %d official feeds/newsrooms | window=%dh | cutoff=%s",
        len(feeds),
        hours,
        cutoff.strftime("%Y-%m-%d %H:%M UTC"),
    )

    with ThreadPoolExecutor(max_workers=SOURCE_FETCH_WORKERS) as pool:
        trends_future = (
            pool.submit(fetch_google_trends, ("US", "IN"), contact)
            if len(feeds) > 5 and os.getenv("ENABLE_GOOGLE_TRENDS", "true").strip().lower() == "true"
            else None
        )
        results = list(pool.map(lambda config: _load_news_source(config, contact), feeds))
        google_trends = trends_future.result() if trends_future is not None else []
    for result in results:
        source, _feed_url, allowed_host = result["config"]
        if "error" in result:
            LOGGER.warning("%s source unavailable or invalid (%s, %.2fs); continuing.", source, result["error"], result["elapsed"])
            continue
        items = result["items"]
        article_cache.update(result["cache"])
        successful_feeds += 1
        kept = 0
        skipped_topic = 0
        skipped_age = 0
        skipped_url = 0

        for item in items:
            title = clean_text(unescape(item.findtext("title", "")))
            link = item.findtext("link", "").strip()
            if (
                (not TOPIC_PATTERN.search(title) and (source not in SOURCE_CATEGORIES or source in REQUIRES_TECH_MATCH))
                or FINANCIAL_PATTERN.search(title)
                or DEALS_SPAM_PATTERN.search(title)
            ):
                skipped_topic += 1
                continue
            try:
                published = parse_date(item.findtext("pubDate", ""))
                if published.tzinfo is None or not cutoff <= published <= now:
                    skipped_age += 1
                    continue
                if (
                    not approved_url(link, allowed_host)
                ):
                    skipped_url += 1
                    continue
            except (TypeError, ValueError, OverflowError):
                skipped_age += 1
                continue

            desc_html = item.findtext("description") or ""
            encoded_html = item.findtext(CONTENT_ENCODED_TAG) or ""
            summary = extract_plain_text(desc_html or encoded_html)
            if summary.lower() == title.lower():
                summary = ""

            rss_blocks: list[str] = []
            if encoded_html:
                rss_parser = ArticleParagraphExtractor()
                rss_parser.feed(encoded_html[:MAX_ARTICLE_BYTES])
                rss_parser.close()
                rss_blocks = rss_parser.paragraphs[:12]

            story = {
                "source": source,
                "allowed_host": allowed_host,
                "text": title,
                "summary": summary,
                "paragraphs": [],
                "content_blocks": rss_blocks,
                "feed_image_urls": extract_feed_image_urls(item, link, encoded_html, desc_html),
                "source_url": link,
                "published": published.astimezone(timezone.utc),
                "date_kind": item.get("date_kind", "published"),
                "is_rumor": is_rumor_story(title, source),
            }
            story["topic_tag"] = pick_topic_tag(story)
            story["discussion_prompt"] = pick_discussion_question(story)
            stories[link] = story
            kept += 1

        LOGGER.info(
            "[1/6 Feeds] %-18s | status=%s | payload=%.1fKB | items=%2d | kept=%2d | "
            "skipped(topic=%d, age=%d, url=%d) | %.2fs",
            source,
            200,
            result["size"] / 1024.0,
            len(items),
            kept,
            skipped_topic,
            skipped_age,
            skipped_url,
            result["elapsed"],
        )

    if not successful_feeds:
        raise ValueError("All news feeds failed; no post generated.")
    has_extra_sources = source_mode == "all" and (
        _should_scan_github_top_repos(len(feeds))
        or _should_scan_hf_top_models(len(feeds))
        or _should_scan_special_sources(len(feeds))
    )
    if not stories and not has_extra_sources:
        LOGGER.info("No relevant news in the last %s hours; skipping today.", hours)
        return None

    ranked = sorted(stories.values(), key=lambda s: (s["published"], s["source_url"]), reverse=True)
    LOGGER.info(
        "[1/6 Feeds] Summary: %d/%d feeds healthy, %d qualifying story(ies) found. Top candidates:",
        successful_feeds,
        len(feeds),
        len(ranked),
    )
    for idx, candidate in enumerate(ranked[:5], start=1):
        age_hours = (now - candidate["published"]).total_seconds() / 3600.0
        LOGGER.info(
            "[1/6 Feeds]   #%d [%-18s | age=%.1fh | tag=%s] %s",
            idx,
            candidate["source"],
            age_hours,
            candidate["topic_tag"],
            candidate["text"],
        )

    cross_feed_trends = extract_cross_feed_trends(stories)
    trending_terms = list(dict.fromkeys(google_trends + cross_feed_trends))
    if trending_terms:
        LOGGER.info(
            "[1/6 Trends] Collected %d Google Trends + %d cross-feed buzz term(s): %s",
            len(google_trends),
            len(cross_feed_trends),
            ", ".join(trending_terms[:8]),
        )

    recent_texts = fetch_recent_thread_texts()
    known_sources = {cfg[0] for cfg in feeds} | {GITHUB_SOURCE_NAME, HF_SOURCE_NAME} | set(SPECIAL_SOURCE_NAMES)
    last_source = extract_last_posted_source(recent_texts, known_sources)
    if last_source:
        LOGGER.info("[Dedup] Last Threads post publisher=%r (will prefer variety within 12h).", last_source)
    topic = None
    checked = 0
    max_checks = 8 if len(feeds) > 5 else 5
    for candidate in ranked:
        if is_duplicate_story(candidate["text"], recent_texts):
            LOGGER.info("[Dedup] Skipping already-posted or cross-outlet duplicate story: %s", candidate["text"])
            continue
        if checked >= max_checks:
            break  # Keep API time bounded; never publish unchecked candidates.
        checked += 1
        try:
            document = article_cache.get(candidate["source_url"])
            if document is not None:
                candidate.update(verify_article(candidate, contact, now, hours, document=document))
            else:
                candidate.update(verify_article(candidate, contact, now, hours))
        except (requests.RequestException, ValueError, ET.ParseError) as error:
            LOGGER.warning("[Source check] Rejected %s article (%s): %s", candidate["source"], type(error).__name__, candidate["source_url"])
            continue
        candidate["is_rumor"] = bool(
            candidate.get("is_rumor") or is_rumor_story(candidate["text"], candidate["source"], candidate.get("paragraphs"))
        )
        candidate["topic_tag"] = pick_topic_tag(candidate)
        candidate["discussion_prompt"] = pick_discussion_question(candidate)
        if is_better_verified_story(candidate, topic, last_source):
            topic = candidate  # Rank by confirmed publication + gentle publisher variety.

    if source_mode == "all" and _should_scan_github_top_repos(len(feeds)):
        gh_story = fetch_github_top_repo_story(recent_texts, contact=contact, now=now)
        if gh_story is not None:
            gh_story["discussion_prompt"] = pick_discussion_question(gh_story)
            if topic is None or is_better_verified_story(gh_story, topic, last_source):
                topic = gh_story

    if source_mode == "all" and _should_scan_hf_top_models(len(feeds)):
        hf_story = fetch_hf_top_model_story(recent_texts, contact=contact, now=now)
        if hf_story is not None:
            hf_story["discussion_prompt"] = pick_discussion_question(hf_story)
            if topic is None or is_better_verified_story(hf_story, topic, last_source):
                topic = hf_story

    if source_mode == "all" and _should_scan_special_sources(len(feeds)):
        for sp_story in fetch_all_special_sources(recent_texts, contact=contact, now=now):
            sp_story["discussion_prompt"] = pick_discussion_question(sp_story)
            if topic is None or is_better_verified_story(sp_story, topic, last_source):
                topic = sp_story

    if topic is None:
        LOGGER.info("No unposted story passed the original-source checks; skipping today.")
        return None

    trending_tag, matched_trends = resolve_trending_topic_tag(topic, trending_terms)
    topic["matched_trends"] = matched_trends
    if len(feeds) > 5 or matched_trends:
        topic["topic_tag"] = trending_tag
    topic["discussion_prompt"] = pick_discussion_question(topic)

    age_td = now - topic["published"]
    age_hrs = int(age_td.total_seconds() // 3600)
    age_mins = int((age_td.total_seconds() % 3600) // 60)
    LOGGER.info("[Source check] Passed | checked=%s | SHA256=%s | date basis=%s",
                topic["verification"]["checked_at"], topic["verification"]["sha256"],
                topic["verification"]["publication_date_basis"])
    LOGGER.info(
        "Selected %s headline published %s (%dh %dm ago) | topic_tag=%s | rumor=%s | matched_trends=%s | paragraphs=%d | url=%s",
        topic["source"],
        topic["published"].isoformat(),
        age_hrs,
        age_mins,
        topic["topic_tag"],
        "YES" if topic.get("is_rumor") else "no",
        matched_trends or "none",
        len(topic["paragraphs"]),
        topic["source_url"],
    )
    return topic
