"""AI 45-Second Deep-Dive Explainer Reel Director (Gemini 2.5 Flash -> Groq -> Engaging Local Storyteller).

Generates a relaxed, well-paced ~45-second (~96-114 spoken words) 6-beat vertical 9:16 Instagram Reel
with 6 dynamically chosen visual templates so consecutive Reels NEVER look like the same template:
  - studio_glass     (MKBHD / Cleo frosted glass cards)
  - bold_flash       (Pubity / Complex marker-highlight headlines)
  - cyber_hud        (Fireship monospace telemetry & neon brackets)
  - editorial_mag    (The Verge / Wired serif editorial magazine)
  - swiss_brutalist  (Sharp 0px color-block brutalist poster)
  - cinema_spotlight (Minimalist broadcast lower-third floating overlays)

6-beat relaxed story arc (~7-8 seconds per beat):
  Beat 1 (hook):        Conversational story-specific opener (never dry headline reading)
  Beat 2 (setup):       What actually happened, calmly explained in plain English
  Beat 3 (deep_dive):   Backstory + 3 scannable key details (01 / 02 / 03)
  Beat 4 (numbers):     Standout number/scale + what it actually means
  Beat 5 (catch):       Why it matters to you + honest catch (or unconfirmed rumor caution)
  Beat 6 (interactive): High-value A/B comment battle OR 4-row Pause-for-Full-Brief summary
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

import ai_director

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
    cat = ai_director._story_category_key(topic)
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


def _clean_spoken(text: str, max_words: int = 24) -> str:
    cleaned = ai_director._clean_line(text).replace("==", "")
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
    s = ai_director._clean_line(fact).replace("==", "")
    s = re.sub(r"\([^)]{2,36}\)", "", s)
    s = re.sub(r"\s*,\s*(?:Reuters|Bloomberg|The Verge|IGN)\s+says\.?$", ".", s, flags=re.I)
    s = re.sub(r"\s*,\s*according to reports\.?$", ".", s, flags=re.I)
    s = re.sub(r"\bThe company\b", "They", s, count=1)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return _clean_spoken(s, max_words=max_words)


def _clip_phrase(text: str, max_chars: int) -> str:
    """Shorten on-screen card copy cleanly without dangling prepositions or mid-phrase cuts."""
    cleaned = ai_director._clean_line(text)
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
    headline = ai_director._clean_line(topic.get("text", ""))
    m = ai_director._HIGHLIGHT_ENTITY_RE.search(headline)
    if m:
        return m.group(0).strip()
    lead = headline.split()[0].strip(",:;.'\"“”") if headline.split() else ""
    if lead and len(lead) >= 3 and (lead[0].isupper() or any(c.isdigit() for c in lead)):
        return lead
    return str(topic.get("topic_tag") or topic.get("source") or "tech").strip()


def _pick_audio_mood(topic: dict) -> str:
    if topic.get("is_rumor"):
        return "dark_tension"
    cat = ai_director._story_category_key(topic)
    return {
        "gaming": "arcade_drive",
        "space": "orbital_ambient",
        "mobile": "clean_minimal",
        "ai": "cyber_pulse",
        "rumor": "dark_tension",
    }.get(cat, "clean_minimal")


def _pick_voice_vibe(topic: dict, seed: int) -> str:
    cat = ai_director._story_category_key(topic)
    if cat == "gaming":
        return "hype_gaming" if seed % 2 == 0 else "energetic_male"
    return VOICE_VIBES[seed % len(VOICE_VIBES)]


def build_local_reel_script(topic: dict) -> dict[str, Any]:
    """Build a calm, engaging ~45-second (6-beat, ~96-114 word) conversational explainer locally."""
    seed = ai_director._story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    cat = ai_director._story_category_key(topic)
    facts = ai_director._collect_clean_facts(topic, max_facts=14)
    raw_tag = ai_director._clean_line(topic.get("topic_tag") or source).upper()[:22]
    kicker = f"RUMOR · {raw_tag}"[:24] if (is_rumor and "RUMOR" not in raw_tag) else raw_tag
    template = _pick_reel_template(topic, seed)

    headline_clean = ai_director._clean_line(topic.get("text", ""))
    banner = ai_director._auto_highlight_headline(_clip_phrase(headline_clean, 70))

    # Find best numeric stat fact across the full article.
    stat_val, stat_sentence, stat_idx = "", "", -1
    for i, f in enumerate(facts):
        m = ai_director._STAT_RE.search(f)
        if m and len(" ".join(m.group(0).split())) <= 14:
            stat_val = " ".join(m.group(0).split())
            stat_sentence = f
            stat_idx = i
            break
    if not stat_val:
        m_title = ai_director._STAT_RE.search(headline_clean)
        if m_title and len(" ".join(m_title.group(0).split())) <= 14:
            stat_val = " ".join(m_title.group(0).split())
            stat_sentence = facts[0] if facts else headline_clean

    non_stat = [f for i, f in enumerate(facts) if i != stat_idx]
    f_setup = non_stat[0] if len(non_stat) > 0 else (facts[0] if facts else headline_clean)
    f_d1 = non_stat[1] if len(non_stat) > 1 else f_setup
    f_d2 = non_stat[2] if len(non_stat) > 2 else f_d1
    f_d3 = non_stat[3] if len(non_stat) > 3 else (stat_sentence or f"Reported via {source}.")
    f_catch = non_stat[4] if len(non_stat) > 4 else (
        f"Remember, this is still an unconfirmed rumor via {source}, so wait for official word."
        if is_rumor
        else f"Real-world availability and rollout details from {source} are what to watch next."
    )

    # Beat 1: Calm Story-Specific Hook (~16-20 words)
    subj = _extract_hook_subject(topic)
    if is_rumor:
        b1_spoken = _clean_spoken(
            f"Wait a second — a big new {subj} leak just surfaced, so let's calmly unpack the full story together.",
            max_words=22,
        )
    else:
        b1_spoken = _clean_spoken(
            f"Hold on — {subj} just announced a major update, and it is genuinely worth slowing down to look closely.",
            max_words=22,
        )

    # Beat 2: What Actually Happened (~18-23 words)
    setup_lead = "Here is what just leaked: " if is_rumor else "Here is what actually happened. "
    b2_spoken = _clean_spoken(
        f"{setup_lead}{_conversationalize_fact(headline_clean, max_words=18)}",
        max_words=24,
    )
    if b2_spoken[-1] not in ".!?":
        b2_spoken += "."

    # Beat 3: Key Details / How It Works (~20-25 words)
    b3_spoken = _clean_spoken(
        f"Digging into the details: {_conversationalize_fact(f_d1, max_words=20)}",
        max_words=26,
    )
    if b3_spoken[-1] not in ".!?":
        b3_spoken += "."
    bullets = [
        _clip_phrase(f_d1, 64),
        _clip_phrase(f_d2, 64),
        _clip_phrase(f_d3, 64),
    ]

    # Beat 4: By The Numbers (~18-24 words)
    if stat_val and stat_sentence:
        b4_spoken = _clean_spoken(
            f"Look at the standout number behind this — {stat_val}. {_conversationalize_fact(stat_sentence, max_words=18)}",
            max_words=26,
        )
    else:
        b4_spoken = _clean_spoken(
            f"Here is why this actually matters: {_conversationalize_fact(f_d2, max_words=19)}",
            max_words=24,
        )
    if b4_spoken[-1] not in ".!?":
        b4_spoken += "."

    # Beat 5: Reality Check / The Catch (~18-24 words)
    catch_lead = "Still, remember this is an unconfirmed rumor for now. " if is_rumor else "Now here is what to keep in mind going forward. "
    b5_spoken = _clean_spoken(
        f"{catch_lead}{_conversationalize_fact(f_catch, max_words=18)}",
        max_words=26,
    )
    if b5_spoken[-1] not in ".!?":
        b5_spoken += "."

    # Beat 6: Interactive Closer (~12-15 words)
    use_pause = (seed % 3 == 0) and len(facts) >= 3
    opt_a, opt_b, vote_prompt = _REEL_VOTE_PRESETS.get(cat, _REEL_VOTE_PRESETS["default"])
    if use_pause:
        b6_spoken = "Pause right here for the full summary card, and follow for tomorrow's breakdown."
        specs = [
            {"k": "SOURCE", "v": f"{source} (Rumor)" if is_rumor else source},
            {"k": "WHAT CHANGED", "v": _clip_phrase(f_setup, 56)},
            {"k": "KEY NUMBER", "v": stat_val or _clip_phrase(f_d1, 50)},
            {"k": "THE CATCH", "v": _clip_phrase(f_catch, 56)},
        ]
        b6_interactive = {
            "mode": "pause_specs",
            "spoken": b6_spoken,
            "pause_title": "⏸ PAUSE FOR FULL BRIEF",
            "specs": specs,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} full specs brief", 5),
        }
    else:
        sp_a = _strip_emoji_for_speech(opt_a) or "Option A"
        sp_b = _strip_emoji_for_speech(opt_b) or "Option B"
        b6_spoken = f"What is your call — {sp_a.lower()} or {sp_b.lower()}? Drop your vote below."
        b6_interactive = {
            "mode": "vote",
            "spoken": b6_spoken,
            "prompt_line": vote_prompt,
            "option_a": opt_a,
            "option_b": opt_b,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} community debate", 5),
        }

    beats = [
        {
            "kind": "hook",
            "kicker": kicker,
            "banner": banner,
            "spoken": b1_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, headline_clean, 0),
        },
        {
            "kind": "setup",
            "kicker": "THE LEAK" if is_rumor else "WHAT HAPPENED",
            "chip_label": "UNCONFIRMED REPORT" if is_rumor else "THE BREAKDOWN",
            "chip_text": _clip_phrase(f_setup, 90),
            "spoken": b2_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_setup, 1),
        },
        {
            "kind": "deep_dive",
            "kicker": "KEY DETAILS",
            "title": "HOW IT BREAKS DOWN",
            "bullets": bullets,
            "spoken": b3_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_d1, 2),
        },
        {
            "kind": "numbers",
            "kicker": "BY THE NUMBERS" if stat_val else "KEY MILESTONE",
            "stat": stat_val or "MAJOR SHIFT",
            "stat_label": raw_tag[:22] if stat_val else "THE BIG TAKEAWAY",
            "sub_fact": _clip_phrase(stat_sentence or f_d2, 90),
            "spoken": b4_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, stat_sentence or f_d2, 3),
        },
        {
            "kind": "catch",
            "kicker": "REALITY CHECK",
            "left_label": "THE UPSIDE",
            "left_text": _clip_phrase(f_setup, 76),
            "right_label": "THE CATCH" if not is_rumor else "RUMOR CAUTION",
            "right_text": _clip_phrase(f_catch, 76),
            "spoken": b5_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_catch, 4),
        },
        {
            "kind": "interactive",
            **b6_interactive,
        },
    ]

    return {
        "provider": "local",
        "template": template,
        "audio_mood": _pick_audio_mood(topic),
        "voice_vibe": _pick_voice_vibe(topic, seed),
        "beats": beats,
        "ig_caption": None,
        "threads_posts": None,
    }


def _build_reel_prompts(topic: dict, fallback: dict[str, Any]) -> tuple[str, str]:
    is_rumor = bool(topic.get("is_rumor"))
    facts = ai_director._collect_clean_facts(topic, max_facts=14)
    facts_block = "\n".join(f"- {f}" for f in facts) or f"- {topic.get('summary') or topic.get('text')}"

    system_prompt = (
        "You are an elite 45-second tech, gaming & science video storyteller for @thechronobyte "
        "(style: MKBHD Shorts, Cleo Abram, Fireship — relaxed, crystal-clear, insightful, human, never rushed).\n"
        "Turn this verified news article into a richly informative, calm, engaging **45-second vertical 9:16 Instagram Reel** script.\n\n"
        "CRITICAL STORYTELLING RULES:\n"
        "1. DO NOT READ OR COPY-PASTE THE SOURCE ARTICLE VERBATIM! Rewrite the story in YOUR OWN calm, conversational "
        "creator voice as if explaining why it matters to a friend. Use natural engaging bridges ('Hold on —', "
        "'Here is what actually changed...', 'Digging into the details...', 'Here is why this matters to you...', 'Now here is the catch...').\n"
        "2. EXACT 45-SECOND CALM PACING: Total spoken script across ALL 6 beats combined MUST be **95 to 112 words** "
        "(roughly 14-20 words per beat) so a calm, unhurried narrator delivers a clear ~42 to 46 second explainer.\n"
        "3. PICK A FRESH VISUAL TEMPLATE: Choose the best matching visual 'template' from:\n"
        "   - studio_glass (MKBHD frosted glass)\n"
        "   - bold_flash (Pubity/Complex marker highlights)\n"
        "   - cyber_hud (Fireship monospace telemetry & neon brackets)\n"
        "   - editorial_mag (The Verge serif magazine)\n"
        "   - swiss_brutalist (bold solid color-block poster, 0px corners)\n"
        "   - cinema_spotlight (minimalist floating broadcast overlays)\n"
        "4. COMPLETE ON-SCREEN CONTEXT: Visual card lines MUST be complete, scannable phrases (NO mid-sentence '...' chops!).\n"
        "5. 100% FACTUAL GROUNDING: Every number, date, product name, and claim MUST come from the supplied article. "
        "If IS_RUMOR is true, clearly flag 'RUMOR'/'LEAK' in Beat 1's kicker & spoken hook, and remind viewers it is unconfirmed in Beat 5.\n"
        "6. ZERO DUPLICATE VISUALS: All 6 beats MUST include distinct, story-relatable 'image_prompt' values showing DIFFERENT scenes/angles "
        "ending with 'photorealistic editorial photo, zero text, no words, no watermark'.\n"
        "7. INTERACTIVE BEAT 6: Choose mode='vote' (A/B comment battle) OR mode='pause_specs' (4-row pause summary card).\n"
        "8. NO URLs, NO hashtags (#), NO @mentions, NO Markdown (**bold**), NO 'KEY TAKEAWAYS' or 'Tap link in bio for verified release'.\n\n"
        "Return ONLY valid JSON matching this exact 6-beat schema:\n"
        "{\n"
        '  "template": "studio_glass|bold_flash|cyber_hud|editorial_mag|swiss_brutalist|cinema_spotlight",\n'
        '  "audio_mood": "cyber_pulse|dark_tension|arcade_drive|clean_minimal|orbital_ambient",\n'
        '  "voice_vibe": "energetic_male|crisp_female|british_tech|hype_gaming",\n'
        '  "beats": [\n'
        '    {"kind": "hook", "kicker": "1-3 uppercase words", "banner": "5-9 words with ==highlight==", "spoken": "13-17 calm conversational opener words", "image_prompt": "scene 1"},\n'
        '    {"kind": "setup", "kicker": "WHAT HAPPENED", "chip_label": "2-3 words", "chip_text": "10-14 complete visual words", "spoken": "16-20 conversational words explaining what happened", "image_prompt": "scene 2"},\n'
        '    {"kind": "deep_dive", "kicker": "KEY DETAILS", "title": "3-4 uppercase words", "bullets": ["complete point 1 (6-10 words)", "complete point 2 (6-10 words)", "complete point 3 (6-10 words)"], "spoken": "18-22 conversational words explaining context & details", "image_prompt": "scene 3"},\n'
        '    {"kind": "numbers", "kicker": "BY THE NUMBERS", "stat": "short standout number e.g. $1B or 8 kHz", "stat_label": "2-4 uppercase words", "sub_fact": "8-13 complete words", "spoken": "16-20 conversational words explaining the numbers/impact", "image_prompt": "scene 4"},\n'
        '    {"kind": "catch", "kicker": "REALITY CHECK", "left_label": "THE UPSIDE", "left_text": "8-12 complete words", "right_label": "THE CATCH", "right_text": "8-12 complete words", "spoken": "16-20 conversational words on real-world impact & catch", "image_prompt": "scene 5"},\n'
        '    {"kind": "interactive", "mode": "vote|pause_specs", "spoken": "11-15 engaging closing question words", "prompt_line": "for vote: 3-5 uppercase words", "option_a": "for vote: 1-2 words + emoji", "option_b": "for vote: 1-2 words + emoji", "pause_title": "for pause_specs", "specs": [{"k": "2 words", "v": "5-9 complete words"}], "image_prompt": "scene 6"}\n'
        "  ],\n"
        '  "ig_caption": "Human Reels caption (Line 1 hook under 90 chars, 2 tight context paragraphs, engaging question, NO URLs/hashtags/@mentions)"\n'
        "}"
    )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"TOPIC_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"SUGGESTED_TEMPLATE: {fallback['template']} (use this or another fitting template for variety)\n"
        f"SUGGESTED_MOOD: {fallback['audio_mood']}\n"
        f"HEADLINE: {topic.get('text', '')}\n"
        f"FULL_VERIFIED_ARTICLE_CONTEXT:\n{facts_block}\n"
    )
    return system_prompt, user_prompt


def _validate_reel_script(raw: dict[str, Any], topic: dict, fallback: dict[str, Any]) -> dict[str, Any]:
    is_rumor = bool(topic.get("is_rumor"))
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
        return {**fallback, "template": template, "audio_mood": mood, "voice_vibe": vibe}

    normalized: list[dict[str, Any]] = []
    for idx, kind in enumerate(BEAT_KINDS):
        item = raw_beats[idx] if isinstance(raw_beats[idx], dict) else {}
        fb = fb_beats[idx]
        spoken = _clean_spoken(item.get("spoken") or fb["spoken"], max_words=24)
        if not spoken or ai_director._URL_RE.search(spoken) or ai_director._contains_banned_cliche(spoken):
            spoken = fb["spoken"]
        if spoken[-1] not in ".!?":
            spoken += "."
        img_prompt = ai_director._sanitize_image_prompt(item.get("image_prompt"), topic, spoken, variant_idx=idx)

        kicker = ai_director._clean_line(item.get("kicker") or fb.get("kicker") or "TECH").upper()[:24]
        if ai_director._contains_banned_cliche(kicker):
            kicker = str(fb.get("kicker") or "TECH")

        if kind == "hook":
            if is_rumor and not any(w in kicker for w in ("RUMOR", "LEAK", "UNCONFIRMED")):
                kicker = f"RUMOR · {kicker}"[:24]
            if is_rumor and not any(w in spoken.lower() for w in ("rumor", "rumour", "leak", "unconfirmed", "reportedly")):
                spoken = f"Rumor alert: {spoken}"
            banner = _clip_phrase(item.get("banner") or fb["banner"], 72)
            if "==" not in banner:
                banner = ai_director._auto_highlight_headline(banner)
            normalized.append({
                "kind": "hook",
                "kicker": kicker,
                "banner": banner,
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "setup":
            normalized.append({
                "kind": "setup",
                "kicker": kicker,
                "chip_label": ai_director._clean_line(item.get("chip_label") or fb["chip_label"]).upper()[:22],
                "chip_text": _clip_phrase(item.get("chip_text") or fb["chip_text"], 96),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "deep_dive":
            raw_bullets = item.get("bullets") if isinstance(item.get("bullets"), list) else []
            clean_bullets = [
                _clip_phrase(b, 68)
                for b in raw_bullets[:3]
                if isinstance(b, str) and ai_director._clean_line(b) and not ai_director._URL_RE.search(b)
            ]
            if len(clean_bullets) < 2:
                clean_bullets = list(fb["bullets"])
            normalized.append({
                "kind": "deep_dive",
                "kicker": kicker,
                "title": ai_director._clean_line(item.get("title") or fb["title"]).upper()[:28],
                "bullets": clean_bullets,
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "numbers":
            normalized.append({
                "kind": "numbers",
                "kicker": kicker,
                "stat": ai_director._clean_line(item.get("stat") or fb["stat"])[:16],
                "stat_label": ai_director._clean_line(item.get("stat_label") or fb["stat_label"]).upper()[:26],
                "sub_fact": _clip_phrase(item.get("sub_fact") or fb["sub_fact"], 94),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "catch":
            if is_rumor and not any(w in spoken.lower() for w in ("rumor", "rumour", "leak", "unconfirmed", "official")):
                spoken = f"Remember, this is still an unconfirmed rumor. {spoken}"
            normalized.append({
                "kind": "catch",
                "kicker": kicker,
                "left_label": ai_director._clean_line(item.get("left_label") or fb["left_label"]).upper()[:20],
                "left_text": _clip_phrase(item.get("left_text") or fb["left_text"], 80),
                "right_label": ai_director._clean_line(item.get("right_label") or fb["right_label"]).upper()[:20],
                "right_text": _clip_phrase(item.get("right_text") or fb["right_text"], 80),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        else:
            mode = str(item.get("mode") or fb.get("mode") or "vote").strip().lower()
            if mode == "pause_specs" and isinstance(item.get("specs"), list) and len(item["specs"]) >= 2:
                clean_specs = [
                    {
                        "k": ai_director._clean_line(s.get("k") or "").upper()[:18],
                        "v": _clip_phrase(s.get("v") or "", 60),
                    }
                    for s in item["specs"][:4]
                    if isinstance(s, dict) and s.get("k") and s.get("v")
                ]
                if len(clean_specs) >= 2:
                    normalized.append({
                        "kind": "interactive",
                        "mode": "pause_specs",
                        "pause_title": ai_director._clean_line(item.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF").upper()[:28],
                        "specs": clean_specs,
                        "spoken": spoken,
                        "image_prompt": img_prompt,
                    })
                    continue
            normalized.append({
                "kind": "interactive",
                "mode": "vote",
                "prompt_line": ai_director._clean_line(item.get("prompt_line") or fb.get("prompt_line") or "DROP YOUR VOTE").upper()[:32],
                "option_a": ai_director._clean_line(item.get("option_a") or fb.get("option_a") or "COP 🔥")[:20],
                "option_b": ai_director._clean_line(item.get("option_b") or fb.get("option_b") or "SKIP 💀")[:20],
                "spoken": spoken,
                "image_prompt": img_prompt,
            })

    ig_caption: str | None = None
    raw_cap = raw.get("ig_caption")
    if isinstance(raw_cap, str):
        paras = [ai_director._clean_line(p) for p in re.split(r"\n\s*\n", raw_cap.strip()) if ai_director._clean_line(p)]
        joined = "\n\n".join(paras)
        if (
            35 <= len(joined) <= 1400
            and not ai_director._URL_RE.search(joined)
            and "@" not in joined
            and "#" not in joined
            and not ai_director._contains_banned_cliche(joined)
        ):
            if is_rumor and not any(w in joined.lower() for w in ("rumor", "rumour", "leak", "unconfirmed")):
                joined = f"👀 Rumor watch: {joined}"
            ig_caption = joined

    return {
        "provider": str(raw.get("_provider") or "ai"),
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
            raw_json, provider = ai_director._call_gemini_json(gemini_key, sys_p, usr_p)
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
            raw_json, provider = ai_director._call_groq_json(groq_key, sys_p, usr_p)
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
