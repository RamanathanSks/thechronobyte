"""Render 15-second 1080x1920 (9:16, 30 FPS) interactive Instagram Reels via Chrome HUD + FFmpeg.

Combines:
- 5 strictly distinct source/AI background visuals (ZERO duplicate images across beats)
- Smooth 30 FPS FFmpeg camera motion + beat-synced whip/slide transitions
- 5 transparent 32-bit RGBA HTML5/CSS3 Chrome HUD overlays (locked inside IG Reels safe zones)
- Exact millisecond word-by-word karaoke captions synced to neural voiceover
- Sidechain-ducked royalty-free genre music + cut/stat/chime sound effects
- Meta Graph API compliant H.264 (yuv420p, progressive, faststart) + AAC 128k 48kHz MP4 output
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import html
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

import ai_director
import card_generator as cg
import html_renderer
import reel_audio
import reel_director

LOGGER = logging.getLogger(__name__)

REEL_WIDTH = 1080
REEL_HEIGHT = 1920
REEL_FPS = 30
XFADE_SEC = 0.25

# Caption overlay strip geometry (strictly inside IG Reels Golden Safe Box: clears right buttons & bottom caption UI)
CAP_W = 910
CAP_H = 220
CAP_X = 56
CAP_Y = 1215


def _build_distinct_fallback_plate(
    ov_w: int,
    ov_h: int,
    palette: dict,
    beat_idx: int,
    seed: int,
) -> Image.Image:
    """Create 8 strictly distinct geometric/editorial 9:16 backdrops so consecutive beats never repeat."""
    deep = tuple(int(v) for v in palette.get("deep", (12, 14, 24)))
    accent = tuple(int(v) for v in palette.get("accent", (245, 168, 48)))
    wash = tuple(int(v) for v in palette.get("wash", (56, 128, 240)))

    bg_bases = [
        (max(8, deep[0]), max(10, deep[1]), max(18, deep[2])),
        (max(10, deep[0] + wash[0] // 8), max(12, deep[1]), max(22, deep[2] + wash[2] // 6)),
        (max(14, deep[0] + accent[0] // 9), max(10, deep[1]), max(16, deep[2])),
        (max(10, deep[0]), max(14, deep[1] + wash[1] // 8), max(20, deep[2] + wash[2] // 7)),
        (max(15, deep[0] + accent[0] // 8), max(11, deep[1]), max(22, deep[2] + wash[2] // 8)),
        (max(9, deep[0]), max(15, deep[1] + accent[1] // 9), max(24, deep[2] + wash[2] // 6)),
        (max(14, deep[0] + wash[0] // 9), max(10, deep[1]), max(18, deep[2])),
        (max(14, deep[0]), max(10, deep[1]), max(24, deep[2] + accent[2] // 7)),
    ]
    base_rgb = tuple(min(48, c) for c in bg_bases[beat_idx % len(bg_bases)])
    img = Image.new("RGBA", (ov_w, ov_h), (*base_rgb, 255))
    overlay = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    mode = beat_idx % 8
    if mode == 0:
        draw.polygon([(0, 0), (ov_w, 320), (ov_w, 940), (0, 600)], fill=(*accent, 52))
        draw.polygon([(0, 1220), (ov_w, 940), (ov_w, 1600), (0, 1900)], fill=(*wash, 54))
    elif mode == 1:
        draw.ellipse((ov_w // 2 - 440, 400, ov_w // 2 + 440, 1320), fill=(*wash, 72))
        draw.ellipse((120, 1120, 900, 1880), fill=(*accent, 52))
    elif mode == 2:
        draw.ellipse((-160, 240, 700, 1120), fill=(*accent, 74))
        draw.ellipse((480, 960, 1340, 1840), fill=(*wash, 66))
    elif mode == 3:
        draw.polygon([(200, 160), (1100, 490), (920, 1440), (70, 1120)], fill=(*wash, 62))
        draw.polygon([(40, 1360), (1120, 1060), (ov_w, 1940), (0, ov_h)], fill=(*accent, 56))
    elif mode == 4:
        draw.ellipse((140, 220, ov_w - 140, 1100), fill=(*accent, 80))
        draw.polygon([(0, 1380), (ov_w, 1180), (ov_w, ov_h), (0, ov_h)], fill=(*wash, 58))
    elif mode == 5:
        draw.polygon([(0, 420), (ov_w, 140), (ov_w, 720), (0, 1020)], fill=(*wash, 68))
        draw.ellipse((-120, 1140, 820, 1980), fill=(*accent, 58))
    elif mode == 6:
        draw.rectangle((0, 0, ov_w // 2 + 80, ov_h), fill=(*accent, 42))
        draw.rectangle((ov_w // 2 - 80, 0, ov_w, ov_h), fill=(*wash, 46))
    else:
        draw.ellipse((110, 460, ov_w - 110, 1520), fill=(*accent, 68))
        draw.ellipse((220, 860, ov_w - 220, 1820), fill=(*wash, 62))

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=110))
    img = Image.alpha_composite(img, overlay)

    vec = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vec)
    if mode == 0:
        for k in range(-2, 10):
            y0 = 180 + k * 200
            vd.line([(0, y0), (ov_w, y0 - 260)], fill=(255, 255, 255, 22), width=2)
    elif mode == 1:
        for x in range(100, ov_w, 115):
            vd.line([(x, 0), (x, ov_h)], fill=(255, 255, 255, 16), width=1)
        for y in range(120, ov_h, 115):
            vd.line([(0, y), (ov_w, y)], fill=(255, 255, 255, 16), width=1)
    elif mode == 2:
        cx, cy = ov_w // 2, 1060
        for r in (150, 275, 405, 540):
            vd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 24), width=2)
    elif mode == 3:
        for k in range(6):
            off = k * 140
            vd.rounded_rectangle(
                (110 + off // 3, 720 + off, ov_w - 110 - off // 4, 930 + off),
                radius=26,
                outline=(*accent, 42),
                width=2,
            )
    elif mode == 4:
        for k in range(8):
            y = 260 + k * 210
            vd.line([(80, y), (ov_w - 80, y)], fill=(*accent, 30), width=2)
            vd.ellipse((140 + (k * 130) % 760, y - 7, 154 + (k * 130) % 760, y + 7), fill=(*accent, 78))
    elif mode == 5:
        for k in range(5):
            y0 = 360 + k * 260
            vd.polygon([(0, y0), (ov_w, y0 - 140), (ov_w, y0 - 80), (0, y0 + 60)], outline=(255, 255, 255, 24))
    elif mode == 6:
        vd.line([(ov_w // 2, 220), (ov_w // 2, ov_h - 220)], fill=(255, 255, 255, 26), width=2)
        for k in range(5):
            r = 140 + k * 110
            vd.arc((ov_w // 2 - r, 980 - r, ov_w // 2 + r, 980 + r), start=210, end=330, fill=(*accent, 44), width=2)
    else:
        for k in range(14):
            yy = 1240 + k * 58
            vd.line([(80, yy), (ov_w - 80, yy)], fill=(*accent, max(8, 36 - k * 2)), width=2)
        vd.ellipse((220, 580, ov_w - 220, 1520), outline=(255, 255, 255, 20), width=2)

    img = Image.alpha_composite(img, vec).convert("RGB")
    return ImageEnhance.Brightness(img).enhance(0.84 if mode == 7 else 0.94)


def _prepare_vertical_bg(
    img: Image.Image | None,
    palette: dict,
    beat_idx: int,
    seed: int,
    *,
    is_last: bool = False,
) -> Image.Image:
    """Prepare a sharp 1160x2062 overscan 9:16 background image for fast, smooth 30 FPS camera motion."""
    ov_w, ov_h = 1160, 2062

    if img is None:
        return _build_distinct_fallback_plate(ov_w, ov_h, palette, beat_idx, seed)

    rgb = img.convert("RGB")
    w, h = rgb.size
    aspect = w / max(1, h)

    if aspect > 1.65:
        backdrop = ImageOps.fit(rgb, (ov_w, ov_h), method=Image.Resampling.BILINEAR, centering=(0.5, 0.5))
        backdrop = ImageEnhance.Brightness(backdrop.filter(ImageFilter.GaussianBlur(radius=42))).enhance(0.32).convert("RGBA")
        fg = ImageOps.contain(rgb, (ov_w - 120, 620), method=Image.Resampling.LANCZOS)
        fw, fh = fg.size
        mask = Image.new("L", (fw, fh), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, fw, fh), radius=26, fill=255)
        fx = (ov_w - fw) // 2
        fy = 665 + max(0, (590 - fh) // 2)
        shadow = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle((fx + 8, fy + 16, fx + fw + 8, fy + fh + 16), radius=26, fill=(0, 0, 0, 165))
        backdrop = Image.alpha_composite(backdrop, shadow.filter(ImageFilter.GaussianBlur(radius=20)))
        backdrop.paste(fg.convert("RGBA"), (fx, fy), mask)
        return backdrop.convert("RGB")

    fitted = ImageOps.fit(rgb, (ov_w, ov_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.36))
    fitted = ImageEnhance.Contrast(fitted).enhance(1.06)
    fitted = ImageEnhance.Color(fitted).enhance(1.05)
    if is_last:
        fitted = ImageEnhance.Brightness(fitted).enhance(0.45)
    return fitted


def _hud_shared_css(tokens: dict[str, str], allow_remote_fonts: bool) -> str:
    font_link = f'<link rel="stylesheet" href="{html_renderer.GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""
    return f"""{font_link}
