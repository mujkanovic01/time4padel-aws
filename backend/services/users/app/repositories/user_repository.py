from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models import UserProfileRecord


@runtime_checkable
class UserRepository(Protocol):
    def get_profile(self, sub: str) -> UserProfileRecord | None: ...

    def upsert_profile(self, sub: str, data: UserProfileRecord) -> UserProfileRecord: ...

    def list_public_ids(self) -> list[str]: ...

    def all_profiles(self) -> list[UserProfileRecord]: ...


@runtime_checkable
class FriendsRepository(Protocol):
    def list_friends(self, sub: str) -> list[str]: ...

    def add_friend(self, sub: str, friend_id: str) -> None: ...

    def remove_friend(self, sub: str, friend_id: str) -> None: ...
