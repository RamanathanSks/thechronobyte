"""Hardened HTTPS fetching restricted to approved publisher hosts.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urljoin, urlsplit

import requests

from poster.news.catalog import PUBLISHER_HOSTS

MAX_BYTES = 4_000_000
MAX_IMAGE_BYTES = 8_000_000


NON_PHOTO_IMAGE = re.compile(
    r"(?:favicon|apple-touch-icon|/(?:icons?|avatars?|logos?|badges?|sprites?)/|"
    r"(?:^|[/_-])(?:logo|avatar|icon|badge|sprite|pixel|spacer|placeholder)[._-]|"
    r"/_next/image|\.(?:svg|ico|gif)(?:$|[?#]))",
    re.I,
)


def approved_url(url: str, host: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https" and parsed.hostname in PUBLISHER_HOSTS.get(host, (host,))
            and parsed.username is None and parsed.password is None
            and parsed.port in (None, 443)
            and not any(ord(c) < 33 or c == "\\" for c in url)
        )
    except ValueError:
        return False


def approved_image_url(url: str) -> bool:
    """Validate that an image URL is a clean public HTTPS asset (never private/local)."""
    if not url or any(ord(c) < 33 or c == "\\" for c in url):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or not host
        or "." not in host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or host in {"localhost", "localhost.localdomain"}
        or host.endswith((".local", ".internal", ".localhost", ".localdomain", ".arpa"))
    ):
        return False
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        if not ip.is_global:
            return False
    except ValueError:
        pass
    return not NON_PHOTO_IMAGE.search(url)


def fetch_image_bytes(url: str, contact: str) -> tuple[bytes, str, str]:
    """Download an official source image cleanly with public-HTTPS redirect and size caps."""
    for _ in range(4):
        if not approved_image_url(url):
            raise ValueError("Source image URL is not an approved public HTTPS asset.")
        with requests.get(
            url,
            headers={
                "User-Agent": f"DailyTechNewsBot/1.0 ({contact})",
                "Accept": "image/webp,image/png,image/jpeg,image/*;q=0.8",
            },
            timeout=(4, 10),
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise ValueError("Missing image redirect target.")
                url = urljoin(url, location)
                continue
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Expected a complete image response.")
            content_type = response.headers.get("Content-Type", "").lower()
            if content_type and (not content_type.startswith("image/") or "svg" in content_type):
                raise ValueError("Source asset is not a raster image.")
            chunks, size = [], 0
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > MAX_IMAGE_BYTES:
                    raise ValueError("Source image exceeds the download limit.")
                chunks.append(chunk)
            return b"".join(chunks), url, content_type
    raise ValueError("Too many image redirects.")


def fetch_source(url: str, host: str, contact: str) -> tuple[bytes, str, str]:
    """Check every redirect before requesting it; cap downloaded bytes."""
    for _ in range(4):
        if not approved_url(url, host):
            raise ValueError("Source URL left the approved HTTPS domain.")
        with requests.get(
            url, headers={"User-Agent": f"DailyTechNewsBot/1.0 ({contact})"},
            timeout=(3, 8), allow_redirects=False, stream=True,
        ) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise ValueError("Missing redirect target.")
                url = urljoin(url, location)
                continue
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Expected a complete source document.")
            chunks, size = [], 0
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("Source document exceeds the download limit.")
                chunks.append(chunk)
            return b"".join(chunks), url, response.headers.get("Content-Type", "").lower()
    raise ValueError("Too many source redirects.")
