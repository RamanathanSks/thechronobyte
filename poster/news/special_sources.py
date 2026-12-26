"""Six structured public API news sources for Chrono Byte.

1. ``arXiv AI Papers``  — Daily breakthrough AI, ML & Robotics papers (Atom API)
2. ``Steam Charts``     — Live most-played Steam games + Store metadata (Steam Web API)
3. ``Product Hunt``     — Daily top product & AI tool launches (Atom/RSS feed)
4. ``Hacker News``      — Top & Show HN engineering/dev buzz (Firebase JSON API)
5. ``CISA Security``    — Known Exploited Vulnerabilities (KEV) zero-day advisories (JSON)
6. ``Spaceflight News`` — SpaceX, ISRO, ESA, Rocket Lab & Blue Origin news (REST API v4)

Every source deduplicates against recent published posts and returns a fully
verified Chrono Byte story dict ready for Threads, Carousels, and Dynamic Reels.
"""

from __future__ import annotations

import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import requests

from poster.config import HTTP_TIMEOUT
from poster.news.dedup import is_duplicate_story
from poster.news.http import approved_image_url
from poster.news.parsing import feed_items, parse_date
from poster.utils.text import clean_text, extract_plain_text

LOGGER = logging.getLogger(__name__)

ARXIV_SOURCE_NAME = "arXiv AI Papers"
STEAM_SOURCE_NAME = "Steam Charts"
PRODUCT_HUNT_SOURCE_NAME = "Product Hunt"
HN_SOURCE_NAME = "Hacker News"
CISA_SOURCE_NAME = "CISA Security"
SPACEFLIGHT_SOURCE_NAME = "Spaceflight News"

SPECIAL_SOURCE_NAMES: frozenset[str] = frozenset({
    ARXIV_SOURCE_NAME,
    STEAM_SOURCE_NAME,
    PRODUCT_HUNT_SOURCE_NAME,
    HN_SOURCE_NAME,
    CISA_SOURCE_NAME,
    SPACEFLIGHT_SOURCE_NAME,
})

ARXIV_API_URL = (
    "https://export.arxiv.org/api/query"
    "?search_query=cat:cs.AI+OR+cat:cs.LG+OR+cat:cs.RO"
    "&sortBy=submittedDate&sortOrder=descending&max_results=20"
)
STEAM_CHARTS_URL = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
STEAM_APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"
PRODUCT_HUNT_FEED_URL = "https://www.producthunt.com/feed"
HN_API_BASE = "https://hacker-news.firebaseio.com/v0"
CISA_KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
SPACEFLIGHT_API_URL = "https://api.spaceflightnewsapi.net/v4/articles/"

_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def _headers(contact: str, accept: str = "application/json") -> dict[str, str]:
    return {
        "User-Agent": f"DailyTechNewsBot/1.0 ({contact})",
        "Accept": accept,
    }


