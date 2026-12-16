"""Shared Meta Graph helpers: credentials, container polling, token refresh, safe errors.
"""
from __future__ import annotations

import logging
import os
import re
import time

import requests

from poster.config import HTTP_TIMEOUT
from poster.utils.text import clean_text

LOGGER = logging.getLogger(__name__)

THREADS_API_BASE = "https://graph.threads.net/v1.0"
THREADS_REFRESH_URL = "https://graph.threads.net/refresh_access_token"
INSTAGRAM_API_BASE = "https://graph.facebook.com/v22.0"
INSTAGRAM_REFRESH_URL = "https://graph.instagram.com/refresh_access_token"
USER_ID_PATTERN = re.compile(r"^(?:me|\d{1,30})$")
META_RATE_LIMIT_CODES = frozenset({4, 17, 32, 613})  # Official Meta Graph/Threads rate-limit codes.


def require_meta_credentials(user_env: str, token_env: str) -> tuple[str, str]:
    """Read and validate a Meta platform user ID and access token from env vars."""
    user_id = os.getenv(user_env, "").strip()
    access_token = os.getenv(token_env, "").strip()
    missing = [name for name, val in ((user_env, user_id), (token_env, access_token)) if not val]
    if missing:
        raise ValueError("Missing required environment variables: " + ", ".join(missing))
    if not USER_ID_PATTERN.match(user_id):
        raise ValueError(f"{user_env} must be a numeric ID or 'me'.")
    return user_id, access_token


def wait_for_container(
    creation_id: str,
    access_token: str,
    max_attempts: int = 5,
    delay_seconds: float = 2.0,
    base_url: str = THREADS_API_BASE,
    fields: str = "status,error_message",
    platform: str = "Threads",
) -> None:
    """Wait briefly for Meta media/link container processing to finish."""
    for attempt in range(max_attempts):
        resp = requests.get(
            f"{base_url}/{creation_id}",
            params={"fields": fields},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_status = payload.get("status_code") if "status_code" in payload else payload.get("status", "")
        status = str(raw_status or "").upper()
        LOGGER.info(
            "[6/6 %s] Container %s poll %d/%d -> status=%s",
            platform,
            creation_id,
            attempt + 1,
            max_attempts,
            status or "OK",
        )
        if status in {"", "FINISHED", "PUBLISHED"}:
            return
        if status in {"ERROR", "EXPIRED"}:
            detail = clean_text(str(payload.get("error_message") or payload.get("status") or status))
            raise ValueError(f"{platform} container failed ({detail}).")
        if attempt < max_attempts - 1:
            time.sleep(delay_seconds)
    raise ValueError(f"{platform} container did not finish processing in time.")


def safe_api_error_detail(error: requests.HTTPError, *secrets: str) -> str:
    """Extract sanitized API error metadata without exposing credentials."""
    if error.response is None:
        return ""
    try:
        payload = error.response.json()
    except ValueError:
        return ""
    err = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(err, dict):
        msg = payload.get("message") if isinstance(payload, dict) else None
        if not msg:
            return ""
        err = {"message": msg}
    parts = []
    if err.get("code") is not None:
        parts.append(f"code={err['code']}")
    if err.get("error_subcode") is not None:
        parts.append(f"subcode={err['error_subcode']}")
    if err.get("message"):
        msg = clean_text(str(err["message"]))
        for secret in secrets:
            if secret:
                msg = msg.replace(secret, "[REDACTED]")
        parts.append(msg[:200])
    return ", ".join(parts)


def refresh_meta_token(access_token: str, url: str, grant_type: str, label: str, env_name: str) -> dict:
    """Extend a long-lived Meta user token by 60 days (must be >=24h old)."""
    token = access_token.strip()
    if not token:
        raise ValueError(f"{env_name} is required to refresh.")
    response = requests.get(
        url,
        params={"grant_type": grant_type, "access_token": token},
        timeout=HTTP_TIMEOUT,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise ValueError(f"{label} refresh response did not include an access_token.")
    return payload


def is_meta_rate_limit_response(resp: requests.Response) -> bool:
    """Detect HTTP 429 or Meta Graph/Threads rate-limit & anti-spam error codes."""
    if resp.status_code == 429:
        return True
    try:
        err = resp.json().get("error") or {}
    except ValueError:
        return False
    code = err.get("code")
    subcode = err.get("error_subcode")
    return code in META_RATE_LIMIT_CODES or subcode == 2207051
