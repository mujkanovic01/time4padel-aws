from __future__ import annotations

import os
from functools import lru_cache
from typing import Protocol, runtime_checkable

from app.repositories.json_impl import (
    JsonFriendsRepository,
    JsonRanksRepository,
    JsonUserRepository,
)
from app.services import AuthService, UserService
from app.settings import UsersSettings, get_settings, mock_data_dir
from time4padel_shared.auth import make_get_current_user


@runtime_checkable
class RanksRepository(Protocol):
    def list_ranks(self) -> list[dict[str, object]]: ...


def _use_dynamodb() -> bool:
    return os.environ.get("T4P_PERSISTENCE", "").lower() == "dynamodb"


# Bound once per process: Cognito + dev user resolution
get_current_user = make_get_current_user(get_settings())


@lru_cache
def get_auth_service() -> AuthService:
    return AuthService(get_settings())


@lru_cache
def get_user_service() -> UserService:
    s: UsersSettings = get_settings()
    if _use_dynamodb():
        from app.repositories.dynamo_impl import (
            DynamoFriendsRepository,
            DynamoUserRepository,
        )

        return UserService(
            DynamoUserRepository(s),
            DynamoFriendsRepository(s),
        )
    root = mock_data_dir()
    return UserService(
        JsonUserRepository(s, root),
        JsonFriendsRepository(s, root),
    )


@lru_cache
def get_ranks_repo() -> RanksRepository:
    s = get_settings()
    if _use_dynamodb():
        from app.repositories.dynamo_impl import DynamoRanksRepository

        return DynamoRanksRepository(s)
    return JsonRanksRepository(s, mock_data_dir())
