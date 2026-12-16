"""Pure text helpers shared across news parsing, copywriting and rendering.
"""
from __future__ import annotations

import re
import unicodedata
from html import unescape
from html.parser import HTMLParser

URL_RE = re.compile(r"https?://\S+|\b(?:[\w-]+\.)+(?:com|org|net|io|ai|co|dev|gov|edu|gg)\b", re.I)


STAT_RE = re.compile(
    r"(?:US\$|AU\$|CA\$|USD|INR|EUR|GBP|[₹$€£])\s*\d[\d,.]*(?:\s*(?:million|billion|trillion|M|B|K))?\b"
    r"|\b\d+(?:\.\d+)?\s*(?:million|billion|trillion)\b"
    r"|\b\d+(?:\.\d+)?\s*(?:x|×|%|GB|TB|MB|GHz|MHz|kHz|Hz|fps|ms|mAh|nm|mm|W|MP|hrs?|hours?|mins?|minutes?)\b"
    r"|\b\d{1,3}(?:,\d{3})+\+?",
    re.I,
)


HIGHLIGHT_ENTITY_RE = re.compile(
    r"\b(?:iPhone\s*\d+(?:\s*(?:Pro|Max|Air|Ultra|Plus))?|Apple\s+Watch(?:\s+Ultra\s*\d*|\s+Series\s*\d*)?|"
    r"Galaxy\s*(?:Watch|Ring|Buds|S|Z\s*Fold|Z\s*Flip|Tab)\s*\d*\s*(?:Ultra|FE|Plus|Classic)?|"
    r"Pixel\s*(?:Watch\s*\d*|\d+(?:\s*(?:Pro|Fold|a))?)|PlayStation\s*\d?|PS[456]|Xbox(?:\s+Series\s+[XS])?|"
    r"Nintendo\s+Switch\s*\d?|Steam\s+Deck|GTA\s*(?:VI|6)|RTX\s*\d{4}(?:\s*(?:Ti|Super))?|"
    r"Ryzen\s*\d+|Snapdragon\s*\d+(?:\s*Elite|\s*Gen\s*\d)?|ChatGPT|GPT-\d\w*|Claude\s*\d*(?:\.\d)?|"
    r"Gemini\s*\d*(?:\.\d)?|iOS\s*\d+|Android\s*\d+|Starship|Artemis|Blackwell|Rubin|"
    r"Instagram(?:\s+for\s+TV)?|WhatsApp|Threads|Apple|NVIDIA|OpenAI|Google|Meta|Sony|Microsoft|Samsung|AMD|Intel)(?:['’]s)?\b",
    re.I,
)


class _HTMLTextExtractor(HTMLParser):
    """Extract readable plain text from HTML fragments in RSS descriptions."""

    _BLOCK_TAGS = frozenset({"p", "div", "br", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"})
    _IGNORED_TAGS = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignore_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        if lowered in self._IGNORED_TAGS:
            self._ignore_depth += 1
        elif lowered in self._BLOCK_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in self._IGNORED_TAGS and self._ignore_depth > 0:
            self._ignore_depth -= 1
        elif lowered in self._BLOCK_TAGS:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def clean_text(text: str) -> str:
    """Normalize whitespace/Unicode and strip invisible format chars or link-hint artifacts."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s*\(\s*opens in a new (?:window|tab)\s*\)", "", text, flags=re.I)
    text = "".join(
        char for char in text
        if char not in "\ufeff\ufffe\uffff" and unicodedata.category(char) not in {"Cs", "Cf"}
    )
    return " ".join(text.split())


def extract_plain_text(raw_html: str) -> str:
    """Strip HTML tags and decode entities from RSS summaries."""
    if not raw_html:
        return ""
    parser = _HTMLTextExtractor()
    parser.feed(raw_html)
    parser.close()
    return clean_text(unescape(parser.text()))


def post_weight(text: str) -> int:
    """Conservative Threads length budget: max of UTF-8 bytes and code points."""
    return max(len(text), len(text.encode("utf-8")))


def shorten(text: str, limit: int) -> str:
    """Prefer a sentence or word boundary when text needs truncation."""
    if post_weight(text) <= limit:
        return text
    if limit <= 1:
        return "…"[:limit]
    shortened = text[:limit]
    while shortened and post_weight(shortened + "…") > limit:
        shortened = shortened[:-1]
    for sep in (". ", "! ", "? "):
        idx = shortened.rfind(sep)
        if idx >= max(40, len(shortened) // 2):
            return shortened[: idx + 1].strip()
    if " " in shortened:
        shortened = shortened.rsplit(" ", 1)[0]
    return shortened.rstrip(" ,;:-") + "…"


def clean_line(text: str) -> str:
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip('"“”')
    return cleaned


def shorten_clean(text: str, limit: int) -> str:
    text = clean_line(text)
    if len(text) <= limit:
        return text
    cut = text[: max(10, limit - 1)].rstrip()
    for sep in (". ", "! ", "? "):
        idx = cut.rfind(sep)
        if idx >= max(24, len(cut) // 2):
            return cut[: idx + 1].strip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "…"


def strip_invisible(text: str) -> str:
    cleaned = re.sub(r"\s*\(\s*opens in a new (?:window|tab)\s*\)", "", text, flags=re.I)
    return " ".join(
        "".join(ch for ch in cleaned if unicodedata.category(ch) not in {"Cs", "Cf"}).split()
    )
