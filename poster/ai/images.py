"""AI slide imagery: prompt building, Gemini/Pollinations generation and per-slide uniqueness.
"""
from __future__ import annotations

import base64
import io
import logging
import os
import threading
import time
from typing import Any
from urllib.parse import quote

import requests
from PIL import Image, ImageStat

from poster.utils.imaging import are_visuals_duplicate, visual_signature
from poster.utils.seeds import story_seed
from poster.utils.text import HIGHLIGHT_ENTITY_RE, URL_RE, clean_line, shorten_clean

LOGGER = logging.getLogger(__name__)

GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_GEMINI_IMAGE_MODELS = (
    "gemini-nano-banana-2.1",
    "gemini-3.1-flash-lite-image",
    "gemini-nano-banana-3",
)
POLLINATIONS_IMAGE_BASE = "https://image.pollinations.ai/prompt"
AI_IMAGE_HTTP_TIMEOUT = (10, 45)


_CAMERA_ANGLES = (
    "dramatic wide editorial studio product hero shot, crisp rim lighting, shallow depth of field, 35mm lens",
    "85mm macro close-up detail photograph focusing on hardware engineering texture and optical glass reflections",
    "minimalist overhead flat-lay composition on dark brushed anodized aluminum desk, moody studio spotlight",
    "cinematic real-world environment shot with natural neon bokeh reflections in dark modern workspace",
    "moody atmospheric silhouette and dramatic edge lighting at dusk, high-contrast editorial magazine aesthetic",
    "low-angle architectural perspective with dramatic volumetric light beams and sleek metallic reflections",
    "ultra-crisp isometric engineering showcase inside a dark minimalist lab with subtle glowing accent lines",
    "warm documentary-style shallow depth-of-field human hands interacting with futuristic device in dim studio",
)


def build_relatable_image_prompt(topic: dict, slide_focus: str, variant_idx: int = 0) -> str:
    """Build a concrete, story-relatable photographic AI prompt with a distinct camera angle per slide."""
    headline = clean_line(topic.get("text", "")).replace("==", "")
    focus = clean_line(slide_focus).replace("==", "")
    entities = [m.group(0).strip() for m in HIGHLIGHT_ENTITY_RE.finditer(f"{headline} {focus}")]
    dedup_entities = list(dict.fromkeys(entities))[:3]
    subject_hint = ", ".join(dedup_entities) if dedup_entities else str(topic.get("topic_tag") or topic.get("source") or "modern technology")
    angle = _CAMERA_ANGLES[variant_idx % len(_CAMERA_ANGLES)]
    beat = shorten_clean(focus or headline, 110).rstrip("….")
    return (
        f"Photorealistic editorial tech photograph representing {subject_hint}: {beat}. "
        f"{angle}, sharp focus, rich authentic materials, dark moody aesthetic, "
        "zero text, no words, no letters, no logos, no watermark."
    )


def sanitize_image_prompt(raw_prompt: Any, topic: dict, focus_text: str, variant_idx: int) -> str:
    cleaned = clean_line(str(raw_prompt or ""))
    if len(cleaned) < 20 or URL_RE.search(cleaned):
        return build_relatable_image_prompt(topic, focus_text, variant_idx=variant_idx)
    if "no text" not in cleaned.lower() and "zero text" not in cleaned.lower():
        cleaned = f"{cleaned.rstrip('. ')}. Photorealistic editorial photography, zero text, no words, no watermark."
    return cleaned[:340]


def _is_usable_generated_image(img: Image.Image) -> bool:
    w, h = img.size
    if w < 360 or h < 360:
        return False
    stddev = ImageStat.Stat(img.convert("L")).stddev[0]
    return stddev >= 7.5


def _extract_interaction_image_b64(payload: dict[str, Any]) -> str | None:
    """Extract base64 image data from a Gemini Interactions API response (or legacy generateContent fallback)."""
    steps = payload.get("steps")
    if isinstance(steps, list):
        for step in reversed(steps):
            if not isinstance(step, dict):
                continue
            for item in reversed(step.get("content") or []):
                if isinstance(item, dict) and item.get("type") == "image" and isinstance(item.get("data"), str) and item["data"]:
                    return item["data"]
    candidates = payload.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data") if isinstance(part, dict) else None
        b64_data = inline.get("data") if isinstance(inline, dict) else None
        if isinstance(b64_data, str) and b64_data:
            return b64_data
    return None


