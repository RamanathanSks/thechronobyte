"""Public HTTPS hosting for rendered media (GitHub ig-media branch or ImgBB) + retention pruning.
"""
from __future__ import annotations

import base64
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from poster.config import HTTP_TIMEOUT, PUBLISH_HTTP_TIMEOUT

LOGGER = logging.getLogger(__name__)

IMGBB_UPLOAD_URL = "https://api.imgbb.com/1/upload"
GITHUB_API_BASE = "https://api.github.com"
IG_MEDIA_BRANCH = "ig-media"
MAX_GITHUB_MEDIA_PRUNE_PER_RUN = 15  # Cap deletes per run so cleanup stays fast & API-friendly.
_RETRYABLE_HOST_STATUSES = frozenset({408, 409, 429, 500, 502, 503, 504})


def _is_retryable_host_error(error: requests.RequestException) -> bool:
    if isinstance(error, (requests.Timeout, requests.ConnectionError)):
        return True
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return error.response.status_code in _RETRYABLE_HOST_STATUSES
    return False


def _upload_to_imgbb(card_path: Path, api_key: str) -> str:
    """Upload rendered card JPEG to ImgBB (24h TTL) and return its direct HTTPS URL."""
    started = time.monotonic()
    raw_bytes = card_path.read_bytes()
    LOGGER.info("[5/6 Host] Uploading %s (%.1f KB) to ImgBB (expiration=86400s)...", card_path.name, len(raw_bytes) / 1024.0)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    resp: requests.Response | None = None
    for attempt in range(3):
        try:
            resp = requests.post(
                IMGBB_UPLOAD_URL,
                data={"key": api_key, "image": encoded, "name": card_path.stem, "expiration": "86400"},
                timeout=HTTP_TIMEOUT,
            )
            resp.raise_for_status()
            break
        except requests.RequestException as error:
            if attempt < 2 and _is_retryable_host_error(error):
                wait_s = 2.0 * (2 ** attempt)
                LOGGER.warning(
                    "[5/6 Host] ImgBB upload attempt %d/3 failed (%s); retrying in %.1fs...",
                    attempt + 1,
                    type(error).__name__,
                    wait_s,
                )
                time.sleep(wait_s)
                continue
            raise
    assert resp is not None
    data = resp.json().get("data") or {}
    image_url = str(data.get("url") or "").strip()
    if not image_url.startswith("https://"):
        raise ValueError("ImgBB upload did not return an HTTPS image URL.")
    LOGGER.info("[5/6 Host] ImgBB upload OK (HTTP %s, %.2fs) -> %s", resp.status_code, time.monotonic() - started, image_url)
    return image_url


def _ensure_github_media_branch(repo: str, headers: dict[str, str]) -> None:
    """Ensure an orphan media branch exists in the public repo for transient card JPEGs."""
    ref_url = f"{GITHUB_API_BASE}/repos/{repo}/git/ref/heads/{IG_MEDIA_BRANCH}"
    ref_resp: requests.Response | None = None
    for attempt in range(3):
        try:
            ref_resp = requests.get(ref_url, headers=headers, timeout=HTTP_TIMEOUT)
            if ref_resp.status_code in {200, 404}:
                break
            ref_resp.raise_for_status()
            break
        except requests.RequestException as error:
            if attempt < 2 and _is_retryable_host_error(error):
                wait_s = 2.0 * (2 ** attempt)
                LOGGER.warning(
                    "[5/6 Host] GitHub ref check attempt %d/3 failed (%s); retrying in %.1fs...",
                    attempt + 1,
                    type(error).__name__,
                    wait_s,
                )
                time.sleep(wait_s)
                continue
            raise
    assert ref_resp is not None
    if ref_resp.status_code == 200:
        LOGGER.info("[5/6 Host] GitHub media branch '%s' exists in %s.", IG_MEDIA_BRANCH, repo)
        return

    LOGGER.info("[5/6 Host] Initializing orphan branch '%s' in %s...", IG_MEDIA_BRANCH, repo)
    blob_resp = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo}/git/blobs",
        headers=headers,
        json={"content": "", "encoding": "utf-8"},
        timeout=HTTP_TIMEOUT,
    )
    blob_resp.raise_for_status()
    tree_resp = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo}/git/trees",
        headers=headers,
        json={"tree": [{"path": ".keep", "mode": "100644", "type": "blob", "sha": blob_resp.json()["sha"]}]},
        timeout=HTTP_TIMEOUT,
    )
    tree_resp.raise_for_status()
    commit_resp = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo}/git/commits",
        headers=headers,
        json={"message": f"Initialize {IG_MEDIA_BRANCH} branch", "tree": tree_resp.json()["sha"], "parents": []},
        timeout=HTTP_TIMEOUT,
    )
    commit_resp.raise_for_status()
    create_ref = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo}/git/refs",
        headers=headers,
        json={"ref": f"refs/heads/{IG_MEDIA_BRANCH}", "sha": commit_resp.json()["sha"]},
        timeout=HTTP_TIMEOUT,
    )
    if create_ref.status_code not in {200, 201, 422}:
        create_ref.raise_for_status()
    LOGGER.info("[5/6 Host] Orphan branch '%s' ready (HTTP %s).", IG_MEDIA_BRANCH, create_ref.status_code)


