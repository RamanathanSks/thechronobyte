"""Headless Chrome discovery and shared HTML helpers for the HTML/CSS renderers.
"""
from __future__ import annotations

import base64
import html
import io
import os
import re
import shutil
from pathlib import Path

from PIL import Image

GOOGLE_FONTS_LINK = (
    "https://fonts.googleapis.com/css2?"
    "family=Anton&"
    "family=Instrument+Serif:ital@0;1&"
    "family=JetBrains+Mono:wght@500;700&"
    "family=Playfair+Display:wght@700;800;900&"
    "family=Plus+Jakarta+Sans:wght@400;500;600;700;800&"
    "family=Space+Grotesk:wght@500;600;700&"
    "family=Syne:wght@700;800&display=swap"
)


_HIGHLIGHT_TOKEN_RE = re.compile(r"==([^=]+)==")


def find_chromium_binary() -> str | None:
    """Locate an installed Chrome / Chromium / Edge binary on Linux, macOS, or Windows."""
    override = os.getenv("CHROME_BIN", "").strip()
    if override and Path(override).is_file():
        return override

    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(name)
        if found:
            return found

    candidates = (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    )
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def image_to_data_uri(img: Image.Image, max_dim: int = 1600) -> tuple[str, float]:
    """Encode a PIL Image into a self-contained JPEG data URI and return (uri, aspect_ratio)."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    aspect = w / max(1, h)
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=90, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}", aspect


def format_highlighted_text(text: str, highlight_class: str = "hl") -> str:
    """Escape HTML safely while converting ==accent words== into styled spans."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    parts: list[str] = []
    pos = 0
    for match in _HIGHLIGHT_TOKEN_RE.finditer(raw):
        if match.start() > pos:
            parts.append(html.escape(raw[pos : match.start()]))
        inner = html.escape(match.group(1).strip())
        if inner:
            parts.append(f'<span class="{highlight_class}">{inner}</span>')
        pos = match.end()
    if pos < len(raw):
        parts.append(html.escape(raw[pos:]))
    return "".join(parts)
