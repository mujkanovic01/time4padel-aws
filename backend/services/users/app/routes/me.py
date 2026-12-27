from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_current_user, get_user_service
from app.s3_avatars import presign_avatar_put
from app.schemas import AvatarPresignRequest, AvatarPresignResponse, PatchMeRequest, UserMeResponse
from app.services.user_service import UserService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserMeResponse)
def get_me(
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> UserMeResponse:
    return svc.get_me(current)


@router.patch("", response_model=UserMeResponse)
def patch_me(
    body: PatchMeRequest,
    current: CurrentUser = Depends(get_current_user),
    svc: UserService = Depends(get_user_service),
) -> UserMeResponse:
    return svc.patch_me(current, body)


@router.post("/avatar/presign", response_model=AvatarPresignResponse)
def post_avatar_presign(
    body: AvatarPresignRequest,
    current: CurrentUser = Depends(get_current_user),
) -> AvatarPresignResponse:
    out = presign_avatar_put(sub=current.sub, content_type=body.contentType)
    if not out:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="S3 media bucket not configured (T4P_MEDIA_BUCKET).",
        )
    upload_url, key, bucket = out
    return AvatarPresignResponse(uploadUrl=upload_url, key=key, bucket=bucket)
