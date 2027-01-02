"""AI HyperFrames Creative Director: generates 100% bespoke HTML + CSS + SVG + GSAP Reels per story.

Instead of recycling static templates or boxed info-cards, this module turns
Gemini / Groq into a live motion-graphics director that invents a completely
unique visual language, custom per-frame choreography, animated inline SVGs,
typography treatments, and scene transitions tailored to each individual story
and its exact TTS beat timestamps.

Every AI-generated composition is strictly validated (zero external URLs, zero
script injection, zero non-deterministic timers/randomness, verified scene IDs,
optional ``node --check`` JS syntax verification, and hard scene-window
visibility locks so HyperFrames' parallel non-linear frame seeker never bleeds
scenes). If no AI key is available or validation fails, callers cleanly fall
back to the procedural engine.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import shutil
import subprocess
import time
from typing import Any

from poster.ai.llm import call_gemini_json, call_groq_json
from poster.config import parse_bool_env
from poster.content.reel_styles import get_delivery_style_profile

LOGGER = logging.getLogger(__name__)

VALID_CAPTION_MODES: tuple[str, ...] = (
    "studio_grid_flip",
    "glass_blue_flip",
    "amber_word_top",
    "hormozi_pop",
    "liquid_glass_pill",
    "zine_marker",
    "figma_motion_dark",
    "figma_motion_editorial",
    "cinema_bot",
    "paper_ink",
    "hud_top",
    "bold_pill_bot",
)

# Visual creative directions the AI Director invents from / remixes per story
# (anchored in our Reference Motion-Design Style Sheet: alternating light/dark grids,
# single crisp focal objects, recreated OS/IDE UI, 3D card decks, curved magenta callouts).
CREATIVE_DIRECTION_SEEDS: tuple[str, ...] = (
    "Dual-Polarity Editorial Motion Studio (alternating #0B0B0D dark grid & #F6F7F8 light grid flips, recreated macOS/IDE windows, 3D angled card decks, curved #E63B7A magenta SVG leader arrows)",
    "Live Hacker Terminal & Animated Architecture Blueprint (glowing dark studio terminal with live typing `$ cli`, magenta command underlines, interactive approval modals, animated SVG node graph)",
    "Redacted Classified Detective Dossier (light/dark grid flips, sliding black redaction bars, magnifying lens zoom, curved #E63B7A ink annotations & evidence Polaroid fan)",
    "Apple Liquid Glass Keynote Showcase (dark studio volumetric spotlight opener flipping to crisp #F6F7F8 light grid with 3D perspective spec deck & floating glass panes)",
    "3D Perspective Timeline & Scrubber Breakdown (tilted wall of floating preview frames, 3D angled 0s/10s/20s/30s frame stack, live playhead scrubber & pulsing audio waveform bars)",
    "Group-Chat / Notification Drama + Native OS UI (oversized macOS/iOS notification cards, live incoming chat bubbles popping in sync with beats, interactive toggle switches, clean Light Mode verdict closer)",
    "Vox / NYT Documentary Paper Cutout (textured off-white grid, animated coral/amber highlighter sweeping across verified quotes, crisp numbered timeline track)",
    "Arcade Versus Arena & Power Meter (dark studio 3D showdown flipping to crisp light comparison ledger, animated VS lightning SVG, clashing stat bars)",
    "Orbital Mission Control & Sci-Fi Telemetry (dark studio volumetric horizon, animated SVG orbital arc & live odometer telemetry, clean Light Mode mission brief closer)",
    "Swiss Poster Kinetic Typography & Split Collage (bold geometric type masks, diagonal clip-path polarity wipes, tactile full-bleed photo slams)",
)

# Security & HyperFrames determinism blocklists
_UNSAFE_HTML_RE = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|link|meta|base|form)\b"
    r"|on[a-z]{2,20}\s*="
    r"|javascript\s*:"
    r"|https?://",
    re.I,
)
_UNSAFE_CSS_RE = re.compile(
    r"@import\b|expression\s*\(|javascript\s*:|https?://|</\s*style",
    re.I,
)
_UNSAFE_JS_RE = re.compile(
    r"</\s*script"
    r"|\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|eval|Function|importScripts)\s*\("
    r"|\b(?:setTimeout|setInterval|requestAnimationFrame)\s*\("
    r"|\b(?:Date\.now|performance\.now|Math\.random)\s*\("
    r"|\btl\.play\s*\("
    r"|window\.location|document\.cookie|localStorage|sessionStorage",
    re.I,
)


def should_use_ai_hyperframes_director() -> bool:
    """Enable AI HyperFrames authoring when not in strict source mode and an AI key is set."""
    if parse_bool_env("ENABLE_AI_HYPERFRAMES_DIRECTOR", "true") != "true":
        return False
    if parse_bool_env("STRICT_SOURCE_MODE", "true") == "true":
        return False
    return bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GROQ_API_KEY", "").strip())


def _check_js_syntax_with_node(js_code: str) -> tuple[bool, str]:
    """Run ``node --check`` on the wrapped GSAP choreography when Node.js is available."""
    node_bin = shutil.which("node")
    if not node_bin:
        return True, "node-not-installed"
    wrapped = (
        "(function(){\n"
        "const CFG = {}; const tl = {}; const totalDur = 30; const beatCount = 6; const b = (i) => ({start:0,end:5});\n"
        f"{js_code}\n"
        "})();\n"
    )
    try:
        res = subprocess.run(
            [node_bin, "--input-type=commonjs", "--check"],
            input=wrapped,
            capture_output=True,
            text=True,
            timeout=8,
        )
        if res.returncode == 0:
            return True, "ok"
        err_tail = (res.stderr or res.stdout or "syntax error").strip()[:220]
        return False, err_tail
    except Exception as exc:
        LOGGER.debug("[AI HyperFrames] node syntax check skipped (%s).", type(exc).__name__)
        return True, "skipped"


def _strip_code_fences(raw: str) -> str:
    txt = str(raw or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    return txt.strip()


def validate_ai_hyperframes_bundle(
    raw: dict[str, Any],
    *,
    beat_count: int,
    available_images: list[str | None],
    check_js_syntax: bool = True,
) -> dict[str, Any] | None:
    """Validate and sanitize an AI-authored HyperFrames HTML/CSS/GSAP composition.

    Returns a normalized world bundle dict ready for ``build_hyperframes_project``,
    or ``None`` if any determinism, safety, or structural invariant is violated.
    """
    if not isinstance(raw, dict):
        return None

    world_html = _strip_code_fences(raw.get("world_html") or "")
    custom_css = _strip_code_fences(raw.get("custom_css") or "")
    gsap_js = _strip_code_fences(raw.get("gsap_js") or "")
    concept = re.sub(r"\s+", " ", str(raw.get("concept_name") or "AI Custom Direction")).strip()[:64]
    visual_theme = str(raw.get("visual_theme") or "dark").strip().lower()
    if visual_theme not in {"dark", "light"}:
        visual_theme = "dark"

    caption_mode = str(raw.get("caption_mode") or "").strip().lower()
    if caption_mode not in VALID_CAPTION_MODES:
        caption_mode = "studio_grid_flip"

    raw_scene_themes = raw.get("scene_themes") if isinstance(raw.get("scene_themes"), list) else []
    scene_themes: list[str] = []
    for i in range(beat_count):
        cand = str(raw_scene_themes[i]).strip().lower() if i < len(raw_scene_themes) else ""
        if cand in {"dark", "light"}:
            scene_themes.append(cand)
        elif caption_mode in {"studio_grid_flip", "glass_blue_flip"}:
            # Default reference rhythm: dark opener -> alternating chapter flips -> light closer
            scene_themes.append("light" if (i == beat_count - 1 or i % 2 == 1) else "dark")
        else:
            scene_themes.append(visual_theme)

    if len(world_html) < 180 or len(custom_css) < 120 or len(gsap_js) < 80:
        LOGGER.warning("[AI HyperFrames] Rejected undersized AI composition (html=%d, css=%d, js=%d).", len(world_html), len(custom_css), len(gsap_js))
        return None

    if _UNSAFE_HTML_RE.search(world_html):
        LOGGER.warning("[AI HyperFrames] Rejected unsafe HTML pattern in AI composition.")
        return None
    if _UNSAFE_CSS_RE.search(custom_css):
        LOGGER.warning("[AI HyperFrames] Rejected unsafe CSS pattern in AI composition.")
        return None
    if _UNSAFE_JS_RE.search(gsap_js):
        LOGGER.warning("[AI HyperFrames] Rejected unsafe or non-deterministic JS pattern in AI composition.")
        return None

    # Verify every beat scene ID exists in the generated HTML so no beat renders empty!
    missing_scenes = [
        i
        for i in range(beat_count)
        if not re.search(rf"""id\s*=\s*["']scene-{i}["']""", world_html)
    ]
    if missing_scenes:
        LOGGER.warning("[AI HyperFrames] Rejected composition missing scene IDs: %s", missing_scenes)
        return None

    # Verify all local ./beat_XX.jpg references actually exist on disk; replace missing refs safely.
    valid_imgs = {f for f in available_images if f}
    fallback_img = next((f for f in available_images if f), None)

    def _fix_img_src(match: re.Match[str]) -> str:
        quote_ch = match.group(1)
        fname = match.group(2)
        if fname in valid_imgs:
            return match.group(0)
        if fallback_img:
            return f"src={quote_ch}./{fallback_img}{quote_ch}"
        return f"src={quote_ch}{quote_ch}"

    world_html = re.sub(r"""src\s*=\s*(["'])\./(beat_\d+\.jpg)\1""", _fix_img_src, world_html)

    if "tl." not in gsap_js:
        LOGGER.warning("[AI HyperFrames] Rejected composition whose GSAP script never animates `tl`.")
        return None

    if check_js_syntax:
        ok, err = _check_js_syntax_with_node(gsap_js)
        if not ok:
            LOGGER.warning("[AI HyperFrames] Rejected JS syntax error from AI Director: %s", err)
            return None

    # Wrap AI HTML in a guaranteed 1080x1920 root container with clean CSS isolation.
    safe_concept = html.escape(concept)
    wrapped_html = (
        f'<div class="ai-hf-world" data-ai-concept="{safe_concept}" data-theme="{visual_theme}">\n'
        f"{world_html}\n"
        f"</div>"
    )

    base_bg = "#f6f7f8" if visual_theme == "light" else "#0b0b0d"
    base_fg = "#111111" if visual_theme == "light" else "#f8fafc"
    wrapped_css = f"""
  .ai-hf-world {{
    position: relative; width: 1080px; height: 1920px; overflow: hidden;
    background: {base_bg}; color: {base_fg}; perspective: 1400px;
  }}
  .ai-hf-world [id^="scene-"] {{
    position: absolute; inset: 0; opacity: 0; visibility: hidden;
  }}
  .hf-grid-dark {{
    background-color: #0b0b0d;
    background-image:
      linear-gradient(rgba(255, 255, 255, 0.036) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255, 255, 255, 0.036) 1px, transparent 1px);
    background-size: 48px 48px;
    color: #f8fafc;
  }}
  .hf-grid-light {{
    background-color: #f6f7f8;
    background-image:
      linear-gradient(rgba(17, 17, 17, 0.055) 1px, transparent 1px),
      linear-gradient(90deg, rgba(17, 17, 17, 0.055) 1px, transparent 1px);
    background-size: 48px 48px;
    color: #111111;
  }}
  .hf-grid-ice {{
    background-color: #ebf3fa;
    background-image:
      linear-gradient(rgba(37, 99, 235, 0.07) 1px, transparent 1px),
      linear-gradient(90deg, rgba(37, 99, 235, 0.07) 1px, transparent 1px);
    background-size: 48px 48px;
    color: #0f172a;
  }}
  {custom_css}
"""

    scene_themes_js = json.dumps(scene_themes)
    caption_polarity_rail = ""
    if caption_mode in {"studio_grid_flip", "glass_blue_flip"}:
        box_rgb = "59, 130, 246" if caption_mode == "glass_blue_flip" else "217, 107, 67"
        dark_handle = "#090b0e" if caption_mode == "glass_blue_flip" else "#0b0b0d"
        caption_polarity_rail = f"""
  // Deterministic dark <-> light caption ink inversion synced to each beat's background polarity
  const sceneThemes = {scene_themes_js};
  const capStage = document.getElementById("top-captions");
  if (capStage) {{
    for (let i = 0; i < beatCount; i++) {{
      const isLight = sceneThemes[i] === "light";
      const pos = i === 0 ? 0 : b(i).start;
      tl.set(capStage, {{
        "--cap-ink": isLight ? "#111111" : "#f8fafc",
        "--cap-dim": isLight ? "#7a808d" : "#7b8290",
        "--cap-box-bg": isLight ? "rgba({box_rgb}, 0.10)" : "rgba({box_rgb}, 0.14)",
        "--cap-handle-bg": isLight ? "#ffffff" : "{dark_handle}",
        "--cap-shadow": isLight ? "none" : "0 8px 26px rgba(0, 0, 0, 0.72)"
      }}, pos);
    }}
  }}
"""

    # Wrap AI GSAP choreography with deterministic scene visibility rails + safe try/catch
    # so non-linear HyperFrames seeking NEVER shows overlapping scenes or blank frames!
    wrapped_js = f"""
  const beatCount = {beat_count};
  const b = (i) => CFG.beats[i] || {{ start: i * 5, end: (i + 1) * 5 }};

  // Hard deterministic scene visibility rails (guarantees exact frame-accurate scene isolation on seek)
  for (let i = 0; i < beatCount; i++) {{
    const sc = document.getElementById("scene-" + i);
    if (!sc) continue;
    const st = b(i).start;
    const en = b(i).end;
    if (i === 0) {{
      tl.set(sc, {{ autoAlpha: 1 }}, 0);
    }} else {{
      tl.set(sc, {{ autoAlpha: 0 }}, 0);
      tl.set(sc, {{ autoAlpha: 1 }}, st);
    }}
    if (i < beatCount - 1) {{
      tl.set(sc, {{ autoAlpha: 0 }}, en);
    }}
  }}
{caption_polarity_rail}
  // AI-Directed custom per-frame GSAP choreography
  try {{
{gsap_js}
  }} catch (aiErr) {{
    console.warn("AI GSAP choreography warning:", aiErr);
  }}

  // Re-assert hard scene cutoffs after AI tweens so exit fades never bleed across beats
  for (let i = 0; i < beatCount - 1; i++) {{
    const sc = document.getElementById("scene-" + i);
    if (sc) {{
      tl.set(sc, {{ autoAlpha: 0 }}, b(i).end + 0.001);
    }}
  }}
"""

    slug = re.sub(r"[^a-z0-9]+", "-", concept.lower()).strip("-")[:36] or "custom"
    return {
        "html": wrapped_html,
        "css": wrapped_css,
        "js": wrapped_js,
        "caption_mode": caption_mode,
        "scene_themes": scene_themes,
        "concept_name": concept,
        "signature": f"ai-director:{slug}",
        "is_ai_directed": True,
    }


