"""AI Creative Director powered by Google Gemini (with Groq + smart local fallback).

Transforms verified official tech/gaming/mobile/space articles into fresh,
human-sounding, on-trend Instagram carousels, captions, and Threads copy
without repetitive bot templates or fabricated facts.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
from typing import Any
from urllib.parse import quote

from PIL import Image, ImageStat
import requests

LOGGER = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
DEFAULT_GEMINI_IMAGE_MODELS = ("gemini-2.5-flash-image", "gemini-2.0-flash-preview-image-generation")
POLLINATIONS_IMAGE_BASE = "https://image.pollinations.ai/prompt"
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODELS = ("llama-3.3-70b-versatile", "llama-3.1-8b-instant")
AI_HTTP_TIMEOUT = (10, 45)
AI_IMAGE_HTTP_TIMEOUT = (10, 38)

VIRAL_STYLES = (
    "pubity_flash",       # Full-bleed vivid photo + bold condensed headline w/ electric inline highlight
    "complex_highlight",  # Streetwear/culture poster w/ solid marker-highlight ink blocks + high-energy type
    "verge_magazine",     # Editorial magazine cover mixing bold grotesk + sculptural italic serif accents
    "cyber_bento",        # Sleek dark studio hardware/AI aesthetic + Apple/Nothing glass Bento spec grid
    "cinema_spotlight",   # Dramatic movie/game-drop poster w/ atmospheric lighting & widescreen photo crops
    "swiss_brutalist",    # Crisp high-contrast bone/obsidian Swiss poster + stark oversized display type
    "social_breaking",    # Clean modern breaking-news social card w/ vibrant photo & punchy inline pop
)

SLIDE_LAYOUTS = frozenset({
    "photo_caption",
    "big_stat",
    "bento_facts",
    "bold_statement",
    "versus_split",
})

_BANNED_CLICHES = (
    "key takeaways",
    "key takeaway",
    "inside the release",
    "official source",
    "tap link in bio for the verified",
    "full article & discussion on threads",
    "swipe through the cards for the full visual breakdown",
    "in conclusion",
    "delve into",
)

_URL_RE = re.compile(r"https?://\S+|\b(?:[\w-]+\.)+(?:com|org|net|io|ai|co|dev|gov|edu|gg)\b", re.I)
_STAT_RE = re.compile(
    r"(?:US\$|AU\$|CA\$|USD|INR|EUR|GBP|[₹$€£])\s*\d[\d,.]*(?:\s*(?:million|billion|trillion|M|B|K))?\b"
    r"|\b\d+(?:\.\d+)?\s*(?:million|billion|trillion)\b"
    r"|\b\d+(?:\.\d+)?\s*(?:x|×|%|GB|TB|MB|GHz|MHz|kHz|Hz|fps|ms|mAh|nm|mm|W|MP|hrs?|hours?|mins?|minutes?)\b"
    r"|\b\d{1,3}(?:,\d{3})+\+?",
    re.I,
)
_HIGHLIGHT_ENTITY_RE = re.compile(
    r"\b(?:iPhone\s*\d+(?:\s*(?:Pro|Max|Air|Ultra|Plus))?|Apple\s+Watch(?:\s+Ultra\s*\d*|\s+Series\s*\d*)?|"
    r"Galaxy\s*(?:Watch|Ring|Buds|S|Z\s*Fold|Z\s*Flip|Tab)\s*\d*\s*(?:Ultra|FE|Plus|Classic)?|"
    r"Pixel\s*(?:Watch\s*\d*|\d+(?:\s*(?:Pro|Fold|a))?)|PlayStation\s*\d?|PS[456]|Xbox(?:\s+Series\s+[XS])?|"
    r"Nintendo\s+Switch\s*\d?|Steam\s+Deck|GTA\s*(?:VI|6)|RTX\s*\d{4}(?:\s*(?:Ti|Super))?|"
    r"Ryzen\s*\d+|Snapdragon\s*\d+(?:\s*Elite|\s*Gen\s*\d)?|ChatGPT|GPT-\d\w*|Claude\s*\d*(?:\.\d)?|"
    r"Gemini\s*\d*(?:\.\d)?|iOS\s*\d+|Android\s*\d+|Starship|Artemis|Blackwell|Rubin|"
    r"Instagram(?:\s+for\s+TV)?|WhatsApp|Threads|Apple|NVIDIA|OpenAI|Google|Meta|Sony|Microsoft|Samsung|AMD|Intel)(?:['’]s)?\b",
    re.I,
)

_LOCAL_EYEBROWS = (
    "REAL TALK",
    "BE HONEST",
    "HOT TAKE",
    "WORTH IT?",
    "YOUR CALL",
    "THE VERDICT",
)

_LOCAL_CLOSER_QUESTIONS = {
    "rumor": (
        "Buying this leak or waiting until it's official?",
        "If this rumor turns out real, does it change your next upgrade?",
        "Genius move or pure supply-chain hype — what's your gut say?",
    ),
    "gaming": (
        "Day-one play or waiting for reviews on this one?",
        "Does this actually get you hyped, or are you skipping it?",
        "W move or total miss for gamers right now?",
    ),
    "mobile": (
        "Enough to make you upgrade, or keeping your current phone?",
        "Actual useful upgrade or just spec-sheet flexing?",
        "Would you daily-drive this or stick with what you have?",
    ),
    "ai": (
        "Genuinely useful in daily life or just more AI noise?",
        "Would you actually trust and use this every day?",
        "Big leap forward or overhyped — where do you stand?",
    ),
    "space": (
        "Wild how fast space tech is moving — watching this launch live?",
        "Biggest milestone of the year or just getting started?",
        "Are we actually living in the sci-fi timeline now?",
    ),
    "default": (
        "Genuinely exciting update or an easy skip?",
        "Smart move or totally unnecessary — what's your take?",
        "Would you actually use this, or passing on it?",
    ),
}


def _story_seed(topic: dict) -> int:
    key = f"{topic.get('published', '')}|{topic.get('source_url', '')}|{topic.get('text', '')}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], 16)


def _clean_line(text: str) -> str:
    cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip('"“”')
    return cleaned


def _strip_first_person_pr(text: str, source: str) -> str:
    """Convert raw press-release first-person ('we announced') to clean third-person."""
    src = (source or "The company").strip()
    out = text.strip()
    patterns = (
        (r"\bToday\s+we(?:'re| are)\s+(?:excited|thrilled|proud|pleased)\s+to\s+announce\b", f"{src} just announced"),
        (r"\bWe(?:'re| are)\s+(?:excited|thrilled|proud|pleased)\s+to\s+(?:announce|introduce|share)\b", f"{src} is unveiling"),
        (r"\bWe(?:'re| are)\s+introducing\b", f"{src} is introducing"),
        (r"\bWe\s+announced\b", f"{src} announced"),
        (r"\bwe\s+announced\b", f"{src} announced"),
        (r"\bWe['’]ve\s+heard\s+from\s+our\s+community\s+that\b", "Users have been asking for"),
        (r"\bWe['’]ve\s+built\b", f"{src} built"),
        (r"\bwe['’]re\s+launching\b", f"{src} is launching"),
        (r"\bWe\s+are\s+launching\b", f"{src} is launching"),
        (r"\bwe\s+apply\b", f"{src} applies"),
        (r"\bwe\s+recently\s+introduced\b", f"{src} recently introduced"),
    )
    for pat, repl in patterns:
        out = re.sub(pat, repl, out)
    return out


def _shorten_clean(text: str, limit: int) -> str:
    text = _clean_line(text)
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


def _auto_highlight_headline(headline: str) -> str:
    """Wrap 1-2 high-impact words in ==...== for viral Instagram color pop."""
    clean = _clean_line(headline).replace("==", "")
    if not clean:
        return clean
    for pattern in (_STAT_RE, _HIGHLIGHT_ENTITY_RE):
        match = pattern.search(clean)
        if match:
            s, e = match.span()
            seg = clean[s:e].strip()
            if seg and len(seg) <= max(24, int(len(clean) * 0.45)):
                s_adj = clean.find(seg, s, e)
                e_adj = s_adj + len(seg)
                return f"{clean[:s_adj]}=={seg}=={clean[e_adj:]}"
    words = clean.split()
    if len(words) >= 4:
        # Highlight the punchy closing 2 words when no stat/entity matched.
        return " ".join(words[:-2]) + " ==" + " ".join(words[-2:]) + "=="
    return clean


def _pick_style_for_story(topic: dict, seed: int, has_photo: bool) -> str:
    """Choose a fresh, fitting viral IG visual style based on story vibe + deterministic seed."""
    combined = f"{topic.get('source', '')} {topic.get('topic_tag', '')} {topic.get('text', '')}".lower()
    is_rumor = bool(topic.get("is_rumor"))

    if is_rumor:
        pool = ("pubity_flash", "complex_highlight", "social_breaking", "swiss_brutalist")
    elif any(k in combined for k in ("xbox", "playstation", "ps5", "ps6", "nintendo", "ign", "eurogamer", "pc gamer", "polygon", "gta", "game")):
        pool = ("cinema_spotlight", "pubity_flash", "complex_highlight", "verge_magazine")
    elif any(k in combined for k in ("gpu", "cpu", "rtx", "ryzen", "snapdragon", "chip", "iphone", "galaxy", "pixel", "blackwell", "nvidia", "amd", "apple")):
        pool = ("pubity_flash", "cyber_bento", "complex_highlight", "swiss_brutalist", "social_breaking")
    elif any(k in combined for k in ("space", "nasa", "rocket", "starship", "artemis")):
        pool = ("cinema_spotlight", "pubity_flash", "verge_magazine")
    else:
        pool = VIRAL_STYLES

    if not has_photo:
        # Without a source photo, bold typographic/bento styles shine best.
        photo_light = tuple(s for s in pool if s in {"cyber_bento", "swiss_brutalist", "complex_highlight", "verge_magazine"})
        if photo_light:
            pool = photo_light

    return pool[seed % len(pool)]


def _story_category_key(topic: dict) -> str:
    if topic.get("is_rumor"):
        return "rumor"
    combined = f"{topic.get('source', '')} {topic.get('topic_tag', '')} {topic.get('text', '')}".lower()
    if any(k in combined for k in ("game", "gaming", "xbox", "playstation", "ps5", "ps6", "nintendo", "ign", "eurogamer", "pc gamer", "polygon")):
        return "gaming"
    if any(k in combined for k in ("iphone", "galaxy", "pixel", "android", "ios", "mobile", "phone", "smartphone")):
        return "mobile"
    if any(k in combined for k in ("nasa", "space", "rocket", "starship", "artemis")):
        return "space"
    if any(k in combined for k in ("ai", "openai", "chatgpt", "gemini", "claude", "llm", "neural")):
        return "ai"
    return "default"


def _collect_clean_facts(topic: dict, *, max_facts: int = 14) -> list[str]:
    source = str(topic.get("source") or "")
    raw = list(topic.get("paragraphs") or []) + list(topic.get("content_blocks") or [])
    if not raw and topic.get("summary"):
        raw = [str(topic["summary"])]
    title_low = _clean_line(topic.get("text", "")).lower()
    facts: list[str] = []
    seen: set[str] = set()
    # Ignore synthetic pricing/compliance disclaimers or internal self-referential cross-link lines.
    skip_re = re.compile(
        r"^(?:announced price\b|retail price\b|price context\b|image credits?\b|photo credit\b|source checked\b)"
        r"|not a live retail(?:er)? quote"
        r"|\b(?:please see our|see our (?:launch|full|previous|earlier) article|read our (?:full|previous|review)|"
        r"earlier today,?\s+we reported|check out our|as we (?:previously )?reported|click here for)\b",
        re.I,
    )
    # Protect common abbreviations (U.S., U.K., Dr., Inc., vs., etc.) from breaking sentence splits.
    abbr_re = re.compile(r"\b(?:U\.S|U\.K|U\.N|E\.U|Dr|Mr|Mrs|Ms|St|Jr|Sr|Inc|Corp|Ltd|Co|vs|No|Fig|Approx|Est)\.", re.I)
    for block in raw:
        cleaned = _strip_first_person_pr(_clean_line(block), source)
        cleaned = re.sub(r"\s*(?:\[\u2026\]|\[\.\.\.\]|…)$", "", cleaned).strip()
        if len(cleaned) < 28 or cleaned.lower() == title_low or skip_re.search(cleaned):
            continue
        protected = abbr_re.sub(lambda m: m.group(0).replace(".", "\u0000"), cleaned)
        for sent in re.split(r"(?<=[.!?])\s+", protected):
            s = sent.replace("\u0000", ".").strip()
            if len(s) < 34 or s.lower()[:48] in seen or skip_re.search(s):
                continue
            if len(s.split()) < 6:
                continue
            seen.add(s.lower()[:48])
            facts.append(s)
            if len(facts) >= max_facts:
                return facts
    return facts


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
    headline = _clean_line(topic.get("text", "")).replace("==", "")
    focus = _clean_line(slide_focus).replace("==", "")
    entities = [m.group(0).strip() for m in _HIGHLIGHT_ENTITY_RE.finditer(f"{headline} {focus}")]
    dedup_entities = list(dict.fromkeys(entities))[:3]
    subject_hint = ", ".join(dedup_entities) if dedup_entities else str(topic.get("topic_tag") or topic.get("source") or "modern technology")
    angle = _CAMERA_ANGLES[variant_idx % len(_CAMERA_ANGLES)]
    beat = _shorten_clean(focus or headline, 110).rstrip("….")
    return (
        f"Photorealistic editorial tech photograph representing {subject_hint}: {beat}. "
        f"{angle}, sharp focus, rich authentic materials, dark moody aesthetic, "
        "zero text, no words, no letters, no logos, no watermark."
    )


def build_local_storyboard(topic: dict, source_images_count: int = 0) -> dict[str, Any]:
    """Build a fresh, zero-boilerplate viral IG storyboard locally (used offline or as AI fallback)."""
    seed = _story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    style = _pick_style_for_story(topic, seed, has_photo=source_images_count > 0)
    facts = _collect_clean_facts(topic)
    cat_key = _story_category_key(topic)

    raw_tag = _clean_line(topic.get("topic_tag") or source).upper()
    if is_rumor:
        kicker = f"RUMOR · {raw_tag}" if "RUMOR" not in raw_tag else raw_tag
    else:
        kicker = raw_tag[:22]

    headline = _auto_highlight_headline(_shorten_clean(topic.get("text", ""), 96))
    subline = facts[0] if (facts and len(facts[0]) <= 105 and style in {"verge_magazine", "cyber_bento", "swiss_brutalist"}) else ""

    slides: list[dict[str, Any]] = []
    used_facts = 0

    # Look for a real numeric hero stat in the article facts.
    stat_hit: tuple[str, str] | None = None
    for idx, f in enumerate(facts):
        m = _STAT_RE.search(f)
        if m:
            tok = " ".join(m.group(0).split())
            if len(tok) <= 14:
                stat_hit = (tok, f)
                break

    # Slide 2: Secondary photo feature OR Big Stat OR Bento Grid.
    if source_images_count >= 2 and facts:
        f_lead = _shorten_clean(facts[0], 210)
        f_second = _shorten_clean(facts[1], 210) if len(facts) > 1 else ""
        slides.append({
            "layout": "photo_caption",
            "kicker": "UNCONFIRMED LEAK" if is_rumor else "WHAT CHANGED",
            "headline": _auto_highlight_headline(facts[0]) if len(facts[0]) <= 78 else "",
            "body": f_second if (len(facts[0]) <= 78 and f_second) else f_lead,
        })
        used_facts = min(len(facts), 2 if (len(facts[0]) <= 78 and f_second) else 1)
    elif stat_hit is not None:
        tok, stat_sentence = stat_hit
        slides.append({
            "layout": "big_stat",
            "kicker": "BY THE NUMBERS",
            "stat": tok,
            "stat_label": raw_tag[:28],
            "headline": _auto_highlight_headline(_shorten_clean(stat_sentence, 72)),
            "body": _shorten_clean(stat_sentence, 155),
        })
        used_facts = 1
    elif len(facts) >= 2:
        tile_labels = ("WHAT'S NEW", "THE SHIFT", "ROLLOUT", "BOTTOM LINE")
        tiles = [
            {"label": tile_labels[i % len(tile_labels)], "value": _shorten_clean(f, 92)}
            for i, f in enumerate(facts[:3])
        ]
        slides.append({
            "layout": "bento_facts",
            "kicker": "RUMOR BREAKDOWN" if is_rumor else "THE BREAKDOWN",
            "headline": _auto_highlight_headline(_shorten_clean(topic.get("text", ""), 64)),
            "tiles": tiles,
        })
        used_facts = min(len(facts), 3)
    elif facts:
        slides.append({
            "layout": "bold_statement",
            "kicker": "THE SCOOP" if is_rumor else "THE UPDATE",
            "headline": _auto_highlight_headline(_shorten_clean(facts[0], 82)),
            "body": _shorten_clean(facts[0], 150) if len(facts[0]) > 85 else "",
        })
        used_facts = 1

    # Slide 3: Another distinct visual beat if we have more fresh facts.
    rem = [f for f in facts[used_facts:] if not (stat_hit and f == stat_hit[1])]
    if rem:
        if source_images_count >= 3:
            r_lead = _shorten_clean(rem[0], 210)
            r_second = _shorten_clean(rem[1], 210) if len(rem) > 1 else ""
            slides.append({
                "layout": "photo_caption",
                "kicker": "CLOSER LOOK",
                "headline": _auto_highlight_headline(rem[0]) if len(rem[0]) <= 78 else "",
                "body": r_second if (len(rem[0]) <= 78 and r_second) else r_lead,
            })
        elif len(rem) >= 2 and (not slides or slides[-1]["layout"] != "bento_facts"):
            tile_labels = ("ROLLOUT", "WHY IT MATTERS", "WATCH FOR")
            slides.append({
                "layout": "bento_facts",
                "kicker": "WHAT TO KNOW",
                "headline": _auto_highlight_headline(_shorten_clean(rem[0], 62)),
                "tiles": [
                    {"label": tile_labels[i % len(tile_labels)], "value": _shorten_clean(f, 92)}
                    for i, f in enumerate(rem[:3])
                ],
            })
        else:
            slides.append({
                "layout": "bold_statement",
                "kicker": "WORTH NOTING" if not is_rumor else "TAKE WITH SALT",
                "headline": _auto_highlight_headline(_shorten_clean(rem[0], 82)),
                "body": _shorten_clean(rem[1], 140) if len(rem) > 1 else "",
            })

    q_pool = _LOCAL_CLOSER_QUESTIONS.get(cat_key, _LOCAL_CLOSER_QUESTIONS["default"])
    question = q_pool[seed % len(q_pool)]
    trimmed_slides = slides[:3]
    for s_idx, s_item in enumerate(trimmed_slides, start=1):
        focus_text = s_item.get("headline") or s_item.get("body") or " ".join(
            t.get("value", "") for t in (s_item.get("tiles") or [])[:2]
        )
        s_item["image_prompt"] = build_relatable_image_prompt(topic, focus_text, variant_idx=s_idx)

    closer = {
        "eyebrow": "RUMOR CHECK" if is_rumor else _LOCAL_EYEBROWS[seed % len(_LOCAL_EYEBROWS)],
        "question": question,
        "subtext": f"Unconfirmed report via {source}" if is_rumor else f"via {source}",
        "image_prompt": build_relatable_image_prompt(topic, f"{topic.get('text', '')} {question}", variant_idx=4),
    }

    return {
        "provider": "local",
        "style": style,
        "cover": {
            "kicker": kicker,
            "headline": headline,
            "subline": subline,
            "image_prompt": build_relatable_image_prompt(topic, topic.get("text", ""), variant_idx=0),
        },
        "slides": trimmed_slides,
        "closer": closer,
        "ig_caption": None,
        "threads_posts": None,
    }


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("AI response did not contain a JSON object.")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("AI JSON root must be an object.")
    return parsed


def _contains_banned_cliche(text: str) -> bool:
    low = text.lower()
    return any(phrase in low for phrase in _BANNED_CLICHES)


def _sanitize_image_prompt(raw_prompt: Any, topic: dict, focus_text: str, variant_idx: int) -> str:
    cleaned = _clean_line(str(raw_prompt or ""))
    if len(cleaned) < 20 or _URL_RE.search(cleaned):
        return build_relatable_image_prompt(topic, focus_text, variant_idx=variant_idx)
    if "no text" not in cleaned.lower() and "zero text" not in cleaned.lower():
        cleaned = f"{cleaned.rstrip('. ')}. Photorealistic editorial photography, zero text, no words, no watermark."
    return cleaned[:340]


def _validate_and_normalize_direction(
    raw: dict[str, Any],
    topic: dict,
    fallback: dict[str, Any],
) -> dict[str, Any]:
    """Validate AI creative JSON strictly so layout, rumor labeling, and safety never break."""
    is_rumor = bool(topic.get("is_rumor"))
    source = str(topic.get("source") or "Tech").strip()

    style = str(raw.get("style") or "").strip().lower()
    if style not in VIRAL_STYLES:
        style = fallback["style"]

    raw_cover = raw.get("cover") if isinstance(raw.get("cover"), dict) else {}
    kicker = _clean_line(raw_cover.get("kicker") or fallback["cover"]["kicker"]).upper()[:26]
    if is_rumor and not any(w in kicker for w in ("RUMOR", "LEAK", "UNCONFIRMED")):
        kicker = f"RUMOR · {kicker}"[:26]

    headline = _clean_line(raw_cover.get("headline") or "")
    if not headline or len(headline.replace("==", "")) < 12 or _URL_RE.search(headline) or _contains_banned_cliche(headline):
        headline = fallback["cover"]["headline"]
    else:
        headline = _shorten_clean(headline, 105)
        if "==" not in headline:
            headline = _auto_highlight_headline(headline)

    subline = _clean_line(raw_cover.get("subline") or "")
    if _URL_RE.search(subline) or _contains_banned_cliche(subline):
        subline = ""
    else:
        subline = _shorten_clean(subline, 95)
    cover_img_prompt = _sanitize_image_prompt(raw_cover.get("image_prompt"), topic, headline, variant_idx=0)

    valid_slides: list[dict[str, Any]] = []
    for s_idx, item in enumerate((raw.get("slides") if isinstance(raw.get("slides"), list) else [])[:3], start=1):
        if not isinstance(item, dict):
            continue
        layout = str(item.get("layout") or "bold_statement").strip().lower()
        if layout not in SLIDE_LAYOUTS:
            layout = "bold_statement"
        s_kicker = _clean_line(item.get("kicker") or "").upper()[:28]
        if not s_kicker or _contains_banned_cliche(s_kicker):
            s_kicker = "WHAT CHANGED" if not is_rumor else "THE LEAK"
        s_headline = _shorten_clean(_clean_line(item.get("headline") or ""), 88)
        s_body = _shorten_clean(_clean_line(item.get("body") or ""), 170)

        if any(_URL_RE.search(val) or _contains_banned_cliche(val) for val in (s_headline, s_body)):
            continue

        slide_obj: dict[str, Any] = {
            "layout": layout,
            "kicker": s_kicker,
            "headline": s_headline,
            "body": s_body,
        }
        if layout == "big_stat":
            stat = _clean_line(item.get("stat") or "")[:16]
            stat_label = _clean_line(item.get("stat_label") or "")[:36]
            if not stat:
                slide_obj["layout"] = "bold_statement"
            else:
                slide_obj["stat"] = stat
                slide_obj["stat_label"] = stat_label or s_kicker
        elif layout == "bento_facts":
            tiles: list[dict[str, str]] = []
            for t in (item.get("tiles") if isinstance(item.get("tiles"), list) else [])[:4]:
                if not isinstance(t, dict):
                    continue
                lbl = _clean_line(t.get("label") or "").upper()[:22]
                val = _shorten_clean(_clean_line(t.get("value") or ""), 95)
                if lbl and val and not _URL_RE.search(val):
                    tiles.append({"label": lbl, "value": val})
            if len(tiles) >= 2:
                slide_obj["tiles"] = tiles
            else:
                slide_obj["layout"] = "bold_statement"
        elif layout == "versus_split":
            ll = _clean_line(item.get("left_label") or "").upper()[:22]
            lt = _shorten_clean(_clean_line(item.get("left_text") or ""), 125)
            rl = _clean_line(item.get("right_label") or "").upper()[:22]
            rt = _shorten_clean(_clean_line(item.get("right_text") or ""), 125)
            if ll and lt and rl and rt and not _URL_RE.search(lt) and not _URL_RE.search(rt):
                slide_obj.update({"left_label": ll, "left_text": lt, "right_label": rl, "right_text": rt})
            else:
                slide_obj["layout"] = "bold_statement"

        if slide_obj["headline"] or slide_obj["body"] or slide_obj.get("tiles") or slide_obj.get("stat"):
            focus = slide_obj["headline"] or slide_obj["body"] or s_kicker
            slide_obj["image_prompt"] = _sanitize_image_prompt(item.get("image_prompt"), topic, focus, variant_idx=s_idx)
            valid_slides.append(slide_obj)

    if not valid_slides:
        valid_slides = fallback["slides"]

    raw_closer = raw.get("closer") if isinstance(raw.get("closer"), dict) else {}
    c_eyebrow = _clean_line(raw_closer.get("eyebrow") or fallback["closer"]["eyebrow"]).upper()[:22]
    if _contains_banned_cliche(c_eyebrow):
        c_eyebrow = fallback["closer"]["eyebrow"]
    c_question = _shorten_clean(_clean_line(raw_closer.get("question") or ""), 120)
    if not c_question or _URL_RE.search(c_question) or _contains_banned_cliche(c_question):
        c_question = fallback["closer"]["question"]
    c_subtext = _shorten_clean(_clean_line(raw_closer.get("subtext") or ""), 64)
    if not c_subtext or _URL_RE.search(c_subtext) or _contains_banned_cliche(c_subtext):
        c_subtext = f"Unconfirmed rumor via {source}" if is_rumor else f"via {source}"
    elif is_rumor and not any(w in c_subtext.lower() for w in ("rumor", "leak", "unconfirmed")):
        c_subtext = f"Unconfirmed rumor · {c_subtext}"[:64]

    # Validate Instagram caption (body only; hashtags are appended by post_daily).
    ig_caption: str | None = None
    raw_ig = raw.get("ig_caption")
    if isinstance(raw_ig, str):
        paras = [
            _clean_line(p)
            for p in re.split(r"\n\s*\n", raw_ig.strip())
            if _clean_line(p)
        ]
        cleaned_ig = "\n\n".join(paras)
        if (
            40 <= len(cleaned_ig) <= 1650
            and not _URL_RE.search(cleaned_ig)
            and "@" not in cleaned_ig
            and "#" not in cleaned_ig
            and not _contains_banned_cliche(cleaned_ig)
        ):
            if is_rumor and not any(w in cleaned_ig.lower() for w in ("rumor", "rumour", "leak", "unconfirmed")):
                cleaned_ig = f"👀 Rumor watch: {cleaned_ig}"
            ig_caption = cleaned_ig

    # Validate Threads posts (1-2 parts, <= 485 bytes each, no URLs/@/#).
    threads_posts: list[str] | None = None
    raw_threads = raw.get("threads_posts")
    if isinstance(raw_threads, list):
        cleaned_parts: list[str] = []
        for part in raw_threads[:2]:
            if not isinstance(part, str):
                continue
            lines = [_clean_line(ln) for ln in part.splitlines() if _clean_line(ln)]
            text = "\n\n".join(lines) if len(lines) <= 3 else "\n".join(lines)
            if (
                text
                and not _URL_RE.search(text)
                and "@" not in text
                and "#" not in text
                and not _contains_banned_cliche(text)
                and len(text.encode("utf-8")) <= 495
            ):
                cleaned_parts.append(text)
        if cleaned_parts:
            if is_rumor and not any(w in cleaned_parts[0].lower() for w in ("rumor", "rumour", "leak", "unconfirmed")):
                prefixed = f"👀 Rumor: {cleaned_parts[0]}"
                if len(prefixed.encode("utf-8")) <= 495:
                    cleaned_parts[0] = prefixed
            threads_posts = cleaned_parts

    closer_img_prompt = _sanitize_image_prompt(raw_closer.get("image_prompt"), topic, c_question, variant_idx=4)

    return {
        "provider": str(raw.get("_provider") or "ai"),
        "style": style,
        "cover": {"kicker": kicker, "headline": headline, "subline": subline, "image_prompt": cover_img_prompt},
        "slides": valid_slides,
        "closer": {"eyebrow": c_eyebrow, "question": c_question, "subtext": c_subtext, "image_prompt": closer_img_prompt},
        "ig_caption": ig_caption,
        "threads_posts": threads_posts,
    }


def _build_director_prompts(topic: dict, source_images_count: int, suggested_style: str) -> tuple[str, str]:
    is_rumor = bool(topic.get("is_rumor"))
    facts = _collect_clean_facts(topic)
    facts_block = "\n".join(f"- {f}" for f in facts[:8]) or f"- {topic.get('summary') or topic.get('text')}"
    trends = ", ".join(topic.get("matched_trends") or []) or "none"

    system_prompt = (
        "You are the Creative Director & Social Editor for @thechronobyte, a top viral 2026 Instagram & Threads "
        "page covering tech, gaming, mobile, AI, space, and leaks (visual peers: Pubity, Complex, Hypebeast, "
        "The Verge, Highsnobiety, MKBHD).\n\n"
        "YOUR GOAL: Make EVERY single post feel genuinely fresh, human-written, punchy, visually varied, and "
        "100% native to current Instagram/Threads culture — NEVER like a corporate newsletter or AI template.\n\n"
        "STRICT RULES:\n"
        "1. GROUNDING: Only use facts, numbers, dates, and claims from the supplied article. NEVER invent specs, "
        "prices, or benchmarks. Convert any first-person PR ('we announced', 'our team') to sharp third-person.\n"
        "2. RUMORS: If IS_RUMOR is true, clearly frame it as an unconfirmed rumor/leak in cover kicker, caption, and Threads.\n"
        "3. ANTI-TEMPLATE BAN: NEVER write 'KEY TAKEAWAYS', 'KEY TAKEAWAY', 'INSIDE THE RELEASE', 'OFFICIAL SOURCE', "
        "'YOUR TAKE?', 'Swipe through the cards for the full visual breakdown', 'Tap link in bio for the verified release', "
        "'In conclusion', 'delve into', or 'game-changing'.\n"
        "4. VISUAL PUNCH: Cover headline MUST be 6-11 words with ==1 to 3 power words== wrapped in double-equals for "
        "vibrant accent highlighting (e.g. 'Apple Reportedly Testing ==Variable Aperture== Camera for iPhone 18 Pro').\n"
        "5. TIGHT SLIDES: Return 2 or 3 inner slides (no filler!). Mix layout types across slides "
        "('photo_caption', 'big_stat', 'bento_facts', 'bold_statement', 'versus_split'). Keep each slide ultra-scannable "
        "(12-28 words max per slide). Use 'big_stat' ONLY if a real number/price/metric appears in the article. "
        "Use 'photo_caption' when extra photos exist.\n"
        "6. HUMAN VOICE: Vary your Instagram caption and Threads style every post — crisp, witty, sharp, conversational. "
        "NO URLs, NO domain names, NO hashtags (#), NO @mentions, NO Markdown (**bold**) in any text field.\n"
        "7. UNIQUE PER-SLIDE VISUALS: NEVER repeat the same visual scene across slides! Write a distinct, concrete, "
        "100% story-relatable 'image_prompt' for 'cover', EVERY slide in 'slides', and 'closer'. Each prompt must depict "
        "a DIFFERENT subject/camera angle directly tied to that slide's specific point (e.g. wide product hero vs macro "
        "chip/lens detail vs real-world studio/gameplay scene) and end with 'photorealistic editorial photography, zero text, no words, no watermark'.\n\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "style": "one of: pubity_flash, complex_highlight, verge_magazine, cyber_bento, cinema_spotlight, swiss_brutalist, social_breaking",\n'
        '  "cover": {"kicker": "1-3 uppercase words", "headline": "6-11 words with ==highlight==", "subline": "optional 0-12 words", "image_prompt": "distinct photorealistic hero scene, zero text"},\n'
        '  "slides": [\n'
        '    {"layout": "photo_caption|big_stat|bento_facts|bold_statement|versus_split", "kicker": "2-4 fresh uppercase words", '
        '"headline": "4-10 words with optional ==highlight==", "body": "1-2 short punchy sentences (max 155 chars)", '
        '"stat": "only for big_stat e.g. 2.4x or $599", "stat_label": "only for big_stat (2-4 words)", '
        '"tiles": [{"label": "2-3 words", "value": "5-12 words"}], '
        '"left_label": "only for versus_split", "left_text": "...", "right_label": "...", "right_text": "...", '
        '"image_prompt": "distinct photorealistic visual specifically matching THIS slide, different angle from other slides, zero text"}\n'
        "  ],\n"
        '  "closer": {"eyebrow": "2-3 natural words e.g. BE HONEST or COP OR DROP?", "question": "fun specific debate question under 110 chars", "subtext": "short 3-7 word credit e.g. via MacRumors", "image_prompt": "distinct atmospheric closer photo matching the debate topic, zero text"},\n'
        '  "ig_caption": "Fresh conversational IG caption (Line 1 hook under 95 chars, 2-3 short paragraphs, ends with natural question, NO URLs/hashtags/@mentions)",\n'
        '  "threads_posts": ["Part 1 punchy conversational Threads post under 470 chars w/ 1-2 emojis", "Optional Part 2 under 470 chars ending w/ a question"]\n'
        "}"
    )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"CATEGORY_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"TRENDING_MATCHES: {trends}\n"
        f"SOURCE_PHOTOS_AVAILABLE: {source_images_count}\n"
        f"SUGGESTED_STYLE_FOR_VARIETY: {suggested_style} (feel free to use this or pick another style from the list that fits best)\n"
        f"ORIGINAL_HEADLINE: {topic.get('text', '')}\n"
        f"VERIFIED_ARTICLE_FACTS:\n{facts_block}\n"
    )
    return system_prompt, user_prompt


def _call_gemini_json(api_key: str, system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], str]:
    configured = os.getenv("GEMINI_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GEMINI_MODELS)))
    last_error: Exception | None = None

    for model in models:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        try:
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.85,
                        "maxOutputTokens": 3400,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=AI_HTTP_TIMEOUT,
            )
            if resp.status_code in {404, 429, 500, 503}:
                last_error = requests.HTTPError(f"Gemini {model} HTTP {resp.status_code}", response=resp)
                LOGGER.warning("[AI Director] Gemini model '%s' returned HTTP %s; trying next fallback.", model, resp.status_code)
                continue
            resp.raise_for_status()
            payload = resp.json()
            candidates = payload.get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
            if not text:
                raise ValueError(f"Gemini {model} returned an empty response.")
            return _extract_json_object(text), f"gemini:{model}"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            last_error = error
            LOGGER.warning("[AI Director] Gemini model '%s' failed (%s); trying next.", model, type(error).__name__)

    raise last_error or ValueError("All Gemini models failed.")


def _call_groq_json(api_key: str, system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], str]:
    configured = os.getenv("GROQ_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GROQ_MODELS)))
    last_error: Exception | None = None

    for model in models:
        try:
            resp = requests.post(
                GROQ_API_URL,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.8,
                    "max_completion_tokens": 2800,
                    "response_format": {"type": "json_object"},
                },
                timeout=AI_HTTP_TIMEOUT,
            )
            if resp.status_code in {404, 429, 500, 503}:
                last_error = requests.HTTPError(f"Groq {model} HTTP {resp.status_code}", response=resp)
                continue
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty Groq JSON response.")
            return _extract_json_object(content), f"groq:{model}"
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            last_error = error
            LOGGER.warning("[AI Director] Groq model '%s' failed (%s); trying next.", model, type(error).__name__)

    raise last_error or ValueError("All Groq models failed.")


def direct_story(
    topic: dict,
    *,
    source_images_count: int = 0,
    allow_ai: bool = True,
) -> dict[str, Any]:
    """Produce a complete AI-directed storyboard + fresh copy package (Gemini -> Groq -> local)."""
    fallback = build_local_storyboard(topic, source_images_count=source_images_count)
    if not allow_ai:
        return fallback

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        LOGGER.info("[AI Director] No GEMINI_API_KEY or GROQ_API_KEY set; using smart local viral storyboard (style=%s).", fallback["style"])
        return fallback

    started = time.monotonic()
    system_prompt, user_prompt = _build_director_prompts(topic, source_images_count, fallback["style"])

    if gemini_key:
        try:
            raw_json, provider_tag = _call_gemini_json(gemini_key, system_prompt, user_prompt)
            raw_json["_provider"] = provider_tag
            direction = _validate_and_normalize_direction(raw_json, topic, fallback)
            LOGGER.info(
                "[AI Director] %s ready | style=%s | slides=%d | ig_caption=%s | threads=%s | %.2fs",
                provider_tag,
                direction["style"],
                len(direction["slides"]) + 2,
                "custom" if direction.get("ig_caption") else "fallback",
                f"{len(direction['threads_posts'])}p" if direction.get("threads_posts") else "fallback",
                time.monotonic() - started,
            )
            return direction
        except Exception as error:
            LOGGER.warning("[AI Director] Gemini unavailable (%s, %.2fs); checking fallback.", type(error).__name__, time.monotonic() - started)

    if groq_key:
        try:
            raw_json, provider_tag = _call_groq_json(groq_key, system_prompt, user_prompt)
            raw_json["_provider"] = provider_tag
            direction = _validate_and_normalize_direction(raw_json, topic, fallback)
            LOGGER.info(
                "[AI Director] %s ready | style=%s | slides=%d | %.2fs",
                provider_tag,
                direction["style"],
                len(direction["slides"]) + 2,
                time.monotonic() - started,
            )
            return direction
        except Exception as error:
            LOGGER.warning("[AI Director] Groq unavailable (%s, %.2fs); using local viral storyboard.", type(error).__name__, time.monotonic() - started)

    return fallback


# ---------------------------------------------------------------------------
# Multi-Tier Free AI Companion Image Generation & Strict Per-Slide Dedup
# ---------------------------------------------------------------------------


def visual_signature(img: Image.Image) -> dict[str, Any]:
    """Compute aspect-crop-invariant perceptual signature using the central square + BOX area averaging."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    side = max(8, int(min(w, h) * 0.80))
    cx0 = max(0, (w - side) // 2)
    cy0 = max(0, (h - side) // 2)
    center_sq = rgb.crop((cx0, cy0, min(w, cx0 + side), min(h, cy0 + side)))

    d_grid = center_sq.convert("L").resize((9, 8), Image.Resampling.BOX).tobytes()
    d_bits = 0
    for row in range(8):
        base = row * 9
        for col in range(8):
            d_bits = (d_bits << 1) | (1 if d_grid[base + col] > d_grid[base + col + 1] else 0)

    a_px = center_sq.convert("L").resize((8, 8), Image.Resampling.BOX).tobytes()
    a_avg = sum(a_px) / 64.0
    a_bits = 0
    for val in a_px:
        a_bits = (a_bits << 1) | (1 if val >= a_avg else 0)

    c_vec = list(center_sq.resize((4, 4), Image.Resampling.BOX).tobytes())
    return {"ahash": a_bits, "dhash": d_bits, "rgb_vec": c_vec}


def are_visuals_duplicate(sig_a: dict[str, Any], sig_b: dict[str, Any]) -> bool:
    """Detect exact duplicates, format re-encodes, and responsive aspect crops of the same photo."""
    rgb_diff = sum(abs(a - b) for a, b in zip(sig_a["rgb_vec"], sig_b["rgb_vec"])) / max(1, len(sig_a["rgb_vec"]))
    ahash_dist = (sig_a["ahash"] ^ sig_b["ahash"]).bit_count()
    dhash_dist = (sig_a["dhash"] ^ sig_b["dhash"]).bit_count()
    if ahash_dist <= 4 and rgb_diff < 16.0:
        return True
    if dhash_dist <= 11 and rgb_diff < 22.0:
        return True
    return False


def _is_usable_generated_image(img: Image.Image) -> bool:
    w, h = img.size
    if w < 360 or h < 360:
        return False
    stddev = ImageStat.Stat(img.convert("L")).stddev[0]
    return stddev >= 7.5


def _generate_via_gemini_image(
    api_key: str,
    prompt: str,
    state: dict[str, Any],
    lock: threading.Lock,
) -> tuple[Image.Image, str] | None:
    with lock:
        if state.get("gemini_blocked"):
            return None

    configured = os.getenv("GEMINI_IMAGE_MODEL", "").strip()
    models = tuple(dict.fromkeys(([configured] if configured else []) + list(DEFAULT_GEMINI_IMAGE_MODELS)))

    for model in models:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        try:
            resp = requests.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseModalities": ["TEXT", "IMAGE"],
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
            candidates = resp.json().get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data") if isinstance(part, dict) else None
                b64_data = inline.get("data") if isinstance(inline, dict) else None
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
        gem_res = _generate_via_gemini_image(gemini_key, prompt, shared_state, shared_lock)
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
    max_slides: int = 5,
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
    base_seed = _story_seed(topic) % 1_000_000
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
