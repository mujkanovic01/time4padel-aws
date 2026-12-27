from fastapi import APIRouter, Depends, Query

from app.dependencies import get_current_user, get_user_service
from app.schemas import UserPublicResponse
from app.services.user_service import UserService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserPublicResponse])
def get_users(
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
    ids: str | None = Query(
        default=None,
        description="Comma-separated user ids. Omit to list all public users (directory).",
    ),
) -> list[UserPublicResponse]:
    if not ids or not str(ids).strip():
        return svc.list_all_public()
    parts = [p.strip() for p in str(ids).split(",") if p.strip()]
    return svc.list_by_ids(parts)


@router.get("/{user_id}", response_model=UserPublicResponse)
def get_user(
    user_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> UserPublicResponse:
    return svc.get_public(user_id)
