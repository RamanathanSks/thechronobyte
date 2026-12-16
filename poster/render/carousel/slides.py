"""Pillow slide compositions: cover, fact grid, photo feature, pull quote and closing slides.
"""
from __future__ import annotations

import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from poster.render.carousel.constants import (
    CARD_HEIGHT,
    CARD_WIDTH,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    LIGHT_MUTED,
    LIGHT_PRIMARY,
    LIGHT_SECONDARY,
)
from poster.render.carousel.primitives import (
    apply_analog_grain,
    apply_linear_scrim,
    apply_motif,
    build_abstract_plate,
    composite_rounded_box,
    draw_kicker,
    draw_masthead,
    draw_pill,
    draw_progress_footer,
    draw_text_lines,
    fit_headline_lines,
    fit_photo_panel,
    ideal_photo_box,
    paste_photo_frame,
)
from poster.render.fonts import load_font, text_width, wrap_text
from poster.utils.imaging import flatten_to_rgb
from poster.utils.text import strip_invisible


def render_cover(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    source_images: list[dict],
    deck: str,
    total_slides: int,
) -> Image.Image:
    layout = spec["layout"]
    accent, wash, deep, highlight = palette["accent"], palette["wash"], palette["deep"], palette["highlight"]
    dark = spec["dark_mode"]
    bg_rgb = palette["dark_surface"] if dark else (palette["buff_surface"] if layout == "riso_zine" else palette["light_surface"])
    primary_fill = (*LIGHT_PRIMARY, 255) if dark else (*INK_PRIMARY, 255)
    secondary_fill = (*LIGHT_SECONDARY, 245) if dark else (*INK_SECONDARY, 245)
    muted_fill = (*LIGHT_MUTED, 235) if dark else (*INK_MUTED, 235)
    rule_fill = (255, 255, 255, 32) if dark else (20, 22, 24, 30)
    badge_bg = (24, 28, 36, 232) if dark else (*deep, 238)
    badge_outline = (*accent, 180) if dark else None
    is_rumor = bool(topic.get("is_rumor"))
    raw_tag = (strip_invisible(topic.get("topic_tag") or "") or "TECH BRIEF").upper()
    topic_tag = f"RUMOR  ·  {raw_tag}" if (is_rumor and "RUMOR" not in raw_tag) else raw_tag
    headline = strip_invisible(topic["text"])
    hero_img = source_images[0]["image"] if source_images else None

    if layout == "full_bleed_hero":
        if hero_img is not None:
            canvas = fit_photo_panel(hero_img, CARD_WIDTH, CARD_HEIGHT, matte_rgb=deep, crop_focus=(0.5, 0.35), allow_contain_for_wide=True)
        else:
            canvas = build_abstract_plate(CARD_WIDTH, CARD_HEIGHT, palette, seed, dark=True)
            canvas = apply_motif(canvas, "dot_grid", palette, True, seed)

        grad_top = Image.linear_gradient("L").resize((1, 180), Image.Resampling.BILINEAR).point(lambda p: int(185 * (1.0 - p / 255.0)))
        top_alpha = Image.new("L", canvas.size, 0)
        top_alpha.paste(grad_top.resize((CARD_WIDTH, 180), Image.Resampling.NEAREST), (0, 0))
        top_ov = Image.new("RGBA", canvas.size, (*palette["dark_surface"], 255))
        top_ov.putalpha(top_alpha)
        canvas = Image.alpha_composite(canvas, top_ov)
        canvas = apply_linear_scrim(canvas, 450, 1225, deep, start_alpha=0, end_alpha=244)
        canvas = draw_masthead(canvas, topic, handle, accent, (*LIGHT_PRIMARY, 250), (*LIGHT_MUTED, 235), frosted=True)

        margin_x = 68
        content_w = CARD_WIDTH - margin_x * 2
        draw = ImageDraw.Draw(canvas)
        h_lines, h_font = fit_headline_lines(draw, headline, content_w, 60, 50, font_weight=spec["headline_font"], max_lines=4)
        h_step = int(h_font.size * 1.13)
        deck_font = load_font("regular", 27)
        deck_lines = wrap_text(draw, deck, deck_font, content_w - 20, max_lines=2) if deck else []
        stack_h = 44 + len(h_lines) * h_step + 22 + (len(deck_lines) * 36 + 14 if deck_lines else 0)
        stack_top = max(510, 1188 - stack_h)

        canvas = draw_kicker(canvas, topic_tag, margin_x, stack_top, {**spec, "dark_mode": True}, palette)
        if is_rumor:
            canvas, _ = draw_pill(
                canvas, "UNCONFIRMED RUMOR", CARD_WIDTH - margin_x, stack_top,
                bg_fill=(232, 146, 28, 245), text_fill=(18, 14, 10, 255),
                align_right=True, font_size=13, pad_x=13, height=30,
            )
        draw = ImageDraw.Draw(canvas)
        h_end = draw_text_lines(draw, h_lines, margin_x, stack_top + 44, h_step, h_font, (*LIGHT_PRIMARY, 255))
        draw.rectangle((margin_x, h_end + 12, margin_x + 76, h_end + 16), fill=(*accent, 255))
        if deck_lines:
            draw_text_lines(draw, deck_lines, margin_x, h_end + 28, 36, deck_font, (*LIGHT_SECONDARY, 246))

        canvas = draw_progress_footer(
            canvas, 1, total_slides, handle, "RUMOR WATCH" if is_rumor else "VISUAL BRIEF", accent, (*LIGHT_MUTED, 235),
            (255, 255, 255, 42), (16, 20, 26, 226), (*LIGHT_PRIMARY, 252), (*accent, 190),
            progress_style=spec["progress_style"],
        )
        return apply_analog_grain(canvas, strength=0.14)

    # Non-bleed layouts start from custom hue-tinted surface + per-post motif.
    canvas = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (*bg_rgb, 255))
    if layout == "duotone_frame":
        glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((140, 110, 960, 740), fill=(*wash, 125))
        gd.ellipse((540, 720, 1220, 1460), fill=(*accent, 95))
        gd.ellipse((-180, 780, 480, 1420), fill=(*highlight, 80))
        canvas = Image.alpha_composite(canvas, glow.filter(ImageFilter.GaussianBlur(radius=130)))
    canvas = apply_motif(canvas, spec["motif"], palette, dark, seed, hero_photo=hero_img)

    if layout == "duotone_frame":
        ImageDraw.Draw(canvas).rounded_rectangle((30, 28, CARD_WIDTH - 30, CARD_HEIGHT - 28), radius=14, outline=(255, 255, 255, 28), width=2)

    if layout == "editorial_sidebar":
        # Bold Swiss vertical accent spine along the left edge.
        ImageDraw.Draw(canvas).rectangle((0, 0, 20, CARD_HEIGHT), fill=(*accent, 255))
        margin_x = 76
    else:
        margin_x = 72 if layout == "duotone_frame" else 68

    content_w = CARD_WIDTH - margin_x - 68
    canvas = draw_masthead(
        canvas, topic, handle, accent, primary_fill, muted_fill,
        rule_fill=None if layout == "riso_zine" else rule_fill,
        margin_x=margin_x,
    )
    if layout == "riso_zine":
        ImageDraw.Draw(canvas).line((margin_x, 102, CARD_WIDTH - 68, 102), fill=(*INK_PRIMARY, 215), width=4)

    if layout in {"split_top_photo", "duotone_frame"}:
        photo_box = (margin_x, 120, margin_x + content_w, 646)
        if hero_img is not None:
            photo_in = ImageEnhance.Contrast(flatten_to_rgb(hero_img, deep)).enhance(1.06) if layout == "duotone_frame" else hero_img
            canvas = paste_photo_frame(
                canvas, photo_in, photo_box, palette, frame_style=spec["frame_style"],
                dark_mode=dark, credit_text=source_images[0]["credit"],
            )
        else:
            plate = build_abstract_plate(content_w, photo_box[3] - photo_box[1], palette, seed, dark=dark)
            mask = Image.new("L", plate.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, *plate.size), radius=18, fill=255)
            canvas.paste(plate, (photo_box[0], photo_box[1]), mask)

        kicker_y = 632 if layout == "split_top_photo" else 666
        canvas = draw_kicker(canvas, topic_tag, margin_x + (18 if layout == "split_top_photo" else 0), kicker_y, spec, palette)
        if is_rumor:
            canvas, _ = draw_pill(
                canvas, "UNCONFIRMED RUMOR", CARD_WIDTH - 68, kicker_y,
                bg_fill=(232, 146, 28, 245), text_fill=(18, 14, 10, 255),
                align_right=True, font_size=13, pad_x=13, height=30,
            )
        draw = ImageDraw.Draw(canvas)
        h_lines, h_font = fit_headline_lines(draw, headline, content_w, 56, 48, font_weight=spec["headline_font"], max_lines=4)
        h_step = int(h_font.size * 1.14)
        h_end = draw_text_lines(draw, h_lines, margin_x, kicker_y + 46, h_step, h_font, primary_fill)
        draw.rectangle((margin_x, h_end + 15, margin_x + 82, h_end + 19), fill=(*accent, 255))
        if deck:
            deck_font = load_font("regular", 27)
            deck_lines = wrap_text(draw, deck, deck_font, content_w, max_lines=3)
            avail = max(1, (1195 - (h_end + 35)) // 37)
            draw_text_lines(draw, deck_lines[:avail], margin_x, h_end + 35, 37, deck_font, secondary_fill)
        footer_label = "RUMOR WATCH" if is_rumor else ("NOIR EDITION" if layout == "duotone_frame" else "DAILY BRIEF")
    else:
        # split_bottom_photo, editorial_sidebar, riso_zine -> headline-first above framed photo
        canvas = draw_kicker(canvas, topic_tag, margin_x, 122, spec, palette)
        if is_rumor:
            canvas, _ = draw_pill(
                canvas, "UNCONFIRMED RUMOR", CARD_WIDTH - 68, 122,
                bg_fill=(232, 146, 28, 245), text_fill=(18, 14, 10, 255),
                align_right=True, font_size=13, pad_x=13, height=30,
            )
        draw = ImageDraw.Draw(canvas)
        h_lines, h_font = fit_headline_lines(draw, headline, content_w, 56, 48, font_weight=spec["headline_font"], max_lines=4)
        h_step = int(h_font.size * 1.13)
        h_end = draw_text_lines(draw, h_lines, margin_x, 168, h_step, h_font, primary_fill)
        if layout != "riso_zine":
            draw.rectangle((margin_x, h_end + 14, margin_x + 76, h_end + 18), fill=(*accent, 255))
        y_cursor = h_end + (22 if layout == "riso_zine" else 32)
        if deck:
            deck_font = load_font("regular", 26)
            deck_lines = wrap_text(draw, deck, deck_font, content_w, max_lines=2)
            y_cursor = draw_text_lines(draw, deck_lines, margin_x, y_cursor, 35, deck_font, secondary_fill) + 12

        avail_top = max(445, min(675, y_cursor + 12))
        frame_w = content_w - (10 if spec["frame_style"] == "offset_block" else 0)
        photo_box = ideal_photo_box(margin_x, frame_w, avail_top, 1192, source_images)
        if hero_img is not None:
            canvas = paste_photo_frame(
                canvas, hero_img, photo_box, palette, frame_style=spec["frame_style"],
                dark_mode=dark, credit_text=source_images[0]["credit"],
            )
        else:
            plate = build_abstract_plate(photo_box[2] - photo_box[0], photo_box[3] - photo_box[1], palette, seed, dark=not (layout == "riso_zine"))
            if spec["frame_style"] == "offset_block":
                canvas = composite_rounded_box(
                    canvas, (photo_box[0] + 10, photo_box[1] + 10, photo_box[2] + 10, photo_box[3] + 10), 12, (*accent, 235)
                )
            mask = Image.new("L", plate.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, *plate.size), radius=16, fill=255)
            canvas.paste(plate, (photo_box[0], photo_box[1]), mask)
        footer_label = "RUMOR WATCH" if is_rumor else ("PRINT ZINE" if layout == "riso_zine" else ("EDITION" if layout == "editorial_sidebar" else "DISPATCH"))

    canvas = draw_progress_footer(
        canvas, 1, total_slides, handle, footer_label, accent, muted_fill,
        (*INK_PRIMARY, 55) if layout == "riso_zine" else rule_fill,
        (*INK_PRIMARY, 232) if layout == "riso_zine" else badge_bg,
        (*palette["buff_surface"], 255) if layout == "riso_zine" else (*LIGHT_PRIMARY, 252),
        None if layout == "riso_zine" else badge_outline,
        margin_x=margin_x,
        progress_style=spec["progress_style"],
    )
    return apply_analog_grain(canvas, strength=0.26 if layout == "riso_zine" else 0.16)


