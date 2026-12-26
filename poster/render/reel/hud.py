"""Reel HUD overlays: per-template CSS and transparent HTML documents for each beat.
"""
from __future__ import annotations

import html
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from poster.content.reel_script import REEL_TEMPLATES
from poster.render.browser import GOOGLE_FONTS_LINK, format_highlighted_text
from poster.render.fonts import load_font, wrap_text
from poster.render.palette import derive_css_tokens

REEL_WIDTH = 1080
REEL_HEIGHT = 1920


@lru_cache(maxsize=1)
def _load_base_hud_css() -> str:
    return Path(__file__).with_name("hud.css").read_text(encoding="utf-8")


@lru_cache(maxsize=16)
def _load_theme_css(template: str) -> str:
    name = template if template in REEL_TEMPLATES else "studio_glass"
    return (Path(__file__).parent / "themes" / f"{name}.css").read_text(encoding="utf-8")


def _hud_shared_css(tokens: dict[str, str], template: str, allow_remote_fonts: bool) -> str:
    """Build template-specific transparent 1080x1920 CSS for all 6 distinct viral Reel styles."""
    font_link = f'<link rel="stylesheet" href="{GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""
    root_vars = (
        f"  :root {{\n"
        f"    --reel-w: {REEL_WIDTH}px;\n"
        f"    --reel-h: {REEL_HEIGHT}px;\n"
        f"    --pop: {tokens['pop']};\n"
        f"    --pop-rgb: {tokens['pop_rgb']};\n"
        f"    --on-pop: {tokens['on_pop']};\n"
        f"    --wash-rgb: {tokens['wash_rgb']};\n"
        f"  }}\n"
    )
    return f"{font_link}\n<style>\n{root_vars}{_load_base_hud_css()}\n{_load_theme_css(template)}</style>"


def build_reel_hud_html_docs(
    topic: dict,
    reel_script: dict[str, Any],
    palette: dict,
    *,
    handle: str = "@thechronobyte",
    framed_flags: list[bool] | None = None,
    allow_remote_fonts: bool | None = None,
) -> list[str]:
    """Build transparent 1080x1920 HTML HUD overlays matched to the story's dynamic Reel template."""
    if allow_remote_fonts is None:
        allow_remote_fonts = os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() != "false"
    template = str(reel_script.get("template") or "studio_glass").strip().lower()
    if template not in REEL_TEMPLATES:
        template = "studio_glass"
    tokens = derive_css_tokens(palette, "pubity_flash")
    css = _hud_shared_css(tokens, template, allow_remote_fonts=allow_remote_fonts)
    is_rumor = bool(topic.get("is_rumor"))
    beats = reel_script.get("beats") or []
    flags = framed_flags if (framed_flags and len(framed_flags) >= len(beats)) else [False] * len(beats)
    docs: list[str] = []

    for idx, beat in enumerate(beats[:10]):
        kind = str(beat.get("kind") or "")
        kicker = html.escape(str(beat.get("kicker") or topic.get("topic_tag") or "TECH").upper())
        pill_cls = "pill rumor" if (is_rumor and idx == 0) else "pill"
        has_framed = bool(flags[idx])
        stage_cls = "stage-below-media" if has_framed else "stage-center"

        top_bar = (
            f'<div class="safe-top">'
            f'  <div class="{pill_cls}"><span class="dot"></span>{kicker}</div>'
            f'  <div class="handle-chip">{html.escape(handle)}</div>'
            f"</div>"
        )

        if kind == "hook":
            raw_banner = str(beat.get("banner") or topic.get("text") or "")
            hl_html = format_highlighted_text(raw_banner, highlight_class="hl")
            plain_len = len(raw_banner.replace("==", ""))
            if has_framed:
                fsize = 64 if plain_len <= 36 else (54 if plain_len <= 56 else 46)
            else:
                fsize = 82 if plain_len <= 34 else (70 if plain_len <= 52 else 58)
            wrap_cls = "card-shell" if template in {"bold_flash", "cyber_hud", "editorial_mag"} else ""
            inner = (
                f'<div class="{stage_cls}">'
                f'  <div class="{wrap_cls}">'
                f'    <div class="hook-bar"></div>'
                f'    <h1 class="hook-h1" style="font-size:{fsize}px;">{hl_html}</h1>'
                f"  </div>"
                f"</div>"
            )
        elif kind in {"setup", "shift"}:
            chip_lbl = html.escape(str(beat.get("chip_label") or "THE BREAKDOWN"))
            chip_txt = html.escape(str(beat.get("chip_text") or ""))
            inner = (
                f'<div class="{stage_cls}">'
                f'  <div class="card-shell">'
                f'    <div class="card-micro">{chip_lbl}</div>'
                f'    <h2 class="setup-h2">{chip_txt}</h2>'
                f"  </div>"
                f"</div>"
            )
        elif kind == "deep_dive":
            bd_title = html.escape(str(beat.get("title") or "HOW IT BREAKS DOWN"))
            raw_bullets = beat.get("bullets") if isinstance(beat.get("bullets"), list) else []
            items_html = "".join(
                f'<div class="bd-item"><div class="bd-num">0{bi}</div><div class="bd-txt">{html.escape(str(b))}</div></div>'
                for bi, b in enumerate(raw_bullets[:3], start=1)
            )
            inner = (
                f'<div class="{stage_cls}">'
                f'  <div class="card-shell">'
                f'    <div class="bd-title">{bd_title}</div>'
                f"    {items_html}"
                f"  </div>"
                f"</div>"
            )
        elif kind in {"numbers", "proof"}:
            stat = html.escape(str(beat.get("stat") or "NEW"))
            stat_lbl = html.escape(str(beat.get("stat_label") or "KEY UPGRADE"))
            sub = html.escape(str(beat.get("sub_fact") or ""))
            if has_framed:
                s_px = 104 if len(stat) <= 6 else (82 if len(stat) <= 10 else 64)
            else:
                s_px = 142 if len(stat) <= 6 else (106 if len(stat) <= 10 else 80)
            inner = (
                f'<div class="{stage_cls}">'
                f'  <div class="card-shell">'
                f'    <div class="card-micro">{kicker}</div>'
                f'    <div class="stat-num" style="font-size:{s_px}px;">{stat}</div>'
                f'    <div class="stat-lbl">{stat_lbl}</div>'
                f'    <div class="stat-sub">{sub}</div>'
                f"  </div>"
                f"</div>"
            )
        elif kind == "catch":
            ll = html.escape(str(beat.get("left_label") or "THE UPSIDE"))
            lt = html.escape(str(beat.get("left_text") or ""))
            rl = html.escape(str(beat.get("right_label") or "THE CATCH"))
            rt = html.escape(str(beat.get("right_text") or ""))
            inner = (
                f'<div class="{stage_cls}">'
                f'  <div class="catch-stack">'
                f'    <div class="card-shell catch-row"><div class="card-micro">{ll}</div><p class="catch-p">{lt}</p></div>'
                f'    <div class="card-shell catch-row"><div class="card-micro">{rl}</div><p class="catch-p">{rt}</p></div>'
                f"  </div>"
                f"</div>"
            )
        else:
            mode = str(beat.get("mode") or "vote")
            if mode == "pause_specs" and beat.get("specs"):
                rows = "".join(
                    f'<div class="spec-row"><div class="spec-k">{html.escape(str(s["k"]))}</div>'
                    f'<div class="spec-v">{html.escape(str(s["v"]))}</div></div>'
                    for s in beat["specs"][:4]
                )
                inner = (
                    f'<div class="stage-center">'
                    f'  <div class="card-shell">'
                    f'    <div class="pause-head">{html.escape(str(beat.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF"))}</div>'
                    f"    {rows}"
                    f"  </div>"
                    f"</div>"
                )
            else:
                inner = (
                    f'<div class="stage-center">'
                    f'  <div class="card-shell">'
                    f'    <div class="vote-title">{html.escape(str(beat.get("prompt_line") or "DROP YOUR VOTE"))}</div>'
                    f'    <div class="vote-options">'
                    f'      <div class="vote-btn a">{html.escape(str(beat.get("option_a") or "COP 🔥"))}</div>'
                    f'      <div class="vote-btn b">{html.escape(str(beat.get("option_b") or "SKIP 💀"))}</div>'
                    f"    </div>"
                    f"  </div>"
                    f"</div>"
                )

        body = (
            f'<div class="hud">'
            f'  <div class="scrim-top"></div>'
            f'  <div class="scrim-bottom"></div>'
            f"  {top_bar}"
            f"  {inner}"
            f"</div>"
        )
        docs.append(
            f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8" />{css}</head><body>{body}</body></html>'
        )
    return docs


