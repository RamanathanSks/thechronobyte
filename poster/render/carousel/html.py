"""HTML/CSS carousel renderer (headless Chrome screenshots) with bespoke per-slide layouts.
"""
from __future__ import annotations

import html
import logging
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

from poster.ai.images import populate_unique_slide_images
from poster.render.browser import (
    GOOGLE_FONTS_LINK,
    find_chromium_binary,
    format_highlighted_text,
    image_to_data_uri,
)
from poster.render.carousel.constants import CARD_HEIGHT, CARD_WIDTH
from poster.render.palette import derive_css_tokens

LOGGER = logging.getLogger(__name__)

def _headline_font_px(headline: str, style: str) -> int:
    plain_len = len(headline.replace("==", "").strip())
    if style == "pubity_flash":
        if plain_len <= 36:
            return 94
        if plain_len <= 56:
            return 80
        if plain_len <= 78:
            return 68
        return 58
    if style in {"cinema_spotlight", "complex_highlight"}:
        if plain_len <= 38:
            return 80
        if plain_len <= 60:
            return 68
        if plain_len <= 82:
            return 58
        return 50
    if style == "swiss_brutalist":
        if plain_len <= 40:
            return 72
        if plain_len <= 62:
            return 60
        return 50
    # verge_magazine, cyber_bento, social_breaking
    if plain_len <= 42:
        return 72
    if plain_len <= 65:
        return 60
    if plain_len <= 85:
        return 52
    return 46


def _photo_layer_html(photo_uri: str | None, aspect: float, extra_class: str = "") -> str:
    """Render a smart photo layer: full-bleed cover normally, glass-framed contain for extreme ratios."""
    if not photo_uri:
        return '<div class="abstract-backdrop"></div>'
    if aspect < 0.62 or aspect > 1.92:
        return (
            f'<div class="photo-smart {extra_class}">'
            f'  <img class="photo-blur-bg" src="{photo_uri}" alt="" />'
            f'  <img class="photo-contain-fg" src="{photo_uri}" alt="" />'
            f"</div>"
        )
    return f'<img class="photo-cover {extra_class}" src="{photo_uri}" alt="" />'


@lru_cache(maxsize=1)
def _load_carousel_css() -> str:
    return Path(__file__).with_name("styles.css").read_text(encoding="utf-8")


def _shared_css(tokens: dict[str, str], _style: str, allow_remote_fonts: bool) -> str:
    font_import = f'<link rel="stylesheet" href="{GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""
    root_vars = (
        f"  :root {{\n"
        f"    --card-w: {CARD_WIDTH}px;\n"
        f"    --card-h: {CARD_HEIGHT}px;\n"
        f"    --pop: {tokens['pop']};\n"
        f"    --pop-rgb: {tokens['pop_rgb']};\n"
        f"    --on-pop: {tokens['on_pop']};\n"
        f"    --ink-accent: {tokens['ink_accent']};\n"
        f"    --wash: {tokens['wash']};\n"
        f"    --wash-rgb: {tokens['wash_rgb']};\n"
        f"    --deep: {tokens['deep']};\n"
        f"    --deep-rgb: {tokens['deep_rgb']};\n"
        f"    --obsidian: {tokens['obsidian']};\n"
        f"    --obsidian-rgb: {tokens['obsidian_rgb']};\n"
        f"    --light-bg: {tokens['light_bg']};\n"
        f"  }}\n"
    )
    return f"{font_import}\n<style>\n{root_vars}{_load_carousel_css()}</style>"


def _wrap_html_doc(body_html: str, css: str) -> str:
    # Includes a tiny deterministic overflow guard so long headlines never clip.
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={CARD_WIDTH}, initial-scale=1" />
{css}
</head>
<body>
{body_html}
<script>
  window.addEventListener('load', () => {{
    document.querySelectorAll('h1, .stat-figure').forEach(el => {{
      let size = parseFloat(getComputedStyle(el).fontSize);
      const maxH = el.tagName === 'H1' ? 500 : 240;
      let guard = 0;
      while ((el.scrollHeight > maxH || el.scrollWidth > el.clientWidth + 4) && size > 34 && guard < 18) {{
        size -= 3;
        el.style.fontSize = size + 'px';
        guard++;
      }}
    }});
  }});
