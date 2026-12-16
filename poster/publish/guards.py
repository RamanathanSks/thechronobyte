"""Pre-publish safety guards: live Meta quota checks and minimum spacing between posts.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import requests

from poster.config import HTTP_TIMEOUT, parse_nonneg_float_env, parse_nonneg_int_env
from poster.news.parsing import parse_date
from poster.publish.meta import (
    INSTAGRAM_API_BASE,
    THREADS_API_BASE,
    USER_ID_PATTERN,
    is_meta_rate_limit_response,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_THREADS_QUOTA_TOTAL = 250  # Meta Threads API documented 24h post ceiling.
DEFAULT_IG_QUOTA_TOTAL = 50  # Conservative fallback if Instagram config omits quota_total (50 or 100).


def _check_platform_publish_guard(
    *,
    platform: str,
    user_id: str,
    access_token: str,
    limit_url: str,
    recent_url: str,
    needed_slots: int,
    default_meta_total: int,
    user_cap_24h: int,
    min_interval_hours: float,
    now: datetime | None = None,
) -> tuple[bool, str]:
    """Query Meta's live 24h publishing quota and recent post timestamp before publishing."""
    now = now or datetime.now(timezone.utc)
    headers = {"Authorization": f"Bearer {access_token}"}
    needed = max(1, needed_slots)

    # 1) Official Meta 24h publishing quota check (always honors Meta's dynamic quota_total).
    try:
        limit_resp = requests.get(
            limit_url,
            params={"fields": "quota_usage,config"},
            headers=headers,
            timeout=HTTP_TIMEOUT,
        )
        if is_meta_rate_limit_response(limit_resp):
            LOGGER.warning(
                "[RateGuard] %s blocked: Meta rate-limit response on quota endpoint (HTTP %s).",
                platform,
                limit_resp.status_code,
            )
            return False, f"Meta rate limit active (HTTP {limit_resp.status_code})"
        if limit_resp.status_code == 200:
            payload = limit_resp.json()
            entry: dict = {}
            if isinstance(payload, dict):
                data = payload.get("data")
                if isinstance(data, list) and data and isinstance(data[0], dict):
                    entry = data[0]
                elif "quota_usage" in payload or "config" in payload:
                    entry = payload
            if "quota_usage" in entry:
                quota_usage = int(entry.get("quota_usage") or 0)
                config = entry.get("config") if isinstance(entry.get("config"), dict) else {}
                meta_total = int(config.get("quota_total") or default_meta_total)
                quota_duration_h = max(1, int(config.get("quota_duration") or 86400) // 3600)
                effective_cap = min(meta_total, user_cap_24h) if user_cap_24h > 0 else meta_total
                LOGGER.info(
                    "[RateGuard] %s live Meta quota: usage=%d/%d (remaining=%d, window=%dh, needed=%d, effective_cap=%d)",
                    platform,
                    quota_usage,
                    meta_total,
                    max(0, meta_total - quota_usage),
                    quota_duration_h,
                    needed,
                    effective_cap,
                )
                if quota_usage + needed > meta_total:
                    reason = f"Meta 24h publishing limit reached ({quota_usage}/{meta_total}, need {needed})"
                    LOGGER.warning("[RateGuard] %s skipped: %s.", platform, reason)
                    return False, reason
                if quota_usage + needed > effective_cap:
                    reason = f"24h safety cap reached ({quota_usage}/{effective_cap}; Meta limit={meta_total})"
                    LOGGER.info("[RateGuard] %s skipped: %s.", platform, reason)
                    return False, reason
            else:
                LOGGER.warning(
                    "[RateGuard] %s quota response lacked quota_usage field; continuing with spacing check.",
                    platform,
                )
        else:
            LOGGER.warning(
                "[RateGuard] Could not read %s Meta quota (HTTP %s); continuing with spacing check.",
                platform,
                limit_resp.status_code,
            )
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        LOGGER.warning(
            "[RateGuard] %s quota check error (%s); continuing with spacing check.",
            platform,
            type(error).__name__,
        )

    # 2) Minimum spacing guard (prevents back-to-back bursts when GitHub cron jitters).
    if min_interval_hours > 0:
        try:
            recent_resp = requests.get(
                recent_url,
                params={"fields": "id,timestamp", "limit": "1"},
                headers=headers,
                timeout=HTTP_TIMEOUT,
            )
            if is_meta_rate_limit_response(recent_resp):
                LOGGER.warning(
                    "[RateGuard] %s blocked: Meta rate-limit response on recent-posts endpoint (HTTP %s).",
                    platform,
                    recent_resp.status_code,
                )
                return False, f"Meta rate limit active (HTTP {recent_resp.status_code})"
            if recent_resp.status_code == 200:
                items = (recent_resp.json() or {}).get("data") or []
                if items and isinstance(items[0], dict) and items[0].get("timestamp"):
                    last_ts = parse_date(str(items[0]["timestamp"]))
                    elapsed_h = (now - last_ts).total_seconds() / 3600.0
                    LOGGER.info(
                        "[RateGuard] %s last post %.2fh ago (min_interval=%.1fh).",
                        platform,
                        elapsed_h,
                        min_interval_hours,
                    )
                    if elapsed_h < min_interval_hours:
                        remaining_h = max(0.0, min_interval_hours - elapsed_h)
                        reason = (
                            f"cooldown active (last post {max(0.0, elapsed_h):.1f}h ago "
                            f"< {min_interval_hours:.1f}h min; {remaining_h:.1f}h left)"
                        )
                        LOGGER.info("[RateGuard] %s skipped: %s.", platform, reason)
                        return False, reason
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            LOGGER.warning(
                "[RateGuard] %s spacing check error (%s); continuing.",
                platform,
                type(error).__name__,
            )

    return True, "OK"


def check_threads_publish_guard(posts_count: int, now: datetime | None = None) -> tuple[bool, str]:
    """Verify Threads live Meta 24h quota and cooldown spacing before publishing."""
    user_id = os.getenv("THREADS_USER_ID", "").strip()
    access_token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()
    if not user_id or not access_token or not USER_ID_PATTERN.match(user_id):
        return True, "Credentials check deferred to publisher"
    return _check_platform_publish_guard(
        platform="Threads",
        user_id=user_id,
        access_token=access_token,
        limit_url=f"{THREADS_API_BASE}/{user_id}/threads_publishing_limit",
        recent_url=f"{THREADS_API_BASE}/{user_id}/threads",
        needed_slots=max(1, posts_count),
        default_meta_total=DEFAULT_THREADS_QUOTA_TOTAL,
        user_cap_24h=parse_nonneg_int_env("MAX_THREADS_POSTS_PER_24H", 0),
        min_interval_hours=parse_nonneg_float_env("MIN_POST_INTERVAL_HOURS", 0.0),
        now=now,
    )


def check_instagram_publish_guard(now: datetime | None = None) -> tuple[bool, str]:
    """Verify Instagram live Meta 24h quota and cooldown spacing before publishing."""
    user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not user_id or not access_token or not USER_ID_PATTERN.match(user_id):
        return True, "Credentials check deferred to publisher"
    return _check_platform_publish_guard(
        platform="Instagram",
        user_id=user_id,
        access_token=access_token,
        limit_url=f"{INSTAGRAM_API_BASE}/{user_id}/content_publishing_limit",
        recent_url=f"{INSTAGRAM_API_BASE}/{user_id}/media",
        needed_slots=1,
        default_meta_total=DEFAULT_IG_QUOTA_TOTAL,
        user_cap_24h=parse_nonneg_int_env("MAX_IG_POSTS_PER_24H", 0),
        min_interval_hours=parse_nonneg_float_env("MIN_POST_INTERVAL_HOURS", 0.0),
        now=now,
    )
