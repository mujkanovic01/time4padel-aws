from fastapi import HTTPException, status

from app.models import UserProfileRecord
from app.repositories.user_repository import FriendsRepository, UserRepository
from app.s3_avatars import presign_get_object
from app.schemas import PatchMeRequest, UserMeResponse, UserPublicResponse
from time4padel_shared.models.user import CurrentUser


class UserService:
    def __init__(self, users: UserRepository, friends: FriendsRepository) -> None:
        self._u = users
        self._f = friends

    def get_me(self, current: CurrentUser) -> UserMeResponse:
        p = self._u.get_profile(current.sub)
        if not p:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
        return self._as_me(p)

    @staticmethod
    def _as_me(p: UserProfileRecord) -> UserMeResponse:
        d = p.model_dump()
        d["avatarUrl"] = presign_get_object(p.avatarS3Key) if p.avatarS3Key else None
        return UserMeResponse.model_validate(d)

    def patch_me(self, current: CurrentUser, body: PatchMeRequest) -> UserMeResponse:
        p = self._u.get_profile(current.sub)
        if not p:
            p = UserProfileRecord(
                id=current.sub,
                name=current.sub,
                nick=current.sub,
                rank="3.0",
                avatar=current.sub[:1].upper(),
                email=current.email,
            )
        d = p.model_dump()
        # Apply every key present in the request, including None (e.g. clear avatarS3Key).
        patch = body.model_dump(exclude_unset=True)
        for k, v in patch.items():
            d[k] = v
        fn = d.get("firstName")
        ln = d.get("lastName")
        if "firstName" in patch or "lastName" in patch:
            parts = f"{fn or ''} {ln or ''}".strip()
            d["name"] = parts or d.get("name", current.sub)
        nn = d.get("nickname")
        if "nickname" in patch and nn is not None and str(nn).strip():
            d["nick"] = str(nn).strip()
        updated = UserProfileRecord.model_validate(d)
        self._u.upsert_profile(current.sub, updated)
        return self._as_me(updated)

    def get_public(self, user_id: str) -> UserPublicResponse:
        p = self._u.get_profile(user_id)
        if not p:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return self._as_public(p)

    @staticmethod
    def _as_public(p: UserProfileRecord) -> UserPublicResponse:
        return UserPublicResponse(
            id=p.id,
            name=p.name,
            nick=p.nick,
            rank=p.rank,
            avatar=p.avatar,
            avatarUrl=presign_get_object(p.avatarS3Key) if p.avatarS3Key else None,
        )

    def list_by_ids(self, ids: list[str]) -> list[UserPublicResponse]:
        out: list[UserPublicResponse] = []
        for uid in ids:
            p = self._u.get_profile(uid)
            if p:
                out.append(self._as_public(p))
        return out

    def list_all_public(self) -> list[UserPublicResponse]:
        return [self._as_public(p) for p in self._u.all_profiles()]

    def list_friends(self, current: CurrentUser) -> list[UserPublicResponse]:
        fids = self._f.list_friends(current.sub)
        return self.list_by_ids(fids)

    def add_friend(self, current: CurrentUser, friend_id: str) -> None:
        if not self._u.get_profile(friend_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Friend not found")
        if friend_id == current.sub:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot add self as friend",
            )
        self._f.add_friend(current.sub, friend_id)

    def remove_friend(self, current: CurrentUser, friend_id: str) -> None:
        self._f.remove_friend(current.sub, friend_id)