</script>
</body>
</html>"""


def _render_cover_html(
    *,
    style: str,
    cover: dict[str, Any],
    is_rumor: bool,
    hero_uri: str | None,
    hero_aspect: float,
    handle: str,
    total_slides: int,
    tokens: dict[str, str],
) -> str:
    kicker = html.escape(str(cover.get("kicker") or "TECH").upper())
    raw_hl = str(cover.get("headline") or "").strip()
    subline = html.escape(str(cover.get("subline") or "").strip())
    h_size = _headline_font_px(raw_hl, style)
    is_light = style in {"swiss_brutalist", "zine_collage"}

    hl_class = {
        "pubity_flash": "hl-glow",
        "complex_highlight": "hl-marker",
        "verge_magazine": "hl-serif",
        "swiss_brutalist": "hl-swiss",
        "liquid_glass_2026": "hl-glow",
        "zine_collage": "hl-zine",
    }.get(style, "hl")
    headline_html = format_highlighted_text(raw_hl, highlight_class=hl_class)

    tag_cls = "micro-tag rumor" if is_rumor else ("micro-tag light-tag" if is_light else "micro-tag")
    counter_cls = "slide-counter light-counter" if is_light else "slide-counter"
    counter_html = f'<div class="{counter_cls}">01 / {total_slides:02d}</div>' if total_slides > 1 else ""
    top_chrome = (
        f'<div class="top-chrome">'
        f'  <div class="{tag_cls}"><span class="dot"></span>{kicker}</div>'
        f"  {counter_html}"
        f"</div>"
    )

    swipe_cls = "swipe-arrow light-arrow" if is_light else "swipe-arrow"
    swipe_html = f'<span class="{swipe_cls}">SWIPE →</span>' if total_slides > 1 else ""
    mark_cls = "bottom-mark light-mark" if is_light else ("bottom-mark centered" if style in {"pubity_flash", "cinema_spotlight"} and total_slides == 1 else "bottom-mark")
    bottom_mark = (
        f'<div class="{mark_cls}">'
        f"  <span>{html.escape(handle)}</span>"
        f"  {swipe_html}"
        f"</div>"
    )
    sub_html = f'<p class="subline">{subline}</p>' if subline else ""
    photo_html = _photo_layer_html(hero_uri, hero_aspect)

    if style == "pubity_flash":
        return (
            f'<div class="slide grain cover-pubity">'
            f'  <div class="bg-wrap">{photo_html}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="content">'
            f'    <div class="accent-rule"></div>'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "complex_highlight":
        return (
            f'<div class="slide grain cover-complex">'
            f'  <div class="bg-wrap">{photo_html}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="content">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "verge_magazine":
        return (
            f'<div class="slide grain cover-verge">'
            f'  <div class="bg-wrap">{photo_html}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="content">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "cyber_bento":
        return (
            f'<div class="slide grain cover-bento">'
            f"  {top_chrome}"
            f'  <div class="hero-frame">{photo_html}</div>'
            f'  <div class="copy-block">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "cinema_spotlight":
        return (
            f'<div class="slide grain cover-cinema">'
            f'  <div class="bg-wrap">{photo_html}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="content">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "swiss_brutalist":
        return (
            f'<div class="slide grain cover-swiss">'
            f"  {top_chrome}"
            f'  <div class="top-text">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f'  <div class="photo-slab">{photo_html}</div>'
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "liquid_glass_2026":
        return (
            f'<div class="slide grain cover-liquid">'
            f'  <div class="bg-wrap">{photo_html}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="liquid-glass-panel">'
            f'    <div class="liquid-eyebrow">SWIPE FOR FULL BREAKDOWN</div>'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if style == "zine_collage":
        return (
            f'<div class="slide grain cover-zine">'
            f'  <div class="zine-tape-strip"></div>'
            f"  {top_chrome}"
            f'  <div class="zine-frame">{photo_html}</div>'
            f'  <div class="zine-copy">'
            f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
            f"    {sub_html}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    # social_breaking (default clean modern breaking social card)
    return (
        f'<div class="slide grain cover-social">'
        f"  {top_chrome}"
        f'  <div class="top-text">'
        f'    <h1 style="font-size:{h_size}px;">{headline_html}</h1>'
        f"  </div>"
        f'  <div class="photo-slab">{photo_html}</div>'
        f"  {bottom_mark}"
        f"</div>"
    )


def _unique_mesh_backdrop(slide_idx: int, is_light: bool) -> str:
    """Distinct per-slide geometric mesh backdrop when running offline without an image for that slot."""
    if is_light:
        return ""
    spots = (
        ("16% 18%", "84% 78%", 145),
        ("82% 20%", "18% 82%", 210),
        ("24% 80%", "78% 22%", 305),
        ("74% 72%", "22% 26%", 175),
        ("50% 22%", "48% 86%", 255),
    )
    p1, p2, deg = spots[slide_idx % len(spots)]
    style_attr = (
        f"background:"
        f"radial-gradient(circle at {p1}, rgba(var(--pop-rgb), 0.24), transparent 50%),"
        f"radial-gradient(circle at {p2}, rgba(var(--wash-rgb), 0.22), transparent 54%),"
        f"linear-gradient({deg}deg, #090b11 0%, var(--deep) 55%, #050609 100%);"
    )
    return f'<div class="inner-mesh" style="{style_attr}"></div>'


_SVG_TOPIC_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("optics", ("camera", "aperture", "lens", "optic", "sensor", "photo", "bokeh", "48mp", "f/1.", "zoom")),
    ("silicon", ("chip", "gpu", "cpu", "silicon", "processor", "rtx", "ryzen", "snapdragon", "blackwell", "nm", "isp", "ram", "memory")),
    ("gaming", ("game", "gaming", "ps5", "ps6", "xbox", "switch", "fps", "controller", "console", "steam", "gta")),
    ("space", ("space", "nasa", "rocket", "orbit", "starship", "artemis", "satellite", "moon", "mars")),
    ("neural", ("ai", "llm", "neural", "gemini", "chatgpt", "claude", "model", "agent", "openai", "inference")),
    ("mobile", ("iphone", "galaxy", "pixel", "phone", "watch", "oled", "display", "battery", "mah", "120hz", "ios", "android")),
    ("waveform", ("audio", "speed", "benchmark", "performance", "fast", "hz", "bandwidth", "network", "5g", "wifi", "thunderbolt")),
    ("matrix", ("cloud", "security", "code", "developer", "open-source", "software", "update", "launch", "pro")),
)


def _pick_unique_svg_kind(context_text: str, slide_idx: int, used_kinds: set[str]) -> str:
    """Select the highest-relevance schematic motif that has NOT been used on any earlier slide."""
    low = context_text.lower()
    all_kinds = [k for k, _ in _SVG_TOPIC_KEYWORDS]
    scored = sorted(
        ((sum(1 for kw in kws if kw in low), -pos, kind) for pos, (kind, kws) in enumerate(_SVG_TOPIC_KEYWORDS)),
        reverse=True,
    )
    for score, _, kind in scored:
        if score > 0 and kind not in used_kinds:
            used_kinds.add(kind)
            return kind
    # Deterministic non-repeating fallback order.
    for offset in range(len(all_kinds)):
        cand = all_kinds[(slide_idx + offset) % len(all_kinds)]
        if cand not in used_kinds:
            used_kinds.add(cand)
            return cand
    return all_kinds[slide_idx % len(all_kinds)]


def _relatable_topic_svg_banner(
    context_text: str,
    slide_idx: int,
    is_light: bool,
    used_kinds: set[str] | None = None,
) -> str:
    """Render a sleek 100% topic-relatable, never-repeated vector schematic visual."""
    stroke = "#111216" if is_light else "#ffffff"
    bg = "#e8e5dc" if is_light else "#0b0d14"
    tracker = used_kinds if used_kinds is not None else set()
    kind = _pick_unique_svg_kind(context_text, slide_idx, tracker)

    grid = (
        f'<g stroke="{stroke}" stroke-opacity="0.07" stroke-width="1">'
        f'<line x1="0" y1="75" x2="972" y2="75"/><line x1="0" y1="150" x2="972" y2="150"/><line x1="0" y1="225" x2="972" y2="225"/>'
        f'<line x1="243" y1="0" x2="243" y2="300"/><line x1="486" y1="0" x2="486" y2="300"/><line x1="729" y1="0" x2="729" y2="300"/>'
        f"</g>"
    )

    if kind == "optics":
        art = (
            f'<circle cx="486" cy="150" r="116" fill="none" stroke="{stroke}" stroke-opacity="0.20" stroke-width="2"/>'
            f'<circle cx="486" cy="150" r="86" fill="none" stroke="var(--pop)" stroke-width="3"/>'
            f'<circle cx="486" cy="150" r="46" fill="rgba(var(--pop-rgb),0.20)" stroke="var(--pop)" stroke-width="2.5"/>'
            f'<polygon points="486,68 540,118 520,188 452,188 432,118" fill="none" stroke="{stroke}" stroke-opacity="0.6" stroke-width="2"/>'
            f'<line x1="280" y1="150" x2="394" y2="150" stroke="var(--pop)" stroke-width="2" stroke-dasharray="6 6"/>'
            f'<line x1="578" y1="150" x2="692" y2="150" stroke="var(--pop)" stroke-width="2" stroke-dasharray="6 6"/>'
        )
    elif kind == "silicon":
        traces = "".join(
            f'<line x1="{350 + i*34}" y1="38" x2="{350 + i*34}" y2="72" stroke="var(--pop)" stroke-width="3"/>'
            f'<line x1="{350 + i*34}" y1="228" x2="{350 + i*34}" y2="262" stroke="var(--pop)" stroke-width="3"/>'
            for i in range(9)
        )
        art = (
            f'<rect x="328" y="72" width="316" height="156" rx="18" fill="rgba(var(--pop-rgb),0.15)" stroke="var(--pop)" stroke-width="3"/>'
            f'<rect x="370" y="100" width="232" height="100" rx="10" fill="none" stroke="{stroke}" stroke-opacity="0.48" stroke-width="2"/>'
            f'<line x1="486" y1="100" x2="486" y2="200" stroke="var(--pop)" stroke-opacity="0.5" stroke-width="2"/>'
            f'<line x1="370" y1="150" x2="602" y2="150" stroke="var(--pop)" stroke-opacity="0.5" stroke-width="2"/>'
            f"{traces}"
        )
    elif kind == "gaming":
        art = (
            f'<rect x="332" y="76" width="308" height="148" rx="70" fill="rgba(var(--pop-rgb),0.15)" stroke="var(--pop)" stroke-width="3"/>'
            f'<circle cx="410" cy="150" r="26" fill="none" stroke="{stroke}" stroke-opacity="0.72" stroke-width="3"/>'
            f'<circle cx="556" cy="132" r="10" fill="var(--pop)"/><circle cx="582" cy="154" r="10" fill="{stroke}" fill-opacity="0.65"/>'
            f'<circle cx="532" cy="154" r="10" fill="{stroke}" fill-opacity="0.35"/><circle cx="556" cy="176" r="10" fill="var(--pop)" fill-opacity="0.55"/>'
        )
    elif kind == "space":
        art = (
            f'<ellipse cx="486" cy="160" rx="260" ry="76" fill="none" stroke="var(--pop)" stroke-width="2.5" stroke-dasharray="10 7"/>'
            f'<circle cx="486" cy="150" r="56" fill="rgba(var(--pop-rgb),0.22)" stroke="var(--pop)" stroke-width="3"/>'
            f'<circle cx="708" cy="122" r="13" fill="{stroke}"/><circle cx="288" cy="186" r="8" fill="var(--pop)"/>'
        )
    elif kind == "mobile":
        art = (
            f'<rect x="420" y="32" width="132" height="236" rx="24" fill="rgba(var(--pop-rgb),0.15)" stroke="var(--pop)" stroke-width="3"/>'
            f'<rect x="464" y="48" width="44" height="10" rx="5" fill="{stroke}" fill-opacity="0.7"/>'
            f'<circle cx="286" cy="150" r="54" fill="none" stroke="{stroke}" stroke-opacity="0.24" stroke-width="2"/>'
            f'<circle cx="686" cy="150" r="54" fill="none" stroke="var(--pop)" stroke-opacity="0.5" stroke-width="2"/>'
        )
    elif kind == "waveform":
        bars = "".join(
            f'<rect x="{250 + i*26}" y="{150 - h//2}" width="14" height="{h}" rx="7" '
            f'fill="{"var(--pop)" if i % 3 == 0 else stroke}" fill-opacity="{"0.95" if i % 3 == 0 else "0.38"}"/>'
            for i, h in enumerate((44, 82, 128, 68, 156, 192, 112, 174, 96, 148, 204, 134, 88, 162, 116, 72, 138, 94, 52))
        )
        art = bars
    elif kind == "matrix":
        cells = "".join(
            f'<rect x="{318 + c*58}" y="{62 + r*58}" width="42" height="42" rx="10" '
            f'fill="{"rgba(var(--pop-rgb),0.28)" if (r + c) % 2 == 0 else "none"}" '
            f'stroke="{"var(--pop)" if (r * c) % 2 == 0 else stroke}" stroke-opacity="0.55" stroke-width="2"/>'
            for r in range(3)
            for c in range(6)
        )
        art = cells
    else:
        art = (
            f'<line x1="336" y1="86" x2="486" y2="150" stroke="var(--pop)" stroke-width="2.5"/>'
            f'<line x1="336" y1="214" x2="486" y2="150" stroke="var(--pop)" stroke-width="2.5"/>'
            f'<line x1="486" y1="150" x2="640" y2="92" stroke="var(--pop)" stroke-width="2.5"/>'
            f'<line x1="486" y1="150" x2="640" y2="208" stroke="var(--pop)" stroke-width="2.5"/>'
            f'<circle cx="486" cy="150" r="28" fill="var(--pop)"/>'
            f'<circle cx="336" cy="86" r="14" fill="{stroke}"/><circle cx="336" cy="214" r="14" fill="{stroke}"/>'
            f'<circle cx="640" cy="92" r="14" fill="{stroke}"/><circle cx="640" cy="208" r="14" fill="{stroke}"/>'
        )

    return (
        f'<div class="inner-visual-window" data-svg-motif="{kind}" '
        f'style="background:radial-gradient(circle at 50% 50%, rgba(var(--pop-rgb),0.20), {bg} 78%);">'
        f'<svg viewBox="0 0 972 300" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">{grid}{art}</svg>'
        f"</div>"
    )


def _render_inner_slide_html(
    *,
    style: str,
    slide: dict[str, Any],
    slide_idx: int,
    total_slides: int,
    handle: str,
    slide_photo: tuple[str, float] | None,
    used_svg_kinds: set[str] | None = None,
) -> str:
    layout = str(slide.get("layout") or "bold_statement")
    has_photo = slide_photo is not None
    is_light = style == "swiss_brutalist" and layout != "photo_caption"
    kicker = html.escape(str(slide.get("kicker") or "").upper())
    hl_class = "hl-swiss" if is_light else ("hl-marker" if style == "complex_highlight" else ("hl-serif" if style == "verge_magazine" else "hl"))
    headline_html = format_highlighted_text(str(slide.get("headline") or ""), highlight_class=hl_class)
    body_text = html.escape(str(slide.get("body") or ""))

    counter_cls = "slide-counter light-counter" if is_light else "slide-counter"
    top_chrome = (
        f'<div class="top-chrome">'
        f"  <div></div>"
        f'  <div class="{counter_cls}">{slide_idx:02d} / {total_slides:02d}</div>'
        f"</div>"
    )
    swipe_cls = "swipe-arrow light-arrow" if is_light else "swipe-arrow"
    mark_cls = "bottom-mark light-mark" if is_light else "bottom-mark"
    bottom_mark = (
        f'<div class="{mark_cls}">'
        f"  <span>{html.escape(handle)}</span>"
        f'  <span class="{swipe_cls}">SWIPE →</span>'
        f"</div>"
    )
    light_cls = "inner-light" if is_light else ""
    photo_cls = "with-photo" if (has_photo or layout in {"bento_facts", "versus_split"}) else ""
    topic_ctx = f"{kicker} {slide.get('headline', '')} {slide.get('body', '')} {slide.get('image_prompt', '')}"

    if layout == "photo_caption" and slide_photo is not None:
        uri, aspect = slide_photo
        main_copy = (
            f'<h2>{headline_html}</h2>{f"<p>{body_text}</p>" if body_text else ""}'
            if headline_html
            else f'<h2 style="font-size:44px;line-height:1.22;">{body_text}</h2>'
        )
        return (
            f'<div class="slide grain inner-photo">'
            f'  <div class="bg-wrap">{_photo_layer_html(uri, aspect)}</div>'
            f'  <div class="scrim"></div>'
            f"  {top_chrome}"
            f'  <div class="copy">'
            f'    <div class="inner-kicker">{kicker}</div>'
            f"    {main_copy}"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if layout == "big_stat" and slide.get("stat"):
        stat_val = html.escape(str(slide["stat"]))
        stat_lbl = html.escape(str(slide.get("stat_label") or kicker))
        base_px = 152 if has_photo else 188
        stat_px = base_px if len(stat_val) <= 6 else (124 if len(stat_val) <= 10 else 98)
        top_visual = (
            f'<div class="inner-top-bleed">{_photo_layer_html(slide_photo[0], slide_photo[1])}</div>'
            if slide_photo is not None
            else _unique_mesh_backdrop(slide_idx, is_light)
        )
        return (
            f'<div class="slide grain inner-stat {light_cls} {photo_cls}">'
            f"  {top_visual}"
            f"  {top_chrome}"
            f'  <div class="body-wrap">'
            f'    <div class="inner-kicker">{kicker}</div>'
            f'    <div class="stat-figure" style="font-size:{stat_px}px;">{stat_val}</div>'
            f'    <div class="stat-label">{stat_lbl}</div>'
            f'    <div class="stat-divider"></div>'
            f'    <p>{body_text or headline_html}</p>'
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if layout == "bento_facts" and slide.get("tiles"):
        tiles = list(slide["tiles"])[: (3 if has_photo else 4)]
        tile_html_parts: list[str] = []
        for idx, t in enumerate(tiles):
            span_cls = " span-2" if (len(tiles) == 3 and idx == 0) or len(tiles) == 1 else ""
            tile_html_parts.append(
                f'<div class="bento-tile{span_cls}">'
                f'  <div class="bento-label">{html.escape(str(t["label"]))}</div>'
                f'  <div class="bento-val">{html.escape(str(t["value"]))}</div>'
                f"</div>"
            )
        window_html = (
            f'<div class="inner-visual-window">{_photo_layer_html(slide_photo[0], slide_photo[1])}</div>'
            if slide_photo is not None
            else _relatable_topic_svg_banner(topic_ctx, slide_idx, is_light, used_svg_kinds)
        )
        return (
            f'<div class="slide grain inner-bento {light_cls} {photo_cls}">'
            f"  {_unique_mesh_backdrop(slide_idx, is_light)}"
            f"  {top_chrome}"
            f'  <div class="body-wrap">'
            f"    {window_html}"
            f'    <div class="inner-kicker">{kicker}</div>'
            f'    {f"<h2>{headline_html}</h2>" if headline_html else ""}'
            f'    <div class="bento-grid">{"".join(tile_html_parts)}</div>'
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if layout == "versus_split" and slide.get("left_text") and slide.get("right_text"):
        window_html = (
            f'<div class="inner-visual-window">{_photo_layer_html(slide_photo[0], slide_photo[1])}</div>'
            if slide_photo is not None
            else _relatable_topic_svg_banner(topic_ctx, slide_idx, is_light, used_svg_kinds)
        )
        return (
            f'<div class="slide grain inner-versus {light_cls} {photo_cls}">'
            f"  {_unique_mesh_backdrop(slide_idx, is_light)}"
            f"  {top_chrome}"
            f'  <div class="body-wrap">'
            f"    {window_html}"
            f'    <div class="inner-kicker">{kicker}</div>'
            f'    {f"<h2>{headline_html}</h2>" if headline_html else ""}'
            f'    <div class="vs-grid">'
            f'      <div class="vs-col left">'
            f'        <div class="vs-tag">{html.escape(str(slide.get("left_label") or "PRO"))}</div>'
            f'        <div class="vs-text">{html.escape(str(slide["left_text"]))}</div>'
            f"      </div>"
            f'      <div class="vs-col right">'
            f'        <div class="vs-tag">{html.escape(str(slide.get("right_label") or "CATCH"))}</div>'
            f'        <div class="vs-text">{html.escape(str(slide["right_text"]))}</div>'
            f"      </div>"
            f"    </div>"
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    # Default: bold_statement (with its own dedicated top photo bleed when slide_photo exists!)
    top_visual = (
        f'<div class="inner-top-bleed">{_photo_layer_html(slide_photo[0], slide_photo[1])}</div>'
        if slide_photo is not None
        else _unique_mesh_backdrop(slide_idx, is_light)
    )
    return (
        f'<div class="slide grain inner-statement {light_cls} {photo_cls}">'
        f"  {top_visual}"
        f"  {top_chrome}"
        f'  <div class="body-wrap">'
        f'    <div class="inner-kicker">{kicker}</div>'
        f'    <h2>{headline_html or body_text}</h2>'
        f'    {f"<div class=accent-line></div><p>{body_text}</p>" if (body_text and headline_html) else ""}'
        f"  </div>"
        f"  {bottom_mark}"
        f"</div>"
    )


def _render_closer_html(
    *,
    style: str,
    closer: dict[str, Any],
    total_slides: int,
    handle: str,
    closer_photo: tuple[str, float] | None,
) -> str:
    is_light = style in {"swiss_brutalist", "zine_collage"} and closer_photo is None
    light_cls = "inner-light" if is_light else ""
    eyebrow = html.escape(str(closer.get("eyebrow") or "BE HONEST").upper())
    question = html.escape(str(closer.get("question") or "Worth the hype or skipping this?"))
    subtext = html.escape(str(closer.get("subtext") or ""))
    counter_cls = "slide-counter light-counter" if is_light else "slide-counter"

    backdrop_html = (
        f'<div class="closer-photo-bg">{_photo_layer_html(closer_photo[0], closer_photo[1])}</div>'
        f'<div class="closer-photo-scrim"></div>'
        if closer_photo is not None
        else _unique_mesh_backdrop(total_slides + 1, is_light)
    )

    return (
        f'<div class="slide grain inner-closer {light_cls}">'
        f"  {backdrop_html}"
        f'  <div class="top-chrome"><div></div><div class="{counter_cls}">{total_slides:02d} / {total_slides:02d}</div></div>'
        f'  <div class="body-wrap">'
        f'    <div class="closer-eyebrow">{eyebrow}</div>'
        f'    <h2>{question}</h2>'
        f'    <div class="closer-share-cta">🔖 SAVE FOR LATER  ·  ✈️ SEND TO A FRIEND</div>'
        f'    <div class="closer-handle">{html.escape(handle)}</div>'
        f'    {f"<div class=closer-sub>{subtext}</div>" if subtext else ""}'
        f"  </div>"
        f"</div>"
    )


def build_carousel_html_docs(
    topic: dict,
    storyboard: dict[str, Any],
    palette: dict,
    source_images: list[dict],
    *,
    handle: str = "@thechronobyte",
    max_slides: int = 10,
    allow_remote_fonts: bool | None = None,
    allow_ai_images: bool | None = None,
) -> list[str]:
    """Build self-contained 1080x1350 HTML documents with strictly unique visuals on every slide."""

    if allow_remote_fonts is None:
        allow_remote_fonts = os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() != "false"
    if allow_ai_images is None:
        raw_ai_img = os.getenv("ENABLE_AI_IMAGES", "").strip().lower()
        allow_ai_images = raw_ai_img == "true"

    style = str(storyboard.get("style") or "pubity_flash")
    tokens = derive_css_tokens(palette, style)
    css = _shared_css(tokens, style, allow_remote_fonts=allow_remote_fonts)

    unique_slots = populate_unique_slide_images(
        topic,
        storyboard,
        source_images,
        max_slides=max_slides,
        allow_ai_images=allow_ai_images,
    )
    encoded_slots: list[tuple[str, float] | None] = [
        image_to_data_uri(slot["image"]) if (isinstance(slot, dict) and isinstance(slot.get("image"), Image.Image)) else None
        for slot in unique_slots
    ]

    cover_uri, cover_aspect = encoded_slots[0] if (encoded_slots and encoded_slots[0] is not None) else (None, 1.5)

    if max_slides <= 1:
        cover_body = _render_cover_html(
            style=style,
            cover=storyboard.get("cover") or {},
            is_rumor=bool(topic.get("is_rumor")),
            hero_uri=cover_uri,
            hero_aspect=cover_aspect,
            handle=handle,
            total_slides=1,
            tokens=tokens,
        )
        return [_wrap_html_doc(cover_body, css)]

    inner_slides = list(storyboard.get("slides") or [])[: max(0, max_slides - 2)]
    total_slides = 2 + len(inner_slides)
    while len(encoded_slots) < total_slides:
        encoded_slots.append(None)

    docs: list[str] = [
        _wrap_html_doc(
            _render_cover_html(
                style=style,
                cover=storyboard.get("cover") or {},
                is_rumor=bool(topic.get("is_rumor")),
                hero_uri=cover_uri,
                hero_aspect=cover_aspect,
                handle=handle,
                total_slides=total_slides,
                tokens=tokens,
            ),
            css,
        )
    ]

    used_svg_kinds: set[str] = set()
    for idx, slide_spec in enumerate(inner_slides, start=2):
        docs.append(
            _wrap_html_doc(
                _render_inner_slide_html(
                    style=style,
                    slide=slide_spec,
                    slide_idx=idx,
                    total_slides=total_slides,
                    handle=handle,
                    slide_photo=encoded_slots[idx - 1],
                    used_svg_kinds=used_svg_kinds,
                ),
                css,
            )
        )

    docs.append(
        _wrap_html_doc(
            _render_closer_html(
                style=style,
                closer=storyboard.get("closer") or {},
                total_slides=total_slides,
                handle=handle,
                closer_photo=encoded_slots[total_slides - 1],
            ),
            css,
        )
    )
    return docs


def _screenshot_single_html(chrome_bin: str, html_doc: str, dest_jpg: Path, work_dir: Path, idx: int) -> Path:
    html_path = work_dir / f"slide-{idx:02d}.html"
    png_path = work_dir / f"slide-{idx:02d}.png"
    profile_dir = work_dir / f"profile-{idx:02d}"
    profile_dir.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html_doc, encoding="utf-8")

    cmd = [
        chrome_bin,
        "--headless=new",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--hide-scrollbars",
        "--disable-extensions",
        "--disable-background-networking",
        f"--user-data-dir={profile_dir}",
        f"--window-size={CARD_WIDTH},{CARD_HEIGHT}",
        "--force-device-scale-factor=1",
        "--virtual-time-budget=2500",
        f"--screenshot={png_path}",
        html_path.as_uri(),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    if result.returncode != 0 or not png_path.is_file():
        raise RuntimeError(f"Headless Chrome screenshot failed (rc={result.returncode}): {result.stderr[:200]}")

    with Image.open(png_path) as img:
        rgb = img.convert("RGB")
        if rgb.size != (CARD_WIDTH, CARD_HEIGHT):
            rgb = rgb.resize((CARD_WIDTH, CARD_HEIGHT), Image.Resampling.LANCZOS)
        dest_jpg.parent.mkdir(parents=True, exist_ok=True)
        rgb.save(dest_jpg, format="JPEG", quality=94, optimize=True)
    return dest_jpg


def render_html_docs_to_jpegs(
    html_docs: list[str],
    output_dir: str | Path,
    *,
    stem: str = "card",
    single_output_path: Path | None = None,
    chrome_bin: str | None = None,
) -> list[Path]:
    """Render 1080x1350 HTML slides into optimized JPEG files via parallel headless Chrome."""
    binary = chrome_bin or find_chromium_binary()
    if not binary:
        raise RuntimeError("No Chromium/Chrome/Edge binary available for HTML card rendering.")

    started = time.monotonic()
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    targets = (
        [single_output_path]
        if single_output_path is not None and len(html_docs) == 1
        else [out_dir / f"{stem}-{idx:02d}.jpg" for idx in range(1, len(html_docs) + 1)]
    )

    with tempfile.TemporaryDirectory(prefix="chronobyte_chrome_") as tmp:
        work_dir = Path(tmp)
        workers = min(4, max(1, len(html_docs)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_screenshot_single_html, binary, doc, dest, work_dir, idx)
                for idx, (doc, dest) in enumerate(zip(html_docs, targets, strict=True), start=1)
            ]
            paths = [f.result() for f in futures]

    sizes_kb = [round(p.stat().st_size / 1024.0, 1) for p in paths]
    LOGGER.info(
        "[4/6 Card] Rendered %d HTML/CSS JPEG slide(s) via headless Chrome (sizes_kb=%s, total=%.1f KB, %.2fs)",
        len(paths),
        sizes_kb,
        sum(sizes_kb),
        time.monotonic() - started,
    )
    return paths
