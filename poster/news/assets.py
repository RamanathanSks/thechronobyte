"""Download a story's verified source photos and publisher theme for rendering.
"""
from __future__ import annotations

import io
import logging
import time
from urllib.parse import urlsplit

import requests

from poster.news.http import approved_image_url, fetch_image_bytes
from poster.news.theme import enrich_theme_from_stylesheets
from poster.utils.imaging import are_visuals_duplicate, visual_signature

LOGGER = logging.getLogger(__name__)

MAX_SOURCE_IMAGES = 8


def prepare_source_images(topic: dict, contact: str = "local preview", max_images: int = MAX_SOURCE_IMAGES) -> list[dict]:
    """Best-effort download, EXIF-fix, size check and perceptual crop-aware dedup of article photos."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    preloaded = topic.get("images")
    if preloaded:
        return list(preloaded)[:max_images]

    urls = [
        url
        for url in dict.fromkeys(list(topic.get("image_urls") or []) + list(topic.get("feed_image_urls") or []))
        if approved_image_url(url)
    ]
    if not urls:
        LOGGER.info("[2/6 Media] No verified source image URLs embedded; AI companion visuals can supply slide imagery.")
        return []

    started = time.monotonic()
    prepared: list[dict] = []
    seen_sigs: list[dict] = []
    for url in urls[:16]:
        try:
            raw_bytes, final_url, _ = fetch_image_bytes(url, contact)
            with Image.open(io.BytesIO(raw_bytes)) as opened:
                img = ImageOps.exif_transpose(opened)
                img.load()
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGBA" if "transparency" in img.info else "RGB")
            w, h = img.size
            aspect = w / max(1, h)
            if w < 420 or h < 220 or aspect > 4.5 or aspect < 0.25:
                LOGGER.info("[2/6 Media] Skipped unsuitable image %dx%d (%.2f aspect): %s", w, h, aspect, final_url)
                continue
            sig = visual_signature(img)
            if any(are_visuals_duplicate(sig, prev) for prev in seen_sigs):
                LOGGER.info("[2/6 Media] Skipped duplicate/cropped variant of existing photo: %s", final_url)
                continue
            seen_sigs.append(sig)
            host = urlsplit(final_url).hostname or topic.get("allowed_host", "")
            prepared.append({
                "image": img,
                "url": final_url,
                "source_host": host,
                "credit": topic.get("source", host),
                "origin": "source",
                "visual_sig": sig,
            })
            if len(prepared) >= max_images:
                break
        except (requests.RequestException, ValueError, OSError, UnidentifiedImageError) as error:
            LOGGER.info("[2/6 Media] Skipped source image candidate (%s): %s", type(error).__name__, url)
            continue

    dims = [f"{item['image'].width}x{item['image'].height}" for item in prepared]
    LOGGER.info(
        "[2/6 Media] Downloaded %d/%d verified source image(s) (%s, %.2fs).",
        len(prepared),
        len(urls),
        ", ".join(dims) if dims else "none usable",
        time.monotonic() - started,
    )
    return prepared


def prepare_source_theme(topic: dict, contact: str = "local preview") -> dict:
    """Enrich scraped HTML theme tokens with up to 2 approved same-domain stylesheets."""
    raw_theme = topic.get("source_theme")
    if not isinstance(raw_theme, dict):
        return {}
    host = str(topic.get("allowed_host") or "").strip()
    if not host or not raw_theme.get("stylesheet_urls"):
        return raw_theme
    started = time.monotonic()
    enriched = enrich_theme_from_stylesheets(raw_theme, host, contact, max_sheets=2)
    topic["source_theme"] = enriched
    LOGGER.info(
        "[2/6 Theme] Scraped live source theme | polarity=%s | accents=%d | backgrounds=%d | font=%s | %.2fs",
        enriched.get("polarity") or "auto",
        len(enriched.get("accents") or []),
        len(enriched.get("backgrounds") or []),
        enriched.get("font_hint") or "auto",
        time.monotonic() - started,
    )
    return enriched
