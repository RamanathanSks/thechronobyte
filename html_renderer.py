"""Render bespoke 1080x1350 (4:5) viral Instagram carousels via HTML5/CSS3 + headless Chrome.

Produces 7 genuinely distinct modern Instagram design systems (Pubity/Complex photo
posters with inline accent highlights, Hypebeast marker blocks, Verge/Wired editorial
magazines, Apple/Nothing dark Bento grids, gaming cinema posters, Swiss brutalist
posters, and clean breaking-news social drops) with zero repetitive newsletter chrome.
"""

from __future__ import annotations

import base64
import colorsys
from concurrent.futures import ThreadPoolExecutor
import html
import io
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

from PIL import Image

LOGGER = logging.getLogger(__name__)

CARD_WIDTH = 1080
CARD_HEIGHT = 1350

GOOGLE_FONTS_LINK = (
    "https://fonts.googleapis.com/css2?"
    "family=Anton&"
    "family=Instrument+Serif:ital@0;1&"
    "family=JetBrains+Mono:wght@500;700&"
    "family=Plus+Jakarta+Sans:wght@400;500;600;700;800&"
    "family=Space+Grotesk:wght@500;600;700&"
    "family=Syne:wght@700;800&display=swap"
)

_HIGHLIGHT_TOKEN_RE = re.compile(r"==([^=]+)==")


