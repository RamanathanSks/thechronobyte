"""Instagram Graph API: single image, carousel and Reel publishing with ghost-publish recovery.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone

import requests

from poster.config import HTTP_TIMEOUT, MAX_IG_CAPTION_LENGTH, PUBLISH_HTTP_TIMEOUT
from poster.news.parsing import parse_date
from poster.publish.meta import (
    INSTAGRAM_API_BASE,
    INSTAGRAM_REFRESH_URL,
    is_transient_publish_http_error,
    post_container_with_retry,
    refresh_meta_token,
    require_meta_credentials,
    wait_for_container,
)
from poster.utils.text import clean_text, post_weight

LOGGER = logging.getLogger(__name__)

IG_CAROUSEL_ITEM_DELAY = 1.5  # Gentle pacing between child containers reduces Meta spam heuristics.


def _require_instagram_credentials() -> tuple[str, str]:
    """Read and validate Instagram API with Instagram Login credentials."""
    return require_meta_credentials("IG_USER_ID", "IG_ACCESS_TOKEN")


def _create_instagram_container(
    user_id: str,
    access_token: str,
    payload: dict[str, str],
    label: str,
    *,
    max_attempts: int = 10,
    delay_seconds: float = 3.0,
) -> str:
    """Create one Instagram Graph API media container, wait until FINISHED, and return its ID."""
    container_resp = post_container_with_retry(
        f"{INSTAGRAM_API_BASE}/{user_id}/media",
        data={**payload, "access_token": access_token},
        timeout=HTTP_TIMEOUT,
        platform="Instagram",
        label=label,
        post_fn=requests.post,
        sleep_fn=time.sleep,
        max_attempts=3,
    )
    creation_id = container_resp.json().get("id")
    if not creation_id:
        raise ValueError("Instagram did not return a container ID.")
    LOGGER.info("[6/6 Instagram] Created %s container ID=%s (HTTP %s).", label, creation_id, container_resp.status_code)

    wait_for_container(
        str(creation_id),
        access_token,
        max_attempts=max_attempts,
        delay_seconds=delay_seconds,
        base_url=INSTAGRAM_API_BASE,
        fields="status_code,status",
        platform="Instagram",
    )
    return str(creation_id)


def _is_ig_ghost_publish_error(error: requests.HTTPError) -> bool:
    """Detect Meta's code=4 / subcode=2207051 response that often occurs despite a live publish."""
    if error.response is None or error.response.status_code not in {400, 403}:
        return False
    try:
        payload = error.response.json()
    except ValueError:
        return False
    err = payload.get("error") if isinstance(payload, dict) else None
    return isinstance(err, dict) and err.get("code") == 4 and err.get("error_subcode") == 2207051