def _build_ai_hyperframes_prompts(
    *,
    topic: dict[str, Any],
    reel_script: dict[str, Any],
    beat_windows: list[tuple[float, float]],
    beat_image_files: list[str | None],
    tokens: dict[str, str],
    handle: str,
) -> tuple[str, str]:
    beats = list(reel_script.get("beats") or [])[: len(beat_windows)]
    delivery_style = str(reel_script.get("delivery_style") or "breaking_hot_buzz")
    story_format = str(reel_script.get("story_format") or "dynamic_story")
    profile = get_delivery_style_profile(delivery_style)
    is_rumor = bool(topic.get("is_rumor"))
    is_sensitive = delivery_style == "sensitive_serious"

    gh_repo = topic.get("github_repo") if isinstance(topic.get("github_repo"), dict) else None
    hf_model = topic.get("hf_model") if isinstance(topic.get("hf_model"), dict) else None
    is_repo_showcase = bool(gh_repo or hf_model or "github" in str(topic.get("source") or "").lower())

    # Pick 3 distinct creative inspiration directions deterministically from story title hash so AI explores wildly different worlds!
    h_val = sum(ord(c) * (idx + 1) for idx, c in enumerate(str(topic.get("text") or "tech")))
    insp = [
        CREATIVE_DIRECTION_SEEDS[(h_val + k * 3) % len(CREATIVE_DIRECTION_SEEDS)]
        for k in range(3)
    ]

    scene_briefs = []
    for i, ((st, en), beat) in enumerate(zip(beat_windows, beats, strict=False)):
        img_file = beat_image_files[i] if i < len(beat_image_files) else None
        scene_briefs.append({
            "scene_id": f"scene-{i}",
            "index": i,
            "kind": beat.get("kind") or f"beat_{i}",
            "start_sec": round(float(st), 3),
            "end_sec": round(float(en), 3),
            "duration_sec": round(max(0.5, float(en) - float(st)), 3),
            "spoken_voiceover": str(beat.get("spoken") or ""),
            "visual_idea": str(beat.get("visual_idea") or ""),
            "kicker": str(beat.get("kicker") or ""),
            "banner_or_title": str(beat.get("banner") or beat.get("title") or beat.get("chip_text") or beat.get("prompt_line") or ""),
            "details": beat.get("bullets") or beat.get("specs") or [],
            "stat": str(beat.get("stat") or ""),
            "stat_label": str(beat.get("stat_label") or ""),
            "sub_fact": str(beat.get("sub_fact") or ""),
            "left_vs_right": (
                {"left_label": beat.get("left_label"), "left": beat.get("left_text"), "right_label": beat.get("right_label"), "right": beat.get("right_text")}
                if beat.get("left_text")
                else None
            ),
            "vote_options": (
                {"prompt": beat.get("prompt_line"), "a": beat.get("option_a"), "b": beat.get("option_b")}
                if beat.get("option_a")
                else None
            ),
            "local_image_file": f"./{img_file}" if img_file else None,
        })

    available_fonts = (
        "'Inter', 'Plus Jakarta Sans', 'Space Grotesk', 'JetBrains Mono', 'Anton', 'Syne', 'Playfair Display', 'Instrument Serif'"
    )

    repo_playbook = ""
    if is_repo_showcase:
        repo_playbook = (
            "\nSPECIALIZED GITHUB REPO / OPEN-SOURCE SHOWCASE PLAYBOOK (ACTIVE FOR THIS STORY!):\n"
            "Use our high-converting open-source showcase visual grammar (never show tiny unreadable raw screenshots!):\n"
            "- **Persistent Anchored macOS Browser Frame (`~86%` width, `y: 420px..1740px`)**: Include macOS traffic-light dots "
            "+ a centered dark pill address bar (`github.com/<owner>/<repo>` or `huggingface.co/<model>`) over a sleek dark "
            "cosmic-slate horizon (`#0D1017` subtle glowing rim) OR crisp `.hf-grid-dark` / `.hf-grid-ice` dual-polarity background, "
            "with a clean minimal top brand bar (`@thechronobyte` left, repo/project slug right).\n"
            "- **Preferred Caption Modes for Repos**: `amber_word_top` (box-free crisp white sentence-case with warm Rust/amber `#E8843C` "
            "emphasis — leaves the full browser frame super clean!) OR `glass_blue_flip` (4-circle electric-blue `#3B82F6` selection box).\n"
            "- **Beat 0 & Final Scene (Seamless Replay Loop!)**: Render a **Stylized Mobile-Readable GitHub README Hero** inside the "
            "browser frame — custom SVG project emblem + bold repo slug + crisp 2-line tagline + authentic **Shields.io-style pill badges** "
            "(verified stars, language, license, release/architecture) + framed preview image (`./beat_00.jpg` if present) + crisp bolded "
            "feature highlights.\n"
            "- **Numbers / Benchmark Beat**: Swap the browser interior to a crisp `BENCHMARK / SCALE` comparison card with thick horizontal "
            "rounded bars (muted lavender `#9CA3E8` baseline vs vivid `#E8843C` or `--pop` hero bar), animated fill, giant verified delta "
            "callout, and honest context footnote.\n"
            "- **Architecture / Live Demo Beats**: Transform the browser interior into an **interactive desktop/terminal feature sandbox** "
            "(live typing `$ cli` snippet, animated SVG architecture node/layer stack on `.hf-grid-ice`, or animated cursor-driven feature "
            "preview tagged `Illustration`), PLUS optionally a dimmed GitHub repo file-tree (`architecture_dirs`, `Star / Fork` counters) "
            "behind a foreground **`⚖️ <License>` popover card** highlighting `'free & open source'` in amber!\n"
        )

    system_prompt = (
        "You are an AWARD-WINNING Motion Graphics Creative Director & HyperFrames Engineer for @thechronobyte.\n"
        "Your mission: Author a **100% BESPOKE, VIRAL-CRAFT, ONE-OF-A-KIND 1080x1920 vertical Instagram Reel** "
        "in raw HTML5 + CSS3 + Inline SVG + GSAP 3.12 that uses the FULL creative power of HyperFrames.\n\n"
        "REFERENCE MOTION-DESIGN CRAFT SHEET (STUDIED FROM TOP VIRAL TECH REELS — APPLY THE CRAFT, NEVER COPY CONTENT!):\n"
        "1. **ANTI-BORING-TEMPLATE & SINGLE FOCAL OBJECT RULE**:\n"
        "   - NEVER build generic PowerPoint slides or cramped stacked bullet boxes!\n"
        "   - Give EVERY scene (`#scene-0`..`#scene-N`) **ONE bold, iconic, bespoke animated centerpiece** in the center/lower "
        "two-thirds (`y: 440px..1640px`) with generous breathing room so the eye locks onto it instantly.\n"
        "2. **DUAL-POLARITY LIGHT ↔ DARK CHAPTER FLIPS (`scene_themes`)**:\n"
        "   - Built-in subtle grid background classes are available: `.hf-grid-dark` (`#0B0B0D` subtle grid), `.hf-grid-light` "
        "(`#F6F7F8` subtle grid), and `.hf-grid-ice` (`#EBF3FA` icy-blue technical grid).\n"
        "   - Intentionally flip polarity across narrative chapters (e.g., Dark studio 3D opener → Light grid breakdown → Dark "
        "UI/terminal/glass demo → Icy-blue/Light exploded diagram → Dark proof → Crisp Light Mode transparent caveat closer)! "
        "Return exact `scene_themes: [\"dark\", \"light\", ...]` matching each scene so `studio_grid_flip` / `glass_blue_flip` "
        "upper-third captions automatically invert ink cleanly on every beat!\n"
        "3. **HIGH-CRAFT BESPOKE VISUAL PRIMITIVES (MIX FRESHLY PER STORY!)**:\n"
        "   - **Dark Studio 3D Hero Opener**: Dramatic volumetric dark stage over `./beat_00.jpg` or glowing vector emblem, subtle "
        "ground mist/glow, slow cinematic zoom.\n"
        "   - **Recreated Native OS / IDE / Liquid-Glass UI**: Frosted translucent glass windows (`backdrop-filter: blur(22px)` + "
        "1px inner glass rim), oversized macOS Finder folders, live typing `$ cli` terminal windows with `#E63B7A` hot-pink command "
        "underlines, interactive permission modals (`Allow ...?`), animated cursor dragging a slider or clicking a toggle switch, "
        "curved `#E63B7A` magenta SVG leader arrows + crisp numeric annotations.\n"
        "   - **3D Perspective Card Decks & Exploded Layer Stacks**: `perspective(1200px) rotateY(-16deg) rotateX(8deg)` fanning cards, "
        "3D angled timeline frame stacks (`0s / 10s / 20s / 30s`), or 3D exploded hardware/software architecture stacks on `.hf-grid-ice`.\n"
        "   - **Live Waveforms, Scrubbers & Benchmark Bars**: Animated `0s–6s` playhead scrubbers, pulsing audio waveform bars, "
        "thick rounded comparison bars (`#9CA3E8` vs `#E8843C`/`--pop`), and clean Light Mode transparent caveat or Instagram "
        "Comments CTA closer!\n"
        "   - Keep motion ALIVE every ~2 seconds (continuous subtle zooms, cursor motion, SVG `strokeDashoffset` drawing, "
        "3D card fans, `clipPath` reveals, progress fills — ZERO dead static frames!).\n"
        + repo_playbook
        + "\nSTRICT HYPERFRAMES & SAFE-ZONE TECHNICAL CONTRACT (MUST OBEY 100%):\n"
        "1. CANVAS & SAFE ZONES: Canvas is strictly `1080px x 1920px`. Keep all critical text inside `left >= 64px`, "
        "`right <= 968px` (leaves 112px on right for Instagram Like/Comment/Share buttons), `top >= 110px`, `bottom <= 1650px`.\n"
        "2. CAPTION NON-COLLISION ZONE: Kinetic synced captions are rendered AUTOMATICALLY on top of your world!\n"
        "   - Pick ONE `caption_mode` from: "
        + ", ".join(VALID_CAPTION_MODES)
        + ".\n"
        "   - **PREFERRED UPPER-THIRD MODES** (`studio_grid_flip` coral 2-dot box with auto dark/light flip, `glass_blue_flip` "
        "blue 4-dot box with auto dark/light flip, `amber_word_top` box-free amber keyword highlight, `figma_motion_dark`, "
        "`figma_motion_editorial`, `liquid_glass_pill`, `paper_ink`, `zine_marker`, `hud_top`): render captions at `top: 184px..415px` "
        "-> keep your hero focal object cleanly in `y: 440px..1660px`!\n"
        "   - Bottom modes (`cinema_bot`, `bold_pill_bot`, `hormozi_pop`) render captions at `top: 1355px..1565px` -> keep main "
        "visuals in `y: 160px..1300px`!\n"
        "3. EXACT SCENE STRUCTURE: `world_html` MUST contain one container per beat with exact IDs `id=\"scene-0\"`, "
        "`id=\"scene-1\"`, ..., `id=\"scene-{N-1}\"` (each is `position: absolute; inset: 0;`). You may also include persistent "
        "brand chrome or ambient layers outside the scenes.\n"
        "4. DETERMINISTIC PAUSED GSAP TIMELINE (`tl`): HyperFrames seeks frames in parallel out of order!\n"
        "   - Animate ONLY using the pre-created paused GSAP timeline variable `tl` and helper `b(i)` (`b(i).start`, `b(i).end`) "
        "and `totalDur`.\n"
        "   - ALWAYS place animations at absolute positions like `b(i).start + 0.15` (never rely on relative chaining across beats).\n"
        "   - NEVER use `setTimeout`, `setInterval`, `requestAnimationFrame`, `Date.now()`, `performance.now()`, `Math.random()`, "
        "`fetch()`, `eval()`, `tl.play()`, or external URLs (`http://` / `https://`).\n"
        "   - Use ONLY local `./beat_XX.jpg` paths listed in the beat specs for `<img>` tags (always styled `object-fit: cover`).\n"
        "   - NEVER put `<script>`, `<iframe>`, or inline `on*=` handlers inside `world_html`.\n"
        "   - Use CSS variables `--pop`, `--pop-rgb`, `--on-pop`, `--wash-rgb` alongside crisp editorial neutrals (`#0B0B0D`, "
        "`#F6F7F8`, `#EBF3FA`, `#D96B43`, `#E63B7A`, `#3B82F6`, `#E8843C`).\n"
        f"   - Available loaded Google Fonts: {available_fonts}.\n"
        "5. FACTUAL ACCURACY, RUMOR & SENSITIVE GUARD:\n"
        "   - Display ONLY verified facts, numbers, repo slugs, licenses, and claims from the supplied data — invent ZERO fake numbers or claims.\n"
        "   - If IS_RUMOR is true, visibly stamp `RUMOR` / `UNCONFIRMED LEAK` on Scene 0 and remind viewers it is unconfirmed.\n"
        "   - If SENSITIVE_SERIOUS is true, use respectful documentary typography and ZERO jokes or flippant emojis.\n"
        "   - On the final scene, include the transparent caveat / verdict + interactive prompt + DM-share CTA (`share_trigger`) + handle (`@thechronobyte`).\n\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "concept_name": "2-5 word name of the bespoke visual world you invented",\n'
        '  "visual_theme": "dark|light",\n'
        '  "caption_mode": "studio_grid_flip|glass_blue_flip|amber_word_top|...",\n'
        '  "scene_themes": ["dark", "light", "...one dark or light entry per scene matching its background polarity"],\n'
        '  "custom_css": "Complete rich CSS (valid syntax, no <style> tags, no https:// URLs)",\n'
        '  "world_html": "Complete rich HTML with ambient layers + #scene-0..#scene-N (valid HTML, inline SVGs encouraged, local ./beat_XX.jpg images, no <script>)",\n'
        '  "gsap_js": "Complete valid JS animating elements on `tl` using `b(i).start`, `b(i).end`, `totalDur` (no outer IIFE needed, no syntax errors)"\n'
        "}"
    )

    extra_meta_lines = []
    if gh_repo:
        extra_meta_lines.append(
            "VERIFIED_GITHUB_REPO_METADATA:\n"
            + json.dumps(
                {
                    "full_name": gh_repo.get("full_name"),
                    "stars_display": gh_repo.get("stars_display"),
                    "forks": gh_repo.get("forks"),
                    "stars_per_day": gh_repo.get("stars_per_day"),
                    "language": gh_repo.get("language"),
                    "license": gh_repo.get("license"),
                    "architecture_dirs": gh_repo.get("architecture_dirs"),
                    "entrypoint": gh_repo.get("entrypoint"),
                    "code_symbols": gh_repo.get("code_symbols"),
                    "dependencies": gh_repo.get("dependencies"),
                },
                ensure_ascii=False,
            )
        )
    if hf_model:
        extra_meta_lines.append(
            "VERIFIED_HUGGINGFACE_MODEL_METADATA:\n"
            + json.dumps(
                {
                    "model_id": hf_model.get("model_id"),
                    "likes_display": hf_model.get("likes_display"),
                    "downloads_display": hf_model.get("downloads_display"),
                    "pipeline_tag": hf_model.get("pipeline_tag"),
                    "params_display": hf_model.get("params_display"),
                    "architecture": hf_model.get("architecture") or hf_model.get("model_type"),
                    "layers": hf_model.get("layers"),
                    "context_length": hf_model.get("context_length"),
                    "license": hf_model.get("license"),
                },
                ensure_ascii=False,
            )
        )
    extra_meta_block = ("\n" + "\n".join(extra_meta_lines) + "\n") if extra_meta_lines else ""

    user_prompt = (
        f"STORY HEADLINE: {topic.get('text', '')}\n"
        f"SOURCE: {topic.get('source', 'Tech')} | TOPIC: {topic.get('topic_tag', 'Tech')}\n"
        f"DELIVERY_STYLE: {delivery_style} ({profile['label']})\n"
        f"STORY_FORMAT: {story_format}\n"
        f"IS_REPO_SHOWCASE: {'true' if is_repo_showcase else 'false'}\n"
        f"IS_RUMOR: {'true' if is_rumor else 'false'} | SENSITIVE_SERIOUS: {'true' if is_sensitive else 'false'}\n"
        f"HOOK_BADGE: {reel_script.get('hook_badge', '')}\n"
        f"INTERACTIVE_HOOK: {reel_script.get('interactive_hook', '')}\n"
        f"SHARE_TRIGGER: {reel_script.get('share_trigger', 'SEND TO A FRIEND ✈️')}\n"
        f"HANDLE: {handle}\n"
        f"ACCENT TOKENS: --pop={tokens['pop']}, --pop-rgb={tokens['pop_rgb']}, --on-pop={tokens['on_pop']}\n"
        f"{extra_meta_block}"
        f"CREATIVE INSPIRATION DIRECTIONS (invent your own fresh visual concept inspired by the best fit for THIS story):\n"
        f"  - {insp[0]}\n"
        f"  - {insp[1]}\n"
        f"  - {insp[2]}\n\n"
        f"EXACT SYNCED SCENES ({len(scene_briefs)} scenes — MUST include id='scene-0' through id='scene-{len(scene_briefs) - 1}'):\n"
        f"{json.dumps(scene_briefs, ensure_ascii=False, indent=2)}\n"
    )
    return system_prompt, user_prompt


