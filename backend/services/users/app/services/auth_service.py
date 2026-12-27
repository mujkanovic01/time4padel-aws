import re
import secrets
import string
import uuid
from typing import NoReturn

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException, status

from app.schemas import (
    AuthEmailPasswordRequest,
    ChangePasswordRequest,
    ConfirmForgotPasswordRequest,
    ForgotPasswordRequest,
    RefreshRequest,
    TokenResponse,
)
from app.settings import UsersSettings
from time4padel_shared.auth.cognito import AuthMode

_USERNAME_SAFE_RE = re.compile(r"[^a-zA-Z0-9._-]+")

# Seconds — dev/stub auth only. Production `expires_in` comes from Cognito (app client).
# Keep in line with `access_token_validity` / `id_token_validity` in infra cognito_stack.
_ACCESS_TOKEN_EXPIRES_IN_SEC = 24 * 60 * 60


def _cognito_temporary_password() -> str:
    """Random password that meets typical Cognito default pool policy."""
    lower = secrets.choice(string.ascii_lowercase)
    upper = secrets.choice(string.ascii_uppercase)
    digit = secrets.choice(string.digits)
    rest = "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(25)
    )
    # Shuffle so position of required classes is not fixed
    chars = list(lower + upper + digit + rest)
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _sanitize_username(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = _USERNAME_SAFE_RE.sub("", str(raw).strip())
    cleaned = cleaned.strip("._-")
    if "@" in cleaned:
        return None
    if len(cleaned) < 3:
        return None
    return cleaned[:48]


class AuthService:
    def __init__(self, settings: UsersSettings) -> None:
        self._s = settings

    def signup(self, body: AuthEmailPasswordRequest) -> TokenResponse:
        if self._s.auth_mode == AuthMode.DEV:
            return TokenResponse(
                access_token="dev-access-token",
                id_token="dev-id-token",
                refresh_token="dev-refresh-token",
                expires_in=_ACCESS_TOKEN_EXPIRES_IN_SEC,
            )
        return self._signup_cognito(body)

    def _signup_cognito(self, body: AuthEmailPasswordRequest) -> TokenResponse:
        if not self._s.cognito_client_id or not self._s.aws_region:
            return self._not_implemented()
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        if not body.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required"
            )
        pool_id = self._s.cognito_user_pool_id
        if not pool_id:
            return self._not_implemented()
        # No SignUp: use AdminCreateUser with MessageAction=SUPPRESS so Cognito does not email
        # verification codes. A temporary password satisfies the API; we immediately replace
        # it with the user-chosen password via AdminSetUserPassword.
        # Usernames are not email-shaped (pool uses email as a sign-in alias); prefer nickname
        # from onboarding and fall back to a UUID.
        desired = _sanitize_username(body.nickname)
        attempts: list[str] = []
        if desired:
            attempts.append(desired)
            attempts.append(f"{desired}-{uuid.uuid4().hex[:6]}")
        attempts.append(uuid.uuid4().hex)

        last_err: ClientError | None = None
        for username in attempts:
            temp_pw = _cognito_temporary_password()
            try:
                c.admin_create_user(  # type: ignore[attr-defined]
                    UserPoolId=pool_id,
                    Username=username,
                    UserAttributes=[
                        {"Name": "email", "Value": body.email},
                        {"Name": "email_verified", "Value": "true"},
                    ],
                    MessageAction="SUPPRESS",
                    TemporaryPassword=temp_pw,
                )
                c.admin_set_user_password(  # type: ignore[attr-defined]
                    UserPoolId=pool_id,
                    Username=username,
                    Password=body.password,
                    Permanent=True,
                )
                break
            except ClientError as e:
                last_err = e
                err = e.response.get("Error", {}) if e.response else {}
                code = str(err.get("Code", ""))
                if code == "UsernameExistsException":
                    if self._email_already_exists(c, body.email):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="An account with this email already exists",
                        ) from e
                    continue
                if code == "AliasExistsException":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="An account with this email already exists",
                    ) from e
                if code == "InvalidPasswordException":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=str(err.get("Message", "Invalid password")),
                    ) from e
                if code == "InvalidParameterException":
                    continue
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(err.get("Message", "Sign up failed")),
                ) from e
        else:
            err = last_err.response.get("Error", {}) if last_err and last_err.response else {}
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Could not create account")),
            )
        return self._signin_cognito_core(body)

    def _email_already_exists(self, c: object, email: str) -> bool:
        if not self._s.cognito_user_pool_id:
            return False
        try:
            r = c.list_users(  # type: ignore[attr-defined]
                UserPoolId=self._s.cognito_user_pool_id,
                Filter=f'email = "{email}"',
                Limit=1,
            )
        except ClientError:
            return False
        users = r.get("Users") if isinstance(r, dict) else None
        return bool(users)

    def signin(self, body: AuthEmailPasswordRequest) -> TokenResponse:
        if self._s.auth_mode == AuthMode.DEV:
            return TokenResponse(
                access_token="dev-access-token",
                id_token="dev-id-token",
                refresh_token="dev-refresh-token",
                expires_in=_ACCESS_TOKEN_EXPIRES_IN_SEC,
            )
        return self._signin_cognito_core(body)

    def _signin_cognito_core(self, body: AuthEmailPasswordRequest) -> TokenResponse:
        if not self._s.cognito_client_id or not self._s.aws_region:
            return self._not_implemented()
        if not body.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required"
            )
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        try:
            r = c.initiate_auth(
                ClientId=self._s.cognito_client_id,
                AuthFlow="USER_PASSWORD_AUTH",
                AuthParameters={"USERNAME": body.email, "PASSWORD": body.password},
            )
        except ClientError as e:
            err = e.response.get("Error", {}) if e.response else {}
            code = str(err.get("Code", ""))
            if code == "UserNotConfirmedException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Confirm your email, then try signing in again",
                ) from e
            if code in ("NotAuthorizedException", "UserNotFoundException"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password",
                ) from e
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Sign in failed")),
            ) from e
        return self._auth_result_to_tokens(r, fallback_refresh="")

    def refresh(self, body: RefreshRequest) -> TokenResponse:
        if self._s.auth_mode == AuthMode.DEV:
            return TokenResponse(
                access_token="dev-access-token-rotated",
                id_token="dev-id-token-rotated",
                refresh_token="dev-refresh-token-rotated",
                expires_in=_ACCESS_TOKEN_EXPIRES_IN_SEC,
            )
        if not self._s.cognito_client_id or not self._s.aws_region:
            return self._not_implemented()
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        try:
            r = c.initiate_auth(
                ClientId=self._s.cognito_client_id,
                AuthFlow="REFRESH_TOKEN_AUTH",
                AuthParameters={"REFRESH_TOKEN": body.refresh_token},
            )
        except ClientError as e:
            err = e.response.get("Error", {}) if e.response else {}
            if str(err.get("Code", "")) in ("NotAuthorizedException", "InvalidTokenException"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired refresh token",
                ) from e
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Refresh failed")),
            ) from e
        return self._auth_result_to_tokens(r, fallback_refresh=body.refresh_token)

    def forgot_password(self, body: ForgotPasswordRequest) -> None:
        if self._s.auth_mode == AuthMode.DEV:
            return
        if not self._s.cognito_client_id or not self._s.aws_region:
            return self._not_implemented()
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        try:
            c.forgot_password(  # type: ignore[attr-defined]
                ClientId=self._s.cognito_client_id,
                Username=body.email,
            )
        except ClientError as e:
            err = e.response.get("Error", {}) if e.response else {}
            code = str(err.get("Code", ""))
            if code == "UserNotFoundException":
                # Do not reveal whether the email is registered
                return
            if code == "InvalidParameterException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(err.get("Message", "Invalid email")),
                ) from e
            if code == "LimitExceededException":
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many attempts. Try again later.",
                ) from e
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Request failed")),
            ) from e

    def confirm_forgot_password(self, body: ConfirmForgotPasswordRequest) -> None:
        if self._s.auth_mode == AuthMode.DEV:
            return
        if not self._s.cognito_client_id or not self._s.aws_region:
            return self._not_implemented()
        if not body.new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="New password is required"
            )
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        try:
            c.confirm_forgot_password(  # type: ignore[attr-defined]
                ClientId=self._s.cognito_client_id,
                Username=body.email,
                ConfirmationCode=body.confirmation_code,
                Password=body.new_password,
            )
        except ClientError as e:
            err = e.response.get("Error", {}) if e.response else {}
            code = str(err.get("Code", ""))
            if code == "CodeMismatchException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid or expired verification code",
                ) from e
            if code == "ExpiredCodeException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Verification code expired. Request a new one.",
                ) from e
            if code == "InvalidPasswordException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(err.get("Message", "Invalid new password")),
                ) from e
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Could not reset password")),
            ) from e

    def change_password(
        self,
        access_token: str,
        body: ChangePasswordRequest,
    ) -> None:
        if self._s.auth_mode == AuthMode.DEV:
            return
        if not self._s.aws_region:
            return self._not_implemented()
        if not body.new_password or not body.current_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current and new password are required",
            )
        c = boto3.client("cognito-idp", region_name=self._s.aws_region)
        try:
            c.change_password(  # type: ignore[attr-defined]
                AccessToken=access_token,
                PreviousPassword=body.current_password,
                ProposedPassword=body.new_password,
            )
        except ClientError as e:
            err = e.response.get("Error", {}) if e.response else {}
            code = str(err.get("Code", ""))
            if code == "NotAuthorizedException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Current password is incorrect or session expired; sign in again",
                ) from e
            if code == "InvalidPasswordException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(
                        err.get("Message", "New password does not meet the account policy")
                    ),
                ) from e
            if code == "InvalidParameterException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(err.get("Message", "Invalid new password")),
                ) from e
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err.get("Message", "Could not change password")),
            ) from e

    @staticmethod
    def _auth_result_to_tokens(
        r: object,
        *,
        fallback_refresh: str,
    ) -> TokenResponse:
        d = r if isinstance(r, dict) else {}
        ar = d.get("AuthenticationResult") or {}
        if not isinstance(ar, dict):
            msg = "Missing AuthenticationResult from Cognito"
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=msg,
            )
        at = str(ar.get("AccessToken", ""))
        it = str(ar.get("IdToken", ""))
        rt = str(ar.get("RefreshToken", fallback_refresh or ""))
        ex = int(ar.get("ExpiresIn", _ACCESS_TOKEN_EXPIRES_IN_SEC) or _ACCESS_TOKEN_EXPIRES_IN_SEC)
        if not at:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail="Missing access token from Cognito"
            )
        return TokenResponse(
            access_token=at,
            id_token=it,
            refresh_token=rt,
            expires_in=ex,
        )

    def _not_implemented(self) -> NoReturn:
        msg = (
            "Cognito not configured. Set TIME4PADEL_COGNITO_CLIENT_ID, TIME4PADEL_AWS_REGION, "
            "or use TIME4PADEL_AUTH_MODE=dev for local development."
        )
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=msg)