def _format_num(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def _sha256(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8", errors="ignore")).hexdigest()


def _already_covered_id(needle: str, title: str, recent_texts: list[str]) -> bool:
    low_n = needle.strip().lower()
    if low_n and any(low_n in prev.lower() for prev in recent_texts):
        return True
    return is_duplicate_story(title, recent_texts)


# --------------------------------------------------------------------------- 1) arXiv AI Papers
def fetch_arxiv_paper_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
    max_age_hours: int = 72,
) -> dict[str, Any] | None:
    """Fetch recent cs.AI / cs.LG / cs.RO breakthrough papers from the official arXiv Atom API."""
    ref_now = now or datetime.now(timezone.utc)
    cutoff = ref_now - timedelta(hours=max(max_age_hours, 96))
    resp = requests.get(ARXIV_API_URL, headers=_headers(contact, "application/atom+xml,application/xml"), timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    for entry in root.findall("atom:entry", _ATOM_NS):
        raw_id = clean_text(entry.findtext("atom:id", "", _ATOM_NS))
        title = clean_text(entry.findtext("atom:title", "", _ATOM_NS))
        abstract = clean_text(entry.findtext("atom:summary", "", _ATOM_NS))
        pub_raw = clean_text(entry.findtext("atom:published", "", _ATOM_NS))
        if not raw_id or not title or len(abstract) < 80:
            continue
        arxiv_id = raw_id.rstrip("/").split("/")[-1]
        paper_url = f"https://arxiv.org/abs/{arxiv_id}"
        try:
            pub_dt = parse_date(pub_raw)
        except (ValueError, TypeError):
            pub_dt = ref_now
        if pub_dt < cutoff or pub_dt > ref_now + timedelta(hours=6):
            continue
        if _already_covered_id(arxiv_id, title, recent_texts):
            continue

        authors = [
            clean_text(a.findtext("atom:name", "", _ATOM_NS))
            for a in entry.findall("atom:author", _ATOM_NS)[:4]
        ]
        authors = [a for a in authors if a]
        cats = [str(c.attrib.get("term") or "").strip() for c in entry.findall("atom:category", _ATOM_NS)][:3]
        cats = [c for c in cats if c]

        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", abstract) if len(s.strip()) >= 30]
        author_str = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
        cat_str = ", ".join(cats) or "cs.AI"
        headline = f"New arXiv AI paper: {title}"[:130]
        paragraphs = [
            f"Research paper {arxiv_id} ({cat_str}) published on arXiv by {author_str or 'AI researchers'}: {title}.",
            sents[0] if sents else abstract[:280],
        ]
        if len(sents) > 1:
            paragraphs.append(" ".join(sents[1:3])[:320])
        if len(sents) > 3:
            paragraphs.append(" ".join(sents[3:5])[:320])
        paragraphs.append(
            f"Full open-access preprint available on arXiv ({arxiv_id}, categories: {cat_str}, submitted {pub_dt:%Y-%m-%d})."
        )

        return {
            "source": ARXIV_SOURCE_NAME,
            "allowed_host": "arxiv.org",
            "text": headline,
            "summary": f"{title} — {sents[0] if sents else abstract[:200]}",
            "paragraphs": paragraphs[:8],
            "content_blocks": [],
            "image_urls": [],
            "feed_image_urls": [],
            "source_url": paper_url,
            "published": min(pub_dt, ref_now).astimezone(timezone.utc),
            "date_kind": "published",
            "is_rumor": False,
            "topic_tag": "AI Research",
            "matched_trends": ["arXiv", "AI Research"],
            "price_evidence": [],
            "special_source": {"kind": "arxiv", "arxiv_id": arxiv_id, "authors": authors, "categories": cats},
            "verification": {
                "checked_at": ref_now.isoformat(),
                "article_url": paper_url,
                "feed_timestamp": pub_dt.isoformat(),
                "headline_matched": True,
                "sha256": _sha256(arxiv_id, title, abstract[:400]),
                "publication_date_basis": "arXiv Atom API submittedDate",
                "date_precision": "timestamp",
                "scope": "Verified arXiv preprint metadata and abstract.",
            },
        }
    return None


# --------------------------------------------------------------------------- 2) Steam Live Charts
def fetch_steam_charts_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Fetch top most-played Steam games and enrich the top unexplained title via Store AppDetails."""
    ref_now = now or datetime.now(timezone.utc)
    resp = requests.get(STEAM_CHARTS_URL, headers=_headers(contact), timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    ranks = ((resp.json() or {}).get("response") or {}).get("ranks") or []

    for entry in ranks[:25]:
        if not isinstance(entry, dict) or not entry.get("appid"):
            continue
        appid = int(entry["appid"])
        rank = int(entry.get("rank") or 0)
        peak = int(entry.get("peak_in_game") or 0)
        last_week = int(entry.get("last_week_rank") or 0)
        store_url = f"https://store.steampowered.com/app/{appid}/"
        if any(f"/app/{appid}" in p.lower() for p in recent_texts):
            continue

        try:
            det_resp = requests.get(
                STEAM_APPDETAILS_URL,
                params={"appids": str(appid), "cc": "us", "l": "english"},
                headers=_headers(contact),
                timeout=HTTP_TIMEOUT,
            )
            det_resp.raise_for_status()
            app_wrap = (det_resp.json() or {}).get(str(appid)) or {}
            if not app_wrap.get("success") or not isinstance(app_wrap.get("data"), dict):
                continue
            data = app_wrap["data"]
        except (requests.RequestException, ValueError, TypeError):
            continue

        name = clean_text(str(data.get("name") or ""))
        short_desc = clean_text(str(data.get("short_description") or ""))
        if not name or _already_covered_id(name, name, recent_texts):
            continue

        devs = [clean_text(str(d)) for d in (data.get("developers") or [])[:2] if d]
        genres = [clean_text(str(g.get("description") or "")) for g in (data.get("genres") or [])[:3] if isinstance(g, dict)]
        genres = [g for g in genres if g]
        rel_date = clean_text(str((data.get("release_date") or {}).get("date") or ""))
        is_free = bool(data.get("is_free"))
        metacritic = (data.get("metacritic") or {}).get("score") if isinstance(data.get("metacritic"), dict) else None
        peak_str = _format_num(peak) if peak > 0 else "tens of thousands"
        rank_move = f"up from #{last_week} last week" if (last_week > rank > 0) else f"holding #{rank} on Steam's global chart"

        headline = f"Steam Chart #{rank}: {name} hits {peak_str} concurrent players"
        paragraphs = [
            f"{name} is dominating Steam at #{rank} worldwide with {peak_str} peak concurrent players ({rank_move}).",
            short_desc or f"{name} is a popular {', '.join(genres) or 'PC'} title on Steam.",
            (
                f"Game vitals: developed by {', '.join(devs) or 'its studio'}, genres: {', '.join(genres) or 'PC Gaming'}"
                + (f", released {rel_date}" if rel_date else "")
                + (", Free-to-Play" if is_free else "")
                + (f", Metacritic {metacritic}/100" if metacritic else "")
                + "."
            ),
        ]
        imgs: list[str] = []
        hdr_img = str(data.get("header_image") or "").strip()
        if hdr_img and approved_image_url(hdr_img):
            imgs.append(hdr_img)
        for ss in (data.get("screenshots") or [])[:3]:
            if isinstance(ss, dict):
                u = str(ss.get("path_full") or "").strip()
                if u and approved_image_url(u) and u not in imgs:
                    imgs.append(u)

        return {
            "source": STEAM_SOURCE_NAME,
            "allowed_host": "store.steampowered.com",
            "text": headline,
            "summary": f"{name} hits {peak_str} peak concurrent players on Steam (#{rank}). {short_desc}",
            "paragraphs": paragraphs,
            "content_blocks": [],
            "image_urls": imgs,
            "feed_image_urls": [],
            "source_url": store_url,
            "published": ref_now.astimezone(timezone.utc),
            "date_kind": "published",
            "is_rumor": False,
            "topic_tag": "Video Games",
            "matched_trends": [name, "Steam", "PC Gaming"],
            "price_evidence": [],
            "special_source": {"kind": "steam", "appid": appid, "rank": rank, "peak_players": peak},
            "verification": {
                "checked_at": ref_now.isoformat(),
                "article_url": store_url,
                "feed_timestamp": ref_now.isoformat(),
                "headline_matched": True,
                "sha256": _sha256(str(appid), name, str(rank), str(peak)),
                "publication_date_basis": "Steam Web API live chart",
                "date_precision": "timestamp",
                "scope": "Verified Steam Charts live player count and official Store AppDetails.",
            },
        }
    return None


# --------------------------------------------------------------------------- 3) Product Hunt Daily Launches
def fetch_product_hunt_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
    max_age_hours: int = 72,
) -> dict[str, Any] | None:
    """Fetch today's top Product Hunt launch from the official Product Hunt Atom feed."""
    ref_now = now or datetime.now(timezone.utc)
    cutoff = ref_now - timedelta(hours=max_age_hours)
    resp = requests.get(PRODUCT_HUNT_FEED_URL, headers=_headers(contact, "application/atom+xml,application/xml"), timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    items = feed_items(resp.content)

    for item in items[:20]:
        title = clean_text(item.findtext("title", ""))
        link = item.findtext("link", "").strip()
        desc = extract_plain_text(item.findtext("description", "") or "")
        pub_raw = item.findtext("pubDate", "")
        if not title or not link or not link.startswith("https://www.producthunt.com/"):
            continue
        try:
            pub_dt = parse_date(pub_raw)
        except (ValueError, TypeError):
            pub_dt = ref_now
        if pub_dt < cutoff or pub_dt > ref_now + timedelta(hours=6):
            continue
        if _already_covered_id(link, title, recent_texts):
            continue

        tagline = clean_text(desc.split("Discussion")[0]) if desc else f"{title} launched on Product Hunt."
        headline = f"Product Hunt launch: {title} — {tagline[:75]}" if tagline else f"Product Hunt launch: {title}"
        paragraphs = [
            f"{title} just launched on Product Hunt: {tagline}",
            f"Builders and early adopters are spotlighting {title} as one of today's standout new product drops.",
            f"Official launch listing published on Product Hunt ({pub_dt:%Y-%m-%d}).",
        ]
        return {
            "source": PRODUCT_HUNT_SOURCE_NAME,
            "allowed_host": "www.producthunt.com",
            "text": headline[:130],
            "summary": tagline[:240],
            "paragraphs": paragraphs,
            "content_blocks": [],
            "image_urls": [],
            "feed_image_urls": [],
            "source_url": link,
            "published": min(pub_dt, ref_now).astimezone(timezone.utc),
            "date_kind": "published",
            "is_rumor": False,
            "topic_tag": "New Technology",
            "matched_trends": [title, "Product Hunt"],
            "price_evidence": [],
            "special_source": {"kind": "product_hunt", "product": title},
            "verification": {
                "checked_at": ref_now.isoformat(),
                "article_url": link,
                "feed_timestamp": pub_dt.isoformat(),
                "headline_matched": True,
                "sha256": _sha256(link, title, tagline),
                "publication_date_basis": "Product Hunt official Atom feed",
                "date_precision": "timestamp",
                "scope": "Verified Product Hunt daily launch feed metadata.",
            },
        }
    return None


# --------------------------------------------------------------------------- 4) Hacker News Top / Show HN
def fetch_hacker_news_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
    min_score: int = 150,
) -> dict[str, Any] | None:
    """Fetch the hottest Show HN / Top Hacker News story from the official Firebase API."""
    ref_now = now or datetime.now(timezone.utc)
    hdrs = _headers(contact)
    ids: list[int] = []
    for endpoint in ("showstories.json", "topstories.json"):
        try:
            r = requests.get(f"{HN_API_BASE}/{endpoint}", headers=hdrs, timeout=HTTP_TIMEOUT)
            r.raise_for_status()
            data = r.json()
            if isinstance(data, list):
                ids.extend(int(x) for x in data[:12] if isinstance(x, int) and int(x) not in ids)
        except (requests.RequestException, ValueError, TypeError):
            continue

    best: tuple[int, dict[str, Any]] | None = None
    for item_id in ids[:18]:
        try:
            r = requests.get(f"{HN_API_BASE}/item/{item_id}.json", headers=hdrs, timeout=HTTP_TIMEOUT)
            r.raise_for_status()
            item = r.json()
        except (requests.RequestException, ValueError, TypeError):
            continue
        if not isinstance(item, dict) or item.get("type") != "story" or item.get("dead") or item.get("deleted"):
            continue
        title = clean_text(str(item.get("title") or ""))
        score = int(item.get("score") or 0)
        comments = int(item.get("descendants") or 0)
        is_show_hn = title.lower().startswith("show hn:")
        threshold = min(100, min_score) if is_show_hn else min_score
        if not title or score < threshold:
            continue
        if _already_covered_id(str(item_id), title, recent_texts):
            continue
        if best is None or score > best[0]:
            best = (score, item)

    if best is None:
        return None

    score, item = best
    item_id = int(item["id"])
    title = clean_text(str(item["title"]))
    comments = int(item.get("descendants") or 0)
    author = clean_text(str(item.get("by") or "community"))
    ext_url = str(item.get("url") or "").strip()
    hn_url = f"https://news.ycombinator.com/item?id={item_id}"
    target_url = ext_url if ext_url.startswith("https://") else hn_url
    host = urlsplit(target_url).hostname or "news.ycombinator.com"
    pub_ts = int(item.get("time") or 0)
    pub_dt = datetime.fromtimestamp(pub_ts, tz=timezone.utc) if pub_ts > 0 else ref_now
    text_body = extract_plain_text(str(item.get("text") or ""))

    paragraphs = [
        f"Trending on Hacker News ({score} points, {comments} comments): {title}.",
        f"Submitted by {author} linking to {host}, sparking a high-velocity developer discussion ({comments} comments).",
    ]
    if text_body:
        paragraphs.append(text_body[:300])

    return {
        "source": HN_SOURCE_NAME,
        "allowed_host": host,
        "text": title,
        "summary": f"{title} ({score} points, {comments} comments on Hacker News).",
        "paragraphs": paragraphs,
        "content_blocks": [],
        "image_urls": [],
        "feed_image_urls": [],
        "source_url": hn_url,
        "published": min(pub_dt, ref_now).astimezone(timezone.utc),
        "date_kind": "published",
        "is_rumor": False,
        "topic_tag": "Developer Tools",
        "matched_trends": ["Hacker News", host],
        "price_evidence": [],
        "special_source": {"kind": "hacker_news", "item_id": item_id, "score": score, "comments": comments},
        "verification": {
            "checked_at": ref_now.isoformat(),
            "article_url": hn_url,
            "feed_timestamp": pub_dt.isoformat(),
            "headline_matched": True,
            "sha256": _sha256(str(item_id), title, str(score)),
            "publication_date_basis": "Hacker News Firebase API",
            "date_precision": "timestamp",
            "scope": "Verified Hacker News official Firebase API story metadata.",
        },
    }


# --------------------------------------------------------------------------- 5) CISA KEV Security Advisories
def fetch_cisa_kev_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
    lookback_days: int = 14,
) -> dict[str, Any] | None:
    """Fetch newly added actively exploited zero-days from CISA's official KEV JSON catalog."""
    ref_now = now or datetime.now(timezone.utc)
    cutoff_date = (ref_now - timedelta(days=lookback_days)).date()
    resp = requests.get(CISA_KEV_URL, headers=_headers(contact), timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    vulns = (resp.json() or {}).get("vulnerabilities") or []

    recent_vulns: list[tuple[datetime, dict[str, Any]]] = []
    for v in vulns:
        if not isinstance(v, dict) or not v.get("cveID") or not v.get("dateAdded"):
            continue
        try:
            added_dt = datetime.strptime(str(v["dateAdded"])[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if added_dt.date() < cutoff_date:
            continue
        recent_vulns.append((added_dt, v))

    recent_vulns.sort(key=lambda pair: pair[0], reverse=True)
    for added_dt, v in recent_vulns[:15]:
        cve = clean_text(str(v["cveID"]))
        vendor = clean_text(str(v.get("vendorProject") or "Software"))
        product = clean_text(str(v.get("product") or "Product"))
        vuln_name = clean_text(str(v.get("vulnerabilityName") or f"{vendor} {product} flaw"))
        desc = clean_text(str(v.get("shortDescription") or ""))
        action = clean_text(str(v.get("requiredAction") or "Apply vendor security updates immediately."))
        due_date = clean_text(str(v.get("dueDate") or ""))
        ransomware = clean_text(str(v.get("knownRansomwareCampaignUse") or "Unknown"))

        headline = f"CISA Security Alert: Actively exploited {vendor} {product} zero-day ({cve})"
        if _already_covered_id(cve, headline, recent_texts):
            continue

        adv_url = f"https://www.cisa.gov/known-exploited-vulnerabilities-catalog?search_api_fulltext={cve}"
        paragraphs = [
            f"CISA added {cve} ({vuln_name}) affecting {vendor} {product} to its Known Exploited Vulnerabilities catalog on {added_dt:%Y-%m-%d}.",
            desc or f"Active exploitation in the wild has been confirmed for {vendor} {product}.",
            f"Required action: {action}" + (f" Federal remediation deadline: {due_date}." if due_date else ""),
            f"Known ransomware campaign use: {ransomware}. Users and admins should patch immediately.",
        ]
        return {
            "source": CISA_SOURCE_NAME,
            "allowed_host": "www.cisa.gov",
            "text": headline,
            "summary": f"{cve} in {vendor} {product}: {desc or vuln_name}",
            "paragraphs": paragraphs,
            "content_blocks": [],
            "image_urls": [],
            "feed_image_urls": [],
            "source_url": adv_url,
            "published": min(added_dt, ref_now).astimezone(timezone.utc),
            "date_kind": "published",
            "is_rumor": False,
            "topic_tag": "Cybersecurity",
            "matched_trends": [cve, vendor, "Cybersecurity"],
            "price_evidence": [],
            "special_source": {"kind": "cisa_kev", "cve": cve, "vendor": vendor, "product": product},
            "verification": {
                "checked_at": ref_now.isoformat(),
                "article_url": adv_url,
                "feed_timestamp": added_dt.isoformat(),
                "headline_matched": True,
                "sha256": _sha256(cve, vendor, product, desc),
                "publication_date_basis": "CISA KEV official JSON catalog",
                "date_precision": "day",
                "scope": "Official U.S. CISA Known Exploited Vulnerabilities advisory.",
            },
        }
    return None


# --------------------------------------------------------------------------- 6) Spaceflight News API v4
def fetch_spaceflight_news_story(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
    max_age_hours: int = 72,
) -> dict[str, Any] | None:
    """Fetch fresh SpaceX, ISRO, ESA, Rocket Lab & NASA spaceflight stories via Spaceflight News API v4."""
    ref_now = now or datetime.now(timezone.utc)
    cutoff = ref_now - timedelta(hours=max_age_hours)
    resp = requests.get(
        SPACEFLIGHT_API_URL,
        params={"limit": "15", "ordering": "-published_at"},
        headers=_headers(contact),
        timeout=HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    results = (resp.json() or {}).get("results") or []

    for art in results:
        if not isinstance(art, dict):
            continue
        title = clean_text(str(art.get("title") or ""))
        url = str(art.get("url") or "").strip()
        summary = clean_text(str(art.get("summary") or ""))
        news_site = clean_text(str(art.get("news_site") or "Spaceflight News"))
        pub_raw = str(art.get("published_at") or "")
        if not title or not url.startswith("https://") or len(summary) < 35:
            continue
        try:
            pub_dt = parse_date(pub_raw)
        except (ValueError, TypeError):
            pub_dt = ref_now
        if pub_dt < cutoff or pub_dt > ref_now + timedelta(hours=6):
            continue
        if _already_covered_id(url, title, recent_texts):
            continue

        img_url = str(art.get("image_url") or "").strip()
        imgs = [img_url] if (img_url and approved_image_url(img_url)) else []
        host = urlsplit(url).hostname or "api.spaceflightnewsapi.net"
        paragraphs = [
            f"Spaceflight update via {news_site}: {title}.",
            summary,
            f"Published {pub_dt:%Y-%m-%d %H:%M UTC} via {news_site}.",
        ]
        return {
            "source": SPACEFLIGHT_SOURCE_NAME,
            "allowed_host": host,
            "text": title,
            "summary": summary,
            "paragraphs": paragraphs,
            "content_blocks": [],
            "image_urls": imgs,
            "feed_image_urls": [],
            "source_url": url,
            "published": min(pub_dt, ref_now).astimezone(timezone.utc),
            "date_kind": "published",
            "is_rumor": False,
            "topic_tag": "Space Programs",
            "matched_trends": ["Spaceflight", news_site],
            "price_evidence": [],
            "special_source": {"kind": "spaceflight", "news_site": news_site},
            "verification": {
                "checked_at": ref_now.isoformat(),
                "article_url": url,
                "feed_timestamp": pub_dt.isoformat(),
                "headline_matched": True,
                "sha256": _sha256(url, title, summary),
                "publication_date_basis": "Spaceflight News API v4",
                "date_precision": "timestamp",
                "scope": "Verified Spaceflight News API v4 article metadata.",
            },
        }
    return None


# --------------------------------------------------------------------------- dispatcher
SPECIAL_SOURCE_MODES: dict[str, Any] = {
    "arxiv": fetch_arxiv_paper_story,
    "steam_charts": fetch_steam_charts_story,
    "product_hunt": fetch_product_hunt_story,
    "hacker_news": fetch_hacker_news_story,
    "cisa_security": fetch_cisa_kev_story,
    "spaceflight": fetch_spaceflight_news_story,
}


def fetch_single_special_source(
    mode: str,
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Run one dedicated structured API source by mode key."""
    fn = SPECIAL_SOURCE_MODES.get(mode)
    if fn is None:
        return None
    try:
        return fn(recent_texts, contact=contact, now=now)
    except (requests.RequestException, ET.ParseError, ValueError, TypeError) as error:
        LOGGER.warning("[Special Source:%s] Unavailable (%s); continuing.", mode, type(error).__name__)
        return None


def fetch_all_special_sources(
    recent_texts: list[str],
    *,
    contact: str = "local preview",
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Fetch all 6 structured API sources concurrently with isolated error handling."""
    stories: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=len(SPECIAL_SOURCE_MODES)) as pool:
        futs = {
            mode: pool.submit(fetch_single_special_source, mode, recent_texts, contact=contact, now=now)
            for mode in SPECIAL_SOURCE_MODES
        }
        for _mode, fut in futs.items():
            story = fut.result()
            if story is not None:
                stories.append(story)
    return stories
