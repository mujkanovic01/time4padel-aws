"""Cognito JWT verification (JWK) with simple JWKS cache."""

import time
from enum import StrEnum
from typing import Any, cast

import httpx
from jose import jwk, jwt
from jose.exceptions import JOSEError
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from time4padel_shared.models.user import CurrentUser

# Cognito JWKs cache (process-local)
_jwks_cache: dict[str, Any] = {"data": None, "fetched": 0.0, "url": None}
_TTL = 3600.0


class AuthMode(StrEnum):
    DEV = "dev"
    PRODUCTION = "production"


class CognitoSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TIME4PADEL_",
        extra="ignore",
    )

    auth_mode: AuthMode = Field(
        default=AuthMode.DEV,
        description="Set to production to verify real Cognito JWTs.",
    )
    cognito_issuer: str | None = Field(
        default=None,
        description="e.g. https://cognito-idp.eu-west-1.amazonaws.com/eu-west-1_XXXX",
    )
    cognito_client_id: str | None = None
    cognito_user_pool_id: str | None = None
    aws_region: str | None = None


def _issuer_for(settings: CognitoSettings) -> str | None:
    if settings.cognito_issuer:
        return str(settings.cognito_issuer)
    if settings.aws_region and settings.cognito_user_pool_id:
        r = str(settings.aws_region)
        p = str(settings.cognito_user_pool_id)
        return f"https://cognito-idp.{r}.amazonaws.com/{p}"
    return None


def jwks_url_for_issuer(issuer: str) -> str:
    return f"{issuer.rstrip('/')}/.well-known/jwks.json"


def _fetch_jwks(url: str) -> dict[str, Any]:
    now = time.time()
    d = _jwks_cache["data"]
    prev_url = _jwks_cache.get("url")
    if d is not None and prev_url == url and now - float(_jwks_cache["fetched"]) < _TTL:
        return cast("dict[str, Any]", d)
    with httpx.Client(timeout=10.0) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    if not isinstance(data, dict):
        msg = "Unexpected JWKS shape"
        raise ValueError(msg)
    _jwks_cache["data"] = data
    _jwks_cache["fetched"] = now
    _jwks_cache["url"] = url
    return data


class CognitoVerifier:
    def __init__(self, settings: CognitoSettings) -> None:
        self._s = settings

    def verify_access_token(self, token: str) -> CurrentUser:
        issuer = _issuer_for(self._s)
        if not issuer:
            msg = "COGNITO_ISSUER (or AWS_REGION + COGNITO_USER_POOL_ID) must be set in production"
            raise ValueError(msg)
        jwks_url = jwks_url_for_issuer(issuer)
        jwks = _fetch_jwks(jwks_url)
        unverified: dict[str, str] = jwt.get_unverified_header(token)
        kid: str = str(unverified.get("kid", ""))
        keys: list[dict[str, Any]] = list(jwks.get("keys", [])) if jwks else []
        jwk_data = next((k for k in keys if k.get("kid") == kid), None)
        if not jwk_data:
            msg = f"JWK for kid {kid!r} not found"
            raise JOSEError(msg)
        public_key: Any = jwk.construct(jwk_data)
        audience: str | None = str(self._s.cognito_client_id) if self._s.cognito_client_id else None
        # Cognito user pool: aud is app client id for access token
        claims: dict[str, Any] = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
        )
        sub = str(claims.get("sub", ""))
        email = claims.get("email")
        username = claims.get("cognito:username")
        groups: list[str] = []
        raw_groups = claims.get("cognito:groups")
        if isinstance(raw_groups, list):
            groups = [str(g) for g in raw_groups]
        return CurrentUser(
            sub=sub,
            email=str(email) if email else None,
            cognito_username=str(username) if username else None,
            groups=groups,
        )

    def current_user_for_dev(
        self,
        *,
        dev_user_id: str | None,
    ) -> CurrentUser:
        sub = (dev_user_id or "me").strip() or "me"
        return CurrentUser(
            sub=sub,
            email=f"{sub}@dev.local",
            cognito_username=sub,
        )
