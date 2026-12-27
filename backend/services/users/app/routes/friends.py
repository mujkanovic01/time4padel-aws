from fastapi import APIRouter, Depends, status

from app.dependencies import get_current_user, get_user_service
from app.schemas import UserPublicResponse
from app.services.user_service import UserService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/friends", tags=["friends"])


@router.get("", response_model=list[UserPublicResponse])
def list_friends(
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> list[UserPublicResponse]:
    return svc.list_friends(current)


@router.post("/{friend_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_friend(
    friend_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> None:
    svc.add_friend(current, friend_id)


@router.delete("/{friend_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_friend(
    friend_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> None:
    svc.remove_friend(current, friend_id)
