"""Feed, newsroom and article HTML parsing.
"""
from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import requests

from poster.news.catalog import MAX_NEWSROOM_ARTICLES, NEWSROOM_PATHS
from poster.news.http import (
    NON_PHOTO_IMAGE,
    approved_image_url,
    approved_url,
    fetch_source,
)
from poster.utils.text import clean_text

LOGGER = logging.getLogger(__name__)

ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT_ENCODED_TAG = "{http://purl.org/rss/1.0/modules/content/}encoded"
MEDIA_CONTENT_TAG = "{http://search.yahoo.com/mrss/}content"
MEDIA_THUMBNAIL_TAG = "{http://search.yahoo.com/mrss/}thumbnail"
MAX_ARTICLE_BYTES = 750_000


BOILERPLATE_PATTERN = re.compile(
    r"\b(accept cookies|cookie policy|privacy policy|terms of use|all rights reserved|"
    r"sign up for|subscribe to|javascript is required|skip to main content)\b",
    re.I,
)


VISIBLE_DATE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}\b"
)


_SKIP_CONTAINER_HINT = re.compile(
    r"(?:author|byline|bio[-_]|[-_]bio\b|related[-_]?(?:posts?|articles?)|"
    r"newsletter|subscribe|affiliate|disclaimer|comment[-_]?list|comments|sidebar|breadcrumb|social[-_]?share)",
    re.I,
)


_BOILERPLATE_OR_BIO = re.compile(
    r"cookies|privacy policy|sign up|subscribe|all rights reserved|affiliate links?|earn a commission|"
    r"i['’]ve been writing|i have been writing|throughout my (?:writing )?career|"
    r"gives me deep insight|when (?:he|she|they)['’]?s? not writing|follow (?:him|her|them|me) on",
    re.I,
)


