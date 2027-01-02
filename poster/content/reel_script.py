"""45-second Reel scripting: beats, voiceover lines, template/mood/voice selection.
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
from poster.content.reel_styles import (
    DELIVERY_STYLES,
    INTERACTIVE_MODES,
    classify_delivery_style,
    get_delivery_style_profile,
)
from poster.content.storyboard import (
    auto_highlight_headline,
    collect_clean_facts,
    contains_banned_cliche,
)
from poster.news.topics import story_category_key
from poster.utils.seeds import story_seed
from poster.utils.text import HIGHLIGHT_ENTITY_RE, STAT_RE, URL_RE, clean_line

LOGGER = logging.getLogger(__name__)

REEL_TEMPLATES = (
    "studio_glass",
    "bold_flash",
    "cyber_hud",
    "editorial_mag",
    "swiss_brutalist",
    "cinema_spotlight",
)


AUDIO_MOODS = (
    "cyber_pulse",
    "dark_tension",
    "arcade_drive",
    "clean_minimal",
    "orbital_ambient",
)


VOICE_VIBES = (
    "energetic_male",
    "crisp_female",
    "british_tech",
    "hype_gaming",
)


BEAT_KINDS = (
    "hook",
    "setup",
    "deep_dive",
    "numbers",
    "catch",
    "interactive",
)

HOST_EMOTIONS = (
    "excited",
    "explaining",
    "pointing",
    "amazed",
    "skeptical",
    "asking",
)

VISUAL_SCENE_TYPES = (
    "media_spotlight",
    "ui_simulation",
    "animated_bar_chart",
    "animated_flowchart",
    "stat_odometer",
    "timeline_shift",
    "versus_duel",
    "interactive_closer",
)

STORY_FORMATS = (
    "myth_buster",
    "classified_dossier",
    "terminal_teardown",
    "group_chat_drama",
    "versus_showdown",
    "cinema_cold_open",
    "timeline_shift",
    "investigative_brief",
)

_DEFAULT_EMOTION_BY_KIND = {
    "hook": "excited",
    "setup": "explaining",
    "deep_dive": "pointing",
    "numbers": "amazed",
    "catch": "skeptical",
    "interactive": "asking",
}

_UI_STORY_RE = re.compile(
    r"\b(app|toggle|switch\s+off|feature|search|setting|ui|interface|ios|android|update|beta|mode|dashboard|workspace|browser|chat|prompt|audio\s+overview|notification)\b",
    re.I,
)


_REEL_VOTE_PRESETS = {
    "rumor": ("BUYING IT 🔥", "PURE HYPE 💀", "REAL OR FAKE? COMMENT BELOW"),
    "gaming": ("DAY ONE 🎮", "HARD SKIP 💀", "PLAYING OR PASSING?"),
    "mobile": ("UPGRADE 📱", "KEEP MINE ✌️", "WORTH THE SWITCH?"),
    "ai": ("USEFUL ⚡", "OVERHYPED 🥱", "GAME-CHANGER OR NOISE?"),
    "space": ("WATCHING 🚀", "MEH 👀", "BIGGEST LAUNCH OF THE YEAR?"),
    "default": ("BIG WIN 🔥", "EASY SKIP 💀", "DROP YOUR TAKE BELOW"),
}


_DANGLING_WORDS = frozenset({
    "a", "an", "the", "of", "to", "for", "in", "on", "at", "with", "from", "by", "as",
    "and", "or", "but", "is", "was", "are", "were", "be", "that", "its", "their", "this", "which",
})


def _pick_reel_template(topic: dict, seed: int) -> str:
    """Choose a fresh, category-appropriate visual template so consecutive Reels never look identical."""
    cat = story_category_key(topic)
    pools = {
        "rumor": ("swiss_brutalist", "bold_flash", "cyber_hud", "editorial_mag"),
        "gaming": ("cinema_spotlight", "bold_flash", "swiss_brutalist", "studio_glass"),
        "mobile": ("studio_glass", "editorial_mag", "bold_flash", "swiss_brutalist"),
        "ai": ("cyber_hud", "studio_glass", "editorial_mag", "swiss_brutalist"),
        "space": ("cinema_spotlight", "editorial_mag", "studio_glass", "cyber_hud"),
        "default": REEL_TEMPLATES,
    }
    pool = pools.get(cat, REEL_TEMPLATES)
    return pool[seed % len(pool)]


def _pick_story_format(topic: dict, delivery_style: str, seed: int) -> str:
    """Pick a distinct narrative storytelling format so consecutive Reels vary structure and visual metaphor."""
    if delivery_style == "sensitive_serious":
        pool = ("investigative_brief", "timeline_shift")
    elif topic.get("is_rumor") or delivery_style == "rumor_detective":
        pool = ("classified_dossier", "group_chat_drama", "myth_buster")
    elif delivery_style == "builder_hacker" or topic.get("github_repo") or topic.get("hf_model"):
        pool = ("terminal_teardown", "myth_buster", "timeline_shift")
    elif delivery_style == "versus_debate":
        pool = ("versus_showdown", "group_chat_drama", "myth_buster")
    elif delivery_style in {"hype_drop", "future_moonshot"}:
        pool = ("cinema_cold_open", "timeline_shift", "versus_showdown")
    elif delivery_style == "funny_playful":
        pool = ("group_chat_drama", "myth_buster", "versus_showdown")
    elif delivery_style == "deep_lab_nerdy":
        pool = ("terminal_teardown", "timeline_shift", "classified_dossier")
    else:
        pool = (
            "cinema_cold_open",
            "group_chat_drama",
            "myth_buster",
            "timeline_shift",
            "classified_dossier",
            "versus_showdown",
        )
    return pool[(seed // 5) % len(pool)]


def _default_visual_idea(kind: str, story_format: str, subject: str, stat_val: str = "") -> str:
    """Generate a tailored 1-sentence HyperFrames visual concept per beat and story format."""
    subj = clean_line(subject)[:36] or "the story"
    fmt_map: dict[str, dict[str, str]] = {
        "classified_dossier": {
            "hook": f"Noir dossier slams open with sliding black redaction bars peeling off {subj} over full-bleed photo.",
            "setup": "Evidence clipboard pins key verified quote while a yellow highlighter sweeps across the headline.",
            "deep_dive": "Three evidence Polaroids and inked annotations unfold sequentially with connecting red string SVG.",
            "numbers": f"Rubber-stamped metric '{stat_val or 'KEY DATA'}' punches onto blueprint grid with magnifying lens zoom.",
            "catch": "Split detective board contrasts confirmed evidence against red-stamped caveat.",
            "interactive": "Open case file with dual verdict stamps and pulsing DM-share prompt.",
        },
        "terminal_teardown": {
            "hook": f"Live glowing terminal boots up tracing {subj} over kinetic SVG circuit lines.",
            "setup": "Interactive command prompt types live diff showing old stack vs new architecture.",
            "deep_dive": "Animated SVG node graph draws live data pipes connecting the 3 core mechanisms.",
            "numbers": f"Telemetry HUD odometer rapidly ramps up to {stat_val or 'the headline benchmark'} with live sparkline.",
            "catch": "Split code-diff pane contrasts production upside in green against real-world limits in amber.",
            "interactive": "Interactive CLI poll prompt flashing cursor with two selectable flags and share CTA.",
        },
        "group_chat_drama": {
            "hook": f"Full-bleed reaction photo cuts into rapid incoming chat bubbles breaking news about {subj}.",
            "setup": "Unread notification banner drops in and expands into crisp verified receipt message.",
            "deep_dive": "Three staggered chat replies pop in with highlighted sticker tags breaking down the details.",
            "numbers": f"Giant oversized reaction stat '{stat_val or 'BIG SHIFT'}' explodes over dimmed chat thread.",
            "catch": "Side-by-side 'Hype vs Reality' voice-note cards tilt in with animated waveform bars.",
            "interactive": "Live group-chat poll card with animated vote progress fills and DM forward arrow.",
        },
        "versus_showdown": {
            "hook": f"Diagonal split-screen arena slams shut with electric SVG lightning introducing {subj}.",
            "setup": "Before-and-after fighter stat cards slide from opposite edges into center lock.",
            "deep_dive": "Three round-by-round breakdown banners punch in with kinetic impact lines.",
            "numbers": f"Animated arena power bars clash while {stat_val or 'the decisive metric'} slams center-stage.",
            "catch": "Knockout comparison splits upside momentum against the critical catch.",
            "interactive": "Choose-your-fighter dual arena buttons pulsing with share-to-squad banner.",
        },
        "cinema_cold_open": {
            "hook": f"Anamorphic full-bleed photo zooms with giant edge-to-edge kinetic title mask for {subj}.",
            "setup": "Translucent liquid-glass caption plate glides over sweeping atmospheric backdrop.",
            "deep_dive": "Chaptered 3D tilted motion plates reveal each mechanism with smooth clip-path wipes.",
            "numbers": f"Monumental hero numeral '{stat_val or 'MILESTONE'}' scales out of glowing depth haze.",
            "catch": "High-contrast split cinema frame weighs the breakthrough against the real caveat.",
            "interactive": "End-credit interactive verdict overlay with clean brand watermark and DM-share tag.",
        },
        "investigative_brief": {
            "hook": f"Crisp documentary newsprint header with full-bleed editorial photo framing {subj}.",
            "setup": "Verified source excerpt pulls forward with an animated yellow marker highlight sweep.",
            "deep_dive": "Clean numbered documentary timeline cards step down an animated vertical SVG track.",
            "numbers": f"Stark editorial data figure '{stat_val or 'KEY IMPACT'}' animates with clean bar scale.",
            "catch": "Balanced two-column documentary ledger contrasts confirmed facts and open caveats.",
            "interactive": "Calm verified summary card with thoughtful community prompt and share cue.",
        },
    }
    selected = fmt_map.get(story_format, fmt_map["cinema_cold_open"])
    return selected.get(kind, selected["deep_dive"])



def _clean_spoken(text: str, max_words: int = 24) -> str:
    cleaned = clean_line(text).replace("==", "")
    cleaned = re.sub(r"[#@*_`~]", "", cleaned)
    cleaned = re.sub(
        r"^(?:for the uninitiated|in other words|meanwhile|however|additionally|importantly|to that end|"
        r"moreover|furthermore|on top of that|also|"
        r"on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|earlier today|according to a report),?\s+",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    words = cleaned.split()
    if len(words) > max_words:
        sents = re.split(r"(?<=[.!?])\s+", cleaned)
        kept_sents: list[str] = []
        wc = 0
        for st in sents:
            sw = len(st.split())
            if kept_sents and wc + sw > max_words:
                break
            if sw <= max_words + 6:
                kept_sents.append(st)
                wc += sw
            else:
                break
        if kept_sents and wc >= max(7, max_words // 2):
            cleaned = " ".join(kept_sents)
        else:
            clauses = re.split(r"(?:,\s+|;\s+|\s+—\s+)", cleaned)
            acc = clauses[0]
            for cl in clauses[1:]:
                if len((acc + ", " + cl).split()) <= max_words:
                    acc = f"{acc}, {cl}"
                else:
                    break
            if 6 <= len(acc.split()) <= max_words + 4:
                cleaned = acc.rstrip(",;:-")
            else:
                trimmed = words[:max_words]
                while len(trimmed) > 5 and (
                    trimmed[-1].rstrip(",;:-").lower() in _DANGLING_WORDS
                    or trimmed[-1].rstrip(",;:-").endswith(("'s", "’s"))
                ):
                    trimmed.pop()
                cleaned = " ".join(trimmed).rstrip(",;:-")
            if cleaned and cleaned[-1] not in ".!?":
                cleaned += "."
    return cleaned


def _conversationalize_fact(fact: str, max_words: int = 20) -> str:
    """Turn a raw news sentence into complete, natural spoken narration (never chopped mid-phrase)."""
    s = clean_line(fact).replace("==", "")
    s = re.sub(r"\([^)]{2,36}\)", "", s)
    s = re.sub(r"\s*,\s*(?:Reuters|Bloomberg|The Verge|IGN)\s+says\.?$", ".", s, flags=re.I)
    s = re.sub(r"\s*,\s*according to reports\.?$", ".", s, flags=re.I)
    s = re.sub(r"\bThe company\b", "They", s, count=1)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return _clean_spoken(s, max_words=max_words)


def _clip_phrase(text: str, max_chars: int) -> str:
    """Shorten on-screen card copy cleanly without dangling prepositions or mid-phrase cuts."""
    cleaned = clean_line(text)
    cleaned = re.sub(
        r"^(?:for the uninitiated|in other words|meanwhile|additionally|to that end|moreover|furthermore|"
        r"on top of that|also|on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)),?\s+",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\s*,\s*(?:Reuters|Bloomberg)\s+says\.?$", ".", cleaned, flags=re.I)
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    if len(cleaned) <= max_chars:
        return cleaned
    for sep in (". ", "; ", " — ", " - ", ", "):
        head = cleaned.split(sep, 1)[0].strip()
        if max(20, int(max_chars * 0.46)) <= len(head) <= max_chars:
            return head if head[-1] in ".!?" else head + "."
    cut = cleaned[: max_chars + 1].rsplit(" ", 1)[0].rstrip(",;:-")
    parts = cut.split()
    while len(parts) > 3 and parts[-1].rstrip(",;:-").lower() in _DANGLING_WORDS:
        parts.pop()
    result = " ".join(parts).rstrip(",;:-")
    return result if result.endswith((".", "!", "?")) else f"{result}…"


def _strip_emoji_for_speech(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s'&-]", "", str(text or "")).strip()
    return re.sub(r"\s+", " ", cleaned)


def _extract_hook_subject(topic: dict) -> str:
    headline = clean_line(topic.get("text", ""))
    m = HIGHLIGHT_ENTITY_RE.search(headline)
    if m:
        return m.group(0).strip()
    lead = headline.split()[0].strip(",:;.'\"“”") if headline.split() else ""
    if lead and len(lead) >= 3 and (lead[0].isupper() or any(c.isdigit() for c in lead)):
        return lead
    return str(topic.get("topic_tag") or topic.get("source") or "tech").strip()


def _pick_audio_mood(topic: dict, delivery_style: str | None = None, seed: int = 0) -> str:
    if topic.get("is_rumor"):
        return "dark_tension"
    if delivery_style:
        moods = get_delivery_style_profile(delivery_style).get("audio_moods") or ()
        if moods:
            return moods[seed % len(moods)]
    cat = story_category_key(topic)
    return {
        "gaming": "arcade_drive",
        "space": "orbital_ambient",
        "mobile": "clean_minimal",
        "ai": "cyber_pulse",
        "rumor": "dark_tension",
    }.get(cat, "clean_minimal")


def _pick_voice_vibe(topic: dict, seed: int, delivery_style: str | None = None) -> str:
    if delivery_style:
        vibes = get_delivery_style_profile(delivery_style).get("voice_vibes") or ()
        if vibes:
            return vibes[(seed // 3) % len(vibes)]
    cat = story_category_key(topic)
    if cat == "gaming":
        return "hype_gaming" if seed % 2 == 0 else "energetic_male"
    return VOICE_VIBES[seed % len(VOICE_VIBES)]


def _extract_numeric_value(stat_text: str) -> float | None:
    """Parse a clean numeric magnitude from strings like '$1B', '$400 million', '8 kHz', '250M'."""
    s = str(stat_text or "").strip().lower()
    m = re.search(r"(\d+(?:[.,]\d+)?)", s)
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    if "trillion" in s:
        val *= 1_000_000_000_000
    elif "billion" in s or re.search(r"\d\s*b\b", s):
        val *= 1_000_000_000
    elif "million" in s or re.search(r"\d\s*m\b", s):
        val *= 1_000_000
    elif "khz" in s:
        val *= 1_000
    elif "mhz" in s:
        val *= 1_000_000
    elif "ghz" in s:
        val *= 1_000_000_000
    return val


def _extract_comparison_bars(facts: list[str], primary_stat: str, raw_tag: str) -> list[dict[str, Any]] | None:
    """Detect two real comparable stats in the article (e.g., $400M vs $1B) to drive an animated bar chart."""
    hits: list[tuple[str, float, str]] = []
    seen_vals: set[str] = set()
    for f in facts:
        for m in STAT_RE.finditer(f):
            tok = " ".join(m.group(0).split())
            if len(tok) > 14 or tok.lower() in seen_vals:
                continue
            mag = _extract_numeric_value(tok)
            if mag is None or mag <= 0:
                continue
            # Grab a crisp nearby entity/label from the sentence.
            ent = HIGHLIGHT_ENTITY_RE.search(f)
            label = ent.group(0).strip() if ent else ("PRIOR" if hits else raw_tag.title()[:14])
            seen_vals.add(tok.lower())
            hits.append((tok, mag, label[:16]))
            if len(hits) >= 2:
                break
        if len(hits) >= 2:
            break
    if len(hits) < 2:
        return None
    # Only compare when both values are on a sensible visual scale (within 100x of each other) and share unit vibe.
    (t1, m1, l1), (t2, m2, l2) = hits[0], hits[1]
    u1_money = any(c in t1 for c in ("$", "€", "£", "₹", "usd"))
    u2_money = any(c in t2 for c in ("$", "€", "£", "₹", "usd"))
    if u1_money != u2_money:
        return None
    ratio = max(m1, m2) / max(1e-9, min(m1, m2))
    if ratio > 50.0:
        return None
    if l1.lower() == l2.lower():
        l1, l2 = "NEW", "PRIOR"
    peak = max(m1, m2)
    return [
        {"label": l2.upper()[:16], "display": t2, "pct": max(18, int(round((m2 / peak) * 100))), "highlight": m2 >= m1},
        {"label": l1.upper()[:16], "display": t1, "pct": max(18, int(round((m1 / peak) * 100))), "highlight": m1 >= m2},
    ]


def _build_local_visual_scenes(
    topic: dict,
    *,
    facts: list[str],
    headline_clean: str,
    banner: str,
    f_setup: str,
    f_d1: str,
    f_d2: str,
    f_d3: str,
    f_catch: str,
    stat_val: str,
    stat_sentence: str,
    raw_tag: str,
    is_rumor: bool,
    b6_interactive: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build 6 deterministic, high-impact animated visual scene specs for HyperFrames."""
    combined = f"{headline_clean} {f_setup}"
    use_ui = bool(_UI_STORY_RE.search(combined))

    # Beat 1: Media Spotlight
    s1 = {
        "type": "media_spotlight",
        "headline": banner,
        "badge": "UNCONFIRMED LEAK" if is_rumor else f"LIVE · {raw_tag[:16]}",
        "callout": _clip_phrase(f_setup, 62),
    }

    # Beat 2: Animated UI Simulation (software/AI/app stories) OR Timeline Shift (hardware/industry stories)
    if use_ui:
        action_off = bool(re.search(r"\b(switch\s+off|turn\s+off|disable|opt\s+out|block|remove)\b", combined, re.I))
        s2 = {
            "type": "ui_simulation",
            "app_title": f"{raw_tag.title()[:18]} Controls",
            "toggle_label": _clip_phrase(headline_clean, 44),
            "toggle_on": not action_off,
            "status_before": "AUTO ENABLED" if action_off else "PREVIOUS",
            "status_after": "USER OFF SWITCH" if action_off else "NEWLY LIVE",
            "summary": _clip_phrase(f_setup, 88),
        }
    else:
        s2 = {
            "type": "timeline_shift",
            "before_label": "BEFORE",
            "before_text": _clip_phrase(f_d2 if f_d2 != f_setup else f"Earlier expectations around {raw_tag.title()}.", 72),
            "now_label": "RIGHT NOW",
            "now_text": _clip_phrase(f_setup, 78),
        }

    # Beat 3: Self-Drawing 3-Node Animated Flowchart
    s3 = {
        "type": "animated_flowchart",
        "title": "HOW IT WORKS",
        "steps": [
            {"num": "01", "label": _clip_phrase(f_d1, 56)},
            {"num": "02", "label": _clip_phrase(f_d2, 56)},
            {"num": "03", "label": _clip_phrase(f_d3, 56)},
        ],
    }

    # Beat 4: Animated Comparison Bar Chart (when 2 real stats exist) OR Kinetic Stat Odometer
    bars = _extract_comparison_bars(facts, stat_val, raw_tag)
    if bars:
        s4 = {
            "type": "animated_bar_chart",
            "title": "SCALE COMPARISON",
            "bars": bars,
            "footnote": _clip_phrase(stat_sentence or f_d2, 78),
        }
    else:
        s4 = {
            "type": "stat_odometer",
            "stat": stat_val or "MAJOR SHIFT",
            "label": raw_tag[:22] if stat_val else "THE BIG TAKEAWAY",
            "sub_fact": _clip_phrase(stat_sentence or f_d2, 86),
        }

    # Beat 5: Animated Versus Duel (Upside vs Catch / Rumor Caution)
    s5 = {
        "type": "versus_duel",
        "left_label": "THE UPSIDE",
        "left_text": _clip_phrase(f_setup, 74),
        "right_label": "RUMOR CAUTION" if is_rumor else "THE CATCH",
        "right_text": _clip_phrase(f_catch, 74),
    }

    # Beat 6: Interactive Closer
    s6 = {
        "type": "interactive_closer",
        "mode": b6_interactive.get("mode", "vote"),
        "prompt_line": b6_interactive.get("prompt_line", "DROP YOUR VOTE"),
        "option_a": b6_interactive.get("option_a", "BIG WIN 🔥"),
        "option_b": b6_interactive.get("option_b", "EASY SKIP 💀"),
        "pause_title": b6_interactive.get("pause_title", "⏸ PAUSE FOR FULL BRIEF"),
        "specs": b6_interactive.get("specs", []),
    }
    return [s1, s2, s3, s4, s5, s6]