def _create_inner_surface(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    hero_photo: Image.Image | None = None,
) -> tuple[Image.Image, dict]:
    accent, wash, deep = palette["accent"], palette["wash"], palette["deep"]
    dark = spec["dark_mode"]
    layout = spec["layout"]
    bg_rgb = palette["dark_surface"] if dark else (palette["buff_surface"] if layout == "riso_zine" else palette["light_surface"])
    canvas = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (*bg_rgb, 255))

    if dark:
        if hero_photo is not None:
            ambient = ImageOps.fit(flatten_to_rgb(hero_photo, bg_rgb), canvas.size, method=Image.Resampling.BILINEAR)
            ambient = ImageEnhance.Brightness(ambient.filter(ImageFilter.GaussianBlur(radius=85))).enhance(0.22).convert("RGBA")
            canvas = Image.blend(canvas, ambient, alpha=0.62)
        glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((540, 820, 1280, 1520), fill=(*wash, 95))
        gd.ellipse((-220, 900, 440, 1460), fill=(*accent, 75))
        canvas = Image.alpha_composite(canvas, glow.filter(ImageFilter.GaussianBlur(radius=140)))
    elif hero_photo is not None and layout != "riso_zine":
        ambient = ImageOps.fit(flatten_to_rgb(hero_photo, bg_rgb), canvas.size, method=Image.Resampling.BILINEAR)
        ambient = ambient.filter(ImageFilter.GaussianBlur(radius=95))
        soft = Image.blend(ambient, Image.new("RGB", canvas.size, bg_rgb), alpha=0.87).convert("RGBA")
        canvas = Image.blend(canvas, soft, alpha=0.68)

    if spec["motif"] in {"dot_grid", "arch_lines"}:
        canvas = apply_motif(canvas, spec["motif"], palette, dark, seed)
    if layout == "duotone_frame":
        ImageDraw.Draw(canvas).rounded_rectangle((30, 28, CARD_WIDTH - 30, CARD_HEIGHT - 28), radius=14, outline=(255, 255, 255, 28), width=2)
    margin_x = 76 if layout == "editorial_sidebar" else (72 if layout == "duotone_frame" else 68)
    if layout == "editorial_sidebar":
        ImageDraw.Draw(canvas).rectangle((0, 0, 20, CARD_HEIGHT), fill=(*accent, 255))

    primary = (*LIGHT_PRIMARY, 255) if dark else (*INK_PRIMARY, 255)
    secondary = (*LIGHT_SECONDARY, 245) if dark else (*INK_SECONDARY, 245)
    muted = (*LIGHT_MUTED, 235) if dark else (*INK_MUTED, 235)
    divider = (255, 255, 255, 34) if dark else ((*INK_PRIMARY, 55) if layout == "riso_zine" else (20, 22, 24, 30))

    canvas = draw_masthead(
        canvas, topic, handle, accent, primary, muted,
        rule_fill=None if layout == "riso_zine" else divider,
        margin_x=margin_x,
    )
    if layout == "riso_zine":
        ImageDraw.Draw(canvas).line((margin_x, 102, CARD_WIDTH - 68, 102), fill=(*INK_PRIMARY, 215), width=4)

    return canvas, {
        "dark": dark,
        "margin_x": margin_x,
        "bg_rgb": bg_rgb,
        "primary": primary,
        "secondary": secondary,
        "muted": muted,
        "accent": (*accent, 255),
        "panel_bg": (28, 32, 42, 222) if dark else ((236, 230, 216, 236) if layout == "riso_zine" else (255, 255, 255, 218)),
        "panel_outline": (255, 255, 255, 34) if dark else ((*INK_PRIMARY, 185) if layout == "riso_zine" else (20, 22, 24, 28)),
        "panel_accent_outline": (*accent, 190),
        "badge_bg": (24, 28, 36, 232) if dark else ((*INK_PRIMARY, 232) if layout == "riso_zine" else (*deep, 238)),
        "badge_text": (*palette["buff_surface"], 255) if layout == "riso_zine" else (*LIGHT_PRIMARY, 252),
        "badge_outline": (*accent, 175) if dark else None,
        "divider": divider,
        "grain": 0.24 if layout == "riso_zine" else 0.16,
    }