def find_chromium_binary() -> str | None:
    """Locate an installed Chrome / Chromium / Edge binary on Linux, macOS, or Windows."""
    override = os.getenv("CHROME_BIN", "").strip()
    if override and Path(override).is_file():
        return override

    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(name)
        if found:
            return found

    candidates = (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    )
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def ch(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def _derive_css_tokens(palette: dict, style: str) -> dict[str, str]:
    """Derive crisp high-contrast CSS tokens from the live scraped source/photo palette."""
    accent = tuple(int(v) for v in palette.get("accent", (245, 200, 32)))
    wash = tuple(int(v) for v in palette.get("wash", (80, 140, 230)))
    deep = tuple(int(v) for v in palette.get("deep", (12, 14, 20)))
    dark_surf = tuple(int(v) for v in palette.get("dark_surface", (10, 11, 15)))

    ah, as_, _ = colorsys.rgb_to_hsv(accent[0] / 255.0, accent[1] / 255.0, accent[2] / 255.0)
    # Vivid electric pop color guaranteed to shine on dark photography and noir canvases.
    pop_r, pop_g, pop_b = colorsys.hsv_to_rgb(ah, max(0.68, min(0.95, as_ + 0.14)), 0.98)
    pop_rgb = (int(round(pop_r * 255)), int(round(pop_g * 255)), int(round(pop_b * 255)))

    # Deeper vibrant accent for light canvases (e.g. swiss_brutalist).
    ink_r, ink_g, ink_b = colorsys.hsv_to_rgb(ah, max(0.72, min(0.96, as_ + 0.10)), 0.62)
    ink_accent_rgb = (int(round(ink_r * 255)), int(round(ink_g * 255)), int(round(ink_b * 255)))

    # Subtle ambient glow tinted from scraped hue.
    bg_r, bg_g, bg_b = colorsys.hsv_to_rgb(ah, 0.26, 0.06)
    obsidian_rgb = (int(round(bg_r * 255)), int(round(bg_g * 255)), int(round(bg_b * 255)))

    on_pop = "#090a0d" if _relative_luminance(pop_rgb) > 0.34 else "#ffffff"
    is_light_style = style == "swiss_brutalist"

    return {
        "pop": _rgb_to_hex(pop_rgb),
        "pop_rgb": f"{pop_rgb[0]}, {pop_rgb[1]}, {pop_rgb[2]}",
        "on_pop": on_pop,
        "ink_accent": _rgb_to_hex(ink_accent_rgb),
        "wash": _rgb_to_hex(wash),
        "wash_rgb": f"{wash[0]}, {wash[1]}, {wash[2]}",
        "deep": _rgb_to_hex(deep),
        "deep_rgb": f"{deep[0]}, {deep[1]}, {deep[2]}",
        "obsidian": _rgb_to_hex(obsidian_rgb),
        "obsidian_rgb": f"{obsidian_rgb[0]}, {obsidian_rgb[1]}, {obsidian_rgb[2]}",
        "dark_surface": _rgb_to_hex(dark_surf),
        "light_bg": "#f3f1ea",
        "is_light": "1" if is_light_style else "0",
    }


def _image_to_data_uri(img: Image.Image, max_dim: int = 1600) -> tuple[str, float]:
    """Encode a PIL Image into a self-contained JPEG data URI and return (uri, aspect_ratio)."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    aspect = w / max(1, h)
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=90, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}", aspect


def _format_highlighted_text(text: str, highlight_class: str = "hl") -> str:
    """Escape HTML safely while converting ==accent words== into styled spans."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    parts: list[str] = []
    pos = 0
    for match in _HIGHLIGHT_TOKEN_RE.finditer(raw):
        if match.start() > pos:
            parts.append(html.escape(raw[pos : match.start()]))
        inner = html.escape(match.group(1).strip())
        if inner:
            parts.append(f'<span class="{highlight_class}">{inner}</span>')
        pos = match.end()
    if pos < len(raw):
        parts.append(html.escape(raw[pos:]))
    return "".join(parts)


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


def _shared_css(tokens: dict[str, str], style: str, allow_remote_fonts: bool) -> str:
    font_import = f'<link rel="stylesheet" href="{GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""
    return f"""{font_import}
<style>
  :root {{
    --pop: {tokens['pop']};
    --pop-rgb: {tokens['pop_rgb']};
    --on-pop: {tokens['on_pop']};
    --ink-accent: {tokens['ink_accent']};
    --wash: {tokens['wash']};
    --wash-rgb: {tokens['wash_rgb']};
    --deep: {tokens['deep']};
    --deep-rgb: {tokens['deep_rgb']};
    --obsidian: {tokens['obsidian']};
    --obsidian-rgb: {tokens['obsidian_rgb']};
    --light-bg: {tokens['light_bg']};
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {CARD_WIDTH}px;
    height: {CARD_HEIGHT}px;
    overflow: hidden;
    background: var(--obsidian);
    color: #f6f7f9;
    font-family: 'Plus Jakarta Sans', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
    -webkit-font-smoothing: antialiased;
    text-rendering: geometricPrecision;
  }}
  .slide {{
    position: relative;
    width: {CARD_WIDTH}px;
    height: {CARD_HEIGHT}px;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    background: var(--obsidian);
  }}
  /* Subtle analog film grain via inline SVG turbulence */
  .grain::after {{
    content: "";
    position: absolute;
    inset: 0;
    pointer-events: none;
    opacity: 0.055;
    mix-blend-mode: overlay;
    background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
    z-index: 40;
  }}
  .photo-cover {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 34%;
    display: block;
    filter: contrast(1.05) saturate(1.06);
  }}
  .photo-smart {{
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #08090c;
  }}
  .photo-blur-bg {{
    position: absolute;
    inset: -30px;
    width: calc(100% + 60px);
    height: calc(100% + 60px);
    object-fit: cover;
    filter: blur(36px) brightness(0.42) saturate(1.25);
    transform: scale(1.08);
  }}
  .photo-contain-fg {{
    position: relative;
    z-index: 2;
    max-width: 90%;
    max-height: 86%;
    object-fit: contain;
    border-radius: 18px;
    box-shadow: 0 24px 70px rgba(0, 0, 0, 0.65);
  }}
  .abstract-backdrop {{
    width: 100%;
    height: 100%;
    background:
      radial-gradient(circle at 22% 24%, rgba(var(--pop-rgb), 0.36), transparent 52%),
      radial-gradient(circle at 82% 70%, rgba(var(--wash-rgb), 0.34), transparent 55%),
      linear-gradient(155deg, #0b0d14 0%, var(--deep) 55%, #06070a 100%);
  }}

  /* Minimal floating micro-chrome (ZERO newsletter mastheads or footer bars) */
  .top-chrome {{
    position: absolute;
    top: 44px;
    left: 52px;
    right: 52px;
    z-index: 30;
    display: flex;
    align-items: center;
    justify-content: space-between;
    pointer-events: none;
  }}
  .micro-tag {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 10px 20px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.68);
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    border: 1px solid rgba(255, 255, 255, 0.16);
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #ffffff;
  }}
  .micro-tag .dot {{
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--pop);
    box-shadow: 0 0 12px rgba(var(--pop-rgb), 0.9);
  }}
  .micro-tag.rumor {{
    background: rgba(245, 158, 11, 0.94);
    border-color: rgba(255, 255, 255, 0.25);
    color: #0b0905;
  }}
  .micro-tag.rumor .dot {{
    background: #0b0905;
    box-shadow: none;
  }}
  .micro-tag.light-tag {{
    background: #111216;
    color: #f6f5f0;
    border: none;
  }}
  .slide-counter {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.08em;
    color: rgba(255, 255, 255, 0.86);
    padding: 9px 16px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.56);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .slide-counter.light-counter {{
    background: rgba(17, 18, 22, 0.08);
    color: #141519;
    border-color: rgba(17, 18, 22, 0.16);
  }}

  .bottom-mark {{
    position: absolute;
    bottom: 34px;
    left: 54px;
    right: 54px;
    z-index: 30;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-family: 'Space Grotesk', sans-serif;
    font-size: 17px;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: rgba(255, 255, 255, 0.62);
  }}
  .bottom-mark.centered {{
    justify-content: center;
    gap: 18px;
  }}
  .bottom-mark.light-mark {{
    color: rgba(18, 20, 24, 0.58);
  }}
  .swipe-arrow {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.1em;
    color: rgba(255, 255, 255, 0.78);
  }}
  .swipe-arrow.light-arrow {{
    color: #121418;
  }}

  /* Highlight treatments per style */
  .hl {{
    color: var(--pop);
  }}
  .hl-glow {{
    color: var(--pop);
    text-shadow: 0 0 38px rgba(var(--pop-rgb), 0.32);
  }}
  .hl-marker {{
    display: inline;
    background: var(--pop);
    color: var(--on-pop);
    padding: 2px 14px 4px 14px;
    border-radius: 6px;
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }}
  .hl-serif {{
    font-family: 'Instrument Serif', Georgia, serif;
    font-style: italic;
    font-weight: 400;
    color: var(--pop);
    font-size: 1.14em;
    letter-spacing: -0.01em;
  }}
  .hl-swiss {{
    display: inline;
    background: var(--pop);
    color: var(--on-pop);
    padding: 0 12px 3px 12px;
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }}

  /* ======================================================================
     COVER SYSTEM 1: pubity_flash (Viral Full-Bleed Breaking Poster)
     ====================================================================== */
  .cover-pubity .bg-wrap {{
    position: absolute;
    inset: 0;
    z-index: 1;
  }}
  .cover-pubity .scrim {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      linear-gradient(180deg, rgba(6,7,10,0.48) 0%, rgba(6,7,10,0.0) 24%, rgba(6,7,10,0.12) 44%, rgba(6,7,10,0.82) 70%, rgba(6,7,10,0.97) 90%, #06070a 100%);
  }}
  .cover-pubity .content {{
    position: relative;
    z-index: 10;
    margin-top: auto;
    padding: 0 56px 104px 56px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}
  .cover-pubity .accent-rule {{
    width: 72px;
    height: 6px;
    border-radius: 3px;
    background: var(--pop);
    margin-bottom: 26px;
    box-shadow: 0 0 24px rgba(var(--pop-rgb), 0.7);
  }}
  .cover-pubity h1 {{
    font-family: 'Anton', Impact, 'Arial Black', sans-serif;
    font-weight: 400;
    text-transform: uppercase;
    line-height: 1.04;
    letter-spacing: 0.015em;
    color: #ffffff;
    text-shadow: 0 8px 34px rgba(0, 0, 0, 0.72);
    max-width: 960px;
  }}
  .cover-pubity .subline {{
    margin-top: 22px;
    font-size: 26px;
    font-weight: 500;
    line-height: 1.38;
    color: rgba(240, 242, 246, 0.84);
    max-width: 820px;
  }}

  /* ======================================================================
     COVER SYSTEM 2: complex_highlight (Hypebeast / Complex Marker Drop)
     ====================================================================== */
  .cover-complex .bg-wrap {{
    position: absolute;
    inset: 0;
    z-index: 1;
  }}
  .cover-complex .scrim {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      linear-gradient(180deg, rgba(8,8,12,0.52) 0%, rgba(8,8,12,0.06) 28%, rgba(8,8,12,0.22) 48%, rgba(8,8,12,0.88) 74%, #08080c 96%);
  }}
  .cover-complex .content {{
    position: relative;
    z-index: 10;
    margin-top: auto;
    padding: 0 58px 104px 58px;
  }}
  .cover-complex h1 {{
    font-family: 'Syne', 'Plus Jakarta Sans', sans-serif;
    font-weight: 800;
    line-height: 1.14;
    letter-spacing: -0.025em;
    color: #ffffff;
    text-shadow: 0 6px 26px rgba(0, 0, 0, 0.55);
  }}
  .cover-complex .subline {{
    margin-top: 22px;
    font-size: 25px;
    font-weight: 500;
    line-height: 1.4;
    color: rgba(236, 238, 244, 0.84);
    max-width: 860px;
  }}

  /* ======================================================================
     COVER SYSTEM 3: verge_magazine (Editorial Serif + Grotesk Magazine)
     ====================================================================== */
  .cover-verge .bg-wrap {{
    position: absolute;
    inset: 0;
    z-index: 1;
  }}
  .cover-verge .scrim {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      radial-gradient(circle at 50% 25%, transparent 20%, rgba(8,10,15,0.45) 100%),
      linear-gradient(180deg, rgba(8,10,15,0.45) 0%, transparent 25%, rgba(8,10,15,0.18) 46%, rgba(8,10,15,0.88) 73%, #080a0f 94%);
  }}
  .cover-verge .content {{
    position: relative;
    z-index: 10;
    margin-top: auto;
    padding: 0 60px 104px 60px;
  }}
  .cover-verge h1 {{
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-weight: 800;
    line-height: 1.08;
    letter-spacing: -0.035em;
    color: #ffffff;
  }}
  .cover-verge .subline {{
    margin-top: 24px;
    padding-left: 20px;
    border-left: 3px solid var(--pop);
    font-size: 25px;
    font-weight: 400;
    line-height: 1.42;
    color: rgba(235, 238, 244, 0.86);
    max-width: 840px;
  }}

  /* ======================================================================
     COVER SYSTEM 4: cyber_bento (Apple / Nothing Dark Studio Showcase)
     ====================================================================== */
  .cover-bento {{
    background:
      radial-gradient(circle at 18% 12%, rgba(var(--pop-rgb), 0.24), transparent 46%),
      radial-gradient(circle at 86% 84%, rgba(var(--wash-rgb), 0.22), transparent 50%),
      #07080d;
    padding: 118px 52px 92px 52px;
    gap: 34px;
  }}
  .cover-bento .hero-frame {{
    width: 100%;
    flex: 1 1 auto;
    min-height: 580px;
    border-radius: 30px;
    overflow: hidden;
    border: 1px solid rgba(255, 255, 255, 0.14);
    box-shadow: 0 36px 90px rgba(0, 0, 0, 0.65), 0 0 0 1px rgba(var(--pop-rgb), 0.12);
    background: #0d0f17;
  }}
  .cover-bento .copy-block {{
    flex: 0 0 auto;
  }}
  .cover-bento h1 {{
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-weight: 700;
    line-height: 1.07;
    letter-spacing: -0.03em;
    color: #ffffff;
  }}
  .cover-bento .subline {{
    margin-top: 18px;
    font-size: 24px;
    line-height: 1.4;
    color: rgba(218, 222, 232, 0.8);
  }}

  /* ======================================================================
     COVER SYSTEM 5: cinema_spotlight (Gaming / Film Poster Drop)
     ====================================================================== */
  .cover-cinema .bg-wrap {{
    position: absolute;
    inset: 0;
    z-index: 1;
  }}
  .cover-cinema .scrim {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      radial-gradient(ellipse at 50% 34%, rgba(var(--pop-rgb), 0.10) 0%, transparent 56%),
      linear-gradient(180deg, rgba(4,5,8,0.68) 0%, rgba(4,5,8,0.05) 26%, rgba(4,5,8,0.08) 48%, rgba(4,5,8,0.88) 76%, #040508 95%);
  }}
  .cover-cinema .content {{
    position: relative;
    z-index: 10;
    margin-top: auto;
    padding: 0 58px 110px 58px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
  }}
  .cover-cinema h1 {{
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-weight: 700;
    text-transform: uppercase;
    line-height: 1.04;
    letter-spacing: -0.015em;
    color: #ffffff;
    text-shadow: 0 12px 44px rgba(0, 0, 0, 0.85);
  }}
  .cover-cinema .subline {{
    margin-top: 20px;
    font-size: 24px;
    font-weight: 500;
    line-height: 1.4;
    color: rgba(232, 235, 242, 0.8);
    max-width: 820px;
  }}

  /* ======================================================================
     COVER SYSTEM 6: swiss_brutalist (High-Contrast Bone Swiss Poster)
     ====================================================================== */
  .cover-swiss {{
    background: var(--light-bg);
    color: #111216;
  }}
  .cover-swiss .top-text {{
    padding: 118px 52px 34px 52px;
    flex: 0 0 auto;
  }}
  .cover-swiss h1 {{
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-weight: 700;
    line-height: 1.06;
    letter-spacing: -0.035em;
    color: #111216;
  }}
  .cover-swiss .subline {{
    margin-top: 16px;
    font-size: 24px;
    font-weight: 500;
    line-height: 1.38;
    color: rgba(17, 18, 22, 0.72);
  }}
  .cover-swiss .photo-slab {{
    flex: 1 1 auto;
    margin: 0 36px 86px 36px;
    border-radius: 18px;
    overflow: hidden;
    border: 2.5px solid #111216;
  }}

  /* ======================================================================
     COVER SYSTEM 7: social_breaking (Clean Modern Breaking Social Drop)
     ====================================================================== */
  .cover-social {{
    background:
      radial-gradient(circle at 80% 10%, rgba(var(--pop-rgb), 0.16), transparent 44%),
      #0b0c10;
  }}
  .cover-social .top-text {{
    padding: 122px 54px 34px 54px;
    flex: 0 0 auto;
  }}
  .cover-social h1 {{
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-weight: 800;
    line-height: 1.1;
    letter-spacing: -0.03em;
    color: #ffffff;
  }}
  .cover-social .photo-slab {{
    flex: 1 1 auto;
    margin: 0 40px 88px 40px;
    border-radius: 26px;
    overflow: hidden;
    border: 1px solid rgba(255, 255, 255, 0.14);
    box-shadow: 0 26px 70px rgba(0, 0, 0, 0.55);
  }}

  /* ======================================================================
     INNER SLIDE LAYOUTS (Zero Corporate Boxes — Pure Modern IG Visual Beats)
     ====================================================================== */
  .inner-ambient {{
    position: absolute;
    inset: 0;
    z-index: 1;
    overflow: hidden;
  }}
  .inner-ambient img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    filter: blur(72px) brightness(0.24) saturate(1.3);
    transform: scale(1.22);
  }}
  .inner-ambient-overlay {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      radial-gradient(circle at 18% 18%, rgba(var(--pop-rgb), 0.16), transparent 48%),
      radial-gradient(circle at 85% 82%, rgba(var(--wash-rgb), 0.16), transparent 52%),
      rgba(7, 8, 12, 0.62);
  }}
  .inner-light {{
    background: var(--light-bg);
    color: #111216;
  }}

  /* Inner Layout A: photo_caption (Full-Bleed Secondary / Feature Photo Beat) */
  .inner-photo .bg-wrap {{
    position: absolute;
    inset: 0;
    z-index: 1;
  }}
  .inner-photo .scrim {{
    position: absolute;
    inset: 0;
    z-index: 2;
    background:
      linear-gradient(180deg, rgba(7,8,12,0.52) 0%, transparent 24%, rgba(7,8,12,0.16) 44%, rgba(7,8,12,0.90) 72%, #07080c 94%);
  }}
  .inner-photo .copy {{
    position: relative;
    z-index: 10;
    margin-top: auto;
    padding: 0 58px 104px 58px;
  }}
  .inner-kicker {{
    display: inline-block;
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 18px;
  }}
  .inner-light .inner-kicker {{
    color: var(--ink-accent);
  }}
  .inner-photo h2 {{
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-size: 56px;
    font-weight: 700;
    line-height: 1.08;
    letter-spacing: -0.025em;
    color: #ffffff;
  }}
  .inner-photo p {{
    margin-top: 20px;
    font-size: 29px;
    font-weight: 500;
    line-height: 1.44;
    color: rgba(236, 238, 244, 0.88);
    max-width: 920px;
  }}

  /* Inner Layout B: big_stat (Giant Keynote Hero Number) */
  .inner-stat .body-wrap {{
    position: relative;
    z-index: 10;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 120px 64px 110px 64px;
  }}
  .stat-figure {{
    font-family: 'Anton', 'Space Grotesk', sans-serif;
    font-size: 188px;
    line-height: 0.96;
    letter-spacing: -0.02em;
    color: var(--pop);
    text-shadow: 0 18px 60px rgba(var(--pop-rgb), 0.34);
    margin: 8px 0 20px 0;
  }}
  .inner-light .stat-figure {{
    color: #111216;
    text-shadow: none;
  }}
  .stat-label {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 32px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #ffffff;
    margin-bottom: 34px;
  }}
  .inner-light .stat-label {{
    color: var(--ink-accent);
  }}
  .stat-divider {{
    width: 96px;
    height: 5px;
    border-radius: 3px;
    background: var(--pop);
    margin-bottom: 34px;
  }}
  .inner-stat p {{
    font-size: 34px;
    font-weight: 500;
    line-height: 1.44;
    color: rgba(242, 244, 248, 0.92);
    max-width: 900px;
  }}
  .inner-light.inner-stat p {{
    color: #1d1f24;
  }}

  /* Inner Layout C: bento_facts (Modern Apple / Nothing Glass Bento Grid) */
  .inner-bento .body-wrap {{
    position: relative;
    z-index: 10;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 132px 54px 104px 54px;
  }}
  .inner-bento h2 {{
    font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    font-size: 52px;
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.028em;
    margin-bottom: 38px;
    color: #ffffff;
  }}
  .inner-light.inner-bento h2 {{
    color: #111216;
  }}
  .bento-grid {{
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 22px;
  }}
  .bento-tile {{
    padding: 36px 34px;
    border-radius: 26px;
    background: rgba(255, 255, 255, 0.065);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    border: 1px solid rgba(255, 255, 255, 0.13);
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    gap: 18px;
    min-height: 215px;
  }}
  .bento-tile.span-2 {{
    grid-column: span 2;
    min-height: 195px;
    background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.16) 0%, rgba(255, 255, 255, 0.06) 100%);
    border-color: rgba(var(--pop-rgb), 0.36);
  }}
  .inner-light .bento-tile {{
    background: #ffffff;
    border: 2px solid #111216;
  }}
  .inner-light .bento-tile.span-2 {{
    background: var(--pop);
    border-color: #111216;
  }}
  .bento-label {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 16px;
  }}
  .inner-light .bento-label {{
    color: var(--ink-accent);
  }}
  .inner-light .bento-tile.span-2 .bento-label {{
    color: var(--on-pop);
    opacity: 0.78;
  }}
  .bento-val {{
    font-size: 30px;
    font-weight: 600;
    line-height: 1.34;
    color: #f6f7fa;
  }}
  .inner-light .bento-val {{
    color: #111216;
  }}
  .inner-light .bento-tile.span-2 .bento-val {{
    color: var(--on-pop);
  }}

  /* Inner Layout D: bold_statement (Editorial Pull-Beat / High-Impact Statement) */
  .inner-statement .body-wrap {{
    position: relative;
    z-index: 10;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 130px 64px 110px 64px;
  }}
  .inner-statement h2 {{
    font-family: 'Syne', 'Space Grotesk', sans-serif;
    font-size: 66px;
    font-weight: 800;
    line-height: 1.1;
    letter-spacing: -0.025em;
    color: #ffffff;
  }}
  .inner-light.inner-statement h2 {{
    color: #111216;
  }}
  .inner-statement .accent-line {{
    width: 88px;
    height: 5px;
    background: var(--pop);
    border-radius: 3px;
    margin: 36px 0;
  }}
  .inner-statement p {{
    font-size: 32px;
    font-weight: 400;
    line-height: 1.46;
    color: rgba(236, 239, 246, 0.88);
    max-width: 900px;
  }}
  .inner-light.inner-statement p {{
    color: #202228;
  }}

  /* Inner Layout E: versus_split (Sharp Two-Side Contrast / Pros vs Catch) */
  .inner-versus .body-wrap {{
    position: relative;
    z-index: 10;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 132px 54px 104px 54px;
  }}
  .inner-versus h2 {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 52px;
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.025em;
    margin-bottom: 40px;
    color: #ffffff;
  }}
  .inner-light.inner-versus h2 {{
    color: #111216;
  }}
  .vs-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
  }}
  .vs-col {{
    padding: 40px 34px;
    border-radius: 26px;
    min-height: 350px;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    gap: 28px;
  }}
  .vs-col.left {{
    background: linear-gradient(160deg, rgba(var(--pop-rgb), 0.22) 0%, rgba(255,255,255,0.06) 100%);
    border: 1px solid rgba(var(--pop-rgb), 0.42);
  }}
  .vs-col.right {{
    background: rgba(255, 255, 255, 0.055);
    border: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .inner-light .vs-col.left {{
    background: var(--pop);
    color: var(--on-pop);
    border: 2px solid #111216;
  }}
  .inner-light .vs-col.right {{
    background: #ffffff;
    color: #111216;
    border: 2px solid #111216;
  }}
  .vs-tag {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 24px;
  }}
  .vs-col.right .vs-tag {{
    color: rgba(255, 255, 255, 0.72);
  }}
  .inner-light .vs-col.left .vs-tag {{
    color: var(--on-pop);
  }}
  .inner-light .vs-col.right .vs-tag {{
    color: #111216;
    opacity: 0.68;
  }}
  .vs-text {{
    font-size: 32px;
    font-weight: 600;
    line-height: 1.38;
    color: #ffffff;
  }}
  .inner-light .vs-col.left .vs-text {{
    color: var(--on-pop);
  }}
  .inner-light .vs-col.right .vs-text {{
    color: #111216;
  }}

  /* ======================================================================
     CLOSING SLIDE (Clean Conversational Closer — Zero Corporate Clutter)
     ====================================================================== */
  .inner-closer .body-wrap {{
    position: relative;
    z-index: 10;
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 130px 72px 110px 72px;
  }}
  .closer-eyebrow {{
    display: inline-block;
    padding: 10px 24px;
    border-radius: 999px;
    background: var(--pop);
    color: var(--on-pop);
    font-family: 'Space Grotesk', sans-serif;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    margin-bottom: 40px;
  }}
  .inner-closer h2 {{
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 62px;
    font-weight: 800;
    line-height: 1.14;
    letter-spacing: -0.03em;
    color: #ffffff;
    max-width: 900px;
  }}
  .inner-light.inner-closer h2 {{
    color: #111216;
  }}
  .closer-handle {{
    margin-top: 52px;
    display: inline-flex;
    align-items: center;
    gap: 14px;
    padding: 16px 30px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.16);
    font-family: 'Space Grotesk', sans-serif;
    font-size: 24px;
    font-weight: 700;
    color: #ffffff;
  }}
  .inner-light .closer-handle {{
    background: #111216;
    color: #f6f5f0;
    border-color: #111216;
  }}
  .closer-sub {{
    margin-top: 24px;
    font-size: 21px;
    font-weight: 500;
    color: rgba(226, 230, 238, 0.64);
  }}
  .inner-light .closer-sub {{
    color: rgba(17, 18, 22, 0.62);
  }}
</style>"""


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
    is_light = style == "swiss_brutalist"

    hl_class = {
        "pubity_flash": "hl-glow",
        "complex_highlight": "hl-marker",
        "verge_magazine": "hl-serif",
        "swiss_brutalist": "hl-swiss",
    }.get(style, "hl")
    headline_html = _format_highlighted_text(raw_hl, highlight_class=hl_class)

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


def _inner_backdrop(hero_uri: str | None, is_light: bool) -> str:
    if is_light:
        return ""
    if hero_uri:
        return (
            f'<div class="inner-ambient"><img src="{hero_uri}" alt="" /></div>'
            f'<div class="inner-ambient-overlay"></div>'
        )
    return '<div class="inner-ambient"><div class="abstract-backdrop"></div></div>'


def _render_inner_slide_html(
    *,
    style: str,
    slide: dict[str, Any],
    slide_idx: int,
    total_slides: int,
    handle: str,
    hero_uri: str | None,
    feature_photo: tuple[str, float] | None,
) -> str:
    layout = str(slide.get("layout") or "bold_statement")
    is_light = style == "swiss_brutalist" and layout != "photo_caption"
    kicker = html.escape(str(slide.get("kicker") or "").upper())
    hl_class = "hl-swiss" if is_light else ("hl-marker" if style == "complex_highlight" else ("hl-serif" if style == "verge_magazine" else "hl"))
    headline_html = _format_highlighted_text(str(slide.get("headline") or ""), highlight_class=hl_class)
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

    if layout == "photo_caption" and (feature_photo is not None or hero_uri is not None):
        uri, aspect = feature_photo if feature_photo is not None else (hero_uri, 1.5)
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
        stat_px = 188 if len(stat_val) <= 6 else (146 if len(stat_val) <= 10 else 112)
        return (
            f'<div class="slide grain inner-stat {light_cls}">'
            f"  {_inner_backdrop(hero_uri, is_light)}"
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
        tiles = list(slide["tiles"])[:4]
        tile_html_parts: list[str] = []
        for idx, t in enumerate(tiles):
            span_cls = " span-2" if (len(tiles) == 3 and idx == 0) or len(tiles) == 1 else ""
            tile_html_parts.append(
                f'<div class="bento-tile{span_cls}">'
                f'  <div class="bento-label">{html.escape(str(t["label"]))}</div>'
                f'  <div class="bento-val">{html.escape(str(t["value"]))}</div>'
                f"</div>"
            )
        return (
            f'<div class="slide grain inner-bento {light_cls}">'
            f"  {_inner_backdrop(hero_uri, is_light)}"
            f"  {top_chrome}"
            f'  <div class="body-wrap">'
            f'    <div class="inner-kicker">{kicker}</div>'
            f'    {f"<h2>{headline_html}</h2>" if headline_html else ""}'
            f'    <div class="bento-grid">{"".join(tile_html_parts)}</div>'
            f"  </div>"
            f"  {bottom_mark}"
            f"</div>"
        )

    if layout == "versus_split" and slide.get("left_text") and slide.get("right_text"):
        return (
            f'<div class="slide grain inner-versus {light_cls}">'
            f"  {_inner_backdrop(hero_uri, is_light)}"
            f"  {top_chrome}"
            f'  <div class="body-wrap">'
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

    # Default: bold_statement
    return (
        f'<div class="slide grain inner-statement {light_cls}">'
        f"  {_inner_backdrop(hero_uri, is_light)}"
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
    hero_uri: str | None,
) -> str:
    is_light = style == "swiss_brutalist"
    light_cls = "inner-light" if is_light else ""
    eyebrow = html.escape(str(closer.get("eyebrow") or "BE HONEST").upper())
    question = html.escape(str(closer.get("question") or "Worth the hype or skipping this?"))
    subtext = html.escape(str(closer.get("subtext") or ""))
    counter_cls = "slide-counter light-counter" if is_light else "slide-counter"

    return (
        f'<div class="slide grain inner-closer {light_cls}">'
        f"  {_inner_backdrop(hero_uri, is_light)}"
        f'  <div class="top-chrome"><div></div><div class="{counter_cls}">{total_slides:02d} / {total_slides:02d}</div></div>'
        f'  <div class="body-wrap">'
        f'    <div class="closer-eyebrow">{eyebrow}</div>'
        f'    <h2>{question}</h2>'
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
    max_slides: int = 5,
    allow_remote_fonts: bool | None = None,
) -> list[str]:
    """Build self-contained 1080x1350 HTML documents for a complete Instagram carousel."""
    if allow_remote_fonts is None:
        allow_remote_fonts = os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() != "false"

    style = str(storyboard.get("style") or "pubity_flash")
    tokens = _derive_css_tokens(palette, style)
    css = _shared_css(tokens, style, allow_remote_fonts=allow_remote_fonts)

    encoded_photos: list[tuple[str, float]] = [
        _image_to_data_uri(entry["image"])
        for entry in source_images
        if isinstance(entry, dict) and isinstance(entry.get("image"), Image.Image)
    ]
    hero_uri, hero_aspect = encoded_photos[0] if encoded_photos else (None, 1.5)
    extra_photos = encoded_photos[1:]

    if max_slides <= 1:
        cover_body = _render_cover_html(
            style=style,
            cover=storyboard.get("cover") or {},
            is_rumor=bool(topic.get("is_rumor")),
            hero_uri=hero_uri,
            hero_aspect=hero_aspect,
            handle=handle,
            total_slides=1,
            tokens=tokens,
        )
        return [_wrap_html_doc(cover_body, css)]

    inner_slides = list(storyboard.get("slides") or [])[: max(0, max_slides - 2)]
    total_slides = 2 + len(inner_slides)
    docs: list[str] = []

    docs.append(
        _wrap_html_doc(
            _render_cover_html(
                style=style,
                cover=storyboard.get("cover") or {},
                is_rumor=bool(topic.get("is_rumor")),
                hero_uri=hero_uri,
                hero_aspect=hero_aspect,
                handle=handle,
                total_slides=total_slides,
                tokens=tokens,
            ),
            css,
        )
    )

    photo_cursor = 0
    for idx, slide_spec in enumerate(inner_slides, start=2):
        feature_photo: tuple[str, float] | None = None
        if slide_spec.get("layout") == "photo_caption":
            if photo_cursor < len(extra_photos):
                feature_photo = extra_photos[photo_cursor]
                photo_cursor += 1
            elif hero_uri is not None:
                feature_photo = (hero_uri, hero_aspect)
        docs.append(
            _wrap_html_doc(
                _render_inner_slide_html(
                    style=style,
                    slide=slide_spec,
                    slide_idx=idx,
                    total_slides=total_slides,
                    handle=handle,
                    hero_uri=hero_uri,
                    feature_photo=feature_photo,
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
                hero_uri=hero_uri,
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
                for idx, (doc, dest) in enumerate(zip(html_docs, targets), start=1)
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
