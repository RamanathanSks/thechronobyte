"""AI 1-Minute Deep-Dive Explainer Reel Director (Gemini 2.5 Flash -> Groq -> Engaging Local Storyteller).

Turns verified tech, gaming, mobile, AI, space, and rumor news into a rich, conversational
~55-62 second (145-175 spoken words) 8-beat vertical 9:16 Instagram Reel:
  Beat 1 (hook):        Conversational pattern-interrupt opener (never dry headline reading)
  Beat 2 (setup):       What actually happened, in plain English
  Beat 3 (context):     The backstory / why this is happening right now (BEFORE -> NOW)
  Beat 4 (deep_dive):   How it works / 3 concrete technical or practical details
  Beat 5 (numbers):     Standout number/scale + what it actually means
  Beat 6 (impact):      Why it actually matters to everyday users/gamers/builders
  Beat 7 (catch):       Honest reality check, caveats, or explicit unconfirmed-rumor caution
  Beat 8 (interactive): High-value A/B comment battle OR 4-row Pause-for-Full-Brief cheat sheet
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

BEAT_KINDS = (
    "hook",
    "setup",
    "context",
    "deep_dive",
    "numbers",
    "impact",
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

_HOOK_OPENERS = {
    "rumor": (
        "Hold on — a wild new rumor just dropped, and you need to hear the full story behind it.",
        "Wait a second — a big leak is making waves right now, so let's break down what's actually going on.",
        "Stop scrolling for a minute — there's a fresh rumor circulating, and the details are worth unpacking.",
    ),
    "gaming": (
        "Gamers, stop and pay attention — big news just dropped that could shake up what you're playing next.",
        "Wait till you hear what just happened in gaming — let's unpack the full story in sixty seconds.",
        "Something major just went down in the gaming world, and the real story goes way deeper than the headline.",
    ),
    "mobile": (
        "Before you upgrade your phone, you need to know what just changed in the mobile world.",
        "Hold up — a big shift just hit smartphones, and here is the full sixty-second breakdown.",
        "Phone news moves fast, but this latest update actually deserves a full closer look.",
    ),
    "ai": (
        "Hold on — something genuinely big just shifted in AI, and it goes way beyond the usual hype.",
        "Stop scrolling for sixty seconds — an important AI move just happened, and here is what it really means.",
        "Everyone is talking about AI right now, but this latest development actually changes the rules.",
    ),
    "space": (
        "Look up for a second — a major space milestone just dropped, and the engineering behind it is wild.",
        "Space tech just took another massive leap forward — here is the full story in sixty seconds.",
    ),
    "default": (
        "Hold on — a big tech story just broke, and there is way more to it than the headline tells you.",
        "Give me sixty seconds — this tech shift is actually worth understanding from start to finish.",
        "Here is the tech story everyone is going to be debating today, broken down without the fluff.",
    ),
}

_IMPACT_BRIDGES = {
    "rumor": (
        "If this report pans out, it could reshape what we see announced in the coming months and force rivals to respond fast.",
        "Even as an early leak, this signals where the industry is heading next and what enthusiasts should watch closely.",
    ),
    "gaming": (
        "For players, moves like this directly affect release schedules, platform competition, and how studios treat their biggest franchises.",
        "For everyday gamers, this kind of shift shapes which games show up on day one and how publishers build hype going forward.",
    ),
    "mobile": (
        "For anyone holding onto their current phone, this is the exact kind of shift that determines whether your next upgrade is actually worth the money.",
        "In everyday phone use, changes like this ripple across battery life, pricing, and how long your next device stays relevant.",
    ),
    "ai": (
        "For everyday users, this sets a real precedent for how much control you get over AI tools built into the apps you rely on daily.",
        "Whether you love AI features or want a break from them, decisions like this shape how tech companies roll them out to millions of people.",
    ),
    "space": (
        "Beyond the headlines, milestones like this accelerate satellite connectivity, deep-space exploration, and the next wave of commercial missions.",
        "Each breakthrough here lowers launch barriers and pushes real science closer to everyday impact back on Earth.",
    ),
    "default": (
        "In the bigger picture, this affects how the platforms and tools you use every day evolve over the next couple of years.",
        "Zooming out, this is a clear sign of how the biggest tech players are adjusting to real-world user pressure right now.",
    ),
}

_DANGLING_WORDS = frozenset({
    "a", "an", "the", "of", "to", "for", "in", "on", "at", "with", "from", "by", "as",
    "and", "or", "but", "is", "was", "are", "were", "be", "that", "its", "their", "this", "which",
})


def _clean_spoken(text: str, max_words: int = 34) -> str:
    cleaned = ai_director._clean_line(text).replace("==", "")
    cleaned = re.sub(r"[#@*_`~]", "", cleaned)
    cleaned = re.sub(
        r"^(?:for the uninitiated|in other words|meanwhile|however|additionally|importantly|to that end|moreover|furthermore|on top of that|also|"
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
        # Prefer ending at a complete sentence boundary before falling back to a clean clause break.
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
        if kept_sents and wc >= max(8, max_words // 2):
            cleaned = " ".join(kept_sents)
        else:
            # Break cleanly on a comma/dash clause boundary rather than mid-phrase!
            clauses = re.split(r"(?:,\s+|;\s+|\s+—\s+)", cleaned)
            acc = clauses[0]
            for cl in clauses[1:]:
                if len((acc + ", " + cl).split()) <= max_words:
                    acc = f"{acc}, {cl}"
                else:
                    break
            if 7 <= len(acc.split()) <= max_words + 4:
                cleaned = acc.rstrip(",;:-")
            else:
                trimmed = words[:max_words]
                while len(trimmed) > 6 and (
                    trimmed[-1].rstrip(",;:-").lower() in _DANGLING_WORDS
                    or trimmed[-1].rstrip(",;:-").endswith(("'s", "’s"))
                ):
                    trimmed.pop()
                cleaned = " ".join(trimmed).rstrip(",;:-")
            if cleaned and cleaned[-1] not in ".!?":
                cleaned += "."
    return cleaned


def _conversationalize_fact(fact: str, max_words: int = 26) -> str:
    """Turn a raw news sentence into complete, natural spoken narration (never chopped mid-phrase)."""
    s = ai_director._clean_line(fact).replace("==", "")
    s = re.sub(r"\([^)]{2,36}\)", "", s)  # drop parenthetical acronyms like "(MCU)" or "(COPPA)" in speech
    s = re.sub(r"\s*,\s*(?:Reuters|Bloomberg|The Verge|IGN)\s+says\.?$", ".", s, flags=re.I)
    s = re.sub(r"\s*,\s*according to reports\.?$", ".", s, flags=re.I)
    s = re.sub(r"\bThe company\b", "They", s, count=1)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return _clean_spoken(s, max_words=max_words)


def _extract_hook_subject(topic: dict) -> str:
    """Pull a crisp recognizable brand/product subject for a story-specific Beat 1 spoken opener."""
    headline = ai_director._clean_line(topic.get("text", ""))
    m = ai_director._HIGHLIGHT_ENTITY_RE.search(headline)
    if m:
        return m.group(0).strip()
    lead = headline.split()[0].strip(",:;.'\"“”") if headline.split() else ""
    if lead and len(lead) >= 3 and (lead[0].isupper() or any(c.isdigit() for c in lead)):
        return lead
    return str(topic.get("topic_tag") or topic.get("source") or "tech").strip()


def _clip_phrase(text: str, max_chars: int) -> str:
    """Shorten on-screen card copy cleanly without dangling prepositions or mid-phrase cuts."""
    cleaned = ai_director._clean_line(text)
    cleaned = re.sub(
        r"^(?:for the uninitiated|in other words|meanwhile|additionally|to that end|moreover|furthermore|on top of that|also|"
        r"on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)),?\s+",
        "",
        cleaned,
        flags=re.I,
    )
    cleaned = re.sub(r"\s*,\s*Reuters says\.?$", ".", cleaned, flags=re.I)
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    if len(cleaned) <= max_chars:
        return cleaned
    for sep in (". ", "; ", " — ", " - ", ", "):
        head = cleaned.split(sep, 1)[0].strip()
        if max(22, int(max_chars * 0.48)) <= len(head) <= max_chars:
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
    """Build an engaging, conversational 1-minute (8-beat, ~145-170 word) explainer locally."""
    seed = ai_director._story_seed(topic)
    source = str(topic.get("source") or "Tech").strip()
    is_rumor = bool(topic.get("is_rumor"))
    cat = ai_director._story_category_key(topic)
    facts = ai_director._collect_clean_facts(topic, max_facts=14)
    raw_tag = ai_director._clean_line(topic.get("topic_tag") or source).upper()[:22]
    kicker = f"RUMOR · {raw_tag}"[:24] if (is_rumor and "RUMOR" not in raw_tag) else raw_tag

    headline_clean = ai_director._clean_line(topic.get("text", ""))
    banner = ai_director._auto_highlight_headline(_clip_phrase(headline_clean, 72))

    # Helper to pick distinct facts cleanly across 8 beats without repeating the same sentence.
    def _pick_fact(idx: int, fallback_text: str) -> str:
        if idx < len(facts):
            return facts[idx]
        return fallback_text

    # Find best numeric stat fact anywhere in the full article.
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

    # Distribute distinct article facts across beats.
    non_stat_facts = [f for i, f in enumerate(facts) if i != stat_idx]
    f_setup = non_stat_facts[0] if len(non_stat_facts) > 0 else (facts[0] if facts else headline_clean)
    f_ctx = non_stat_facts[1] if len(non_stat_facts) > 1 else f"This story builds on months of shifting expectations around {raw_tag.title()}."
    f_d1 = non_stat_facts[2] if len(non_stat_facts) > 2 else f_setup
    f_d2 = non_stat_facts[3] if len(non_stat_facts) > 3 else f_ctx
    f_d3 = non_stat_facts[4] if len(non_stat_facts) > 4 else (stat_sentence or f"Details were reported directly via {source}.")
    f_imp = non_stat_facts[5] if len(non_stat_facts) > 5 else _IMPACT_BRIDGES.get(cat, _IMPACT_BRIDGES["default"])[seed % 2]
    f_catch = non_stat_facts[6] if len(non_stat_facts) > 6 else (
        f"Keep in mind this is still an unconfirmed rumor via {source}, so nothing is official until the company confirms it."
        if is_rumor
        else f"Of course, real-world rollout details and timing from {source} are what will really tell the full story."
    )

    # Beat 1: Story-Specific Conversational Hook (~17-22 words)
    subj = _extract_hook_subject(topic)
    if is_rumor:
        b1_spoken = _clean_spoken(
            f"Hold on — a wild new {subj} leak just surfaced, and there is way more going on behind the scenes. Here is the full sixty-second breakdown.",
            max_words=28,
        )
    else:
        b1_spoken = _clean_spoken(
            f"Hold on — {subj} just made a major move that everyone is about to talk about. Give me sixty seconds for the complete story.",
            max_words=28,
        )

    # Beat 2: What Actually Happened (~20-26 words)
    setup_lead = "Here is what just leaked: " if is_rumor else "Here is what actually went down. "
    b2_spoken = _clean_spoken(
        f"{setup_lead}{_conversationalize_fact(headline_clean, max_words=22)}",
        max_words=30,
    )
    if b2_spoken[-1] not in ".!?":
        b2_spoken += "."

    # Beat 3: The Backstory / Context (~20-28 words)
    ctx_spoken = _clean_spoken(
        f"To understand why this is such a big deal, look at the backstory. {_conversationalize_fact(f_ctx, max_words=24)}",
        max_words=34,
    )
    if ctx_spoken[-1] not in ".!?":
        ctx_spoken += "."

    # Beat 4: Deep Dive / How It Works (~24-32 words)
    d1_clean = _conversationalize_fact(f_d1, max_words=22)
    d2_clean = _conversationalize_fact(f_d2, max_words=18)
    dd_body = f"Now let's dig into the actual details. {d1_clean}"
    if d2_clean and d2_clean.lower()[:32] != d1_clean.lower()[:32] and len((dd_body + " " + d2_clean).split()) <= 36:
        dd_body = f"{dd_body} On top of that, {d2_clean[0].lower() + d2_clean[1:]}"
    dd_spoken = _clean_spoken(dd_body, max_words=38)
    if dd_spoken[-1] not in ".!?":
        dd_spoken += "."
    bullets = [
        _clip_phrase(f_d1, 66),
        _clip_phrase(f_d2, 66),
        _clip_phrase(f_d3, 66),
    ]

    # Beat 5: By The Numbers (~20-28 words)
    if stat_val and stat_sentence:
        num_spoken = _clean_spoken(
            f"And look at the headline spec that makes this stand out — {stat_val}. {_conversationalize_fact(stat_sentence, max_words=22)}",
            max_words=34,
        )
    else:
        num_spoken = _clean_spoken(
            f"Here is another key detail worth knowing. {_conversationalize_fact(f_d3, max_words=24)}",
            max_words=32,
        )
    if num_spoken[-1] not in ".!?":
        num_spoken += "."

    # Beat 6: Why It Matters To You (~20-28 words)
    imp_spoken = _clean_spoken(
        f"So what does this actually mean for you? {_conversationalize_fact(f_imp, max_words=24)}",
        max_words=32,
    )
    if imp_spoken[-1] not in ".!?":
        imp_spoken += "."

    # Beat 7: Reality Check / The Catch (~20-28 words)
    catch_lead = "Now here is the catch — treat this as an unconfirmed rumor for now. " if is_rumor else "Now before you jump to conclusions, here is the catch. "
    catch_spoken = _clean_spoken(
        f"{catch_lead}{_conversationalize_fact(f_catch, max_words=24)}",
        max_words=34,
    )
    if catch_spoken[-1] not in ".!?":
        catch_spoken += "."

    # Beat 8: Interactive Closer (~12-16 words)
    use_pause = (seed % 3 == 0) and len(facts) >= 3
    opt_a, opt_b, vote_prompt = _REEL_VOTE_PRESETS.get(cat, _REEL_VOTE_PRESETS["default"])
    if use_pause:
        b8_spoken = "Pause right here to grab the full summary card, and follow for tomorrow's breakdown."
        specs = [
            {"k": "SOURCE", "v": f"{source} (Rumor)" if is_rumor else source},
            {"k": "WHAT CHANGED", "v": _clip_phrase(f_setup, 58)},
            {"k": "KEY NUMBER", "v": stat_val or _clip_phrase(f_d1, 52)},
            {"k": "THE CATCH", "v": _clip_phrase(f_catch, 58)},
        ]
        b8_interactive = {
            "mode": "pause_specs",
            "spoken": b8_spoken,
            "pause_title": "⏸ PAUSE FOR FULL BRIEF",
            "specs": specs,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} full summary specs", 7),
        }
    else:
        sp_a = _strip_emoji_for_speech(opt_a) or "Option A"
        sp_b = _strip_emoji_for_speech(opt_b) or "Option B"
        b8_spoken = f"Now I want your honest take — {sp_a.lower()} or {sp_b.lower()}? Drop your vote below and follow for more."
        b8_interactive = {
            "mode": "vote",
            "spoken": b8_spoken,
            "prompt_line": vote_prompt,
            "option_a": opt_a,
            "option_b": opt_b,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f"{headline_clean} community debate", 7),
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
            "chip_text": _clip_phrase(f_setup, 92),
            "spoken": b2_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_setup, 1),
        },
        {
            "kind": "context",
            "kicker": "THE BACKSTORY",
            "before_label": "BEFORE",
            "before_text": _clip_phrase(f_ctx, 76),
            "now_label": "RIGHT NOW",
            "now_text": _clip_phrase(headline_clean, 76),
            "spoken": ctx_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_ctx, 2),
        },
        {
            "kind": "deep_dive",
            "kicker": "KEY DETAILS",
            "title": "HOW IT BREAKS DOWN",
            "bullets": bullets,
            "spoken": dd_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_d1, 3),
        },
        {
            "kind": "numbers",
            "kicker": "BY THE NUMBERS" if stat_val else "KEY MILESTONE",
            "stat": stat_val or "MAJOR SHIFT",
            "stat_label": raw_tag[:22] if stat_val else "THE BIG TAKEAWAY",
            "sub_fact": _clip_phrase(stat_sentence or f_d3, 92),
            "spoken": num_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, stat_sentence or f_d3, 4),
        },
        {
            "kind": "impact",
            "kicker": "WHY IT MATTERS",
            "impact_label": "WHAT CHANGES FOR YOU",
            "impact_text": _clip_phrase(f_imp, 108),
            "spoken": imp_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_imp, 5),
        },
        {
            "kind": "catch",
            "kicker": "REALITY CHECK",
            "left_label": "THE UPSIDE",
            "left_text": _clip_phrase(f_setup, 78),
            "right_label": "THE CATCH" if not is_rumor else "RUMOR CAUTION",
            "right_text": _clip_phrase(f_catch, 78),
            "spoken": catch_spoken,
            "image_prompt": ai_director.build_relatable_image_prompt(topic, f_catch, 6),
        },
        {
            "kind": "interactive",
            **b8_interactive,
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
    facts = ai_director._collect_clean_facts(topic, max_facts=14)
    facts_block = "\n".join(f"- {f}" for f in facts) or f"- {topic.get('summary') or topic.get('text')}"

    system_prompt = (
        "You are an elite 60-second tech, gaming & science video storyteller for @thechronobyte "
        "(style: Fireship, MKBHD Shorts, Cleo Abram, ColdFusion — sharp, insightful, human, never robotic).\n"
        "Turn this verified news article into a deeply informative, super engaging **1-minute vertical 9:16 Instagram Reel** script.\n\n"
        "CRITICAL STORYTELLING RULES:\n"
        "1. DO NOT READ OR COPY-PASTE THE SOURCE ARTICLE VERBATIM! Synthesize the full context into a natural, "
        "conversational creator script as if explaining why this story matters to a smart friend. Use engaging verbal "
        "hooks and transitions ('Hold on —', 'Here is the wild part...', 'To understand why this is huge...', "
        "'So what does that actually change for you?', 'Now, here is the catch...').\n"
        "2. FULL 1-MINUTE DEPTH: Total spoken script across ALL 8 beats combined MUST be **145 to 175 words** "
        "(roughly 16-24 words per beat) so an energetic narrator delivers a rich, genuinely useful ~55 to 62 second explainer.\n"
        "3. HIGH-VALUE ON-SCREEN VISUALS: Viewers on mute should learn the full story from crisp, COMPLETE visual cards "
        "(NEVER end visual card text with '...' cutoffs!). Pair spoken narrative with visual structure (timeline, 3-bullet breakdown, big stat, upside/catch, interactive closer).\n"
        "4. 100% FACTUAL GROUNDING: Every number, date, product name, company action, and claim MUST come from the supplied facts. "
        "Never invent specs or quotes. Convert first-person PR ('we announced') into natural third-person storytelling.\n"
        "5. RUMORS: If IS_RUMOR is true, clearly include 'RUMOR' or 'LEAK' in Beat 1's kicker AND spoken hook, and remind viewers it is unconfirmed in Beat 7.\n"
        "6. ZERO DUPLICATE VISUALS: Every one of the 8 beats MUST have a distinct, concrete, story-relatable 'image_prompt' showing a DIFFERENT scene/angle "
        "ending with 'photorealistic vertical editorial photo, zero text, no words, no watermark'.\n"
        "7. INTERACTIVE BEAT 8: Choose mode='vote' (punchy A/B comment battle like 'OVERDUE 🔥' vs 'TOO FAR 💀') OR "
        "mode='pause_specs' (4-row tap-to-pause summary cheat sheet).\n"
        "8. NO URLs, NO hashtags (#), NO @mentions, NO Markdown (**bold**), NO 'KEY TAKEAWAYS' or 'Tap link in bio for verified release'.\n\n"
        "Return ONLY valid JSON matching this exact 8-beat schema:\n"
        "{\n"
        '  "audio_mood": "cyber_pulse|dark_tension|arcade_drive|clean_minimal|orbital_ambient",\n'
        '  "voice_vibe": "energetic_male|crisp_female|british_tech|hype_gaming",\n'
        '  "beats": [\n'
        '    {"kind": "hook", "kicker": "1-3 uppercase words", "banner": "5-10 words with ==highlight==", "spoken": "15-20 engaging conversational opener words", "image_prompt": "scene 1"},\n'
        '    {"kind": "setup", "kicker": "WHAT HAPPENED", "chip_label": "2-3 words", "chip_text": "10-15 complete visual words", "spoken": "18-24 conversational words explaining what happened", "image_prompt": "scene 2"},\n'
        '    {"kind": "context", "kicker": "THE BACKSTORY", "before_label": "BEFORE", "before_text": "8-12 words", "now_label": "RIGHT NOW", "now_text": "8-12 words", "spoken": "18-24 conversational words giving essential backstory", "image_prompt": "scene 3"},\n'
        '    {"kind": "deep_dive", "kicker": "KEY DETAILS", "title": "3-4 uppercase words", "bullets": ["complete point 1 (6-11 words)", "complete point 2 (6-11 words)", "complete point 3 (6-11 words)"], "spoken": "20-26 conversational words unpacking how it works", "image_prompt": "scene 4"},\n'
        '    {"kind": "numbers", "kicker": "BY THE NUMBERS", "stat": "short standout number e.g. $1B or 2.4x", "stat_label": "2-4 uppercase words", "sub_fact": "8-14 complete words explaining scale", "spoken": "16-22 conversational words highlighting the numbers", "image_prompt": "scene 5"},\n'
        '    {"kind": "impact", "kicker": "WHY IT MATTERS", "impact_label": "WHAT CHANGES FOR YOU", "impact_text": "10-16 complete words on real-world user impact", "spoken": "18-24 conversational words on why viewers should care", "image_prompt": "scene 6"},\n'
        '    {"kind": "catch", "kicker": "REALITY CHECK", "left_label": "THE UPSIDE", "left_text": "8-12 complete words", "right_label": "THE CATCH", "right_text": "8-12 complete words", "spoken": "16-22 conversational words on caveats or timeline", "image_prompt": "scene 7"},\n'
        '    {"kind": "interactive", "mode": "vote|pause_specs", "spoken": "12-16 engaging closing question words", "prompt_line": "for vote: 3-5 uppercase words", "option_a": "for vote: 1-2 words + emoji", "option_b": "for vote: 1-2 words + emoji", "pause_title": "for pause_specs", "specs": [{"k": "2 words", "v": "5-9 complete words"}], "image_prompt": "scene 8"}\n'
        "  ],\n"
        '  "ig_caption": "Human Reels caption (Line 1 hook under 90 chars, 2 tight context paragraphs, engaging question, NO URLs/hashtags/@mentions)"\n'
        "}"
    )

    user_prompt = (
        f"SOURCE: {topic.get('source', 'Tech')}\n"
        f"TOPIC_TAG: {topic.get('topic_tag', 'Tech')}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'}\n"
        f"SUGGESTED_MOOD: {fallback['audio_mood']}\n"
        f"HEADLINE: {topic.get('text', '')}\n"
        f"FULL_VERIFIED_ARTICLE_CONTEXT:\n{facts_block}\n"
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
    if len(raw_beats) < len(BEAT_KINDS):
        return {**fallback, "audio_mood": mood, "voice_vibe": vibe}

    normalized: list[dict[str, Any]] = []
    for idx, kind in enumerate(BEAT_KINDS):
        item = raw_beats[idx] if isinstance(raw_beats[idx], dict) else {}
        fb = fb_beats[idx]
        spoken = _clean_spoken(item.get("spoken") or fb["spoken"], max_words=30)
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
            banner = _clip_phrase(item.get("banner") or fb["banner"], 74)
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
                "chip_text": _clip_phrase(item.get("chip_text") or fb["chip_text"], 100),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "context":
            normalized.append({
                "kind": "context",
                "kicker": kicker,
                "before_label": ai_director._clean_line(item.get("before_label") or fb["before_label"]).upper()[:18],
                "before_text": _clip_phrase(item.get("before_text") or fb["before_text"], 84),
                "now_label": ai_director._clean_line(item.get("now_label") or fb["now_label"]).upper()[:18],
                "now_text": _clip_phrase(item.get("now_text") or fb["now_text"], 84),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "deep_dive":
            raw_bullets = item.get("bullets") if isinstance(item.get("bullets"), list) else []
            clean_bullets = [
                _clip_phrase(b, 70)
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
                "sub_fact": _clip_phrase(item.get("sub_fact") or fb["sub_fact"], 96),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        elif kind == "impact":
            normalized.append({
                "kind": "impact",
                "kicker": kicker,
                "impact_label": ai_director._clean_line(item.get("impact_label") or fb["impact_label"]).upper()[:24],
                "impact_text": _clip_phrase(item.get("impact_text") or fb["impact_text"], 114),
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
                "left_text": _clip_phrase(item.get("left_text") or fb["left_text"], 84),
                "right_label": ai_director._clean_line(item.get("right_label") or fb["right_label"]).upper()[:20],
                "right_text": _clip_phrase(item.get("right_text") or fb["right_text"], 84),
                "spoken": spoken,
                "image_prompt": img_prompt,
            })
        else:
            mode = str(item.get("mode") or fb.get("mode") or "vote").strip().lower()
            if mode == "pause_specs" and isinstance(item.get("specs"), list) and len(item["specs"]) >= 2:
                clean_specs = [
                    {
                        "k": ai_director._clean_line(s.get("k") or "").upper()[:18],
                        "v": _clip_phrase(s.get("v") or "", 62),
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
        "audio_mood": mood,
        "voice_vibe": vibe,
        "beats": normalized,
        "ig_caption": ig_caption,
    }


def direct_reel(topic: dict, *, allow_ai: bool = True) -> dict[str, Any]:
    """Produce a validated 8-beat 1-minute conversational Reel script via Gemini -> Groq -> local."""
    fallback = build_local_reel_script(topic)
    if not allow_ai:
        return fallback

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        total_w = sum(len(b["spoken"].split()) for b in fallback["beats"])
        LOGGER.info(
            "[Reel Director] No AI key set; using engaging 1-min 8-beat local storyteller (words=%d, mood=%s).",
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
                "[Reel Director] %s ready | beats=%d | mood=%s | voice=%s | words=%d | end_mode=%s | %.2fs",
                provider,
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
                "[Reel Director] %s ready | beats=%d | mood=%s | words=%d | %.2fs",
                provider,
                len(script["beats"]),
                script["audio_mood"],
                total_words,
                time.monotonic() - started,
            )
            return script
        except Exception as error:
            LOGGER.warning("[Reel Director] Groq failed (%s); using local 1-min Reel storyteller.", type(error).__name__)

    return fallback
