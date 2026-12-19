"""Multi-style 3D Motion-Graphics HyperFrames + GSAP Reel Studio ($0/month, CPU-only).

Takes high-craft Apple-Keynote / After Effects / Jitter tech Reels as a visual quality benchmark
(obsidian studio depth, continuous 3D camera moves, mixed-weight Figma-selection captions, zero
dashboard box clutter) while dynamically choosing among 5 genuinely distinct film styles per story:

  1. `keynote_3d_device`     — 3D Space-Black MacBook Pro studio film with macro camera zooms & live OS/web UIs
  2. `mobile_spotlight_3d`   — 3D Titanium iPhone Pro emerging from volumetric color glow with floating spec pills
  3. `speed_benchmark_film`  — Kinetic mega-metrics, racing comparison bars, glowing stat callouts & 3D tilted photos
  4. `spatial_orbit_3d`      — Layered 3D floating glass cards & verified photos gliding through Z-space parallax
  5. `editorial_cinema_zoom` — Documentary full-bleed photography with animated glowing quote highlighter sweeps
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from poster.render.carousel.html import GOOGLE_FONTS_LINK
from poster.render.palette import derive_css_tokens
from poster.render.reel.device_mockups import (
    DEVICE_MOCKUP_CSS,
    build_iphone_pro_html,
    build_macbook_pro_html,
)
from poster.render.reel.hud import REEL_HEIGHT, REEL_WIDTH
from poster.utils.seeds import story_seed

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_STUDIO_DIR = _REPO_ROOT / "hyperframes_studio"

CINEMA_STYLES = (
    "keynote_3d_device",
    "mobile_spotlight_3d",
    "speed_benchmark_film",
    "spatial_orbit_3d",
    "editorial_cinema_zoom",
)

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


def find_hyperframes_studio_dir() -> Path | None:
    """Locate the hyperframes_studio directory containing node_modules/hyperframes & gsap."""
    override = os.getenv("HYPERFRAMES_STUDIO_DIR", "").strip()
    cand = Path(override) if override else _DEFAULT_STUDIO_DIR
    if (
        (cand / "node_modules" / "hyperframes").is_dir()
        and (cand / "node_modules" / "gsap" / "dist" / "gsap.min.js").is_file()
    ):
        return cand
    return None


def pick_cinema_style(topic: dict, reel_script: dict[str, Any]) -> str:
    """Dynamically pick one of 5 distinct motion-graphics film styles matched to each story."""
    env_override = os.getenv("REEL_CINEMA_STYLE", "").strip().lower()
    if env_override in CINEMA_STYLES:
        return env_override
    explicit = str(reel_script.get("cinema_style") or "").strip().lower()
    if explicit in CINEMA_STYLES:
        return explicit

    seed = story_seed(topic)
    blob = " ".join([
        str(topic.get("topic_tag") or ""),
        str(topic.get("text") or ""),
        str(topic.get("summary") or ""),
    ]).lower()

    # Rumors, court settlements, policy & investigations -> Documentary highlighter cinema
    if topic.get("is_rumor") or any(k in blob for k in ("ftc", "lawsuit", "settlement", "antitrust", "ban ", "court", "leak", "rumor", "report says")):
        return "editorial_cinema_zoom" if seed % 3 != 0 else "speed_benchmark_film"

    # Mobile phones, iOS/Android flagships & mobile games -> 3D Titanium iPhone volumetric film
    if any(k in blob for k in ("iphone", "ios ", "pixel ", "galaxy ", "oneplus", "smartphone", "mobile game", "snapdragon", "android phone")):
        if not any(k in blob for k in ("linux desktop", "thin client", "windows")):
            return "mobile_spotlight_3d"

    # Hardware specs, GPUs, speedups & big numbers -> Kinetic Speed Benchmark film
    if any(k in blob for k in ("faster", "benchmark", "gpu", "rtx", "ryzen", "fps", "ghz", "mhz", "million", "billion", "gb ", "tb ", "chip", "processor")):
        return "speed_benchmark_film" if seed % 2 == 0 else "spatial_orbit_3d"

    # Open-source, apps, OS, AI software & dev tools -> 3D MacBook Pro Keynote or Spatial Orbit
    if any(k in blob for k in ("github", "open-source", "open source", "linux", "macos", "windows", "app", "browser", "ai ", "claude", "gemini", "openai", "agent")):
        return ("keynote_3d_device", "spatial_orbit_3d", "speed_benchmark_film")[seed % 3]

    # Gaming, space, general launches -> rotate cleanly across all 5 styles
    return CINEMA_STYLES[seed % len(CINEMA_STYLES)]


def _clean_word_token(word: str) -> str:
    return re.sub(r"[^a-z0-9$%×x'.-]", "", str(word or "").lower()).strip("'.-")


def _is_power_word_candidate(raw_word: str) -> int:
    w = str(raw_word or "").strip()
    clean = _clean_word_token(w)
    if not clean or clean in _FILLER_WORDS:
        return 0
    if re.search(r"[\$€£₹]\d|\d+(?:\.\d+)?\s*(?:%|gb|tb|mb|ghz|mhz|khz|ms|x|×|k|m|b)\b|\d{2,}", w, re.I):
        return 100
    stripped = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", w)
    if len(stripped) >= 2 and (stripped[0].isupper() or any(c.isupper() for c in stripped[1:])):
        return 75
    if len(clean) >= 6:
        return 48
    if len(clean) >= 4:
        return 30
    return 15


def _group_kinetic_caption_phrases(
    word_timings: list[dict[str, Any]],
    total_duration: float,
    beat_windows: list[tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """Group Edge-TTS word timings into crisp 1-4 word mixed-weight phrases with Figma-box accents."""
    raw_phrases: list[list[dict[str, Any]]] = []
    curr: list[dict[str, Any]] = []
    curr_chars = 0
    beat_starts = [float(s) for s, _ in (beat_windows or [])[1:]]

    for item in word_timings:
        w = str(item.get("word") or "").strip()
        if not w:
            continue
        w_start = float(item.get("start") or 0.0)
        # Split cleanly on natural Edge-TTS vocal pauses (>= 0.22s) or beat scene transitions.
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

        scores = [_is_power_word_candidate(w["word"]) for w in words]
        best_i = max(range(len(scores)), key=lambda i: scores[i]) if scores else -1
        best_score = scores[best_i] if best_i >= 0 else 0
        use_box = (best_score >= 75) or (best_score >= 30 and not last_had_box)
        box_idx = best_i if use_box else -1
        last_had_box = use_box

        entries: list[dict[str, Any]] = []
        for wi, item in enumerate(words):
            raw_w = str(item["word"]).strip()
            clean = _clean_word_token(raw_w)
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


def _render_captions_html(phrases: list[dict[str, Any]], style: str) -> str:
    """Render top-floating mixed-weight captions (Figma blue handles on 3D tech styles, marker highlight on editorial)."""
    use_figma_handles = style in {"keynote_3d_device", "mobile_spotlight_3d", "speed_benchmark_film", "spatial_orbit_3d"}
    blocks: list[str] = []
    for p in phrases:
        words = p["words"]
        split_at = p["split_at"]

        def _rw(w: dict[str, Any]) -> str:
            esc = html.escape(w["word"])
            if w["role"] == "box":
                if use_figma_handles:
                    return (
                        f'<span class="cap-w cap-box" id="{w["id"]}">'
                        f'  <span class="fig-handle tl"></span>'
                        f'  <span class="fig-txt">{esc}</span>'
                        f'  <span class="fig-handle br"></span>'
                        f"</span>"
                    )
                if style == "speed_benchmark_film":
                    return f'<span class="cap-w cap-accent-glow" id="{w["id"]}">{esc}</span>'
                return f'<span class="cap-w cap-ed-mark" id="{w["id"]}">{esc}</span>'
            cls = "cap-dim" if w["role"] == "dim" else "cap-bold"
            return f'<span class="cap-w {cls}" id="{w["id"]}">{esc}</span>'

        if split_at:
            mc = max(
                sum(len(w["word"]) + 1 for w in words[:split_at]),
                sum(len(w["word"]) + 1 for w in words[split_at:]),
            )
            px = 66 if mc <= 14 else (55 if mc <= 19 else 46)
            l1 = " ".join(_rw(w) for w in words[:split_at])
            l2 = " ".join(_rw(w) for w in words[split_at:])
            inner = f'<div class="cap-line" style="font-size:{px}px;">{l1}</div><div class="cap-line" style="font-size:{px}px;">{l2}</div>'
        else:
            mc = sum(len(w["word"]) + 1 for w in words)
            px = 70 if mc <= 10 else (62 if mc <= 15 else (52 if mc <= 20 else 44))
            inner = f'<div class="cap-line" style="font-size:{px}px;">{" ".join(_rw(w) for w in words)}</div>'

        blocks.append(f'<div class="cap-phrase" id="{p["id"]}">{inner}</div>')
    return "\n".join(blocks)


def _truncate(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "").replace("==", "")).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


def _story_facts(topic: dict, beats: list[dict[str, Any]], beat_files: list[str | None]) -> dict[str, Any]:
    """Normalize verified story facts & unique per-beat image filenames for all 5 film directors."""
    b0 = beats[0] if len(beats) > 0 else {}
    b1 = beats[1] if len(beats) > 1 else {}
    b2 = beats[2] if len(beats) > 2 else {}
    b3 = beats[3] if len(beats) > 3 else {}
    b4 = beats[4] if len(beats) > 4 else {}
    b5 = beats[5] if len(beats) > 5 else {}

    tag = str(topic.get("topic_tag") or "").strip()
    source = str(topic.get("source") or "Verified News").strip()
    brand = tag if (tag and len(tag) <= 18) else source.split()[0][:18]
    headline = str(topic.get("text") or "Breaking Tech Update").strip()
    summary = str(topic.get("summary") or headline).strip()
    is_rumor = bool(topic.get("is_rumor"))

    bullets = [_truncate(str(x), 74) for x in (b2.get("bullets") or []) if str(x).strip()]
    while len(bullets) < 3:
        bullets.append(_truncate(summary if len(bullets) == 0 else headline, 68))

    sc3 = b3.get("visual_scene") if isinstance(b3.get("visual_scene"), dict) else {}
    hero_stat = _truncate(str(b3.get("stat") or sc3.get("stat") or "NEW"), 14)
    hero_stat_lbl = _truncate(str(b3.get("stat_label") or sc3.get("label") or brand.upper()), 26)
    hero_sub = _truncate(str(b3.get("sub_fact") or sc3.get("footnote") or sc3.get("sub_fact") or summary), 110)

    bars = sc3.get("bars") if isinstance(sc3.get("bars"), list) and len(sc3.get("bars")) >= 2 else None
    if bars:
        cmp_a_lbl = _truncate(str(bars[0].get("label") or "Before"), 20)
        cmp_a_val = _truncate(str(bars[0].get("display") or "Prior"), 14)
        cmp_a_pct = max(18, min(95, int(bars[0].get("pct") or 40)))
        cmp_b_lbl = _truncate(str(bars[-1].get("label") or brand), 20)
        cmp_b_val = _truncate(str(bars[-1].get("display") or hero_stat), 14)
        cmp_b_pct = max(35, min(100, int(bars[-1].get("pct") or 100)))
    else:
        cmp_a_lbl, cmp_a_val, cmp_a_pct = "Previous Standard", "Before", 38
        cmp_b_lbl, cmp_b_val, cmp_b_pct = hero_stat_lbl, hero_stat, 100

    imgs = [beat_files[i] if i < len(beat_files) else None for i in range(6)]
    first_img = next((x for x in imgs if x), None)
    imgs = [x or first_img for x in imgs]

    tags: list[str] = []
    for t in (topic.get("matched_trends") or []):
        cl = re.sub(r"[^a-z0-9-]+", "-", str(t).lower()).strip("-")
        if cl and cl not in tags:
            tags.append(cl)
    for fallback in (re.sub(r"[^a-z0-9-]+", "-", brand.lower()).strip("-"), "tech", "verified", "2026"):
        if fallback and fallback not in tags:
            tags.append(fallback)

    return {
        "brand": brand,
        "monogram": re.sub(r"[^A-Za-z0-9]", "", brand)[:2].upper() or "CB",
        "source": source,
        "headline": headline,
        "banner": _truncate(str(b0.get("banner") or headline), 52),
        "setup_label": _truncate(str(b1.get("chip_label") or "WHAT CHANGED"), 26),
        "setup_text": _truncate(str(b1.get("chip_text") or summary), 118),
        "bullets": bullets[:3],
        "stat": hero_stat,
        "stat_label": hero_stat_lbl,
        "stat_sub": hero_sub,
        "cmp_a_lbl": cmp_a_lbl,
        "cmp_a_val": cmp_a_val,
        "cmp_a_pct": cmp_a_pct,
        "cmp_b_lbl": cmp_b_lbl,
        "cmp_b_val": cmp_b_val,
        "cmp_b_pct": cmp_b_pct,
        "upside_lbl": _truncate(str(b4.get("left_label") or "THE UPSIDE"), 22),
        "upside_txt": _truncate(str(b4.get("left_text") or summary), 108),
        "catch_lbl": _truncate(str(b4.get("right_label") or "THE CATCH"), 22),
        "catch_txt": _truncate(str(b4.get("right_text") or "Real-world rollout and limits still apply."), 108),
        "prompt_q": _truncate(str(b5.get("prompt_line") or "WHAT DO YOU THINK?"), 46),
        "opt_a": _truncate(str(b5.get("option_a") or "BIG WIN 🔥"), 18),
        "opt_b": _truncate(str(b5.get("option_b") or "EASY SKIP 💀"), 18),
        "is_rumor": is_rumor,
        "imgs": imgs,
        "tags": tags[:6],
        "toggle_on": bool(
            (b1.get("visual_scene") or {}).get("toggle_on", True)
            if isinstance(b1.get("visual_scene"), dict)
            else True
        ),
    }


def _img_or_grad(fname: str | None, cls: str, img_id: str = "") -> str:
    id_attr = f' id="{img_id}"' if img_id else ""
    if fname:
        return f'<img class="{cls}"{id_attr} src="./{fname}" alt="" />'
    return f'<div class="{cls} grad-fallback"{id_attr}></div>'


# ---------------------------------------------------------------------------
# STAGE 1 & 2: 3D DEVICE STUDIO (MacBook Pro OR Titanium iPhone Pro)
# ---------------------------------------------------------------------------
def _build_device_stage_html(
    facts: dict[str, Any],
    *,
    is_phone: bool,
    handle: str,
    date_label: str,
) -> str:
    imgs = facts["imgs"]
    b = facts["brand"]
    eyebrow = "UNCONFIRMED LEAK" if facts["is_rumor"] else f"{facts['source'].upper()} · {b.upper()}"

    # Beat 1: Hero Launch + 3D Floating Spec/Icon Pop-Out
    s0 = f"""
    <div class="sc-layer" id="scene-0" style="opacity:1;">
      {_img_or_grad(imgs[0], "sc-bg-cover dim-photo", "s0-img")}
      <div class="sc-vignette"></div>
      <div class="dev-hero-inner">
        <div class="dev-eyebrow">{html.escape(eyebrow)}</div>
        <div class="dev-hero-h" id="s0-title">{html.escape(facts['banner'])}</div>
        <div class="dev-pop-chip" id="s0-pop">
          <span class="dev-pop-mono">{html.escape(facts['monogram'])}</span>
          <span class="dev-pop-stat">{html.escape(facts['stat'])}</span>
        </div>
      </div>
    </div>
    """

    # Beat 2: Clean Native OS Spotlight + Live Photo Window + Scanner Beam
    s1 = f"""
    <div class="sc-layer dev-os-bg" id="scene-1" style="opacity:0;">
      <div class="dev-split-grid">
        <div class="dev-glass-win">
          <div class="dev-win-bar"><span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span><span>{html.escape(b)}</span></div>
          <div class="dev-win-pad">
            <div class="dev-tag">{html.escape(facts['setup_label'])}</div>
            <div class="dev-body-lg">{html.escape(facts['setup_text'])}</div>
            <div class="dev-live-pill"><span class="live-dot"></span><span>Verified · {html.escape(facts['source'])}</span></div>
          </div>
        </div>
        <div class="dev-photo-win">
          {_img_or_grad(imgs[1], "full-cover", "s1-img")}
        </div>
      </div>
    </div>
    """

    # Beat 3: Interactive 3-Step Feature / Architecture Explorer (live cursor steps through rows!)
    rows = "".join(
        f'<div class="dev-step-row" id="s2-row-{i}">'
        f'  <span class="dev-step-num">0{i+1}</span>'
        f'  <span class="dev-step-txt">{html.escape(txt)}</span>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"])
    )
    tags_html = "".join(f'<span class="dev-topic-pill">#{html.escape(t)}</span>' for t in facts["tags"][:4])
    s2 = f"""
    <div class="sc-layer dev-dark-app" id="scene-2" style="opacity:0;">
      <div class="dev-app-hdr">
        <span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span>
        <span class="dev-app-title">{html.escape(b)} · Deep Dive</span>
        <span class="dev-live-badge">LIVE SPEC</span>
      </div>
      <div class="dev-app-body">
        <div class="dev-steps-col">{rows}<div class="dev-tags-row">{tags_html}</div></div>
        <div class="dev-side-thumb">{_img_or_grad(imgs[2], "full-cover", "s2-img")}</div>
      </div>
    </div>
    """

    # Beat 4: Dark Metric / Pricing Comparison Grid + Macro Spotlight Zoom
    s3 = f"""
    <div class="sc-layer dev-pricing" id="scene-3" style="opacity:0;">
      <div class="dev-pr-hdr">
        <span class="dev-pr-kicker">BY THE NUMBERS</span>
        <span class="dev-pr-sub">{html.escape(_truncate(facts['stat_sub'], 72))}</span>
      </div>
      <div class="dev-pr-grid">
        <div class="dev-pr-card" id="s3-left">
          <div class="dev-pr-tier">{html.escape(facts['cmp_a_lbl'])}</div>
          <div class="dev-pr-val muted">{html.escape(facts['cmp_a_val'])}</div>
          <div class="dev-pr-bar"><i style="width:{facts['cmp_a_pct']}%;"></i></div>
        </div>
        <div class="dev-pr-card featured" id="s3-right">
          <div class="dev-pr-tier accent">{html.escape(facts['cmp_b_lbl'])}</div>
          <div class="dev-pr-val" id="s3-val">{html.escape(facts['cmp_b_val'])}</div>
          <div class="dev-pr-bar accent"><i id="s3-bar-fill"></i></div>
          <div class="dev-pr-note">✓ {html.escape(_truncate(facts['stat_sub'], 58))}</div>
        </div>
      </div>
      <div class="dev-spotlight-mask" id="s3-vignette"></div>
    </div>
    """

    # Beat 5: Clean Reality Check (The Upside vs The Catch)
    s4 = f"""
    <div class="sc-layer dev-dark-app" id="scene-4" style="opacity:0;">
      <div class="dev-app-hdr">
        <span class="tl-dots"><i class="r"></i><i class="y"></i><i class="g"></i></span>
        <span class="dev-app-title">Reality Check</span>
      </div>
      <div class="dev-verdict-grid">
        <div class="dev-v-card win">
          <div class="dev-v-lbl win">● {html.escape(facts['upside_lbl'])}</div>
          <p class="dev-v-txt">{html.escape(facts['upside_txt'])}</p>
          <div class="dev-v-meter"><i class="win" id="s4-m1"></i></div>
        </div>
        <div class="dev-v-card catch">
          <div class="dev-v-lbl catch">● {html.escape(facts['catch_lbl'])}</div>
          <p class="dev-v-txt">{html.escape(facts['catch_txt'])}</p>
          <div class="dev-v-meter"><i class="catch" id="s4-m2"></i></div>
        </div>
      </div>
    </div>
    """

    # Beat 6: Clean Native Debate / Brand Lockup (Original to @thechronobyte — NOT an IG clone!)
    s5 = f"""
    <div class="sc-layer dev-closer" id="scene-5" style="opacity:0;">
      {_img_or_grad(imgs[5], "sc-bg-cover blur-dim")}
      <div class="dev-closer-inner">
        <div class="dev-closer-kicker">YOUR TAKE</div>
        <div class="dev-closer-q">{html.escape(facts['prompt_q'])}</div>
        <div class="dev-vote-row">
          <div class="dev-vote-pill a" id="s5-va">{html.escape(facts['opt_a'])}</div>
          <div class="dev-vote-pill b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
        </div>
        <div class="dev-brand-lockup">
          <span class="lockup-dot"></span><span>{html.escape(handle)}</span>
        </div>
      </div>
    </div>
    """

    scenes_joined = "\n".join([s0, s1, s2, s3, s4, s5])
    device_shell = (
        build_iphone_pro_html(scenes_joined, time_label="9:41")
        if is_phone
        else build_macbook_pro_html(scenes_joined, date_label=date_label)
    )
    return f'<div class="camera-stage"><div class="camera-rig" id="camera-rig">{device_shell}</div></div>'


# ---------------------------------------------------------------------------
# STAGE 3: SPEED BENCHMARK FILM (Inspired by "17x FASTER" kinetic tech reels!)
# ---------------------------------------------------------------------------
def _build_benchmark_stage_html(facts: dict[str, Any], *, handle: str) -> str:
    imgs = facts["imgs"]
    eyebrow = "UNCONFIRMED LEAK" if facts["is_rumor"] else f"{facts['source'].upper()} · {facts['brand'].upper()}"
    b_rows = "".join(
        f'<div class="bm-step" id="bm-st-{i}">'
        f'  <span class="bm-num">0{i+1}</span><span class="bm-st-txt">{html.escape(txt)}</span>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"])
    )
    return f"""
    <div class="camera-stage">
      <div class="free-camera-rig" id="camera-rig">
        <!-- Beat 1: Giant Kinetic Headline + 3D Tilted Floating Hero Photo -->
        <div class="free-scene" id="scene-0" style="opacity:1;">
          <div class="bm-hero-card" id="bm-hero-card">
            {_img_or_grad(imgs[0], "full-cover", "s0-img")}
            <div class="bm-hero-overlay"></div>
            <div class="bm-hero-badge">{html.escape(eyebrow)}</div>
            <div class="bm-hero-stat-pill" id="s0-pop">{html.escape(facts['stat'])}</div>
          </div>
          <div class="bm-title-below" id="s0-title">{html.escape(facts['banner'])}</div>
        </div>

        <!-- Beat 2: Kinetic Before -> After Delta Slab + Unique Photo #2 -->
        <div class="free-scene" id="scene-1" style="opacity:0;">
          <div class="bm-glass-panel">
            <div class="bm-kicker">{html.escape(facts['setup_label'])}</div>
            <div class="bm-delta-row">
              <span class="bm-old-val">{html.escape(facts['cmp_a_val'])}</span>
              <span class="bm-arrow">→</span>
              <span class="bm-new-val" id="bm-delta-hi">{html.escape(facts['cmp_b_val'])}</span>
            </div>
            <p class="bm-lead-txt">{html.escape(facts['setup_text'])}</p>
            <div class="bm-strip-photo">{_img_or_grad(imgs[1], "full-cover", "s1-img")}</div>
          </div>
        </div>

        <!-- Beat 3: Staggered Glowing Tech Spec Stack + Unique Photo #3 -->
        <div class="free-scene" id="scene-2" style="opacity:0;">
          <div class="bm-glass-panel">
            <div class="bm-kicker">UNDER THE HOOD</div>
            <div class="bm-steps-wrap">{b_rows}</div>
            <div class="bm-strip-photo short">{_img_or_grad(imgs[2], "full-cover", "s2-img")}</div>
          </div>
        </div>

        <!-- Beat 4: Full-Stage Racing Comparison Bars + Giant Glowing Metric -->
        <div class="free-scene" id="scene-3" style="opacity:0;">
          <div class="bm-glass-panel mega">
            <div class="bm-kicker">HEAD-TO-HEAD SCALE</div>
            <div class="bm-mega-num" id="s3-val">{html.escape(facts['stat'])}</div>
            <div class="bm-bar-group">
              <div class="bm-bar-hdr"><span>{html.escape(facts['cmp_a_lbl'])}</span><span>{html.escape(facts['cmp_a_val'])}</span></div>
              <div class="bm-bar-track"><div class="bm-bar-fill dim" id="bm-bf-0"></div></div>
            </div>
            <div class="bm-bar-group">
              <div class="bm-bar-hdr accent"><span>{html.escape(facts['cmp_b_lbl'])}</span><span>{html.escape(facts['cmp_b_val'])}</span></div>
              <div class="bm-bar-track"><div class="bm-bar-fill glow" id="bm-bf-1"></div></div>
            </div>
            <p class="bm-foot">{html.escape(facts['stat_sub'])}</p>
          </div>
        </div>

        <!-- Beat 5: Kinetic Trade-Off Split -->
        <div class="free-scene" id="scene-4" style="opacity:0;">
          <div class="bm-verdict-stack">
            <div class="bm-v-box win" id="s4-p1">
              <div class="bm-kicker">{html.escape(facts['upside_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['upside_txt'])}</div>
              <div class="bm-v-bar"><i class="win" id="s4-m1"></i></div>
            </div>
            <div class="bm-v-box catch" id="s4-p2">
              <div class="bm-kicker amber">{html.escape(facts['catch_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['catch_txt'])}</div>
              <div class="bm-v-bar"><i class="catch" id="s4-m2"></i></div>
            </div>
          </div>
        </div>

        <!-- Beat 6: Clean Kinetic Debate Lockup -->
        <div class="free-scene" id="scene-5" style="opacity:0;">
          <div class="bm-glass-panel closer">
            <div class="bm-kicker">WEIGH IN</div>
            <div class="bm-closer-q">{html.escape(facts['prompt_q'])}</div>
            <div class="bm-vote-grid">
              <div class="dev-vote-pill a" id="s5-va">{html.escape(facts['opt_a'])}</div>
              <div class="dev-vote-pill b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
            </div>
            <div class="dev-brand-lockup"><span class="lockup-dot"></span><span>{html.escape(handle)}</span></div>
          </div>
        </div>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# STAGE 4: SPATIAL ORBIT 3D (Layered 3D Glass Cards Flying in Z-Depth Parallax)
# ---------------------------------------------------------------------------
def _build_spatial_orbit_stage_html(facts: dict[str, Any], *, handle: str) -> str:
    imgs = facts["imgs"]
    chips = "".join(
        f'<div class="sp-orbit-chip ch-{i}" id="sp-chip-{i}">{html.escape(t.upper())}</div>'
        for i, t in enumerate(facts["tags"][:4])
    )
    cards3 = "".join(
        f'<div class="sp-layer-card lc-{i}" id="sp-lc-{i}">'
        f'  <span class="sp-lc-num">0{i+1}</span><span class="sp-lc-txt">{html.escape(txt)}</span>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"])
    )
    return f"""
    <div class="camera-stage">
      <div class="free-camera-rig" id="camera-rig">
        <!-- Beat 1: Central 3D Floating Hero Glass Frame + Orbiting Depth Chips -->
        <div class="free-scene" id="scene-0" style="opacity:1;">
          {chips}
          <div class="sp-main-glass" id="sp-hero-frame">
            {_img_or_grad(imgs[0], "full-cover", "s0-img")}
            <div class="sp-glass-fade"></div>
            <div class="sp-hero-cap">
              <div class="sp-pill-badge">{html.escape(facts['brand'].upper())}</div>
              <div class="sp-hero-txt" id="s0-title">{html.escape(facts['banner'])}</div>
            </div>
          </div>
        </div>

        <!-- Beat 2: Dual 3D Layered Photo + Context Parallax Cards -->
        <div class="free-scene" id="scene-1" style="opacity:0;">
          <div class="sp-back-photo" id="sp-p2-back">{_img_or_grad(imgs[1], "full-cover", "s1-img")}</div>
          <div class="sp-front-card" id="sp-p2-front">
            <div class="bm-kicker">{html.escape(facts['setup_label'])}</div>
            <div class="sp-front-txt">{html.escape(facts['setup_text'])}</div>
          </div>
        </div>

        <!-- Beat 3: Cascading 3D Depth Stack -->
        <div class="free-scene" id="scene-2" style="opacity:0;">
          <div class="sp-stack-wrap">{cards3}</div>
        </div>

        <!-- Beat 4: Floating 3D Holographic Stat Sphere + Orbiting Context -->
        <div class="free-scene" id="scene-3" style="opacity:0;">
          <div class="sp-stat-orb">
            <div class="sp-orb-ring r1" id="sp-r1"></div>
            <div class="sp-orb-ring r2" id="sp-r2"></div>
            <div class="sp-orb-kicker">{html.escape(facts['stat_label'])}</div>
            <div class="sp-orb-num" id="s3-val">{html.escape(facts['stat'])}</div>
            <div class="sp-orb-sub">{html.escape(facts['stat_sub'])}</div>
          </div>
        </div>

        <!-- Beat 5: Angled 3D Split Perspective Cards -->
        <div class="free-scene" id="scene-4" style="opacity:0;">
          <div class="bm-verdict-stack">
            <div class="bm-v-box win tilted-l">
              <div class="bm-kicker">{html.escape(facts['upside_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['upside_txt'])}</div>
              <div class="bm-v-bar"><i class="win" id="s4-m1"></i></div>
            </div>
            <div class="bm-v-box catch tilted-r">
              <div class="bm-kicker amber">{html.escape(facts['catch_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['catch_txt'])}</div>
              <div class="bm-v-bar"><i class="catch" id="s4-m2"></i></div>
            </div>
          </div>
        </div>

        <!-- Beat 6: Spatial Glass Closer -->
        <div class="free-scene" id="scene-5" style="opacity:0;">
          <div class="bm-glass-panel closer">
            <div class="bm-kicker">SOUND OFF</div>
            <div class="bm-closer-q">{html.escape(facts['prompt_q'])}</div>
            <div class="bm-vote-grid">
              <div class="dev-vote-pill a" id="s5-va">{html.escape(facts['opt_a'])}</div>
              <div class="dev-vote-pill b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
            </div>
            <div class="dev-brand-lockup"><span class="lockup-dot"></span><span>{html.escape(handle)}</span></div>
          </div>
        </div>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# STAGE 5: EDITORIAL CINEMA ZOOM (Vox / Documentary Photo + Quote Highlighter)
# ---------------------------------------------------------------------------
def _build_editorial_stage_html(facts: dict[str, Any], *, handle: str) -> str:
    imgs = facts["imgs"]
    rumor_tag = "UNCONFIRMED RUMOR" if facts["is_rumor"] else f"REPORT · {facts['source'].upper()}"
    nodes = "".join(
        f'<div class="ed-node" id="ed-n-{i}">'
        f'  <div class="ed-dot"></div>'
        f'  <div class="ed-node-body"><span class="ed-node-k">POINT 0{i+1}</span><p>{html.escape(txt)}</p></div>'
        f"</div>"
        for i, txt in enumerate(facts["bullets"])
    )
    return f"""
    <div class="camera-stage">
      <div class="ed-camera-rig" id="camera-rig">
        <!-- Beat 1: Full-Bleed Cinema Photo Push-In + Editorial Lower-Third Masthead -->
        <div class="ed-scene" id="scene-0" style="opacity:1;">
          {_img_or_grad(imgs[0], "ed-full-bg", "s0-img")}
          <div class="ed-grad-scrim"></div>
          <div class="ed-lower-box">
            <div class="ed-rule" id="ed-rule-0"></div>
            <div class="ed-kicker">{html.escape(rumor_tag)}</div>
            <div class="ed-headline" id="s0-title">{html.escape(facts['banner'])}</div>
          </div>
        </div>

        <!-- Beat 2: Animated Article Excerpt Card with Glowing Marker Highlighter Sweep! -->
        <div class="ed-scene" id="scene-1" style="opacity:0;">
          {_img_or_grad(imgs[1], "ed-full-bg dark-blur", "s1-img")}
          <div class="ed-paper-cutout" id="ed-paper">
            <div class="ed-paper-src">{html.escape(facts['source'].upper())} · VERIFIED BRIEF</div>
            <p class="ed-paper-quote">
              <span class="ed-hi-wrap"><span class="ed-hi-sweep" id="ed-hi-sweep"></span><span class="ed-hi-txt">{html.escape(facts['setup_text'])}</span></span>
            </p>
          </div>
        </div>

        <!-- Beat 3: Documentary Vertical Timeline Line + Staggered Fact Nodes -->
        <div class="ed-scene" id="scene-2" style="opacity:0;">
          {_img_or_grad(imgs[2], "ed-full-bg dark-blur", "s2-img")}
          <div class="ed-timeline-card">
            <div class="ed-kicker">KEY FINDINGS</div>
            <div class="ed-tl-wrap">
              <div class="ed-tl-spine" id="ed-spine"></div>
              {nodes}
            </div>
          </div>
        </div>

        <!-- Beat 4: Editorial Giant Pull-Stat over Darkened Photo -->
        <div class="ed-scene" id="scene-3" style="opacity:0;">
          {_img_or_grad(imgs[3], "ed-full-bg dark-blur", "s3-img")}
          <div class="ed-stat-frame">
            <div class="ed-kicker">{html.escape(facts['stat_label'])}</div>
            <div class="ed-big-stat" id="s3-val">{html.escape(facts['stat'])}</div>
            <p class="ed-stat-sub">{html.escape(facts['stat_sub'])}</p>
          </div>
        </div>

        <!-- Beat 5: Balanced Two-Column Editorial Assessment -->
        <div class="ed-scene" id="scene-4" style="opacity:0;">
          {_img_or_grad(imgs[4], "ed-full-bg dark-blur", "s4-img")}
          <div class="ed-verdict-wrap">
            <div class="bm-v-box win">
              <div class="bm-kicker">{html.escape(facts['upside_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['upside_txt'])}</div>
              <div class="bm-v-bar"><i class="win" id="s4-m1"></i></div>
            </div>
            <div class="bm-v-box catch">
              <div class="bm-kicker amber">{html.escape(facts['catch_lbl'])}</div>
              <div class="bm-v-txt">{html.escape(facts['catch_txt'])}</div>
              <div class="bm-v-bar"><i class="catch" id="s4-m2"></i></div>
            </div>
          </div>
        </div>

        <!-- Beat 6: Clean Editorial Sign-Off & Vote -->
        <div class="ed-scene" id="scene-5" style="opacity:0;">
          {_img_or_grad(imgs[5], "ed-full-bg dark-blur")}
          <div class="ed-closer-wrap">
            <div class="ed-kicker">JOIN THE CONVERSATION</div>
            <div class="bm-closer-q">{html.escape(facts['prompt_q'])}</div>
            <div class="bm-vote-grid">
              <div class="dev-vote-pill a" id="s5-va">{html.escape(facts['opt_a'])}</div>
              <div class="dev-vote-pill b" id="s5-vb">{html.escape(facts['opt_b'])}</div>
            </div>
            <div class="dev-brand-lockup"><span class="lockup-dot"></span><span>{html.escape(handle)}</span></div>
          </div>
        </div>
      </div>
    </div>
    """


def build_hyperframes_project(
    project_dir: Path,
    *,
    topic: dict,
    reel_script: dict[str, Any],
    palette: dict,
    beat_windows: list[tuple[float, float]],
    word_timings: list[dict[str, Any]],
    total_duration: float,
    beat_image_files: list[str | None],
    studio_dir: Path | None = None,
    handle: str = "@thechronobyte",
    allow_remote_fonts: bool = True,
) -> Path:
    """Write a complete self-contained HyperFrames multi-style 3D cinema Reel project."""
    project_dir.mkdir(parents=True, exist_ok=True)
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is not None:
        gsap_src = studio / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        if gsap_src.is_file():
            shutil.copy2(gsap_src, project_dir / "gsap.min.js")

    tokens = derive_css_tokens(palette, "pubity_flash")
    style = pick_cinema_style(topic, reel_script)
    beats = list(reel_script.get("beats") or [])[: len(beat_windows)]
    facts = _story_facts(topic, beats, beat_image_files)

    pub_dt = topic.get("published")
    date_label = pub_dt.strftime("%a %b %d  9:41 AM") if isinstance(pub_dt, datetime) else "Fri Dec 19  9:41 AM"

    if style == "keynote_3d_device":
        stage_html = _build_device_stage_html(facts, is_phone=False, handle=handle, date_label=date_label)
        rig_pos_css = "top: 560px; left: 50px;"
    elif style == "mobile_spotlight_3d":
        stage_html = _build_device_stage_html(facts, is_phone=True, handle=handle, date_label=date_label)
        rig_pos_css = "top: 470px; left: 275px;"
    elif style == "speed_benchmark_film":
        stage_html = _build_benchmark_stage_html(facts, handle=handle)
        rig_pos_css = "top: 465px; left: 68px; width: 944px; height: 1060px;"
    elif style == "spatial_orbit_3d":
        stage_html = _build_spatial_orbit_stage_html(facts, handle=handle)
        rig_pos_css = "top: 465px; left: 68px; width: 944px; height: 1060px;"
    else:
        stage_html = _build_editorial_stage_html(facts, handle=handle)
        rig_pos_css = "inset: 0;"

    cap_phrases = _group_kinetic_caption_phrases(word_timings, total_duration, beat_windows=beat_windows)
    captions_html = _render_captions_html(cap_phrases, style)

    beat_times = [
        {"idx": i, "start": round(float(s), 3), "end": round(float(e), 3)}
        for i, (s, e) in enumerate(beat_windows)
    ]

    payload = {
        "duration": round(float(total_duration), 3),
        "style": style,
        "beats": beat_times,
        "captions": cap_phrases,
        "pop": tokens["pop"],
        "onPop": tokens["on_pop"],
        "cmpAPct": facts["cmp_a_pct"] / 100.0,
        "cmpBPct": facts["cmp_b_pct"] / 100.0,
    }
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    font_link = f'<link rel="stylesheet" href="{GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={REEL_WIDTH}, initial-scale=1" />
{font_link}
<style>
  :root {{
    --pop: {tokens['pop']};
    --pop-rgb: {tokens['pop_rgb']};
    --on-pop: {tokens['on_pop']};
    --wash-rgb: {tokens['wash_rgb']};
    --figma-blue: #3b82f6;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    overflow: hidden;
    background: #06070b;
    color: #ffffff;
    font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  #root {{
    position: relative;
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 48%, #10131d 0%, #07080d 55%, #040508 100%);
  }}

  /* Studio Architectural Arc Rings + Story-Tinted Volumetric Backlight */
  .studio-arcs {{ position: absolute; inset: 0; pointer-events: none; z-index: 1; }}
  .studio-glow {{
    position: absolute; top: 440px; left: 80px; width: 920px; height: 820px; border-radius: 50%;
    background: radial-gradient(circle, rgba(var(--pop-rgb), 0.22) 0%, rgba(var(--wash-rgb), 0.09) 44%, transparent 72%);
    z-index: 2; pointer-events: none;
  }}

  /* Top-Floating Mixed-Weight Captions (Figma Handles / Glow / Editorial Mark) */
  .top-captions {{
    position: absolute;
    top: 215px; left: 64px; right: 64px; height: 220px;
    z-index: 95; pointer-events: none;
  }}
  .cap-phrase {{
    position: absolute; inset: 0;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
    opacity: 0;
  }}
  .cap-line {{ display: flex; align-items: center; justify-content: center; flex-wrap: nowrap; gap: 16px; }}
  .cap-w {{
    display: inline-flex; align-items: center;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: inherit; line-height: 1.08; letter-spacing: -0.028em; white-space: nowrap;
  }}
  .cap-dim {{ font-weight: 500; color: #788090; }}
  .cap-bold {{ font-weight: 800; color: #ffffff; text-shadow: 0 8px 28px rgba(0, 0, 0, 0.78); }}
  .cap-box {{
    position: relative; font-weight: 800; color: #ffffff;
    padding: 3px 16px 6px 16px;
    border: 2.5px solid var(--figma-blue);
    background: rgba(59, 130, 246, 0.12);
    box-shadow: 0 0 28px rgba(59, 130, 246, 0.28);
  }}
  .fig-handle {{
    position: absolute; width: 14px; height: 14px; border-radius: 50%;
    background: var(--figma-blue); border: 2.5px solid #ffffff;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.65);
  }}
  .fig-handle.tl {{ top: -8px; left: -8px; }}
  .fig-handle.br {{ bottom: -8px; right: -8px; }}
  .cap-accent-glow {{
    font-weight: 900; color: var(--pop);
    text-shadow: 0 0 32px rgba(var(--pop-rgb), 0.65), 0 8px 24px rgba(0, 0, 0, 0.8);
  }}
  .cap-ed-mark {{
    font-weight: 800; color: var(--on-pop);
    background: var(--pop); padding: 2px 14px 5px 14px; border-radius: 6px;
  }}

  /* 3D Camera Containers */
  .camera-stage {{ position: absolute; inset: 0; perspective: 1800px; z-index: 15; }}
  .camera-rig, .free-camera-rig, .ed-camera-rig {{
    position: absolute; {rig_pos_css}
    transform-origin: center center;
    transform-style: preserve-3d;
    will-change: transform;
  }}

  {DEVICE_MOCKUP_CSS}

  /* Shared Utilities */
  .full-cover {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .sc-bg-cover {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }}
  .dim-photo {{ filter: brightness(0.64) contrast(1.06); }}
  .blur-dim {{ filter: blur(18px) brightness(0.32); transform: scale(1.08); }}
  .grad-fallback {{ background: radial-gradient(circle at 35% 35%, rgba(var(--pop-rgb), 0.45), #0d111a 74%); }}
  .tl-dots {{ display: inline-flex; gap: 6px; }}
  .tl-dots i {{ width: 9px; height: 9px; border-radius: 50%; display: block; }}
  .tl-dots i.r {{ background: #ff5f56; }}
  .tl-dots i.y {{ background: #ffbd2e; }}
  .tl-dots i.g {{ background: #27c93f; }}
  .sc-layer {{ position: absolute; inset: 0; overflow: hidden; }}
  .sc-vignette {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(6,8,14,0.65), rgba(6,8,14,0.22) 45%, rgba(6,8,14,0.86)); }}

  /* ===== STYLE 1 & 2: 3D DEVICE SCENES ===== */
  .dev-hero-inner {{
    position: relative; z-index: 5; width: 100%; height: 100%;
    padding: 46px 36px 26px 36px;
    display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center;
  }}
  .dev-eyebrow {{ font-size: 13px; font-weight: 800; letter-spacing: 0.18em; color: var(--pop); margin-bottom: 10px; }}
  .dev-hero-h {{
    font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 900; line-height: 1.08;
    color: #ffffff; text-shadow: 0 10px 32px rgba(0, 0, 0, 0.85); max-width: 720px;
  }}
  .dev-pop-chip {{
    position: absolute; top: 53%; left: 50%; transform: translate(-50%, -50%) scale(0.3); opacity: 0;
    z-index: 14; padding: 18px 28px; border-radius: 28px;
    background: linear-gradient(145deg, #ffffff 0%, #eaf0fa 100%);
    box-shadow: 0 28px 68px rgba(0,0,0,0.75), 0 0 56px rgba(var(--pop-rgb), 0.5);
    display: flex; align-items: center; gap: 16px; color: #0c101a; white-space: nowrap;
  }}
  .dev-pop-mono {{
    width: 66px; height: 66px; border-radius: 18px; background: linear-gradient(135deg, #101628, var(--pop));
    color: #ffffff; font-size: 26px; font-weight: 900; display: flex; align-items: center; justify-content: center;
  }}
  .dev-pop-stat {{ font-family: 'Space Grotesk', sans-serif; font-size: 42px; font-weight: 900; letter-spacing: -0.03em; }}

  .dev-os-bg {{ background: linear-gradient(175deg, #0d1322 0%, #161d2e 55%, #0c101a 100%); padding: 42px 24px 24px 24px; }}
  .dev-split-grid {{ display: flex; gap: 16px; height: 100%; align-items: center; }}
  .dev-glass-win {{
    flex: 1.25; height: 420px; border-radius: 14px; background: rgba(255,255,255,0.96); color: #111521;
    box-shadow: 0 22px 54px rgba(0,0,0,0.45); overflow: hidden; display: flex; flex-direction: column;
  }}
  .dev-win-bar {{
    height: 30px; padding: 0 12px; background: #f1f3f8; border-bottom: 1px solid rgba(0,0,0,0.07);
    display: flex; align-items: center; gap: 10px; font-size: 11px; font-weight: 700; color: #475569;
  }}
  .dev-win-pad {{ flex: 1; padding: 24px; display: flex; flex-direction: column; justify-content: center; gap: 14px; }}
  .dev-tag {{ font-size: 11px; font-weight: 800; letter-spacing: 0.14em; color: #2563eb; text-transform: uppercase; }}
  .dev-body-lg {{ font-size: 22px; font-weight: 800; line-height: 1.26; color: #0f172a; }}
  .dev-live-pill {{
    margin-top: 6px; padding: 8px 14px; border-radius: 99px; width: fit-content;
    background: #eff6ff; color: #1d4ed8; font-size: 12px; font-weight: 700;
    display: inline-flex; align-items: center; gap: 8px;
  }}
  .live-dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--pop); }}
  .dev-photo-win {{ flex: 0.95; height: 420px; border-radius: 14px; overflow: hidden; border: 1px solid rgba(255,255,255,0.16); }}

  .dev-dark-app {{ background: #0d1017; padding: 36px 22px 20px 22px; display: flex; flex-direction: column; gap: 16px; }}
  .dev-app-hdr {{ display: flex; align-items: center; gap: 12px; padding-bottom: 10px; border-bottom: 1px solid rgba(255,255,255,0.10); }}
  .dev-app-title {{ font-size: 13px; font-weight: 700; color: #cbd5e1; }}
  .dev-live-badge {{ margin-left: auto; padding: 3px 10px; border-radius: 99px; background: rgba(var(--pop-rgb), 0.22); color: var(--pop); font-size: 10px; font-weight: 800; }}
  .dev-app-body {{ flex: 1; display: flex; gap: 16px; align-items: stretch; }}
  .dev-steps-col {{ flex: 1.3; display: flex; flex-direction: column; justify-content: center; gap: 10px; }}
  .dev-step-row {{
    padding: 13px 15px; border-radius: 11px; background: #151924; border: 1px solid rgba(255,255,255,0.09);
    display: flex; align-items: center; gap: 12px;
  }}
  .dev-step-num {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 800; color: var(--pop); }}
  .dev-step-txt {{ font-size: 14.5px; font-weight: 700; line-height: 1.28; color: #f8fafc; }}
  .dev-tags-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }}
  .dev-topic-pill {{ padding: 4px 10px; border-radius: 99px; background: rgba(59,130,246,0.16); color: #60a5fa; font-size: 11px; font-weight: 700; }}
  .dev-side-thumb {{ flex: 0.85; border-radius: 12px; overflow: hidden; border: 1px solid rgba(255,255,255,0.10); }}

  .dev-pricing {{ background: #0c0d11; padding: 42px 34px 24px 34px; display: flex; flex-direction: column; justify-content: center; gap: 18px; }}
  .dev-pr-hdr {{ text-align: center; }}
  .dev-pr-kicker {{ display: block; font-size: 12px; font-weight: 800; letter-spacing: 0.16em; color: var(--pop); margin-bottom: 4px; }}
  .dev-pr-sub {{ font-size: 13px; color: #94a3b8; }}
  .dev-pr-grid {{ display: grid; grid-template-columns: 0.9fr 1.15fr; gap: 18px; }}
  .dev-pr-card {{ background: #141720; border: 1px solid rgba(255,255,255,0.10); border-radius: 14px; padding: 22px; }}
  .dev-pr-card.featured {{ background: #181c28; border-color: rgba(var(--pop-rgb), 0.65); box-shadow: 0 20px 54px rgba(0,0,0,0.6); }}
  .dev-pr-tier {{ font-size: 14px; font-weight: 700; color: #94a3b8; margin-bottom: 8px; }}
  .dev-pr-tier.accent {{ color: var(--pop); }}
  .dev-pr-val {{ font-family: 'Space Grotesk', sans-serif; font-size: 48px; font-weight: 900; letter-spacing: -0.03em; color: #ffffff; margin-bottom: 14px; }}
  .dev-pr-val.muted {{ color: #cbd5e1; font-size: 38px; }}
  .dev-pr-bar {{ width: 100%; height: 10px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; margin-bottom: 12px; }}
  .dev-pr-bar i {{ display: block; height: 100%; background: rgba(255,255,255,0.42); border-radius: 99px; }}
  .dev-pr-bar.accent i {{ width: 100%; background: var(--pop); transform-origin: left center; transform: scaleX(0); }}
  .dev-pr-note {{ font-size: 12px; color: #cbd5e1; line-height: 1.35; }}
  .dev-spotlight-mask {{ position: absolute; inset: 0; opacity: 0; pointer-events: none; background: radial-gradient(circle at 68% 55%, transparent 25%, rgba(4,5,8,0.74) 76%); }}

  .dev-verdict-grid {{ flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: center; }}
  .dev-v-card {{ padding: 22px; border-radius: 14px; background: #151924; border: 1px solid rgba(255,255,255,0.10); }}
  .dev-v-card.win {{ border-color: rgba(var(--pop-rgb), 0.6); background: rgba(var(--pop-rgb), 0.10); }}
  .dev-v-lbl {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 800; letter-spacing: 0.10em; margin-bottom: 10px; }}
  .dev-v-lbl.win {{ color: var(--pop); }}
  .dev-v-lbl.catch {{ color: #fb923c; }}
  .dev-v-txt {{ font-size: 17px; font-weight: 700; line-height: 1.32; color: #ffffff; margin-bottom: 14px; }}
  .dev-v-meter {{ width: 100%; height: 8px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; }}
  .dev-v-meter i {{ display: block; width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 99px; }}
  .dev-v-meter i.win {{ background: var(--pop); }}
  .dev-v-meter i.catch {{ background: #fb923c; }}

  .dev-closer-inner {{
    position: relative; z-index: 5; width: 100%; height: 100%; padding: 36px;
    display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; gap: 18px;
  }}
  .dev-closer-kicker {{ font-size: 12px; font-weight: 800; letter-spacing: 0.18em; color: var(--pop); }}
  .dev-closer-q {{ font-family: 'Space Grotesk', sans-serif; font-size: 32px; font-weight: 900; line-height: 1.15; max-width: 680px; }}
  .dev-vote-row {{ display: flex; gap: 14px; }}
  .dev-vote-pill {{ padding: 16px 28px; border-radius: 14px; font-family: 'Space Grotesk', sans-serif; font-size: 22px; font-weight: 800; }}
  .dev-vote-pill.a {{ background: var(--pop); color: var(--on-pop); }}
  .dev-vote-pill.b {{ background: rgba(255,255,255,0.12); color: #ffffff; border: 1.5px solid rgba(255,255,255,0.28); }}
  .dev-brand-lockup {{
    margin-top: 8px; display: inline-flex; align-items: center; gap: 8px;
    font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 700; color: rgba(255,255,255,0.82);
  }}
  .lockup-dot {{ width: 9px; height: 9px; border-radius: 50%; background: var(--pop); box-shadow: 0 0 12px var(--pop); }}

  /* iPhone Responsive Overrides */
  .iphone-screen-stage .dev-hero-h {{ font-size: 30px; }}
  .iphone-screen-stage .dev-pop-chip {{ padding: 14px 20px; border-radius: 22px; gap: 12px; }}
  .iphone-screen-stage .dev-pop-mono {{ width: 48px; height: 48px; border-radius: 14px; font-size: 20px; }}
  .iphone-screen-stage .dev-pop-stat {{ font-size: 28px; }}
  .iphone-screen-stage .dev-os-bg {{ padding: 62px 18px 24px 18px; }}
  .iphone-screen-stage .dev-split-grid, .iphone-screen-stage .dev-app-body {{ flex-direction: column; }}
  .iphone-screen-stage .dev-glass-win, .iphone-screen-stage .dev-photo-win {{ width: 100%; flex: none; height: 360px; }}
  .iphone-screen-stage .dev-pr-grid, .iphone-screen-stage .dev-verdict-grid {{ grid-template-columns: 1fr; }}
  .iphone-screen-stage .dev-vote-row {{ flex-direction: column; width: 100%; }}

  /* ===== STYLE 3: SPEED BENCHMARK FILM ===== */
  .free-scene {{
    position: absolute; inset: 0;
    display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 24px;
  }}
  .bm-hero-card {{
    position: relative; width: 920px; height: 590px; border-radius: 28px; overflow: hidden;
    border: 2px solid rgba(var(--pop-rgb), 0.55);
    box-shadow: 0 40px 100px rgba(0, 0, 0, 0.82), 0 0 80px rgba(var(--pop-rgb), 0.22);
  }}
  .bm-hero-overlay {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,0.28), transparent 45%, rgba(0,0,0,0.82)); }}
  .bm-hero-badge {{
    position: absolute; top: 24px; left: 24px; padding: 10px 20px; border-radius: 99px;
    background: rgba(8,10,16,0.82); border: 1.5px solid rgba(255,255,255,0.22);
    font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; letter-spacing: 0.12em;
  }}
  .bm-hero-stat-pill {{
    position: absolute; bottom: 26px; right: 26px; padding: 14px 28px; border-radius: 18px;
    background: var(--pop); color: var(--on-pop);
    font-family: 'Space Grotesk', sans-serif; font-size: 46px; font-weight: 900;
    box-shadow: 0 14px 40px rgba(var(--pop-rgb), 0.55);
  }}
  .bm-title-below {{
    font-family: 'Space Grotesk', sans-serif; font-size: 46px; font-weight: 900; line-height: 1.1;
    text-align: center; max-width: 900px; text-shadow: 0 12px 32px rgba(0, 0, 0, 0.85);
  }}
  .bm-glass-panel {{
    width: 920px; padding: 40px 42px; border-radius: 28px;
    background: linear-gradient(155deg, rgba(20, 24, 36, 0.94), rgba(10, 12, 19, 0.96));
    border: 1.5px solid rgba(255, 255, 255, 0.14);
    box-shadow: 0 38px 95px rgba(0, 0, 0, 0.8);
    display: flex; flex-direction: column; gap: 22px;
  }}
  .bm-glass-panel.closer {{ align-items: center; text-align: center; padding: 54px 42px; gap: 28px; }}
  .bm-kicker {{ font-family: 'JetBrains Mono', monospace; font-size: 17px; font-weight: 800; letter-spacing: 0.16em; color: var(--pop); }}
  .bm-kicker.amber {{ color: #fb923c; }}
  .bm-delta-row {{ display: flex; align-items: center; gap: 22px; font-family: 'Space Grotesk', sans-serif; font-weight: 900; }}
  .bm-old-val {{ font-size: 56px; color: #64748b; text-decoration: line-through; }}
  .bm-arrow {{ font-size: 44px; color: var(--pop); }}
  .bm-new-val {{ font-size: 76px; color: #ffffff; text-shadow: 0 0 38px rgba(var(--pop-rgb), 0.65); }}
  .bm-lead-txt {{ font-size: 30px; font-weight: 700; line-height: 1.28; color: #e2e8f0; }}
  .bm-strip-photo {{ width: 100%; height: 290px; border-radius: 18px; overflow: hidden; border: 1px solid rgba(255,255,255,0.14); }}
  .bm-strip-photo.short {{ height: 230px; }}
  .bm-steps-wrap {{ display: flex; flex-direction: column; gap: 16px; }}
  .bm-step {{
    padding: 20px 24px; border-radius: 16px; background: rgba(255,255,255,0.05);
    border: 1px solid rgba(var(--pop-rgb), 0.34); display: flex; align-items: center; gap: 18px;
  }}
  .bm-num {{ font-family: 'JetBrains Mono', monospace; font-size: 22px; font-weight: 900; color: var(--pop); }}
  .bm-st-txt {{ font-size: 27px; font-weight: 700; line-height: 1.26; color: #ffffff; }}
  .bm-mega-num {{
    font-family: 'Space Grotesk', sans-serif; font-size: 118px; font-weight: 900; line-height: 0.98;
    color: var(--pop); text-shadow: 0 0 48px rgba(var(--pop-rgb), 0.55);
  }}
  .bm-bar-group {{ display: flex; flex-direction: column; gap: 10px; }}
  .bm-bar-hdr {{ display: flex; justify-content: space-between; font-size: 24px; font-weight: 800; color: #94a3b8; }}
  .bm-bar-hdr.accent {{ color: #ffffff; }}
  .bm-bar-track {{ width: 100%; height: 34px; border-radius: 12px; background: rgba(255,255,255,0.10); overflow: hidden; }}
  .bm-bar-fill {{ width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 12px; }}
  .bm-bar-fill.dim {{ background: rgba(255,255,255,0.34); }}
  .bm-bar-fill.glow {{ background: linear-gradient(90deg, var(--pop), #60a5fa); box-shadow: 0 0 28px rgba(var(--pop-rgb), 0.6); }}
  .bm-foot {{ font-size: 26px; line-height: 1.32; color: #cbd5e1; }}
  .bm-verdict-stack {{ width: 920px; display: flex; flex-direction: column; gap: 24px; }}
  .bm-v-box {{
    padding: 34px 36px; border-radius: 24px; background: rgba(15, 19, 30, 0.94);
    border: 1.5px solid rgba(255,255,255,0.14); display: flex; flex-direction: column; gap: 16px;
  }}
  .bm-v-box.win {{ border-color: rgba(var(--pop-rgb), 0.65); }}
  .bm-v-box.tilted-l {{ transform: rotate(-1.6deg); }}
  .bm-v-box.tilted-r {{ transform: rotate(1.6deg); }}
  .bm-v-txt {{ font-size: 31px; font-weight: 800; line-height: 1.26; color: #ffffff; }}
  .bm-v-bar {{ width: 100%; height: 12px; border-radius: 99px; background: rgba(255,255,255,0.12); overflow: hidden; }}
  .bm-v-bar i {{ display: block; width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 99px; }}
  .bm-v-bar i.win {{ background: var(--pop); }}
  .bm-v-bar i.catch {{ background: #fb923c; }}
  .bm-closer-q {{ font-family: 'Space Grotesk', sans-serif; font-size: 46px; font-weight: 900; line-height: 1.12; }}
  .bm-vote-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; width: 100%; }}

  /* ===== STYLE 4: SPATIAL ORBIT 3D ===== */
  .sp-main-glass {{
    position: relative; width: 840px; height: 680px; border-radius: 34px; overflow: hidden;
    border: 2px solid rgba(255,255,255,0.22);
    box-shadow: 0 46px 120px rgba(0, 0, 0, 0.85), 0 0 90px rgba(var(--pop-rgb), 0.25);
  }}
  .sp-glass-fade {{ position: absolute; inset: 0; background: linear-gradient(180deg, transparent 35%, rgba(6,8,14,0.92) 95%); }}
  .sp-hero-cap {{ position: absolute; bottom: 32px; left: 32px; right: 32px; }}
  .sp-pill-badge {{
    display: inline-block; padding: 8px 18px; border-radius: 99px; background: var(--pop); color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 900; margin-bottom: 14px;
  }}
  .sp-hero-txt {{ font-family: 'Space Grotesk', sans-serif; font-size: 44px; font-weight: 900; line-height: 1.1; }}
  .sp-orbit-chip {{
    position: absolute; z-index: 25; padding: 12px 22px; border-radius: 16px;
    background: rgba(16, 20, 32, 0.90); border: 1.5px solid rgba(var(--pop-rgb), 0.65);
    font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 800; color: #ffffff;
    box-shadow: 0 18px 44px rgba(0, 0, 0, 0.65);
  }}
  .sp-orbit-chip.ch-0 {{ top: 75px; left: 12px; }}
  .sp-orbit-chip.ch-1 {{ top: 115px; right: 12px; }}
  .sp-orbit-chip.ch-2 {{ bottom: 105px; left: 22px; }}
  .sp-orbit-chip.ch-3 {{ bottom: 80px; right: 20px; }}
  .sp-back-photo {{
    width: 840px; height: 500px; border-radius: 28px; overflow: hidden;
    border: 1.5px solid rgba(255,255,255,0.18); box-shadow: 0 36px 90px rgba(0,0,0,0.75);
  }}
  .sp-front-card {{
    width: 860px; margin-top: -70px; z-index: 10; padding: 34px 36px; border-radius: 24px;
    background: rgba(14, 18, 28, 0.96); border: 1.5px solid rgba(var(--pop-rgb), 0.65);
    box-shadow: 0 32px 80px rgba(0, 0, 0, 0.85); display: flex; flex-direction: column; gap: 12px;
  }}
  .sp-front-txt {{ font-size: 32px; font-weight: 800; line-height: 1.24; }}
  .sp-stack-wrap {{ width: 900px; display: flex; flex-direction: column; gap: 24px; }}
  .sp-layer-card {{
    padding: 32px 34px; border-radius: 24px; background: rgba(16, 20, 32, 0.94);
    border: 1.5px solid rgba(var(--pop-rgb), 0.55); box-shadow: 0 28px 70px rgba(0,0,0,0.72);
    display: flex; align-items: center; gap: 22px;
  }}
  .sp-layer-card.lc-0 {{ transform: translateX(-18px) rotate(-1.4deg); }}
  .sp-layer-card.lc-1 {{ transform: translateX(18px) rotate(1.2deg); }}
  .sp-layer-card.lc-2 {{ transform: translateX(-12px) rotate(-0.8deg); }}
  .sp-lc-num {{
    width: 62px; height: 62px; flex: 0 0 62px; border-radius: 16px; background: var(--pop); color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 900;
    display: flex; align-items: center; justify-content: center;
  }}
  .sp-lc-txt {{ font-size: 29px; font-weight: 800; line-height: 1.24; }}
  .sp-stat-orb {{
    position: relative; width: 880px; padding: 66px 46px; border-radius: 36px; text-align: center;
    background: radial-gradient(circle at 50% 45%, rgba(var(--pop-rgb), 0.24), rgba(11, 14, 22, 0.96) 70%);
    border: 1.5px solid rgba(var(--pop-rgb), 0.55);
    display: flex; flex-direction: column; align-items: center; gap: 18px; overflow: hidden;
  }}
  .sp-orb-ring {{
    position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
    border-radius: 50%; border: 2px solid rgba(var(--pop-rgb), 0.35); pointer-events: none;
  }}
  .sp-orb-ring.r1 {{ width: 380px; height: 380px; }}
  .sp-orb-ring.r2 {{ width: 580px; height: 580px; border-style: dashed; }}
  .sp-orb-kicker {{ font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 800; letter-spacing: 0.16em; color: var(--pop); }}
  .sp-orb-num {{ font-family: 'Space Grotesk', sans-serif; font-size: 126px; font-weight: 900; line-height: 0.98; color: #ffffff; text-shadow: 0 0 46px rgba(var(--pop-rgb), 0.65); }}
  .sp-orb-sub {{ font-size: 28px; line-height: 1.32; color: #e2e8f0; max-width: 720px; }}

  /* ===== STYLE 5: EDITORIAL CINEMA ZOOM ===== */
  .ed-scene {{ position: absolute; inset: 0; overflow: hidden; }}
  .ed-full-bg {{ position: absolute; inset: -30px; width: calc(100% + 60px); height: calc(100% + 60px); object-fit: cover; filter: brightness(0.62) contrast(1.06); }}
  .ed-full-bg.dark-blur {{ filter: blur(18px) brightness(0.28) saturate(1.1); }}
  .ed-grad-scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(6,8,14,0.88) 0%, rgba(6,8,14,0.18) 38%, rgba(6,8,14,0.94) 86%); }}
  .ed-lower-box {{ position: absolute; bottom: 380px; left: 74px; right: 112px; }}
  .ed-rule {{ width: 96px; height: 7px; border-radius: 4px; background: var(--pop); margin-bottom: 18px; transform-origin: left center; }}
  .ed-kicker {{ font-family: 'JetBrains Mono', monospace; font-size: 18px; font-weight: 800; letter-spacing: 0.16em; color: var(--pop); margin-bottom: 14px; }}
  .ed-headline {{ font-family: 'Playfair Display', Georgia, serif; font-size: 62px; font-weight: 900; line-height: 1.1; color: #ffffff; text-shadow: 0 12px 34px rgba(0,0,0,0.85); }}
  .ed-paper-cutout {{
    position: absolute; top: 580px; left: 72px; right: 108px; padding: 44px 42px;
    border-radius: 18px; background: #f6f4ee; color: #0e1118;
    box-shadow: 0 36px 90px rgba(0, 0, 0, 0.85), 12px 12px 0 var(--pop);
  }}
  .ed-paper-src {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; font-weight: 800; letter-spacing: 0.14em; color: #475569; margin-bottom: 18px; }}
  .ed-paper-quote {{ font-family: 'Playfair Display', Georgia, serif; font-size: 38px; font-weight: 800; line-height: 1.32; color: #0b0d14; }}
  .ed-hi-wrap {{ position: relative; display: inline; }}
  .ed-hi-sweep {{
    position: absolute; inset: 4px -6px; background: rgba(var(--pop-rgb), 0.34);
    transform-origin: left center; transform: scaleX(0); z-index: 0; border-radius: 4px;
  }}
  .ed-hi-txt {{ position: relative; z-index: 1; }}
  .ed-timeline-card, .ed-stat-frame, .ed-verdict-wrap, .ed-closer-wrap {{
    position: absolute; top: 530px; left: 72px; right: 108px;
  }}
  .ed-tl-wrap {{ position: relative; padding-left: 34px; display: flex; flex-direction: column; gap: 26px; margin-top: 12px; }}
  .ed-tl-spine {{ position: absolute; left: 9px; top: 8px; bottom: 8px; width: 4px; background: var(--pop); transform-origin: top center; transform: scaleY(0); }}
  .ed-node {{ position: relative; padding: 24px 28px; border-radius: 16px; background: rgba(12, 15, 24, 0.90); border: 1px solid rgba(255,255,255,0.16); }}
  .ed-dot {{ position: absolute; left: -33px; top: 32px; width: 16px; height: 16px; border-radius: 50%; background: var(--pop); box-shadow: 0 0 16px var(--pop); }}
  .ed-node-k {{ font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 800; color: var(--pop); display: block; margin-bottom: 6px; }}
  .ed-node-body p {{ font-size: 27px; font-weight: 700; line-height: 1.28; color: #ffffff; }}
  .ed-stat-frame {{ text-align: left; padding: 48px 42px; border-radius: 22px; background: rgba(10,13,20,0.86); border-left: 8px solid var(--pop); }}
  .ed-big-stat {{ font-family: 'Playfair Display', Georgia, serif; font-size: 120px; font-weight: 900; line-height: 1.02; color: var(--pop); margin: 8px 0 16px 0; }}
  .ed-stat-sub {{ font-size: 30px; line-height: 1.32; color: #f1f5f9; }}
  .ed-verdict-wrap {{ display: flex; flex-direction: column; gap: 22px; }}
  .ed-closer-wrap {{
    padding: 48px 40px; border-radius: 24px; background: rgba(10,13,20,0.90);
    border: 1.5px solid rgba(255,255,255,0.16); text-align: center;
    display: flex; flex-direction: column; align-items: center; gap: 24px;
  }}
</style>
</head>
<body>
<div id="root" data-composition-id="root" data-width="{REEL_WIDTH}" data-height="{REEL_HEIGHT}" data-start="0" data-duration="{total_duration:.3f}" data-fps="30">
  <!-- Obsidian Studio Architectural Arc Rings -->
  <svg class="studio-arcs" viewBox="0 0 1080 1920" width="1080" height="1920" xmlns="http://www.w3.org/2000/svg">
    <circle id="studio-ring-1" cx="920" cy="140" r="880" fill="none" stroke="rgba(255,255,255,0.055)" stroke-width="14"/>
    <circle id="studio-ring-2" cx="120" cy="1760" r="760" fill="none" stroke="rgba(255,255,255,0.045)" stroke-width="12"/>
  </svg>
  <div class="studio-glow"></div>

  <!-- Signature Top-Floating Mixed-Weight Captions -->
  <div class="top-captions" id="top-captions">
    {captions_html}
  </div>

  <!-- Story-Matched 3D Motion-Graphics Stage -->
  {stage_html}
</div>

<script src="./gsap.min.js"></script>
<script>
(function() {{
  const CFG = {safe_json};
  const tl = gsap.timeline({{ paused: true }});
  const totalDur = CFG.duration;
  const style = CFG.style;
  const isDevice = (style === "keynote_3d_device" || style === "mobile_spotlight_3d");
  const isPhone = (style === "mobile_spotlight_3d");

  // 1) Slow architectural studio arc rotation across entire Reel
  tl.fromTo("#studio-ring-1", {{ rotation: 0, svgOrigin: "920 140" }}, {{ rotation: 16, svgOrigin: "920 140", duration: totalDur, ease: "none" }}, 0);
  tl.fromTo("#studio-ring-2", {{ rotation: 0, svgOrigin: "120 1760" }}, {{ rotation: -14, svgOrigin: "120 1760", duration: totalDur, ease: "none" }}, 0);

  function cursorClick(atT, x, y, useOrb) {{
    if (!isDevice) return;
    tl.to("#cursor-layer", {{ opacity: 1, x: x, y: y, duration: 0.52, ease: "power3.inOut" }}, Math.max(0, atT - 0.46));
    tl.set("#cursor-orb", {{ opacity: useOrb ? 1 : 0 }}, Math.max(0, atT - 0.46));
    tl.set("#cursor-arrow", {{ opacity: useOrb ? 0 : 1 }}, Math.max(0, atT - 0.46));
    tl.fromTo("#click-ripple-1", {{ scale: 0.18, opacity: 0.95 }}, {{ scale: 1.85, opacity: 0, duration: 0.55, ease: "power2.out" }}, atT);
    tl.fromTo("#click-ripple-2", {{ scale: 0.18, opacity: 0.72 }}, {{ scale: 2.35, opacity: 0, duration: 0.65, ease: "power2.out" }}, atT + 0.08);
  }}

  // 2) Continuous 3D Camera Choreography & Per-Scene Motion Graphics
  (CFG.beats || []).forEach((b, i) => {{
    const t0 = b.start;
    const dur = Math.max(1.5, b.end - b.start);

    if (i > 0) {{
      tl.to("#scene-" + (i - 1), {{ opacity: 0, duration: 0.28, ease: "power2.inOut" }}, Math.max(0, t0 - 0.10));
      tl.fromTo("#scene-" + i, {{ opacity: 0 }}, {{ opacity: 1, duration: 0.30, ease: "power2.out" }}, Math.max(0, t0 - 0.08));
    }} else {{
      tl.set("#scene-0", {{ opacity: 1 }}, 0);
    }}

    // Gentle Ken Burns drift on any beat photo
    const imgEl = document.getElementById("s" + i + "-img");
    if (imgEl) {{
      tl.fromTo(imgEl, {{ scale: 1.0 }}, {{ scale: 1.08, duration: dur, ease: "none" }}, t0);
    }}

    if (isDevice) {{
      if (i === 0) {{
        tl.fromTo("#camera-rig",
          {{ scale: isPhone ? 0.86 : 0.92, x: 0, y: 45, rotationZ: -5.0 }},
          {{ scale: isPhone ? 0.95 : 1.00, x: 0, y: 4, rotationZ: -3.0, duration: dur, ease: "power2.out" }},
          t0
        );
        const popAt = t0 + Math.min(2.3, dur * 0.44);
        tl.fromTo("#s0-pop", {{ scale: 0.28, opacity: 0 }}, {{ scale: 1.04, opacity: 1, duration: 0.62, ease: "back.out(1.7)" }}, popAt);
        tl.to("#s0-title", {{ opacity: 0, y: -16, duration: 0.35, ease: "power2.in" }}, Math.max(t0, popAt - 0.12));
      }} else if (i === 1) {{
        tl.to("#camera-rig", {{ scale: isPhone ? 1.18 : 1.44, x: isPhone ? 0 : 35, y: isPhone ? 35 : 118, rotationZ: -1.8, duration: 0.90, ease: "power3.inOut" }}, t0);
        tl.fromTo("#scan-beam", {{ x: -160, opacity: 0 }}, {{ x: 1120, opacity: 0.92, duration: 1.45, ease: "power2.inOut" }}, t0 + 0.55);
        tl.to("#scan-beam", {{ opacity: 0, duration: 0.25 }}, t0 + 1.95);
        cursorClick(t0 + Math.min(2.4, dur * 0.48), isPhone ? 240 : 340, isPhone ? 380 : 310, false);
      }} else if (i === 2) {{
        tl.to("#camera-rig", {{ scale: isPhone ? 1.20 : 1.56, x: isPhone ? 0 : -45, y: isPhone ? 40 : 138, rotationZ: -2.2, duration: 0.90, ease: "power3.inOut" }}, t0);
        const stepGap = Math.max(1.1, (dur - 1.1) / 3.0);
        for (let si = 0; si < 3; si++) {{
          const sAt = t0 + 0.55 + si * stepGap;
          tl.fromTo("#s2-row-" + si, {{ opacity: 0.35, x: -18 }}, {{ opacity: 1, x: 0, duration: 0.42, ease: "power2.out" }}, sAt);
          cursorClick(sAt + 0.20, isPhone ? 240 : 320, isPhone ? (240 + si * 110) : (165 + si * 95), true);
        }}
      }} else if (i === 3) {{
        tl.set("#cursor-layer", {{ opacity: 0 }}, t0);
        tl.to("#camera-rig", {{ scale: isPhone ? 1.12 : 1.32, x: isPhone ? 0 : -35, y: isPhone ? 30 : 108, rotationZ: -2.0, duration: 0.80, ease: "power3.inOut" }}, t0);
        const zoomAt = t0 + Math.min(1.5, dur * 0.30);
        tl.to("#camera-rig", {{ scale: isPhone ? 1.32 : 1.78, x: isPhone ? 0 : -175, y: isPhone ? 10 : 255, rotationZ: -1.2, duration: 1.05, ease: "power3.inOut" }}, zoomAt);
        tl.to("#s3-left", {{ opacity: 0.26, duration: 0.70 }}, zoomAt);
        tl.to("#s3-vignette", {{ opacity: 1, duration: 0.70 }}, zoomAt);
        tl.to("#s3-bar-fill", {{ scaleX: CFG.cmpBPct, duration: 0.95, ease: "power3.out" }}, zoomAt + 0.15);
      }} else if (i === 4) {{
        tl.to("#camera-rig", {{ scale: isPhone ? 1.15 : 1.44, x: isPhone ? 0 : 18, y: isPhone ? 30 : 120, rotationZ: 2.0, duration: 0.95, ease: "power3.inOut" }}, t0);
        tl.to("#s4-m1", {{ scaleX: 0.82, duration: 0.95, ease: "power3.out" }}, t0 + 0.50);
        tl.to("#s4-m2", {{ scaleX: 0.64, duration: 0.95, ease: "power3.out" }}, t0 + Math.min(1.5, dur * 0.38));
      }} else {{
        tl.to("#camera-rig", {{ scale: isPhone ? 1.04 : 1.16, x: 0, y: 40, rotationZ: -1.4, duration: 0.95, ease: "power3.inOut" }}, t0);
        tl.fromTo("#s5-va", {{ scale: 0.88 }}, {{ scale: 1.0, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.40);
        tl.fromTo("#s5-vb", {{ scale: 0.88 }}, {{ scale: 1.0, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.58);
      }}
    }} else if (style === "speed_benchmark_film" || style === "spatial_orbit_3d") {{
      // Continuous dynamic 3D perspective camera glides across non-device motion stages!
      const camShots = [
        {{ scale: 0.96, rotationZ: -2.2, rotationX: 4, y: 12 }},
        {{ scale: 1.04, rotationZ: 1.6,  rotationX: 2, y: -10 }},
        {{ scale: 1.02, rotationZ: -1.4, rotationX: 3, y: 6 }},
        {{ scale: 1.07, rotationZ: 0.8,  rotationX: 0, y: -14 }},
        {{ scale: 1.00, rotationZ: -1.8, rotationX: 2, y: 8 }},
        {{ scale: 1.03, rotationZ: 0.0,  rotationX: 0, y: 0 }},
      ];
      const shot = camShots[i % camShots.length];
      tl.to("#camera-rig", {{ ...shot, duration: 0.95, ease: "power3.inOut" }}, t0);

      if (i === 0) {{
        tl.fromTo("#s0-title", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.55, ease: "power3.out" }}, t0 + 0.15);
        for (let ci = 0; ci < 4; ci++) {{
          const cEl = document.getElementById("sp-chip-" + ci);
          if (cEl) tl.fromTo(cEl, {{ opacity: 0, scale: 0.7, y: 20 }}, {{ opacity: 1, scale: 1, y: (ci % 2 ? -10 : 10), duration: 0.85, ease: "back.out(1.6)" }}, t0 + 0.25 + ci * 0.14);
        }}
      }} else if (i === 1) {{
        const hi = document.getElementById("bm-delta-hi");
        if (hi) tl.fromTo(hi, {{ scale: 0.78, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.65, ease: "back.out(1.8)" }}, t0 + 0.45);
        const pf = document.getElementById("sp-p2-front");
        if (pf) tl.fromTo(pf, {{ y: 48, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.65, ease: "power3.out" }}, t0 + 0.30);
      }} else if (i === 2) {{
        for (let si = 0; si < 3; si++) {{
          const el = document.getElementById("bm-st-" + si) || document.getElementById("sp-lc-" + si);
          if (el) tl.fromTo(el, {{ opacity: 0, x: (si % 2 ? 36 : -36) }}, {{ opacity: 1, x: 0, duration: 0.52, ease: "power3.out" }}, t0 + 0.25 + si * 0.55);
        }}
      }} else if (i === 3) {{
        const bf0 = document.getElementById("bm-bf-0");
        const bf1 = document.getElementById("bm-bf-1");
        if (bf0) tl.to(bf0, {{ scaleX: CFG.cmpAPct, duration: 0.95, ease: "power3.out" }}, t0 + 0.40);
        if (bf1) tl.to(bf1, {{ scaleX: CFG.cmpBPct, duration: 1.15, ease: "power3.out" }}, t0 + 0.72);
        const r1 = document.getElementById("sp-r1");
        const r2 = document.getElementById("sp-r2");
        if (r1) tl.fromTo(r1, {{ scale: 0.75, opacity: 0.8 }}, {{ scale: 1.25, opacity: 0.25, duration: dur, ease: "sine.out" }}, t0);
        if (r2) tl.fromTo(r2, {{ rotation: 0 }}, {{ rotation: 36, duration: dur, ease: "none" }}, t0);
        tl.fromTo("#s3-val", {{ scale: 0.82, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.65, ease: "back.out(1.6)" }}, t0 + 0.25);
      }} else if (i === 4) {{
        tl.to("#s4-m1", {{ scaleX: 0.82, duration: 0.95, ease: "power3.out" }}, t0 + 0.45);
        tl.to("#s4-m2", {{ scaleX: 0.64, duration: 0.95, ease: "power3.out" }}, t0 + Math.min(1.5, dur * 0.38));
      }} else {{
        tl.fromTo("#s5-va", {{ scale: 0.86, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.35);
        tl.fromTo("#s5-vb", {{ scale: 0.86, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.55);
      }}
    }} else {{
      // STYLE 5: Editorial Cinema Documentary Zooms + Glowing Quote Highlighter Sweep!
      if (i === 0) {{
        tl.fromTo("#ed-rule-0", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.70, ease: "power2.out" }}, t0 + 0.15);
        tl.fromTo("#s0-title", {{ opacity: 0, y: 26 }}, {{ opacity: 1, y: 0, duration: 0.65, ease: "power3.out" }}, t0 + 0.22);
      }} else if (i === 1) {{
        tl.fromTo("#ed-paper", {{ opacity: 0, y: 40, rotationZ: -1.5 }}, {{ opacity: 1, y: 0, rotationZ: -0.6, duration: 0.65, ease: "power3.out" }}, t0 + 0.15);
        tl.to("#ed-hi-sweep", {{ scaleX: 1, duration: 1.15, ease: "power2.inOut" }}, t0 + 0.80);
      }} else if (i === 2) {{
        tl.to("#ed-spine", {{ scaleY: 1, duration: Math.min(2.6, dur * 0.65), ease: "power2.inOut" }}, t0 + 0.25);
        for (let si = 0; si < 3; si++) {{
          tl.fromTo("#ed-n-" + si, {{ opacity: 0, x: 28 }}, {{ opacity: 1, x: 0, duration: 0.50, ease: "power3.out" }}, t0 + 0.35 + si * 0.65);
        }}
      }} else if (i === 3) {{
        tl.fromTo("#s3-val", {{ scale: 0.84, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.65, ease: "back.out(1.5)" }}, t0 + 0.25);
      }} else if (i === 4) {{
        tl.to("#s4-m1", {{ scaleX: 0.82, duration: 0.95, ease: "power3.out" }}, t0 + 0.45);
        tl.to("#s4-m2", {{ scaleX: 0.64, duration: 0.95, ease: "power3.out" }}, t0 + Math.min(1.5, dur * 0.38));
      }} else {{
        tl.fromTo("#s5-va", {{ scale: 0.86, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.35);
        tl.fromTo("#s5-vb", {{ scale: 0.86, opacity: 0 }}, {{ scale: 1.0, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.55);
      }}
    }}
  }});

  // 3) Top-Floating Mixed-Weight Captions (Word-by-word Edge-TTS sync!)
  (CFG.captions || []).forEach((p) => {{
    tl.set("#" + p.id, {{ opacity: 1 }}, p.start);
    tl.set("#" + p.id, {{ opacity: 0 }}, p.end);
    p.words.forEach((w, wi) => {{
      const el = document.getElementById(w.id);
      if (!el) return;
      if (w.role === "box") {{
        tl.fromTo(el, {{ opacity: 0.15, scale: 0.88 }}, {{ opacity: 1, scale: 1.0, duration: 0.16, ease: "back.out(2.0)" }}, w.start);
      }} else {{
        tl.fromTo(el, {{ opacity: wi === 0 ? 0.55 : 0.22, y: 4 }}, {{ opacity: 1, y: 0, duration: 0.12, ease: "power2.out" }}, w.start);
      }}
    }});
  }});

  window.__timelines = window.__timelines || {{}};
  window.__timelines["root"] = tl;
}})();
</script>
</body>
</html>
"""
    index_path = project_dir / "index.html"
    index_path.write_text(doc, encoding="utf-8")
    return index_path
