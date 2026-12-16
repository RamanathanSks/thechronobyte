"""Color system: derive a live palette from publisher theme + photos, and CSS tokens from it.
"""
from __future__ import annotations

import colorsys
import math

from PIL import Image

from poster.utils.imaging import flatten_to_rgb


def _hsv_to_rgb_int(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def _rgb_to_hsv(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    return colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)


def _tune_accent(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Preserve scraped hue while ensuring crisp readable contrast on dark & light cards."""
    h, s, v = _rgb_to_hsv(rgb)
    return _hsv_to_rgb_int(h, max(0.46, min(0.88, s)), max(0.56, min(0.88, v)))


def _tune_wash(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    h, s, v = _rgb_to_hsv(rgb)
    return _hsv_to_rgb_int(h, max(0.28, min(0.66, s)), max(0.46, min(0.76, v)))


def _tune_deep(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    h, s, _ = _rgb_to_hsv(rgb)
    return _hsv_to_rgb_int(h, max(0.22, min(0.56, s if s > 0.08 else 0.25)), 0.17)


def _tune_highlight(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    h, s, _ = _rgb_to_hsv(rgb)
    return _hsv_to_rgb_int(h, max(0.32, min(0.72, s if s > 0.1 else 0.45)), 0.88)


def _surface_tones_from_hue(h: float, scraped_bgs: list[tuple[int, int, int]]) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Derive custom-tinted dark ink, light paper, and warm buff paper harmonized to the source."""
    dark_bg = _hsv_to_rgb_int(h, 0.24, 0.10)
    light_bg = _hsv_to_rgb_int(h, 0.045, 0.965)
    buff_bg = _hsv_to_rgb_int((h + 0.04) % 1.0, 0.095, 0.935)
    for bg in scraped_bgs:
        luma = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        bh, bs, bv = _rgb_to_hsv(bg)
        if 8 <= luma <= 52:
            dark_bg = _hsv_to_rgb_int(bh, min(0.35, bs), max(0.08, min(0.16, bv)))
            break
    for bg in scraped_bgs:
        luma = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        bh, bs, bv = _rgb_to_hsv(bg)
        if 225 <= luma <= 252 and bs >= 0.02:
            light_bg = _hsv_to_rgb_int(bh, min(0.07, bs), max(0.94, min(0.98, bv)))
            break
    return dark_bg, light_bg, buff_bg


def _extract_photo_clusters(img: Image.Image, n_colors: int = 10) -> list[tuple[int, tuple[int, int, int]]]:
    """Extract dominant RGB clusters from a source photograph using Pillow median-cut."""
    rgb = flatten_to_rgb(img, (240, 238, 232)).resize((64, 64), Image.Resampling.BILINEAR)
    quant = rgb.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT)
    raw_pal = quant.getpalette() or []
    counts = quant.getcolors(maxcolors=n_colors + 4) or []
    clusters: list[tuple[int, tuple[int, int, int]]] = []
    for count, idx in sorted(counts, reverse=True):
        base = idx * 3
        if base + 2 < len(raw_pal):
            clusters.append((count, (raw_pal[base], raw_pal[base + 1], raw_pal[base + 2])))
    return clusters


def _pick_distinct_color(
    candidates: list[tuple[int, int, int]],
    avoid: tuple[int, int, int],
    min_hue_gap: float = 0.09,
) -> tuple[int, int, int] | None:
    ah, _, _ = _rgb_to_hsv(avoid)
    for rgb in candidates:
        h, s, v = _rgb_to_hsv(rgb)
        gap = min(abs(h - ah), 1.0 - abs(h - ah))
        if s >= 0.18 and v >= 0.20 and gap >= min_hue_gap:
            return rgb
    return None


def resolve_live_palette(
    source_images: list[dict],
    source_theme: dict | None,
    seed: int,
) -> dict:
    """Build a complete color palette dynamically from scraped source CSS + hero photo."""
    theme = source_theme if isinstance(source_theme, dict) else {}
    scraped_accents = [tuple(int(v) for v in c) for c in (theme.get("accents") or []) if len(c) == 3]
    scraped_bgs = [tuple(int(v) for v in c) for c in (theme.get("backgrounds") or []) if len(c) == 3]

    photo_chromatic: list[tuple[int, int, int]] = []
    photo_darks: list[tuple[int, int, int]] = []
    if source_images:
        clusters = _extract_photo_clusters(source_images[0]["image"])
        scored = []
        for count, rgb in clusters:
            _, s, v = _rgb_to_hsv(rgb)
            if v <= 0.34:
                photo_darks.append(rgb)
            if s >= 0.18 and 0.16 <= v <= 0.96:
                score = (s ** 1.2) * (0.35 + 0.65 * v) * math.log(count + 2.0)
                scored.append((score, rgb))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        photo_chromatic = [rgb for _, rgb in scored]

    origin_parts: list[str] = []
    if scraped_accents:
        origin_parts.append("scraped_css")
    if photo_chromatic:
        origin_parts.append("source_photo")

    # Prioritize live scraped CSS accents & source photo clusters; only fall back algorithmically if bare offline dict.
    if photo_chromatic and scraped_accents:
        # Rotate seamlessly between hero photo's vibrant anchor and webpage brand accent.
        primary_raw = photo_chromatic[0] if seed % 2 == 0 else scraped_accents[0]
        pool = scraped_accents + photo_chromatic
    elif photo_chromatic:
        primary_raw = photo_chromatic[0]
        pool = photo_chromatic
    elif scraped_accents:
        primary_raw = scraped_accents[0]
        pool = scraped_accents
    else:
        origin_parts.append("algorithmic_hsv")
        hue = ((seed * 137) % 360) / 360.0
        primary_raw = _hsv_to_rgb_int(hue, 0.72, 0.80)
        pool = [
            _hsv_to_rgb_int((hue + 0.08) % 1.0, 0.54, 0.70),
            _hsv_to_rgb_int((hue + 0.56) % 1.0, 0.58, 0.86),
        ]

    accent = _tune_accent(primary_raw)
    ah, _, _ = _rgb_to_hsv(accent)
    secondary_raw = _pick_distinct_color(pool, accent, min_hue_gap=0.07) or _hsv_to_rgb_int((ah + 0.09) % 1.0, 0.52, 0.72)
    wash = _tune_wash(secondary_raw)

    highlight_raw = _pick_distinct_color(pool, secondary_raw, min_hue_gap=0.14) or _hsv_to_rgb_int((ah + 0.42) % 1.0, 0.56, 0.88)
    highlight = _tune_highlight(highlight_raw)

    deep_raw = photo_darks[0] if photo_darks else primary_raw
    deep = _tune_deep(deep_raw)
    dark_surface, light_surface, buff_surface = _surface_tones_from_hue(ah, scraped_bgs)

    return {
        "accent": accent,
        "wash": wash,
        "deep": deep,
        "highlight": highlight,
        "dark_surface": dark_surface,
        "light_surface": light_surface,
        "buff_surface": buff_surface,
        "origin": "+".join(origin_parts),
    }


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def ch(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def derive_css_tokens(palette: dict, style: str) -> dict[str, str]:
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
