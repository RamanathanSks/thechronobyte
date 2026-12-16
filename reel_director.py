"""AI 15-Second Reel Script & Storyboard Director (Gemini 2.5 Flash -> Groq -> Local).

Generates a tight, 5-beat, 34-44 word (~14-15s) vertical 9:16 Reel blueprint with:
- Pattern-interrupt opening hook
- 5 strictly distinct visual prompts (never repeating images across scenes)
- Interactive ending ('vote' A/B comment battle OR 'pause_specs' tap-to-pause card)
- Category-matched music mood & neural narrator vibe
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

import ai_director

LOGGER = logging.getLogger(__name__)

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

_REEL_VOTE_PRESETS = {
    "rumor": ("BUYING IT 🔥", "PURE HYPE 💀", "REAL OR FAKE? COMMENT BELOW"),
    "gaming": ("DAY ONE 🎮", "HARD SKIP 💀", "PLAYING OR PASSING?"),
    "mobile": ("UPGRADE 📱", "KEEP MINE ✌️", "WORTH THE SWITCH?"),
    "ai": ("USEFUL ⚡", "OVERHYPED 🥱", "GAME-CHANGER OR NOISE?"),
    "space": ("WATCHING 🚀", "MEH 👀", "BIGGEST LAUNCH OF THE YEAR?"),
    "default": ("BIG WIN 🔥", "EASY SKIP 💀", "DROP YOUR TAKE BELOW"),
}


def _clean_spoken(text: str, max_words: int = 10) -> str:
    cleaned = ai_director._clean_line(text).replace("==", "")
    cleaned = re.sub(r"[#@*_`~]", "", cleaned)
    cleaned = re.sub(r"^(?:for the uninitiated|in other words|meanwhile|however|additionally|importantly),?\s+", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    words = cleaned.split()
    if len(words) > max_words:
        trimmed = words[:max_words]
        dangling = {"a", "an", "the", "of", "to", "for", "in", "on", "at", "with", "from", "by", "as", "and", "or", "is", "was", "are", "be", "that", "its", "their"}
        while len(trimmed) > 4 and trimmed[-1].rstrip(",;:-").lower() in dangling:
            trimmed.pop()
        cleaned = " ".join(trimmed).rstrip(",;:-")
        if cleaned and cleaned[-1] not in ".!?":
            cleaned += "."
    return cleaned


def _clip_phrase(text: str, max_chars: int) -> str:
    """Shorten card copy cleanly without dangling prepositions or mid-phrase cuts."""
    cleaned = ai_director._clean_line(text)
    cleaned = re.sub(r"^(?:for the uninitiated|in other words|meanwhile|additionally),?\s+", "", cleaned, flags=re.I)
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    if len(cleaned) <= max_chars:
        return cleaned
    # Try first clause / sentence if it fits cleanly.
    for sep in (". ", "; ", " — ", " - "):
        head = cleaned.split(sep, 1)[0].strip()
        if 24 <= len(head) <= max_chars:
            return head if head[-1] in ".!?" else head + "."
    cut = cleaned[: max_chars + 1].rsplit(" ", 1)[0].rstrip(",;:-")
    dangling = {"a", "an", "the", "of", "to", "for", "in", "on", "at", "with", "from", "by", "as", "and", "or", "is", "was", "are", "be", "that", "its", "their", "this"}
    parts = cut.split()
    while len(parts) > 3 and parts[-1].rstrip(",;:-").lower() in dangling:
        parts.pop()
    result = " ".join(parts).rstrip(",;:-")
    return result if result.endswith((".", "!", "?")) else f"{result}…"


def _strip_emoji_for_speech(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9\s'&-]", "", str(text or "")).strip()
    return re.sub(r"\s+", " ", cleaned)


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
    """Build a crisp, zero-API 15-second 5-beat Reel script grounded in verified article facts."""
    seed = ai_director._story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    cat = ai_director._story_category_key(topic)
    facts = ai_director._collect_clean_facts(topic)
    raw_tag = ai_director._clean_line(topic.get("topic_tag") or source).upper()[:22]
    kicker = f"RUMOR · {raw_tag}"[:24] if (is_rumor and "RUMOR" not in raw_tag) else raw_tag

    headline_clean = ai_director._clean_line(topic.get("text", ""))
    banner = ai_director._auto_highlight_headline(_clip_phrase(headline_clean, 72))

    # Extract any concrete numeric stat from the article.
    stat_val, stat_sentence = "", ""
    for f in facts:
        m = ai_director._STAT_RE.search(f)
        if m and len(" ".join(m.group(0).split())) <= 12:
            stat_val = " ".join(m.group(0).split())
            stat_sentence = f
            break

    # Beat 1: Hook (6-8 words spoken)
    hook_prefix = "New leak: " if is_rumor else ""
    b1_spoken = _clean_spoken(f"{hook_prefix}{headline_clean}", max_words=8)
    if b1_spoken and b1_spoken[-1] not in ".!?":
        b1_spoken += "."

    # Beat 2: What changed (7-9 words spoken)
    f0 = facts[0] if facts else f"{source} just revealed a major new update worth watching."
    b2_spoken = _clean_spoken(f0, max_words=9)
    if b2_spoken and b2_spoken[-1] not in ".!?":
        b2_spoken += "."
    chip_text = _clip_phrase(f0, 88)

    # Beat 3: The Proof / Stat (7-8 words spoken)
    f1 = stat_sentence or (facts[1] if len(facts) > 1 else f0)
    b3_spoken = _clean_spoken(f1, max_words=8)
    if b3_spoken and b3_spoken[-1] not in ".!?":
        b3_spoken += "."

    # Beat 4: Reality check / Catch (7-8 words spoken)
    f2 = facts[2] if len(facts) > 2 else (
        f"Remember, this is still an unconfirmed rumor via {source}."
        if is_rumor
        else f"Watch how quickly this rolls out from {source}."
    )
    b4_spoken = _clean_spoken(f2, max_words=8)
    if b4_spoken and b4_spoken[-1] not in ".!?":
        b4_spoken += "."

    # Beat 5: Interactive ending (alternates between A/B vote and Pause-for-Specs)
    use_pause = (seed % 3 == 0) and len(facts) >= 3
    opt_a, opt_b, vote_prompt = _REEL_VOTE_PRESETS.get(cat, _REEL_VOTE_PRESETS["default"])
    if use_pause:
        b5_spoken = "Pause right now to read the full specs."
        specs = [
            {"k": "SOURCE", "v": f"{source} (Rumor)" if is_rumor else source},
            {"k": "HIGHLIGHT", "v": _clip_phrase(f0, 56)},
            {"k": "KEY DETAIL", "v": _clip_phrase(f1, 56)},
        ]
        b5_interactive = {
            "mode": "pause_specs",
            "spoken": b5_spoken,
            "pause_title": "⏸ PAUSE FOR FULL BRIEF",
            "specs": specs,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} specifications", 4),
        }
    else:
        sp_a = _strip_emoji_for_speech(opt_a) or "Option A"
        sp_b = _strip_emoji_for_speech(opt_b) or "Option B"
        b5_spoken = f"{sp_a.capitalize()} or {sp_b.lower()}? Drop your vote below."
        b5_interactive = {
            "mode": "vote",
            "spoken": b5_spoken,
            "prompt_line": vote_prompt,
            "option_a": opt_a,
            "option_b": opt_b,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} community debate", 4),
        }

    # Pick distinct non-repeating text for Beat 4's WIN vs CATCH rows.
    win_fact = facts[1] if (len(facts) > 2 and f1 != f0) else headline_clean
    beats = [
        {
            "kind": "hook",
            "kicker": kicker,
            "banner": banner,
            "spoken": b1_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, headline_clean, 0),
        },
        {
            "kind": "shift",
            "kicker": "THE LEAK" if is_rumor else "WHAT CHANGED",
            "chip_label": "UNCONFIRMED" if is_rumor else "NEW DETAIL",
            "chip_text": chip_text,
            "spoken": b2_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f0, 1),
        },
        {
            "kind": "proof",
            "kicker": "BY THE NUMBERS" if stat_val else "WHY IT MATTERS",
            "stat": stat_val or raw_tag[:12],
            "stat_label": raw_tag[:22] if stat_val else "THE HEADLINE SHIFT",
            "sub_fact": _clip_phrase(f1, 92),
            "spoken": b3_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f1, 2),
        },
        {
            "kind": "catch",
            "kicker": "REALITY CHECK",
            "left_label": "THE WIN",
            "left_text": _clip_phrase(win_fact, 82),
            "right_label": "THE CATCH" if is_rumor else "WATCH FOR",
            "right_text": _clip_phrase(f2, 82),
            "spoken": b4_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f2, 3),
        },
        {
            "kind": "interactive",
            **b5_interactive,
        },
    ]

    return {
        "provider": "local",
        "audio_mood": _pick_audio_mood(topic),
        "voice_vibe": _pick_voice_vibe(topic, seed),
        "beats": beats,
        "ig_caption": None,
        "threads_posts": None,
    }


def _build_reel_prompts(topic: dict, fallback: dict[str, Any]) -> tuple[str, str]:
    is_rumor = bool(topic.get("is_rumor"))
    facts = ai_director._collect_clean_facts(topic)
    facts_block = "\n".join(f"- {f}" for f in facts[:8]) or f"- {topic.get('summary') or topic.get('text')}"

    system_prompt = (
        "You are an elite short-form video director for @thechronobyte (style: MKBHD Shorts, Cleo Abram, The Verge Reels, Pubity).\n"
        "Turn this verified tech/gaming/mobile/space story into a razor-sharp **15-second vertical 9:16 Instagram Reel** script.\n\n"
        "STRICT RULES:\n"
        "1. EXACT 15-SECOND PACING: Total spoken script across ALL 5 beats combined MUST be **34 to 44 words total** "
        "(roughly 7-9 words per beat) so an energetic narrator finishes cleanly in 13.5 to 15.0 seconds.\n"
        "2. CRYSTAL CLARITY: Every beat must make the story instantly obvious even on MUTE via short visual badges/stats.\n"
        "3. FACTUAL GROUNDING: ONLY use real facts, numbers, and claims from the supplied article. Convert first-person PR ('we announced') to natural third-person.\n"
        "4. RUMORS: If IS_RUMOR is true, clearly include 'RUMOR' or 'LEAK' in Beat 1's kicker and spoken hook, and remind viewers it is unconfirmed.\n"
        "5. ZERO DUPLICATE VISUALS: Every one of the 5 beats MUST include a concrete, 100% story-relatable 'image_prompt' showing a DIFFERENT subject/angle "
        "ending with 'photorealistic vertical editorial photo, zero text, no words, no watermark'.\n"
        "6. INTERACTIVE BEAT 5: Choose mode='vote' (punchy A/B comment trigger like 'UPGRADE 🔥' vs 'SKIP 💀') OR mode='pause_specs' (3-row tap-to-pause brief).\n"
        "7. NO URLs, NO hashtags (#), NO @mentions, NO Markdown (**bold**), NO 'KEY TAKEAWAYS' or 'Tap link in bio for verified release'.\n\n"
        "Return ONLY valid JSON matching this schema:\n"
        "{\n"
        '  "audio_mood": "cyber_pulse|dark_tension|arcade_drive|clean_minimal|orbital_ambient",\n'
        '  "voice_vibe": "energetic_male|crisp_female|british_tech|hype_gaming",\n'
        '  "beats": [\n'
        '    {"kind": "hook", "kicker": "1-3 uppercase words", "banner": "4-8 words with ==highlight==", "spoken": "6-9 punchy opening words", "image_prompt": "vertical scene 1, zero text"},\n'
        '    {"kind": "shift", "kicker": "2-3 uppercase words", "chip_label": "2 words", "chip_text": "4-8 visual words", "spoken": "7-10 spoken words", "image_prompt": "vertical macro scene 2, zero text"},\n'
        '    {"kind": "proof", "kicker": "2-3 uppercase words", "stat": "short number or 2-word punch e.g. 2.4x or f/1.4", "stat_label": "2-4 uppercase words", "sub_fact": "5-10 crisp words", "spoken": "7-10 spoken words", "image_prompt": "vertical scene 3, zero text"},\n'
        '    {"kind": "catch", "kicker": "2-3 uppercase words", "left_label": "THE WIN", "left_text": "4-8 words", "right_label": "THE CATCH", "right_text": "4-8 words", "spoken": "7-10 spoken words", "image_prompt": "vertical scene 4, zero text"},\n'
        '    {"kind": "interactive", "mode": "vote|pause_specs", "spoken": "5-8 interactive closing words", "prompt_line": "for vote: 3-5 uppercase words", "option_a": "for vote: 1-2 words + emoji", "option_b": "for vote: 1-2 words + emoji", "pause_title": "for pause_specs", "specs": [{"k": "2 words", "v": "4-8 words"}], "image_prompt": "vertical closer scene 5, zero text"}\n'
        "  ],\n"
        '  "ig_caption": "Short human Reels caption (Line 1 hook under 90 chars, 2 tight paragraphs, natural comment prompt, NO URLs/hashtags/@mentions)"\n'
        "}"
    )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"TOPIC_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"SUGGESTED_MOOD: {fallback['audio_mood']}\n"
        f"HEADLINE: {topic.get('text', '')}\n"
        f"VERIFIED_FACTS:\n{facts_block}\n"
    )
    return system_prompt, user_prompt


def _validate_reel_script(raw: dict[str, Any], topic: dict, fallback: dict[str, Any]) -> dict[str, Any]:
    is_rumor = bool(topic.get("is_rumor"))
    mood = str(raw.get("audio_mood") or "").strip().lower()
    if mood not in AUDIO_MOODS:
        mood = fallback["audio_mood"]
    vibe = str(raw.get("voice_vibe") or "").strip().lower()
    if vibe not in VOICE_VIBES:
        vibe = fallback["voice_vibe"]

    raw_beats = raw.get("beats") if isinstance(raw.get("beats"), list) else []
    fb_beats = fallback["beats"]
    if len(raw_beats) < 5:
        return {**fallback, "audio_mood": mood, "voice_vibe": vibe}

    normalized: list[dict[str, Any]] = []
    expected_kinds = ("hook", "shift", "proof", "catch", "interactive")
    for idx, kind in enumerate(expected_kinds):
        item = raw_beats[idx] if isinstance(raw_beats[idx], dict) else {}
        fb = fb_beats[idx]
        spoken = _clean_spoken(item.get("spoken") or fb["spoken"], max_words=11)
        if not spoken or ai_director._URL_RE.search(spoken) or ai_director._contains_banned_cliche(spoken):
            spoken = fb["spoken"]
        if spoken[-1] not in ".!?":
            spoken += "."
        img_prompt = ai_director._sanitize_image_prompt(item.get("image_prompt"), topic, spoken, variant_idx=idx)

        if kind == "hook":
            kicker = ai_director._clean_line(item.get("kicker") or fb["kicker"]).upper()[:24]
            if is_rumor and not any(w in kicker for w in ("RUMOR", "LEAK", "UNCONFIRMED")):
                kicker = f"RUMOR · {kicker}"[:24]
            if is_rumor and not any(w in spoken.lower() for w in ("rumor", "rumour", "leak", "unconfirmed", "reportedly")):
                spoken = f"Rumor alert: {spoken}"
            banner = ai_director._shorten_clean(ai_director._clean_line(item.get("banner") or fb["banner"]), 66)
            if "==" not in banner:
                banner = ai_director._auto_highlight_headline(banner)
            normalized.append({
                "kind": "hook",
                "kicker": kicker,
                "banner": banner,
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "shift":
            kicker = ai_director._clean_line(item.get("kicker") or fb["kicker"]).upper()[:22]
            if ai_director._contains_banned_cliche(kicker):
                kicker = fb["kicker"]
            normalized.append({
                "kind": "shift",
                "kicker": kicker,
                "chip_label": ai_director._clean_line(item.get("chip_label") or fb["chip_label"]).upper()[:18],
                "chip_text": ai_director._shorten_clean(ai_director._clean_line(item.get("chip_text") or fb["chip_text"]), 62),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "proof":
            kicker = ai_director._clean_line(item.get("kicker") or fb["kicker"]).upper()[:22]
            if ai_director._contains_banned_cliche(kicker):
                kicker = fb["kicker"]
            normalized.append({
                "kind": "proof",
                "kicker": kicker,
                "stat": ai_director._clean_line(item.get("stat") or fb["stat"])[:14],
                "stat_label": ai_director._clean_line(item.get("stat_label") or fb["stat_label"]).upper()[:26],
                "sub_fact": ai_director._shorten_clean(ai_director._clean_line(item.get("sub_fact") or fb["sub_fact"]), 74),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "catch":
            kicker = ai_director._clean_line(item.get("kicker") or fb["kicker"]).upper()[:22]
            if ai_director._contains_banned_cliche(kicker):
                kicker = fb["kicker"]
            normalized.append({
                "kind": "catch",
                "kicker": kicker,
                "left_label": ai_director._clean_line(item.get("left_label") or fb["left_label"]).upper()[:18],
                "left_text": ai_director._shorten_clean(ai_director._clean_line(item.get("left_text") or fb["left_text"]), 64),
                "right_label": ai_director._clean_line(item.get("right_label") or fb["right_label"]).upper()[:18],
                "right_text": ai_director._shorten_clean(ai_director._clean_line(item.get("right_text") or fb["right_text"]), 64),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        else:
            mode = str(item.get("mode") or fb.get("mode") or "vote").strip().lower()
            if mode == "pause_specs" and isinstance(item.get("specs"), list) and len(item["specs"]) >= 2:
                clean_specs = [
                    {
                        "k": ai_director._clean_line(s.get("k") or "").upper()[:18],
                        "v": ai_director._shorten_clean(ai_director._clean_line(s.get("v") or ""), 54),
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
                "prompt_line": ai_director._clean_line(item.get("prompt_line") or fb.get("prompt_line") or "DROP YOUR VOTE").upper()[:30],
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
            35 <= len(joined) <= 1200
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
        "audio_mood": mood,
        "voice_vibe": vibe,
        "beats": normalized,
        "ig_caption": ig_caption,
    }


def direct_reel(topic: dict, *, allow_ai: bool = True) -> dict[str, Any]:
    """Produce a validated 5-beat 15-second Reel script via Gemini -> Groq -> local fallback."""
    fallback = build_local_reel_script(topic)
    if not allow_ai:
        return fallback

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        LOGGER.info("[Reel Director] No AI key set; using local 15s 5-beat Reel script (mood=%s).", fallback["audio_mood"])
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
                "[Reel Director] %s ready | mood=%s | voice=%s | words=%d | end_mode=%s | %.2fs",
                provider,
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
            LOGGER.info("[Reel Director] %s ready | mood=%s | %.2fs", provider, script["audio_mood"], time.monotonic() - started)
            return script
        except Exception as error:
            LOGGER.warning("[Reel Director] Groq failed (%s); using local Reel script.", type(error).__name__)

    return fallback
