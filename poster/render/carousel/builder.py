"""Carousel entry point: choose HTML or Pillow renderer and produce the slide JPEGs.
"""
from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path

from PIL import Image

from poster.content.storyboard import VIRAL_STYLES, build_local_storyboard
from poster.render.browser import find_chromium_binary
from poster.render.carousel.constants import (
    CARD_HEIGHT,
    CARD_THEMES,
    CARD_WIDTH,
    THEME_ALIASES,
)
from poster.render.carousel.html import (
    build_carousel_html_docs,
    render_html_docs_to_jpegs,
)
from poster.render.carousel.primitives import analyze_image
from poster.render.carousel.slides import (
    render_closing_slide,
    render_cover,
    render_fact_grid_slide,
    render_photo_feature_slide,
    render_pull_quote_slide,
)
from poster.render.palette import resolve_live_palette
from poster.utils.seeds import story_seed
from poster.utils.text import strip_invisible

LOGGER = logging.getLogger(__name__)

_CONTINUATION_SECTIONS = (
    "KEY TAKEAWAYS",
    "INSIDE THE RELEASE",
    "CLOSER LOOK",
    "THE DETAILS",
)


def _split_long_block(text: str, target_chars: int = 230) -> list[str]:
    if len(text) <= target_chars + 65:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    if len(sentences) <= 1:
        return [text]
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        trial = f"{current} {sent}".strip()
        if current and len(trial) > target_chars:
            chunks.append(current)
            current = sent
        else:
            current = trial
    if current:
        if chunks and len(current) < 65:
            chunks[-1] = f"{chunks[-1]} {current}".strip()
        else:
            chunks.append(current)
    return chunks


def _build_body_blocks(
    topic: dict,
    max_blocks: int = 12,
    split_long: bool = False,
    target_chars: int = 230,
) -> list[str]:
    """Collect distinct source paragraphs + RSS lead without repeating the headline."""
    title_low = strip_invisible(topic["text"]).lower()
    summary = re.sub(r"\s*(?:\[\u2026\]|\[\.\.\.\]|…)$", "", (topic.get("summary") or "").strip())
    raw_items = list(topic.get("paragraphs") or []) + list(topic.get("content_blocks") or [])
    if summary:
        raw_items.append(summary)

    selected: list[str] = []
    for item in raw_items:
        cleaned = re.sub(r"\s*(?:\[\u2026\]|\[\.\.\.\]|…)$", "", strip_invisible(item)).strip()
        if not cleaned or len(cleaned) < 25:
            continue
        low = cleaned.lower()
        if low == title_low:
            continue
        if low.startswith(title_low) and len(cleaned) > len(title_low) + 20:
            cleaned = cleaned[len(title_low):].lstrip(" ,:—-")
            if cleaned:
                cleaned = cleaned[0].upper() + cleaned[1:]
                low = cleaned.lower()
        joined = " ".join(selected).lower()
        if low in joined or low[:55] in joined:
            continue
        if any(existing.lower() in low or existing.lower()[:55] == low[:55] for existing in selected):
            for idx, existing in enumerate(selected):
                if existing.lower() in low or existing.lower()[:55] == low[:55]:
                    if len(cleaned) > len(existing):
                        selected[idx] = cleaned
                    break
            continue
        pieces = _split_long_block(cleaned, target_chars=target_chars) if split_long else [cleaned]
        for piece in pieces:
            selected.append(piece)
            if len(selected) == max_blocks:
                return selected
    return selected


def coerce_source_images(source_images, topic: dict) -> list[dict]:
    """Normalize optional verified source photos into {'image': Image, 'credit': str} dicts."""
    raw_list = source_images if source_images is not None else topic.get("images") or []
    source_name = strip_invisible(topic.get("source") or "Source").upper()
    domain = strip_invisible(topic.get("allowed_host") or "").upper()
    default_credit = f"{source_name} ({domain})" if domain and domain not in source_name else source_name

    normalized: list[dict] = []
    for entry in raw_list:
        if isinstance(entry, Image.Image):
            normalized.append({"image": entry.copy(), "credit": default_credit})
        elif isinstance(entry, dict) and isinstance(entry.get("image"), Image.Image):
            host = strip_invisible(str(entry.get("source_host") or "")).upper()
            credit = strip_invisible(str(entry.get("credit") or "")).upper() or host or default_credit
            normalized.append({"image": entry["image"].copy(), "credit": credit})
    return normalized


