"""Pause-aware, beat-aware kinetic captions tailored to Chrono Byte's Motion-UI & legacy Reel worlds.

Supports 6 distinct caption aesthetics (zero ugly heavy subtitle bars):
  - `figma_motion_dark`      : Top-third dark-mode gray/white + 4-square-corner accent Figma selection frame
  - `figma_motion_editorial` : Top-third warm editorial ink + 4-square-corner crimson/accent selection frame
  - `figma_top`              : Top-floating mixed-weight gray/white + Figma blue selection box & anchor dots
  - `cinema_bot`             : Bottom-third IMAX/trailer bold crisp white with glowing accent power word
  - `paper_ink`              : Editorial charcoal ink on cream paper with neon-accent marker highlight
  - `hud_top`                : Top-floating geometric/mono hybrid with glowing telemetry underline
"""

from __future__ import annotations

import html
import re
from typing import Any

_FILLER_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can", "could",
    "did", "do", "does", "for", "from", "get", "got", "had", "has", "have", "he",
    "her", "here", "his", "how", "i", "if", "in", "into", "is", "it", "its", "it's",
    "just", "like", "me", "my", "no", "not", "now", "of", "off", "on", "or", "our",
    "out", "over", "she", "so", "some", "still", "than", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "those", "to", "too", "up",
    "us", "very", "was", "we", "were", "what", "when", "where", "which", "who",
    "why", "will", "with", "would", "you", "your", "you're", "here's", "that's",
})

_POWER_ACTION_WORDS = frozenset({
    "free", "open", "live", "faster", "fastest", "zero", "new", "ships", "shipped",
    "launches", "launched", "drops", "dropped", "replaces", "replaced", "kills",
    "fixes", "tests", "writes", "plans", "builds", "blocks", "bans", "banned",
    "leaked", "leak", "rumor", "settlement", "deal", "switch", "toggle", "vote",
    "follow", "pause", "comment", "benchmark", "breakthrough", "record", "unconfirmed",
})


def _clean_token(word: str) -> str:
    return re.sub(r"[^a-z0-9$%×x'.-]", "", str(word or "").lower()).strip("'.-")


def _power_word_score(raw_word: str) -> int:
    w = str(raw_word or "").strip()
    clean = _clean_token(w)
    if not clean or clean in _FILLER_WORDS:
        return 0
    if re.search(r"[\$€£₹]\d|\d+(?:\.\d+)?\s*(?:%|gb|tb|mb|ghz|mhz|khz|ms|fps|hz|x|×|k|m|b)\b|\d{2,}", w, re.I):
        return 100
    stripped = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", w)
    if len(stripped) >= 2 and stripped.isupper() and stripped.isalpha():
        return 85
    if clean in _POWER_ACTION_WORDS:
        return 80
    if len(stripped) >= 2 and (stripped[0].isupper() or any(c.isupper() for c in stripped[1:])):
        return 75
    if len(clean) >= 6:
        return 48
    if len(clean) >= 4:
        return 30
    return 15


