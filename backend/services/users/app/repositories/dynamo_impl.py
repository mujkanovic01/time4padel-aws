"""DynamoDB-backed repositories (AWS)."""

from __future__ import annotations

import os
from typing import Any, cast

import boto3
from boto3.dynamodb.conditions import Key

from app.models import UserProfileRecord
from app.settings import UsersSettings


class DynamoUserRepository:
    def __init__(self, _settings: UsersSettings) -> None:
        self._t = boto3.resource("dynamodb").Table(os.environ["DYNAMODB_PROFILES_TABLE"])

    def get_profile(self, sub: str) -> UserProfileRecord | None:
        r = self._t.get_item(Key={"userId": sub})
        it = r.get("Item")
        if not it:
            return None
        prof = it.get("profile")
        if not isinstance(prof, dict):
            return None
        return UserProfileRecord.model_validate(cast("dict[str, Any]", prof))

    def upsert_profile(self, sub: str, data: UserProfileRecord) -> UserProfileRecord:
        payload = data.model_dump()
        self._t.put_item(Item={"userId": sub, "profile": payload})
        return data

    def list_public_ids(self) -> list[str]:
        r = self._t.scan(ProjectionExpression="userId")
        return [str(i["userId"]) for i in r.get("Items", []) if i.get("userId")]

    def all_profiles(self) -> list[UserProfileRecord]:
        r = self._t.scan(ProjectionExpression="profile")
        out: list[UserProfileRecord] = []
        for it in r.get("Items", []):
            p = it.get("profile")
            if isinstance(p, dict):
                out.append(UserProfileRecord.model_validate(cast("dict[str, Any]", p)))
        return out


class DynamoFriendsRepository:
    def __init__(self, _settings: UsersSettings) -> None:
        self._t = boto3.resource("dynamodb").Table(os.environ["DYNAMODB_FRIENDS_TABLE"])

    def list_friends(self, sub: str) -> list[str]:
        r = self._t.query(
            KeyConditionExpression=Key("userId").eq(sub),
            ProjectionExpression="friendId",
        )
        return [str(i["friendId"]) for i in r.get("Items", []) if i.get("friendId")]

    def add_friend(self, sub: str, friend_id: str) -> None:
        self._t.put_item(Item={"userId": sub, "friendId": friend_id})

    def remove_friend(self, sub: str, friend_id: str) -> None:
        self._t.delete_item(Key={"userId": sub, "friendId": friend_id})


class DynamoRanksRepository:
    def __init__(self, _settings: UsersSettings) -> None:
        self._t = boto3.resource("dynamodb").Table(os.environ["DYNAMODB_RANKS_TABLE"])
        self._id = "CONFIG"

    def list_ranks(self) -> list[dict[str, object]]:
        r = self._t.get_item(Key={"id": self._id}, ProjectionExpression="ranks")
        it = r.get("Item")
        if not it or "ranks" not in it:
            return []
        rr = it["ranks"]
        if not isinstance(rr, list):
            return []
        return [cast("dict[str, object]", x) for x in rr if isinstance(x, dict)]