def render_transparent_hud_png(chrome_bin: str, html_doc: str, out_png: Path, work_dir: Path, idx: int) -> Path:
    html_path = work_dir / f"hud-{idx:02d}.html"
    profile_dir = work_dir / f"hud-prof-{idx:02d}"
    profile_dir.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html_doc, encoding="utf-8")

    cmd = [
        chrome_bin,
        "--headless=new",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--hide-scrollbars",
        "--disable-extensions",
        "--disable-background-networking",
        "--default-background-color=00000000",
        f"--user-data-dir={profile_dir}",
        f"--window-size={REEL_WIDTH},{REEL_HEIGHT}",
        "--force-device-scale-factor=1",
        "--virtual-time-budget=2200",
        f"--screenshot={out_png.resolve()}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    if res.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"Transparent Chrome HUD screenshot failed (rc={res.returncode}): {res.stderr[:200]}")
    return out_png


def render_pillow_fallback_hud_png(
    beat: dict[str, Any],
    palette: dict,
    out_png: Path,
    handle: str,
    *,
    has_framed: bool = False,
) -> Path:
    """Clean transparent RGBA Pillow HUD fallback (middle-aligned) when Chrome is unavailable."""
    canvas = Image.new("RGBA", (REEL_WIDTH, REEL_HEIGHT), (0, 0, 0, 0))
    accent = tuple(int(v) for v in palette.get("accent", (245, 175, 45)))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((56, 225, 420, 285), radius=30, fill=(12, 14, 20, 210), outline=(*accent, 230), width=2)
    draw.text((84, 242), str(beat.get("kicker") or "TECH")[:20].upper(), font=load_font("display", 24), fill=(255, 255, 255, 255))
    title_txt = str(
        beat.get("banner")
        or beat.get("chip_text")
        or (" · ".join(beat["bullets"][:2]) if isinstance(beat.get("bullets"), list) else "")
        or beat.get("stat")
        or beat.get("left_text")
        or beat.get("prompt_line")
        or beat.get("pause_title")
        or ""
    ).replace("==", "")
    font = load_font("display", 46 if has_framed else 54)
    lines = wrap_text(draw, title_txt, font, REEL_WIDTH - 200, max_lines=4)
    y = 920 if has_framed else 760
    for ln in lines:
        draw.text((58, y + 3), ln, font=font, fill=(0, 0, 0, 200))
        draw.text((56, y), ln, font=font, fill=(255, 255, 255, 255))
        y += 62
    draw.text((REEL_WIDTH - 280, 242), handle, font=load_font("mono", 20), fill=(255, 255, 255, 210))
    canvas.save(out_png, format="PNG")
    return out_png
