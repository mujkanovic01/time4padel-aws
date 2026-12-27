"""FastAPI security dependencies (factory pattern per service)."""

from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import HTTPException, Request, status
from jose.exceptions import JOSEError

from time4padel_shared.auth.cognito import AuthMode, CognitoSettings, CognitoVerifier
from time4padel_shared.models.user import CurrentUser


def make_get_current_user(
    settings: CognitoSettings,
) -> Callable[[Request], Awaitable[CurrentUser]]:
    v = CognitoVerifier(settings)

    async def get_current_user(request: Request) -> CurrentUser:
        if settings.auth_mode == AuthMode.DEV:
            return v.current_user_for_dev(
                dev_user_id=request.headers.get("X-Dev-User-Id"),
            )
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
            return v.verify_access_token(token)
        except (JOSEError, ValueError) as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {e!s}",
            ) from e

    return cast("Callable[[Request], Awaitable[CurrentUser]]", get_current_user)
