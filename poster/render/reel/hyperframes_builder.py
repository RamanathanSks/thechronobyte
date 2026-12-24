"""Orchestrate 5 genuinely distinct HyperFrames + GSAP motion-graphics Reel worlds ($0/month).

Routes each verified story to the visual world that fits its actual subject:
  - Gaming / Movies / Major Reveals        -> `cinema_trailer_3d`  (full-bleed anamorphic cinema trailer)
  - Policy / Rumors / Industry Dispatches  -> `paper_docu_vox`     (bright warm newsprint Vox documentary)
  - CPUs / GPUs / Hardware / Space / Speed -> `neon_hud_hardware`  (midnight blueprint CAD + 270° radial gauge)
  - Software / AI / Dev / Open Source / OS -> `apple_keynote_3d`   (obsidian studio + 3D MacBook Pro zooms)
  - Smartphones / iOS / Android / Mobile   -> `kinetic_phone_glow` (volumetric fog + depth-layered iPhone Pro)
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from poster.render.carousel.html import GOOGLE_FONTS_LINK
from poster.render.palette import derive_css_tokens
from poster.render.reel.captions_kinetic import (
    KINETIC_CAPTIONS_CSS,
    group_kinetic_phrases,
    render_captions_markup,
)
from poster.render.reel.hud import REEL_HEIGHT, REEL_WIDTH
from poster.render.reel.worlds import CINEMA_STYLES, build_world_bundle
from poster.utils.seeds import story_seed

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_STUDIO_DIR = _REPO_ROOT / "hyperframes_studio"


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
    """Choose the visual world that naturally fits the story's domain (zero cookie-cutter clones)."""
    env_override = os.getenv("REEL_CINEMA_STYLE", "").strip().lower()
    if env_override in CINEMA_STYLES:
        return env_override
    explicit = str(reel_script.get("cinema_style") or "").strip().lower()
    if explicit in CINEMA_STYLES:
        return explicit

    seed = story_seed(topic)
    src_l = str(topic.get("source") or "").lower()
    text_blob = " ".join([
        str(topic.get("topic_tag") or ""),
        str(topic.get("text") or ""),
        str(topic.get("summary") or ""),
    ]).lower()
    blob = f"{src_l} {text_blob}"

    # 1) Gaming, Film, TV adaptations, Consoles -> Full-bleed Anamorphic Cinema Trailer!
    if any(k in blob for k in (
        "xbox", "playstation", "nintendo", "halo", "warcraft", "gta ", "doom", "movie",
        "show", "game", "gaming", "trailer", "polygon", "ign", "pc gamer", "steam", "esports",
    )):
        return "cinema_trailer_3d"

    # 2) Rumors, Policy, FTC, Court, Investigations -> Bright Cream Vox Paper Docu!
    if topic.get("is_rumor") or re.search(
        r"\b(?:ftc|lawsuit|settlement|antitrust|ban|court|leak|leaks|leaked|rumor|rumors|privacy|policy|regulation|congress|layoff|layoffs)\b",
        text_blob,
    ):
        return "paper_docu_vox"

    # 3) Smartphones, iOS, Android, Wearables -> Volumetric Color Fog + Depth-Layered iPhone Pro!
    if any(k in text_blob for k in (
        "iphone", "ios ", "android", "pixel ", "galaxy ", "oneplus", "smartphone",
        "phone", "mobile", "watch", "earbuds", "snapdragon",
    )) and not any(k in text_blob for k in ("linux desktop", "thin client", "windows")):
        return "kinetic_phone_glow"

    # 4) Hardware, CPUs, GPUs, Chips, Space/NASA, Speed Benchmarks -> Midnight Blueprint CAD HUD!
    if any(k in text_blob for k in (
        "cpu", "gpu", "rtx", "ryzen", "intel", "amd", "nvidia", "ghz", "mhz", "benchmark",
        "faster", "hardware", "nasa", "space", "rocket", "robot", "chip", "silicon", "ram", "ssd",
    )):
        return "neon_hud_hardware"

    # 5) Software, AI Tools, Open Source, Dev -> Obsidian 3D MacBook Keynote (alternating with Vox Paper!)
    if any(k in text_blob for k in (
        "github", "open-source", "open source", "linux", "macos", "windows", "openai",
        "claude", "gemini", "anthropic", "agent", "app", "browser", "developer", "ai ",
    )):
        return "apple_keynote_3d" if seed % 3 != 0 else "paper_docu_vox"

    return CINEMA_STYLES[seed % len(CINEMA_STYLES)]


def _truncate(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "").replace("==", "")).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


