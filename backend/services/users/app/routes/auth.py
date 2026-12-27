from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.dependencies import get_auth_service, get_current_user
from app.schemas import (
    AuthEmailPasswordRequest,
    ChangePasswordRequest,
    ConfirmForgotPasswordRequest,
    ForgotPasswordRequest,
    RefreshRequest,
    TokenResponse,
)
from app.services.auth_service import AuthService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])


def _bearer_access_token(request: Request) -> str:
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
    return token


@router.post("/signup", response_model=TokenResponse)
def post_signup(
    body: AuthEmailPasswordRequest,
    svc: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    return svc.signup(body)


@router.post("/signin", response_model=TokenResponse)
def post_signin(
    body: AuthEmailPasswordRequest,
    svc: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    return svc.signin(body)


@router.post("/refresh", response_model=TokenResponse)
def post_refresh(
    body: RefreshRequest,
    svc: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    return svc.refresh(body)


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
def post_forgot_password(
    body: ForgotPasswordRequest,
    svc: AuthService = Depends(get_auth_service),
) -> Response:
    svc.forgot_password(body)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/confirm-forgot-password", status_code=status.HTTP_204_NO_CONTENT)
def post_confirm_forgot_password(
    body: ConfirmForgotPasswordRequest,
    svc: AuthService = Depends(get_auth_service),
) -> Response:
    svc.confirm_forgot_password(body)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def post_change_password(
    request: Request,
    body: ChangePasswordRequest,
    _user: CurrentUser = Depends(get_current_user),
    svc: AuthService = Depends(get_auth_service),
) -> Response:
    access_token = _bearer_access_token(request)
    svc.change_password(access_token, body)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