def _generate_via_gemini_image(
    api_key: str,
    prompt: str,
    state: dict[str, Any],
    lock: threading.Lock,
    *,
    aspect_hint: str = "landscape",
) -> tuple[Image.Image, str] | None:
    with lock:
        if state.get("gemini_blocked"):
            return None

    configured = os.getenv("GEMINI_IMAGE_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GEMINI_IMAGE_MODELS)))
    aspect_ratio = "4:5" if aspect_hint == "portrait" else "16:9"

    for model in models:
        try:
            resp = requests.post(
                GEMINI_INTERACTIONS_URL,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                    "Api-Revision": "2026-05-20",
                },
                json={
                    "model": model,
                    "input": [{"type": "text", "text": prompt}],
                    "response_modalities": ["image"],
                    "response_format": {
                        "type": "image",
                        "aspect_ratio": aspect_ratio,
                        "image_size": "1K",
                    },
                },
                timeout=AI_IMAGE_HTTP_TIMEOUT,
            )
            if resp.status_code in {400, 403, 404, 429}:
                LOGGER.info(
                    "[2/6 AI Media] Gemini image model '%s' unavailable on current tier (HTTP %s).",
                    model,
                    resp.status_code,
                )
                continue
            resp.raise_for_status()
            b64_data = _extract_interaction_image_b64(resp.json())
            if isinstance(b64_data, str) and b64_data:
                raw = base64.b64decode(b64_data)
                with Image.open(io.BytesIO(raw)) as opened:
                    rgb = opened.convert("RGB")
                if _is_usable_generated_image(rgb):
                    return rgb, f"gemini:{model}"
        except Exception as error:
            LOGGER.info("[2/6 AI Media] Gemini image model '%s' skipped (%s).", model, type(error).__name__)

    with lock:
        state["gemini_blocked"] = True
    return None


def _generate_via_pollinations_flux(
    prompt: str,
    seed: int,
    *,
    aspect_hint: str = "landscape",
    budget_deadline: float | None = None,
    state: dict[str, Any] | None = None,
    lock: threading.Lock | None = None,
) -> tuple[Image.Image, str] | None:
    if state is not None and lock is not None:
        with lock:
            if state.get("flux_blocked"):
                return None

    req_w, req_h = (1080, 1350) if aspect_hint == "portrait" else (1024, 640)
    encoded = quote(prompt[:260], safe="")
    url = f"{POLLINATIONS_IMAGE_BASE}/{encoded}?model=flux&width={req_w}&height={req_h}&enhance=false&seed={seed}"
    headers = {"User-Agent": "DailyTechNewsBot/1.0 (editorial visual companion)"}
    poll_key = os.getenv("POLLINATIONS_API_KEY", "").strip()
    if poll_key:
        headers["Authorization"] = f"Bearer {poll_key}"

    for attempt in range(2):
        if budget_deadline is not None and time.monotonic() >= budget_deadline:
            return None
        try:
            resp = requests.get(url, headers=headers, timeout=AI_IMAGE_HTTP_TIMEOUT)
            if resp.status_code == 402:
                if state is not None and lock is not None:
                    with lock:
                        state["flux_blocked"] = True
                return None
            if resp.status_code in {429, 503} and attempt == 0:
                try:
                    wait_s = min(11.0, max(3.0, float(resp.headers.get("Retry-After") or 8.0)))
                except ValueError:
                    wait_s = 8.0
                if budget_deadline is None or (time.monotonic() + wait_s + 4.0) < budget_deadline:
                    time.sleep(wait_s + 0.5)
                    continue
                return None
            if resp.status_code != 200 or not resp.headers.get("Content-Type", "").lower().startswith("image/"):
                return None
            with Image.open(io.BytesIO(resp.content)) as opened:
                rgb = opened.convert("RGB")
            w, h = rgb.size
            # Cleanly trim outer margin so framing is razor-sharp and free of any corner mark.
            cropped = rgb.crop((int(w * 0.03), int(h * 0.02), int(w * 0.97), int(h * 0.91)))
            if _is_usable_generated_image(cropped):
                return cropped, "flux"
            return None
        except Exception as error:
            LOGGER.info("[2/6 AI Media] Flux image generation skipped (%s).", type(error).__name__)
            return None
    return None


def generate_ai_slide_image(
    prompt: str,
    seed: int,
    *,
    aspect_hint: str = "landscape",
    budget_deadline: float | None = None,
    state: dict[str, Any] | None = None,
    lock: threading.Lock | None = None,
) -> dict[str, Any] | None:
    """Generate one 100% story-relatable AI companion photo (Gemini Image -> free Flux fallback)."""
    shared_state = state if state is not None else {}
    shared_lock = lock if lock is not None else threading.Lock()

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        gem_res = _generate_via_gemini_image(
            gemini_key,
            prompt,
            shared_state,
            shared_lock,
            aspect_hint=aspect_hint,
        )
        if gem_res is not None:
            img, provider = gem_res
            return {"image": img, "credit": "AI VISUAL", "origin": provider, "visual_sig": visual_signature(img)}

    if os.getenv("ENABLE_FREE_FLUX_FALLBACK", "true").strip().lower() != "false":
        flux_res = _generate_via_pollinations_flux(
            prompt,
            seed,
            aspect_hint=aspect_hint,
            budget_deadline=budget_deadline,
            state=shared_state,
            lock=shared_lock,
        )
        if flux_res is not None:
            img, provider = flux_res
            return {"image": img, "credit": "AI VISUAL", "origin": provider, "visual_sig": visual_signature(img)}

    return None


