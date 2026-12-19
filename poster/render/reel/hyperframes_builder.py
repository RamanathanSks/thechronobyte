"""Build self-contained HyperFrames HTML + GSAP animated character & visual-context Reel projects.

Produces a deterministic 1080x1920 30 FPS composition (`index.html` + `gsap.min.js` + beat images)
where every single visual element is driven by a single master GSAP timeline registered on
`window.__timelines["root"]`:
  - Smooth 30 FPS talking host character ('Byte') with 9 lip-sync mouth visemes, eye blinks,
    idle breathing, head sway, 6 emotion brow states, and 4 gesture poses pointing at the stage
  - 8 spring-animated context visualizers in the middle stage (no static text slides!)
  - 6 distinct visual themes synced to each story's live scraped color palette
  - Audio-reactive 12-bar equalizer beside the host + bottom-anchored word-by-word karaoke CC
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from poster.content.reel_script import REEL_TEMPLATES
from poster.render.carousel.html import GOOGLE_FONTS_LINK, format_highlighted_text
from poster.render.palette import derive_css_tokens
from poster.render.reel.character_svg import build_host_character_svg
from poster.render.reel.hud import REEL_HEIGHT, REEL_WIDTH

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_STUDIO_DIR = _REPO_ROOT / "hyperframes_studio"

_EMOTION_TO_ARM = {
    "excited": "arm-wave",
    "explaining": "arm-open",
    "pointing": "arm-point-up",
    "amazed": "arm-point-up",
    "skeptical": "arm-chin",
    "asking": "arm-open",
}

_BEAT_CUE_LABELS = {
    "hook": "BREAKDOWN STARTING →",
    "setup": "WHAT JUST CHANGED",
    "deep_dive": "LOOK AT HOW IT WORKS ↑",
    "numbers": "WATCH THE NUMBERS ↑",
    "catch": "REALITY CHECK",
    "interactive": "YOUR TURN — COMMENT ↓",
}


def find_hyperframes_studio_dir() -> Path | None:
    """Locate the hyperframes_studio directory containing node_modules/hyperframes & gsap."""
    override = os.getenv("HYPERFRAMES_STUDIO_DIR", "").strip()
    cand = Path(override) if override else _DEFAULT_STUDIO_DIR
    if (cand / "node_modules" / "hyperframes").is_dir() and (cand / "node_modules" / "gsap" / "dist" / "gsap.min.js").is_file():
        return cand
    return None


def _group_cc_phrases(word_timings: list[dict[str, Any]], max_words: int = 4, max_chars: int = 28) -> list[list[dict[str, Any]]]:
    phrases: list[list[dict[str, Any]]] = []
    curr: list[dict[str, Any]] = []
    curr_len = 0
    for item in word_timings:
        w = str(item.get("word") or "").strip()
        if not w:
            continue
        if curr and (len(curr) >= max_words or curr_len + len(w) + 1 > max_chars):
            phrases.append(curr)
            curr = []
            curr_len = 0
        curr.append(item)
        curr_len += len(w) + 1
        if w[-1] in ".!?":
            phrases.append(curr)
            curr = []
            curr_len = 0
    if curr:
        phrases.append(curr)
    return phrases


def _theme_override_css(template: str) -> str:
    """Distinct per-template visual skin across all 6 dynamic Chrono Byte styles."""
    if template == "bold_flash":
        return """
        .pill { border-radius: 8px; background: var(--pop); color: var(--on-pop); border: none; font-weight: 800; }
        .pill .dot { background: var(--on-pop); box-shadow: none; }
        .stage-card { border-radius: 14px; background: rgba(9, 10, 15, 0.90); border: none; box-shadow: inset 10px 0 0 var(--pop), 0 22px 60px rgba(0, 0, 0, 0.58); padding-left: 38px; }
        .hook-h1 { font-family: 'Anton', Impact, sans-serif; text-transform: uppercase; line-height: 1.20; }
        .hook-h1 .hl { background: var(--pop); color: var(--on-pop); padding: 0 12px 3px 12px; border-radius: 6px; text-shadow: none; box-decoration-break: clone; -webkit-box-decoration-break: clone; }
        .cc-bar { border-radius: 10px; background: rgba(8, 9, 14, 0.92); border: none; box-shadow: inset 6px 0 0 var(--pop), 0 14px 36px rgba(0, 0, 0, 0.55); padding-left: 28px; }
        .cc-word.active { border-radius: 6px; }
        """
    if template == "cyber_hud":
        return """
        .pill { border-radius: 4px; background: rgba(5, 11, 16, 0.90); border: 1.5px solid var(--pop); font-family: 'JetBrains Mono', monospace; }
        .handle-chip { border-radius: 4px; border: 1px solid rgba(var(--pop-rgb), 0.5); color: var(--pop); }
        .stage-card { border-radius: 4px; background: rgba(5, 10, 16, 0.90); border: 1.5px solid rgba(var(--pop-rgb), 0.72); box-shadow: 0 0 38px rgba(var(--pop-rgb), 0.18); }
        .host-telemetry { border-radius: 4px; background: rgba(5, 10, 16, 0.90); border: 1.5px solid var(--pop); }
        .micro-tag::before { content: '// '; opacity: 0.85; }
        .hook-h1 { font-family: 'Space Grotesk', sans-serif; font-weight: 800; }
        .cc-bar { border-radius: 4px; background: rgba(5, 10, 16, 0.90); border: 1.5px solid var(--pop); font-family: 'JetBrains Mono', monospace; }
        .cc-word.active { border-radius: 3px; }
        """
    if template == "editorial_mag":
        return """
        .pill { border-radius: 4px; background: rgba(14, 13, 12, 0.88); border: 1px solid rgba(245, 240, 232, 0.35); }
        .stage-card { border-radius: 10px; background: rgba(16, 15, 14, 0.90); border: 1px solid rgba(245, 240, 232, 0.22); border-top: 4px solid var(--pop); }
        .hook-h1, .scene-title, .stat-big { font-family: 'Playfair Display', Georgia, serif !important; font-weight: 900; }
        .cc-bar { border-radius: 10px; background: rgba(14, 13, 12, 0.90); border: 1px solid rgba(255, 255, 255, 0.2); }
        """
    if template == "swiss_brutalist":
        return """
        .pill { border-radius: 0; background: #f6f4ee; color: #0a0b0e; border: 3px solid #0a0b0e; box-shadow: 5px 5px 0 var(--pop); font-weight: 800; }
        .pill .dot { background: var(--pop); box-shadow: none; }
        .handle-chip { border-radius: 0; background: #0a0b0e; border: 2px solid #f6f4ee; color: #f6f4ee; }
        .stage-card { border-radius: 0; background: #f6f4ee; color: #0b0c10; border: 3px solid #0b0c10; box-shadow: 10px 10px 0 var(--pop); }
        .stage-card h1, .stage-card h2, .stage-card h3, .stage-card p, .stage-card .flow-lbl, .stage-card .bar-lbl, .stage-card .bar-val, .stage-card .stat-lbl, .stage-card .stat-sub, .stage-card .spec-v, .stage-card .ui-toggle-lbl, .stage-card .ui-summary, .stage-card .tl-text, .stage-card .duel-text { color: #0b0c10 !important; text-shadow: none !important; }
        .stage-card .micro-tag, .stage-card .scene-kicker { background: var(--pop); color: var(--on-pop) !important; display: inline-block; padding: 4px 10px; }
        .stage-card .stat-big { color: #0b0c10 !important; text-shadow: 4px 4px 0 var(--pop) !important; }
        .stage-card .flow-box, .stage-card .tl-box, .stage-card .duel-box, .stage-card .ui-window { background: #ffffff; border: 2px solid #0b0c10; border-radius: 0; }
        .stage-card .flow-badge { border-radius: 0; background: #0b0c10; color: #f6f4ee; }
        .stage-card .bar-track { background: rgba(11,12,16,0.14); border-radius: 0; }
        .stage-card .bar-fill { border-radius: 0; }
        .stage-card .spec-row { border-top: 2px solid rgba(11,12,16,0.2); }
        .stage-card .vote-btn { border-radius: 0; border: 3px solid #0b0c10; }
        .stage-card .vote-btn.b { background: #0b0c10; color: #f6f4ee; }
        .host-telemetry { border-radius: 0; background: #0b0c10; border: 3px solid #f6f4ee; box-shadow: 7px 7px 0 var(--pop); }
        .cc-bar { border-radius: 0; background: #0b0c10; border: 3px solid #f6f4ee; box-shadow: 6px 6px 0 var(--pop); }
        .cc-word.active { border-radius: 0; }
        """
    if template == "cinema_spotlight":
        return """
        .pill { border-radius: 999px; background: rgba(0, 0, 0, 0.55); border: 1px solid rgba(255, 255, 255, 0.26); }
        .stage-card { border-radius: 22px; background: rgba(8, 10, 16, 0.68); border: 1px solid rgba(255, 255, 255, 0.18); border-bottom: 4px solid var(--pop); }
        .hook-h1 { font-family: 'Space Grotesk', sans-serif; font-weight: 800; }
        .cc-bar { border-radius: 14px; background: rgba(0, 0, 0, 0.65); }
        """
    # Default: studio_glass
    return """
    .stage-card { border-radius: 26px; background: rgba(10, 13, 22, 0.86); border: 1.5px solid rgba(var(--pop-rgb), 0.52); box-shadow: 0 24px 66px rgba(0, 0, 0, 0.64); }
    .hook-h1 { font-family: 'Anton', Impact, sans-serif; text-transform: uppercase; letter-spacing: 0.012em; }
    """


def _render_odometer_stat_html(stat_text: str, beat_idx: int) -> tuple[str, list[dict[str, Any]]]:
    """Build rolling vertical digit strips for numeric chars so GSAP rolls numbers like an odometer!"""
    chars = list(stat_text)
    parts: list[str] = []
    rolls: list[dict[str, Any]] = []
    d_idx = 0
    for ch in chars:
        if ch.isdigit():
            target_d = int(ch)
            strip_id = f"odo-{beat_idx}-{d_idx}"
            digits_html = "".join(f'<span class="odo-d">{k}</span>' for k in range(10))
            parts.append(f'<span class="odo-win"><span id="{strip_id}" class="odo-strip">{digits_html}</span></span>')
            rolls.append({"id": strip_id, "digit": target_d, "order": d_idx})
            d_idx += 1
        else:
            parts.append(f'<span class="odo-char">{html.escape(ch)}</span>')
    return "".join(parts), rolls


def _build_scene_html_and_meta(
    beat_idx: int,
    beat: dict[str, Any],
    img_filename: str | None,
    *,
    is_rumor: bool,
) -> tuple[str, dict[str, Any]]:
    """Generate the animated visual context HTML inside the middle stage + GSAP animation metadata."""
    scene = beat.get("visual_scene") if isinstance(beat.get("visual_scene"), dict) else {}
    stype = str(scene.get("type") or "media_spotlight")
    kicker = html.escape(str(beat.get("kicker") or "TECH").upper())
    meta: dict[str, Any] = {"type": stype, "beat_idx": beat_idx}

    if stype == "media_spotlight":
        raw_hl = str(scene.get("headline") or beat.get("banner") or "")
        hl_html = format_highlighted_text(raw_hl, highlight_class="hl")
        badge = html.escape(str(scene.get("badge") or kicker))
        callout = html.escape(str(scene.get("callout") or ""))
        plain_len = len(raw_hl.replace("==", ""))
        fsize = 62 if plain_len <= 36 else (52 if plain_len <= 56 else 44)
        media_block = (
            f'<div class="media-frame" id="b{beat_idx}-media">'
            f'  <img class="media-img" id="b{beat_idx}-img" src="./{img_filename}" alt="" />'
            f'  <div class="media-badge" id="b{beat_idx}-badge">{badge}</div>'
            f"</div>"
            if img_filename
            else ""
        )
        callout_html = f'<p class="spot-callout" id="b{beat_idx}-sub">{callout}</p>' if (callout and not img_filename) else ""
        markup = (
            f'<div class="scene-wrap scene-spotlight">'
            f"  {media_block}"
            f'  <div class="stage-card spot-text-box" id="b{beat_idx}-card">'
            f'    <div class="accent-bar" id="b{beat_idx}-bar"></div>'
            f'    <h1 class="hook-h1" style="font-size:{fsize}px;">{hl_html}</h1>'
            f"    {callout_html}"
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "ui_simulation":
        app_title = html.escape(str(scene.get("app_title") or "Settings"))
        toggle_lbl = html.escape(str(scene.get("toggle_label") or "Feature Toggle"))
        toggle_on = bool(scene.get("toggle_on", True))
        st_before = html.escape(str(scene.get("status_before") or "BEFORE"))
        st_after = html.escape(str(scene.get("status_after") or "UPDATED"))
        summary = html.escape(str(scene.get("summary") or beat.get("chip_text") or ""))
        meta["toggle_on"] = toggle_on
        thumb_img = (
            f'<div class="ui-thumb-wrap"><img class="ui-thumb" id="b{beat_idx}-img" src="./{img_filename}" alt="" /></div>'
            if img_filename
            else ""
        )
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card ui-card" id="b{beat_idx}-card">'
            f'    <div class="micro-tag">{kicker}</div>'
            f'    <div class="ui-window">'
            f'      <div class="ui-topbar">'
            f'        <span class="ui-dots"><i></i><i></i><i></i></span>'
            f'        <span class="ui-app-name">{app_title}</span>'
            f'        <span class="ui-pill-before" id="b{beat_idx}-st-before">{st_before}</span>'
            f'        <span class="ui-pill-after" id="b{beat_idx}-st-after">{st_after}</span>'
            f"      </div>"
            f'      <div class="ui-row">'
            f'        <div class="ui-toggle-lbl">{toggle_lbl}</div>'
            f'        <div class="ui-switch" id="b{beat_idx}-sw-track">'
            f'          <div class="ui-knob" id="b{beat_idx}-sw-knob"></div>'
            f"        </div>"
            f"      </div>"
            f"      {thumb_img}"
            f"    </div>"
            f'    <p class="ui-summary" id="b{beat_idx}-sub">{summary}</p>'
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "timeline_shift":
        bl = html.escape(str(scene.get("before_label") or "BEFORE"))
        bt = html.escape(str(scene.get("before_text") or ""))
        nl = html.escape(str(scene.get("now_label") or "RIGHT NOW"))
        nt = html.escape(str(scene.get("now_text") or beat.get("chip_text") or ""))
        img_strip = (
            f'<div class="tl-photo-wrap"><img class="tl-photo" id="b{beat_idx}-img" src="./{img_filename}" alt="" /></div>'
            if img_filename
            else ""
        )
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card tl-card" id="b{beat_idx}-card">'
            f'    <div class="micro-tag">{kicker}</div>'
            f'    <div class="tl-box tl-before" id="b{beat_idx}-tl1">'
            f'      <div class="tl-lbl">{bl}</div><p class="tl-text">{bt}</p>'
            f"    </div>"
            f'    <svg class="tl-arrow-svg" viewBox="0 0 80 56" width="80" height="56">'
            f'      <line id="b{beat_idx}-tl-line" x1="40" y1="4" x2="40" y2="42" stroke="var(--pop)" stroke-width="4" stroke-dasharray="42" stroke-dashoffset="42" stroke-linecap="round"/>'
            f'      <polyline id="b{beat_idx}-tl-head" points="28,32 40,46 52,32" fill="none" stroke="var(--pop)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="0"/>'
            f"    </svg>"
            f'    <div class="tl-box tl-now" id="b{beat_idx}-tl2">'
            f'      <div class="tl-lbl accent">{nl}</div><p class="tl-text">{nt}</p>'
            f"    </div>"
            f"    {img_strip}"
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "animated_flowchart":
        title = html.escape(str(scene.get("title") or beat.get("title") or "HOW IT WORKS"))
        steps = scene.get("steps") if isinstance(scene.get("steps"), list) else []
        if not steps:
            steps = [{"num": f"0{i}", "label": b} for i, b in enumerate(beat.get("bullets") or [], start=1)]
        steps = steps[:3]
        meta["step_count"] = len(steps)
        nodes_html: list[str] = []
        for si, st in enumerate(steps):
            num = html.escape(str(st.get("num") or f"0{si+1}"))
            lbl = html.escape(str(st.get("label") or ""))
            nodes_html.append(
                f'<div class="flow-box" id="b{beat_idx}-fn-{si}">'
                f'  <div class="flow-badge">{num}</div>'
                f'  <div class="flow-lbl">{lbl}</div>'
                f"</div>"
            )
            if si < len(steps) - 1:
                nodes_html.append(
                    f'<svg class="flow-conn" viewBox="0 0 40 28" width="40" height="28">'
                    f'  <line id="b{beat_idx}-fc-{si}" x1="20" y1="2" x2="20" y2="25" stroke="var(--pop)" stroke-width="3.5" stroke-dasharray="28" stroke-dashoffset="28" stroke-linecap="round"/>'
                    f"</svg>"
                )
        bg_peek = (
            f'<div class="flow-photo-wrap"><img class="flow-photo" id="b{beat_idx}-img" src="./{img_filename}" alt="" /></div>'
            if img_filename
            else ""
        )
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card flow-card" id="b{beat_idx}-card">'
            f'    <div class="micro-tag">{title}</div>'
            f'    <div class="flow-stack">{"".join(nodes_html)}</div>'
            f"    {bg_peek}"
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "animated_bar_chart":
        title = html.escape(str(scene.get("title") or "SCALE COMPARISON"))
        bars = scene.get("bars") if isinstance(scene.get("bars"), list) else []
        footnote = html.escape(str(scene.get("footnote") or beat.get("sub_fact") or ""))
        meta["bars"] = [{"idx": bi, "pct": int(b.get("pct") or 50)} for bi, b in enumerate(bars[:3])]
        bars_html: list[str] = []
        for bi, b in enumerate(bars[:3]):
            lbl = html.escape(str(b.get("label") or ""))
            disp = html.escape(str(b.get("display") or ""))
            hi_cls = " highlight" if b.get("highlight") else ""
            bars_html.append(
                f'<div class="bar-row" id="b{beat_idx}-br-{bi}">'
                f'  <div class="bar-head"><span class="bar-lbl">{lbl}</span><span class="bar-val{hi_cls}" id="b{beat_idx}-bv-{bi}">{disp}</span></div>'
                f'  <div class="bar-track"><div class="bar-fill{hi_cls}" id="b{beat_idx}-bf-{bi}"></div></div>'
                f"</div>"
            )
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card chart-card" id="b{beat_idx}-card">'
            f'    <div class="micro-tag">{title}</div>'
            f'    <div class="bars-wrap">{"".join(bars_html)}</div>'
            f'    <p class="stat-sub" id="b{beat_idx}-sub">{footnote}</p>'
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "stat_odometer":
        stat_raw = str(scene.get("stat") or beat.get("stat") or "NEW")
        stat_lbl = html.escape(str(scene.get("label") or beat.get("stat_label") or "KEY MILESTONE"))
        sub_fact = html.escape(str(scene.get("sub_fact") or beat.get("sub_fact") or ""))
        odo_html, rolls = _render_odometer_stat_html(stat_raw, beat_idx)
        meta["rolls"] = rolls
        s_px = 128 if len(stat_raw) <= 6 else (96 if len(stat_raw) <= 10 else 72)
        meta["odo_px"] = s_px
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card odo-card" id="b{beat_idx}-card">'
            f'    <svg class="pulse-rings" viewBox="0 0 320 320" width="320" height="320">'
            f'      <circle id="b{beat_idx}-ring1" cx="160" cy="160" r="68" fill="none" stroke="var(--pop)" stroke-width="2.5" opacity="0.45"/>'
            f'      <circle id="b{beat_idx}-ring2" cx="160" cy="160" r="108" fill="none" stroke="var(--pop)" stroke-width="1.5" opacity="0.25"/>'
            f"    </svg>"
            f'    <div class="micro-tag">{kicker}</div>'
            f'    <div class="stat-big" style="font-size:{s_px}px; --odo-h:{int(s_px * 1.08)}px;">{odo_html}</div>'
            f'    <div class="stat-lbl">{stat_lbl}</div>'
            f'    <p class="stat-sub" id="b{beat_idx}-sub">{sub_fact}</p>'
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    if stype == "versus_duel":
        ll = html.escape(str(scene.get("left_label") or beat.get("left_label") or "THE UPSIDE"))
        lt = html.escape(str(scene.get("left_text") or beat.get("left_text") or ""))
        rl = html.escape(str(scene.get("right_label") or beat.get("right_label") or "THE CATCH"))
        rt = html.escape(str(scene.get("right_text") or beat.get("right_text") or ""))
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card duel-card" id="b{beat_idx}-card">'
            f'    <div class="micro-tag">{kicker}</div>'
            f'    <div class="duel-box win" id="b{beat_idx}-d1">'
            f'      <div class="duel-hdr"><span class="duel-dot win"></span><span class="duel-lbl">{ll}</span></div>'
            f'      <p class="duel-text">{lt}</p>'
            f'      <div class="duel-meter"><div class="duel-meter-fill win" id="b{beat_idx}-dm1"></div></div>'
            f"    </div>"
            f'    <div class="duel-box catch" id="b{beat_idx}-d2">'
            f'      <div class="duel-hdr"><span class="duel-dot catch"></span><span class="duel-lbl">{rl}</span></div>'
            f'      <p class="duel-text">{rt}</p>'
            f'      <div class="duel-meter"><div class="duel-meter-fill catch" id="b{beat_idx}-dm2"></div></div>'
            f"    </div>"
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    # Default: interactive_closer
    mode = str(scene.get("mode") or beat.get("mode") or "vote")
    meta["mode"] = mode
    if mode == "pause_specs" and (scene.get("specs") or beat.get("specs")):
        specs = list(scene.get("specs") or beat.get("specs") or [])[:4]
        meta["spec_count"] = len(specs)
        p_title = html.escape(str(scene.get("pause_title") or beat.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF"))
        rows = "".join(
            f'<div class="spec-row" id="b{beat_idx}-sp-{si}">'
            f'  <div class="spec-k">{html.escape(str(s.get("k", "")))}</div>'
            f'  <div class="spec-v">{html.escape(str(s.get("v", "")))}</div>'
            f"</div>"
            for si, s in enumerate(specs)
        )
        markup = (
            f'<div class="scene-wrap">'
            f'  <div class="stage-card pause-card" id="b{beat_idx}-card">'
            f'    <div class="pause-head" id="b{beat_idx}-ph">{p_title}</div>'
            f"    {rows}"
            f"  </div>"
            f"</div>"
        )
        return markup, meta

    prompt_line = html.escape(str(scene.get("prompt_line") or beat.get("prompt_line") or "DROP YOUR VOTE"))
    opt_a = html.escape(str(scene.get("option_a") or beat.get("option_a") or "BIG WIN 🔥"))
    opt_b = html.escape(str(scene.get("option_b") or beat.get("option_b") or "EASY SKIP 💀"))
    markup = (
        f'<div class="scene-wrap">'
        f'  <div class="stage-card vote-card" id="b{beat_idx}-card">'
        f'    <div class="vote-title">{prompt_line}</div>'
        f'    <div class="vote-options">'
        f'      <div class="vote-btn a" id="b{beat_idx}-va">{opt_a}</div>'
        f'      <div class="vote-btn b" id="b{beat_idx}-vb">{opt_b}</div>'
        f"    </div>"
        f"  </div>"
        f"</div>"
    )
    return markup, meta


def build_hyperframes_project(
    project_dir: Path,
    *,
    topic: dict,
    reel_script: dict[str, Any],
    palette: dict,
    beat_windows: list[tuple[float, float]],
    word_timings: list[dict[str, Any]],
    viseme_cues: list[dict[str, Any]],
    total_duration: float,
    beat_image_files: list[str | None],
    studio_dir: Path | None = None,
    handle: str = "@thechronobyte",
    allow_remote_fonts: bool = True,
) -> Path:
    """Write a complete self-contained HyperFrames composition directory (`index.html` + `gsap.min.js`)."""
    project_dir.mkdir(parents=True, exist_ok=True)
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is not None:
        gsap_src = studio / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        if gsap_src.is_file():
            shutil.copy2(gsap_src, project_dir / "gsap.min.js")

    template = str(reel_script.get("template") or "studio_glass").strip().lower()
    if template not in REEL_TEMPLATES:
        template = "studio_glass"
    tokens = derive_css_tokens(palette, "pubity_flash")
    deep = tuple(int(v) for v in palette.get("deep", (11, 13, 22)))
    wash = tuple(int(v) for v in palette.get("wash", (56, 128, 240)))
    is_rumor = bool(topic.get("is_rumor"))
    beats = list(reel_script.get("beats") or [])[: len(beat_windows)]

    # Build animated scene layers for all beats
    scene_blocks: list[str] = []
    beat_configs: list[dict[str, Any]] = []
    for idx, (beat, (t_start, t_end)) in enumerate(zip(beats, beat_windows)):
        img_f = beat_image_files[idx] if idx < len(beat_image_files) else None
        s_html, s_meta = _build_scene_html_and_meta(idx, beat, img_f, is_rumor=is_rumor)
        bg_layer = (
            f'<img class="beat-bg-img" src="./{img_f}" alt="" />'
            if img_f
            else f'<div class="beat-bg-geo geo-{idx % 6}"></div>'
        )
        kicker_txt = str(beat.get("kicker") or topic.get("topic_tag") or "TECH").upper()
        scene_blocks.append(
            f'<div class="beat-layer" id="beat-{idx}" style="opacity:{1 if idx == 0 else 0};">'
            f'  <div class="beat-bg">{bg_layer}<div class="beat-bg-scrim"></div></div>'
            f'  <div class="middle-stage">{s_html}</div>'
            f"</div>"
        )
        emotion = str(beat.get("emotion") or "explaining")
        beat_configs.append({
            "idx": idx,
            "start": round(float(t_start), 3),
            "end": round(float(t_end), 3),
            "kicker": kicker_txt,
            "rumor_pill": bool(is_rumor and idx == 0),
            "emotion": emotion,
            "arm": _EMOTION_TO_ARM.get(emotion, "arm-open"),
            "cue_label": _BEAT_CUE_LABELS.get(str(beat.get("kind") or ""), "WATCH CLOSELY ↑"),
            "meta": s_meta,
        })

    # Pre-build crisp bottom CC phrase DOM elements so GSAP switches them deterministically on any seek!
    phrases = _group_cc_phrases(word_timings)
    upper_cc = template in {"bold_flash", "swiss_brutalist", "cyber_hud"}
    cc_blocks: list[str] = []
    cc_timeline: list[dict[str, Any]] = []
    for p_idx, phrase in enumerate(phrases):
        p_start = float(phrase[0]["start"])
        p_end = float(phrase[-1]["end"])
        words_html: list[str] = []
        word_events: list[dict[str, Any]] = []
        phrase_chars = sum(len(str(w.get("word") or "")) + 1 for w in phrase)
        word_px = 40 if phrase_chars <= 21 else (34 if phrase_chars <= 27 else 29)
        for w_idx, w_item in enumerate(phrase):
            w_txt = str(w_item["word"]).upper() if upper_cc else str(w_item["word"])
            w_id = f"ccw-{p_idx}-{w_idx}"
            words_html.append(
                f'<span class="cc-word" id="{w_id}" style="font-size:{word_px}px;">{html.escape(w_txt)}</span>'
            )
            ws = float(w_item["start"])
            we = float(w_item["end"])
            if w_idx + 1 < len(phrase):
                nxt = float(phrase[w_idx + 1]["start"])
                if nxt > ws + 0.05:
                    we = min(total_duration, nxt)
            word_events.append({"id": w_id, "start": round(ws, 3), "end": round(we, 3)})
        cc_blocks.append(f'<div class="cc-phrase" id="ccp-{p_idx}"><div class="cc-bar">{"".join(words_html)}</div></div>')
        cc_timeline.append({
            "id": f"ccp-{p_idx}",
            "start": round(p_start, 3),
            "end": round(min(total_duration, p_end + 0.14), 3),
            "words": word_events,
        })

    # Pre-build per-beat header pills & host cue labels so GSAP toggles them deterministically (zero textContent drift!)
    pill_blocks = []
    cue_blocks = []
    for b in beat_configs:
        bi = b["idx"]
        p_cls = "pill rumor" if b["rumor_pill"] else "pill"
        p_disp = "inline-flex" if bi == 0 else "none"
        c_disp = "block" if bi == 0 else "none"
        pill_blocks.append(
            f'<div id="top-pill-{bi}" class="{p_cls}" style="display:{p_disp};">'
            f'<span class="dot"></span><span>{html.escape(b["kicker"])}</span></div>'
        )
        cue_blocks.append(
            f'<div id="host-cue-{bi}" class="host-cue-line" style="display:{c_disp};">'
            f'{html.escape(b["cue_label"])}</div>'
        )

    # 12 equalizer bars next to Byte host
    eq_bars = "".join(f'<span class="eq-bar" id="eq-{i}"></span>' for i in range(12))

    # Pack timeline payload safely into JSON for GSAP builder (concrete hex tokens for GSAP color tweens)
    timeline_payload = {
        "duration": round(float(total_duration), 3),
        "beats": beat_configs,
        "visemes": viseme_cues,
        "cc": cc_timeline,
        "template": template,
        "pop": tokens["pop"],
        "onPop": tokens["on_pop"],
    }
    safe_json = json.dumps(timeline_payload, ensure_ascii=False).replace("</", "<\\/")
    font_link = f'<link rel="stylesheet" href="{GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""
    host_svg = build_host_character_svg()
    theme_css = _theme_override_css(template)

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
    --deep: rgb({deep[0]}, {deep[1]}, {deep[2]});
    --wash: rgb({wash[0]}, {wash[1]}, {wash[2]});
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    overflow: hidden;
    background: var(--deep);
    color: #ffffff;
    font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  #root {{
    position: relative;
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    overflow: hidden;
    background: var(--deep);
  }}

  /* Animated Beat Layers */
  .beat-layer {{
    position: absolute;
    inset: 0;
    pointer-events: none;
  }}
  .beat-bg {{
    position: absolute;
    inset: 0;
    overflow: hidden;
  }}
  .beat-bg-img {{
    position: absolute;
    inset: -40px;
    width: calc(100% + 80px);
    height: calc(100% + 80px);
    object-fit: cover;
    filter: blur(36px) brightness(0.32) saturate(1.15);
    transform: scale(1.06);
  }}
  .beat-bg-geo {{
    position: absolute;
    inset: 0;
  }}
  .geo-0 {{ background: radial-gradient(circle at 20% 28%, rgba(var(--pop-rgb), 0.30), transparent 54%), radial-gradient(circle at 82% 76%, rgba(var(--wash-rgb), 0.28), transparent 56%), var(--deep); }}
  .geo-1 {{ background: radial-gradient(circle at 78% 24%, rgba(var(--wash-rgb), 0.32), transparent 52%), radial-gradient(circle at 22% 72%, rgba(var(--pop-rgb), 0.25), transparent 54%), var(--deep); }}
  .geo-2 {{ background: radial-gradient(circle at 50% 44%, rgba(var(--pop-rgb), 0.28), transparent 50%), linear-gradient(150deg, rgba(var(--wash-rgb), 0.22), var(--deep) 70%); }}
  .geo-3 {{ background: radial-gradient(circle at 30% 60%, rgba(var(--pop-rgb), 0.34), transparent 52%), radial-gradient(circle at 80% 30%, rgba(var(--wash-rgb), 0.24), transparent 50%), var(--deep); }}
  .geo-4 {{ background: linear-gradient(125deg, rgba(var(--pop-rgb), 0.20) 0%, var(--deep) 48%, rgba(var(--wash-rgb), 0.24) 100%); }}
  .geo-5 {{ background: radial-gradient(circle at 50% 50%, rgba(var(--pop-rgb), 0.32), rgba(var(--wash-rgb), 0.16) 45%, var(--deep) 78%); }}
  .beat-bg-scrim {{
    position: absolute;
    inset: 0;
    background:
      radial-gradient(rgba(255, 255, 255, 0.055) 1px, transparent 1px),
      linear-gradient(180deg, rgba(6,8,14,0.82) 0%, rgba(6,8,14,0.18) 26%, rgba(6,8,14,0.22) 66%, rgba(6,8,14,0.92) 100%);
    background-size: 32px 32px, 100% 100%;
  }}

  /* Top Safe Strip (y: 194..276 — inside IG Reels Safe Zone) */
  .progress-track {{
    position: absolute;
    top: 194px;
    left: 56px;
    width: 968px;
    height: 7px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.20);
    overflow: hidden;
    z-index: 40;
  }}
  #progress-fill {{
    width: 100%;
    height: 100%;
    background: var(--pop);
    transform-origin: left center;
    transform: scaleX(0);
    box-shadow: 0 0 14px var(--pop);
  }}
  .safe-top {{
    position: absolute;
    top: 222px;
    left: 56px;
    right: 56px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    z-index: 40;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 10px 22px;
    border-radius: 999px;
    background: rgba(12, 14, 22, 0.80);
    border: 1.5px solid rgba(255, 255, 255, 0.22);
    font-family: 'Space Grotesk', sans-serif;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: #ffffff;
  }}
  .pill .dot {{
    width: 10px; height: 10px; border-radius: 50%;
    background: var(--pop);
    box-shadow: 0 0 12px var(--pop);
  }}
  .pill.rumor {{ background: var(--pop); color: var(--on-pop); border-color: transparent; }}
  .pill.rumor .dot {{ background: var(--on-pop); box-shadow: none; }}
  .handle-chip {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 600;
    color: rgba(255, 255, 255, 0.88);
    padding: 9px 18px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.68);
    border: 1px solid rgba(255, 255, 255, 0.18);
  }}

  /* MIDDLE VISUAL EXPLAINER STAGE (y: 298..1055 — dead center, clears right IG icons!) */
  .middle-stage {{
    position: absolute;
    top: 298px;
    left: 56px;
    right: 112px;
    height: 755px;
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 20;
  }}
  .scene-wrap {{
    width: 100%;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }}
  .stage-card {{
    position: relative;
    width: 100%;
    padding: 28px 32px;
    overflow: hidden;
  }}
  .micro-tag {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 14px;
  }}
  .hl {{
    color: var(--pop);
    text-shadow: 0 0 24px rgba(var(--pop-rgb), 0.45);
  }}

  /* Scene 1: Media Spotlight */
  .media-frame {{
    position: relative;
    width: 100%;
    height: 410px;
    border-radius: 22px;
    overflow: hidden;
    border: 2px solid rgba(var(--pop-rgb), 0.55);
    box-shadow: 0 22px 60px rgba(0, 0, 0, 0.65);
  }}
  .media-img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .media-badge {{
    position: absolute;
    top: 18px;
    left: 18px;
    padding: 8px 16px;
    border-radius: 99px;
    background: var(--pop);
    color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace;
    font-size: 15px;
    font-weight: 800;
    letter-spacing: 0.10em;
  }}
  .accent-bar {{
    width: 72px;
    height: 6px;
    border-radius: 4px;
    background: var(--pop);
    margin-bottom: 14px;
    transform-origin: left center;
  }}
  .hook-h1 {{
    line-height: 1.15;
    color: #ffffff;
  }}
  .spot-callout {{
    margin-top: 14px;
    font-size: 25px;
    line-height: 1.32;
    color: rgba(240, 243, 250, 0.88);
  }}

  /* Scene 2A: Animated UI Simulation */
  .ui-window {{
    background: rgba(18, 22, 34, 0.92);
    border: 1.5px solid rgba(255, 255, 255, 0.16);
    border-radius: 18px;
    padding: 18px 22px;
    margin-bottom: 18px;
  }}
  .ui-topbar {{
    display: flex;
    align-items: center;
    gap: 12px;
    padding-bottom: 14px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.12);
    margin-bottom: 18px;
    position: relative;
  }}
  .ui-dots {{ display: inline-flex; gap: 7px; }}
  .ui-dots i {{ width: 11px; height: 11px; border-radius: 50%; background: rgba(255,255,255,0.28); display: block; }}
  .ui-dots i:first-child {{ background: #ff5f56; }}
  .ui-dots i:nth-child(2) {{ background: #ffbd2e; }}
  .ui-dots i:nth-child(3) {{ background: #27c93f; }}
  .ui-app-name {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 16px;
    font-weight: 700;
    color: rgba(255, 255, 255, 0.84);
  }}
  .ui-pill-before, .ui-pill-after {{
    position: absolute;
    right: 0;
    padding: 5px 12px;
    border-radius: 99px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.08em;
  }}
  .ui-pill-before {{ background: rgba(255, 255, 255, 0.12); color: rgba(255, 255, 255, 0.78); }}
  .ui-pill-after {{ background: var(--pop); color: var(--on-pop); opacity: 0; }}
  .ui-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
  }}
  .ui-toggle-lbl {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 27px;
    font-weight: 700;
    line-height: 1.24;
    color: #ffffff;
  }}
  .ui-switch {{
    flex: 0 0 96px;
    height: 52px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.18);
    padding: 5px;
    display: flex;
    align-items: center;
  }}
  .ui-knob {{
    width: 42px;
    height: 42px;
    border-radius: 50%;
    background: #ffffff;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.45);
  }}
  .ui-thumb-wrap {{
    margin-top: 16px;
    height: 215px;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid rgba(255,255,255,0.12);
  }}
  .ui-thumb {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .ui-summary {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 27px;
    font-weight: 600;
    line-height: 1.28;
    color: rgba(242, 244, 252, 0.94);
  }}

  /* Scene 2B: Timeline Shift */
  .tl-box {{
    padding: 20px 24px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.06);
    border: 1.5px solid rgba(255, 255, 255, 0.15);
  }}
  .tl-now {{
    background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.25), rgba(14, 18, 28, 0.90));
    border-color: var(--pop);
  }}
  .tl-lbl {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.12em;
    color: rgba(255, 255, 255, 0.68);
    margin-bottom: 8px;
  }}
  .tl-lbl.accent {{ color: var(--pop); }}
  .tl-text {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 700;
    line-height: 1.24;
    color: #ffffff;
  }}
  .tl-arrow-svg {{ display: block; margin: 4px auto; }}
  .tl-photo-wrap {{ margin-top: 16px; height: 225px; border-radius: 14px; overflow: hidden; }}
  .tl-photo {{ width: 100%; height: 100%; object-fit: cover; display: block; }}

  /* Scene 3: Self-Drawing Animated Flowchart */
  .flow-stack {{ display: flex; flex-direction: column; align-items: stretch; }}
  .flow-box {{
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 16px 20px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.06);
    border: 1.5px solid rgba(var(--pop-rgb), 0.36);
  }}
  .flow-badge {{
    flex: 0 0 44px;
    height: 44px;
    border-radius: 12px;
    background: var(--pop);
    color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .flow-lbl {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 25px;
    font-weight: 600;
    line-height: 1.24;
    color: #ffffff;
  }}
  .flow-conn {{ display: block; margin: 0 0 0 22px; }}
  .flow-photo-wrap {{ margin-top: 14px; height: 175px; border-radius: 14px; overflow: hidden; }}
  .flow-photo {{ width: 100%; height: 100%; object-fit: cover; display: block; }}

  /* Scene 4A: Animated Comparison Bar Chart */
  .bars-wrap {{ display: flex; flex-direction: column; gap: 22px; margin: 10px 0 22px 0; }}
  .bar-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 10px; }}
  .bar-lbl {{ font-family: 'Space Grotesk', sans-serif; font-size: 24px; font-weight: 700; letter-spacing: 0.06em; color: rgba(255,255,255,0.88); }}
  .bar-val {{ font-family: 'Anton', 'Space Grotesk', sans-serif; font-size: 40px; color: #ffffff; }}
  .bar-val.highlight {{ color: var(--pop); }}
  .bar-track {{
    width: 100%;
    height: 36px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.12);
    overflow: hidden;
  }}
  .bar-fill {{
    width: 100%;
    height: 100%;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.42);
    transform-origin: left center;
    transform: scaleX(0);
  }}
  .bar-fill.highlight {{
    background: linear-gradient(90deg, var(--pop), var(--wash));
    box-shadow: 0 0 24px rgba(var(--pop-rgb), 0.55);
  }}

  /* Scene 4B: Kinetic Odometer Stat */
  .odo-card {{ text-align: left; min-height: 410px; display: flex; flex-direction: column; justify-content: center; }}
  .pulse-rings {{ position: absolute; right: -40px; top: -20px; pointer-events: none; }}
  .stat-big {{
    font-family: 'Anton', 'Space Grotesk', sans-serif;
    line-height: var(--odo-h, 120px);
    color: var(--pop);
    text-shadow: 0 10px 36px rgba(var(--pop-rgb), 0.42);
    display: inline-flex;
    align-items: center;
    margin: 6px 0 12px 0;
  }}
  .odo-win {{
    display: inline-block;
    height: var(--odo-h, 120px);
    overflow: hidden;
    vertical-align: top;
  }}
  .odo-strip {{ display: flex; flex-direction: column; }}
  .odo-d {{ display: block; height: var(--odo-h, 120px); line-height: var(--odo-h, 120px); }}
  .odo-char {{ display: inline-block; height: var(--odo-h, 120px); line-height: var(--odo-h, 120px); }}
  .stat-lbl {{ font-family: 'Space Grotesk', sans-serif; font-size: 25px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #ffffff; margin-bottom: 12px; }}
  .stat-sub {{ font-size: 26px; font-weight: 500; line-height: 1.32; color: rgba(238, 240, 248, 0.90); }}

  /* Scene 5: Animated Versus Duel */
  .duel-box {{
    padding: 20px 24px;
    border-radius: 18px;
    background: rgba(255, 255, 255, 0.06);
    border: 1.5px solid rgba(255, 255, 255, 0.14);
    margin-bottom: 16px;
  }}
  .duel-box:last-child {{ margin-bottom: 0; }}
  .duel-box.win {{ border-color: rgba(var(--pop-rgb), 0.65); background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.22), rgba(10,13,20,0.86)); }}
  .duel-hdr {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }}
  .duel-dot {{ width: 11px; height: 11px; border-radius: 50%; }}
  .duel-dot.win {{ background: var(--pop); box-shadow: 0 0 10px var(--pop); }}
  .duel-dot.catch {{ background: #ff9f43; box-shadow: 0 0 10px #ff9f43; }}
  .duel-lbl {{ font-family: 'JetBrains Mono', monospace; font-size: 16px; font-weight: 700; letter-spacing: 0.12em; color: var(--pop); }}
  .duel-box.catch .duel-lbl {{ color: #ffbe76; }}
  .duel-text {{ font-family: 'Space Grotesk', sans-serif; font-size: 26px; font-weight: 700; line-height: 1.25; color: #ffffff; margin-bottom: 12px; }}
  .duel-meter {{ width: 100%; height: 10px; border-radius: 99px; background: rgba(255, 255, 255, 0.14); overflow: hidden; }}
  .duel-meter-fill {{ width: 100%; height: 100%; transform-origin: left center; transform: scaleX(0); border-radius: 99px; }}
  .duel-meter-fill.win {{ background: var(--pop); }}
  .duel-meter-fill.catch {{ background: #ff9f43; }}

  /* Scene 6: Interactive Closer */
  .vote-card {{ text-align: center; padding: 38px 32px; }}
  .vote-title {{ font-family: 'Space Grotesk', sans-serif; font-size: 28px; font-weight: 700; letter-spacing: 0.09em; color: var(--pop); margin-bottom: 26px; }}
  .vote-options {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }}
  .vote-btn {{ padding: 28px 16px; border-radius: 18px; font-family: 'Space Grotesk', sans-serif; font-size: 32px; font-weight: 800; }}
  .vote-btn.a {{ background: var(--pop); color: var(--on-pop); }}
  .vote-btn.b {{ background: rgba(255, 255, 255, 0.12); color: #ffffff; border: 1.5px solid rgba(255, 255, 255, 0.28); }}
  .pause-head {{ font-family: 'Space Grotesk', sans-serif; font-size: 28px; font-weight: 800; color: var(--pop); letter-spacing: 0.08em; margin-bottom: 16px; }}
  .spec-row {{ padding: 13px 0; border-top: 1px solid rgba(255, 255, 255, 0.14); }}
  .spec-k {{ font-family: 'JetBrains Mono', monospace; font-size: 14px; font-weight: 700; color: var(--pop); letter-spacing: 0.12em; margin-bottom: 5px; }}
  .spec-v {{ font-size: 25px; font-weight: 600; line-height: 1.24; color: #ffffff; }}

  /* TALKING HOST CHARACTER DOCK (y: 1052..1364 — lower-middle left, clearing IG right buttons!) */
  .host-dock {{
    position: absolute;
    top: 1052px;
    left: 44px;
    right: 116px;
    height: 312px;
    display: flex;
    align-items: flex-end;
    gap: 18px;
    z-index: 35;
  }}
  .host-avatar-wrap {{
    flex: 0 0 296px;
    height: 312px;
    display: flex;
    align-items: flex-end;
    justify-content: center;
  }}
  .host-telemetry {{
    flex: 1;
    margin-bottom: 24px;
    padding: 18px 22px;
    border-radius: 20px;
    background: rgba(10, 13, 22, 0.80);
    border: 1.5px solid rgba(var(--pop-rgb), 0.45);
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.48);
  }}
  .host-name-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }}
  .host-name {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.12em;
    color: var(--pop);
  }}
  .live-dot {{
    width: 9px; height: 9px; border-radius: 50%;
    background: var(--pop);
    box-shadow: 0 0 10px var(--pop);
  }}
  .eq-wrap {{
    display: inline-flex;
    align-items: flex-end;
    gap: 5px;
    height: 30px;
  }}
  .eq-bar {{
    width: 5px;
    height: 28px;
    border-radius: 3px;
    background: var(--pop);
    box-shadow: 0 0 8px rgba(var(--pop-rgb), 0.55);
    transform-origin: bottom center;
    transform: scaleY(0.22);
  }}
  .host-cue-line {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 24px;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: 0.02em;
  }}

  /* BOTTOM CLOSED CAPTIONS (y: 1392..1537 — anchored cleanly at bottom above IG bar!) */
  .cc-stage {{
    position: absolute;
    top: 1392px;
    left: 56px;
    width: 890px;
    height: 145px;
    z-index: 45;
  }}
  .cc-phrase {{
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    opacity: 0;
  }}
  .cc-bar {{
    display: inline-flex;
    flex-wrap: nowrap;
    max-width: 890px;
    align-items: center;
    justify-content: center;
    gap: 10px;
    padding: 15px 24px;
    border-radius: 22px;
    background: rgba(8, 10, 16, 0.86);
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
  }}
  .cc-word {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 40px;
    font-weight: 800;
    line-height: 1.1;
    color: #f4f6fb;
    padding: 5px 10px;
    border-radius: 12px;
    white-space: nowrap;
  }}
  .cc-word.active {{
    background: var(--pop);
    color: var(--on-pop);
  }}

  {theme_css}
</style>
</head>
<body>
<div id="root" data-composition-id="root" data-width="{REEL_WIDTH}" data-height="{REEL_HEIGHT}" data-start="0" data-duration="{total_duration:.3f}" data-fps="30">
  {"".join(scene_blocks)}

  <!-- Top Progress Bar & Story Header -->
  <div class="progress-track"><div id="progress-fill"></div></div>
  <div class="safe-top">
    <div id="top-pill-wrap">{"".join(pill_blocks)}</div>
    <div class="handle-chip">{html.escape(handle)}</div>
  </div>

  <!-- Animated Lip-Synced Host Character ('Byte') -->
  <div class="host-dock" id="host-dock">
    <div class="host-avatar-wrap">{host_svg}</div>
    <div class="host-telemetry">
      <div class="host-name-row">
        <span class="host-name"><span class="live-dot"></span>BYTE · TECH HOST</span>
        <span class="eq-wrap">{eq_bars}</span>
      </div>
      <div id="host-cue-wrap">{"".join(cue_blocks)}</div>
    </div>
  </div>

  <!-- Bottom-Anchored Karaoke CC -->
  <div class="cc-stage">
    {"".join(cc_blocks)}
  </div>
</div>

<script src="./gsap.min.js"></script>
<script>
(function() {{
  const CFG = {safe_json};
  const tl = gsap.timeline({{ paused: true }});
  const totalDur = CFG.duration;
  const POP = CFG.pop;
  const ON_POP = CFG.onPop;

  // 1) Continuous top timeline progress bar
  tl.fromTo("#progress-fill", {{ scaleX: 0 }}, {{ scaleX: 1, duration: totalDur, ease: "none" }}, 0);

  // 2) Host character natural idle life: gentle breathing + subtle head sway + natural blinks
  tl.set("#char-eyelids", {{ scaleY: 0, svgOrigin: "160 134" }}, 0);
  let bt = 0;
  while (bt < totalDur) {{
    const seg = Math.min(1.6, totalDur - bt);
    tl.to("#char-body", {{ y: -4, scaleY: 1.012, svgOrigin: "160 320", duration: seg * 0.5, ease: "sine.inOut" }}, bt);
    tl.to("#char-body", {{ y: 0, scaleY: 1.0, svgOrigin: "160 320", duration: seg * 0.5, ease: "sine.inOut" }}, bt + seg * 0.5);
    const rot = (Math.floor(bt / 1.6) % 2 === 0) ? 2.2 : -2.2;
    tl.to("#char-head", {{ rotation: rot, svgOrigin: "160 206", duration: seg, ease: "sine.inOut" }}, bt);
    bt += 1.6;
  }}
  for (let blinkT = 2.6; blinkT < totalDur - 0.5; blinkT += 3.45) {{
    tl.to("#char-eyelids", {{ scaleY: 1, svgOrigin: "160 134", duration: 0.065, ease: "power2.in" }}, blinkT);
    tl.to("#char-eyelids", {{ scaleY: 0, svgOrigin: "160 134", duration: 0.085, ease: "power2.out" }}, blinkT + 0.075);
  }}

  // 3) Frame-accurate Preston Blair Lip-Sync + reactive audio equalizer bars!
  const ALL_MOUTHS = ["X", "A", "B", "C", "D", "E", "F", "G", "H"];
  const SHAPE_ENERGY = {{ X: 0.14, A: 0.26, B: 0.48, C: 0.72, D: 0.98, E: 0.84, F: 0.42, G: 0.56, H: 0.74 }};
  ALL_MOUTHS.forEach(s => tl.set("#mouth-" + s, {{ opacity: s === "X" ? 1 : 0 }}, 0));
  let prevShape = "X";
  CFG.visemes.forEach((cue, ci) => {{
    const shape = ALL_MOUTHS.includes(cue.shape) ? cue.shape : "X";
    const t0 = cue.start <= 0 ? 0.001 : cue.start;
    if (shape !== prevShape) {{
      tl.set("#mouth-" + prevShape, {{ opacity: 0 }}, t0);
      tl.set("#mouth-" + shape, {{ opacity: 1 }}, t0);
      prevShape = shape;
    }}
    const energy = SHAPE_ENERGY[shape] || 0.2;
    const dur = Math.max(0.05, Math.min(0.18, cue.end - cue.start));
    for (let bi = 0; bi < 12; bi++) {{
      const wave = 0.55 + 0.45 * Math.abs(Math.sin((ci * 1.7) + bi * 0.85));
      const sc = Math.max(0.14, Math.min(1.0, energy * wave));
      tl.to("#eq-" + bi, {{ scaleY: sc, duration: dur, ease: "power1.out" }}, t0);
    }}
  }});

  // 4) Per-beat scene transitions, character emotions/poses, AND animated visualizers!
  const ALL_BROWS = ["excited", "explaining", "pointing", "amazed", "skeptical", "asking"];
  const ALL_ARMS = ["arm-open", "arm-point-up", "arm-wave", "arm-chin"];
  const ARM_ORIGINS = {{
    "arm-open": "242 292",
    "arm-point-up": "244 288",
    "arm-wave": "78 288",
    "arm-chin": "120 288",
  }};

  CFG.beats.forEach((b, i) => {{
    const t0 = b.start;
    const dur = Math.max(1.2, b.end - b.start);

    // Beat visibility crossfade + deterministic header pill & cue swap
    if (i > 0) {{
      tl.to("#beat-" + (i - 1), {{ opacity: 0, duration: 0.26, ease: "power2.inOut" }}, Math.max(0, t0 - 0.10));
      tl.fromTo("#beat-" + i, {{ opacity: 0 }}, {{ opacity: 1, duration: 0.30, ease: "power2.out" }}, Math.max(0, t0 - 0.08));
    }} else {{
      tl.set("#beat-0", {{ opacity: 1 }}, 0);
    }}
    CFG.beats.forEach((_, j) => {{
      tl.set("#top-pill-" + j, {{ display: j === i ? "inline-flex" : "none" }}, t0);
      tl.set("#host-cue-" + j, {{ display: j === i ? "block" : "none" }}, t0);
    }});

    // Switch character emotion eyebrows & arm gesture pose!
    ALL_BROWS.forEach(em => tl.set("#brows-" + em, {{ opacity: em === b.emotion ? 1 : 0 }}, t0));
    ALL_ARMS.forEach(ar => tl.set("#" + ar, {{ opacity: ar === b.arm ? 1 : 0 }}, t0));
    tl.fromTo(
      "#" + b.arm,
      {{ rotation: -12, svgOrigin: ARM_ORIGINS[b.arm] || "242 292" }},
      {{ rotation: 0, svgOrigin: ARM_ORIGINS[b.arm] || "242 292", duration: 0.55, ease: "back.out(1.7)" }},
      t0 + 0.05
    );

    // Card entrance spring
    const cardSel = "#b" + i + "-card";
    tl.fromTo(cardSel, {{ opacity: 0, y: 36, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.52, ease: "power3.out" }}, t0 + 0.08);

    // Subtle Ken Burns drift on any beat photo
    const imgEl = document.querySelector("#b" + i + "-img");
    if (imgEl) {{
      tl.fromTo(imgEl, {{ scale: 1.0 }}, {{ scale: 1.07, duration: dur, ease: "none" }}, t0);
    }}

    // Scene-specific custom GSAP animations!
    const m = b.meta || {{}};
    if (m.type === "media_spotlight") {{
      const mediaEl = document.querySelector("#b" + i + "-media");
      if (mediaEl) {{
        tl.fromTo(mediaEl, {{ opacity: 0, y: -24, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.55, ease: "power3.out" }}, t0);
      }}
      tl.fromTo("#b" + i + "-bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.65, ease: "power2.out" }}, t0 + 0.25);
    }} else if (m.type === "ui_simulation") {{
      const flipAt = t0 + Math.min(1.4, dur * 0.28);
      const startX = m.toggle_on ? 0 : 44;
      const endX = m.toggle_on ? 44 : 0;
      tl.set("#b" + i + "-sw-knob", {{ x: startX }}, t0);
      tl.set("#b" + i + "-sw-track", {{ backgroundColor: m.toggle_on ? "rgba(255,255,255,0.20)" : POP }}, t0);
      tl.to("#b" + i + "-sw-knob", {{ x: endX, duration: 0.48, ease: "back.out(1.8)" }}, flipAt);
      tl.to("#b" + i + "-sw-track", {{ backgroundColor: m.toggle_on ? POP : "rgba(255,255,255,0.22)", duration: 0.35 }}, flipAt);
      tl.to("#b" + i + "-st-before", {{ opacity: 0, duration: 0.20 }}, flipAt);
      tl.to("#b" + i + "-st-after", {{ opacity: 1, duration: 0.28 }}, flipAt + 0.12);
    }} else if (m.type === "timeline_shift") {{
      tl.fromTo("#b" + i + "-tl1", {{ opacity: 0, x: -30 }}, {{ opacity: 1, x: 0, duration: 0.45, ease: "power2.out" }}, t0 + 0.18);
      tl.to("#b" + i + "-tl-line", {{ attr: {{ "stroke-dashoffset": 0 }}, strokeDashoffset: 0, duration: 0.55, ease: "power2.inOut" }}, t0 + 0.72);
      tl.to("#b" + i + "-tl-head", {{ opacity: 1, duration: 0.20 }}, t0 + 1.18);
      tl.fromTo("#b" + i + "-tl2", {{ opacity: 0, x: 30, scale: 0.96 }}, {{ opacity: 1, x: 0, scale: 1, duration: 0.52, ease: "back.out(1.4)" }}, t0 + 1.25);
    }} else if (m.type === "animated_flowchart") {{
      const cnt = m.step_count || 3;
      for (let si = 0; si < cnt; si++) {{
        const stAt = t0 + 0.25 + si * Math.min(1.45, (dur - 0.8) / Math.max(1, cnt));
        tl.fromTo("#b" + i + "-fn-" + si, {{ opacity: 0, x: -28 }}, {{ opacity: 1, x: 0, duration: 0.48, ease: "power3.out" }}, stAt);
        if (si < cnt - 1) {{
          tl.to("#b" + i + "-fc-" + si, {{ attr: {{ "stroke-dashoffset": 0 }}, strokeDashoffset: 0, duration: 0.42, ease: "power2.inOut" }}, stAt + 0.42);
        }}
      }}
    }} else if (m.type === "animated_bar_chart") {{
      (m.bars || []).forEach((bar, bi) => {{
        const bAt = t0 + 0.35 + bi * 0.55;
        tl.fromTo("#b" + i + "-br-" + bi, {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.35 }}, bAt);
        tl.fromTo("#b" + i + "-bf-" + bi, {{ scaleX: 0 }}, {{ scaleX: bar.pct / 100.0, duration: 1.05, ease: "power3.out" }}, bAt + 0.12);
        tl.fromTo("#b" + i + "-bv-" + bi, {{ opacity: 0, scale: 0.8 }}, {{ opacity: 1, scale: 1, duration: 0.40, ease: "back.out(1.6)" }}, bAt + 0.55);
      }});
    }} else if (m.type === "stat_odometer") {{
      const rowH = Math.round((m.odo_px || 96) * 1.08);
      (m.rolls || []).forEach((r) => {{
        const targetY = -r.digit * rowH;
        tl.fromTo("#" + r.id, {{ y: 0 }}, {{ y: targetY, duration: 1.15 + r.order * 0.14, ease: "power3.out" }}, t0 + 0.22);
      }});
      tl.fromTo("#b" + i + "-ring1", {{ scale: 0.72, opacity: 0.75, svgOrigin: "160 160" }}, {{ scale: 1.38, opacity: 0.12, svgOrigin: "160 160", duration: Math.min(3.5, dur), ease: "sine.out" }}, t0 + 0.15);
      tl.fromTo("#b" + i + "-ring2", {{ scale: 0.80, opacity: 0.55, svgOrigin: "160 160" }}, {{ scale: 1.30, opacity: 0.08, svgOrigin: "160 160", duration: Math.min(4.2, dur), ease: "sine.out" }}, t0 + 0.35);
    }} else if (m.type === "versus_duel") {{
      tl.fromTo("#b" + i + "-d1", {{ opacity: 0, x: -32 }}, {{ opacity: 1, x: 0, duration: 0.48, ease: "power3.out" }}, t0 + 0.20);
      tl.fromTo("#b" + i + "-dm1", {{ scaleX: 0 }}, {{ scaleX: 0.78, duration: 0.95, ease: "power2.out" }}, t0 + 0.50);
      tl.fromTo("#b" + i + "-d2", {{ opacity: 0, x: 32 }}, {{ opacity: 1, x: 0, duration: 0.48, ease: "power3.out" }}, t0 + Math.min(1.55, dur * 0.35));
      tl.fromTo("#b" + i + "-dm2", {{ scaleX: 0 }}, {{ scaleX: 0.64, duration: 0.95, ease: "power2.out" }}, t0 + Math.min(1.85, dur * 0.42));
    }} else if (m.type === "interactive_closer") {{
      if (m.mode === "pause_specs") {{
        const sc = m.spec_count || 4;
        for (let si = 0; si < sc; si++) {{
          tl.fromTo("#b" + i + "-sp-" + si, {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.38, ease: "power2.out" }}, t0 + 0.25 + si * 0.24);
        }}
      }} else {{
        tl.fromTo("#b" + i + "-va", {{ opacity: 0, scale: 0.84 }}, {{ opacity: 1, scale: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.28);
        tl.fromTo("#b" + i + "-vb", {{ opacity: 0, scale: 0.84 }}, {{ opacity: 1, scale: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.48);
        tl.to("#b" + i + "-va", {{ scale: 1.05, duration: 0.45, ease: "sine.inOut" }}, t0 + 1.4);
        tl.to("#b" + i + "-va", {{ scale: 1.0, duration: 0.45, ease: "sine.inOut" }}, t0 + 1.85);
      }}
    }}
  }});

  // 5) Bottom-anchored Word-by-Word Karaoke CC (concrete hex colors for deterministic GSAP sets)
  CFG.cc.forEach((p) => {{
    tl.set("#" + p.id, {{ opacity: 1 }}, p.start);
    tl.set("#" + p.id, {{ opacity: 0 }}, p.end);
    p.words.forEach((w) => {{
      const el = document.getElementById(w.id);
      if (!el) return;
      if (CFG.template === "cinema_spotlight") {{
        tl.set(el, {{ color: POP, borderBottom: "4px solid " + POP, scale: 1.05 }}, w.start);
        tl.set(el, {{ color: "#f4f6fb", borderBottom: "4px solid transparent", scale: 1.0 }}, w.end);
      }} else {{
        tl.set(el, {{ backgroundColor: POP, color: ON_POP, scale: 1.06 }}, w.start);
        tl.set(el, {{ backgroundColor: "transparent", color: "#f4f6fb", scale: 1.0 }}, w.end);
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
