"""Pillow drawing primitives: scrims, grain, pills, photo frames, mastheads and footers.
"""
from __future__ import annotations

import math
import random

from PIL import (
    Image,
    ImageChops,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
    ImageStat,
)

from poster.render.carousel.constants import (
    CARD_HEIGHT,
    CARD_WIDTH,
    INK_MUTED,
    INK_PRIMARY,
    LIGHT_MUTED,
    LIGHT_PRIMARY,
)
from poster.render.fonts import load_font, text_width, wrap_text
from poster.utils.imaging import flatten_to_rgb
from poster.utils.text import strip_invisible


def analyze_image(img: Image.Image) -> dict:
    w, h = img.size
    aspect = w / max(1, h)
    sample = flatten_to_rgb(img, (242, 240, 234)).resize((32, 32), Image.Resampling.BILINEAR).convert("L")
    luma = ImageStat.Stat(sample).mean[0]
    return {"width": w, "height": h, "aspect": aspect, "luma": luma}


def fit_photo_panel(
    img: Image.Image,
    target_w: int,
    target_h: int,
    matte_rgb: tuple[int, int, int],
    crop_focus: tuple[float, float] = (0.5, 0.36),
    allow_contain_for_wide: bool = True,
) -> Image.Image:
    rgb = flatten_to_rgb(img, matte_rgb)
    src_w, src_h = rgb.size
    src_aspect = src_w / max(1, src_h)
    dst_aspect = target_w / max(1, target_h)

    if allow_contain_for_wide and (src_aspect > dst_aspect * 1.75 or src_aspect < dst_aspect * 0.50):
        backdrop = ImageOps.fit(rgb, (target_w, target_h), method=Image.Resampling.BILINEAR, centering=(0.5, 0.5))
        backdrop = ImageEnhance.Brightness(backdrop.filter(ImageFilter.GaussianBlur(radius=34))).enhance(0.55)
        pad = 20
        contained = ImageOps.contain(rgb, (max(40, target_w - pad * 2), max(40, target_h - pad * 2)), method=Image.Resampling.LANCZOS)
        cw, ch = contained.size
        canvas = backdrop.convert("RGBA")
        mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw, ch), radius=12, fill=255)
        canvas.paste(contained.convert("RGBA"), ((target_w - cw) // 2, (target_h - ch) // 2), mask)
        return canvas

    return ImageOps.fit(rgb, (target_w, target_h), method=Image.Resampling.LANCZOS, centering=crop_focus).convert("RGBA")


def apply_analog_grain(image: Image.Image, strength: float = 0.18) -> Image.Image:
    if strength <= 0:
        return image.convert("RGBA")
    w, h = image.size
    base_rgb = image.convert("RGB")
    fine = Image.effect_noise((w, h), 20).convert("RGB")
    med = Image.effect_noise((max(1, w // 2), max(1, h // 2)), 22).resize((w, h), resample=Image.Resampling.BILINEAR).convert("RGB")
    grain = Image.blend(fine, med, alpha=0.35)
    soft = ImageChops.soft_light(base_rgb, grain)
    return Image.blend(base_rgb, soft, alpha=strength).convert("RGBA")


def apply_linear_scrim(
    canvas: Image.Image,
    start_y: int,
    end_y: int,
    color_rgb: tuple[int, int, int],
    start_alpha: int = 0,
    end_alpha: int = 244,
) -> Image.Image:
    if end_y <= start_y:
        return canvas
    grad = Image.linear_gradient("L").resize((1, end_y - start_y), resample=Image.Resampling.BILINEAR)
    span = end_alpha - start_alpha
    grad = grad.point(lambda p: max(0, min(255, int(start_alpha + (p / 255.0) * span))))
    full_alpha = Image.new("L", canvas.size, 0)
    full_alpha.paste(grad.resize((CARD_WIDTH, end_y - start_y), resample=Image.Resampling.NEAREST), (0, start_y))
    if end_y < CARD_HEIGHT and end_alpha > 0:
        ImageDraw.Draw(full_alpha).rectangle((0, end_y, CARD_WIDTH, CARD_HEIGHT), fill=end_alpha)
    overlay = Image.new("RGBA", canvas.size, (*color_rgb, 255))
    overlay.putalpha(full_alpha)
    return Image.alpha_composite(canvas, overlay)


def apply_motif(
    canvas: Image.Image,
    motif: str,
    palette: dict,
    dark_mode: bool,
    seed: int,
    hero_photo: Image.Image | None = None,
) -> Image.Image:
    """Apply a subtle per-post background motif harmonized to the live palette."""
    accent, wash, highlight = palette["accent"], palette["wash"], palette["highlight"]
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    stroke = (255, 255, 255, 16) if dark_mode else (*INK_PRIMARY, 16)

    if motif == "dot_grid":
        for y in range(118, CARD_HEIGHT - 125, 30):
            for x in range(36, CARD_WIDTH - 36, 30):
                draw.ellipse((x - 1, y - 1, x + 1, y + 1), fill=stroke)
        return Image.alpha_composite(canvas, layer)

    if motif == "arch_lines":
        for x in (68, CARD_WIDTH // 2, CARD_WIDTH - 68):
            draw.line((x, 108, x, CARD_HEIGHT - 128), fill=stroke, width=1)
        for y in (360, 740, 1080):
            draw.line((68, y, CARD_WIDTH - 68, y), fill=stroke, width=1)
        # Subtle editorial corner crop marks
        mark = (*accent, 110)
        for cx, cy in ((42, 42), (CARD_WIDTH - 42, 42), (42, CARD_HEIGHT - 42), (CARD_WIDTH - 42, CARD_HEIGHT - 42)):
            draw.line((cx - 10, cy, cx + 10, cy), fill=mark, width=2)
            draw.line((cx, cy - 10, cx, cy + 10), fill=mark, width=2)
        return Image.alpha_composite(canvas, layer)

    if motif == "concentric_rings":
        rng = random.Random(seed + 5)
        cx = int(CARD_WIDTH * rng.uniform(0.68, 0.92))
        cy = int(CARD_HEIGHT * rng.uniform(0.18, 0.42))
        ring_stroke = (*accent, 34) if dark_mode else (*accent, 38)
        for r in (130, 220, 310, 400, 490):
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=ring_stroke, width=2)
        return Image.alpha_composite(canvas, layer)

    if motif == "ambient_blur" and hero_photo is not None:
        base_bg = palette["dark_surface"] if dark_mode else palette["light_surface"]
        ambient = ImageOps.fit(flatten_to_rgb(hero_photo, base_bg), canvas.size, method=Image.Resampling.BILINEAR)
        ambient = ambient.filter(ImageFilter.GaussianBlur(radius=92))
        if dark_mode:
            ambient = ImageEnhance.Brightness(ambient).enhance(0.24).convert("RGBA")
            return Image.blend(canvas, ambient, alpha=0.62)
        soft = Image.blend(ambient, Image.new("RGB", canvas.size, base_bg), alpha=0.86).convert("RGBA")
        return Image.blend(canvas, soft, alpha=0.72)

    if motif == "riso_shapes":
        paper_rgb = canvas.convert("RGB")
        paper_rgb = _multiply_ink_shape(paper_rgb, lambda d: d.ellipse((620, 620, 1260, 1180), fill=highlight), 2.0)
        paper_rgb = _multiply_ink_shape(paper_rgb, lambda d: d.pieslice((-120, 720, 620, 1210), 270, 90, fill=wash), 2.0)
        return paper_rgb.convert("RGBA")

    return canvas


def _multiply_ink_shape(canvas_rgb: Image.Image, draw_fn, blur_radius: float = 1.5) -> Image.Image:
    ink = Image.new("RGB", canvas_rgb.size, (255, 255, 255))
    draw_fn(ImageDraw.Draw(ink))
    if blur_radius > 0:
        ink = ink.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return ImageChops.multiply(canvas_rgb, ink)


def composite_rounded_box(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
    width: int = 0,
) -> Image.Image:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    return Image.alpha_composite(canvas, overlay)


def draw_pill(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    bg_fill: tuple[int, int, int, int],
    text_fill: tuple[int, int, int, int],
    outline_fill: tuple[int, int, int, int] | None = None,
    align_right: bool = False,
    font_weight: str = "mono",
    font_size: int = 14,
    pad_x: int = 15,
    height: int = 30,
) -> tuple[Image.Image, int]:
    font = load_font(font_weight, font_size)
    probe = ImageDraw.Draw(canvas)
    tw = text_width(probe, text, font)
    box_w = int(tw + pad_x * 2)
    left = (x - box_w) if align_right else x
    canvas = composite_rounded_box(
        canvas,
        (left, y, left + box_w, y + height),
        radius=height // 2,
        fill=bg_fill,
        outline=outline_fill,
        width=1 if outline_fill else 0,
    )
    text_y = y + max(4, (height - font_size) // 2 - 2)
    ImageDraw.Draw(canvas).text((left + pad_x, text_y), text, font=font, fill=text_fill)
    return canvas, box_w


def draw_kicker(
    canvas: Image.Image,
    text: str,
    x: int,
    y: int,
    spec: dict,
    palette: dict,
) -> Image.Image:
    """Draw a per-post styled category kicker (solid pill, outline, mono bracket, or accent bar)."""
    accent, deep = palette["accent"], palette["deep"]
    dark = spec["dark_mode"]
    ks = spec["kicker_style"]
    if ks == "solid_pill":
        canvas, _ = draw_pill(canvas, text, x, y, (*accent, 245), (255, 255, 255, 255), height=30)
        return canvas
    if ks == "outline_pill":
        bg = (*palette["dark_surface"], 220) if dark else (*palette["light_surface"], 235)
        fg = (*accent, 255) if dark else (*deep, 255)
        canvas, _ = draw_pill(canvas, text, x, y, bg, fg, outline_fill=(*accent, 210), height=30)
        return canvas
    if ks == "bracket_mono":
        font = load_font("mono", 16)
        fill = (*accent, 255) if dark else (*deep, 255)
        ImageDraw.Draw(canvas).text((x, y + 6), f"[ {text} ]", font=font, fill=fill)
        return canvas
    # accent_bar
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((x, y + 6, x + 5, y + 26), fill=(*accent, 255))
    font = load_font("mono", 15)
    fill = (*LIGHT_PRIMARY, 245) if dark else (*INK_PRIMARY, 245)
    draw.text((x + 14, y + 7), text, font=font, fill=fill)
    return canvas


def paste_photo_frame(
    canvas: Image.Image,
    photo: Image.Image,
    box: tuple[int, int, int, int],
    palette: dict,
    frame_style: str = "elevated_shadow",
    dark_mode: bool = False,
    credit_text: str = "",
    crop_focus: tuple[float, float] = (0.5, 0.36),
) -> Image.Image:
    """Mount a source photograph using the post's dynamic frame treatment."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    accent, deep = palette["accent"], palette["deep"]
    matte_rgb = deep if dark_mode else palette["buff_surface"]
    short_credit = credit_text if len(credit_text) <= 28 else credit_text[:25].rstrip() + "…"

    if frame_style == "polaroid_mat":
        mat_fill = (30, 34, 42, 248) if dark_mode else (255, 255, 255, 252)
        mat_border = (255, 255, 255, 42) if dark_mode else (20, 22, 24, 34)
        shadow = Image.new("RGBA", (CARD_WIDTH // 2, CARD_HEIGHT // 2), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle((x0 // 2, (y0 + 10) // 2, x1 // 2, (y1 + 12) // 2), radius=8, fill=(0, 0, 0, 80))
        canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(radius=14)).resize(canvas.size, Image.Resampling.BILINEAR))
        canvas = composite_rounded_box(canvas, box, radius=16, fill=mat_fill, outline=mat_border, width=1)
        pad = 16
        bot_pad = 44 if short_credit else 16
        ix0, iy0, ix1, iy1 = x0 + pad, y0 + pad, x1 - pad, y1 - bot_pad
        iw, ih = max(40, ix1 - ix0), max(40, iy1 - iy0)
        fitted = fit_photo_panel(photo, iw, ih, matte_rgb=matte_rgb, crop_focus=crop_focus)
        mask = Image.new("L", (iw, ih), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, iw, ih), radius=10, fill=255)
        canvas.paste(fitted, (ix0, iy0), mask)
        if short_credit:
            cfont = load_font("mono", 13)
            cfill = (*LIGHT_MUTED, 235) if dark_mode else (*INK_MUTED, 240)
            ImageDraw.Draw(canvas).text((ix0 + 4, iy1 + 13), f"SOURCE PHOTO  ·  {short_credit}", font=cfont, fill=cfill)
        return canvas

    radius = 12 if frame_style == "offset_block" else 18
    if frame_style == "offset_block":
        canvas = composite_rounded_box(canvas, (x0 + 10, y0 + 10, x1 + 10, y1 + 10), radius=radius, fill=(*accent, 238))
    else:
        shadow = Image.new("RGBA", (CARD_WIDTH // 2, CARD_HEIGHT // 2), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            (x0 // 2, (y0 + 10) // 2, x1 // 2, (y1 + 12) // 2),
            radius=max(2, radius // 2),
            fill=(0, 0, 0, 115 if dark_mode else 82),
        )
        canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(radius=14)).resize(canvas.size, Image.Resampling.BILINEAR))

    fitted = fit_photo_panel(photo, w, h, matte_rgb=matte_rgb, crop_focus=crop_focus)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    canvas.paste(fitted, (x0, y0), mask)

    if frame_style == "offset_block":
        border, bwidth = (*INK_PRIMARY, 240) if not dark_mode else (*LIGHT_PRIMARY, 210), 3
    elif frame_style == "hairline_glow":
        border, bwidth = (*accent, 200), 2
    else:
        border, bwidth = (255, 255, 255, 44) if dark_mode else (20, 22, 24, 34), 2

    canvas = composite_rounded_box(canvas, box, radius=radius, fill=(0, 0, 0, 0), outline=border, width=bwidth)
    if short_credit:
        canvas, _ = draw_pill(
            canvas,
            f"SOURCE · {short_credit}",
            x1 - 14,
            y1 - 40,
            bg_fill=(14, 16, 22, 198),
            text_fill=(*LIGHT_PRIMARY, 242),
            outline_fill=(255, 255, 255, 55),
            align_right=True,
            font_size=12,
            pad_x=11,
            height=26,
        )
    return canvas


def draw_masthead(
    canvas: Image.Image,
    topic: dict,
    handle: str,
    accent: tuple[int, int, int],
    primary_fill: tuple[int, int, int, int],
    muted_fill: tuple[int, int, int, int],
    rule_fill: tuple[int, int, int, int] | None = None,
    frosted: bool = False,
    margin_x: int = 68,
) -> Image.Image:
    top_y = 48
    source = strip_invisible(topic.get("source", "Tech News")).upper()
    date_label = topic["published"].strftime("%b %d, %Y").upper().replace(" 0", " ")
    meta = f"{source}  ·  {date_label}"

    if frosted:
        font_b = load_font("semibold", 16)
        probe = ImageDraw.Draw(canvas)
        left_text = f"CHRONO BYTE  ·  {handle}"
        lw = int(text_width(probe, left_text, font_b) + 46)
        canvas = composite_rounded_box(
            canvas,
            (margin_x, top_y - 6, margin_x + lw, top_y + 30),
            radius=18,
            fill=(14, 16, 22, 198),
            outline=(255, 255, 255, 55),
            width=1,
        )
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle((margin_x + 14, top_y + 7, margin_x + 24, top_y + 17), radius=2, fill=(*accent, 255))
        draw.text((margin_x + 32, top_y + 2), left_text, font=font_b, fill=(*LIGHT_PRIMARY, 248))
        canvas, _ = draw_pill(
            canvas,
            meta,
            CARD_WIDTH - margin_x,
            top_y - 6,
            bg_fill=(14, 16, 22, 198),
            text_fill=(*LIGHT_PRIMARY, 238),
            outline_fill=(255, 255, 255, 55),
            align_right=True,
            font_size=14,
            pad_x=15,
            height=36,
        )
        return canvas

    draw = ImageDraw.Draw(canvas)
    font_bold = load_font("semibold", 18)
    font_reg = load_font("regular", 18)
    draw.rounded_rectangle((margin_x, top_y + 4, margin_x + 12, top_y + 16), radius=3, fill=(*accent, 255))
    brand = "CHRONO BYTE"
    draw.text((margin_x + 22, top_y), brand, font=font_bold, fill=primary_fill)
    brand_w = text_width(draw, brand, font_bold)
    draw.text((margin_x + 28 + brand_w, top_y), f" ·  {handle}", font=font_reg, fill=muted_fill)
    meta_w = text_width(draw, meta, font_reg)
    draw.text((CARD_WIDTH - margin_x - meta_w, top_y), meta, font=font_reg, fill=muted_fill)
    if rule_fill is not None:
        draw.line((margin_x, 96, CARD_WIDTH - margin_x, 96), fill=rule_fill, width=1)
    return canvas


def draw_progress_footer(
    canvas: Image.Image,
    current_idx: int,
    total_slides: int,
    handle: str,
    label: str,
    accent: tuple[int, int, int],
    muted_fill: tuple[int, int, int, int],
    divider_fill: tuple[int, int, int, int] | None,
    badge_bg: tuple[int, int, int, int],
    badge_text: tuple[int, int, int, int],
    badge_outline: tuple[int, int, int, int] | None = None,
    margin_x: int = 68,
    progress_style: str = "dots",
) -> Image.Image:
    draw = ImageDraw.Draw(canvas)
    if divider_fill is not None:
        draw.line((margin_x, 1222, CARD_WIDTH - margin_x, 1222), fill=divider_fill, width=1)

    footer_y = 1244
    col_font = load_font("regular", 17)
    short_label = label if len(label) <= 14 else label[:13].rstrip()
    draw.text((margin_x, footer_y + 6), f"{handle}  ·  {short_label}", font=col_font, fill=muted_fill)

    if total_slides > 1:
        mid_y = footer_y + 16
        if progress_style == "bar":
            bar_w = 136
            bx0 = (CARD_WIDTH - bar_w) // 2
            draw.rounded_rectangle((bx0, mid_y - 3, bx0 + bar_w, mid_y + 3), radius=3, fill=(*muted_fill[:3], 95))
            fill_w = max(18, int(bar_w * (current_idx / total_slides)))
            draw.rounded_rectangle((bx0, mid_y - 3, bx0 + fill_w, mid_y + 3), radius=3, fill=(*accent, 255))
        else:
            dot_gap = 18
            total_w = (total_slides - 1) * dot_gap + 22
            cx = (CARD_WIDTH - total_w) // 2
            for idx in range(1, total_slides + 1):
                if idx == current_idx:
                    draw.rounded_rectangle((cx, mid_y - 4, cx + 22, mid_y + 4), radius=4, fill=(*accent, 255))
                    cx += 28
                else:
                    draw.ellipse((cx, mid_y - 4, cx + 8, mid_y + 4), fill=(*muted_fill[:3], 130))
                    cx += dot_gap

        badge_str = (
            f"{current_idx:02d} / {total_slides:02d}  ·  SWIPE →"
            if current_idx < total_slides
            else f"{current_idx:02d} / {total_slides:02d}"
        )
        canvas, _ = draw_pill(
            canvas,
            badge_str,
            CARD_WIDTH - margin_x,
            footer_y,
            bg_fill=badge_bg,
            text_fill=badge_text,
            outline_fill=badge_outline,
            align_right=True,
            font_size=14,
            pad_x=15,
            height=34,
        )
    return canvas


def draw_text_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    x: int,
    start_y: int,
    line_step: int,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
    centered: bool = False,
) -> int:
    y = start_y
    for line in lines:
        draw_x = (CARD_WIDTH - text_width(draw, line, font)) / 2 if centered else float(x)
        draw.text((draw_x, y), line, font=font, fill=fill)
        y += line_step
    return y


def fit_headline_lines(
    draw: ImageDraw.ImageDraw,
    headline: str,
    width: int,
    base_size: int,
    small_size: int,
    font_weight: str = "serif_bold",
    max_lines: int = 4,
) -> tuple[list[str], ImageFont.ImageFont]:
    font = load_font(font_weight, base_size)
    lines = wrap_text(draw, headline, font, width, max_lines=max_lines)
    if len(lines) >= max_lines:
        font = load_font(font_weight, small_size)
        lines = wrap_text(draw, headline, font, width, max_lines=max_lines)
    return lines, font


def build_abstract_plate(width: int, height: int, palette: dict, seed: int, dark: bool = True) -> Image.Image:
    accent, wash, deep, highlight = palette["accent"], palette["wash"], palette["deep"], palette["highlight"]
    rng = random.Random(seed)
    base_color = deep if dark else palette["buff_surface"]
    plate = Image.new("RGBA", (width, height), (*base_color, 255))
    art = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ad = ImageDraw.Draw(art)

    shift = rng.uniform(0.0, math.tau)
    wave_pts = [
        (
            x,
            int(
                height * 0.48
                + height * 0.14 * math.sin((x / max(1, width)) * math.pi * 1.5 + shift)
                + height * 0.06 * math.cos((x / max(1, width)) * math.pi * 2.8 - shift)
            ),
        )
        for x in range(0, width + 24, 24)
    ]
    ad.polygon(wave_pts + [(width, height), (0, height)], fill=(*wash, 215 if dark else 175))
    ad.ellipse((int(width * rng.uniform(0.15, 0.45)), int(height * 0.10), int(width * 1.05), int(height * 1.15)), fill=(*highlight, 150))
    ad.ellipse((-int(width * 0.15), -int(height * 0.15), int(width * 0.55), int(height * 0.65)), fill=(*accent, 130))
    plate = Image.alpha_composite(plate, art.filter(ImageFilter.GaussianBlur(radius=62)))

    ring_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring_layer)
    cx, cy = int(width * rng.uniform(0.58, 0.80)), int(height * rng.uniform(0.32, 0.60))
    stroke = (255, 255, 255, 38) if dark else (*deep, 38)
    for r in (100, 175, 250, 325):
        rd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=stroke, width=2)
    plate = Image.alpha_composite(plate, ring_layer)
    return apply_analog_grain(plate, strength=0.30)


def ideal_photo_box(
    margin_x: int,
    width: int,
    avail_top: int,
    avail_bottom: int,
    source_images: list[dict],
) -> tuple[int, int, int, int]:
    """Compute an aspect-aware photo frame inside [avail_top, avail_bottom] to avoid side-clipping."""
    avail_h = max(320, avail_bottom - avail_top)
    if source_images:
        aspect = analyze_image(source_images[0]["image"])["aspect"]
        ideal_h = int(width / max(1.20, min(1.85, aspect)))
        frame_h = max(350, min(avail_h, ideal_h))
        top = avail_top + max(0, (avail_h - frame_h) // 2)
        return (margin_x, top, margin_x + width, top + frame_h)
    return (margin_x, avail_top, margin_x + width, avail_bottom)