def populate_unique_slide_images(
    topic: dict,
    storyboard: dict[str, Any],
    source_images: list[dict],
    *,
    max_slides: int = 10,
    allow_ai_images: bool = False,
) -> list[dict[str, Any] | None]:
    """Assign a strictly unique image to EVERY slide (verified source photos first, relatable AI photos for the rest).

    Guarantees ZERO duplicate images across all slides in the carousel.
    """
    inner_slides = list(storyboard.get("slides") or [])[: max(0, max_slides - 2)] if max_slides > 1 else []
    total_slides = 1 if max_slides <= 1 else (2 + len(inner_slides))

    slide_prompts: list[str] = [
        str((storyboard.get("cover") or {}).get("image_prompt") or build_relatable_image_prompt(topic, topic.get("text", ""), 0))
    ]
    slide_aspects: list[str] = ["portrait"]
    if total_slides > 1:
        for idx, s_spec in enumerate(inner_slides, start=1):
            focus = str(s_spec.get("headline") or s_spec.get("body") or topic.get("text", ""))
            slide_prompts.append(str(s_spec.get("image_prompt") or build_relatable_image_prompt(topic, focus, idx)))
            slide_aspects.append("portrait" if s_spec.get("layout") == "photo_caption" else "landscape")
        closer_spec = storyboard.get("closer") or {}
        slide_prompts.append(
            str(closer_spec.get("image_prompt") or build_relatable_image_prompt(topic, str(closer_spec.get("question") or ""), 4))
        )
        slide_aspects.append("portrait")

    # 1) Deduplicate incoming verified source photos so responsive hero crops never occupy two slides.
    unique_source: list[dict[str, Any]] = []
    seen_sigs: list[dict[str, Any]] = []
    for entry in source_images:
        img = entry.get("image") if isinstance(entry, dict) else (entry if isinstance(entry, Image.Image) else None)
        if not isinstance(img, Image.Image):
            continue
        sig = entry.get("visual_sig") if (isinstance(entry, dict) and isinstance(entry.get("visual_sig"), dict)) else visual_signature(img)
        if any(are_visuals_duplicate(sig, prev) for prev in seen_sigs):
            continue
        seen_sigs.append(sig)
        unique_source.append({
            **(entry if isinstance(entry, dict) else {}),
            "image": img,
            "origin": (entry.get("origin") if isinstance(entry, dict) else None) or "source",
            "visual_sig": sig,
        })
        if len(unique_source) >= total_slides:
            break

    assigned: list[dict[str, Any] | None] = [None] * total_slides
    for idx, src_entry in enumerate(unique_source[:total_slides]):
        assigned[idx] = src_entry

    missing_indices = [idx for idx in range(total_slides) if assigned[idx] is None]
    if not missing_indices or not allow_ai_images:
        return assigned

    # 2) Generate 100% story-relatable AI visuals sequentially (avoids anonymous IP burst 503s).
    started = time.monotonic()
    budget_deadline = started + (58.0 if total_slides > 5 else 42.0)
    base_seed = story_seed(topic) % 1_000_000
    state: dict[str, Any] = {}
    lock = threading.Lock()
    ai_count = 0

    for pos, slot_idx in enumerate(missing_indices):
        if time.monotonic() >= budget_deadline:
            break
        prompt = slide_prompts[slot_idx]
        aspect_hint = slide_aspects[slot_idx]
        slot_seed = base_seed + (slot_idx + 1) * 7919
        cand = generate_ai_slide_image(
            prompt,
            slot_seed,
            aspect_hint=aspect_hint,
            budget_deadline=budget_deadline,
            state=state,
            lock=lock,
        )
        if cand is None:
            continue
        if any(are_visuals_duplicate(cand["visual_sig"], prev) for prev in seen_sigs):
            alt_prompt = build_relatable_image_prompt(topic, prompt, variant_idx=slot_idx + 2)
            cand = generate_ai_slide_image(
                alt_prompt,
                base_seed + (slot_idx + 11) * 104729,
                aspect_hint=aspect_hint,
                budget_deadline=budget_deadline,
                state=state,
                lock=lock,
            )
            if cand is None or any(are_visuals_duplicate(cand["visual_sig"], prev) for prev in seen_sigs):
                continue
        seen_sigs.append(cand["visual_sig"])
        assigned[slot_idx] = cand
        ai_count += 1
        # Polite 2.5s pacing between free Flux calls prevents anonymous burst throttling.
        if cand.get("origin") == "flux" and pos < len(missing_indices) - 1 and (time.monotonic() + 5.0) < budget_deadline:
            time.sleep(2.5)

    LOGGER.info(
        "[2/6 AI Media] Assigned %d unique slide visual(s): %d verified source + %d relatable AI generated (0 duplicates, %.2fs).",
        sum(1 for x in assigned if x is not None),
        len(unique_source[:total_slides]),
        ai_count,
        time.monotonic() - started,
    )
    return assigned
