"""Carousel creative direction: local storyboard plus optional Gemini/Groq art direction.
"""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

from poster.ai.images import build_relatable_image_prompt, sanitize_image_prompt
from poster.ai.llm import call_gemini_json, call_groq_json
from poster.config import parse_bool_env
from poster.news.topics import story_category_key
from poster.utils.seeds import story_seed
from poster.utils.text import (
    HIGHLIGHT_ENTITY_RE,
    STAT_RE,
    URL_RE,
    clean_line,
    shorten_clean,
)

LOGGER = logging.getLogger(__name__)

VIRAL_STYLES = (
    "pubity_flash",       # Full-bleed vivid photo + bold condensed headline w/ electric inline highlight
    "complex_highlight",  # Streetwear/culture poster w/ solid marker-highlight ink blocks + high-energy type
    "verge_magazine",     # Editorial magazine cover mixing bold grotesk + sculptural italic serif accents
    "cyber_bento",        # Sleek dark studio hardware/AI aesthetic + Apple/Nothing glass Bento spec grid
    "cinema_spotlight",   # Dramatic movie/game-drop poster w/ atmospheric lighting & widescreen photo crops
    "swiss_brutalist",    # Crisp high-contrast bone/obsidian Swiss poster + stark oversized display type
    "social_breaking",    # Clean modern breaking-news social card w/ vibrant photo & punchy inline pop
    "liquid_glass_2026",  # 2026 Apple Liquid Glass translucent frosted card over vivid photo + specular glow
    "zine_collage",       # 2026 tactile warm-paper zine collage w/ raw highlighter tape & oversized type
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


def auto_highlight_headline(headline: str) -> str:
    """Wrap 1-2 high-impact words in ==...== for viral Instagram color pop."""
    clean = clean_line(headline).replace("==", "")
    if not clean:
        return clean
    for pattern in (STAT_RE, HIGHLIGHT_ENTITY_RE):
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
        pool = ("pubity_flash", "zine_collage", "complex_highlight", "social_breaking", "swiss_brutalist")
    elif any(k in combined for k in ("xbox", "playstation", "ps5", "ps6", "nintendo", "ign", "eurogamer", "pc gamer", "polygon", "gta", "game")):
        pool = ("cinema_spotlight", "pubity_flash", "complex_highlight", "liquid_glass_2026", "verge_magazine")
    elif any(k in combined for k in ("gpu", "cpu", "rtx", "ryzen", "snapdragon", "chip", "iphone", "galaxy", "pixel", "blackwell", "nvidia", "amd", "apple")):
        pool = ("liquid_glass_2026", "pubity_flash", "cyber_bento", "complex_highlight", "swiss_brutalist", "social_breaking")
    elif any(k in combined for k in ("space", "nasa", "rocket", "starship", "artemis")):
        pool = ("cinema_spotlight", "liquid_glass_2026", "pubity_flash", "verge_magazine")
    else:
        pool = VIRAL_STYLES

    if not has_photo:
        # Without a source photo, bold typographic/bento/zine styles shine best.
        photo_light = tuple(s for s in pool if s in {"cyber_bento", "swiss_brutalist", "zine_collage", "complex_highlight", "verge_magazine"})
        if photo_light:
            pool = photo_light

    return pool[seed % len(pool)]


def collect_clean_facts(topic: dict, *, max_facts: int = 24) -> list[str]:
    source = str(topic.get("source") or "")
    raw = list(topic.get("paragraphs") or []) + list(topic.get("content_blocks") or [])
    if not raw and topic.get("summary"):
        raw = [str(topic["summary"])]
    title_low = clean_line(topic.get("text", "")).lower()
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
        cleaned = _strip_first_person_pr(clean_line(block), source)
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


_DYNAMIC_SLIDE_KICKERS = (
    "WHAT CHANGED",
    "HOW IT WORKS",
    "UNDER THE HOOD",
    "KEY DETAILS",
    "WHY IT MATTERS",
    "WHAT'S NEXT",
    "REAL-WORLD IMPACT",
    "THE BOTTOM LINE",
)


def build_local_storyboard(topic: dict, source_images_count: int = 0, max_inner_slides: int = 8) -> dict[str, Any]:
    """Build a dynamic, zero-boilerplate IG storyboard that scales slides (up to 10 total) to fit all key facts."""
    seed = story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    style = _pick_style_for_story(topic, seed, has_photo=source_images_count > 0)
    facts = collect_clean_facts(topic, max_facts=24)
    cat_key = story_category_key(topic)
    cap_inner = max(1, min(8, int(max_inner_slides)))

    raw_tag = clean_line(topic.get("topic_tag") or source).upper()
    if is_rumor:
        kicker = f"RUMOR · {raw_tag}" if "RUMOR" not in raw_tag else raw_tag
    else:
        kicker = raw_tag[:22]

    headline = auto_highlight_headline(shorten_clean(topic.get("text", ""), 104))
    subline = facts[0] if (facts and len(facts[0]) <= 125 and style in {"verge_magazine", "cyber_bento", "swiss_brutalist"}) else ""

    slides: list[dict[str, Any]] = []
    remaining = list(facts)

    # Identify a real numeric hero stat in the article facts (if present) for a dedicated big_stat card.
    stat_hit: tuple[str, str] | None = None
    for f in remaining:
        m = STAT_RE.search(f)
        if m:
            tok = " ".join(m.group(0).split())
            if len(tok) <= 14:
                stat_hit = (tok, f)
                break

    # Slide 2: Lead context slide — photo_caption if extra photos exist, else big_stat, else bento_facts/bold_statement.
    if source_images_count >= 2 and remaining:
        f_lead = shorten_clean(remaining[0], 250)
        f_second = shorten_clean(remaining[1], 250) if len(remaining) > 1 else ""
        if len(remaining[0]) <= 84 and f_second:
            slides.append({
                "layout": "photo_caption",
                "kicker": "UNCONFIRMED LEAK" if is_rumor else "WHAT CHANGED",
                "headline": auto_highlight_headline(remaining[0]),
                "body": f_second,
            })
            remaining = remaining[2:]
        else:
            slides.append({
                "layout": "photo_caption",
                "kicker": "UNCONFIRMED LEAK" if is_rumor else "WHAT CHANGED",
                "headline": auto_highlight_headline(shorten_clean(remaining[0], 78)),
                "body": f_second or f_lead,
            })
            remaining = remaining[2:] if f_second else remaining[1:]
    elif stat_hit is not None:
        tok, stat_sentence = stat_hit
        slides.append({
            "layout": "big_stat",
            "kicker": "BY THE NUMBERS",
            "stat": tok,
            "stat_label": raw_tag[:28],
            "headline": auto_highlight_headline(shorten_clean(stat_sentence, 84)),
            "body": shorten_clean(stat_sentence, 230),
        })
        remaining = [f for f in remaining if f != stat_sentence]
    elif len(remaining) >= 2:
        tile_labels = ("WHAT'S NEW", "THE SHIFT", "HOW IT WORKS", "BOTTOM LINE")
        take = min(3, len(remaining))
        tiles = [
            {"label": tile_labels[i % len(tile_labels)], "value": shorten_clean(f, 130)}
            for i, f in enumerate(remaining[:take])
        ]
        slides.append({
            "layout": "bento_facts",
            "kicker": "RUMOR BREAKDOWN" if is_rumor else "THE BREAKDOWN",
            "headline": auto_highlight_headline(shorten_clean(topic.get("text", ""), 72)),
            "tiles": tiles,
        })
        remaining = remaining[take:]
    elif remaining:
        slides.append({
            "layout": "bold_statement",
            "kicker": "THE SCOOP" if is_rumor else "THE UPDATE",
            "headline": auto_highlight_headline(shorten_clean(remaining[0], 88)),
            "body": shorten_clean(remaining[0], 220) if len(remaining[0]) > 88 else "",
        })
        remaining = remaining[1:]

    # Dynamically add slides for ALL remaining facts up to cap_inner (up to 10 slides total w/ cover + closer)
    # so rich articles, repos, papers, and product launches are explained clearly without losing details.
    stat_used = any(s.get("layout") == "big_stat" for s in slides)
    while remaining and len(slides) < cap_inner:
        slide_pos = len(slides)
        kicker_lbl = (
            "TAKE WITH SALT"
            if (is_rumor and slide_pos == cap_inner - 1)
            else _DYNAMIC_SLIDE_KICKERS[slide_pos % len(_DYNAMIC_SLIDE_KICKERS)]
        )
        prev_layout = slides[-1]["layout"] if slides else ""

        # Surface the big_stat card if we didn't use it on Slide 2 and its sentence is still pending.
        if not stat_used and stat_hit is not None and stat_hit[1] in remaining:
            tok, stat_sentence = stat_hit
            slides.append({
                "layout": "big_stat",
                "kicker": "BY THE NUMBERS",
                "stat": tok,
                "stat_label": raw_tag[:28],
                "headline": auto_highlight_headline(shorten_clean(stat_sentence, 84)),
                "body": shorten_clean(stat_sentence, 230),
            })
            remaining = [f for f in remaining if f != stat_sentence]
            stat_used = True
            continue

        # Extra verified source photo slide if available.
        if source_images_count >= slide_pos + 2:
            r_lead = shorten_clean(remaining[0], 250)
            r_second = shorten_clean(remaining[1], 250) if len(remaining) > 1 else ""
            slides.append({
                "layout": "photo_caption",
                "kicker": kicker_lbl,
                "headline": auto_highlight_headline(shorten_clean(remaining[0], 80)),
                "body": r_second or r_lead,
            })
            remaining = remaining[2:] if r_second else remaining[1:]
            continue

        # Alternate cleanly between bento_facts (packs 3 crisp facts clearly) and bold_statement (1-2 fuller sentences).
        if len(remaining) >= 3 and prev_layout != "bento_facts":
            tile_labels = ("DETAIL", "IMPACT", "ROLLOUT", "CONTEXT")
            take = 3
            slides.append({
                "layout": "bento_facts",
                "kicker": kicker_lbl,
                "headline": auto_highlight_headline(shorten_clean(remaining[0], 72)),
                "tiles": [
                    {"label": tile_labels[i % len(tile_labels)], "value": shorten_clean(f, 130)}
                    for i, f in enumerate(remaining[:take])
                ],
            })
            remaining = remaining[take:]
        elif len(remaining) == 2 and prev_layout == "bold_statement":
            slides.append({
                "layout": "versus_split",
                "kicker": kicker_lbl,
                "headline": auto_highlight_headline(shorten_clean(remaining[0], 74)),
                "left_label": "KEY DETAIL",
                "left_text": shorten_clean(remaining[0], 160),
                "right_label": "WHAT IT MEANS",
                "right_text": shorten_clean(remaining[1], 160),
            })
            remaining = remaining[2:]
        else:
            lead = remaining[0]
            body = shorten_clean(remaining[1], 240) if len(remaining) > 1 else (
                shorten_clean(lead, 240) if len(lead) > 92 else ""
            )
            slides.append({
                "layout": "bold_statement",
                "kicker": kicker_lbl,
                "headline": auto_highlight_headline(shorten_clean(lead, 88)),
                "body": body,
            })
            remaining = remaining[2:] if len(remaining) > 1 else remaining[1:]

    q_pool = _LOCAL_CLOSER_QUESTIONS.get(cat_key, _LOCAL_CLOSER_QUESTIONS["default"])
    question = q_pool[seed % len(q_pool)]
    trimmed_slides = slides[:cap_inner]
    for s_idx, s_item in enumerate(trimmed_slides, start=1):
        focus_text = s_item.get("headline") or s_item.get("body") or " ".join(
            t.get("value", "") for t in (s_item.get("tiles") or [])[:2]
        )
        s_item["image_prompt"] = build_relatable_image_prompt(topic, focus_text, variant_idx=s_idx)

    closer = {
        "eyebrow": "RUMOR CHECK" if is_rumor else _LOCAL_EYEBROWS[seed % len(_LOCAL_EYEBROWS)],
        "question": question,
        "subtext": f"Unconfirmed report via {source}" if is_rumor else f"via {source}",
        "image_prompt": build_relatable_image_prompt(topic, f"{topic.get('text', '')} {question}", variant_idx=len(trimmed_slides) + 1),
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


def contains_banned_cliche(text: str) -> bool:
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
    kicker = clean_line(raw_cover.get("kicker") or fallback["cover"]["kicker"]).upper()[:26]
    if is_rumor and not any(w in kicker for w in ("RUMOR", "LEAK", "UNCONFIRMED")):
        kicker = f"RUMOR · {kicker}"[:26]

    headline = clean_line(raw_cover.get("headline") or "")
    if not headline or len(headline.replace("==", "")) < 12 or URL_RE.search(headline) or contains_banned_cliche(headline):
        headline = fallback["cover"]["headline"]
    else:
        headline = shorten_clean(headline, 105)
        if "==" not in headline:
            headline = auto_highlight_headline(headline)

    subline = clean_line(raw_cover.get("subline") or "")
    if URL_RE.search(subline) or contains_banned_cliche(subline):
        subline = ""
    else:
        subline = shorten_clean(subline, 95)
    cover_img_prompt = sanitize_image_prompt(raw_cover.get("image_prompt"), topic, headline, variant_idx=0)

    valid_slides: list[dict[str, Any]] = []
    for s_idx, item in enumerate((raw.get("slides") if isinstance(raw.get("slides"), list) else [])[:8], start=1):
        if not isinstance(item, dict):
            continue
        layout = str(item.get("layout") or "bold_statement").strip().lower()
        if layout not in SLIDE_LAYOUTS:
            layout = "bold_statement"
        s_kicker = clean_line(item.get("kicker") or "").upper()[:28]
        if not s_kicker or contains_banned_cliche(s_kicker):
            s_kicker = "WHAT CHANGED" if not is_rumor else "THE LEAK"
        s_headline = shorten_clean(clean_line(item.get("headline") or ""), 98)
        s_body = shorten_clean(clean_line(item.get("body") or ""), 260)

        if any(URL_RE.search(val) or contains_banned_cliche(val) for val in (s_headline, s_body)):
            continue

        slide_obj: dict[str, Any] = {
            "layout": layout,
            "kicker": s_kicker,
            "headline": s_headline,
            "body": s_body,
        }
        if layout == "big_stat":
            stat = clean_line(item.get("stat") or "")[:16]
            stat_label = clean_line(item.get("stat_label") or "")[:36]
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
                lbl = clean_line(t.get("label") or "").upper()[:22]
                val = shorten_clean(clean_line(t.get("value") or ""), 135)
                if lbl and val and not URL_RE.search(val):
                    tiles.append({"label": lbl, "value": val})
            if len(tiles) >= 2:
                slide_obj["tiles"] = tiles
            else:
                slide_obj["layout"] = "bold_statement"
        elif layout == "versus_split":
            ll = clean_line(item.get("left_label") or "").upper()[:22]
            lt = shorten_clean(clean_line(item.get("left_text") or ""), 165)
            rl = clean_line(item.get("right_label") or "").upper()[:22]
            rt = shorten_clean(clean_line(item.get("right_text") or ""), 165)
            if ll and lt and rl and rt and not URL_RE.search(lt) and not URL_RE.search(rt):
                slide_obj.update({"left_label": ll, "left_text": lt, "right_label": rl, "right_text": rt})
            else:
                slide_obj["layout"] = "bold_statement"

        if slide_obj["headline"] or slide_obj["body"] or slide_obj.get("tiles") or slide_obj.get("stat"):
            focus = slide_obj["headline"] or slide_obj["body"] or s_kicker
            slide_obj["image_prompt"] = sanitize_image_prompt(item.get("image_prompt"), topic, focus, variant_idx=s_idx)
            valid_slides.append(slide_obj)

    if not valid_slides:
        valid_slides = fallback["slides"]

    raw_closer = raw.get("closer") if isinstance(raw.get("closer"), dict) else {}
    c_eyebrow = clean_line(raw_closer.get("eyebrow") or fallback["closer"]["eyebrow"]).upper()[:22]
    if contains_banned_cliche(c_eyebrow):
        c_eyebrow = fallback["closer"]["eyebrow"]
    c_question = shorten_clean(clean_line(raw_closer.get("question") or ""), 120)
    if not c_question or URL_RE.search(c_question) or contains_banned_cliche(c_question):
        c_question = fallback["closer"]["question"]
    c_subtext = shorten_clean(clean_line(raw_closer.get("subtext") or ""), 64)
    if not c_subtext or URL_RE.search(c_subtext) or contains_banned_cliche(c_subtext):
        c_subtext = f"Unconfirmed rumor via {source}" if is_rumor else f"via {source}"
    elif is_rumor and not any(w in c_subtext.lower() for w in ("rumor", "leak", "unconfirmed")):
        c_subtext = f"Unconfirmed rumor · {c_subtext}"[:64]

    # Validate Instagram caption (body only; hashtags are appended by post_daily).
    ig_caption: str | None = None
    raw_ig = raw.get("ig_caption")
    if isinstance(raw_ig, str):
        paras = [
            clean_line(p)
            for p in re.split(r"\n\s*\n", raw_ig.strip())
            if clean_line(p)
        ]
        cleaned_ig = "\n\n".join(paras)
        if (
            40 <= len(cleaned_ig) <= 1850
            and not URL_RE.search(cleaned_ig)
            and "@" not in cleaned_ig
            and "#" not in cleaned_ig
            and not contains_banned_cliche(cleaned_ig)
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
            lines = [clean_line(ln) for ln in part.splitlines() if clean_line(ln)]
            text = "\n\n".join(lines) if len(lines) <= 3 else "\n".join(lines)
            if (
                text
                and not URL_RE.search(text)
                and "@" not in text
                and "#" not in text
                and not contains_banned_cliche(text)
                and len(text.encode("utf-8")) <= 495
            ):
                cleaned_parts.append(text)
        if cleaned_parts:
            if is_rumor and not any(w in cleaned_parts[0].lower() for w in ("rumor", "rumour", "leak", "unconfirmed")):
                prefixed = f"👀 Rumor: {cleaned_parts[0]}"
                if len(prefixed.encode("utf-8")) <= 495:
                    cleaned_parts[0] = prefixed
            threads_posts = cleaned_parts

    closer_img_prompt = sanitize_image_prompt(
        raw_closer.get("image_prompt"),
        topic,
        c_question,
        variant_idx=len(valid_slides) + 1,
    )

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
    facts = collect_clean_facts(topic, max_facts=24)
    facts_block = "\n".join(f"- {f}" for f in facts[:18]) or f"- {topic.get('summary') or topic.get('text')}"
    trends = ", ".join(topic.get("matched_trends") or []) or "none"
    recommended_inner = max(2, min(8, (len(facts) + 1) // 2))

    system_prompt = (
        "You are the Creative Director & Viral Growth Editor for @thechronobyte, a top 2026 Instagram & Threads "
        "page engineered to hit 100K+ views covering tech, gaming, mobile, AI, film, careers, and space.\n\n"
        "YOUR GOAL: Turn verified news into a **save-worthy, DM-forwardable 2026 carousel + human Threads post** — "
        "NEVER a dry RSS summary! Explain WHAT happened, HOW it works, WHY it matters to everyday people, real numbers, "
        "and the honest catch clearly.\n\n"
        "STRICT 2026 VIRAL RULES:\n"
        "1. GROUNDING: Only use facts, numbers, dates, and claims from the supplied article. NEVER invent specs, "
        "prices, or benchmarks. Convert any first-person PR ('we announced', 'our team') to sharp third-person.\n"
        "2. RUMORS: If IS_RUMOR is true, clearly frame it as an unconfirmed rumor/leak in cover kicker, caption, and Threads.\n"
        "3. ANTI-TEMPLATE BAN: NEVER write 'KEY TAKEAWAYS', 'KEY TAKEAWAY', 'INSIDE THE RELEASE', 'OFFICIAL SOURCE', "
        "'YOUR TAKE?', 'Swipe through the cards for the full visual breakdown', 'Tap link in bio for the verified release', "
        "'In conclusion', 'delve into', or 'game-changing'.\n"
        "4. DOUBLE-HOOK CAROUSEL ARCHITECTURE (Slide 1 + Slide 2 Re-Serve Mechanic):\n"
        "   - Slide 1 Cover headline MUST be a scroll-stopping 6-11 word curiosity/tension hook (NOT a boring press-release title!) "
        "with ==1 to 3 power words== wrapped in double-equals for accent pop.\n"
        "   - Slide 2 (slides[0]) MUST ALSO work as a standalone scroll-stopping hook (Instagram re-serves Slide 2 in the feed "
        "to anyone who scrolled past Slide 1!). Make slides[0] lead with the wildest fact, contrast, or 'nobody noticed' twist.\n"
        "5. DYNAMIC SLIDE COUNT & SAVE-WORTHY CLARITY: Dynamically return **2 to 8 inner slides** (4 to 10 total slides) "
        "so every important point is clearly explained (20-45 clear words per slide, complete sentences — zero vague one-liners!). "
        "Mix layout types ('photo_caption', 'big_stat', 'bento_facts', 'bold_statement', 'versus_split'). Use 'big_stat' ONLY "
        "when a real number/price/metric appears in the article. Include a 'versus_split' (Hype vs Catch / Before vs After) "
        "or 'bento_facts' cheat-sheet slide whenever possible so viewers hit SAVE and DM it to friends!\n"
        "6. 2026 INSTAGRAM SEO CAPTION & HIGH-VELOCITY THREADS VOICE:\n"
        "   - ig_caption: Line 1 scroll-stopping hook with natural searchable keywords under 88 chars, 2-3 punchy human paragraphs, "
        "and a natural DM-share + debate closer ('Send this to...').\n"
        "   - threads_posts: NEVER sound like a news bot ('Fresh from TechCrunch:'). Open with a sharp human take, counter-intuitive "
        "angle, or jaw-dropping stat + crisp scannable lines + an effortless 1-line debate question to spark replies in the first 30 mins.\n"
        "   - NO URLs, NO domain names, NO hashtags (#), NO @mentions, NO Markdown (**bold**) in any text field.\n"
        "7. UNIQUE PER-SLIDE VISUALS: NEVER repeat the same visual scene across slides! Write a distinct, concrete, "
        "100% story-relatable 'image_prompt' for 'cover', EVERY slide in 'slides', and 'closer'. Each prompt must depict "
        "a DIFFERENT subject/camera angle directly tied to that slide's specific point and end with "
        "'photorealistic editorial photography, zero text, no words, no watermark'.\n\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "style": "one of: pubity_flash, complex_highlight, verge_magazine, cyber_bento, cinema_spotlight, swiss_brutalist, social_breaking, liquid_glass_2026, zine_collage",\n'
        '  "cover": {"kicker": "1-3 uppercase words", "headline": "6-11 scroll-stopping words with ==highlight==", "subline": "optional 0-16 words", "image_prompt": "distinct photorealistic hero scene, zero text"},\n'
        '  "slides": [\n'
        '    {"layout": "photo_caption|big_stat|bento_facts|bold_statement|versus_split", "kicker": "2-4 fresh uppercase words", '
        '"headline": "5-12 words with optional ==highlight==", "body": "1-3 crystal-clear sentences explaining this point completely (max 245 chars)", '
        '"stat": "only for big_stat e.g. 2.4x or $599", "stat_label": "only for big_stat (2-4 words)", '
        '"tiles": [{"label": "2-3 words", "value": "8-18 clear words explaining this detail"}], '
        '"left_label": "only for versus_split", "left_text": "...", "right_label": "...", "right_text": "...", '
        '"image_prompt": "distinct photorealistic visual specifically matching THIS slide, different angle from other slides, zero text"}\n'
        "  ],\n"
        '  "closer": {"eyebrow": "2-3 natural words e.g. BE HONEST or PICK A SIDE", "question": "fun specific debate question under 110 chars", "subtext": "short 3-7 word credit e.g. via MacRumors", "image_prompt": "distinct atmospheric closer photo matching the debate topic, zero text"},\n'
        '  "ig_caption": "2026 Instagram-SEO caption (Line 1 hook under 88 chars, 2-3 punchy paragraphs explaining the full story & why it matters, natural DM-share + question closer, NO URLs/hashtags/@mentions)",\n'
        '  "threads_posts": ["Part 1 sharp human Threads post (NO bot header, scroll-stopping opener + key fact, under 470 chars)", "Optional Part 2 under 470 chars ending w/ an easy-to-reply debate question"]\n'
        "}"
    )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"CATEGORY_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"TRENDING_MATCHES: {trends}\n"
        f"SOURCE_PHOTOS_AVAILABLE: {source_images_count}\n"
        f"FACT_COUNT: {len(facts)} (recommended inner slides: {recommended_inner}, allowed: 2 to 8 inner slides)\n"
        f"SUGGESTED_STYLE_FOR_VARIETY: {suggested_style} (feel free to use this or pick another style from the list that fits best)\n"
        f"ORIGINAL_HEADLINE: {topic.get('text', '')}\n"
        f"VERIFIED_ARTICLE_FACTS:\n{facts_block}\n"
    )
    return system_prompt, user_prompt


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
            raw_json, provider_tag = call_gemini_json(gemini_key, system_prompt, user_prompt)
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
            raw_json, provider_tag = call_groq_json(groq_key, system_prompt, user_prompt)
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


def prepare_ai_direction(topic: dict, source_images_count: int = 0) -> dict | None:
    """Run the unified Gemini/Groq Creative Director once per story when AI mode is active."""
    if isinstance(topic.get("ai_direction"), dict):
        return topic["ai_direction"]
    if parse_bool_env("STRICT_SOURCE_MODE", "true") == "true":
        return None
    if not os.getenv("GEMINI_API_KEY", "").strip() and not os.getenv("GROQ_API_KEY", "").strip():
        return None

    direction = direct_story(topic, source_images_count=source_images_count, allow_ai=True)
    topic["ai_direction"] = direction
    return direction