def group_kinetic_phrases(
    word_timings: list[dict[str, Any]],
    total_duration: float,
    beat_windows: list[tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """Group Edge-TTS word timings into crisp 1-4 word phrases, splitting on vocal pauses & beats."""
    raw_phrases: list[list[dict[str, Any]]] = []
    curr: list[dict[str, Any]] = []
    curr_chars = 0
    beat_starts = [float(s) for s, _ in (beat_windows or [])[1:]]

    for item in word_timings:
        w = str(item.get("word") or "").strip()
        if not w:
            continue
        w_start = float(item.get("start") or 0.0)
        if curr:
            prev_end = float(curr[-1].get("end") or 0.0)
            crossed_beat = any(prev_end - 0.05 < bs <= w_start + 0.05 for bs in beat_starts)
            if (w_start - prev_end) >= 0.22 or crossed_beat:
                raw_phrases.append(curr)
                curr = []
                curr_chars = 0
        is_stat = bool(re.search(r"[\$€£₹]\d|\d+(?:\.\d+)?(?:%|gb|tb|x|×|b|m)\b", w, re.I))
        if is_stat and len(curr) >= 2:
            raw_phrases.append(curr)
            curr = []
            curr_chars = 0
        if curr and (len(curr) >= 4 or curr_chars + len(w) + 1 > 22):
            raw_phrases.append(curr)
            curr = []
            curr_chars = 0
        curr.append(item)
        curr_chars += len(w) + 1
        if w[-1] in ".!?,;:—":
            raw_phrases.append(curr)
            curr = []
            curr_chars = 0
    if curr:
        raw_phrases.append(curr)

    out: list[dict[str, Any]] = []
    last_had_box = False
    for p_idx, words in enumerate(raw_phrases):
        p_start = float(words[0]["start"])
        p_end = float(words[-1]["end"])
        if p_idx + 1 < len(raw_phrases):
            nxt_s = float(raw_phrases[p_idx + 1][0]["start"])
            p_end = min(total_duration, max(p_end + 0.04, min(p_end + 0.16, nxt_s - 0.02)))
        else:
            p_end = min(total_duration, p_end + 0.25)

        scores = [_power_word_score(w["word"]) for w in words]
        best_i = max(range(len(scores)), key=lambda i: scores[i]) if scores else -1
        best_score = scores[best_i] if best_i >= 0 else 0
        use_box = (best_score >= 75) or (best_score >= 30 and not last_had_box)
        box_idx = best_i if use_box else -1
        last_had_box = use_box

        entries: list[dict[str, Any]] = []
        for wi, item in enumerate(words):
            raw_w = str(item["word"]).strip()
            clean = _clean_token(raw_w)
            role = "box" if wi == box_idx else ("dim" if (clean in _FILLER_WORDS and len(words) > 1) else "bold")
            entries.append({
                "id": f"capw-{p_idx}-{wi}",
                "word": raw_w,
                "role": role,
                "start": round(float(item["start"]), 3),
                "end": round(float(item["end"]), 3),
            })

        total_txt = " ".join(w["word"] for w in entries)
        split_at = len(entries) // 2 if (len(entries) >= 3 and len(total_txt) > 15) else None
        out.append({
            "id": f"capp-{p_idx}",
            "start": round(p_start, 3),
            "end": round(p_end, 3),
            "words": entries,
            "split_at": split_at,
        })
    return out


def render_captions_markup(phrases: list[dict[str, Any]], caption_mode: str) -> str:
    """Render kinetic caption DOM elements matching the active world."""
    blocks: list[str] = []
    for p in phrases:
        words = p["words"]
        split_at = p["split_at"]

        def _rw(w: dict[str, Any]) -> str:
            esc = html.escape(w["word"])
            if w["role"] == "box":
                if caption_mode in {"figma_motion_dark", "figma_motion_editorial"}:
                    return (
                        f'<span class="cap-w cap-fig4" id="{w["id"]}">'
                        f'  <span class="fig-handle sq tl"></span>'
                        f'  <span class="fig-handle sq tr"></span>'
                        f'  <span class="fig-txt">{esc}</span>'
                        f'  <span class="fig-handle sq bl"></span>'
                        f'  <span class="fig-handle sq br"></span>'
                        f"</span>"
                    )
                if caption_mode == "studio_grid_flip":
                    return (
                        f'<span class="cap-w cap-studio-box" id="{w["id"]}">'
                        f'  <span class="studio-handle tl"></span>'
                        f'  <span class="fig-txt">{esc}</span>'
                        f'  <span class="studio-handle br"></span>'
                        f"</span>"
                    )
                if caption_mode == "glass_blue_flip":
                    return (
                        f'<span class="cap-w cap-glass-blue-box" id="{w["id"]}">'
                        f'  <span class="gb-handle tl"></span>'
                        f'  <span class="gb-handle tr"></span>'
                        f'  <span class="fig-txt">{esc}</span>'
                        f'  <span class="gb-handle bl"></span>'
                        f'  <span class="gb-handle br"></span>'
                        f"</span>"
                    )
                if caption_mode == "amber_word_top":
                    return f'<span class="cap-w cap-amber-hi" id="{w["id"]}">{esc}</span>'
                if caption_mode == "figma_top":
                    return (
                        f'<span class="cap-w cap-box" id="{w["id"]}">'
                        f'  <span class="fig-handle tl"></span>'
                        f'  <span class="fig-txt">{esc}</span>'
                        f'  <span class="fig-handle br"></span>'
                        f"</span>"
                    )
                if caption_mode == "paper_ink":
                    return f'<span class="cap-w cap-ink-mark" id="{w["id"]}">{esc}</span>'
                if caption_mode == "hud_top":
                    return f'<span class="cap-w cap-hud-hi" id="{w["id"]}">{esc}</span>'
                if caption_mode == "bold_pill_bot":
                    return f'<span class="cap-w cap-pill-hi" id="{w["id"]}">{esc}</span>'
                if caption_mode == "hormozi_pop":
                    return f'<span class="cap-w cap-hormozi-hi" id="{w["id"]}">{esc}</span>'
                if caption_mode == "liquid_glass_pill":
                    return f'<span class="cap-w cap-liquid-hi" id="{w["id"]}">{esc}</span>'
                if caption_mode == "zine_marker":
                    return f'<span class="cap-w cap-zine-hi" id="{w["id"]}">{esc}</span>'
                return f'<span class="cap-w cap-cinema-hi" id="{w["id"]}">{esc}</span>'
            cls = "cap-dim" if w["role"] == "dim" else "cap-bold"
            return f'<span class="cap-w {cls}" id="{w["id"]}">{esc}</span>'

        if split_at:
            mc = max(
                sum(len(w["word"]) + 1 for w in words[:split_at]),
                sum(len(w["word"]) + 1 for w in words[split_at:]),
            )
            px = 64 if mc <= 14 else (54 if mc <= 19 else 45)
            l1 = " ".join(_rw(w) for w in words[:split_at])
            l2 = " ".join(_rw(w) for w in words[split_at:])
            inner = f'<div class="cap-line" style="font-size:{px}px;">{l1}</div><div class="cap-line" style="font-size:{px}px;">{l2}</div>'
        else:
            mc = sum(len(w["word"]) + 1 for w in words)
            px = 68 if mc <= 10 else (60 if mc <= 15 else (50 if mc <= 20 else 43))
            inner = f'<div class="cap-line" style="font-size:{px}px;">{" ".join(_rw(w) for w in words)}</div>'

        blocks.append(f'<div class="cap-phrase" id="{p["id"]}">{inner}</div>')

    return f'<div class="cap-stage cap-mode-{html.escape(caption_mode)}" id="top-captions">{"".join(blocks)}</div>'


KINETIC_CAPTIONS_CSS = """
  .cap-stage {
    position: absolute;
    left: 56px; right: 56px;
    height: 215px;
    z-index: 95;
    pointer-events: none;
  }
  .cap-mode-studio_grid_flip, .cap-mode-glass_blue_flip { top: 204px; height: 210px; }
  .cap-mode-amber_word_top { top: 184px; height: 190px; }
  .cap-mode-figma_motion_dark, .cap-mode-figma_motion_editorial { top: 192px; height: 210px; }
  .cap-mode-figma_top, .cap-mode-hud_top, .cap-mode-liquid_glass_pill { top: 210px; }
  .cap-mode-paper_ink, .cap-mode-zine_marker { top: 195px; }
  .cap-mode-cinema_bot, .cap-mode-bold_pill_bot, .cap-mode-hormozi_pop { top: 1355px; left: 56px; right: 112px; height: 210px; }

  .cap-phrase {
    position: absolute; inset: 0;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
    opacity: 0;
  }
  .cap-line { display: flex; align-items: center; justify-content: center; flex-wrap: nowrap; gap: 16px; }
  .cap-w {
    display: inline-flex; align-items: center;
    font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    font-size: inherit; line-height: 1.08; letter-spacing: -0.03em; white-space: nowrap;
  }

  /* Mode 0A: Chrono Byte Motion-UI Dark — 4-corner square Figma selection box locked to --pop */
  .cap-mode-figma_motion_dark .cap-dim { font-weight: 500; color: #717a8c; }
  .cap-mode-figma_motion_dark .cap-bold {
    font-weight: 750; color: #f8fafc;
    text-shadow: 0 8px 28px rgba(0, 0, 0, 0.85);
  }
  .cap-mode-figma_motion_dark .cap-fig4 {
    position: relative; font-weight: 850; color: #ffffff;
    padding: 4px 16px 7px 16px;
    border: 2px solid var(--pop);
    background: rgba(var(--pop-rgb), 0.13);
    box-shadow: 0 0 32px rgba(var(--pop-rgb), 0.26), inset 0 0 18px rgba(var(--pop-rgb), 0.10);
  }
  .cap-mode-figma_motion_dark .fig-handle.sq {
    position: absolute; width: 10px; height: 10px; border-radius: 1.5px;
    background: #050608; border: 2px solid var(--pop);
    box-shadow: 0 0 8px rgba(var(--pop-rgb), 0.65);
  }

  /* Mode 0B: Chrono Byte Motion-UI Warm Editorial — 4-corner square selection box on ivory paper */
  .cap-mode-figma_motion_editorial .cap-w { font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif; }
  .cap-mode-figma_motion_editorial .cap-dim { font-weight: 500; color: #847e73; }
  .cap-mode-figma_motion_editorial .cap-bold { font-weight: 800; color: #0e1116; }
  .cap-mode-figma_motion_editorial .cap-fig4 {
    position: relative; font-weight: 900; color: #0e1116;
    padding: 4px 16px 7px 16px;
    border: 2.2px solid var(--pop);
    background: rgba(var(--pop-rgb), 0.12);
    box-shadow: 0 6px 20px rgba(var(--pop-rgb), 0.14);
  }
  .cap-mode-figma_motion_editorial .fig-handle.sq {
    position: absolute; width: 10px; height: 10px; border-radius: 1.5px;
    background: #faf7f0; border: 2.2px solid var(--pop);
  }

  .fig-handle.sq.tl { top: -6px; left: -6px; }
  .fig-handle.sq.tr { top: -6px; right: -6px; }
  .fig-handle.sq.bl { bottom: -6px; left: -6px; }
  .fig-handle.sq.br { bottom: -6px; right: -6px; }

  /* Mode 1: Legacy Figma Selection Box on Dark Studio */
  .cap-mode-figma_top .cap-dim { font-weight: 500; color: #788090; }
  .cap-mode-figma_top .cap-bold { font-weight: 800; color: #ffffff; text-shadow: 0 8px 28px rgba(0,0,0,0.78); }
  .cap-box {
    position: relative; font-weight: 800; color: #ffffff;
    padding: 3px 16px 6px 16px;
    border: 2.5px solid #3b82f6;
    background: rgba(59, 130, 246, 0.13);
    box-shadow: 0 0 28px rgba(59, 130, 246, 0.28);
  }
  .fig-handle {
    position: absolute; width: 14px; height: 14px; border-radius: 50%;
    background: #3b82f6; border: 2.5px solid #ffffff;
    box-shadow: 0 2px 8px rgba(0,0,0,0.65);
  }
  .fig-handle.tl { top: -8px; left: -8px; }
  .fig-handle.br { bottom: -8px; right: -8px; }

  /* Mode 2: Cinema Trailer Bottom Subtitles (IMAX / Netflix look — NO box!) */
  .cap-mode-cinema_bot .cap-dim {
    font-weight: 600; color: rgba(255, 255, 255, 0.72);
    text-shadow: 0 4px 20px rgba(0,0,0,0.95), 0 0 8px rgba(0,0,0,0.9);
  }
  .cap-mode-cinema_bot .cap-bold {
    font-weight: 900; color: #ffffff; text-transform: uppercase; letter-spacing: 0.01em;
    text-shadow: 0 6px 26px rgba(0,0,0,0.96), 0 2px 6px rgba(0,0,0,0.95);
  }
  .cap-cinema-hi {
    font-weight: 900; text-transform: uppercase; letter-spacing: 0.01em;
    color: var(--pop);
    text-shadow: 0 0 34px rgba(var(--pop-rgb), 0.75), 0 6px 24px rgba(0,0,0,0.96);
  }

  /* Mode 3: Editorial Newsprint Charcoal Ink + Highlighter Mark */
  .cap-mode-paper_ink .cap-w { font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif; }
  .cap-mode-paper_ink .cap-dim { font-weight: 500; color: #7a766d; }
  .cap-mode-paper_ink .cap-bold { font-weight: 800; color: #12141a; }
  .cap-ink-mark {
    font-weight: 900; color: #0e1015;
    background: linear-gradient(180deg, transparent 48%, rgba(var(--pop-rgb), 0.55) 48%, rgba(var(--pop-rgb), 0.55) 94%, transparent 94%);
    padding: 0 10px;
  }

  /* Mode 4: Blueprint Hardware HUD */
  .cap-mode-hud_top .cap-w { font-family: 'Space Grotesk', sans-serif; }
  .cap-mode-hud_top .cap-dim { font-weight: 500; color: #64748b; }
  .cap-mode-hud_top .cap-bold { font-weight: 800; color: #f8fafc; text-shadow: 0 6px 22px rgba(0,0,0,0.85); }
  .cap-hud-hi {
    font-weight: 900; color: #38bdf8;
    border-bottom: 4px solid #38bdf8;
    padding-bottom: 2px;
    text-shadow: 0 0 28px rgba(56, 189, 248, 0.55);
  }

  /* Mode 5: Bold High-Contrast Floating Pill Bottom Captions */
  .cap-mode-bold_pill_bot .cap-dim {
    font-weight: 600; color: rgba(255, 255, 255, 0.78);
    text-shadow: 0 4px 18px rgba(0,0,0,0.92);
  }
  .cap-mode-bold_pill_bot .cap-bold {
    font-weight: 900; color: #ffffff;
    text-shadow: 0 5px 22px rgba(0,0,0,0.95);
  }
  .cap-pill-hi {
    font-weight: 900; color: var(--on-pop);
    background: var(--pop);
    padding: 4px 18px 6px 18px;
    border-radius: 14px;
    box-shadow: 0 10px 28px rgba(var(--pop-rgb), 0.45);
  }

  /* Mode 6: 2026 Viral Hormozi/Creator Pop (oversized heavy stroke + vivid pop punch) */
  .cap-mode-hormozi_pop .cap-w {
    font-family: 'Anton', 'Space Grotesk', 'Plus Jakarta Sans', sans-serif;
    text-transform: uppercase; letter-spacing: 0.02em;
    -webkit-text-stroke: 3px #05070c;
    paint-order: stroke fill;
  }
  .cap-mode-hormozi_pop .cap-dim {
    font-weight: 800; color: rgba(248, 250, 252, 0.88);
    text-shadow: 0 8px 0 rgba(0,0,0,0.88), 0 14px 30px rgba(0,0,0,0.92);
  }
  .cap-mode-hormozi_pop .cap-bold {
    font-weight: 900; color: #ffffff;
    text-shadow: 0 8px 0 rgba(0,0,0,0.90), 0 14px 32px rgba(0,0,0,0.95);
  }
  .cap-hormozi-hi {
    font-weight: 900; color: #fde047;
    transform: scale(1.12) rotate(-1.5deg);
    text-shadow: 0 8px 0 #05070c, 0 0 36px rgba(var(--pop-rgb), 0.82);
  }

  /* Mode 7: 2026 Apple Liquid Glass Translucent Caption Pill */
  .cap-mode-liquid_glass_pill .cap-line {
    padding: 12px 28px; border-radius: 999px;
    background: rgba(14, 18, 30, 0.56);
    backdrop-filter: blur(26px) saturate(160%);
    -webkit-backdrop-filter: blur(26px) saturate(160%);
    border: 1.5px solid rgba(255, 255, 255, 0.24);
    box-shadow: 0 18px 44px rgba(0,0,0,0.42), inset 0 1px 0 rgba(255,255,255,0.30);
  }
  .cap-mode-liquid_glass_pill .cap-dim { font-weight: 600; color: rgba(226, 232, 240, 0.72); }
  .cap-mode-liquid_glass_pill .cap-bold { font-weight: 850; color: #ffffff; }
  .cap-liquid-hi {
    font-weight: 900; color: var(--pop);
    text-shadow: 0 0 26px rgba(var(--pop-rgb), 0.70);
  }

  /* Mode 8: 2026 Tactile Zine Marker Highlight (anti-AI-sameness editorial look) */
  .cap-mode-zine_marker .cap-w { font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif; }
  .cap-mode-zine_marker .cap-dim { font-weight: 600; color: #6b655c; }
  .cap-mode-zine_marker .cap-bold { font-weight: 900; color: #0f1116; letter-spacing: -0.04em; }
  .cap-zine-hi {
    font-weight: 900; color: var(--on-pop);
    background: var(--pop);
    padding: 3px 16px 5px 16px;
    transform: rotate(-1.8deg);
    box-shadow: 6px 6px 0 #0f1116;
  }

  /* Mode 9: Reference Studio Grid Dual-Polarity Flip (clean sentence-case grotesque + coral-terracotta 2-circle handle box) */
  .cap-mode-studio_grid_flip {
    --cap-ink: #f8fafc;
    --cap-dim: #7b8290;
    --cap-accent: #d96b43;
    --cap-box-bg: rgba(217, 107, 67, 0.13);
    --cap-handle-bg: #0b0b0d;
    --cap-shadow: 0 8px 26px rgba(0, 0, 0, 0.72);
  }
  .cap-mode-studio_grid_flip .cap-w {
    font-family: 'Inter', 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    letter-spacing: -0.03em;
  }
  .cap-mode-studio_grid_flip .cap-dim {
    font-weight: 500;
    color: var(--cap-dim);
  }
  .cap-mode-studio_grid_flip .cap-bold {
    font-weight: 750;
    color: var(--cap-ink);
    text-shadow: var(--cap-shadow);
  }
  .cap-mode-studio_grid_flip .cap-studio-box {
    position: relative;
    font-weight: 800;
    color: var(--cap-ink);
    padding: 4px 16px 7px 16px;
    border: 2.4px solid var(--cap-accent);
    background: var(--cap-box-bg);
    box-shadow: 0 0 24px rgba(217, 107, 67, 0.18);
  }
  .cap-mode-studio_grid_flip .studio-handle {
    position: absolute;
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: var(--cap-handle-bg);
    border: 2.4px solid var(--cap-accent);
  }
  .cap-mode-studio_grid_flip .studio-handle.tl { top: -7px; left: -7px; }
  .cap-mode-studio_grid_flip .studio-handle.br { bottom: -7px; right: -7px; }

  /* Mode 10: Liquid-Glass Electric Blue Dual-Polarity Flip (4 circular corner handles) */
  .cap-mode-glass_blue_flip {
    --cap-ink: #f8fafc;
    --cap-dim: #8a92a1;
    --cap-accent: #3b82f6;
    --cap-box-bg: rgba(59, 130, 246, 0.14);
    --cap-handle-bg: #090b0e;
    --cap-shadow: 0 8px 26px rgba(0, 0, 0, 0.72);
  }
  .cap-mode-glass_blue_flip .cap-w {
    font-family: 'Inter', 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    letter-spacing: -0.03em;
  }
  .cap-mode-glass_blue_flip .cap-dim { font-weight: 500; color: var(--cap-dim); }
  .cap-mode-glass_blue_flip .cap-bold { font-weight: 780; color: var(--cap-ink); text-shadow: var(--cap-shadow); }
  .cap-mode-glass_blue_flip .cap-glass-blue-box {
    position: relative;
    font-weight: 820;
    color: var(--cap-ink);
    padding: 4px 16px 7px 16px;
    border: 2.4px solid var(--cap-accent);
    background: var(--cap-box-bg);
    box-shadow: 0 0 26px rgba(59, 130, 246, 0.22);
  }
  .cap-mode-glass_blue_flip .gb-handle {
    position: absolute;
    width: 11px; height: 11px; border-radius: 50%;
    background: var(--cap-handle-bg);
    border: 2.4px solid var(--cap-accent);
  }
  .cap-mode-glass_blue_flip .gb-handle.tl { top: -6px; left: -6px; }
  .cap-mode-glass_blue_flip .gb-handle.tr { top: -6px; right: -6px; }
  .cap-mode-glass_blue_flip .gb-handle.bl { bottom: -6px; left: -6px; }
  .cap-mode-glass_blue_flip .gb-handle.br { bottom: -6px; right: -6px; }

  /* Mode 11: Clean Box-Free GitHub Showcase Header Captions (warm Rust/amber keyword shift) */
  .cap-mode-amber_word_top .cap-w {
    font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    letter-spacing: -0.03em;
  }
  .cap-mode-amber_word_top .cap-dim {
    font-weight: 650;
    color: rgba(243, 244, 246, 0.78);
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.65);
  }
  .cap-mode-amber_word_top .cap-bold {
    font-weight: 820;
    color: #f9fafb;
    text-shadow: 0 6px 22px rgba(0, 0, 0, 0.72);
  }
  .cap-mode-amber_word_top .cap-amber-hi {
    font-weight: 880;
    color: #e8843c;
    text-shadow: 0 0 28px rgba(232, 132, 60, 0.42), 0 6px 20px rgba(0, 0, 0, 0.75);
  }
"""