def _verify_instagram_publish(
    user_id: str,
    access_token: str,
    creation_id: str,
    caption: str = "",
) -> str | None:
    """Check whether an Instagram container/caption actually went live after a ghost-publish error or timeout."""
    time.sleep(4.0)
    published_status = False
    try:
        status_resp = requests.get(
            f"{INSTAGRAM_API_BASE}/{creation_id}",
            params={"fields": "status_code,status"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        if status_resp.status_code == 200:
            payload = status_resp.json()
            code = str(payload.get("status_code") or payload.get("status") or "").upper()
            published_status = code == "PUBLISHED"
    except (requests.RequestException, ValueError, TypeError):
        pass

    # Check the account's recent live feed for a matching post published in the last 15 minutes.
    needle = clean_text(caption.splitlines()[0] if caption else "").lower()[:45]
    now = datetime.now(timezone.utc)
    try:
        media_resp = requests.get(
            f"{INSTAGRAM_API_BASE}/{user_id}/media",
            params={"fields": "id,caption,timestamp", "limit": "5"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        if media_resp.status_code == 200:
            for item in media_resp.json().get("data", []):
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                ts_raw = str(item.get("timestamp") or "")
                recent_ok = True
                if ts_raw:
                    try:
                        ts = parse_date(ts_raw)
                        recent_ok = abs((now - ts).total_seconds()) <= 900
                    except (ValueError, TypeError):
                        recent_ok = True
                item_caption = clean_text(str(item.get("caption") or "")).lower()
                if recent_ok and needle and needle in item_caption:
                    return str(item["id"])
    except (requests.RequestException, ValueError, TypeError):
        pass

    return creation_id if published_status else None


def _publish_instagram_container(
    user_id: str,
    access_token: str,
    creation_id: str,
    caption: str = "",
) -> str:
    """Publish a prepared Instagram single or carousel container via /media_publish."""
    LOGGER.info("[6/6 Instagram] Publishing container ID=%s via media_publish...", creation_id)
    try:
        publish_resp = requests.post(
            f"{INSTAGRAM_API_BASE}/{user_id}/media_publish",
            data={
                "creation_id": str(creation_id),
                "access_token": access_token,
            },
            timeout=PUBLISH_HTTP_TIMEOUT,
        )
        publish_resp.raise_for_status()
        media_id = publish_resp.json().get("id")
        if not media_id:
            raise ValueError("Instagram did not return a media ID; check Instagram before retrying.")
        LOGGER.info("[6/6 Instagram] Published media ID=%s (HTTP %s).", media_id, publish_resp.status_code)
        return str(media_id)
    except requests.HTTPError as error:
        if _is_ig_ghost_publish_error(error):
            recovered = _verify_instagram_publish(user_id, access_token, str(creation_id), caption=caption)
            if recovered:
                LOGGER.warning(
                    "[6/6 Instagram] Meta returned code=4/subcode=2207051 (ghost-publish warning), "
                    "but verified post is LIVE on Instagram (media ID=%s).",
                    recovered,
                )
                return recovered
            raise ValueError(
                "Instagram media_publish blocked with Meta subcode=2207051 (anti-spam integrity filter) "
                "and post was not found on the feed. Check Instagram App -> Settings -> Account Status."
            ) from error
        if is_transient_publish_http_error(error):
            recovered = _verify_instagram_publish(user_id, access_token, str(creation_id), caption=caption)
            if recovered:
                LOGGER.warning(
                    "[6/6 Instagram] media_publish returned transient HTTP error, "
                    "but verified post is LIVE on Instagram (media ID=%s).",
                    recovered,
                )
                return recovered
        raise
    except (requests.Timeout, requests.ConnectionError) as error:
        recovered = _verify_instagram_publish(user_id, access_token, str(creation_id), caption=caption)
        if recovered:
            LOGGER.warning(
                "[6/6 Instagram] media_publish hit %s, but verified post is LIVE on Instagram (media ID=%s).",
                type(error).__name__,
                recovered,
            )
            return recovered
        raise


def post_to_instagram(image_url: str, caption: str) -> str:
    """Publish a JPEG photo post via Meta Instagram Graph API (Unified Login / graph.facebook.com)."""
    if not image_url.startswith("https://"):
        raise ValueError("Instagram image_url must be a public HTTPS URL.")
    if not caption.strip() or post_weight(caption) > MAX_IG_CAPTION_LENGTH:
        raise ValueError("Instagram caption must be non-empty and within 2,200 characters.")
    user_id, access_token = _require_instagram_credentials()

    LOGGER.info(
        "[6/6 Instagram] Creating photo container | endpoint=%s/%s/media | caption=%d/%d chars | image_url=%s",
        INSTAGRAM_API_BASE,
        user_id,
        len(caption),
        MAX_IG_CAPTION_LENGTH,
        image_url,
    )
    creation_id = _create_instagram_container(
        user_id,
        access_token,
        {"image_url": image_url, "caption": caption},
        label="photo",
    )
    return _publish_instagram_container(user_id, access_token, creation_id, caption=caption)


def post_instagram_carousel(image_urls: list[str], caption: str) -> str:
    """Publish a 2-10 slide JPEG carousel post (or single photo if len == 1) to Instagram."""
    if not image_urls or len(image_urls) > 10:
        raise ValueError("Instagram carousel requires between 1 and 10 HTTPS image URLs.")
    for url in image_urls:
        if not url.startswith("https://"):
            raise ValueError("Instagram image_url must be a public HTTPS URL.")
    if len(image_urls) == 1:
        return post_to_instagram(image_urls[0], caption)
    if not caption.strip() or post_weight(caption) > MAX_IG_CAPTION_LENGTH:
        raise ValueError("Instagram caption must be non-empty and within 2,200 characters.")
    user_id, access_token = _require_instagram_credentials()

    LOGGER.info(
        "[6/6 Instagram] Creating %d-slide CAROUSEL | endpoint=%s/%s/media | caption=%d/%d chars",
        len(image_urls),
        INSTAGRAM_API_BASE,
        user_id,
        len(caption),
        MAX_IG_CAPTION_LENGTH,
    )
    child_ids: list[str] = []
    for idx, url in enumerate(image_urls, start=1):
        LOGGER.info("[6/6 Instagram] Preparing slide %d/%d: %s", idx, len(image_urls), url)
        child_id = _create_instagram_container(
            user_id,
            access_token,
            {"image_url": url, "is_carousel_item": "true"},
            label=f"carousel-item {idx}/{len(image_urls)}",
        )
        child_ids.append(child_id)
        if idx < len(image_urls) and IG_CAROUSEL_ITEM_DELAY > 0:
            time.sleep(IG_CAROUSEL_ITEM_DELAY)

    parent_id = _create_instagram_container(
        user_id,
        access_token,
        {
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": caption,
        },
        label="CAROUSEL parent",
    )
    return _publish_instagram_container(user_id, access_token, parent_id, caption=caption)


def post_instagram_reel(
    video_url: str,
    caption: str,
    *,
    cover_url: str | None = None,
    share_to_feed: bool = True,
) -> str:
    """Publish a 9:16 MP4 Instagram Reel via Meta Graph API (media_type=REELS)."""
    if not video_url.startswith("https://"):
        raise ValueError("Instagram Reel video_url must be a public HTTPS URL.")
    if cover_url and not cover_url.startswith("https://"):
        raise ValueError("Instagram Reel cover_url must be a public HTTPS URL.")
    if not caption.strip() or post_weight(caption) > MAX_IG_CAPTION_LENGTH:
        raise ValueError("Instagram caption must be non-empty and within 2,200 characters.")
    user_id, access_token = _require_instagram_credentials()

    payload: dict[str, str] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true" if share_to_feed else "false",
    }
    if cover_url:
        payload["cover_url"] = cover_url

    LOGGER.info(
        "[6/6 Instagram] Creating REELS container | endpoint=%s/%s/media | caption=%d/%d chars | video_url=%s",
        INSTAGRAM_API_BASE,
        user_id,
        len(caption),
        MAX_IG_CAPTION_LENGTH,
        video_url,
    )
    creation_id = _create_instagram_container(
        user_id,
        access_token,
        payload,
        label="REEL",
        max_attempts=36,
        delay_seconds=5.0,
    )
    return _publish_instagram_container(user_id, access_token, creation_id, caption=caption)


def fetch_instagram_permalink(media_id: str) -> str | None:
    """Best-effort lookup of the published Instagram permalink for operator logs."""
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not access_token:
        return None
    try:
        resp = requests.get(
            f"{INSTAGRAM_API_BASE}/{media_id}",
            params={"fields": "id,permalink"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        permalink = str(resp.json().get("permalink") or "").strip()
        return permalink or None
    except Exception:
        return None


def refresh_instagram_token(access_token: str) -> dict:
    """Extend a long-lived Instagram user token by 60 days (must be >=24h old)."""
    return refresh_meta_token(
        access_token, INSTAGRAM_REFRESH_URL, "ig_refresh_token", "Instagram", "IG_ACCESS_TOKEN"
    )
