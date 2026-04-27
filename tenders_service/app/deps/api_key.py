from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer = HTTPBearer(auto_error=False)


def _validate_api_key(candidate: str | None) -> bool:
    if not candidate:
        return False
    return secrets.compare_digest(candidate, settings.service_api_key)


def validate_api_key(candidate: str | None) -> bool:
    """Проверка ключа (REST, WebSocket query и т.п.)."""
    if not settings.service_api_key:
        return False
    return _validate_api_key(candidate)


def _extract_auth_credentials(credentials: HTTPAuthorizationCredentials | None) -> str | None:
    if not credentials:
        return None
    if credentials.scheme.lower() not in {"bearer", "apikey"}:
        return None
    return credentials.credentials


def require_api_key(
    x_api_key: str | None = Depends(api_key_header),
    authorization: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> None:
    if not settings.service_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Service API key is not configured",
        )
    auth_candidate = _extract_auth_credentials(authorization)
    if _validate_api_key(x_api_key) or _validate_api_key(auth_candidate):
        return
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