<style>
  :root {{
    --pop: {tokens['pop']};
    --pop-rgb: {tokens['pop_rgb']};
    --on-pop: {tokens['on_pop']};
    --wash-rgb: {tokens['wash_rgb']};
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    overflow: hidden;
    background: transparent !important;
    color: #ffffff;
    font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .hud {{
    position: relative;
    width: {REEL_WIDTH}px;
    height: {REEL_HEIGHT}px;
    background: transparent;
  }}
  /* Top & bottom soft vignette scrims inside the transparent overlay for crisp contrast on ANY moving footage */
  .scrim-top {{
    position: absolute;
    top: 0; left: 0; right: 0; height: 520px;
    background: linear-gradient(180deg, rgba(6,7,11,0.82) 0%, rgba(6,7,11,0.44) 48%, rgba(6,7,11,0) 100%);
  }}
  .scrim-bottom {{
    position: absolute;
    bottom: 0; left: 0; right: 0; height: 920px;
    background: linear-gradient(0deg, rgba(6,7,11,0.92) 0%, rgba(6,7,11,0.68) 46%, rgba(6,7,11,0) 100%);
  }}
  .safe-top {{
    position: absolute;
    top: 225px;
    left: 56px;
    right: 56px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    z-index: 10;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 11px;
    padding: 12px 24px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.78);
    border: 1.5px solid rgba(255, 255, 255, 0.20);
    font-family: 'Space Grotesk', sans-serif;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #ffffff;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.45);
  }}
  .pill .dot {{
    width: 11px; height: 11px; border-radius: 50%;
    background: var(--pop);
    box-shadow: 0 0 14px rgba(var(--pop-rgb), 0.95);
  }}
  .pill.rumor {{
    background: rgba(245, 158, 11, 0.96);
    color: #0b0905;
    border-color: rgba(255, 255, 255, 0.35);
  }}
  .pill.rumor .dot {{ background: #0b0905; box-shadow: none; }}
  .handle-chip {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 700;
    color: rgba(255, 255, 255, 0.85);
    padding: 10px 18px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.62);
    border: 1px solid rgba(255, 255, 255, 0.16);
  }}
  .hl {{
    color: var(--pop);
    text-shadow: 0 0 36px rgba(var(--pop-rgb), 0.42);
  }}
  .hl-slab {{
    display: inline;
    background: var(--pop);
    color: var(--on-pop);
    padding: 2px 14px 4px 14px;
    border-radius: 8px;
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }}

  /* Beat 1: Hook Banner */
  .hook-box {{
    position: absolute;
    top: 315px;
    left: 56px;
    right: 76px;
    z-index: 10;
  }}
  .hook-box h1 {{
    font-family: 'Anton', Impact, sans-serif;
    font-size: 76px;
    line-height: 1.04;
    text-transform: uppercase;
    letter-spacing: 0.012em;
    color: #ffffff;
    text-shadow: 0 10px 34px rgba(0, 0, 0, 0.85);
  }}
  .hook-bar {{
    width: 84px; height: 7px; border-radius: 4px;
    background: var(--pop);
    margin-bottom: 18px;
    box-shadow: 0 0 24px rgba(var(--pop-rgb), 0.8);
  }}

  /* Beat 2: Floating Glass Shift Chip */
  .shift-card {{
    position: absolute;
    top: 325px;
    left: 56px;
    right: 110px;
    z-index: 10;
    padding: 28px 32px;
    border-radius: 26px;
    background: rgba(10, 12, 18, 0.82);
    border: 1.5px solid rgba(var(--pop-rgb), 0.48);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.58);
  }}
  .card-micro {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 12px;
  }}
  .shift-card h2 {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 38px;
    font-weight: 700;
    line-height: 1.18;
    letter-spacing: -0.02em;
    color: #ffffff;
  }}

  /* Beat 3: Giant Keynote Stat Spotlight */
  .stat-card {{
    position: absolute;
    top: 335px;
    left: 56px;
    right: 120px;
    z-index: 10;
    padding: 36px 36px;
    border-radius: 30px;
    background: linear-gradient(155deg, rgba(12, 14, 22, 0.88) 0%, rgba(12, 14, 22, 0.74) 100%);
    border: 1.5px solid rgba(var(--pop-rgb), 0.55);
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.65);
  }}
  .stat-num {{
    font-family: 'Anton', 'Space Grotesk', sans-serif;
    font-size: 132px;
    line-height: 0.98;
    color: var(--pop);
    text-shadow: 0 12px 44px rgba(var(--pop-rgb), 0.42);
    margin: 6px 0 14px 0;
  }}
  .stat-num.medium {{ font-size: 98px; }}
  .stat-num.compact {{ font-size: 74px; }}
  .stat-lbl {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #ffffff;
    margin-bottom: 14px;
  }}
  .stat-sub {{
    font-size: 28px;
    font-weight: 500;
    line-height: 1.34;
    color: rgba(238, 240, 246, 0.92);
  }}

  /* Beat 4: Two-Row Reality Check Bento Stack */
  .catch-stack {{
    position: absolute;
    top: 390px;
    left: 56px;
    right: 130px;
    z-index: 10;
    display: flex;
    flex-direction: column;
    gap: 24px;
  }}
  .catch-row {{
    padding: 30px 32px;
    border-radius: 26px;
    box-shadow: 0 20px 54px rgba(0, 0, 0, 0.55);
  }}
  .catch-row.win {{
    background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.30) 0%, rgba(12, 14, 20, 0.86) 100%);
    border: 1.5px solid rgba(var(--pop-rgb), 0.65);
  }}
  .catch-row.caveat {{
    background: rgba(12, 14, 20, 0.84);
    border: 1.5px solid rgba(255, 255, 255, 0.20);
  }}
  .catch-row p {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 32px;
    font-weight: 700;
    line-height: 1.26;
    color: #ffffff;
  }}

  /* Context Beat (BEFORE -> NOW Backstory Timeline — compact so wide framed photos below never overlap) */
  .timeline-stack {{
    position: absolute;
    top: 305px;
    left: 56px;
    right: 125px;
    z-index: 10;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .tl-node {{
    padding: 18px 24px;
    border-radius: 20px;
    background: rgba(10, 12, 18, 0.86);
    border: 1.5px solid rgba(255, 255, 255, 0.18);
    box-shadow: 0 18px 46px rgba(0, 0, 0, 0.56);
  }}
  .tl-node.now {{
    background: linear-gradient(135deg, rgba(var(--pop-rgb), 0.28) 0%, rgba(10, 12, 18, 0.90) 100%);
    border: 1.5px solid rgba(var(--pop-rgb), 0.68);
  }}
  .tl-node p {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 27px;
    font-weight: 700;
    line-height: 1.22;
    color: #ffffff;
  }}
  .tl-arrow {{
    margin-left: 28px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 22px;
    font-weight: 700;
    color: var(--pop);
    line-height: 1.0;
  }}

  /* Deep-Dive Beat (01 / 02 / 03 Breakdown Card) */
  .breakdown-card {{
    position: absolute;
    top: 325px;
    left: 56px;
    right: 125px;
    z-index: 10;
    padding: 28px 30px;
    border-radius: 28px;
    background: rgba(10, 12, 18, 0.86);
    border: 1.5px solid rgba(var(--pop-rgb), 0.52);
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
  }}
  .bd-title {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 30px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 18px;
  }}
  .bd-item {{
    display: flex;
    align-items: flex-start;
    gap: 16px;
    padding: 14px 0;
    border-top: 1px solid rgba(255, 255, 255, 0.13);
  }}
  .bd-num {{
    flex: 0 0 46px;
    height: 46px;
    border-radius: 13px;
    background: var(--pop);
    color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace;
    font-size: 20px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .bd-txt {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 600;
    line-height: 1.26;
    color: #ffffff;
  }}

  /* Impact Beat (Why It Matters Spotlight) */
  .impact-card {{
    position: absolute;
    top: 380px;
    left: 56px;
    right: 125px;
    z-index: 10;
    padding: 36px 36px;
    border-radius: 30px;
    background: linear-gradient(145deg, rgba(var(--pop-rgb), 0.24) 0%, rgba(10, 12, 18, 0.88) 72%);
    border: 2px solid rgba(var(--pop-rgb), 0.65);
    box-shadow: 0 28px 72px rgba(0, 0, 0, 0.68);
  }}
  .impact-card h2 {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 38px;
    font-weight: 700;
    line-height: 1.24;
    color: #ffffff;
  }}

  /* Beat 5 / Final: Interactive Vote OR Pause-to-Read Card */
  .interact-wrap {{
    position: absolute;
    top: 520px;
    left: 56px;
    right: 130px;
    z-index: 10;
  }}
  .interact-wrap.pause-mode {{
    top: 355px;
  }}
  .vote-card {{
    padding: 40px 36px;
    border-radius: 32px;
    background: rgba(10, 12, 18, 0.86);
    border: 2px solid rgba(var(--pop-rgb), 0.65);
    box-shadow: 0 28px 75px rgba(0, 0, 0, 0.72);
    text-align: center;
  }}
  .vote-title {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 30px;
    font-weight: 700;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 30px;
  }}
  .vote-options {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
  }}
  .vote-btn {{
    padding: 32px 18px;
    border-radius: 22px;
    font-family: 'Space Grotesk', sans-serif;
    font-size: 34px;
    font-weight: 700;
    text-align: center;
  }}
  .vote-btn.a {{
    background: var(--pop);
    color: var(--on-pop);
  }}
  .vote-btn.b {{
    background: rgba(255, 255, 255, 0.12);
    color: #ffffff;
    border: 1.5px solid rgba(255, 255, 255, 0.28);
  }}
  .pause-card {{
    padding: 36px 34px;
    border-radius: 30px;
    background: rgba(10, 12, 18, 0.88);
    border: 2px solid rgba(var(--pop-rgb), 0.65);
    box-shadow: 0 28px 75px rgba(0, 0, 0, 0.72);
  }}
  .pause-head {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 32px;
    font-weight: 700;
    color: var(--pop);
    letter-spacing: 0.08em;
    margin-bottom: 24px;
  }}
  .spec-row {{
    padding: 16px 0;
    border-top: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .spec-k {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 16px;
    font-weight: 700;
    color: var(--pop);
    letter-spacing: 0.12em;
    margin-bottom: 6px;
  }}
  .spec-v {{
    font-size: 28px;
    font-weight: 600;
    line-height: 1.28;
    color: #ffffff;
  }}
</style>"""


def build_reel_hud_html_docs(
    topic: dict,
    reel_script: dict[str, Any],
    palette: dict,
    *,
    handle: str = "@thechronobyte",
    allow_remote_fonts: bool | None = None,
) -> list[str]:
    """Build 5 transparent 1080x1920 HTML HUD overlay documents (strictly inside IG Reels safe zones)."""
    if allow_remote_fonts is None:
        allow_remote_fonts = os.getenv("ALLOW_REMOTE_FONTS", "true").strip().lower() != "false"
    tokens = html_renderer._derive_css_tokens(palette, "pubity_flash")
    css = _hud_shared_css(tokens, allow_remote_fonts=allow_remote_fonts)
    is_rumor = bool(topic.get("is_rumor"))
    beats = reel_script.get("beats") or []
    docs: list[str] = []

    for idx, beat in enumerate(beats[:8]):
        kind = str(beat.get("kind") or "")
        kicker = html.escape(str(beat.get("kicker") or topic.get("topic_tag") or "TECH").upper())
        pill_cls = "pill rumor" if (is_rumor and idx == 0) else "pill"
        top_bar = (
            f'<div class="safe-top">'
            f'  <div class="{pill_cls}"><span class="dot"></span>{kicker}</div>'
            f'  <div class="handle-chip">{html.escape(handle)}</div>'
            f"</div>"
        )

        if kind == "hook":
            raw_banner = str(beat.get("banner") or topic.get("text") or "")
            hl_html = html_renderer._format_highlighted_text(raw_banner, highlight_class="hl")
            plain_len = len(raw_banner.replace("==", ""))
            fsize = 80 if plain_len <= 34 else (68 if plain_len <= 52 else 58)
            inner = (
                f'<div class="hook-box">'
                f'  <div class="hook-bar"></div>'
                f'  <h1 style="font-size:{fsize}px;">{hl_html}</h1>'
                f"</div>"
            )
        elif kind in {"setup", "shift"}:
            chip_lbl = html.escape(str(beat.get("chip_label") or "THE BREAKDOWN"))
            chip_txt = html.escape(str(beat.get("chip_text") or ""))
            inner = (
                f'<div class="shift-card">'
                f'  <div class="card-micro">{chip_lbl}</div>'
                f'  <h2>{chip_txt}</h2>'
                f"</div>"
            )
        elif kind == "context":
            bl = html.escape(str(beat.get("before_label") or "BEFORE"))
            bt = html.escape(str(beat.get("before_text") or ""))
            nl = html.escape(str(beat.get("now_label") or "RIGHT NOW"))
            nt = html.escape(str(beat.get("now_text") or ""))
            inner = (
                f'<div class="timeline-stack">'
                f'  <div class="tl-node"><div class="card-micro" style="color:rgba(255,255,255,0.68);">{bl}</div><p>{bt}</p></div>'
                f'  <div class="tl-arrow">↓</div>'
                f'  <div class="tl-node now"><div class="card-micro">{nl}</div><p>{nt}</p></div>'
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
                f'<div class="breakdown-card">'
                f'  <div class="bd-title">{bd_title}</div>'
                f"  {items_html}"
                f"</div>"
            )
        elif kind in {"numbers", "proof"}:
            stat = html.escape(str(beat.get("stat") or "NEW"))
            stat_lbl = html.escape(str(beat.get("stat_label") or "KEY UPGRADE"))
            sub = html.escape(str(beat.get("sub_fact") or ""))
            s_px = 144 if len(stat) <= 6 else (106 if len(stat) <= 10 else 80)
            inner = (
                f'<div class="stat-card">'
                f'  <div class="card-micro">{kicker}</div>'
                f'  <div class="stat-num" style="font-size:{s_px}px;">{stat}</div>'
                f'  <div class="stat-lbl">{stat_lbl}</div>'
                f'  <div class="stat-sub">{sub}</div>'
                f"</div>"
            )
        elif kind == "impact":
            imp_lbl = html.escape(str(beat.get("impact_label") or "WHAT CHANGES FOR YOU"))
            imp_txt = html.escape(str(beat.get("impact_text") or ""))
            inner = (
                f'<div class="impact-card">'
                f'  <div class="card-micro">{imp_lbl}</div>'
                f'  <h2>{imp_txt}</h2>'
                f"</div>"
            )
        elif kind == "catch":
            ll = html.escape(str(beat.get("left_label") or "THE UPSIDE"))
            lt = html.escape(str(beat.get("left_text") or ""))
            rl = html.escape(str(beat.get("right_label") or "THE CATCH"))
            rt = html.escape(str(beat.get("right_text") or ""))
            inner = (
                f'<div class="catch-stack">'
                f'  <div class="catch-row win"><div class="card-micro">{ll}</div><p>{lt}</p></div>'
                f'  <div class="catch-row caveat"><div class="card-micro" style="color:rgba(255,255,255,0.72);">{rl}</div><p>{rt}</p></div>'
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
                    f'<div class="interact-wrap pause-mode">'
                    f'  <div class="pause-card">'
                    f'    <div class="pause-head">{html.escape(str(beat.get("pause_title") or "⏸ PAUSE FOR FULL BRIEF"))}</div>'
                    f"    {rows}"
                    f"  </div>"
                    f"</div>"
                )
            else:
                inner = (
                    f'<div class="interact-wrap">'
                    f'  <div class="vote-card">'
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


def _render_transparent_hud_png(chrome_bin: str, html_doc: str, out_png: Path, work_dir: Path, idx: int) -> Path:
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
        f"--screenshot={out_png}",
        html_path.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    if res.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"Transparent Chrome HUD screenshot failed (rc={res.returncode}): {res.stderr[:200]}")
    return out_png


def _render_pillow_fallback_hud_png(beat: dict[str, Any], palette: dict, out_png: Path, handle: str) -> Path:
    """Clean transparent RGBA Pillow HUD fallback when Chrome is unavailable."""
    canvas = Image.new("RGBA", (REEL_WIDTH, REEL_HEIGHT), (0, 0, 0, 0))
    accent = tuple(int(v) for v in palette.get("accent", (245, 175, 45)))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((56, 225, 420, 285), radius=30, fill=(12, 14, 20, 210), outline=(*accent, 230), width=2)
    draw.text((84, 242), str(beat.get("kicker") or "TECH")[:20].upper(), font=cg._load_font("display", 24), fill=(255, 255, 255, 255))
    title_txt = str(
        beat.get("banner")
        or beat.get("chip_text")
        or beat.get("now_text")
        or (" · ".join(beat["bullets"][:2]) if isinstance(beat.get("bullets"), list) else "")
        or beat.get("stat")
        or beat.get("impact_text")
        or beat.get("left_text")
        or beat.get("prompt_line")
        or beat.get("pause_title")
        or ""
    ).replace("==", "")
    font = cg._load_font("display", 58)
    lines = cg._wrap_text(draw, title_txt, font, REEL_WIDTH - 160, max_lines=4)
    y = 350
    for ln in lines:
        draw.text((58, y + 3), ln, font=font, fill=(0, 0, 0, 200))
        draw.text((56, y), ln, font=font, fill=(255, 255, 255, 255))
        y += 70
    draw.text((REEL_WIDTH - 280, 242), handle, font=cg._load_font("mono", 20), fill=(255, 255, 255, 210))
    canvas.save(out_png, format="PNG")
    return out_png


def _group_words_into_phrases(word_timings: list[dict[str, Any]], max_words: int = 3, max_chars: int = 22) -> list[list[dict[str, Any]]]:
    """Group word timestamps into snappy 2-3 word karaoke chunks for effortless phone scanning."""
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


def _render_karaoke_concat(
    word_timings: list[dict[str, Any]],
    total_duration: float,
    tokens: dict[str, str],
    work_dir: Path,
) -> Path:
    """Render word-by-word CapCut-style karaoke caption PNGs and build an FFmpeg concat manifest."""
    pop_hex = tokens["pop"].lstrip("#")
    pop_rgb = (int(pop_hex[0:2], 16), int(pop_hex[2:4], 16), int(pop_hex[4:6], 16))
    on_pop_rgb = (10, 11, 15, 255) if tokens["on_pop"] != "#ffffff" else (255, 255, 255, 255)

    blank_png = work_dir / "cap_blank.png"
    Image.new("RGBA", (CAP_W, CAP_H), (0, 0, 0, 0)).save(blank_png, format="PNG")

    font = cg._load_font("display", 52)
    phrases = _group_words_into_phrases(word_timings)
    segments: list[tuple[Path, float]] = []
    cursor_t = 0.0
    frame_idx = 0

    for phrase in phrases:
        words = [str(w["word"]).upper() for w in phrase]
        for active_i, item in enumerate(phrase):
            w_start = max(cursor_t, float(item["start"]))
            w_end = min(total_duration, max(w_start + 0.07, float(item["end"])))
            if active_i + 1 < len(phrase):
                next_s = float(phrase[active_i + 1]["start"])
                if next_s > w_start + 0.06:
                    w_end = min(total_duration, next_s)

            if w_start - cursor_t >= 0.035:
                segments.append((blank_png, round(w_start - cursor_t, 4)))
                cursor_t = w_start

            dur = round(w_end - cursor_t, 4)
            if dur < 0.03:
                continue

            img = Image.new("RGBA", (CAP_W, CAP_H), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            # Measure total phrase width so we can center/left-align cleanly inside CAP_W.
            pad_x, pad_y, gap = 16, 10, 18
            widths = [int(cg._text_width(draw, w, font)) + (pad_x * 2 if i == active_i else 0) for i, w in enumerate(words)]
            total_w = sum(widths) + gap * max(0, len(words) - 1)
            use_font = font
            if total_w > CAP_W - 24:
                use_font = cg._load_font("display", 42)
                widths = [int(cg._text_width(draw, w, use_font)) + (pad_x * 2 if i == active_i else 0) for i, w in enumerate(words)]
                total_w = sum(widths) + gap * max(0, len(words) - 1)

            x = max(8, (CAP_W - total_w) // 2)
            base_y = 66
            # Subtle dark glass backdrop ribbon behind the active phrase.
            draw.rounded_rectangle(
                (max(0, x - 24), base_y - 20, min(CAP_W, x + total_w + 24), base_y + use_font.size + 28),
                radius=24,
                fill=(8, 10, 16, 178),
            )
            for i, word in enumerate(words):
                if i == active_i:
                    box_w = widths[i]
                    draw.rounded_rectangle(
                        (x, base_y - pad_y + 2, x + box_w, base_y + use_font.size + pad_y + 6),
                        radius=14,
                        fill=(*pop_rgb, 255),
                    )
                    draw.text((x + pad_x, base_y), word, font=use_font, fill=on_pop_rgb)
                else:
                    draw.text((x + 2, base_y + 3), word, font=use_font, fill=(0, 0, 0, 210))
                    draw.text((x, base_y), word, font=use_font, fill=(255, 255, 255, 252))
                x += widths[i] + gap

            cap_png = work_dir / f"cap_{frame_idx:03d}.png"
            img.save(cap_png, format="PNG")
            segments.append((cap_png, dur))
            cursor_t = w_end
            frame_idx += 1

    if total_duration - cursor_t >= 0.02:
        segments.append((blank_png, round(total_duration - cursor_t, 4)))
    if not segments:
        segments.append((blank_png, total_duration))

    manifest = work_dir / "captions_concat.txt"
    lines: list[str] = []
    for p, dur in segments:
        posix_p = p.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{posix_p}'")
        lines.append(f"duration {dur:.4f}")
    # Repeat final frame per FFmpeg concat demuxer specification.
    last_p = segments[-1][0].resolve().as_posix().replace("'", "'\\''")
    lines.append(f"file '{last_p}'")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def _write_hud_concat(hud_pngs: list[Path], beat_windows: list[tuple[float, float]], work_dir: Path) -> Path:
    manifest = work_dir / "hud_concat.txt"
    lines: list[str] = []
    for png, (start_t, end_t) in zip(hud_pngs, beat_windows):
        dur = max(0.1, round(end_t - start_t, 4))
        posix_p = png.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{posix_p}'")
        lines.append(f"duration {dur:.4f}")
    last_p = hud_pngs[-1].resolve().as_posix().replace("'", "'\\''")
    lines.append(f"file '{last_p}'")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def render_news_reel(
    topic: dict,
    output_mp4: str | Path,
    *,
    cover_output_jpg: str | Path | None = None,
    handle: str = "@thechronobyte",
    source_images: list[dict] | list[Image.Image] | None = None,
    source_theme: dict | None = None,
    reel_script: dict[str, Any] | None = None,
    allow_ai_images: bool = False,
    allow_network_tts: bool = True,
    allow_remote_fonts: bool | None = None,
) -> dict[str, Any]:
    """Render a complete 15-second 1080x1920 30 FPS Instagram Reel MP4 + 9:16 cover JPEG."""
    started = time.monotonic()
    ffmpeg_bin = reel_audio.find_ffmpeg_binary()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg binary not found; install ffmpeg or imageio-ffmpeg to render Reels.")

    coerced_imgs = cg._coerce_source_images(source_images, topic)
    live_theme = source_theme if source_theme is not None else topic.get("source_theme")
    seed = cg._topic_seed(topic)
    palette = cg._resolve_live_palette(coerced_imgs, live_theme, seed)
    tokens = html_renderer._derive_css_tokens(palette, "pubity_flash")
    script = reel_script if isinstance(reel_script, dict) and reel_script.get("beats") else reel_director.build_local_reel_script(topic)
    beats = list(script["beats"])[:8]

    # Build a synthetic storyboard wrapper so populate_unique_slide_images guarantees strictly unique visuals across all beats.
    inner_beats = beats[1:-1] if len(beats) > 2 else []
    visual_board = {
        "cover": {"image_prompt": beats[0].get("image_prompt", "")},
        "slides": [{"layout": "photo_caption", "image_prompt": b.get("image_prompt", "")} for b in inner_beats],
        "closer": {"image_prompt": beats[-1].get("image_prompt", "") if len(beats) > 1 else ""},
    }
    unique_slots = ai_director.populate_unique_slide_images(
        topic,
        visual_board,
        coerced_imgs,
        max_slides=len(beats),
        allow_ai_images=allow_ai_images,
    )

    out_path = Path(output_mp4)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cover_path = Path(cover_output_jpg) if cover_output_jpg is not None else out_path.with_suffix(".cover.jpg")

    with tempfile.TemporaryDirectory(prefix="chronobyte_reel_") as tmp:
        work_dir = Path(tmp)

        # 1) Voiceover + exact millisecond word timestamps + aligned 5-beat cut windows.
        audio_info = reel_audio.synthesize_voiceover_and_timings(
            script, work_dir, ffmpeg_bin, allow_network=allow_network_tts
        )
        total_dur = float(audio_info["total_duration"])
        beat_windows = audio_info["beat_windows"]
        word_timings = audio_info["word_timings"]

        # 2) Synthesize copyright-free genre synth BGM + beat-synced SFX & master stereo audio.
        bgm_wav = reel_audio.synthesize_bgm_wav(work_dir / "bgm.wav", total_dur, mood=script.get("audio_mood", "clean_minimal"), seed=seed)
        sfx_wav = reel_audio.synthesize_sfx_wav(work_dir / "sfx.wav", total_dur, beat_windows, seed=seed)
        master_wav = reel_audio.master_reel_audio(
            ffmpeg_bin,
            audio_info["voice_wav"],
            bgm_wav,
            sfx_wav,
            work_dir / "master_audio.wav",
            total_dur,
            has_voice=(audio_info["provider"] != "offline_silent"),
        )

        # 3) Save unique overscan 9:16 background images across all beats.
        bg_paths: list[Path] = []
        for idx in range(len(beats)):
            slot = unique_slots[idx] if idx < len(unique_slots) else None
            raw_img = slot["image"] if isinstance(slot, dict) and isinstance(slot.get("image"), Image.Image) else None
            bg_img = _prepare_vertical_bg(raw_img, palette, idx, seed, is_last=(idx == len(beats) - 1))
            bg_p = work_dir / f"bg_{idx:02d}.jpg"
            bg_img.save(bg_p, format="JPEG", quality=92)
            bg_paths.append(bg_p)

        # 4) Render transparent RGBA 1080x1920 Chrome HUD plates in parallel (Pillow fallback if Chrome absent).
        hud_docs = build_reel_hud_html_docs(topic, script, palette, handle=handle, allow_remote_fonts=allow_remote_fonts)
        hud_pngs = [work_dir / f"hud_{idx:02d}.png" for idx in range(len(hud_docs))]
        chrome_bin = html_renderer.find_chromium_binary()
        if chrome_bin and os.getenv("CARD_RENDERER", "auto").strip().lower() != "pillow":
            try:
                with ThreadPoolExecutor(max_workers=min(4, len(hud_docs))) as pool:
                    futs = [
                        pool.submit(_render_transparent_hud_png, chrome_bin, doc, dst, work_dir, idx)
                        for idx, (doc, dst) in enumerate(zip(hud_docs, hud_pngs))
                    ]
                    for f in futs:
                        f.result()
            except Exception as error:
                LOGGER.warning("[Reel Visual] Chrome HUD failed (%s); using Pillow HUD fallback.", type(error).__name__)
                for beat, dst in zip(beats, hud_pngs):
                    _render_pillow_fallback_hud_png(beat, palette, dst, handle)
        else:
            for beat, dst in zip(beats, hud_pngs):
                _render_pillow_fallback_hud_png(beat, palette, dst, handle)

        # Export crisp 1080x1920 9:16 cover JPEG (Beat 1 background + Beat 1 transparent HUD).
        with Image.open(bg_paths[0]) as bg0, Image.open(hud_pngs[0]) as hud0:
            cover_base = ImageOps.fit(bg0.convert("RGBA"), (REEL_WIDTH, REEL_HEIGHT), method=Image.Resampling.LANCZOS)
            cover_comp = Image.alpha_composite(cover_base, hud0.convert("RGBA")).convert("RGB")
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            cover_comp.save(cover_path, format="JPEG", quality=94, optimize=True)

        # 5) Render word-by-word karaoke caption concat & HUD concat manifests.
        hud_concat = _write_hud_concat(hud_pngs, beat_windows, work_dir)
        cap_concat = _render_karaoke_concat(word_timings, total_dur, tokens, work_dir)

        # 6) Build FFmpeg 30 FPS motion + xfade + RGBA HUD + karaoke + animated progress bar filter graph!
        inputs: list[str] = []
        for p in bg_paths:
            inputs.extend(["-loop", "1", "-i", str(p)])
        hud_idx = len(bg_paths)
        cap_idx = hud_idx + 1
        aud_idx = cap_idx + 1
        inputs.extend([
            "-f", "concat", "-safe", "0", "-i", str(hud_concat),
            "-f", "concat", "-safe", "0", "-i", str(cap_concat),
            "-i", str(master_wav),
        ])

        filter_parts: list[str] = []
        transitions = ("slideleft", "wipeup", "smoothright", "wipedown", "slideright", "smoothleft", "fadeblack")
        for i, (t_start, t_end) in enumerate(beat_windows):
            is_last = (i == len(beat_windows) - 1)
            clip_dur = max(0.6, (t_end - t_start) + (0.0 if is_last else XFADE_SEC))
            frames = max(18, int(round(clip_dur * REEL_FPS)))
            cam = i % 6
            if cam == 0:
                zp = f"zoompan=z='max(1.0,1.12-0.12*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            elif cam == 1:
                zp = f"zoompan=z='min(1.11,1.0+0.11*on/{frames})':x='(iw-iw/zoom)*0.3+((iw-iw/zoom)*0.4)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            elif cam == 2:
                zp = f"zoompan=z='max(1.0,1.11-0.11*on/{frames})':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.65-((ih-ih/zoom)*0.3)*on/{frames}':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            elif cam == 3:
                zp = f"zoompan=z='min(1.10,1.0+0.10*on/{frames})':x='(iw-iw/zoom)*0.7-((iw-iw/zoom)*0.4)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            elif cam == 4:
                zp = f"zoompan=z='max(1.0,1.10-0.10*on/{frames})':x='(iw-iw/zoom)*0.35+((iw-iw/zoom)*0.3)*on/{frames}':y='(ih-ih/zoom)*0.35+((ih-ih/zoom)*0.3)*on/{frames}':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            else:
                zp = f"zoompan=z='min(1.08,1.0+0.08*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            filter_parts.append(f"[{i}:v]{zp},format=rgba,setpts=PTS-STARTPTS[v{i}]")

        # Chain smooth xfade transitions right at each beat boundary t1, t2, t3, t4.
        prev_label = "v0"
        for i in range(1, len(beat_windows)):
            offset = max(0.2, round(beat_windows[i][0], 3))
            trans = transitions[(i - 1) % len(transitions)]
            out_label = f"xf{i}"
            filter_parts.append(
                f"[{prev_label}][v{i}]xfade=transition={trans}:duration={XFADE_SEC:.2f}:offset={offset:.3f}[{out_label}]"
            )
            prev_label = out_label

        pop_hex_0x = "0x" + tokens["pop"].lstrip("#")
        # Composite transparent Chrome HUD + word-by-word karaoke captions + live top timeline progress bar.
        filter_parts.append(f"[{hud_idx}:v]fps={REEL_FPS},format=rgba,setpts=PTS-STARTPTS[hudv]")
        filter_parts.append(f"[{cap_idx}:v]fps={REEL_FPS},format=rgba,setpts=PTS-STARTPTS[capv]")
        bar_w = REEL_WIDTH - 112
        filter_parts.append(f"color=c=black@0.0:s={bar_w}x8:r={REEL_FPS}:d={total_dur:.3f},format=rgba[pbar_bg]")
        filter_parts.append(f"color=c={pop_hex_0x}:s={bar_w}x8:r={REEL_FPS}:d={total_dur:.3f},format=rgba[pbar_fg]")
        filter_parts.append(
            f"[pbar_bg][pbar_fg]overlay=x='-{bar_w}*(1-min(1,t/{total_dur:.3f}))':y=0:shortest=1[pbar_dyn]"
        )
        filter_parts.append(f"[{prev_label}][hudv]overlay=0:0:shortest=1[with_hud]")
        filter_parts.append(f"[with_hud][capv]overlay={CAP_X}:{CAP_Y}:shortest=1[with_cap]")
        filter_parts.append(
            f"[with_cap]drawbox=x=56:y=194:w={bar_w}:h=8:color=white@0.22:t=fill[with_track]"
        )
        filter_parts.append(
            f"[with_track][pbar_dyn]overlay=x=56:y=194:shortest=1,trim=0:{total_dur:.3f},setpts=PTS-STARTPTS,scale=in_range=full:out_range=tv,format=yuv420p[vout]"
        )

        cmd = [
            ffmpeg_bin,
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map", "[vout]",
            "-map", f"{aud_idx}:a",
            "-c:v", "libx264",
            "-profile:v", "high",
            "-level", "4.0",
            "-preset", "faster",
            "-crf", "23",
            "-maxrate", "2200k",
            "-bufsize", "4400k",
            "-g", str(REEL_FPS * 2),
            "-pix_fmt", "yuv420p",
            "-color_range", "tv",
            "-colorspace", "bt709",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
            "-r", str(REEL_FPS),
            "-c:a", "aac",
            "-b:a", "128k",
            "-ar", str(reel_audio.SAMPLE_RATE),
            "-ac", "2",
            "-movflags", "+faststart",
            "-shortest",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
        if res.returncode != 0 or not out_path.is_file():
            raise RuntimeError(f"FFmpeg Reel encode failed (rc={res.returncode}): {res.stderr[-500:]}")

    size_mb = out_path.stat().st_size / (1024.0 * 1024.0)
    LOGGER.info(
        "[4/6 Reel] Rendered 1080x1920 30fps Reel MP4 %s (%.2f MB, %.2fs duration, voice=%s, mood=%s, %.2fs encode)",
        out_path.name,
        size_mb,
        total_dur,
        audio_info["provider"],
        script.get("audio_mood"),
        time.monotonic() - started,
    )
    return {
        "video_path": out_path,
        "cover_path": cover_path,
        "duration": total_dur,
        "size_bytes": out_path.stat().st_size,
        "voice_provider": audio_info["provider"],
        "audio_mood": script.get("audio_mood"),
        "beat_windows": beat_windows,
        "word_count": len(word_timings),
    }