def _draw_inner_header(canvas: Image.Image, topic: dict, section_title: str, style: dict, spec: dict) -> tuple[Image.Image, int]:
    margin_x = style["margin_x"]
    content_w = CARD_WIDTH - margin_x - 68
    draw = ImageDraw.Draw(canvas)
    kicker_font = load_font("regular", 17)
    kicker = wrap_text(
        draw, f"{strip_invisible(topic.get('source', 'NEWS')).upper()}  ·  {strip_invisible(topic['text'])}",
        kicker_font, content_w, max_lines=1,
    )
    if kicker:
        draw.text((margin_x, 118), kicker[0], font=kicker_font, fill=style["muted"])
    title_weight = "display" if spec["headline_font"] == "display" else "serif_bold"
    title_font = load_font(title_weight, 38)
    draw.text((margin_x, 148), section_title, font=title_font, fill=style["primary"])
    draw.rectangle((margin_x, 200, margin_x + 76, 204), fill=style["accent"])
    return canvas, 226


_METRIC_PATTERN = re.compile(
    r"(?:US\$|AU\$|CA\$|USD|INR|EUR|GBP|[₹$€£])\s*\d[\d,.]*(?:\s*(?:million|billion|M|B|K))?\b"
    r"|\b\d+(?:\.\d+)?x\b"
    r"|\b\d+(?:\.\d+)?%"
    r"|\b\d{1,3}(?:,\d{3})+\+?",
    re.I,
)


