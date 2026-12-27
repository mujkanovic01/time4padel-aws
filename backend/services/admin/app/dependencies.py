"""Admin access check (Cognito group, explicit subs, or dev allowlist)."""

from __future__ import annotations

import os

from fastapi import HTTPException, Request, status
from jose.exceptions import JOSEError

from app.settings import get_settings
from time4padel_shared.auth.cognito import AuthMode, CognitoVerifier
from time4padel_shared.models.user import CurrentUser

_settings = get_settings()
_verifier = CognitoVerifier(_settings)


def _is_admin_user(u: CurrentUser) -> bool:
    allow_subs = {
        s.strip() for s in (os.environ.get("T4P_ADMIN_SUBS") or "").split(",") if s.strip()
    }
    if u.sub in allow_subs:
        return True
    group = (os.environ.get("T4P_ADMIN_GROUP") or "admins").strip() or "admins"
    if group in u.groups:
        return True
    if _settings.auth_mode == AuthMode.DEV and (
        (os.environ.get("T4P_ADMIN_ALLOW_DEV") or "").lower() in ("1", "true", "yes")
    ):
        return True
    return False


async def get_admin_user(request: Request) -> CurrentUser:
    if _settings.auth_mode == AuthMode.DEV:
        u = _verifier.current_user_for_dev(
            dev_user_id=request.headers.get("X-Dev-User-Id"),
        )
    else:
        auth = request.headers.get("Authorization")
        if not auth or not str(auth).lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid authorization header",
            )
        token = str(auth).split(" ", 1)[1].strip()
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Empty bearer token",
            )
        try:
            u = _verifier.verify_access_token(token)
        except (JOSEError, ValueError) as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {e!s}",
            ) from e
    if not _is_admin_user(u):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: not an admin.",
        )
    return u