def parse_date(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        raise ValueError("Source date lacks a time zone.")
    return parsed.astimezone(timezone.utc)


def feed_items(content: bytes) -> list[ET.Element]:
    """Normalize Atom into RSS-shaped entries; enclosure links are never articles."""
    root = ET.fromstring(content)
    if root.tag == "rss" and root.find("channel") is not None:
        return root.findall("./channel/item")
    if root.tag != ATOM + "feed":
        raise ValueError("Not an RSS or Atom news feed.")
    items = []
    for entry in root.findall(ATOM + "entry"):
        item = ET.Element("item")
        for target, original in (("title", "title"), ("description", "summary")):
            ET.SubElement(item, target).text = entry.findtext(ATOM + original, "")
        links = [link for link in entry.findall(ATOM + "link")
                 if link.get("rel", "alternate") == "alternate"
                 and link.get("type", "text/html") == "text/html"]
        ET.SubElement(item, "link").text = links[0].get("href", "") if links else ""
        published = entry.findtext(ATOM + "published")
        item.set("date_kind", "published" if published else "updated")
        ET.SubElement(item, "pubDate").text = published or entry.findtext(ATOM + "updated", "")
        items.append(item)
    return items


class _NewsroomLinks(HTMLParser):
    """Discover only visible article links, not URLs hidden in scripts."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.href = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.parts = []

    def handle_data(self, data):
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.parts)))
            self.href = None


def newsroom_links(source: str, content: bytes, base_url: str, host: str) -> list[str]:
    """Sitemap lastmod/listing dates rank discovery only; never prove publication."""
    candidates = []
    if source == "JPMorganChase":
        root = ET.fromstring(content)
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        if root.tag != ns + "urlset":
            raise ValueError("Expected the official URL sitemap.")
        candidates = [(node.findtext(ns + "loc", ""), node.findtext(ns + "lastmod", ""))
                      for node in root.findall(ns + "url")]
    else:
        parser = _NewsroomLinks()
        parser.feed(content.decode("utf-8", errors="replace"))
        for href, text in parser.links:
            match = VISIBLE_DATE.search(text)
            if source == "Figma" and not match:
                continue  # Its category/navigation links share the /blog/<slug> route.
            stamp = ""
            if match:
                for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y"):
                    try:
                        stamp = datetime.strptime(match.group(), fmt).date().isoformat()
                        break
                    except ValueError:
                        continue
            candidates.append((href, stamp))
    # Keep listing order for undated/tied links; check the newest dated links first.
    candidates.sort(key=lambda pair: pair[1], reverse=True)
    urls = []
    for href, _ in candidates:
        url = urljoin(base_url, href)
        if (approved_url(url, host) and re.fullmatch(NEWSROOM_PATHS[source], urlsplit(url).path)
                and not urlsplit(url).query and not urlsplit(url).fragment and url not in urls):
            urls.append(url)
    return urls[:MAX_NEWSROOM_ARTICLES]


def article_publication_dates(parser) -> list[datetime]:
    """Read explicit publication dates; date-only values carry day precision."""
    dates = []
    for value in parser.dates:
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}Z?", value):
                dates.append(datetime.fromisoformat(value.rstrip("Z")).replace(tzinfo=timezone.utc))
            else:
                dates.append(parse_date(value))
        except (ValueError, TypeError, OverflowError):
            continue
    return dates


def load_newsroom(source: str, content: bytes, url: str, host: str, contact: str):
    """Read each original article for its title/date; cache its bytes for verification."""
    links = newsroom_links(source, content, url, host)
    if not links:
        raise ValueError("No supported article links in official newsroom.")
    items, cache = [], {}
    for link in links:
        try:
            document = fetch_source(link, host, contact)
            body, final_url, mime = document
            if "html" not in mime:
                continue
            parser = ArticleEvidence()
            parser.feed(body.decode("utf-8", errors="replace"))
            parser.close()
            dates = article_publication_dates(parser)
            if not dates or not parser.headings:
                continue
            title = (parser.h1_headings or parser.headings)[0].strip()
            if not title:
                continue
            item = ET.Element("item", date_kind="article")
            for tag, text in (("title", title), ("link", final_url), ("pubDate", min(dates).isoformat())):
                ET.SubElement(item, tag).text = text
            items.append(item)
            cache[final_url] = document
        except (requests.RequestException, ValueError) as error:
            LOGGER.warning("%s newsroom article unavailable (%s); skipping.", source, type(error).__name__)
    if not items:
        raise ValueError("Newsroom articles have no usable original headline/publication metadata.")
    return items, cache


def _parse_srcset_best(srcset: str) -> str:
    """Return the highest-resolution candidate URL from an HTML srcset string."""
    best_url = ""
    best_score = -1.0
    for part in srcset.split(","):
        tokens = part.strip().split()
        if not tokens:
            continue
        candidate = tokens[0]
        score = 1.0
        if len(tokens) > 1:
            desc = tokens[1].lower()
            try:
                if desc.endswith("w"):
                    score = float(desc[:-1])
                elif desc.endswith("x"):
                    score = float(desc[:-1]) * 1000.0
            except ValueError:
                pass
        if score > best_score:
            best_score = score
            best_url = candidate
    return best_url


def _parse_dim(value: str | None) -> int | None:
    if not value:
        return None
    match = re.match(r"^\s*(\d+)", str(value))
    return int(match.group(1)) if match else None


class ArticleEvidence(HTMLParser):
    """Read page headings, publication metadata, paragraphs, media, and theme tokens inside main/article."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings, self.paragraphs, self.dates, self.canonicals = [], [], [], []
        self.h1_headings = []
        self.meta_images, self.schema_images, self.article_images = [], [], []
        self.theme_colors, self.color_schemes, self.stylesheet_urls = [], [], []
        self.inline_css_parts: list[str] = []
        self.svg_colors: list[str] = []
        self.scope = self.skip = 0
        self.skip_tag_stack: list[str] = []
        self.in_style = False
        self.capture = None
        self.parts = []
        self.json_parts = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.json_parts = []
        if tag == "style":
            self.in_style = True
        hint_blob = f"{attrs.get('class', '')} {attrs.get('id', '')}"
        if tag in {"nav", "footer", "aside", "script", "style", "form", "noscript"}:
            self.skip += 1
        elif tag in {"div", "section", "p", "figure", "header"} and _SKIP_CONTAINER_HINT.search(hint_blob):
            self.skip += 1
            self.skip_tag_stack.append(tag)
        if tag in {"article", "main"}:
            self.scope += 1
        inline_style = attrs.get("style", "")
        if inline_style and len(self.inline_css_parts) < 120:
            self.inline_css_parts.append(inline_style[:400])
        if tag in {"path", "rect", "circle", "polygon", "svg"} and len(self.svg_colors) < 80:
            for attr_name in ("fill", "stroke"):
                val = (attrs.get(attr_name) or "").strip()
                if val.startswith("#") or val.lower().startswith("rgb"):
                    self.svg_colors.append(val)
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name", "")).lower()
            value = attrs.get("content", "")
            if key in {"og:title", "twitter:title"}:
                self.headings.append(value)
            if key in {"article:published_time", "datepublished", "date", "pubdate"}:
                self.dates.append(value)
            if key in {"og:image:secure_url", "og:image", "twitter:image", "twitter:image:src"} and value:
                self.meta_images.append((key, value.strip()))
            if key in {"theme-color", "msapplication-tilecolor"} and value:
                self.theme_colors.append(value.strip())
            if key == "color-scheme" and value:
                self.color_schemes.append(value.strip().lower())
        if tag == "link":
            rel_tokens = set((attrs.get("rel") or "").lower().split())
            href = (attrs.get("href") or "").strip()
            if "canonical" in rel_tokens and href:
                self.canonicals.append(href)
            if "stylesheet" in rel_tokens and href and len(self.stylesheet_urls) < 6:
                self.stylesheet_urls.append(href)
        if not self.skip and self.scope and tag in {"img", "source"}:
            if tag == "source":
                media_type = (attrs.get("type") or "").lower()
                if media_type and not media_type.startswith("image/"):
                    return
                candidate = _parse_srcset_best(attrs.get("srcset") or attrs.get("data-srcset", ""))
                alt, w, h = "", None, None
            else:
                srcset_best = _parse_srcset_best(attrs.get("srcset") or attrs.get("data-srcset", ""))
                candidate = (
                    attrs.get("data-full-url")
                    or attrs.get("data-large-file")
                    or attrs.get("data-orig-file")
                    or attrs.get("data-original")
                    or srcset_best
                    or attrs.get("src")
                    or attrs.get("data-src")
                    or attrs.get("data-lazy-src")
                    or ""
                ).strip()
                if candidate.startswith("data:") and srcset_best:
                    candidate = srcset_best
                alt = (attrs.get("alt") or "").strip()
                w = _parse_dim(attrs.get("width"))
                h = _parse_dim(attrs.get("height"))
            if candidate and not candidate.startswith("data:"):
                if (w is not None and w < 320) or (h is not None and h < 200):
                    return
                if not NON_PHOTO_IMAGE.search(alt):
                    self.article_images.append(candidate)
        if self.capture == "h1" and tag in {"p", "h1", "h2", "h3", "div", "section", "article"}:
            self._flush_capture()
        if not self.skip and self.capture is None and (tag == "h1" or (tag == "p" and self.scope)):
            self.capture, self.parts = tag, []

    def _flush_capture(self) -> None:
        if not self.capture:
            return
        text = " ".join("".join(self.parts).split())
        if self.capture == "h1":
            if text:
                self.headings.append(text)
                self.h1_headings.append(text)
        elif len(text) >= 50 and not _BOILERPLATE_OR_BIO.search(text):
            self.paragraphs.append(text)
        self.capture = None
        self.parts = []

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if tag == "script" and self.json_parts is not None:
            try:
                self._schema(json.loads("".join(self.json_parts)))
            except (ValueError, TypeError, RecursionError):
                pass
            self.json_parts = None
        if tag in {"nav", "footer", "aside", "script", "style", "form", "noscript"}:
            self.skip = max(0, self.skip - 1)
        elif self.skip_tag_stack and self.skip_tag_stack[-1] == tag:
            self.skip_tag_stack.pop()
            self.skip = max(0, self.skip - 1)
        if tag in {"article", "main"}:
            self.scope = max(0, self.scope - 1)
        if tag == self.capture:
            self._flush_capture()
        elif self.capture == "h1" and tag in {"header", "section", "article", "main", "div"}:
            self._flush_capture()

    def handle_data(self, data):
        if self.in_style and len(self.inline_css_parts) < 120:
            self.inline_css_parts.append(data[:8000])
        if self.json_parts is not None:
            self.json_parts.append(data)
        if self.capture and not self.skip:
            self.parts.append(data)

    def _add_schema_image(self, value) -> None:
        if isinstance(value, str) and value.strip():
            self.schema_images.append(value.strip())
        elif isinstance(value, dict):
            for key in ("url", "contentUrl"):
                if isinstance(value.get(key), str) and value[key].strip():
                    self.schema_images.append(value[key].strip())
        elif isinstance(value, list):
            for item in value:
                self._add_schema_image(item)

    def _schema(self, node):
        if isinstance(node, list):
            for item in node:
                self._schema(item)
        elif isinstance(node, dict):
            types = node.get("@type", [])
            types = [types] if isinstance(types, str) else types
            if isinstance(types, list) and set(types) & {"NewsArticle", "Article", "BlogPosting", "TechArticle"}:
                if isinstance(node.get("datePublished"), str):
                    self.dates.append(node["datePublished"])
                if isinstance(node.get("headline"), str):
                    self.headings.append(node["headline"])
                if "image" in node:
                    self._add_schema_image(node["image"])
                if "thumbnailUrl" in node:
                    self._add_schema_image(node["thumbnailUrl"])
            if "@graph" in node:
                self._schema(node["@graph"])


class ArticleParagraphExtractor(HTMLParser):
    """Extract main <p> and substantial <li> content blocks from article HTML, skipping chrome."""

    _SKIP_TAGS = frozenset({"script", "style", "nav", "header", "footer", "aside", "noscript", "form", "svg", "iframe"})
    _BLOCK_TAGS = frozenset({"p", "li"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._active_tag: str | None = None
        self._current: list[str] = []
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        if lowered in self._SKIP_TAGS:
            self._skip_depth += 1
        elif lowered in self._BLOCK_TAGS and self._skip_depth == 0 and self._active_tag is None:
            self._active_tag = lowered
            self._current = []

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lowered == self._active_tag:
            min_len = 60 if lowered == "li" else 50
            self._active_tag = None
            text = clean_text(unescape("".join(self._current)))
            if len(text) >= min_len and not BOILERPLATE_PATTERN.search(text):
                self.paragraphs.append(text)

    def handle_data(self, data: str) -> None:
        if self._active_tag and self._skip_depth == 0:
            self._current.append(data)


def extract_feed_image_urls(item: ET.Element, base_url: str, *html_fragments: str) -> list[str]:
    """Collect candidate image URLs from RSS/Atom media elements and HTML fragments."""
    candidates: list[str] = []
    for tag in (MEDIA_CONTENT_TAG, MEDIA_THUMBNAIL_TAG, "enclosure"):
        for node in item.findall(tag):
            media_type = (node.get("type") or "").lower()
            medium = (node.get("medium") or "").lower()
            if tag == "enclosure" and media_type and not media_type.startswith("image/"):
                continue
            if tag == MEDIA_CONTENT_TAG and medium and medium != "image" and not media_type.startswith("image/"):
                continue
            url = (node.get("url") or "").strip()
            if url:
                candidates.append(urljoin(base_url, url))
    for frag in html_fragments:
        if frag:
            for match in re.finditer(r'<img\b[^>]+?\bsrc\s*=\s*["\']([^"\']+)["\']', frag, re.I):
                candidates.append(urljoin(base_url, match.group(1).strip()))
    resolved: list[str] = []
    seen: set[str] = set()
    for url in candidates:
        if url not in seen and approved_image_url(url):
            seen.add(url)
            resolved.append(url)
    return resolved


def _image_stem_key(url: str) -> str:
    """Normalize responsive crop/format URL variants so distinct article photos rank ahead of hero crops."""
    path = urlsplit(url).path.lower()
    path = re.sub(r"\.(?:jpe?g|png|webp|avif)$", "", path)
    path = re.sub(r"[-_]\d{2,4}x\d{2,4}$", "", path)
    path = re.sub(r"/(?:16x9|4x3|1x1|3x2|2x1|\d{3,4}w?)/", "/", path)
    return path


def collect_article_images(parser: ArticleEvidence, base_url: str, max_urls: int = 18) -> list[str]:
    """Resolve and prioritize distinct verified HTTPS image URLs embedded in the official article."""
    meta_rank = {"og:image:secure_url": 0, "og:image": 1, "twitter:image": 2, "twitter:image:src": 3}
    ordered_meta = [url for _, url in sorted(parser.meta_images, key=lambda pair: meta_rank.get(pair[0], 9))]
    raw_candidates = ordered_meta + parser.schema_images + parser.article_images
    primary_distinct: list[str] = []
    alternate_variants: list[str] = []
    seen_urls: set[str] = set()
    seen_stems: set[str] = set()
    for raw in raw_candidates:
        full_url = urljoin(base_url, raw.strip())
        if full_url in seen_urls or not approved_image_url(full_url):
            continue
        seen_urls.add(full_url)
        stem = _image_stem_key(full_url)
        if stem not in seen_stems:
            seen_stems.add(stem)
            primary_distinct.append(full_url)
        else:
            alternate_variants.append(full_url)
    return (primary_distinct + alternate_variants)[:max_urls]