def _extract_story_facts(topic: dict, beats: list[dict[str, Any]], beat_files: list[str | None]) -> dict[str, Any]:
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
        cmp_a_lbl, cmp_a_val, cmp_a_pct = "Prior", "Baseline", 40
        cmp_b_lbl, cmp_b_val, cmp_b_pct = hero_stat_lbl, hero_stat, 100

    imgs = [beat_files[i] if i < len(beat_files) else None for i in range(6)]
    first_img = next((x for x in imgs if x), None)
    imgs = [x or first_img for x in imgs]

    tags: list[str] = []
    for t in (topic.get("matched_trends") or []):
        cl = re.sub(r"[^a-z0-9-]+", "-", str(t).lower()).strip("-")
        if cl and cl not in tags:
            tags.append(cl)
    pub_dt = topic.get("published")
    year_tag = str(pub_dt.year if isinstance(pub_dt, datetime) else datetime.now(timezone.utc).year)
    for fb in (re.sub(r"[^a-z0-9-]+", "-", brand.lower()).strip("-"), "tech", "verified", year_tag):
        if fb and fb not in tags:
            tags.append(fb)

    return {
        "brand": brand,
        "monogram": re.sub(r"[^A-Za-z0-9]", "", brand)[:2].upper() or "CB",
        "source": source,
        "headline": headline,
        "banner": _truncate(str(b0.get("banner") or headline), 48),
        "setup_label": _truncate(str(b1.get("chip_label") or "WHAT CHANGED"), 26),
        "setup_text": _truncate(str(b1.get("chip_text") or summary), 112),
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
        "upside_txt": _truncate(str(b4.get("left_text") or summary), 104),
        "catch_lbl": _truncate(str(b4.get("right_label") or "THE CATCH"), 22),
        "catch_txt": _truncate(str(b4.get("right_text") or "Real-world rollout and limits still apply."), 104),
        "prompt_q": _truncate(str(b5.get("prompt_line") or "WHAT DO YOU THINK?"), 44),
        "opt_a": _truncate(str(b5.get("option_a") or "BIG WIN 🔥"), 18),
        "opt_b": _truncate(str(b5.get("option_b") or "EASY SKIP 💀"), 18),
        "is_rumor": bool(topic.get("is_rumor")),
        "imgs": imgs,
        "tags": tags[:6],
    }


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
    """Write a complete self-contained HyperFrames 5-world motion-graphics Reel project."""
    project_dir.mkdir(parents=True, exist_ok=True)
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is not None:
        gsap_src = studio / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        if gsap_src.is_file():
            shutil.copy2(gsap_src, project_dir / "gsap.min.js")

    tokens = derive_css_tokens(palette, "pubity_flash")
    style = pick_cinema_style(topic, reel_script)
    beats = list(reel_script.get("beats") or [])[: len(beat_windows)]
    facts = _extract_story_facts(topic, beats, beat_image_files)

    pub_dt = topic.get("published")
    date_label = pub_dt.strftime("%a %b %d  9:41 AM") if isinstance(pub_dt, datetime) else "Fri Dec 19  9:41 AM"
    world = build_world_bundle(style, facts, handle=handle, date_label=date_label)

    phrases = group_kinetic_phrases(word_timings, total_duration, beat_windows=beat_windows)
    captions_html = render_captions_markup(phrases, world["caption_mode"])

    beat_times = [
        {"idx": i, "start": round(float(s), 3), "end": round(float(e), 3)}
        for i, (s, e) in enumerate(beat_windows)
    ]
    payload = {
        "duration": round(float(total_duration), 3),
        "style": style,
        "beats": beat_times,
        "captions": phrases,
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
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {REEL_WIDTH}px; height: {REEL_HEIGHT}px; overflow: hidden;
    color: #ffffff;
    font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  #root {{ position: relative; width: {REEL_WIDTH}px; height: {REEL_HEIGHT}px; overflow: hidden; }}
  .grad-fallback {{ background: radial-gradient(circle at 35% 35%, rgba(var(--pop-rgb), 0.48), #0c101a 75%); }}
  {KINETIC_CAPTIONS_CSS}
  {world['css']}
</style>
</head>
<body>
<div id="root" data-composition-id="root" data-width="{REEL_WIDTH}" data-height="{REEL_HEIGHT}" data-start="0" data-duration="{total_duration:.3f}" data-fps="30">
  {world['html']}
  {captions_html}
</div>

<script src="./gsap.min.js"></script>
<script>
(function() {{
  const CFG = {safe_json};
  const tl = gsap.timeline({{ paused: true }});
  const totalDur = CFG.duration;

  {world['js']}

  // Word-by-word kinetic captions synced to Edge-TTS millisecond boundaries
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