_EXTRA_DIVE_HEADERS = (
    ("UNDER THE HOOD", "DEEPER BREAKDOWN", "On top of that, "),
    ("MORE KEY DETAILS", "WHAT ELSE CHANGED", "Here is another huge detail: "),
    ("THE BIGGER PICTURE", "WHY THIS MATTERS", "Zooming out even further, "),
)


def build_local_reel_script(topic: dict) -> dict[str, Any]:
    """Build a dynamic 6-to-9 beat interactive Reel tailored to story depth and delivery style."""
    seed = story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    delivery_style = classify_delivery_style(topic)
    profile = get_delivery_style_profile(delivery_style)
    facts = collect_clean_facts(topic, max_facts=24)
    raw_tag = clean_line(topic.get("topic_tag") or source).upper()[:22]
    kicker = f"RUMOR · {raw_tag}"[:24] if (is_rumor and "RUMOR" not in raw_tag) else raw_tag
    template = _pick_reel_template(topic, seed)
    story_format = _pick_story_format(topic, delivery_style, seed)

    headline_clean = clean_line(topic.get("text", ""))
    banner = auto_highlight_headline(_clip_phrase(headline_clean, 78))

    # Find best numeric stat fact across the full article.
    stat_val, stat_sentence, stat_idx = "", "", -1
    for i, f in enumerate(facts):
        m = STAT_RE.search(f)
        if m and len(" ".join(m.group(0).split())) <= 14:
            stat_val = " ".join(m.group(0).split())
            stat_sentence = f
            stat_idx = i
            break
    if not stat_val:
        m_title = STAT_RE.search(headline_clean)
        if m_title and len(" ".join(m_title.group(0).split())) <= 14:
            stat_val = " ".join(m_title.group(0).split())
            stat_sentence = facts[0] if facts else headline_clean

    non_stat = [f for i, f in enumerate(facts) if i != stat_idx]
    f_setup = non_stat[0] if len(non_stat) > 0 else (facts[0] if facts else headline_clean)
    f_d1 = non_stat[1] if len(non_stat) > 1 else f_setup
    f_d2 = non_stat[2] if len(non_stat) > 2 else f_d1
    f_d3 = non_stat[3] if len(non_stat) > 3 else (stat_sentence or f"Reported via {source}.")
    # Reserve the last distinct fact for the catch/twist if we have >= 5 non-stat facts,
    # and use everything in between for dynamic extra deep_dive beats!
    if len(non_stat) >= 5:
        f_catch = non_stat[-1]
        overflow_facts = non_stat[4:-1]
    else:
        f_catch = (
            f"Remember, this is still an unconfirmed rumor via {source}, so wait for official word."
            if is_rumor
            else f"Real-world availability and rollout details from {source} are what to watch next."
        )
        overflow_facts = []

    # Beat 1: Style-matched Story-Specific Hook (~15-24 words)
    subj = _extract_hook_subject(topic)
    hook_tpls = profile["hook_templates"]
    b1_spoken = _clean_spoken(hook_tpls[seed % len(hook_tpls)].format(subj=subj), max_words=24)

    # Beat 2: Style-matched Context / Setup (~20-28 words)
    setup_leads = profile["setup_leads"]
    setup_lead = setup_leads[(seed // 2) % len(setup_leads)]
    b2_spoken = _clean_spoken(
        f"{setup_lead}{_conversationalize_fact(headline_clean, max_words=24)}",
        max_words=30,
    )
    if b2_spoken[-1] not in ".!?":
        b2_spoken += "."

    # Beat 3: Style-matched Key Details / Breakdown (~22-30 words)
    dive_leads = profile["dive_leads"]
    dive_lead = dive_leads[(seed // 3) % len(dive_leads)]
    dive_body = _conversationalize_fact(f_d1, max_words=24)
    if len(dive_body.split()) < 14 and f_d2 != f_d1:
        dive_body = f"{dive_body} {_conversationalize_fact(f_d2, max_words=16)}"
    b3_spoken = _clean_spoken(f"{dive_lead}{dive_body}", max_words=32)
    if b3_spoken[-1] not in ".!?":
        b3_spoken += "."
    bullets = [
        _clip_phrase(f_d1, 88),
        _clip_phrase(f_d2, 88),
        _clip_phrase(f_d3, 88),
    ]

    # Dynamic extra deep_dive beats (up to 3 extra beats -> 7, 8, or 9 total beats)
    # whenever the article has more distinct facts so nothing important is dropped.
    extra_dive_beats: list[dict[str, Any]] = []
    chunk_idx = 0
    cursor = 0
    while cursor < len(overflow_facts) and len(extra_dive_beats) < 3:
        chunk = overflow_facts[cursor : cursor + 3]
        cursor += len(chunk)
        ex_kicker, ex_title, ex_lead = _EXTRA_DIVE_HEADERS[chunk_idx % len(_EXTRA_DIVE_HEADERS)]
        ex_bullets = [_clip_phrase(item, 88) for item in chunk]
        if len(ex_bullets) < 2 and f_d3:
            ex_bullets.append(_clip_phrase(f_d3, 88))
        ex_spoken_body = _conversationalize_fact(chunk[0], max_words=22)
        if len(chunk) > 1 and len(ex_spoken_body.split()) < 16:
            ex_spoken_body = f"{ex_spoken_body} {_conversationalize_fact(chunk[1], max_words=16)}"
        ex_spoken = _clean_spoken(f"{ex_lead}{ex_spoken_body}", max_words=32)
        if ex_spoken[-1] not in ".!?":
            ex_spoken += "."
        extra_dive_beats.append({
            "kind": "deep_dive",
            "emotion": "explaining" if chunk_idx % 2 == 0 else "pointing",
            "kicker": ex_kicker,
            "title": ex_title,
            "bullets": ex_bullets[:3],
            "spoken": ex_spoken,
            "visual_idea": _default_visual_idea("deep_dive", story_format, ex_title, stat_val),
            "visual_scene": {
                "type": "animated_flowchart",
                "title": ex_title,
                "steps": [{"num": f"0{si}", "label": b} for si, b in enumerate(ex_bullets[:3], start=1)],
            },
            "image_prompt": build_relatable_image_prompt(topic, chunk[0], 6 + chunk_idx),
        })
        chunk_idx += 1

    # Beat 4 (or N-2): Style-matched Numbers / Proof (~20-28 words)
    if stat_val and stat_sentence:
        stat_leads = profile["stat_leads"]
        stat_lead = stat_leads[(seed // 5) % len(stat_leads)].format(stat=stat_val)
        b4_spoken = _clean_spoken(
            f"{stat_lead}{_conversationalize_fact(stat_sentence, max_words=22)}",
            max_words=30,
        )
    else:
        b4_spoken = _clean_spoken(
            f"Here is why this actually matters: {_conversationalize_fact(f_d2, max_words=24)}",
            max_words=28,
        )
    if b4_spoken[-1] not in ".!?":
        b4_spoken += "."

    # Beat 5 (or N-1): Style-matched Reality Check / Twist / Catch (~20-28 words)
    catch_leads = profile["catch_leads"]
    catch_lead = catch_leads[(seed // 7) % len(catch_leads)]
    b5_spoken = _clean_spoken(
        f"{catch_lead}{_conversationalize_fact(f_catch, max_words=22)}",
        max_words=30,
    )
    if b5_spoken[-1] not in ".!?":
        b5_spoken += "."

    # Final Beat: Style-matched Interactive Closer (6 distinct interactive formats!)
    style_modes = profile["interactive_modes"]
    closer_mode = style_modes[(seed // 11) % len(style_modes)]
    if closer_mode == "pause_specs" and len(facts) < 3:
        closer_mode = "vote"

    opt_a, opt_b, vote_prompt = profile["vote_options"]
    mid_prompts = profile["mid_prompts"]
    interactive_hook = mid_prompts[(seed // 13) % len(mid_prompts)]

    if closer_mode == "pause_specs":
        b6_spoken = "Pause right here to read the full verified brief, and tell us what stands out most to you."
        specs = [
            {"k": "SOURCE", "v": f"{source} (Rumor)" if is_rumor else source},
            {"k": "WHAT CHANGED", "v": _clip_phrase(f_setup, 76)},
            {"k": "KEY NUMBER", "v": stat_val or _clip_phrase(f_d1, 68)},
            {"k": "THE CATCH", "v": _clip_phrase(f_catch, 76)},
        ]
        b6_interactive: dict[str, Any] = {
            "mode": "pause_specs",
            "spoken": b6_spoken,
            "pause_title": "⏸ PAUSE FOR FULL BRIEF",
            "specs": specs,
            "image_prompt": build_relatable_image_prompt(topic, f"{headline_clean} full specs brief", 5),
        }
    else:
        sp_a = _strip_emoji_for_speech(opt_a) or "Option A"
        sp_b = _strip_emoji_for_speech(opt_b) or "Option B"
        b6_spoken = profile["closer_spoken"].format(a=sp_a.lower(), b=sp_b.lower(), subj=subj)
        b6_interactive = {
            "mode": closer_mode,
            "spoken": b6_spoken,
            "prompt_line": vote_prompt,
            "option_a": opt_a,
            "option_b": opt_b,
            "image_prompt": build_relatable_image_prompt(topic, f"{headline_clean} community debate", 5),
        }

    visual_scenes = _build_local_visual_scenes(
        topic,
        facts=facts,
        headline_clean=headline_clean,
        banner=banner,
        f_setup=f_setup,
        f_d1=f_d1,
        f_d2=f_d2,
        f_d3=f_d3,
        f_catch=f_catch,
        stat_val=stat_val,
        stat_sentence=stat_sentence,
        raw_tag=raw_tag,
        is_rumor=is_rumor,
        b6_interactive=b6_interactive,
    )

    kickers = profile["kickers"]
    left_lbl, right_lbl = profile["contrast_labels"]
    beats = [
        {
            "kind": "hook",
            "emotion": "excited" if delivery_style != "sensitive_serious" else "explaining",
            "kicker": kicker,
            "banner": banner,
            "spoken": b1_spoken,
            "visual_idea": _default_visual_idea("hook", story_format, subj, stat_val),
            "visual_scene": visual_scenes[0],
            "image_prompt": build_relatable_image_prompt(topic, headline_clean, 0),
        },
        {
            "kind": "setup",
            "emotion": "explaining",
            "kicker": kickers["setup"],
            "chip_label": profile["chip_label"],
            "chip_text": _clip_phrase(f_setup, 120),
            "spoken": b2_spoken,
            "visual_idea": _default_visual_idea("setup", story_format, subj, stat_val),
            "visual_scene": visual_scenes[1],
            "image_prompt": build_relatable_image_prompt(topic, f_setup, 1),
        },
        {
            "kind": "deep_dive",
            "emotion": "pointing",
            "kicker": kickers["deep_dive"],
            "title": profile["dive_title"],
            "bullets": bullets,
            "spoken": b3_spoken,
            "visual_idea": _default_visual_idea("deep_dive", story_format, subj, stat_val),
            "visual_scene": visual_scenes[2],
            "image_prompt": build_relatable_image_prompt(topic, f_d1, 2),
        },
        *extra_dive_beats,
        {
            "kind": "numbers",
            "emotion": "amazed" if delivery_style != "sensitive_serious" else "explaining",
            "kicker": kickers["numbers"] if stat_val else "KEY MILESTONE",
            "stat": stat_val or "MAJOR SHIFT",
            "stat_label": raw_tag[:22] if stat_val else "THE BIG TAKEAWAY",
            "sub_fact": _clip_phrase(stat_sentence or f_d2, 118),
            "spoken": b4_spoken,
            "visual_idea": _default_visual_idea("numbers", story_format, subj, stat_val),
            "visual_scene": visual_scenes[3],
            "image_prompt": build_relatable_image_prompt(topic, stat_sentence or f_d2, 3),
        },
        {
            "kind": "catch",
            "emotion": "skeptical",
            "kicker": kickers["catch"],
            "left_label": left_lbl,
            "left_text": _clip_phrase(f_setup, 102),
            "right_label": "RUMOR CAUTION" if is_rumor else right_lbl,
            "right_text": _clip_phrase(f_catch, 102),
            "spoken": b5_spoken,
            "visual_idea": _default_visual_idea("catch", story_format, subj, stat_val),
            "visual_scene": visual_scenes[4],
            "image_prompt": build_relatable_image_prompt(topic, f_catch, 4),
        },
        {
            "kind": "interactive",
            "emotion": "asking",
            "visual_idea": _default_visual_idea("interactive", story_format, subj, stat_val),
            "visual_scene": visual_scenes[5],
            **b6_interactive,
        },
    ]

    hook_badge = "RUMOR / LEAK WATCH" if is_rumor else str(profile.get("hook_badge") or "WAIT FOR IT")
    share_trigger = str(profile.get("share_trigger") or "SEND TO A FRIEND ✈️")

    return {
        "provider": "local",
        "delivery_style": delivery_style,
        "delivery_label": profile["label"],
        "story_format": story_format,
        "hook_badge": hook_badge,
        "share_trigger": share_trigger,
        "interactive_hook": interactive_hook,
        "template": template,
        "audio_mood": _pick_audio_mood(topic, delivery_style=delivery_style, seed=seed),
        "voice_vibe": _pick_voice_vibe(topic, seed, delivery_style=delivery_style),
        "beats": beats,
        "ig_caption": None,
        "threads_posts": None,
    }


def _build_reel_prompts(topic: dict, fallback: dict[str, Any]) -> tuple[str, str]:
    is_rumor = bool(topic.get("is_rumor"))
    delivery_style = str(fallback.get("delivery_style") or classify_delivery_style(topic))
    story_format = str(fallback.get("story_format") or STORY_FORMATS[0])
    profile = get_delivery_style_profile(delivery_style)
    facts = collect_clean_facts(topic, max_facts=24)
    facts_block = "\n".join(f"- {f}" for f in facts[:18]) or f"- {topic.get('summary') or topic.get('text')}"
    styles_pipe = "|".join(DELIVERY_STYLES)
    formats_pipe = "|".join(STORY_FORMATS)
    modes_pipe = "|".join(INTERACTIVE_MODES)
    recommended_beats = len(fallback.get("beats") or []) or 6

    system_prompt = (
        "You are an elite, viral 2026 short-form video creator & director for @thechronobyte engineered to break 100K+ views.\n"
        "Turn this verified news article into a scroll-stopping, high-retention, forwardable **vertical 9:16 Instagram Reel**.\n\n"
        f"ACTIVE DELIVERY STYLE: {delivery_style} ({profile['label']})\n"
        f"STYLE TONE: {profile['tone']}\n"
        f"VOICE DIRECTION: {profile['ai_voice_rules']}\n\n"
        "2026 VIRAL ALGORITHM & ANTI-BORING-TEMPLATE STORYTELLING RULES:\n"
        "1. BREAK THE SAME-OLD LECTURE FORMAT — PICK A UNIQUE `story_format` & BESPOKE PER-FRAME `visual_idea`:\n"
        f"   - Pick the BEST `story_format` from `{formats_pipe}` so every Reel feels like a fresh creative format "
        "(e.g. a redacted detective dossier, live terminal teardown, iMessage group-chat drama, fighting-game VS showdown, "
        "myth-buster, cinema cold open, timeline shift, or respectful investigative brief for sensitive news).\n"
        "   - NEVER open like an RSS bulletin ('Today Company X announced...'). Open mid-tension with a curiosity gap, "
        "contrarian contrast, POV, or jaw-dropping number that stops the thumb instantly AND teases an open loop.\n"
        "   - On EVERY beat, include a vivid 1-sentence `visual_idea` directing our HyperFrames HTML/SVG/GSAP motion designer "
        "on the exact unique visual metaphor for THAT frame (e.g. sliding black redaction bar, animated terminal command diff, "
        "pop-in chat bubbles, kinetic split-screen battle bar, giant edge-to-edge typography wipe — NOT a boring generic box!).\n"
        "   - Provide a 2-4 word uppercase 'hook_badge' (e.g. 'WAIT FOR THE CATCH', 'NO WAY THIS IS REAL', 'SAVE THESE SPECS', "
        "or 'RUMOR / LEAK WATCH' for rumors / 'HIGH-IMPACT UPDATE' for sensitive news).\n"
        "2. FULL CLARITY WITHOUT BORING FILLER — DYNAMIC BEAT COUNT (6 TO 9 BEATS):\n"
        "   - ALWAYS explain WHAT happened, HOW it works, WHY it matters, real numbers/specs, and the catch clearly — "
        "in crisp, human, high-momentum spoken phrasing (zero corporate press-release jargon!).\n"
        "   - For quick updates, return **6 beats** (hook, setup, deep_dive, numbers, catch, interactive; ~105-130 punchy words for tight 35-45s retention).\n"
        "   - For rich/technical stories (GitHub codebases, Hugging Face models, arXiv papers, multi-feature launches, deep leaks), "
        "DYNAMICALLY INSERT **1 to 3 extra 'deep_dive' beats** right after Beat 3 (total **7, 8, or 9 beats**, ~140-200 words) "
        "so EVERY important detail is clearly explained without dropping facts!\n"
        "3. ENGINEER FOR DM SENDS (THE #1 NON-FOLLOWER SIGNAL) & INTERACTIVITY:\n"
        "   - Provide a punchy mid-reel 'interactive_hook' (3-6 uppercase words shown mid-video, e.g. 'WAIT FOR THE TWIST', "
        "'GUESS THE NUMBER', 'PICK YOUR SIDE NOW', 'SAVE FOR SPECS', 'VERIFIED FACTS ONLY' for sensitive news).\n"
        "   - Provide a forwardable 'share_trigger' (3-6 uppercase words shown on the closer, e.g. 'SEND TO YOUR DEV FRIEND', "
        "'SEND TO YOUR GROUP CHAT', 'SEND TO YOUR SQUAD', or 'SHARE WITH SOMEONE AFFECTED' for sensitive news).\n"
        f"   - For the final beat, choose the best interactive closer 'mode' from: {modes_pipe}, and write a spoken closer that "
        "naturally invites a DM share + quick comment vote!\n"
        "4. STRUCTURED VISUAL SCENES & CONCRETE RECEIPTS: Voiceover tells the human story; on-screen cards & visual_scene "
        "pack crisp concrete receipts (real numbers, model/version IDs, platforms, dates, rollout limits) so viewers pause & replay. "
        "Assign each beat an 'emotion' (excited|explaining|pointing|amazed|skeptical|asking):\n"
        "   - Beat 2 can include visual_scene={type:'ui_simulation', app_title, toggle_label, toggle_on, status_before, status_after, summary} OR {type:'timeline_shift', before_label, before_text, now_label, now_text}\n"
        "   - The 'numbers' beat can include visual_scene={type:'animated_bar_chart', title, bars:[{label, display, pct (20-100), highlight}], footnote} whenever the article compares two real numbers!\n"
        "   - Visual card lines MUST be complete, crystal-clear phrases (NO mid-sentence '...' chops!).\n"
        "5. 100% FACTUAL GROUNDING & SENSITIVITY GUARD: Every number, date, product name, and claim MUST come from the supplied article. "
        "If IS_RUMOR is true, clearly flag 'RUMOR'/'LEAK' in Beat 1's kicker & spoken hook, and remind viewers it is unconfirmed in the 'catch' beat. "
        "If the story is sensitive (lawsuits, privacy, safety, layoffs, security), keep tone respectful with ZERO flippant emojis.\n"
        "6. ZERO DUPLICATE VISUALS: Every beat MUST include a distinct, story-relatable 'image_prompt' showing DIFFERENT scenes/angles "
        "ending with 'photorealistic editorial photo, zero text, no words, no watermark'.\n"
        "7. NO URLs, NO hashtags (#), NO @mentions, NO Markdown (**bold**), NO 'KEY TAKEAWAYS' or 'Tap link in bio for verified release'.\n\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        f'  "delivery_style": "{styles_pipe}",\n'
        f'  "story_format": "{formats_pipe}",\n'
        '  "hook_badge": "2-4 uppercase 0-second flash tag words",\n'
        '  "share_trigger": "3-6 uppercase DM-share CTA words",\n'
        '  "interactive_hook": "3-6 uppercase mid-reel viewer prompt",\n'
        '  "template": "studio_glass|bold_flash|cyber_hud|editorial_mag|swiss_brutalist|cinema_spotlight",\n'
        '  "audio_mood": "cyber_pulse|dark_tension|arcade_drive|clean_minimal|orbital_ambient",\n'
        '  "voice_vibe": "energetic_male|crisp_female|british_tech|hype_gaming",\n'
        '  "beats": [\n'
        '    {"kind": "hook", "kicker": "1-3 uppercase words", "banner": "5-9 high-tension words with ==highlight==", "spoken": "12-18 scroll-stopping curiosity-gap opener words", "visual_idea": "1-sentence bespoke motion graphics idea for frame 1", "image_prompt": "scene 1"},\n'
        '    {"kind": "setup", "kicker": "2-3 uppercase words", "chip_label": "2-3 words", "chip_text": "12-18 clear visual words", "spoken": "16-24 clear words explaining what happened", "visual_idea": "1-sentence bespoke motion graphics idea for frame 2", "image_prompt": "scene 2"},\n'
        '    {"kind": "deep_dive", "kicker": "2-3 uppercase words", "title": "3-4 uppercase words", "bullets": ["clear point 1 (8-14 words)", "clear point 2 (8-14 words)", "clear point 3 (8-14 words)"], "spoken": "18-26 clear words explaining how it works & key details", "visual_idea": "1-sentence bespoke motion graphics idea for frame 3", "image_prompt": "scene 3"},\n'
        '    // OPTIONAL: Add 1 to 3 MORE {"kind": "deep_dive", ...} beats here whenever the story has more important details, features, or architecture to explain!\n'
        '    {"kind": "numbers", "kicker": "2-3 uppercase words", "stat": "short standout number e.g. $1B or 8 kHz", "stat_label": "2-4 uppercase words", "sub_fact": "10-16 clear words", "spoken": "16-24 clear words explaining the numbers/impact", "visual_idea": "1-sentence bespoke motion graphics idea for numbers frame", "image_prompt": "scene N-2"},\n'
        '    {"kind": "catch", "kicker": "2-3 uppercase words", "left_label": "2 words", "left_text": "10-15 clear words", "right_label": "2 words", "right_text": "10-15 clear words", "spoken": "16-24 clear words on real-world impact & catch", "visual_idea": "1-sentence bespoke motion graphics idea for catch frame", "image_prompt": "scene N-1"},\n'
        f'    {{"kind": "interactive", "mode": "{modes_pipe}", "spoken": "10-16 engaging DM-share + debate question words", "prompt_line": "3-5 uppercase words", "option_a": "1-3 words", "option_b": "1-3 words", "pause_title": "for pause_specs", "specs": [{{"k": "2 words", "v": "6-12 clear words"}}], "visual_idea": "1-sentence bespoke motion graphics idea for closer frame", "image_prompt": "scene N"}}\n'
        "  ],\n"
        '  "ig_caption": "2026 Instagram-SEO Reels caption (Line 1 scroll-stopping hook with natural searchable keywords under 88 chars, 2-3 punchy context paragraphs explaining the full story, natural DM-share + question closer, NO URLs/hashtags/@mentions)"\n'
        "}"
    )

    gh_repo = topic.get("github_repo") if isinstance(topic.get("github_repo"), dict) else None
    gh_block = ""
    if gh_repo:
        gh_block = (
            "\nGITHUB_REPO_CODE_INSPECTION:\n"
            f"- Repo: {gh_repo.get('full_name')} ({gh_repo.get('stars_display')} stars, {gh_repo.get('forks')} forks, "
            f"~{gh_repo.get('stars_per_day')} stars/day, license={gh_repo.get('license')})\n"
            f"- Language: {gh_repo.get('language')} | Architecture dirs: {', '.join(gh_repo.get('architecture_dirs') or []) or 'modular'}\n"
            f"- Core entrypoint: {gh_repo.get('entrypoint') or 'root'} | Key symbols: {', '.join(gh_repo.get('code_symbols') or []) or 'N/A'}\n"
            f"- Dependencies: {', '.join(gh_repo.get('dependencies') or []) or 'N/A'}\n"
            "Explain clearly what this repo does at the code level, why it blew up on GitHub, and its standout architecture!\n"
        )

    hf_model = topic.get("hf_model") if isinstance(topic.get("hf_model"), dict) else None
    hf_block = ""
    if hf_model:
        hf_block = (
            "\nHUGGINGFACE_MODEL_ARCHITECTURE_INSPECTION:\n"
            f"- Model: {hf_model.get('model_id')} ({hf_model.get('likes_display')} likes, "
            f"{hf_model.get('downloads_display')} monthly downloads, license={hf_model.get('license')})\n"
            f"- Pipeline: {hf_model.get('pipeline_tag')} | Library: {hf_model.get('library_name') or 'Hub'} | "
            f"Params: {hf_model.get('params_display') or 'N/A'}\n"
            f"- Architecture (config.json): {hf_model.get('architecture') or hf_model.get('model_type') or 'N/A'} | "
            f"Layers: {hf_model.get('layers') or 'N/A'} | Hidden: {hf_model.get('hidden_size') or 'N/A'} | "
            f"Context: {hf_model.get('context_length') or 'N/A'} | MoE experts: {hf_model.get('moe_experts') or 'N/A'}\n"
            "Explain clearly what this model does under the hood (architecture, layers/MoE/context), "
            "why it blew up on Hugging Face, and how developers run it!\n"
        )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"TOPIC_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"FACT_COUNT: {len(facts)} (recommended beats: {recommended_beats}, allowed: 6 to 9 beats)\n"
        f"DETECTED_DELIVERY_STYLE: {delivery_style}\n"
        f"SUGGESTED_STORY_FORMAT: {story_format}\n"
        f"SUGGESTED_INTERACTIVE_HOOK: {fallback.get('interactive_hook', '')}\n"
        f"SUGGESTED_MOOD: {fallback['audio_mood']}\n"
        f"HEADLINE: {topic.get('text', '')}\n"
        f"FULL_VERIFIED_ARTICLE_CONTEXT:\n{facts_block}\n"
        f"{gh_block}"
        f"{hf_block}"
    )
    return system_prompt, user_prompt


def _sanitize_visual_scene(raw_scene: Any, fallback_scene: dict[str, Any]) -> dict[str, Any]:
    """Validate optional AI-directed animated visual scene payload against safe bounds."""
    if not isinstance(raw_scene, dict):
        return dict(fallback_scene)
    stype = str(raw_scene.get("type") or "").strip().lower()
    if stype not in VISUAL_SCENE_TYPES:
        return dict(fallback_scene)

    if stype == "ui_simulation":
        app_title = clean_line(raw_scene.get("app_title") or "Controls")[:24]
        toggle_label = _clip_phrase(raw_scene.get("toggle_label") or "", 46)
        summary = _clip_phrase(raw_scene.get("summary") or "", 115)
        if toggle_label and not URL_RE.search(toggle_label) and not URL_RE.search(summary):
            return {
                "type": "ui_simulation",
                "app_title": app_title,
                "toggle_label": toggle_label,
                "toggle_on": bool(raw_scene.get("toggle_on", True)),
                "status_before": clean_line(raw_scene.get("status_before") or "BEFORE").upper()[:18],
                "status_after": clean_line(raw_scene.get("status_after") or "UPDATED").upper()[:18],
                "summary": summary or fallback_scene.get("summary", ""),
            }
    elif stype == "timeline_shift":
        bt = _clip_phrase(raw_scene.get("before_text") or "", 92)
        nt = _clip_phrase(raw_scene.get("now_text") or "", 96)
        if bt and nt and not URL_RE.search(bt) and not URL_RE.search(nt):
            return {
                "type": "timeline_shift",
                "before_label": clean_line(raw_scene.get("before_label") or "BEFORE").upper()[:16],
                "before_text": bt,
                "now_label": clean_line(raw_scene.get("now_label") or "RIGHT NOW").upper()[:16],
                "now_text": nt,
            }
    elif stype == "animated_bar_chart":
        raw_bars = raw_scene.get("bars") if isinstance(raw_scene.get("bars"), list) else []
        clean_bars: list[dict[str, Any]] = []
        for b in raw_bars[:3]:
            if not isinstance(b, dict):
                continue
            lbl = clean_line(b.get("label") or "").upper()[:16]
            disp = clean_line(b.get("display") or "")[:14]
            try:
                pct = max(15, min(100, int(float(b.get("pct") or 50))))
            except (TypeError, ValueError):
                pct = 50
            if lbl and disp and not URL_RE.search(lbl):
                clean_bars.append({"label": lbl, "display": disp, "pct": pct, "highlight": bool(b.get("highlight"))})
        if len(clean_bars) >= 2:
            return {
                "type": "animated_bar_chart",
                "title": clean_line(raw_scene.get("title") or "BY THE NUMBERS").upper()[:24],
                "bars": clean_bars,
                "footnote": _clip_phrase(raw_scene.get("footnote") or "", 104),
            }
    return dict(fallback_scene)


def _validate_reel_script(raw: dict[str, Any], topic: dict, fallback: dict[str, Any]) -> dict[str, Any]:
    is_rumor = bool(topic.get("is_rumor"))
    fb_style = str(fallback.get("delivery_style") or classify_delivery_style(topic))
    delivery_style = str(raw.get("delivery_style") or "").strip().lower()
    if delivery_style not in DELIVERY_STYLES:
        delivery_style = fb_style
    if is_rumor:
        delivery_style = "rumor_detective"
    elif fb_style == "sensitive_serious" and delivery_style in {"funny_playful", "hype_drop"}:
        delivery_style = "sensitive_serious"
    profile = get_delivery_style_profile(delivery_style)

    fb_format = str(fallback.get("story_format") or STORY_FORMATS[0])
    story_format = str(raw.get("story_format") or "").strip().lower()
    if story_format not in STORY_FORMATS:
        story_format = fb_format
    if delivery_style == "sensitive_serious" and story_format in {"group_chat_drama", "versus_showdown"}:
        story_format = "investigative_brief"

    raw_hook = clean_line(raw.get("interactive_hook") or "").upper()[:36]
    interactive_hook = (
        raw_hook
        if (raw_hook and len(raw_hook) >= 6 and not URL_RE.search(raw_hook))
        else str(fallback.get("interactive_hook") or profile["mid_prompts"][0])
    )
    raw_badge = clean_line(raw.get("hook_badge") or "").upper()[:28]
    hook_badge = (
        "RUMOR / LEAK WATCH"
        if is_rumor
        else (
            raw_badge
            if (raw_badge and len(raw_badge) >= 4 and not URL_RE.search(raw_badge))
            else str(fallback.get("hook_badge") or profile.get("hook_badge") or "WAIT FOR IT")
        )
    )
    raw_share = clean_line(raw.get("share_trigger") or "").upper()[:38]
    share_trigger = (
        raw_share
        if (raw_share and len(raw_share) >= 6 and not URL_RE.search(raw_share))
        else str(fallback.get("share_trigger") or profile.get("share_trigger") or "SEND TO A FRIEND ✈️")
    )

    template = str(raw.get("template") or "").strip().lower()
    if template not in REEL_TEMPLATES:
        template = fallback["template"]
    mood = str(raw.get("audio_mood") or "").strip().lower()
    if mood not in AUDIO_MOODS:
        mood = fallback["audio_mood"]
    vibe = str(raw.get("voice_vibe") or "").strip().lower()
    if vibe not in VOICE_VIBES:
        vibe = fallback["voice_vibe"]

    raw_beats = raw.get("beats") if isinstance(raw.get("beats"), list) else []
    fb_beats = fallback["beats"]
    if len(raw_beats) < len(BEAT_KINDS):
        return {
            **fallback,
            "delivery_style": delivery_style,
            "delivery_label": profile["label"],
            "story_format": story_format,
            "hook_badge": hook_badge,
            "share_trigger": share_trigger,
            "interactive_hook": interactive_hook,
            "template": template,
            "audio_mood": mood,
            "voice_vibe": vibe,
        }

    # Support dynamic 6-to-9 beats: [hook, setup, 1..4 deep_dive, numbers, catch, interactive].
    usable_raw = [b for b in raw_beats[:9] if isinstance(b, dict)]
    if len(usable_raw) < 6:
        return {
            **fallback,
            "delivery_style": delivery_style,
            "delivery_label": profile["label"],
            "story_format": story_format,
            "hook_badge": hook_badge,
            "share_trigger": share_trigger,
            "interactive_hook": interactive_hook,
            "template": template,
            "audio_mood": mood,
            "voice_vibe": vibe,
        }

    # Map fallback beats by kind so dynamic extra deep_dive beats cleanly fall back to the primary deep_dive template.
    fb_by_kind: dict[str, dict[str, Any]] = {}
    for fb_item in fb_beats:
        k = str(fb_item.get("kind") or "")
        if k and k not in fb_by_kind:
            fb_by_kind[k] = fb_item
    fb_dives = [b for b in fb_beats if b.get("kind") == "deep_dive"]

    total_raw = len(usable_raw)
    expected_kinds = (
        ["hook", "setup"]
        + ["deep_dive"] * (total_raw - 5)
        + ["numbers", "catch", "interactive"]
    )

    normalized: list[dict[str, Any]] = []
    dive_counter = 0
    for idx, (item, kind) in enumerate(zip(usable_raw, expected_kinds, strict=True)):
        if kind == "deep_dive":
            fb = fb_dives[min(dive_counter, len(fb_dives) - 1)] if fb_dives else fb_beats[2]
            dive_counter += 1
        else:
            fb = fb_by_kind.get(kind, fb_beats[min(idx, len(fb_beats) - 1)])

        spoken = _clean_spoken(item.get("spoken") or fb["spoken"], max_words=32)
        if not spoken or URL_RE.search(spoken) or contains_banned_cliche(spoken):
            spoken = fb["spoken"]
        if spoken[-1] not in ".!?":
            spoken += "."
        img_prompt = sanitize_image_prompt(item.get("image_prompt"), topic, spoken, variant_idx=idx)
        raw_videa = clean_line(item.get("visual_idea") or "")[:180]
        visual_idea = (
            raw_videa
            if (raw_videa and len(raw_videa) >= 12 and not URL_RE.search(raw_videa))
            else str(fb.get("visual_idea") or _default_visual_idea(kind, story_format, str(topic.get("topic_tag") or "tech")))
        )

        kicker = clean_line(item.get("kicker") or fb.get("kicker") or "TECH").upper()[:24]
        if contains_banned_cliche(kicker):
            kicker = str(fb.get("kicker") or "TECH")
        emotion = str(item.get("emotion") or fb.get("emotion") or _DEFAULT_EMOTION_BY_KIND.get(kind, "explaining")).strip().lower()
        if emotion not in HOST_EMOTIONS:
            emotion = _DEFAULT_EMOTION_BY_KIND.get(kind, "explaining")
        fb_scene = fb.get("visual_scene") if isinstance(fb.get("visual_scene"), dict) else {}

        if kind == "hook":
            if is_rumor and not any(w in kicker for w in ("RUMOR", "LEAK", "UNCONFIRMED")):
                kicker = f"RUMOR · {kicker}"[:24]
            if is_rumor and not any(w in spoken.lower() for w in ("rumor", "rumour", "leak", "unconfirmed", "reportedly")):
                spoken = f"Rumor alert: {spoken}"
            banner = _clip_phrase(item.get("banner") or fb["banner"], 80)
            if "==" not in banner:
                banner = auto_highlight_headline(banner)
            scene = {
                **fb_scene,
                "type": "media_spotlight",
                "headline": banner,
            }
            normalized.append({
                "kind": "hook",
                "emotion": emotion,
                "kicker": kicker,
                "banner": banner,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": scene,
                "image_prompt": img_prompt,
            })
        elif kind == "setup":
            chip_txt = _clip_phrase(item.get("chip_text") or fb["chip_text"], 124)
            scene = _sanitize_visual_scene(item.get("visual_scene"), fb_scene)
            if scene.get("type") == "ui_simulation" and not item.get("visual_scene"):
                scene["summary"] = chip_txt
            elif scene.get("type") == "timeline_shift" and not item.get("visual_scene"):
                scene["now_text"] = chip_txt
            normalized.append({
                "kind": "setup",
                "emotion": emotion,
                "kicker": kicker,
                "chip_label": clean_line(item.get("chip_label") or fb["chip_label"]).upper()[:22],
                "chip_text": chip_txt,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": scene,
                "image_prompt": img_prompt,
            })
        elif kind == "deep_dive":
            raw_bullets = item.get("bullets") if isinstance(item.get("bullets"), list) else []
            clean_bullets = [
                _clip_phrase(b, 92)
                for b in raw_bullets[:3]
                if isinstance(b, str) and clean_line(b) and not URL_RE.search(b)
            ]
            if len(clean_bullets) < 2:
                clean_bullets = list(fb["bullets"])
            dd_title = clean_line(item.get("title") or fb["title"]).upper()[:28]
            scene = {
                "type": "animated_flowchart",
                "title": dd_title,
                "steps": [{"num": f"0{si}", "label": b} for si, b in enumerate(clean_bullets[:3], start=1)],
            }
            normalized.append({
                "kind": "deep_dive",
                "emotion": emotion,
                "kicker": kicker,
                "title": dd_title,
                "bullets": clean_bullets,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": scene,
                "image_prompt": img_prompt,
            })
        elif kind == "numbers":
            stat_s = clean_line(item.get("stat") or fb["stat"])[:16]
            stat_l = clean_line(item.get("stat_label") or fb["stat_label"]).upper()[:26]
            sub_f = _clip_phrase(item.get("sub_fact") or fb["sub_fact"], 120)
            scene = _sanitize_visual_scene(item.get("visual_scene"), fb_scene)
            if scene.get("type") == "stat_odometer":
                scene = {"type": "stat_odometer", "stat": stat_s, "label": stat_l, "sub_fact": sub_f}
            normalized.append({
                "kind": "numbers",
                "emotion": emotion,
                "kicker": kicker,
                "stat": stat_s,
                "stat_label": stat_l,
                "sub_fact": sub_f,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": scene,
                "image_prompt": img_prompt,
            })
        elif kind == "catch":
            if is_rumor and not any(w in spoken.lower() for w in ("rumor", "rumour", "leak", "unconfirmed", "official")):
                spoken = f"Remember, this is still an unconfirmed rumor. {spoken}"
            ll = clean_line(item.get("left_label") or fb["left_label"]).upper()[:20]
            lt = _clip_phrase(item.get("left_text") or fb["left_text"], 104)
            rl = clean_line(item.get("right_label") or fb["right_label"]).upper()[:20]
            rt = _clip_phrase(item.get("right_text") or fb["right_text"], 104)
            scene = {
                "type": "versus_duel",
                "left_label": ll,
                "left_text": lt,
                "right_label": rl,
                "right_text": rt,
            }
            normalized.append({
                "kind": "catch",
                "emotion": emotion,
                "kicker": kicker,
                "left_label": ll,
                "left_text": lt,
                "right_label": rl,
                "right_text": rt,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": scene,
                "image_prompt": img_prompt,
            })
        else:
            mode = str(item.get("mode") or fb.get("mode") or "vote").strip().lower()
            if mode not in INTERACTIVE_MODES:
                mode = str(fb.get("mode") or "vote")
            if mode == "pause_specs" and isinstance(item.get("specs"), list) and len(item["specs"]) >= 2:
                clean_specs = [
                    {
                        "k": clean_line(s.get("k") or "").upper()[:18],
                        "v": _clip_phrase(s.get("v") or "", 78),
                    }
                    for s in item["specs"][:4]
                    if isinstance(s, dict) and s.get("k") and s.get("v")
                ]
                if len(clean_specs) >= 2:
                    p_title = clean_line(item.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF").upper()[:28]
                    normalized.append({
                        "kind": "interactive",
                        "emotion": emotion,
                        "mode": "pause_specs",
                        "pause_title": p_title,
                        "specs": clean_specs,
                        "spoken": spoken,
                        "visual_idea": visual_idea,
                        "visual_scene": {
                            "type": "interactive_closer",
                            "mode": "pause_specs",
                            "pause_title": p_title,
                            "specs": clean_specs,
                        },
                        "image_prompt": img_prompt,
                    })
                    continue
            if mode == "pause_specs":
                mode = "vote"
            pl = clean_line(item.get("prompt_line") or fb.get("prompt_line") or "DROP YOUR VOTE").upper()[:36]
            oa = clean_line(item.get("option_a") or fb.get("option_a") or "BIG WIN")[:22]
            ob = clean_line(item.get("option_b") or fb.get("option_b") or "PASS")[:22]
            normalized.append({
                "kind": "interactive",
                "emotion": emotion,
                "mode": mode,
                "prompt_line": pl,
                "option_a": oa,
                "option_b": ob,
                "spoken": spoken,
                "visual_idea": visual_idea,
                "visual_scene": {
                    "type": "interactive_closer",
                    "mode": mode,
                    "prompt_line": pl,
                    "option_a": oa,
                    "option_b": ob,
                },
                "image_prompt": img_prompt,
            })

    ig_caption: str | None = None
    raw_cap = raw.get("ig_caption")
    if isinstance(raw_cap, str):
        paras = [clean_line(p) for p in re.split(r"\n\s*\n", raw_cap.strip()) if clean_line(p)]
        joined = "\n\n".join(paras)
        if (
            35 <= len(joined) <= 1850
            and not URL_RE.search(joined)
            and "@" not in joined
            and "#" not in joined
            and not contains_banned_cliche(joined)
        ):
            if is_rumor and not any(w in joined.lower() for w in ("rumor", "rumour", "leak", "unconfirmed")):
                joined = f"👀 Rumor watch: {joined}"
            ig_caption = joined

    return {
        "provider": str(raw.get("_provider") or "ai"),
        "delivery_style": delivery_style,
        "delivery_label": profile["label"],
        "story_format": story_format,
        "hook_badge": hook_badge,
        "share_trigger": share_trigger,
        "interactive_hook": interactive_hook,
        "template": template,
        "audio_mood": mood,
        "voice_vibe": vibe,
        "beats": normalized,
        "ig_caption": ig_caption,
    }


def direct_reel(topic: dict, *, allow_ai: bool = True) -> dict[str, Any]:
    """Produce a validated 6-beat 45-second conversational Reel script with dynamic visual template."""
    fallback = build_local_reel_script(topic)
    if not allow_ai:
        return fallback

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        total_w = sum(len(b["spoken"].split()) for b in fallback["beats"])
        LOGGER.info(
            "[Reel Director] No AI key set; using 45s 6-beat local storyteller (template=%s, words=%d, mood=%s).",
            fallback["template"],
            total_w,
            fallback["audio_mood"],
        )
        return fallback

    started = time.monotonic()
    sys_p, usr_p = _build_reel_prompts(topic, fallback)

    if gemini_key:
        try:
            raw_json, provider = call_gemini_json(gemini_key, sys_p, usr_p)
            raw_json["_provider"] = provider
            script = _validate_reel_script(raw_json, topic, fallback)
            total_words = sum(len(b["spoken"].split()) for b in script["beats"])
            LOGGER.info(
                "[Reel Director] %s ready | template=%s | beats=%d | mood=%s | voice=%s | words=%d | end_mode=%s | %.2fs",
                provider,
                script["template"],
                len(script["beats"]),
                script["audio_mood"],
                script["voice_vibe"],
                total_words,
                script["beats"][-1].get("mode"),
                time.monotonic() - started,
            )
            return script
        except Exception as error:
            LOGGER.warning("[Reel Director] Gemini failed (%s); checking fallback.", type(error).__name__)

    if groq_key:
        try:
            raw_json, provider = call_groq_json(groq_key, sys_p, usr_p)
            raw_json["_provider"] = provider
            script = _validate_reel_script(raw_json, topic, fallback)
            total_words = sum(len(b["spoken"].split()) for b in script["beats"])
            LOGGER.info(
                "[Reel Director] %s ready | template=%s | beats=%d | mood=%s | words=%d | %.2fs",
                provider,
                script["template"],
                len(script["beats"]),
                script["audio_mood"],
                total_words,
                time.monotonic() - started,
            )
            return script
        except Exception as error:
            LOGGER.warning("[Reel Director] Groq failed (%s); using local 45s Reel storyteller.", type(error).__name__)

    return fallback


def prepare_reel_direction(topic: dict, *, allow_ai: bool | None = None) -> dict:
    """Generate and attach a validated 6-beat 45s Reel script on topic['reel_script']."""

    strict_mode = parse_bool_env("STRICT_SOURCE_MODE", "true") == "true"
    use_ai = (not strict_mode) if allow_ai is None else allow_ai
    script = direct_reel(topic, allow_ai=use_ai)
    topic["reel_script"] = script
    return script
