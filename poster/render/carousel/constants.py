"""Carousel canvas size, ink colors and Pillow template themes.
"""
from __future__ import annotations

CARD_WIDTH = 1080
CARD_HEIGHT = 1350
INK_PRIMARY = (18, 20, 24)
INK_SECONDARY = (48, 52, 58)
INK_MUTED = (108, 108, 104)
LIGHT_PRIMARY = (246, 245, 240)
LIGHT_SECONDARY = (212, 212, 206)
LIGHT_MUTED = (154, 156, 152)


CARD_THEMES = (
    "full_bleed_hero",
    "split_top_photo",
    "split_bottom_photo",
    "editorial_sidebar",
    "duotone_frame",
    "riso_zine",
)


THEME_ALIASES = {
    "framed_gallery": "split_bottom_photo",
    "framed_dispatch": "split_bottom_photo",
    "dark_duotone": "duotone_frame",
    "duotone_cinema": "duotone_frame",
    "riso_poster": "riso_zine",
    "riso_kinetic": "riso_zine",
    "editorial_horizon": "split_top_photo",
    "split_editorial": "split_top_photo",
}