def _upload_to_github_media(card_path: Path, repo: str, token: str) -> str:
    """Push a unique card JPEG or Reel MP4 to the orphan ig-media branch and return raw HTTPS URL."""
    started = time.monotonic()
    if not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo):
        raise ValueError("GITHUB_REPOSITORY must be in 'owner/repo' format.")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    _ensure_github_media_branch(repo, headers)
    rel_path = f"cards/{card_path.name}"
    contents_url = f"{GITHUB_API_BASE}/repos/{repo}/contents/{rel_path}"
    raw_bytes = card_path.read_bytes()
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    is_video = card_path.suffix.lower() == ".mp4"
    put_timeout = PUBLISH_HTTP_TIMEOUT if is_video else HTTP_TIMEOUT
    put_resp: requests.Response | None = None
    for attempt in range(3):
        payload: dict[str, str] = {
            "message": f"Add Instagram {'reel' if is_video else 'card'} {card_path.name}",
            "content": encoded,
            "branch": IG_MEDIA_BRANCH,
        }
        action = "create"
        try:
            existing = requests.get(contents_url, params={"ref": IG_MEDIA_BRANCH}, headers=headers, timeout=HTTP_TIMEOUT)
            if existing.status_code == 200 and existing.json().get("sha"):
                payload["sha"] = str(existing.json()["sha"])
                action = "update"
        except (requests.RequestException, ValueError):
            pass
        LOGGER.info(
            "[5/6 Host] Pushing %s (%.1f KB, action=%s, attempt=%d/3) to %s@%s...",
            rel_path,
            len(raw_bytes) / 1024.0,
            action,
            attempt + 1,
            repo,
            IG_MEDIA_BRANCH,
        )
        try:
            put_resp = requests.put(contents_url, headers=headers, json=payload, timeout=put_timeout)
            put_resp.raise_for_status()
            break
        except requests.RequestException as error:
            if attempt < 2 and _is_retryable_host_error(error):
                wait_s = 2.0 * (2 ** attempt)
                LOGGER.warning(
                    "[5/6 Host] GitHub upload %s attempt %d/3 failed (%s); retrying in %.1fs...",
                    rel_path,
                    attempt + 1,
                    type(error).__name__,
                    wait_s,
                )
                time.sleep(wait_s)
                continue
            raise
    assert put_resp is not None
    raw_url = f"https://raw.githubusercontent.com/{repo}/{IG_MEDIA_BRANCH}/{rel_path}"
    settle_s = 3.0 if is_video else 2.0
    LOGGER.info(
        "[5/6 Host] Uploaded to GitHub (HTTP %s, %.2fs); waiting %.1fs for CDN propagation -> %s",
        put_resp.status_code,
        time.monotonic() - started,
        settle_s,
        raw_url,
    )
    time.sleep(settle_s)
    return raw_url


