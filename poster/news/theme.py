"""Extract a publisher's visual theme (accent colors, fonts) from article HTML and CSS.
"""
from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urljoin

import requests

from poster.news.http import approved_url
from poster.news.parsing import ArticleEvidence

MAX_CSS_BYTES = 350_000
_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB_COLOR_RE = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*[\d.]+)?\s*\)", re.I)


_CSS_ACCENT_VAR_RE = re.compile(
    r"--[a-z0-9_-]*(?:accent|brand|primary|highlight|theme|link|cta|tint|fill)[a-z0-9_-]*\s*:\s*([^;}{]+)",
    re.I,
)


_CSS_BG_DECL_RE = re.compile(
    r"(?:--[a-z0-9_-]*(?:bg|background|surface|canvas)[a-z0-9_-]*|background(?:-color)?)\s*:\s*([^;}{]+)",
    re.I,
)


_FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;}{]+)", re.I)


def _parse_rgb_token(token: str) -> tuple[int, int, int] | None:
    """Parse #rgb, #rrggbb, or rgb(r,g,b) into an (R, G, B) tuple."""
    text = token.strip()
    m_hex = _HEX_COLOR_RE.search(text)
    if m_hex:
        h = m_hex.group(0)[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    m_rgb = _RGB_COLOR_RE.search(text)
    if m_rgb:
        vals = tuple(int(m_rgb.group(i)) for i in (1, 2, 3))
        if all(0 <= v <= 255 for v in vals):
            return vals
    return None


def _color_chroma(rgb: tuple[int, int, int]) -> int:
    return max(rgb) - min(rgb)


def _color_luma(rgb: tuple[int, int, int]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def parse_css_theme_tokens(css_text: str) -> dict:
    """Extract chromatic accents, dark/light surfaces, and serif/sans hints from raw CSS."""
    accent_counts: Counter[tuple[int, int, int]] = Counter()
    bg_counts: Counter[tuple[int, int, int]] = Counter()

    for match in _CSS_ACCENT_VAR_RE.finditer(css_text):
        rgb = _parse_rgb_token(match.group(1))
        if rgb and _color_chroma(rgb) >= 32:
            accent_counts[rgb] += 4

    for match in _CSS_BG_DECL_RE.finditer(css_text):
        rgb = _parse_rgb_token(match.group(1))
        if rgb:
            bg_counts[rgb] += 2

    for match in _HEX_COLOR_RE.finditer(css_text[:200_000]):
        rgb = _parse_rgb_token(match.group(0))
        if rgb and _color_chroma(rgb) >= 36:
            accent_counts[rgb] += 1

    serif_hits = 0
    sans_hits = 0
    for match in _FONT_FAMILY_RE.finditer(css_text[:200_000]):
        val = match.group(1).lower()
        if any(k in val for k in ("georgia", "garamond", "times", "merriweather", "playfair", "tiempos", "newsreader", "serif")) and "sans-serif" not in val:
            serif_hits += 1
        elif any(k in val for k in ("inter", "helvetica", "arial", "sf pro", "roboto", "sans-serif", "segoe", "geist", "sohne")):
            sans_hits += 1

    font_hint = ""
    if serif_hits > sans_hits and serif_hits > 0:
        font_hint = "serif"
    elif sans_hits > 0:
        font_hint = "sans"

    return {
        "accents": [list(rgb) for rgb, _ in accent_counts.most_common(6)],
        "backgrounds": [list(rgb) for rgb, _ in bg_counts.most_common(4)],
        "font_hint": font_hint,
    }


def extract_source_theme(parser: ArticleEvidence, base_url: str, allowed_host: str) -> dict:
    """Build a structured live theme summary directly from the verified source HTML."""
    meta_rgbs = [rgb for raw in parser.theme_colors if (rgb := _parse_rgb_token(raw)) is not None]
    css_blob = "\n".join(parser.inline_css_parts)
    parsed_css = parse_css_theme_tokens(css_blob)

    svg_counts: Counter[tuple[int, int, int]] = Counter()
    for raw in parser.svg_colors:
        rgb = _parse_rgb_token(raw)
        if rgb and _color_chroma(rgb) >= 36:
            svg_counts[rgb] += 1

    accents: list[list[int]] = []
    seen: set[tuple[int, int, int]] = set()
    for candidate in (
        [rgb for rgb in meta_rgbs if _color_chroma(rgb) >= 30]
        + [tuple(c) for c in parsed_css["accents"]]
        + [rgb for rgb, _ in svg_counts.most_common(4)]
    ):
        if candidate not in seen:
            seen.add(candidate)
            accents.append(list(candidate))

    backgrounds: list[list[int]] = []
    seen_bg: set[tuple[int, int, int]] = set()
    for candidate in meta_rgbs + [tuple(c) for c in parsed_css["backgrounds"]]:
        if candidate not in seen_bg:
            seen_bg.add(candidate)
            backgrounds.append(list(candidate))

    polarity = ""
    if any("dark" in cs and "light" not in cs for cs in parser.color_schemes):
        polarity = "dark"
    elif meta_rgbs:
        polarity = "dark" if _color_luma(meta_rgbs[0]) < 115 else "light"
    elif backgrounds:
        polarity = "dark" if _color_luma(tuple(backgrounds[0])) < 115 else "light"

    stylesheets: list[str] = []
    for raw_href in parser.stylesheet_urls:
        full_url = urljoin(base_url, raw_href)
        if full_url not in stylesheets and approved_url(full_url, allowed_host):
            stylesheets.append(full_url)

    return {
        "polarity": polarity,
        "accents": accents[:6],
        "backgrounds": backgrounds[:4],
        "font_hint": parsed_css["font_hint"],
        "stylesheet_urls": stylesheets[:3],
    }


def enrich_theme_from_stylesheets(theme: dict, allowed_host: str, contact: str, max_sheets: int = 2) -> dict:
    """Optionally scrape up to 2 approved same-domain stylesheets to enrich live source colors."""
    merged = {
        "polarity": theme.get("polarity", ""),
        "accents": list(theme.get("accents") or []),
        "backgrounds": list(theme.get("backgrounds") or []),
        "font_hint": theme.get("font_hint", ""),
        "stylesheet_urls": list(theme.get("stylesheet_urls") or []),
    }
    if len(merged["accents"]) >= 3 and merged["font_hint"]:
        return merged

    seen_acc = {tuple(c) for c in merged["accents"]}
    seen_bg = {tuple(c) for c in merged["backgrounds"]}
    fetched = 0
    for url in merged["stylesheet_urls"]:
        if fetched >= max_sheets or not approved_url(url, allowed_host):
            continue
        try:
            with requests.get(
                url,
                headers={"User-Agent": f"DailyTechNewsBot/1.0 ({contact})"},
                timeout=(3, 5),
                allow_redirects=False,
                stream=True,
            ) as resp:
                if resp.status_code != 200:
                    continue
                chunks, size = [], 0
                for chunk in resp.iter_content(32768):
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= MAX_CSS_BYTES:
                        break
                css_text = b"".join(chunks).decode("utf-8", errors="ignore")
            fetched += 1
            tokens = parse_css_theme_tokens(css_text)
            for c in tokens["accents"]:
                tup = tuple(c)
                if tup not in seen_acc:
                    seen_acc.add(tup)
                    merged["accents"].append(c)
            for c in tokens["backgrounds"]:
                tup = tuple(c)
                if tup not in seen_bg:
                    seen_bg.add(tup)
                    merged["backgrounds"].append(c)
            if not merged["font_hint"] and tokens["font_hint"]:
                merged["font_hint"] = tokens["font_hint"]
            if not merged["polarity"] and merged["backgrounds"]:
                merged["polarity"] = "dark" if _color_luma(tuple(merged["backgrounds"][0])) < 115 else "light"
        except (requests.RequestException, ValueError):
            continue
    merged["accents"] = merged["accents"][:6]
    merged["backgrounds"] = merged["backgrounds"][:4]
    return merged
