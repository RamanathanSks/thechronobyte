"""Image helpers: perceptual duplicate detection and alpha flattening.
"""
from __future__ import annotations

from typing import Any

from PIL import Image


def visual_signature(img: Image.Image) -> dict[str, Any]:
    """Compute aspect-crop-invariant perceptual signature using the central square + BOX area averaging."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    side = max(8, int(min(w, h) * 0.80))
    cx0 = max(0, (w - side) // 2)
    cy0 = max(0, (h - side) // 2)
    center_sq = rgb.crop((cx0, cy0, min(w, cx0 + side), min(h, cy0 + side)))

    d_grid = center_sq.convert("L").resize((9, 8), Image.Resampling.BOX).tobytes()
    d_bits = 0
    for row in range(8):
        base = row * 9
        for col in range(8):
            d_bits = (d_bits << 1) | (1 if d_grid[base + col] > d_grid[base + col + 1] else 0)

    a_px = center_sq.convert("L").resize((8, 8), Image.Resampling.BOX).tobytes()
    a_avg = sum(a_px) / 64.0
    a_bits = 0
    for val in a_px:
        a_bits = (a_bits << 1) | (1 if val >= a_avg else 0)

    c_vec = list(center_sq.resize((4, 4), Image.Resampling.BOX).tobytes())
    return {"ahash": a_bits, "dhash": d_bits, "rgb_vec": c_vec}


def are_visuals_duplicate(sig_a: dict[str, Any], sig_b: dict[str, Any]) -> bool:
    """Detect exact duplicates, format re-encodes, and responsive aspect crops of the same photo."""
    rgb_diff = sum(abs(a - b) for a, b in zip(sig_a["rgb_vec"], sig_b["rgb_vec"], strict=True)) / max(
        1, len(sig_a["rgb_vec"])
    )
    ahash_dist = (sig_a["ahash"] ^ sig_b["ahash"]).bit_count()
    dhash_dist = (sig_a["dhash"] ^ sig_b["dhash"]).bit_count()
    if ahash_dist <= 4 and rgb_diff < 16.0:
        return True
    if dhash_dist <= 11 and rgb_diff < 22.0:
        return True
    return False


def flatten_to_rgb(img: Image.Image, bg_rgb: tuple[int, int, int]) -> Image.Image:
    if img.mode == "RGB":
        return img
    rgba = img.convert("RGBA")
    bg = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
    return Image.alpha_composite(bg, rgba).convert("RGB")