def prune_old_github_media(
    repo: str,
    token: str,
    *,
    keep_days: int = 14,
    now: datetime | None = None,
    max_deletes: int = MAX_GITHUB_MEDIA_PRUNE_PER_RUN,
) -> int:
    """Best-effort cleanup of transient ig-media cards older than keep_days to keep the repo lean."""
    if keep_days <= 0 or not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo):
        return 0
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    resp = requests.get(
        f"{GITHUB_API_BASE}/repos/{repo}/contents/cards",
        params={"ref": IG_MEDIA_BRANCH},
        headers=headers,
        timeout=HTTP_TIMEOUT,
    )
    if resp.status_code == 404:
        return 0
    resp.raise_for_status()
    entries = resp.json()
    if not isinstance(entries, list):
        return 0

    cutoff_date = (now or datetime.now(timezone.utc)).date() - timedelta(days=keep_days)
    deleted = 0
    for item in entries:
        if deleted >= max_deletes:
            break
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        match = re.match(r"^(\d{8})-[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|mp4)$", name, re.I)
        if not match:
            continue
        try:
            file_date = datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            continue
        if file_date >= cutoff_date:
            continue
        path = str(item.get("path") or "").strip()
        sha = str(item.get("sha") or "").strip()
        if not path or not sha:
            continue
        del_resp = requests.delete(
            f"{GITHUB_API_BASE}/repos/{repo}/contents/{path}",
            headers=headers,
            json={
                "message": f"Prune expired Instagram card {name}",
                "sha": sha,
                "branch": IG_MEDIA_BRANCH,
            },
            timeout=HTTP_TIMEOUT,
        )
        if del_resp.status_code in {200, 204, 404}:
            deleted += 1
    if deleted:
        LOGGER.info(
            "[5/6 Host] Pruned %d expired card(s) older than %d day(s) from %s@%s.",
            deleted,
            keep_days,
            repo,
            IG_MEDIA_BRANCH,
        )
    return deleted


def resolve_card_image_url(card_path: Path) -> str:
    """Provide a public HTTPS URL for a rendered card via IG_IMAGE_URL, ImgBB, or GitHub."""
    explicit_url = os.getenv("IG_IMAGE_URL", "").strip()
    if explicit_url:
        if not explicit_url.startswith("https://"):
            raise ValueError("IG_IMAGE_URL must start with https://.")
        LOGGER.info("[5/6 Host] Using explicit IG_IMAGE_URL -> %s", explicit_url)
        return explicit_url
    imgbb_key = os.getenv("IMGBB_API_KEY", "").strip()
    if imgbb_key:
        return _upload_to_imgbb(card_path, imgbb_key)
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if gh_token and repo:
        return _upload_to_github_media(card_path, repo, gh_token)
    raise ValueError(
        "Instagram posting requires a public HTTPS image host: set IMGBB_API_KEY, "
        "IG_IMAGE_URL, or run in GitHub Actions with GITHUB_TOKEN."
    )


def resolve_reel_media_urls(video_path: Path, cover_path: Path | None = None) -> tuple[str, str | None]:
    """Provide public HTTPS URLs for a rendered Reel MP4 and optional cover JPEG."""
    explicit_video_url = os.getenv("IG_VIDEO_URL", "").strip()
    if explicit_video_url:
        if not explicit_video_url.startswith("https://"):
            raise ValueError("IG_VIDEO_URL must start with https://.")
        explicit_cover = os.getenv("IG_COVER_URL", "").strip() or None
        if explicit_cover and not explicit_cover.startswith("https://"):
            raise ValueError("IG_COVER_URL must start with https://.")
        LOGGER.info("[5/6 Host] Using explicit IG_VIDEO_URL -> %s", explicit_video_url)
        return explicit_video_url, explicit_cover
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if gh_token and repo:
        video_url = _upload_to_github_media(video_path, repo, gh_token)
        cover_url = _upload_to_github_media(cover_path, repo, gh_token) if (cover_path and cover_path.is_file()) else None
        return video_url, cover_url
    raise ValueError(
        "Instagram Reels posting requires a public HTTPS video host: set IG_VIDEO_URL "
        "or run in GitHub Actions with GITHUB_TOKEN and GITHUB_REPOSITORY."
    )


def describe_image_host() -> str:
    """Describe which public HTTPS image host will be used without revealing any keys."""
    if os.getenv("IG_IMAGE_URL", "").strip():
        return "explicit IG_IMAGE_URL"
    if os.getenv("IMGBB_API_KEY", "").strip():
        return "ImgBB (24h TTL)"
    if os.getenv("GITHUB_TOKEN", "").strip() and os.getenv("GITHUB_REPOSITORY", "").strip():
        return f"GitHub branch '{IG_MEDIA_BRANCH}' ({os.getenv('GITHUB_REPOSITORY', '').strip()})"
    return "NONE (set GITHUB_TOKEN+GITHUB_REPOSITORY, IMGBB_API_KEY, or IG_IMAGE_URL)"
