"""AI Creative Director powered by Google Gemini (with Groq + smart local fallback).

Transforms verified official tech/gaming/mobile/space articles into fresh,
human-sounding, on-trend Instagram carousels, captions, and Threads copy
without repetitive bot templates or fabricated facts.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from typing import Any

import requests

LOGGER = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODELS = ("llama-3.3-70b-versatile", "llama-3.1-8b-instant")
AI_HTTP_TIMEOUT = (10, 45)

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
    r"(?:US\$|AU\$|CA\$|USD|INR|EUR|GBP|[₹$€£])\s*\d[\d,.]*(?:\s*(?:million|billion|M|B|K))?\b"
    r"|\b\d+(?:\.\d+)?\s*(?:x|×|%|GB|TB|Hz|fps|mAh|nm|W|MP|hrs?|hours?|mins?|minutes?)\b"
    r"|\b\d{1,3}(?:,\d{3})+\+?",
    re.I,
)
_HIGHLIGHT_ENTITY_RE = re.compile(
    r"\b(?:iPhone\s*\d+(?:\s*(?:Pro|Max|Air|Ultra|Plus))?|Galaxy\s*(?:S|Z\s*Fold|Z\s*Flip|Tab)\s*\d*\s*(?:Ultra|FE|Plus)?|"
    r"Pixel\s*\d+(?:\s*(?:Pro|Fold|a))?|PlayStation\s*\d?|PS[456]|Xbox(?:\s+Series\s+[XS])?|"
    r"Nintendo\s+Switch\s*\d?|Steam\s+Deck|GTA\s*(?:VI|6)|RTX\s*\d{4}(?:\s*(?:Ti|Super))?|"
    r"Ryzen\s*\d+|Snapdragon\s*\d+(?:\s*Elite|\s*Gen\s*\d)?|ChatGPT|GPT-\d\w*|Claude\s*\d*(?:\.\d)?|"
    r"Gemini\s*\d*(?:\.\d)?|iOS\s*\d+|Android\s*\d+|Starship|Artemis|Blackwell|Rubin|"
    r"Instagram(?:\s+for\s+TV)?|WhatsApp|Threads|Apple|NVIDIA|OpenAI|Google|Meta|Sony|Microsoft|Samsung|AMD|Intel)\b",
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
            if e - s <= max(24, int(len(clean) * 0.45)):
                return f"{clean[:s]}=={clean[s:e]}=={clean[e:]}"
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


def _collect_clean_facts(topic: dict) -> list[str]:
    source = str(topic.get("source") or "")
    raw = list(topic.get("paragraphs") or []) + list(topic.get("content_blocks") or [])
    if not raw and topic.get("summary"):
        raw = [str(topic["summary"])]
    title_low = _clean_line(topic.get("text", "")).lower()
    facts: list[str] = []
    seen: set[str] = set()
    for block in raw:
        cleaned = _strip_first_person_pr(_clean_line(block), source)
        cleaned = re.sub(r"\s*(?:\[\u2026\]|\[\.\.\.\]|…)$", "", cleaned).strip()
        if len(cleaned) < 28 or cleaned.lower() == title_low:
            continue
        for sent in re.split(r"(?<=[.!?])\s+", cleaned):
            s = sent.strip()
            if len(s) < 28 or s.lower()[:48] in seen:
                continue
            seen.add(s.lower()[:48])
            facts.append(s)
            if len(facts) >= 8:
                return facts
    return facts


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

    headline = _auto_highlight_headline(_shorten_clean(topic.get("text", ""), 92))
    subline = _shorten_clean(facts[0], 95) if (facts and style in {"verge_magazine", "cyber_bento", "swiss_brutalist"}) else ""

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
        f_lead = _shorten_clean(facts[0], 145)
        f_second = _shorten_clean(facts[1], 145) if len(facts) > 1 else ""
        slides.append({
            "layout": "photo_caption",
            "kicker": "UNCONFIRMED LEAK" if is_rumor else "WHAT CHANGED",
            "headline": _auto_highlight_headline(_shorten_clean(facts[0], 78)) if len(facts[0]) <= 78 else "",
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
            slides.append({
                "layout": "photo_caption",
                "kicker": "CLOSER LOOK",
                "headline": _auto_highlight_headline(_shorten_clean(rem[0], 66)),
                "body": _shorten_clean(rem[1], 135) if len(rem) > 1 else _shorten_clean(rem[0], 140),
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
    closer = {
        "eyebrow": "RUMOR CHECK" if is_rumor else _LOCAL_EYEBROWS[seed % len(_LOCAL_EYEBROWS)],
        "question": question,
        "subtext": f"Unconfirmed report via {source}" if is_rumor else f"via {source}",
    }

    return {
        "provider": "local",
        "style": style,
        "cover": {
            "kicker": kicker,
            "headline": headline,
            "subline": subline,
        },
        "slides": slides[:3],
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

    valid_slides: list[dict[str, Any]] = []
    for item in (raw.get("slides") if isinstance(raw.get("slides"), list) else [])[:3]:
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

    return {
        "provider": str(raw.get("_provider") or "ai"),
        "style": style,
        "cover": {"kicker": kicker, "headline": headline, "subline": subline},
        "slides": valid_slides,
        "closer": {"eyebrow": c_eyebrow, "question": c_question, "subtext": c_subtext},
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
        "NO URLs, NO domain names, NO hashtags (#), NO @mentions, NO Markdown (**bold**) in any text field.\n\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "style": "one of: pubity_flash, complex_highlight, verge_magazine, cyber_bento, cinema_spotlight, swiss_brutalist, social_breaking",\n'
        '  "cover": {"kicker": "1-3 uppercase words", "headline": "6-11 words with ==highlight==", "subline": "optional 0-12 words"},\n'
        '  "slides": [\n'
        '    {"layout": "photo_caption|big_stat|bento_facts|bold_statement|versus_split", "kicker": "2-4 fresh uppercase words", '
        '"headline": "4-10 words with optional ==highlight==", "body": "1-2 short punchy sentences (max 155 chars)", '
        '"stat": "only for big_stat e.g. 2.4x or $599", "stat_label": "only for big_stat (2-4 words)", '
        '"tiles": [{"label": "2-3 words", "value": "5-12 words"}], '
        '"left_label": "only for versus_split", "left_text": "...", "right_label": "...", "right_text": "..."}\n'
        "  ],\n"
        '  "closer": {"eyebrow": "2-3 natural words e.g. BE HONEST or COP OR DROP?", "question": "fun specific debate question under 110 chars", "subtext": "short 3-7 word credit e.g. via MacRumors"},\n'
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
                        "maxOutputTokens": 2400,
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
                    "max_completion_tokens": 1800,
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
