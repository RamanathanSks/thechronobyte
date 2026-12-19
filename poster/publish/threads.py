"""Threads API: publish thread chains, read recent posts, refresh tokens.
"""
from __future__ import annotations

import logging
import os
import re
import time

import requests

from poster.config import HTTP_TIMEOUT, MAX_POST_LENGTH, PUBLISH_HTTP_TIMEOUT
from poster.publish.meta import (
    THREADS_API_BASE,
    THREADS_REFRESH_URL,
    USER_ID_PATTERN,
    is_meta_auth_error,
    is_meta_rate_limit_response,
    is_transient_publish_http_error,
    post_container_with_retry,
    refresh_meta_token,
    require_meta_credentials,
    wait_for_container,
)
from poster.utils.text import post_weight

LOGGER = logging.getLogger(__name__)

VALID_REPLY_CONTROLS = frozenset({
    "everyone",
    "accounts_you_follow",
    "mentioned_only",
    "followers_only",
})


def _require_threads_credentials() -> tuple[str, str]:
    """Read and validate Threads credentials from the environment."""
    return require_meta_credentials("THREADS_USER_ID", "THREADS_ACCESS_TOKEN")


def fetch_recent_thread_texts() -> list[str]:
    """Fetch recent posts from @account so we avoid reposting the same story."""
    user_id = os.getenv("THREADS_USER_ID", "").strip()
    access_token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()
    if not user_id or not access_token or not USER_ID_PATTERN.match(user_id):
        LOGGER.info("[Dedup] Skipping Threads history check (THREADS credentials not configured).")
        return []
    started = time.monotonic()
    try:
        resp = requests.get(
            f"{THREADS_API_BASE}/{user_id}/threads",
            params={"fields": "id,text,timestamp", "limit": "40"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        texts = [
            item["text"].lower()
            for item in data
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        LOGGER.info(
            "[Dedup] Fetched %d recent Threads post(s) for deduplication (status=%s, %.2fs).",
            len(texts),
            resp.status_code,
            time.monotonic() - started,
        )
        return texts
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        LOGGER.warning("Could not fetch recent Threads posts for deduplication (%s); continuing.", type(error).__name__)
        return []


def post_to_threads(
    post_text: str,
    link_url: str | None = None,
    topic_tag: str | None = None,
    reply_control: str | None = None,
    reply_to_id: str | None = None,
) -> str:
    """Publish once via Threads API two-step container flow with Topic, link card, or reply_to_id."""
    if not post_text.strip() or post_weight(post_text) > MAX_POST_LENGTH:
        raise ValueError("Post must contain text and fit the 500-character budget.")
    user_id, access_token = _require_threads_credentials()

    control = (reply_control or os.getenv("THREADS_REPLY_CONTROL", "everyone")).strip().lower()
    if control not in VALID_REPLY_CONTROLS:
        raise ValueError("THREADS_REPLY_CONTROL must be one of: " + ", ".join(sorted(VALID_REPLY_CONTROLS)))

    container_payload = {
        "media_type": "TEXT",
        "text": post_text,
        "reply_control": control,
        "access_token": access_token,
    }
    if link_url:
        container_payload["link_attachment"] = link_url
    if reply_to_id:
        container_payload["reply_to_id"] = str(reply_to_id)
    if topic_tag and not reply_to_id:
        clean_tag = re.sub(r"[.&]+", "", topic_tag).strip()[:50]
        if clean_tag:
            container_payload["topic_tag"] = clean_tag

    LOGGER.info(
        "[6/6 Threads] Creating container | user=%s | kind=%s | weight=%d/%d | topic_tag=%s | link=%s",
        user_id,
        f"reply_to={reply_to_id}" if reply_to_id else "root",
        post_weight(post_text),
        MAX_POST_LENGTH,
        container_payload.get("topic_tag", "-"),
        "yes" if link_url else "no",
    )
    try:
        container_resp = post_container_with_retry(
            f"{THREADS_API_BASE}/{user_id}/threads",
            data=container_payload,
            timeout=HTTP_TIMEOUT,
            platform="Threads",
            label="reply" if reply_to_id else "root",
            post_fn=requests.post,
            sleep_fn=time.sleep,
            max_attempts=2 if reply_to_id else 3,
        )
    except requests.HTTPError as error:
        resp = error.response
        if (
            "topic_tag" in container_payload
            and resp is not None
            and resp.status_code == 400
            and not is_meta_auth_error(error)
            and not is_meta_rate_limit_response(resp)
        ):
            LOGGER.warning(
                "[6/6 Threads] Container create rejected with HTTP 400 while topic_tag=%r was set; "
                "retrying once without topic_tag.",
                container_payload["topic_tag"],
            )
            fallback_payload = {k: v for k, v in container_payload.items() if k != "topic_tag"}
            container_resp = post_container_with_retry(
                f"{THREADS_API_BASE}/{user_id}/threads",
                data=fallback_payload,
                timeout=HTTP_TIMEOUT,
                platform="Threads",
                label="root (no topic_tag)",
                post_fn=requests.post,
                sleep_fn=time.sleep,
                max_attempts=2,
            )
        else:
            raise
    creation_id = container_resp.json().get("id")
    if not creation_id:
        raise ValueError("Threads did not return a container ID.")
    LOGGER.info("[6/6 Threads] Created container ID=%s (HTTP %s).", creation_id, container_resp.status_code)

    wait_for_container(str(creation_id), access_token, max_attempts=10, delay_seconds=2.0)

    LOGGER.info("[6/6 Threads] Publishing container ID=%s...", creation_id)
    try:
        publish_resp = requests.post(
            f"{THREADS_API_BASE}/{user_id}/threads_publish",
            data={
                "creation_id": str(creation_id),
                "access_token": access_token,
            },
            timeout=PUBLISH_HTTP_TIMEOUT,
        )
        publish_resp.raise_for_status()
        post_id = publish_resp.json().get("id")
        if not post_id:
            raise ValueError("Threads did not return a post ID; check Threads before retrying.")
        LOGGER.info("[6/6 Threads] Published post ID=%s (HTTP %s).", post_id, publish_resp.status_code)
        return str(post_id)
    except (requests.Timeout, requests.ConnectionError) as error:
        # Never retry threads_publish blindly (can double-post); check whether Meta published server-side.
        recovered = _verify_threads_publish_after_timeout(user_id, access_token, str(creation_id), post_text)
        if recovered:
            LOGGER.warning(
                "[6/6 Threads] threads_publish hit %s waiting for HTTP response, but verified post is LIVE (ID=%s).",
                type(error).__name__,
                recovered,
            )
            return recovered
        raise
    except requests.HTTPError as error:
        if is_transient_publish_http_error(error):
            recovered = _verify_threads_publish_after_timeout(user_id, access_token, str(creation_id), post_text)
            if recovered:
                LOGGER.warning(
                    "[6/6 Threads] threads_publish returned transient HTTP error, but verified post is LIVE (ID=%s).",
                    recovered,
                )
                return recovered
        raise


def _verify_threads_publish_after_timeout(
    user_id: str,
    access_token: str,
    creation_id: str,
    post_text: str,
) -> str | None:
    """Confirm whether a timed-out Threads container actually finished publishing on Meta's side."""
    try:
        status_resp = requests.get(
            f"{THREADS_API_BASE}/{creation_id}",
            params={"fields": "status"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        status_resp.raise_for_status()
        status = str(status_resp.json().get("status") or "").upper()
        if status != "PUBLISHED":
            return None
        # Best-effort lookup of the published thread ID from recent posts.
        probe = post_text.strip().lower()[:45]
        recent = requests.get(
            f"{THREADS_API_BASE}/{user_id}/threads",
            params={"fields": "id,text", "limit": "5"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        if recent.status_code == 200:
            for item in recent.json().get("data", []):
                if (
                    isinstance(item, dict)
                    and probe
                    and probe in str(item.get("text") or "").lower()
                    and item.get("id")
                ):
                    return str(item["id"])
        return creation_id
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return None


def publish_thread(posts: list[str], link_url: str, topic_tag: str | None = None) -> list[str]:
    """Publish a 1- or 2-part Threads chain; root post failure raises, reply failure warns."""
    if not posts:
        raise ValueError("Thread must contain at least one post.")
    LOGGER.info("[6/6 Threads] Publishing %d-part thread (topic_tag=%s)...", len(posts), topic_tag or "-")
    root_id = post_to_threads(posts[0], link_url=link_url, topic_tag=topic_tag)
    published_ids = [root_id]
    parent_id = root_id
    for idx, reply_text in enumerate(posts[1:], start=2):
        try:
            LOGGER.info("[6/6 Threads] Publishing part %d/%d in reply to %s...", idx, len(posts), parent_id)
            parent_id = post_to_threads(reply_text, reply_to_id=parent_id)
            published_ids.append(parent_id)
        except (requests.RequestException, ValueError):
            LOGGER.warning("Follow-up thread reply failed; root post %s is already published.", root_id)
            break
    return published_ids


def refresh_threads_token(access_token: str) -> dict:
    """Extend a long-lived Threads user token by 60 days (must be >=24h old)."""
    return refresh_meta_token(
        access_token, THREADS_REFRESH_URL, "th_refresh_token", "Threads", "THREADS_ACCESS_TOKEN"
    )