def _extract_stat_token(blocks: list[str]) -> str | None:
    for block in blocks:
        match = _METRIC_PATTERN.search(block)
        if match:
            token = " ".join(match.group(0).split())
            if len(token) <= 18:
                return token
    return None


def render_fact_grid_slide(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    section_title: str,
    blocks: list[str],
    slide_idx: int,
    total_slides: int,
    hero_photo: Image.Image | None,
) -> Image.Image:
    accent = palette["accent"]
    canvas, style = _create_inner_surface(topic, palette, spec, seed, handle, hero_photo=hero_photo)
    margin_x = style["margin_x"]
    content_w = CARD_WIDTH - margin_x - 68
    canvas, cursor_y = _draw_inner_header(canvas, topic, section_title, style, spec)

    stat_token = _extract_stat_token(blocks)
    if stat_token:
        canvas, _ = draw_pill(
            canvas, f"KEY FIGURE  ·  {stat_token.upper()}", CARD_WIDTH - 68, 152,
            bg_fill=(*accent, 34), text_fill=style["accent"], outline_fill=style["accent"],
            align_right=True, font_size=14, pad_x=14, height=30,
        )

    probe = ImageDraw.Draw(canvas)
    body_font = load_font("regular", 28)
    line_step = 40
    num_font = load_font("mono", 18)
    max_y = 1185
    badge_style = spec["card_badge_style"]

    measured: list[tuple[list[str], int]] = []
    temp_y = cursor_y
    text_offset = 44 if badge_style == "accent_rail" else 118
    text_w = content_w - text_offset
    for item_idx, block in enumerate(blocks[:3], start=1):
        lines = wrap_text(probe, block, body_font, text_w, max_lines=6)
        box_h = max(136, len(lines) * line_step + 58)
        if temp_y + box_h > max_y:
            if item_idx == 1:
                avail_lines = max(2, (max_y - temp_y - 58) // line_step)
                lines = wrap_text(probe, block, body_font, text_w, max_lines=avail_lines)
                box_h = len(lines) * line_step + 58
            else:
                break
        measured.append((lines, box_h))
        temp_y += box_h + 22

    total_h = sum(bh for _, bh in measured)
    slack = max(0, max_y - cursor_y - total_h)
    gap = min(44, max(22, slack // max(1, len(measured) + 1))) if len(measured) > 1 else 22
    if measured:
        used = total_h + gap * (len(measured) - 1)
        cursor_y += min(95, max(0, (max_y - cursor_y - used) // 3))

    for item_idx, (lines, box_h) in enumerate(measured, start=1):
        canvas = composite_rounded_box(
            canvas, (margin_x, cursor_y, CARD_WIDTH - 68, cursor_y + box_h),
            radius=18, fill=style["panel_bg"], outline=style["panel_outline"],
            width=2 if spec["layout"] == "riso_zine" else 1,
        )
        num_str = f"{item_idx:02d}"
        if badge_style == "accent_rail":
            draw = ImageDraw.Draw(canvas)
            draw.rectangle((margin_x + 2, cursor_y + 18, margin_x + 8, cursor_y + box_h - 18), fill=style["accent"])
            draw_text_lines(draw, lines, margin_x + 28, cursor_y + 28, line_step, body_font, style["primary"])
        else:
            bx, by = margin_x + 24, cursor_y + 28
            if badge_style == "outline_ring":
                canvas = composite_rounded_box(
                    canvas, (bx, by, bx + 48, by + 42), radius=21, fill=(*accent, 28), outline=style["accent"], width=2
                )
                num_fill = style["accent"]
            else:
                canvas = composite_rounded_box(canvas, (bx, by, bx + 48, by + 42), radius=11, fill=(*accent, 240))
                num_fill = (255, 255, 255, 255)
            draw = ImageDraw.Draw(canvas)
            nw = text_width(draw, num_str, num_font)
            draw.text((bx + (48 - nw) / 2, by + 10), num_str, font=num_font, fill=num_fill)
            draw_text_lines(draw, lines, bx + 68, cursor_y + 28, line_step, body_font, style["primary"])
        cursor_y += box_h + gap

    canvas = draw_progress_footer(
        canvas, slide_idx, total_slides, handle, "KEY FACTS", accent, style["muted"], style["divider"],
        style["badge_bg"], style["badge_text"], style["badge_outline"], margin_x=margin_x,
        progress_style=spec["progress_style"],
    )
    return apply_analog_grain(canvas, strength=style["grain"])


def render_photo_feature_slide(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    section_title: str,
    blocks: list[str],
    slide_idx: int,
    total_slides: int,
    feature_photo: dict,
    hero_photo: Image.Image | None,
    photo_on_bottom: bool = False,
) -> Image.Image:
    accent = palette["accent"]
    canvas, style = _create_inner_surface(topic, palette, spec, seed, handle, hero_photo=hero_photo)
    margin_x = style["margin_x"]
    content_w = CARD_WIDTH - margin_x - 68
    canvas, cursor_y = _draw_inner_header(canvas, topic, section_title, style, spec)

    body_font = load_font("regular", 27)
    line_step = 37
    photo_h = 435

    def draw_cards(start_y: int, limit_y: int) -> tuple[Image.Image, int]:
        nonlocal canvas
        y = start_y
        probe = ImageDraw.Draw(canvas)
        for item_idx, block in enumerate(blocks[:2], start=1):
            lines = wrap_text(probe, block, body_font, content_w - 56, max_lines=4)
            box_h = len(lines) * line_step + 44
            if y + box_h > limit_y:
                if item_idx == 1:
                    avail = max(2, (limit_y - y - 44) // line_step)
                    lines = wrap_text(probe, block, body_font, content_w - 56, max_lines=avail)
                    box_h = len(lines) * line_step + 44
                else:
                    break
            canvas = composite_rounded_box(
                canvas, (margin_x, y, CARD_WIDTH - 68, y + box_h),
                radius=16, fill=style["panel_bg"], outline=style["panel_outline"], width=1,
            )
            draw = ImageDraw.Draw(canvas)
            draw.rectangle((margin_x + 2, y + 18, margin_x + 6, y + box_h - 18), fill=style["accent"])
            draw_text_lines(draw, lines, margin_x + 28, y + 22, line_step, body_font, style["primary"])
            probe = draw
            y += box_h + 16
        return canvas, y

    if photo_on_bottom:
        canvas, cards_end = draw_cards(cursor_y, 725)
        p_top = max(cards_end + 10, 1188 - photo_h)
        photo_box = (margin_x, p_top, CARD_WIDTH - 68, min(1192, p_top + photo_h))
        canvas = paste_photo_frame(
            canvas, feature_photo["image"], photo_box, palette, frame_style=spec["frame_style"],
            dark_mode=style["dark"], credit_text=feature_photo["credit"],
        )
    else:
        photo_box = (margin_x, cursor_y, CARD_WIDTH - 68, cursor_y + photo_h)
        canvas = paste_photo_frame(
            canvas, feature_photo["image"], photo_box, palette, frame_style=spec["frame_style"],
            dark_mode=style["dark"], credit_text=feature_photo["credit"],
        )
        canvas, _ = draw_cards(photo_box[3] + 24, 1190)

    canvas = draw_progress_footer(
        canvas, slide_idx, total_slides, handle, "VISUAL CONTEXT", accent, style["muted"], style["divider"],
        style["badge_bg"], style["badge_text"], style["badge_outline"], margin_x=margin_x,
        progress_style=spec["progress_style"],
    )
    return apply_analog_grain(canvas, strength=style["grain"])


def render_pull_quote_slide(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    section_title: str,
    blocks: list[str],
    slide_idx: int,
    total_slides: int,
    hero_photo: Image.Image | None,
) -> Image.Image:
    accent = palette["accent"]
    canvas, style = _create_inner_surface(topic, palette, spec, seed, handle, hero_photo=hero_photo)
    margin_x = style["margin_x"]
    content_w = CARD_WIDTH - margin_x - 68
    canvas, cursor_y = _draw_inner_header(canvas, topic, section_title, style, spec)

    quote_text = blocks[0] if blocks else strip_invisible(topic["text"])
    extra_text = blocks[1] if len(blocks) > 1 else ""

    draw = ImageDraw.Draw(canvas)
    draw.text((margin_x - 6, cursor_y - 12), "“", font=load_font("serif_bold", 120), fill=style["accent"])
    q_font = load_font("serif", 38)
    q_lines = wrap_text(draw, quote_text, q_font, content_w - 20, max_lines=7)
    if len(q_lines) >= 7:
        q_font = load_font("serif", 33)
        q_lines = wrap_text(draw, quote_text, q_font, content_w - 20, max_lines=7)
    q_end = draw_text_lines(draw, q_lines, margin_x + 12, cursor_y + 78, int(q_font.size * 1.28), q_font, style["primary"])

    if extra_text and q_end + 145 < 1185:
        box_top = q_end + 34
        sub_font = load_font("regular", 27)
        sub_lines = wrap_text(draw, extra_text, sub_font, content_w - 60, max_lines=5)
        box_h = len(sub_lines) * 37 + 44
        if box_top + box_h <= 1190:
            canvas = composite_rounded_box(
                canvas, (margin_x, box_top, CARD_WIDTH - 68, box_top + box_h),
                radius=16, fill=style["panel_bg"], outline=style["panel_outline"], width=1,
            )
            draw = ImageDraw.Draw(canvas)
            draw_text_lines(draw, sub_lines, margin_x + 28, box_top + 22, 37, sub_font, style["secondary"])

    canvas = draw_progress_footer(
        canvas, slide_idx, total_slides, handle, "IN DEPTH", accent, style["muted"], style["divider"],
        style["badge_bg"], style["badge_text"], style["badge_outline"], margin_x=margin_x,
        progress_style=spec["progress_style"],
    )
    return apply_analog_grain(canvas, strength=style["grain"])


def render_closing_slide(
    topic: dict,
    palette: dict,
    spec: dict,
    seed: int,
    handle: str,
    trailing_blocks: list[str],
    discussion_prompt: str,
    total_slides: int,
    hero_photo: Image.Image | None,
) -> Image.Image:
    accent = palette["accent"]
    canvas, style = _create_inner_surface(topic, palette, spec, seed + 1, handle, hero_photo=hero_photo)
    margin_x = style["margin_x"]
    content_w = CARD_WIDTH - margin_x - 68
    section_title = "KEY TAKEAWAY" if trailing_blocks else "JOIN THE CONVERSATION"
    canvas, cursor_y = _draw_inner_header(canvas, topic, section_title, style, spec)

    draw = ImageDraw.Draw(canvas)
    body_end = cursor_y + 10
    if trailing_blocks:
        takeaway_font = load_font("regular", 28)
        t_lines = wrap_text(draw, trailing_blocks[0], takeaway_font, content_w - 56, max_lines=6)
        box_h = len(t_lines) * 39 + 48
        canvas = composite_rounded_box(
            canvas, (margin_x, cursor_y, CARD_WIDTH - 68, cursor_y + box_h),
            radius=16, fill=style["panel_bg"], outline=style["panel_outline"], width=1,
        )
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((margin_x + 2, cursor_y + 18, margin_x + 6, cursor_y + box_h - 18), fill=style["accent"])
        draw_text_lines(draw, t_lines, margin_x + 28, cursor_y + 24, 39, takeaway_font, style["primary"])
        body_end = cursor_y + box_h + 26

    inner_x = margin_x + 36
    inner_w = content_w - 72
    q_font = load_font("display" if spec["headline_font"] == "display" else "serif_bold", 34)
    prompt_text = discussion_prompt.strip() or "What is your take on this development?"
    q_lines = wrap_text(draw, prompt_text, q_font, inner_w, max_lines=4)
    panel_top = max(380 if not trailing_blocks else 560, min(800, body_end + 18))
    q_end = panel_top + 74 + len(q_lines) * 44
    divider_y = q_end + 28
    panel_bottom = min(1185, divider_y + 124)

    canvas = composite_rounded_box(
        canvas, (margin_x, panel_top, CARD_WIDTH - 68, panel_bottom),
        radius=20, fill=style["panel_bg"], outline=style["panel_accent_outline"], width=2,
    )
    draw = ImageDraw.Draw(canvas)
    draw.text((inner_x, panel_top + 30), "YOUR TAKE?", font=load_font("mono", 16), fill=style["accent"])
    draw_text_lines(draw, q_lines, inner_x, panel_top + 74, 44, q_font, style["primary"])
    draw.line((inner_x, divider_y, CARD_WIDTH - 68 - 36, divider_y), fill=style["divider"], width=1)

    domain = strip_invisible(topic.get("allowed_host") or "official release").lower()
    is_rumor = bool(topic.get("is_rumor"))
    draw.text((inner_x, divider_y + 22), f"FULL ARTICLE & DISCUSSION ON THREADS  ·  {handle.upper()}", font=load_font("semibold", 20), fill=style["primary"])
    sub_cta = (
        f"Unconfirmed rumor via {domain} — wait for official confirmation."
        if is_rumor
        else f"Tap link in bio for the verified {domain} release."
    )
    draw.text((inner_x, divider_y + 56), sub_cta, font=load_font("regular", 19), fill=style["muted"])

    canvas = draw_progress_footer(
        canvas, total_slides, total_slides, handle, "RUMOR WATCH" if is_rumor else "END OF BRIEF", accent, style["muted"], style["divider"],
        style["badge_bg"], style["badge_text"], style["badge_outline"], margin_x=margin_x,
        progress_style=spec["progress_style"],
    )
    return apply_analog_grain(canvas, strength=style["grain"])