def _compose_post_template(
    topic: dict,
    source_images: list[dict],
    source_theme: dict | None,
    seed: int,
    explicit_theme: str | None = None,
) -> dict:
    """Dynamically compose a unique per-post visual template recipe from source + photo + seed."""
    theme = source_theme if isinstance(source_theme, dict) else {}
    img_stats = analyze_image(source_images[0]["image"]) if source_images else None

    scraped_polarity = str(theme.get("polarity") or "").lower()
    if explicit_theme in THEME_ALIASES:
        layout, mode = THEME_ALIASES[explicit_theme], "alias"
    elif explicit_theme in CARD_THEMES:
        layout, mode = explicit_theme, "explicit"
    else:
        mode = "dynamic"
        if scraped_polarity == "light" and (seed // 7) % 4 != 0:
            pool = ("split_top_photo", "split_bottom_photo", "editorial_sidebar", "riso_zine")
        elif img_stats and (img_stats["aspect"] >= 1.55 or img_stats["luma"] >= 205):
            pool = ("split_top_photo", "split_bottom_photo", "editorial_sidebar", "duotone_frame", "riso_zine")
        else:
            pool = CARD_THEMES
        layout = pool[seed % len(pool)]

    if layout in {"full_bleed_hero", "duotone_frame"}:
        dark_mode = True
    elif layout == "riso_zine":
        dark_mode = False
    elif scraped_polarity == "dark":
        dark_mode = True
    elif scraped_polarity == "light":
        dark_mode = False
    elif img_stats and img_stats["luma"] < 85:
        dark_mode = (seed // 5) % 2 == 0
    else:
        dark_mode = (seed // 5) % 3 == 0

    font_hint = str(theme.get("font_hint") or "").lower()
    if layout == "riso_zine":
        headline_font = "display"
    elif font_hint == "serif":
        headline_font = "serif_bold" if seed % 3 != 0 else "serif"
    elif font_hint == "sans":
        headline_font = "display" if seed % 3 != 0 else "serif_bold"
    else:
        headline_font = ("serif_bold", "display", "serif")[(seed // 11) % 3]

    if layout == "riso_zine":
        frame_style = "offset_block"
    elif layout == "duotone_frame":
        frame_style = "hairline_glow"
    else:
        frame_style = ("elevated_shadow", "polaroid_mat", "hairline_glow", "offset_block")[(seed // 13) % 4]

    kicker_style = ("solid_pill", "outline_pill", "bracket_mono", "accent_bar")[(seed // 17) % 4]
    motif = (
        "riso_shapes"
        if layout == "riso_zine"
        else ("dot_grid", "arch_lines", "ambient_blur", "concentric_rings", "clean_grain")[(seed // 19) % 5]
    )
    progress_style = "bar" if (seed // 23) % 2 == 0 else "dots"
    card_badge_style = ("solid_square", "outline_ring", "accent_rail")[(seed // 29) % 3]

    return {
        "layout": layout,
        "mode": mode,
        "dark_mode": dark_mode,
        "headline_font": headline_font,
        "frame_style": frame_style,
        "kicker_style": kicker_style,
        "motif": motif,
        "progress_style": progress_style,
        "card_badge_style": card_badge_style,
        "flip_extra_photo": bool((seed // 31) % 2),
    }


def _short_cover_deck(blocks: list[str], max_chars: int = 165) -> tuple[str, int]:
    if not blocks:
        return "", 0
    lead = blocks[0].strip()
    if len(lead) <= max_chars:
        return lead, 1
    first_sentence = re.split(r"(?<=[.!?])\s+", lead)[0].strip()
    if 35 <= len(first_sentence) <= max_chars + 15:
        consumed = 1 if len(first_sentence) >= len(lead) - 20 else 0
        return first_sentence, consumed
    clipped = lead[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    return clipped, 1


def _paginate_inner_blocks(blocks: list[str], max_mid_slides: int, has_extra_photos: int = 0) -> tuple[list[list[str]], list[str]]:
    if not blocks or max_mid_slides <= 0:
        return [], blocks[:1]
    mid_pages: list[list[str]] = []
    idx = 0
    while idx < len(blocks) and len(mid_pages) < max_mid_slides:
        slide_num = len(mid_pages) + 1
        cap = 2 if slide_num <= has_extra_photos else (3 if len(blocks) - idx >= 4 else 2)
        if len(blocks) - idx <= 1 and len(mid_pages) >= 1:
            break
        take = min(cap, max(1, len(blocks) - idx))
        mid_pages.append(blocks[idx : idx + take])
        idx += take
    return mid_pages, blocks[idx : idx + 1]


def _should_use_html_renderer(theme: str | None) -> bool:
    """Use the modern HTML5/CSS3 Chrome engine unless Pillow or a legacy Pillow theme is requested."""
    mode = os.getenv("CARD_RENDERER", "auto").strip().lower()
    if mode == "pillow":
        return False
    if mode != "chrome" and theme in set(CARD_THEMES) | set(THEME_ALIASES):
        return False
    return find_chromium_binary() is not None


def _resolve_storyboard(
    topic: dict,
    coerced_imgs: list[dict],
    theme: str | None,
    storyboard: dict | None,
    discussion_prompt: str | None = None,
) -> dict:
    raw = storyboard if isinstance(storyboard, dict) else topic.get("ai_direction")
    if isinstance(raw, dict) and raw.get("cover") and raw.get("style"):
        resolved = {**raw}
    else:
        resolved = build_local_storyboard(topic, source_images_count=len(coerced_imgs))
    override_style = theme if theme in VIRAL_STYLES else os.getenv("CARD_STYLE", "").strip().lower()
    if override_style in VIRAL_STYLES:
        resolved["style"] = override_style
    if discussion_prompt and isinstance(resolved.get("closer"), dict) and resolved.get("provider") == "local":
        cleaned_prompt = discussion_prompt.replace("👇", "").strip()
        if cleaned_prompt and len(cleaned_prompt) <= 120:
            resolved["closer"] = {**resolved["closer"], "question": cleaned_prompt}
    return resolved


def render_news_card(
    topic: dict,
    output_path: str | Path,
    handle: str = "@thechronobyte",
    theme: str | None = None,
    source_images: list[dict] | list[Image.Image] | None = None,
    source_theme: dict | None = None,
    storyboard: dict | None = None,
    allow_ai_images: bool | None = None,
) -> Path:
    """Render a 1080x1350 viral Instagram JPEG cover themed dynamically from the source itself."""
    started = time.monotonic()
    coerced_imgs = coerce_source_images(source_images, topic)
    live_theme = source_theme if source_theme is not None else topic.get("source_theme")
    seed = story_seed(topic)
    palette = resolve_live_palette(coerced_imgs, live_theme, seed)
    dest = Path(output_path)

    if _should_use_html_renderer(theme):
        board = _resolve_storyboard(topic, coerced_imgs, theme, storyboard)
        try:
            LOGGER.info(
                "[4/6 Card] Rendering %dx%d HTML/CSS cover | style=%s | director=%s | palette=%s | photos=%d",
                CARD_WIDTH, CARD_HEIGHT, board["style"], board.get("provider", "local"), palette["origin"], len(coerced_imgs),
            )
            docs = build_carousel_html_docs(
                topic, board, palette, coerced_imgs, handle=handle, max_slides=1, allow_ai_images=allow_ai_images,
            )
            paths = render_html_docs_to_jpegs(docs, dest.parent, single_output_path=dest)
            return paths[0]
        except Exception as error:
            LOGGER.warning("[4/6 Card] HTML/CSS Chrome render failed (%s); falling back to Pillow.", type(error).__name__)

    spec = _compose_post_template(topic, coerced_imgs, live_theme, seed, explicit_theme=theme)
    blocks = _build_body_blocks(topic, max_blocks=4, split_long=True, target_chars=210)
    deck, _ = _short_cover_deck(blocks, max_chars=165)

    LOGGER.info(
        "[4/6 Card] Rendering %dx%d Pillow JPEG | layout=%s (%s) | palette=%s | dark=%s | font=%s | frame=%s | motif=%s | photos=%d",
        CARD_WIDTH, CARD_HEIGHT, spec["layout"], spec["mode"], palette["origin"],
        spec["dark_mode"], spec["headline_font"], spec["frame_style"], spec["motif"], len(coerced_imgs),
    )

    canvas = render_cover(topic, palette, spec, seed, handle, coerced_imgs, deck, total_slides=1)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(dest, format="JPEG", quality=95, optimize=True)
    LOGGER.info("[4/6 Card] Saved JPEG %s (%.1f KB, %.2fs)", dest, dest.stat().st_size / 1024.0, time.monotonic() - started)
    return dest


def render_news_carousel(
    topic: dict,
    output_dir: str | Path,
    handle: str = "@thechronobyte",
    theme: str | None = None,
    max_slides: int = 10,
    stem: str = "card",
    discussion_prompt: str | None = None,
    source_images: list[dict] | list[Image.Image] | None = None,
    source_theme: dict | None = None,
    storyboard: dict | None = None,
    allow_ai_images: bool | None = None,
) -> list[Path]:
    """Render a dynamic multi-slide (2-10 cards) 1080x1350 Instagram carousel."""
    if max_slides < 2:
        return [
            render_news_card(
                topic, Path(output_dir) / f"{stem}-01.jpg",
                handle=handle, theme=theme, source_images=source_images,
                source_theme=source_theme, storyboard=storyboard,
                allow_ai_images=allow_ai_images,
            )
        ]

    started = time.monotonic()
    coerced_imgs = coerce_source_images(source_images, topic)
    live_theme = source_theme if source_theme is not None else topic.get("source_theme")
    seed = story_seed(topic)
    palette = resolve_live_palette(coerced_imgs, live_theme, seed)

    if _should_use_html_renderer(theme):
        board = _resolve_storyboard(topic, coerced_imgs, theme, storyboard, discussion_prompt=discussion_prompt)
        try:
            docs = build_carousel_html_docs(
                topic, board, palette, coerced_imgs, handle=handle, max_slides=max_slides, allow_ai_images=allow_ai_images,
            )
            LOGGER.info(
                "[4/6 Card] Rendering %d-slide %dx%d HTML/CSS carousel | style=%s | director=%s | palette=%s | photos=%d",
                len(docs), CARD_WIDTH, CARD_HEIGHT, board["style"], board.get("provider", "local"), palette["origin"], len(coerced_imgs),
            )
            return render_html_docs_to_jpegs(docs, output_dir, stem=stem)
        except Exception as error:
            LOGGER.warning("[4/6 Card] HTML/CSS Chrome carousel failed (%s); falling back to Pillow.", type(error).__name__)

    spec = _compose_post_template(topic, coerced_imgs, live_theme, seed, explicit_theme=theme)

    all_blocks = _build_body_blocks(topic, max_blocks=24, split_long=True, target_chars=250)
    deck, consumed_cover = _short_cover_deck(all_blocks, max_chars=165)
    remaining = all_blocks[consumed_cover:]
    extra_photos = coerced_imgs[1:]
    mid_pages, trailing = _paginate_inner_blocks(remaining, max_mid_slides=max(0, max_slides - 2), has_extra_photos=len(extra_photos))
    total_slides = 2 + len(mid_pages)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    LOGGER.info(
        "[4/6 Card] Rendering %d-slide %dx%d carousel | layout=%s (%s) | palette=%s | dark=%s | "
        "font=%s | frame=%s | kicker=%s | motif=%s | photos=%d | blocks=%d",
        total_slides, CARD_WIDTH, CARD_HEIGHT, spec["layout"], spec["mode"], palette["origin"],
        spec["dark_mode"], spec["headline_font"], spec["frame_style"], spec["kicker_style"],
        spec["motif"], len(coerced_imgs), len(all_blocks),
    )

    saved_paths: list[Path] = []
    prompt_text = discussion_prompt or str(topic.get("discussion_prompt") or "")

    cover_img = render_cover(topic, palette, spec, seed, handle, coerced_imgs, deck, total_slides=total_slides)
    slide1_path = out_dir / f"{stem}-01.jpg"
    cover_img.convert("RGB").save(slide1_path, format="JPEG", quality=95, optimize=True)
    saved_paths.append(slide1_path)

    for idx, page_blocks in enumerate(mid_pages, start=2):
        sec_title = _CONTINUATION_SECTIONS[(idx - 2) % len(_CONTINUATION_SECTIONS)]
        extra_idx = idx - 2
        if extra_idx < len(extra_photos):
            slide_img = render_photo_feature_slide(
                topic, palette, spec, seed + idx, handle, sec_title, page_blocks,
                slide_idx=idx, total_slides=total_slides, feature_photo=extra_photos[extra_idx],
                hero_photo=None, photo_on_bottom=(extra_idx % 2 == 1) ^ spec["flip_extra_photo"],
            )
        elif idx % 2 == 1 and len(page_blocks) <= 2:
            slide_img = render_pull_quote_slide(
                topic, palette, spec, seed + idx, handle, "HIGHLIGHT", page_blocks,
                slide_idx=idx, total_slides=total_slides, hero_photo=None,
            )
        else:
            slide_img = render_fact_grid_slide(
                topic, palette, spec, seed + idx, handle, sec_title, page_blocks,
                slide_idx=idx, total_slides=total_slides, hero_photo=None,
            )
        slide_path = out_dir / f"{stem}-{idx:02d}.jpg"
        slide_img.convert("RGB").save(slide_path, format="JPEG", quality=95, optimize=True)
        saved_paths.append(slide_path)

    closing_img = render_closing_slide(
        topic, palette, spec, seed + total_slides, handle, trailing, prompt_text,
        total_slides=total_slides, hero_photo=None,
    )
    closing_path = out_dir / f"{stem}-{total_slides:02d}.jpg"
    closing_img.convert("RGB").save(closing_path, format="JPEG", quality=95, optimize=True)
    saved_paths.append(closing_path)

    sizes_kb = [round(p.stat().st_size / 1024.0, 1) for p in saved_paths]
    LOGGER.info(
        "[4/6 Card] Saved %d carousel JPEG slides to %s (sizes_kb=%s, total=%.1f KB, %.2fs)",
        len(saved_paths), out_dir, sizes_kb, sum(sizes_kb), time.monotonic() - started,
    )
    return saved_paths