def direct_ai_hyperframes_world(
    *,
    topic: dict[str, Any],
    reel_script: dict[str, Any],
    beat_windows: list[tuple[float, float]],
    beat_image_files: list[str | None],
    tokens: dict[str, str],
    handle: str = "@thechronobyte",
) -> dict[str, Any] | None:
    """Ask Gemini (or Groq fallback) to author a 100% bespoke HyperFrames HTML/CSS/SVG/GSAP Reel."""
    if not should_use_ai_hyperframes_director():
        return None

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not gemini_key and not groq_key:
        return None

    started = time.monotonic()
    sys_p, usr_p = _build_ai_hyperframes_prompts(
        topic=topic,
        reel_script=reel_script,
        beat_windows=beat_windows,
        beat_image_files=beat_image_files,
        tokens=tokens,
        handle=handle,
    )
    beat_count = len(beat_windows)

    if gemini_key:
        try:
            raw, provider = call_gemini_json(
                gemini_key,
                sys_p,
                usr_p,
                max_output_tokens=14000,
                temperature=0.95,
            )
            bundle = validate_ai_hyperframes_bundle(
                raw,
                beat_count=beat_count,
                available_images=beat_image_files,
            )
            if bundle is not None:
                LOGGER.info(
                    "[AI HyperFrames Director] %s authored bespoke world '%s' (captions=%s, scenes=%d, html=%dB, css=%dB, js=%dB) in %.2fs.",
                    provider,
                    bundle["concept_name"],
                    bundle["caption_mode"],
                    beat_count,
                    len(bundle["html"]),
                    len(bundle["css"]),
                    len(bundle["js"]),
                    time.monotonic() - started,
                )
                return bundle
        except Exception as error:
            LOGGER.warning("[AI HyperFrames Director] Gemini authoring skipped (%s, %.2fs).", type(error).__name__, time.monotonic() - started)

    if groq_key:
        try:
            raw, provider = call_groq_json(
                groq_key,
                sys_p,
                usr_p,
                max_output_tokens=8000,
                temperature=0.9,
            )
            bundle = validate_ai_hyperframes_bundle(
                raw,
                beat_count=beat_count,
                available_images=beat_image_files,
            )
            if bundle is not None:
                LOGGER.info(
                    "[AI HyperFrames Director] %s authored bespoke world '%s' (captions=%s, scenes=%d) in %.2fs.",
                    provider,
                    bundle["concept_name"],
                    bundle["caption_mode"],
                    beat_count,
                    time.monotonic() - started,
                )
                return bundle
        except Exception as error:
            LOGGER.warning("[AI HyperFrames Director] Groq authoring skipped (%s, %.2fs).", type(error).__name__, time.monotonic() - started)

    return None
