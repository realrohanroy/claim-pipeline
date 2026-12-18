"""API-key check for the claim endpoint.

Keys come from API_KEYS (comma-separated, so a key can be rotated by adding the
new one before removing the old). Clients send one in the X-API-Key header or
as "Authorization: Bearer <key>".

Fails closed: with no keys configured, /api/process answers 503 rather than
running open, unless AUTH_DISABLED=true is set on purpose (local development).
Keys are compared in constant time and never logged; logs carry a short hash
so you can tell which key made a request.
"""

import hashlib
import hmac
import logging
import os

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)


def configured_keys() -> list[str]:
    return [k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip()]


def auth_disabled() -> bool:
    return os.getenv("AUTH_DISABLED", "").lower() == "true"


def key_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def _presented_key(request: Request) -> str | None:
    if key := request.headers.get("x-api-key"):
        return key
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token if scheme.lower() == "bearer" and token else None


def _deny(status: int, code: str, message: str):
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    raise HTTPException(status_code=status, detail={"stage": "auth", "code": code, "message": message},
                        headers=headers)


def require_api_key(request: Request) -> None:
    """FastAPI dependency: let the request through only with a valid key."""
    if auth_disabled():
        return
    keys = configured_keys()
    if not keys:
        _deny(503, "auth_not_configured", "server has no API keys configured")
    presented = _presented_key(request)
    if not presented:
        _deny(401, "missing_api_key", "send an API key in X-API-Key or Authorization: Bearer")
    # Check every key, so the time taken does not reveal which one nearly matched.
    matched = False
    for key in keys:
        matched |= hmac.compare_digest(presented.encode(), key.encode())
    if not matched:
        logger.warning("api key rejected")
        _deny(401, "invalid_api_key", "API key not accepted")
    logger.info("api key accepted", extra={"key_id": key_id(presented)})
