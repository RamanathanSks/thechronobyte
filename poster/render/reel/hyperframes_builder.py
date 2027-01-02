"""Orchestrate Chrono Byte's AI-Directed HyperFrames + GSAP Reel engine ($0/month).

Primary engine (`ai_director`):
  - Gemini / Groq acts as a live Motion Graphics Creative Director and authors
    100% bespoke HTML5 + CSS3 + Inline SVG + GSAP 3.12 compositions per story
    tailored to its exact TTS beat timestamps (`poster.render.reel.ai_director_hf`).

Automatic offline / emergency fallback (`dynamic`):
  - Procedural composer (`poster.render.reel.composer`) kicks in automatically
    when running offline (`STRICT_SOURCE_MODE=true` or no AI keys), when forced
    via `REEL_CINEMA_STYLE=dynamic`, or if an AI-authored composition fails
    validation or HyperFrames rendering.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from poster.news.topics import story_category_key
from poster.render.carousel.html import GOOGLE_FONTS_LINK
from poster.render.palette import derive_css_tokens
from poster.render.reel.ai_director_hf import direct_ai_hyperframes_world
from poster.render.reel.captions_kinetic import (
    KINETIC_CAPTIONS_CSS,
    group_kinetic_phrases,
    render_captions_markup,
)
from poster.render.reel.composer import build_dynamic_world_bundle
from poster.render.reel.hud import REEL_HEIGHT, REEL_WIDTH
from poster.utils.seeds import story_seed

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_STUDIO_DIR = _REPO_ROOT / "hyperframes_studio"

AI_DIRECTOR_STYLE_ID = "ai_director"
DYNAMIC_STYLE_ID = "dynamic"
REEL_WORLD_MODES: tuple[str, ...] = (AI_DIRECTOR_STYLE_ID, DYNAMIC_STYLE_ID)

_POLICY_RUMOR_RE = re.compile(
    r"\b(?:ftc|lawsuit|settlement|antitrust|ban|banned|court|leak|leaks|leaked|"
    r"rumor|rumors|rumour|privacy|policy|regulation|congress|senate|doj|eu\s+commission|"
    r"layoff|layoffs|investigation|subpoena|ruling|penalty|fine)\b",
    re.I,
)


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
    """Default to 'ai_director' (100% bespoke AI-authored HyperFrames) unless 'dynamic' is explicitly requested."""
    del topic
    env_override = os.getenv("REEL_CINEMA_STYLE", "").strip().lower()
    if env_override in REEL_WORLD_MODES:
        return env_override
    explicit = str(reel_script.get("cinema_style") or "").strip().lower()
    if explicit in REEL_WORLD_MODES:
        return explicit
    return AI_DIRECTOR_STYLE_ID


def _truncate(text: str, limit: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "").replace("==", "")).strip()
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or s[:limit]).strip() + "…"


def _detect_ui_domain(topic: dict, cat: str) -> str:
    text_blob = " ".join([
        str(topic.get("topic_tag") or ""),
        str(topic.get("text") or ""),
        str(topic.get("summary") or ""),
    ]).lower()
    if topic.get("is_rumor") or _POLICY_RUMOR_RE.search(text_blob):
        return "policy_rumor"
    if (
        cat == "mobile"
        or any(k in text_blob for k in (
            "iphone", "ios ", "android", "pixel ", "galaxy ", "oneplus", "smartphone", "app update", "toggle",
        ))
    ) and not any(k in text_blob for k in ("linux", "github", "open-source", "open source", "cli", "sdk", "api")):
        return "mobile"
    if cat in {"gaming", "space"} or any(k in text_blob for k in (
        "gpu", "cpu", "rtx", "ryzen", "chip", "silicon", "console", "playstation", "xbox", "nintendo", "rocket",
    )):
        return "hardware"
    return "dev"


def _extract_source_host(topic: dict) -> str:
    url = str(topic.get("source_url") or "").strip()
    if url:
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        if host:
            return host[:28]
    src = re.sub(r"[^a-z0-9]+", "", str(topic.get("source") or "chronobyte").lower())
    return f"{src or 'chronobyte'}.news"[:28]


def _extract_story_facts(topic: dict, beats: list[dict[str, Any]], beat_files: list[str | None]) -> dict[str, Any]:
    def _first_by_kind(kind: str, fallback_idx: int) -> dict[str, Any]:
        for b in beats:
            if isinstance(b, dict) and b.get("kind") == kind:
                return b
        return beats[fallback_idx] if 0 <= fallback_idx < len(beats) and isinstance(beats[fallback_idx], dict) else {}

    b0 = _first_by_kind("hook", 0)
    b1 = _first_by_kind("setup", 1)
    dive_beats = [b for b in beats if isinstance(b, dict) and b.get("kind") == "deep_dive"]
    b2 = dive_beats[0] if dive_beats else (beats[2] if len(beats) > 2 else {})
    b3 = _first_by_kind("numbers", len(beats) - 3)
    b4 = _first_by_kind("catch", len(beats) - 2)
    b5 = _first_by_kind("interactive", len(beats) - 1)

    seed = story_seed(topic)
    cat = story_category_key(topic)
    ui_domain = _detect_ui_domain(topic, cat)
    tag = str(topic.get("topic_tag") or "").strip()
    source = str(topic.get("source") or "Verified News").strip()
    source_host = _extract_source_host(topic)
    brand = tag if (tag and len(tag) <= 18) else source.split()[0][:18]
    slug = re.sub(r"[^a-z0-9]+", "-", brand.lower()).strip("-")[:18] or "chronobyte"
    headline = str(topic.get("text") or "Breaking Tech Update").strip()
    summary = str(topic.get("summary") or headline).strip()

    pub_dt = topic.get("published")
    date_short = pub_dt.strftime("%b %d, %Y").upper() if isinstance(pub_dt, datetime) else "VERIFIED"

    bullets = [_truncate(str(x), 92) for x in (b2.get("bullets") or []) if str(x).strip()]
    while len(bullets) < 3:
        bullets.append(_truncate(summary if len(bullets) == 0 else headline, 86))

    sc3 = b3.get("visual_scene") if isinstance(b3.get("visual_scene"), dict) else {}
    hero_stat = _truncate(str(b3.get("stat") or sc3.get("stat") or "NEW"), 14)
    hero_stat_lbl = _truncate(str(b3.get("stat_label") or sc3.get("label") or brand.upper()), 26)
    hero_sub = _truncate(str(b3.get("sub_fact") or sc3.get("footnote") or sc3.get("sub_fact") or summary), 124)

    bars = sc3.get("bars") if isinstance(sc3.get("bars"), list) and len(sc3.get("bars")) >= 2 else None
    if bars:
        cmp_a_lbl = _truncate(str(bars[0].get("label") or "Before"), 20)
        cmp_a_val = _truncate(str(bars[0].get("display") or "Prior"), 14)
        cmp_a_pct = max(18, min(95, int(bars[0].get("pct") or 40)))
        cmp_b_lbl = _truncate(str(bars[-1].get("label") or brand), 20)
        cmp_b_val = _truncate(str(bars[-1].get("display") or hero_stat), 14)
        cmp_b_pct = max(35, min(100, int(bars[-1].get("pct") or 100)))
        ratio = cmp_b_pct / max(1, cmp_a_pct)
        delta_badge = f"{ratio:.1f}× SCALE" if ratio >= 1.25 else "DIRECT DELTA"
    else:
        cmp_a_lbl, cmp_a_val, cmp_a_pct = "PRIOR BASELINE", "PREVIOUS", 38
        cmp_b_lbl, cmp_b_val, cmp_b_pct = brand.upper(), hero_stat, 96
        delta_badge = "NEW BENCHMARK" if any(c.isdigit() for c in hero_stat) else "KEY SHIFT"

    has_numeric_stat = bool(re.search(r"\d", hero_stat))
    compact_stat = re.sub(r"\s+billion\b", "B", hero_stat, flags=re.I)
    compact_stat = re.sub(r"\s+million\b", "M", compact_stat, flags=re.I)
    compact_stat = re.sub(r"\s+trillion\b", "T", compact_stat, flags=re.I)
    hero_slam = compact_stat if has_numeric_stat else brand.upper()[:12]
    hero_slam_sub = hero_stat_lbl if has_numeric_stat else ("UNCONFIRMED LEAK" if topic.get("is_rumor") else f"{source.upper()} · BRIEF")

    safe_flag_val = re.sub(r"[^A-Za-z0-9.$%×x+-]+", "-", compact_stat).strip("-")[:12]
    stat_flag = f"--stat {safe_flag_val}" if (has_numeric_stat and safe_flag_val) else "--live"
    terminal_cmd = _truncate(f"chronobyte inspect {slug} {stat_flag}", 42)
    b3_mode = "tank" if (ui_domain == "dev" or has_numeric_stat) else "pipeline"

    setup_label = _truncate(str(b1.get("chip_label") or "WHAT CHANGED"), 26)
    setup_text = _truncate(str(b1.get("chip_text") or summary), 124)
    receipt_cards = [
        {"k": "SOURCE", "tag": "RUMOR" if topic.get("is_rumor") else "VERIFIED", "v": f"{source} ({source_host}) · {date_short}"},
        {"k": setup_label, "tag": brand.upper()[:12], "v": _truncate(setup_text, 78)},
        {"k": hero_stat_lbl if has_numeric_stat else "KEY DETAIL", "tag": hero_stat[:12], "v": _truncate(bullets[0], 78)},
    ]

    img_slots = max(6, len(beats))
    imgs = [beat_files[i] if i < len(beat_files) else None for i in range(img_slots)]
    first_img = next((x for x in imgs if x), None)
    imgs = [x or first_img for x in imgs]

    tags: list[str] = []
    for t in (topic.get("matched_trends") or []):
        cl = re.sub(r"[^a-z0-9-]+", "-", str(t).lower()).strip("-")
        if cl and cl not in tags:
            tags.append(cl)
    year_tag = str(pub_dt.year if isinstance(pub_dt, datetime) else datetime.now(timezone.utc).year)
    for fb in (slug, "tech", "verified", year_tag):
        if fb and fb not in tags:
            tags.append(fb)

    return {
        "seed": seed,
        "category": cat,
        "ui_domain": ui_domain,
        "b3_mode": b3_mode,
        "brand": brand,
        "slug": slug,
        "monogram": re.sub(r"[^A-Za-z0-9]", "", brand)[:2].upper() or "CB",
        "source": source,
        "source_host": source_host,
        "date_short": date_short,
        "terminal_cmd": terminal_cmd,
        "headline": headline,
        "banner": _truncate(str(b0.get("banner") or headline), 52),
        "setup_label": setup_label,
        "setup_text": setup_text,
        "bullets": bullets[:3],
        "receipt_cards": receipt_cards,
        "stat": hero_stat,
        "stat_label": hero_stat_lbl,
        "stat_sub": hero_sub,
        "hero_slam": hero_slam,
        "hero_slam_sub": hero_slam_sub,
        "delta_badge": delta_badge,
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
        "cta_mode": str(b5.get("mode") or "vote").strip().lower(),
        "pause_title": _truncate(str(b5.get("pause_title") or "PAUSE FOR FULL BRIEF"), 32),
        "specs": list(b5.get("specs") or [])[:4],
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
    force_procedural: bool = False,
) -> Path:
    """Write a complete self-contained HyperFrames Reel project (AI Creative Director primary, procedural fallback)."""
    project_dir.mkdir(parents=True, exist_ok=True)
    studio = studio_dir or find_hyperframes_studio_dir()
    if studio is not None:
        gsap_src = studio / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        if gsap_src.is_file():
            shutil.copy2(gsap_src, project_dir / "gsap.min.js")

    tokens = derive_css_tokens(palette, "pubity_flash")
    requested_style = DYNAMIC_STYLE_ID if force_procedural else pick_cinema_style(topic, reel_script)
    beats = list(reel_script.get("beats") or [])[: len(beat_windows)]
    facts = _extract_story_facts(topic, beats, beat_image_files)

    pub_dt = topic.get("published")
    date_label = pub_dt.strftime("%a %b %d  9:41 AM") if isinstance(pub_dt, datetime) else "Fri Dec 19  9:41 AM"

    world: dict[str, Any] | None = None
    if requested_style == AI_DIRECTOR_STYLE_ID and not force_procedural:
        world = direct_ai_hyperframes_world(
            topic=topic,
            reel_script=reel_script,
            beat_windows=beat_windows,
            beat_image_files=beat_image_files,
            tokens=tokens,
            handle=handle,
        )
    if world is None:
        world = build_dynamic_world_bundle(topic, reel_script, facts, handle=handle, date_label=date_label)
        used_style = DYNAMIC_STYLE_ID
    else:
        used_style = AI_DIRECTOR_STYLE_ID

    world_accent = world.get("accent") if isinstance(world.get("accent"), dict) else None
    eff_pop = str(world_accent["pop"]) if world_accent else tokens["pop"]
    eff_pop_rgb = str(world_accent["pop_rgb"]) if world_accent else tokens["pop_rgb"]
    eff_on_pop = str(world_accent["on_pop"]) if world_accent else tokens["on_pop"]

    phrases = group_kinetic_phrases(word_timings, total_duration, beat_windows=beat_windows)
    captions_html = render_captions_markup(phrases, world["caption_mode"])

    beat_times = [
        {"idx": i, "start": round(float(s), 3), "end": round(float(e), 3)}
        for i, (s, e) in enumerate(beat_windows)
    ]
    payload = {
        "duration": round(float(total_duration), 3),
        "style": used_style,
        "aiDirected": bool(world.get("is_ai_directed")),
        "concept": str(world.get("concept_name") or ""),
        "deliveryStyle": str(reel_script.get("delivery_style") or ""),
        "storyFormat": str(reel_script.get("story_format") or ""),
        "blueprint": str(world.get("signature") or used_style),
        "beats": beat_times,
        "captions": phrases,
        "pop": eff_pop,
        "onPop": eff_on_pop,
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
    --pop: {eff_pop};
    --pop-rgb: {eff_pop_rgb};
    --on-pop: {eff_on_pop};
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
