from __future__ import annotations

import hmac
import secrets
from hashlib import sha256
from time import time

from fastapi import Depends, HTTPException, WebSocket, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core import runtime as runtime_settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer = HTTPBearer(auto_error=False)


def _sign_value(value: str) -> str:
    return hmac.new(settings.service_api_key.encode("utf-8"), value.encode("utf-8"), sha256).hexdigest()


def _validate_api_key(candidate: str | None) -> bool:
    if not candidate:
        return False
    return secrets.compare_digest(candidate, settings.service_api_key)


def _extract_auth_credentials(credentials: HTTPAuthorizationCredentials | None) -> str | None:
    if not credentials:
        return None
    if credentials.scheme.lower() not in {"bearer", "apikey"}:
        return None
    return credentials.credentials


def create_realtime_token() -> tuple[str, int]:
    expires_at = int(time()) + max(runtime_settings.realtime_token_ttl_seconds(), 30)
    nonce = secrets.token_hex(8)
    payload = f"{expires_at}.{nonce}"
    signature = _sign_value(payload)
    return f"{payload}.{signature}", expires_at


def verify_realtime_token(token: str | None) -> bool:
    if not token:
        return False
    chunks = token.split(".")
    if len(chunks) != 3:
        return False

    expires_at_raw, nonce, signature = chunks
    if not expires_at_raw.isdigit():
        return False

    payload = f"{expires_at_raw}.{nonce}"
    expected_signature = _sign_value(payload)
    if not secrets.compare_digest(signature, expected_signature):
        return False
    return int(expires_at_raw) >= int(time())


def require_api_key(
    x_api_key: str | None = Depends(api_key_header),
    authorization: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> None:
    if not settings.service_api_key:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Service API key is not configured")

    auth_candidate = _extract_auth_credentials(authorization)
    if _validate_api_key(x_api_key) or _validate_api_key(auth_candidate):
        return

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")


async def require_realtime_auth(websocket: WebSocket) -> bool:
    if not settings.service_api_key:
        await websocket.close(code=1008)
        return False

    query_api_key = websocket.query_params.get("api_key")
    query_token = websocket.query_params.get("token")
    header_api_key = websocket.headers.get("x-api-key")
    auth_header = websocket.headers.get("authorization")

    auth_candidate: str | None = None
    if auth_header:
        auth_parts = auth_header.split(" ", 1)
        auth_candidate = auth_parts[1].strip() if len(auth_parts) == 2 else auth_header.strip()

    if (
        _validate_api_key(query_api_key)
        or _validate_api_key(header_api_key)
        or _validate_api_key(auth_candidate)
        or verify_realtime_token(query_token)
    ):
        return True

    await websocket.close(code=1008)
    return False
