"""Render 45-second 1080x1920 (9:16, 30 FPS) dynamic-template interactive Instagram Reels.

Features:
- 6 distinct viral visual templates chosen dynamically per story (NO repetitive same-template look):
    studio_glass | bold_flash | cyber_hud | editorial_mag | swiss_brutalist | cinema_spotlight
- Middle-stage visual + context composition (framed image & crisp context centered right in the middle)
- Bottom-anchored word-by-word karaoke CC captions styled to match each template (clearing IG UI)
- 6 strictly unique source/AI/editorial visuals (ZERO duplicate images across beats)
- Calm ~45s neural voiceover + 4-act royalty-free synth music + beat-synced SFX (-15 LUFS)
- Meta Graph API compliant H.264 High (yuv420p tv bt709, progressive, faststart) + AAC 48 kHz stereo MP4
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
XFADE_SEC = 0.28

# Bottom-anchored Closed Captions (CC) strip — sits cleanly at the bottom below the middle stage,
# while staying safely above Instagram's bottom username/audio bar and left of right-side IG icons.
CAP_W = 890
CAP_H = 180
CAP_X = 56
CAP_Y = 1365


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
        (max(14, deep[0]), max(10, deep[1]), max(24, deep[2] + accent[2] // 7)),
        (max(9, deep[0]), max(15, deep[1] + accent[1] // 9), max(24, deep[2] + wash[2] // 6)),
        (max(14, deep[0] + wash[0] // 9), max(10, deep[1]), max(18, deep[2])),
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
        draw.rectangle((0, 0, ov_w // 2 + 80, ov_h), fill=(*accent, 42))
        draw.rectangle((ov_w // 2 - 80, 0, ov_w, ov_h), fill=(*wash, 46))
    elif mode == 5:
        draw.ellipse((110, 460, ov_w - 110, 1520), fill=(*accent, 68))
        draw.ellipse((220, 860, ov_w - 220, 1820), fill=(*wash, 62))
    elif mode == 6:
        draw.ellipse((140, 220, ov_w - 140, 1100), fill=(*accent, 80))
        draw.polygon([(0, 1380), (ov_w, 1180), (ov_w, ov_h), (0, ov_h)], fill=(*wash, 58))
    else:
        draw.polygon([(0, 420), (ov_w, 140), (ov_w, 720), (0, 1020)], fill=(*wash, 68))
        draw.ellipse((-120, 1140, 820, 1980), fill=(*accent, 58))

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
        cx, cy = ov_w // 2, 1020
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
        vd.line([(ov_w // 2, 220), (ov_w // 2, ov_h - 220)], fill=(255, 255, 255, 26), width=2)
        for k in range(5):
            r = 140 + k * 110
            vd.arc((ov_w // 2 - r, 980 - r, ov_w // 2 + r, 980 + r), start=210, end=330, fill=(*accent, 44), width=2)
    elif mode == 5:
        for k in range(14):
            yy = 1240 + k * 58
            vd.line([(80, yy), (ov_w - 80, yy)], fill=(*accent, max(8, 36 - k * 2)), width=2)
        vd.ellipse((220, 580, ov_w - 220, 1520), outline=(255, 255, 255, 20), width=2)
    elif mode == 6:
        for k in range(8):
            y = 260 + k * 210
            vd.line([(80, y), (ov_w - 80, y)], fill=(*accent, 30), width=2)
            vd.ellipse((140 + (k * 130) % 760, y - 7, 154 + (k * 130) % 760, y + 7), fill=(*accent, 78))
    else:
        for k in range(5):
            y0 = 360 + k * 260
            vd.polygon([(0, y0), (ov_w, y0 - 140), (ov_w, y0 - 80), (0, y0 + 60)], outline=(255, 255, 255, 24))

    img = Image.alpha_composite(img, vec).convert("RGB")
    return ImageEnhance.Brightness(img).enhance(0.84 if mode == 5 else 0.94)


def _prepare_vertical_bg(
    img: Image.Image | None,
    palette: dict,
    beat_idx: int,
    seed: int,
    *,
    template: str = "studio_glass",
    is_last: bool = False,
) -> tuple[Image.Image, bool]:
    """Prepare a 1160x2062 overscan 9:16 frame and report whether a middle-framed photo box was placed.

    When framed in the upper-middle showcase (has_framed_media=True), the HUD positions the context
    card directly underneath in the lower-middle so BOTH image and context sit cleanly in the middle!
    """
    ov_w, ov_h = 1160, 2062
    accent = tuple(int(v) for v in palette.get("accent", (245, 168, 48)))

    if img is None:
        return _build_distinct_fallback_plate(ov_w, ov_h, palette, beat_idx, seed), False

    rgb = img.convert("RGB")
    # Cinema Spotlight uses full-bleed dramatic visuals edge-to-edge with subtle darkening for readability.
    if template == "cinema_spotlight":
        fitted = ImageOps.fit(rgb, (ov_w, ov_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.42))
        fitted = ImageEnhance.Contrast(fitted).enhance(1.06)
        fitted = ImageEnhance.Color(fitted).enhance(1.05)
        fitted = ImageEnhance.Brightness(fitted).enhance(0.46 if is_last else 0.72)
        return fitted, False

    # Beat 6 (Interactive Vote / Pause Brief): full atmospheric backdrop so the middle interactive card shines.
    if is_last:
        fitted = ImageOps.fit(rgb, (ov_w, ov_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.42))
        fitted = ImageEnhance.Brightness(fitted.filter(ImageFilter.GaussianBlur(radius=14))).enhance(0.38)
        return fitted, False

    # Middle-stage framed media showcase (ambient matching blurred 9:16 backdrop + crisp centered image box).
    backdrop = ImageOps.fit(rgb, (ov_w, ov_h), method=Image.Resampling.BILINEAR, centering=(0.5, 0.5))
    backdrop = ImageEnhance.Brightness(backdrop.filter(ImageFilter.GaussianBlur(radius=48))).enhance(0.28).convert("RGBA")

    # Frame photo cleanly in the upper-middle zone (y ≈ 395..895 on overscan -> y ≈ 370..835 on 1080x1920).
    box_w, box_h = 980, 510
    fg = ImageOps.fit(rgb, (box_w, box_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.40))
    fg = ImageEnhance.Contrast(fg).enhance(1.05)
    fg = ImageEnhance.Color(fg).enhance(1.04)

    radius = 0 if template in {"swiss_brutalist", "cyber_hud"} else (10 if template == "editorial_mag" else 28)
    mask = Image.new("L", (box_w, box_h), 0)
    if radius > 0:
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, box_w, box_h), radius=radius, fill=255)
    else:
        ImageDraw.Draw(mask).rectangle((0, 0, box_w, box_h), fill=255)

    # Keep clear of IG right icons by centering slightly left (x=68..1048 on 1160 -> ~63..975 on 1080).
    fx = 68
    fy = 415

    # Template-matched frame shadow / accent outline!
    shadow = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    if template == "swiss_brutalist":
        sd.rectangle((fx + 14, fy + 14, fx + box_w + 14, fy + box_h + 14), fill=(*accent, 230))
        backdrop = Image.alpha_composite(backdrop, shadow)
    else:
        if radius > 0:
            sd.rounded_rectangle((fx + 6, fy + 18, fx + box_w + 6, fy + box_h + 18), radius=radius, fill=(0, 0, 0, 175))
        else:
            sd.rectangle((fx + 6, fy + 18, fx + box_w + 6, fy + box_h + 18), fill=(0, 0, 0, 175))
        backdrop = Image.alpha_composite(backdrop, shadow.filter(ImageFilter.GaussianBlur(radius=20)))

    backdrop.paste(fg.convert("RGBA"), (fx, fy), mask)

    # Subtle template border around the framed hero visual.
    border_layer = Image.new("RGBA", (ov_w, ov_h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border_layer)
    if template == "cyber_hud":
        bd.rectangle((fx, fy, fx + box_w, fy + box_h), outline=(*accent, 190), width=3)
        # Tactical glowing corner ticks
        tk = 28
        for cx, cy, dx, dy in (
            (fx, fy, tk, tk),
            (fx + box_w, fy, -tk, tk),
            (fx, fy + box_h, tk, -tk),
            (fx + box_w, fy + box_h, -tk, -tk),
        ):
            bd.line([(cx, cy), (cx + dx, cy)], fill=(*accent, 255), width=6)
            bd.line([(cx, cy), (cx, cy + dy)], fill=(*accent, 255), width=6)
    elif template == "swiss_brutalist":
        bd.rectangle((fx, fy, fx + box_w, fy + box_h), outline=(255, 255, 255, 240), width=4)
    elif template == "editorial_mag":
        bd.rounded_rectangle((fx, fy, fx + box_w, fy + box_h), radius=radius, outline=(255, 255, 255, 85), width=2)
    else:
        bd.rounded_rectangle((fx, fy, fx + box_w, fy + box_h), radius=radius, outline=(*accent, 120), width=2)
    backdrop = Image.alpha_composite(backdrop, border_layer)
    return backdrop.convert("RGB"), True


def _hud_shared_css(tokens: dict[str, str], template: str, allow_remote_fonts: bool) -> str:
    """Build template-specific transparent 1080x1920 CSS for all 6 distinct viral Reel styles."""
    font_link = f'<link rel="stylesheet" href="{html_renderer.GOOGLE_FONTS_LINK}" />' if allow_remote_fonts else ""

    # Per-template visual tokens so all 6 templates look unmistakably different!
    tpl_css = ""
    if template == "bold_flash":
        tpl_css = """
        .pill { border-radius: 8px; background: var(--pop); color: var(--on-pop); border: none; font-weight: 800; }
        .pill .dot { background: var(--on-pop); box-shadow: none; }
        .card-shell {
          border-radius: 14px;
          background: rgba(8, 9, 13, 0.90);
          border: none;
          border-left: 10px solid var(--pop);
          box-shadow: 0 24px 60px rgba(0, 0, 0, 0.72);
        }
        .hook-h1 { font-family: 'Anton', Impact, sans-serif; text-transform: uppercase; letter-spacing: 0.015em; }
        .hook-h1 .hl { background: var(--pop); color: var(--on-pop); padding: 2px 14px; border-radius: 6px; text-shadow: none; }
        .vote-btn { border-radius: 12px; font-family: 'Anton', Impact, sans-serif; letter-spacing: 0.04em; }
        """
    elif template == "cyber_hud":
        tpl_css = """
        .pill { border-radius: 4px; background: rgba(6, 12, 16, 0.88); border: 1.5px solid var(--pop); font-family: 'JetBrains Mono', monospace; letter-spacing: 0.14em; }
        .handle-chip { border-radius: 4px; border: 1px solid rgba(var(--pop-rgb), 0.45); color: var(--pop); }
        .card-shell {
          border-radius: 4px;
          background: rgba(5, 10, 15, 0.88);
          border: 1.5px solid rgba(var(--pop-rgb), 0.72);
          box-shadow: 0 0 36px rgba(var(--pop-rgb), 0.18), inset 0 0 24px rgba(var(--pop-rgb), 0.08);
        }
        .card-micro::before { content: '// '; opacity: 0.85; }
        .hook-h1 { font-family: 'Space Grotesk', sans-serif; font-weight: 800; letter-spacing: -0.02em; }
        .bd-num { border-radius: 4px; }
        .vote-btn { border-radius: 4px; font-family: 'JetBrains Mono', monospace; }
        """
    elif template == "editorial_mag":
        tpl_css = """
        .pill { border-radius: 4px; background: rgba(14, 13, 12, 0.85); border: 1px solid rgba(245, 240, 232, 0.35); letter-spacing: 0.16em; }
        .card-shell {
          border-radius: 10px;
          background: rgba(16, 15, 14, 0.88);
          border: 1px solid rgba(245, 240, 232, 0.25);
          border-top: 4px solid var(--pop);
          box-shadow: 0 24px 60px rgba(0, 0, 0, 0.65);
        }
        .hook-h1 { font-family: 'Playfair Display', Georgia, serif; font-weight: 900; line-height: 1.08; letter-spacing: -0.015em; }
        .setup-h2, .catch-p { font-family: 'Playfair Display', Georgia, serif; font-weight: 700; }
        .stat-num { font-family: 'Playfair Display', Georgia, serif; font-weight: 900; }
        .bd-num { border-radius: 999px; }
        .vote-btn { border-radius: 8px; }
        """
    elif template == "swiss_brutalist":
        tpl_css = """
        .pill { border-radius: 0; background: #f6f4ee; color: #0a0b0e; border: 3px solid #0a0b0e; box-shadow: 5px 5px 0 var(--pop); font-weight: 800; }
        .pill .dot { background: var(--pop); box-shadow: none; }
        .handle-chip { border-radius: 0; background: #0a0b0e; border: 2px solid #f6f4ee; color: #f6f4ee; }
        .card-shell {
          border-radius: 0;
          background: #f6f4ee;
          color: #0b0c10;
          border: 3px solid #0b0c10;
          box-shadow: 10px 10px 0 var(--pop);
        }
        .card-shell h1, .card-shell h2, .card-shell p, .card-shell .bd-txt, .card-shell .stat-lbl, .card-shell .stat-sub, .card-shell .spec-v {
          color: #0b0c10 !important;
          text-shadow: none !important;
        }
        .card-shell .card-micro, .card-shell .bd-title, .card-shell .pause-head, .card-shell .vote-title, .card-shell .spec-k {
          color: var(--on-pop) !important;
          background: var(--pop);
          display: inline-block;
          padding: 5px 12px;
        }
        .card-shell .stat-num { color: #0b0c10 !important; text-shadow: 4px 4px 0 var(--pop) !important; }
        .card-shell .bd-item, .card-shell .spec-row { border-top: 2px solid rgba(11, 12, 16, 0.22); }
        .card-shell .bd-num { border-radius: 0; background: #0b0c10; color: #f6f4ee; }
        .hook-h1 { font-family: 'Anton', Impact, sans-serif; text-transform: uppercase; color: #ffffff; }
        .hook-h1 .hl { background: var(--pop); color: var(--on-pop); padding: 2px 10px; }
        .vote-btn { border-radius: 0; border: 3px solid #0b0c10 !important; }
        .vote-btn.b { background: #0b0c10 !important; color: #f6f4ee !important; }
        """
    elif template == "cinema_spotlight":
        tpl_css = """
        .scrim-top { height: 240px !important; background: linear-gradient(180deg, rgba(0,0,0,0.92) 0%, rgba(0,0,0,0.45) 65%, rgba(0,0,0,0) 100%) !important; }
        .scrim-bottom { height: 520px !important; background: linear-gradient(0deg, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.68) 58%, rgba(0,0,0,0) 100%) !important; }
        .pill { border-radius: 999px; background: rgba(0, 0, 0, 0.45); border: 1px solid rgba(255, 255, 255, 0.25); }
        .card-shell {
          border-radius: 20px;
          background: rgba(8, 10, 14, 0.56);
          border: 1px solid rgba(255, 255, 255, 0.16);
          border-bottom: 4px solid var(--pop);
          box-shadow: 0 20px 60px rgba(0, 0, 0, 0.65);
        }
        .hook-h1 { font-family: 'Space Grotesk', sans-serif; font-weight: 800; letter-spacing: -0.025em; }
        .vote-btn { border-radius: 16px; }
        """
    else:  # studio_glass (MKBHD / Cleo)
        tpl_css = """
        .card-shell {
          border-radius: 28px;
          background: rgba(10, 12, 18, 0.84);
          border: 1.5px solid rgba(var(--pop-rgb), 0.52);
          box-shadow: 0 26px 68px rgba(0, 0, 0, 0.64);
        }
        .hook-h1 { font-family: 'Anton', Impact, sans-serif; text-transform: uppercase; letter-spacing: 0.012em; }
        .vote-btn { border-radius: 20px; }
        """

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
  .scrim-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 340px;
    background: linear-gradient(180deg, rgba(6,8,14,0.86) 0%, rgba(6,8,14,0.34) 60%, rgba(6,8,14,0) 100%);
    pointer-events: none;
  }}
  .scrim-bottom {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 520px;
    background: linear-gradient(0deg, rgba(6,8,14,0.92) 0%, rgba(6,8,14,0.56) 55%, rgba(6,8,14,0) 100%);
    pointer-events: none;
  }}

  /* Top Safe Header (strictly inside IG Reels top safe zone y >= 225) */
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
    padding: 11px 22px;
    border-radius: 999px;
    background: rgba(12, 14, 22, 0.78);
    border: 1.5px solid rgba(255, 255, 255, 0.22);
    font-family: 'Space Grotesk', sans-serif;
    font-size: 21px;
    font-weight: 700;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: #ffffff;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
  }}
  .pill .dot {{
    width: 11px; height: 11px; border-radius: 50%;
    background: var(--pop);
    box-shadow: 0 0 14px var(--pop);
  }}
  .pill.rumor {{
    background: var(--pop);
    color: var(--on-pop);
    border-color: transparent;
  }}
  .pill.rumor .dot {{
    background: var(--on-pop);
    box-shadow: none;
  }}
  .handle-chip {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 19px;
    font-weight: 600;
    color: rgba(255, 255, 255, 0.85);
    padding: 9px 18px;
    border-radius: 999px;
    background: rgba(10, 12, 18, 0.62);
    border: 1px solid rgba(255, 255, 255, 0.16);
  }}

  /* MIDDLE HERO STAGE:
     - When beat has a framed upper-middle photo (mode-below-media), context sits directly beneath photo (y: 880..1310).
     - When beat has full-bleed / editorial backdrop (mode-center), context sits dead-center in the middle (y: 350..1310). */
  .stage-center {{
    position: absolute;
    top: 350px;
    bottom: 580px;
    left: 56px;
    right: 120px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    z-index: 10;
  }}
  .stage-below-media {{
    position: absolute;
    top: 885px;
    height: 430px;
    left: 56px;
    right: 120px;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    z-index: 10;
  }}

  .card-shell {{
    padding: 28px 32px;
  }}
  .card-micro {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.13em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 12px;
  }}
  .hl {{
    color: var(--pop);
    text-shadow: 0 0 28px rgba(var(--pop-rgb), 0.42);
  }}

  /* Hook Headline */
  .hook-bar {{
    width: 80px; height: 7px; border-radius: 4px;
    background: var(--pop);
    margin-bottom: 16px;
    box-shadow: 0 0 22px rgba(var(--pop-rgb), 0.75);
  }}
  .hook-h1 {{
    line-height: 1.06;
    color: #ffffff;
    text-shadow: 0 10px 30px rgba(0, 0, 0, 0.85);
  }}

  /* Setup Card */
  .setup-h2 {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 36px;
    font-weight: 700;
    line-height: 1.22;
    letter-spacing: -0.018em;
    color: #ffffff;
  }}

  /* Deep-Dive 01/02/03 Card */
  .bd-title {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 12px;
  }}
  .bd-item {{
    display: flex;
    align-items: flex-start;
    gap: 14px;
    padding: 10px 0;
    border-top: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .bd-num {{
    flex: 0 0 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--pop);
    color: var(--on-pop);
    font-family: 'JetBrains Mono', monospace;
    font-size: 17px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .bd-txt {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 25px;
    font-weight: 600;
    line-height: 1.24;
    color: #ffffff;
  }}

  /* Numbers / Stat Spotlight */
  .stat-num {{
    font-family: 'Anton', 'Space Grotesk', sans-serif;
    line-height: 0.98;
    color: var(--pop);
    text-shadow: 0 10px 36px rgba(var(--pop-rgb), 0.42);
    margin: 4px 0 10px 0;
  }}
  .stat-lbl {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #ffffff;
    margin-bottom: 10px;
  }}
  .stat-sub {{
    font-size: 26px;
    font-weight: 500;
    line-height: 1.32;
    color: rgba(238, 240, 246, 0.92);
  }}

  /* Reality Check (Upside vs Catch) */
  .catch-stack {{
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}
  .catch-row {{
    padding: 20px 26px;
  }}
  .catch-p {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 27px;
    font-weight: 700;
    line-height: 1.24;
    color: #ffffff;
  }}

  /* Interactive Closer (Vote OR Pause Brief) */
  .vote-title {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 700;
    letter-spacing: 0.10em;
    text-transform: uppercase;
    color: var(--pop);
    margin-bottom: 24px;
    text-align: center;
  }}
  .vote-options {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
  }}
  .vote-btn {{
    padding: 28px 16px;
    font-family: 'Space Grotesk', sans-serif;
    font-size: 32px;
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
  .pause-head {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px;
    font-weight: 700;
    color: var(--pop);
    letter-spacing: 0.08em;
    margin-bottom: 18px;
  }}
  .spec-row {{
    padding: 13px 0;
    border-top: 1px solid rgba(255, 255, 255, 0.14);
  }}
  .spec-k {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 15px;
    font-weight: 700;
    color: var(--pop);
    letter-spacing: 0.12em;
    margin-bottom: 5px;
  }}
  .spec-v {{
    font-size: 26px;
    font-weight: 600;
    line-height: 1.26;
    color: #ffffff;
  }}
  {tpl_css}
</style>"""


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
    if template not in reel_director.REEL_TEMPLATES:
        template = "studio_glass"
    tokens = html_renderer._derive_css_tokens(palette, "pubity_flash")
    css = _hud_shared_css(tokens, template, allow_remote_fonts=allow_remote_fonts)
    is_rumor = bool(topic.get("is_rumor"))
    beats = reel_script.get("beats") or []
    flags = framed_flags if (framed_flags and len(framed_flags) >= len(beats)) else [False] * len(beats)
    docs: list[str] = []

    for idx, beat in enumerate(beats[:8]):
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
            hl_html = html_renderer._format_highlighted_text(raw_banner, highlight_class="hl")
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
        f"--screenshot={out_png.resolve()}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
    if res.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"Transparent Chrome HUD screenshot failed (rc={res.returncode}): {res.stderr[:200]}")
    return out_png


def _render_pillow_fallback_hud_png(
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
    draw.text((84, 242), str(beat.get("kicker") or "TECH")[:20].upper(), font=cg._load_font("display", 24), fill=(255, 255, 255, 255))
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
    font = cg._load_font("display", 46 if has_framed else 54)
    lines = cg._wrap_text(draw, title_txt, font, REEL_WIDTH - 200, max_lines=4)
    y = 920 if has_framed else 760
    for ln in lines:
        draw.text((58, y + 3), ln, font=font, fill=(0, 0, 0, 200))
        draw.text((56, y), ln, font=font, fill=(255, 255, 255, 255))
        y += 62
    draw.text((REEL_WIDTH - 280, 242), handle, font=cg._load_font("mono", 20), fill=(255, 255, 255, 210))
    canvas.save(out_png, format="PNG")
    return out_png


def _group_words_into_phrases(word_timings: list[dict[str, Any]], max_words: int = 4, max_chars: int = 28) -> list[list[dict[str, Any]]]:
    """Group word timestamps into calm, readable 3-4 word bottom CC phrases."""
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
    *,
    template: str = "studio_glass",
) -> Path:
    """Render bottom-anchored karaoke CC PNGs styled to match the active Reel template."""
    pop_hex = tokens["pop"].lstrip("#")
    pop_rgb = (int(pop_hex[0:2], 16), int(pop_hex[2:4], 16), int(pop_hex[4:6], 16))
    on_pop_rgb = (10, 11, 15, 255) if tokens["on_pop"] != "#ffffff" else (255, 255, 255, 255)

    blank_png = work_dir / "cap_blank.png"
    Image.new("RGBA", (CAP_W, CAP_H), (0, 0, 0, 0)).save(blank_png, format="PNG")

    font_kind = "mono" if template == "cyber_hud" else "display"
    base_size = 44 if template == "cyber_hud" else 48
    font = cg._load_font(font_kind, base_size)
    phrases = _group_words_into_phrases(word_timings)
    segments: list[tuple[Path, float]] = []
    cursor_t = 0.0
    frame_idx = 0

    for phrase in phrases:
        words = [str(w["word"]).upper() if template in {"bold_flash", "swiss_brutalist", "cyber_hud"} else str(w["word"]) for w in phrase]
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
            pad_x, pad_y, gap = 14, 9, 15
            widths = [int(cg._text_width(draw, w, font)) + (pad_x * 2 if i == active_i else 0) for i, w in enumerate(words)]
            total_w = sum(widths) + gap * max(0, len(words) - 1)
            use_font = font
            if total_w > CAP_W - 28:
                use_font = cg._load_font(font_kind, 38)
                widths = [int(cg._text_width(draw, w, use_font)) + (pad_x * 2 if i == active_i else 0) for i, w in enumerate(words)]
                total_w = sum(widths) + gap * max(0, len(words) - 1)

            x = max(10, (CAP_W - total_w) // 2)
            base_y = 56
            bar_box = (max(0, x - 22), base_y - 18, min(CAP_W, x + total_w + 22), base_y + use_font.size + 24)

            if template == "swiss_brutalist":
                draw.rectangle((bar_box[0] + 6, bar_box[1] + 6, bar_box[2] + 6, bar_box[3] + 6), fill=(*pop_rgb, 240))
                draw.rectangle(bar_box, fill=(10, 11, 15, 245), outline=(246, 244, 238, 255), width=3)
            elif template == "cyber_hud":
                draw.rectangle(bar_box, fill=(5, 10, 16, 220), outline=(*pop_rgb, 210), width=2)
            elif template == "cinema_spotlight":
                draw.rounded_rectangle(bar_box, radius=14, fill=(0, 0, 0, 145))
            elif template == "editorial_mag":
                draw.rounded_rectangle(bar_box, radius=10, fill=(14, 13, 12, 215), outline=(255, 255, 255, 70), width=1)
            else:
                draw.rounded_rectangle(bar_box, radius=22, fill=(8, 10, 16, 195))

            for i, word in enumerate(words):
                if i == active_i:
                    pill_box = (x, base_y - pad_y, x + widths[i], base_y + use_font.size + pad_y + 4)
                    if template == "cinema_spotlight":
                        # Clean glowing accent underline instead of heavy box!
                        draw.text((x + pad_x + 2, base_y + 2), word, font=use_font, fill=(0, 0, 0, 210))
                        draw.text((x + pad_x, base_y), word, font=use_font, fill=(*pop_rgb, 255))
                        draw.rectangle((x + pad_x, base_y + use_font.size + 8, x + widths[i] - pad_x, base_y + use_font.size + 13), fill=(*pop_rgb, 255))
                    elif template in {"swiss_brutalist", "cyber_hud"}:
                        draw.rectangle(pill_box, fill=(*pop_rgb, 255))
                        draw.text((x + pad_x, base_y), word, font=use_font, fill=on_pop_rgb)
                    else:
                        draw.rounded_rectangle(pill_box, radius=14, fill=(*pop_rgb, 255))
                        draw.text((x + pad_x, base_y), word, font=use_font, fill=on_pop_rgb)
                else:
                    draw.text((x + 2, base_y + 2), word, font=use_font, fill=(0, 0, 0, 200))
                    draw.text((x, base_y), word, font=use_font, fill=(248, 249, 252, 255))
                x += widths[i] + gap

            cap_png = work_dir / f"cap_{frame_idx:04d}.png"
            img.save(cap_png, format="PNG")
            segments.append((cap_png, dur))
            cursor_t = round(cursor_t + dur, 4)
            frame_idx += 1

    if cursor_t < total_duration - 0.02:
        segments.append((blank_png, round(total_duration - cursor_t, 4)))
    if not segments:
        segments.append((blank_png, total_duration))

    manifest = work_dir / "captions.concat.txt"
    lines = ["ffconcat version 1.0"]
    for path, dur in segments:
        escaped = path.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {max(0.03, dur):.4f}")
    last_escaped = segments[-1][0].resolve().as_posix().replace("'", "'\\''")
    lines.append(f"file '{last_escaped}'")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def _write_hud_concat(hud_pngs: list[Path], beat_windows: list[tuple[float, float]], work_dir: Path) -> Path:
    manifest = work_dir / "hud.concat.txt"
    lines = ["ffconcat version 1.0"]
    for png, (t_start, t_end) in zip(hud_pngs, beat_windows):
        escaped = png.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {max(0.1, t_end - t_start):.4f}")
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
    """Render a complete ~45-second 1080x1920 30 FPS dynamic-template Instagram Reel MP4 + cover JPEG."""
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
    template = str(script.get("template") or "studio_glass").strip().lower()
    if template not in reel_director.REEL_TEMPLATES:
        template = "studio_glass"
    beats = list(script["beats"])[:8]

    # Build synthetic storyboard so populate_unique_slide_images guarantees strictly unique visuals across all beats.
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

        # 1) Calm neural voiceover + exact millisecond word timestamps + aligned beat cut windows.
        audio_info = reel_audio.synthesize_voiceover_and_timings(
            script, work_dir, ffmpeg_bin, allow_network=allow_network_tts
        )
        total_dur = float(audio_info["total_duration"])
        beat_windows = audio_info["beat_windows"]
        word_timings = audio_info["word_timings"]

        # 2) Synthesize 4-act copyright-free synth music bed + beat-synced SFX & master stereo audio.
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

        # 3) Save strictly distinct 9:16 middle-stage backgrounds & track framed-media beats.
        bg_paths: list[Path] = []
        framed_flags: list[bool] = []
        for idx in range(len(beats)):
            slot = unique_slots[idx] if idx < len(unique_slots) else None
            raw_img = slot["image"] if isinstance(slot, dict) and isinstance(slot.get("image"), Image.Image) else None
            bg_img, is_framed = _prepare_vertical_bg(
                raw_img,
                palette,
                idx,
                seed,
                template=template,
                is_last=(idx == len(beats) - 1),
            )
            bg_p = work_dir / f"bg_{idx:02d}.jpg"
            bg_img.save(bg_p, format="JPEG", quality=92)
            bg_paths.append(bg_p)
            framed_flags.append(is_framed)

        # 4) Render template-matched transparent RGBA 1080x1920 Chrome HUD plates (Pillow fallback if Chrome absent).
        hud_docs = build_reel_hud_html_docs(
            topic,
            script,
            palette,
            handle=handle,
            framed_flags=framed_flags,
            allow_remote_fonts=allow_remote_fonts,
        )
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
                for beat, dst, flg in zip(beats, hud_pngs, framed_flags):
                    _render_pillow_fallback_hud_png(beat, palette, dst, handle, has_framed=flg)
        else:
            for beat, dst, flg in zip(beats, hud_pngs, framed_flags):
                _render_pillow_fallback_hud_png(beat, palette, dst, handle, has_framed=flg)

        # Export crisp 1080x1920 9:16 cover JPEG (Beat 1 middle-stage visual + Beat 1 transparent HUD).
        with Image.open(bg_paths[0]) as bg0, Image.open(hud_pngs[0]) as hud0:
            cover_base = ImageOps.fit(bg0.convert("RGBA"), (REEL_WIDTH, REEL_HEIGHT), method=Image.Resampling.LANCZOS)
            cover_comp = Image.alpha_composite(cover_base, hud0.convert("RGBA")).convert("RGB")
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            cover_comp.save(cover_path, format="JPEG", quality=94, optimize=True)

        # 5) Render HUD concat & bottom-anchored template-styled karaoke CC concat manifests.
        hud_concat = _write_hud_concat(hud_pngs, beat_windows, work_dir)
        cap_concat = _render_karaoke_concat(word_timings, total_dur, tokens, work_dir, template=template)

        # 6) Build FFmpeg 30 FPS gentle motion + xfade + RGBA HUD + bottom CC + animated top progress bar!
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
        transitions = ("slideleft", "fade", "smoothright", "wipeup", "smoothleft", "fadeblack")
        for i, (t_start, t_end) in enumerate(beat_windows):
            is_last = (i == len(beat_windows) - 1)
            clip_dur = max(0.6, (t_end - t_start) + (0.0 if is_last else XFADE_SEC))
            frames = max(18, int(round(clip_dur * REEL_FPS)))
            # Gentle calm camera drift (1.00..1.05x on framed beats so photo stays centered; 1.00..1.10x on full-bleed).
            if framed_flags[i]:
                if i % 2 == 0:
                    zp = f"zoompan=z='min(1.04,1.0+0.04*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
                else:
                    zp = f"zoompan=z='max(1.0,1.04-0.04*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            else:
                cam = i % 4
                if cam == 0:
                    zp = f"zoompan=z='max(1.0,1.10-0.10*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
                elif cam == 1:
                    zp = f"zoompan=z='min(1.09,1.0+0.09*on/{frames})':x='(iw-iw/zoom)*0.3+((iw-iw/zoom)*0.4)*on/{frames}':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
                elif cam == 2:
                    zp = f"zoompan=z='max(1.0,1.09-0.09*on/{frames})':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.6-((ih-ih/zoom)*0.25)*on/{frames}':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
                else:
                    zp = f"zoompan=z='min(1.07,1.0+0.07*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={REEL_WIDTH}x{REEL_HEIGHT}:fps={REEL_FPS}"
            filter_parts.append(f"[{i}:v]{zp},format=rgba,setpts=PTS-STARTPTS[v{i}]")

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
        filter_parts.append(f"[{hud_idx}:v]fps={REEL_FPS},format=rgba,setpts=PTS-STARTPTS[hudv]")
        filter_parts.append(f"[{cap_idx}:v]fps={REEL_FPS},format=rgba,setpts=PTS-STARTPTS[capv]")
        bar_w = REEL_WIDTH - 112
        bar_h = 10 if template == "swiss_brutalist" else 7
        filter_parts.append(f"color=c=black@0.0:s={bar_w}x{bar_h}:r={REEL_FPS}:d={total_dur:.3f},format=rgba[pbar_bg]")
        filter_parts.append(f"color=c={pop_hex_0x}:s={bar_w}x{bar_h}:r={REEL_FPS}:d={total_dur:.3f},format=rgba[pbar_fg]")
        filter_parts.append(
            f"[pbar_bg][pbar_fg]overlay=x='-{bar_w}*(1-min(1,t/{total_dur:.3f}))':y=0:shortest=1[pbar_dyn]"
        )
        filter_parts.append(f"[{prev_label}][hudv]overlay=0:0:shortest=1[with_hud]")
        filter_parts.append(f"[with_hud][capv]overlay={CAP_X}:{CAP_Y}:shortest=1[with_cap]")
        filter_parts.append(
            f"[with_cap]drawbox=x=56:y=194:w={bar_w}:h={bar_h}:color=white@0.22:t=fill[with_track]"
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
        "[4/6 Reel] Rendered 1080x1920 30fps Reel MP4 %s (%.2f MB, %.2fs, template=%s, voice=%s, mood=%s, %.2fs encode)",
        out_path.name,
        size_mb,
        total_dur,
        template,
        audio_info["provider"],
        script.get("audio_mood"),
        time.monotonic() - started,
    )
    return {
        "video_path": out_path,
        "cover_path": cover_path,
        "duration": total_dur,
        "size_bytes": out_path.stat().st_size,
        "template": template,
        "voice_provider": audio_info["provider"],
        "audio_mood": script.get("audio_mood"),
        "beat_windows": beat_windows,
        "word_count": len(word_timings),
    }
