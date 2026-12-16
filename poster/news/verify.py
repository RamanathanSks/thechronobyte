"""Article verification: headline/date/canonical checks, rumor detection and price evidence.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urljoin, urlsplit

from poster.news.catalog import RUMOR_SOFT_SOURCES
from poster.news.http import approved_url, fetch_source
from poster.news.parsing import (
    ArticleEvidence,
    article_publication_dates,
    collect_article_images,
)
from poster.news.theme import extract_source_theme

PRICE_PATTERN = re.compile(r"\b(pric(?:e|es|ing)|msrp|costs?|discounts?|retail\s+offers?)\b", re.I)


RUMOR_PATTERN = re.compile(
    r"\b(rumou?rs?|rumou?red|unconfirmed|leaks?|leaked|leaker|tipster|insiders?|"
    r"speculation|reportedly|allegedly|purportedly|said to|tipped to|cad renders?|"
    r"geekbench leak|benchmark leak|early render|supply chain report)\b",
    re.I,
)


UPCOMING_PATTERN = re.compile(
    r"\b(upcoming|next[- ]gen|next generation|teased|teaser|prototype|roadmap|"
    r"coming soon|launching soon|expected in 202\d|first look|hands[- ]on|spotted on geekbench)\b",
    re.I,
)


DEALS_SPAM_PATTERN = re.compile(
    r"\b(black friday|cyber monday|prime day|best deals?|on sale|gift guide|buying guide|"
    r"save \$?\d+|up to \d+%\s*off|\d+%\s*off|lowest price|price drop|coupon|promo code|"
    r"wordle|connections hints|strands hints|mini crossword|merino wool|best .* to buy)\b",
    re.I,
)


AMOUNT_PATTERN = re.compile(r"(?:US\$|AU\$|CA\$|USD|INR|EUR|GBP|AUD|CAD|JPY|Rs\.?|[₹$€£¥])\s*\d[\d,.]*", re.I)


def is_rumor_story(title: str, source: str = "", paragraphs: list[str] | None = None) -> bool:
    """Detect whether a story is an unconfirmed leak/rumor so it is always labeled explicitly."""
    if RUMOR_PATTERN.search(title or ""):
        return True
    if source in RUMOR_SOFT_SOURCES and re.search(
        r"\b(could|may|might|expected|reported|analyst|kuo|gurman|ross young|supply chain)\b",
        title or "",
        re.I,
    ):
        return True
    lead = " ".join((paragraphs or [])[:2])
    return bool(lead and RUMOR_PATTERN.search(lead))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", unescape(text)).casefold())


def price_evidence(paragraphs: list[str]) -> list[dict]:
    """Require amount/currency and an explicit market in the same paragraph.

    Do not infer a market from currency or convert a manufacturer's announced
    price to a current retail price. Ambiguous dollar signs do not qualify.
    """
    markets = (
        (r"(?<!\w)(?:United States|U\.S\.|US market|USA)(?!\w)", "United States", "USD", r"(?:US\$|USD|\$)"),
        (r"\bIndia\b", "India", "INR", r"(?:INR|Rs\.?|₹)"),
        (r"\b(?:United Kingdom|UK)\b", "United Kingdom", "GBP", r"(?:GBP|£)"),
        (r"\bCanada\b", "Canada", "CAD", r"(?:CAD|CA\$|\$)"),
        (r"\bAustralia\b", "Australia", "AUD", r"(?:AUD|AU\$|\$)"),
        (r"\bJapan\b", "Japan", "JPY", r"(?:JPY|¥)"),
        (r"\b(?:Germany|France|Eurozone|European Union)\b", None, "EUR", r"(?:EUR|€)"),
    )
    evidence = []
    for text in paragraphs:
        dollar_markets = sum(bool(re.search(pattern, text, re.I))
                             for pattern, _, code, _ in markets if code in {"USD", "CAD", "AUD"})
        for market_pattern, market, currency, amount_prefix in markets:
            match = re.search(market_pattern, text, re.I)
            if not match:
                continue
            if dollar_markets > 1:
                amount_prefix = amount_prefix.replace("|\\$", "")
            amounts = re.findall(amount_prefix + r"\s*\d[\d,.]*", text, re.I)
            if amounts:
                evidence.append({"market": market or match.group(), "currency": currency,
                                 "amounts": amounts, "quote": text, "basis": "publisher announcement"})
    return evidence


def verify_article(story: dict, contact: str, now: datetime, max_age_hours: int, document=None) -> dict:
    """Reject an unverifiable page rather than filling gaps with generated text."""
    content, final_url, content_type = document or fetch_source(story["source_url"], story["allowed_host"], contact)
    if not approved_url(final_url, story["allowed_host"]):
        raise ValueError("Cached article left the approved source domain.")
    if "html" not in content_type:
        raise ValueError("Article response is not HTML.")
    parser = ArticleEvidence()
    parser.feed(content.decode("utf-8", errors="replace"))
    parser.close()
    title_words = _words(story["text"])
    if len(title_words) < 3 or not any(
        _words(heading)[:len(title_words)] == title_words for heading in parser.headings
    ):
        raise ValueError("Original page does not confirm the feed headline.")
    for link in parser.canonicals:
        canonical = urljoin(final_url, link)
        if (not approved_url(canonical, story["allowed_host"])
                or urlsplit(canonical).path.rstrip("/") != urlsplit(final_url).path.rstrip("/")):
            raise ValueError("Article canonical URL does not identify the requested source page.")
    published = story["published"]
    dates = article_publication_dates(parser)
    if dates:
        published = min(dates)  # An old page update cannot masquerade as new news.
    elif story.get("date_kind") == "updated":
        raise ValueError("Atom update time is not a confirmed publication date.")
    if not now - timedelta(hours=max_age_hours) <= published <= now:
        raise ValueError("Original publication is stale or future dated.")
    paragraphs = list(dict.fromkeys(parser.paragraphs))
    prices = price_evidence(paragraphs)
    if (PRICE_PATTERN.search(story["text"]) or AMOUNT_PATTERN.search(story["text"])) and not prices:
        raise ValueError("Price story lacks a sourced amount, currency and explicit market.")
    priced_quotes = {item["quote"] for item in prices}
    # Avoid relaying ambiguous price figures even in otherwise non-price news.
    paragraphs = [p for p in paragraphs if not AMOUNT_PATTERN.search(p) or p in priced_quotes]
    # Put price scope before a quote so captions/cards cannot present launch
    # pricing as a live retailer quote when later text is shortened.
    labeled_prices = []
    for price in prices:
        labeled_prices.append(
            f"Announced price — {price['market']}, {price['currency']}, {published:%Y-%m-%d} "
            f"(not a live retailer quote): {price['quote']}"
        )
    paragraphs = labeled_prices + [p for p in paragraphs if p not in priced_quotes]
    image_urls = collect_article_images(parser, final_url)
    source_theme = extract_source_theme(parser, final_url, story["allowed_host"])
    rumor_flag = is_rumor_story(story["text"], story.get("source", ""), paragraphs)
    return {
        "source_url": final_url, "published": published,
        "paragraphs": paragraphs[:12], "summary": "", "content_blocks": [],
        "image_urls": image_urls,
        "source_theme": source_theme,
        "is_rumor": rumor_flag,
        "price_evidence": prices,
        "verification": {
            "checked_at": datetime.now(timezone.utc).isoformat(), "article_url": final_url,
            "feed_timestamp": story["published"].isoformat(),
            "headline_matched": True, "sha256": hashlib.sha256(content).hexdigest(),
            "publication_date_basis": "article metadata" if dates else "publisher RSS pubDate",
            "date_precision": "day (UTC midnight used for sorting)" if any(
                re.fullmatch(r"\d{4}-\d{2}-\d{2}Z?", date) for date in parser.dates
            ) else "timestamp",
            "scope": "Publisher provenance and source wording; claims are not independently fact-checked.",
        },
    }
