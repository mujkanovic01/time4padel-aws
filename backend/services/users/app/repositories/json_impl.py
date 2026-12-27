from pathlib import Path
from typing import Any, cast

from app.models import UserProfileRecord
from app.settings import UsersSettings
from time4padel_shared.persistence import persist_if_enabled, read_json_file


class JsonUserRepository:
    def __init__(self, settings: UsersSettings, root: Path) -> None:
        self._s = settings
        self._path = root / "users.json"
        raw_any: Any = read_json_file(self._path)
        raw = cast("dict[str, Any]", raw_any) if isinstance(raw_any, dict) else {}
        pr = raw.get("profiles", {})
        self._profiles = {
            str(k): cast("dict[str, object]", v)
            for k, v in (pr if isinstance(pr, dict) else {}).items()
            if isinstance(v, dict)
        }

    def _save(self) -> None:
        persist_if_enabled(
            self._path,
            {"profiles": self._profiles},
            persisting=self._s.json_persist,
        )

    def get_profile(self, sub: str) -> UserProfileRecord | None:
        data = self._profiles.get(sub)
        if not data:
            return None
        return UserProfileRecord.model_validate(data)

    def upsert_profile(self, sub: str, data: UserProfileRecord) -> UserProfileRecord:
        self._profiles[sub] = data.model_dump()
        self._save()
        return data

    def list_public_ids(self) -> list[str]:
        return [k for k in self._profiles if k not in (None, "")]

    def all_profiles(self) -> list[UserProfileRecord]:
        return [UserProfileRecord.model_validate(d) for d in self._profiles.values() if d]


class JsonFriendsRepository:
    def __init__(self, settings: UsersSettings, root: Path) -> None:
        self._s = settings
        self._path = root / "friends.json"
        raw_any: Any = read_json_file(self._path)
        raw = cast("dict[str, Any]", raw_any) if isinstance(raw_any, dict) else {}
        bu = raw.get("by_user", {})
        by_user: dict[str, list[str]] = bu if isinstance(bu, dict) else {}
        out: dict[str, list[str]] = {}
        for k, v in by_user.items():
            if isinstance(v, list):
                out[str(k)] = [str(x) for x in v]
        self._by = out

    def _save(self) -> None:
        persist_if_enabled(
            self._path,
            {"by_user": self._by},
            persisting=self._s.json_persist,
        )

    def list_friends(self, sub: str) -> list[str]:
        return list(self._by.get(sub, []))

    def add_friend(self, sub: str, friend_id: str) -> None:
        cur = self._by.setdefault(sub, [])
        if friend_id not in cur:
            cur.append(friend_id)
        self._save()

    def remove_friend(self, sub: str, friend_id: str) -> None:
        cur = self._by.get(sub, [])
        self._by[sub] = [x for x in cur if x != friend_id]
        self._save()


class JsonRanksRepository:
    def __init__(self, _settings: UsersSettings, root: Path) -> None:
        self._path = root / "ranks.json"
        rr: Any = read_json_file(self._path)
        self._ranks: list[dict[str, object]] = [
            cast("dict[str, object]", x) for x in rr if isinstance(x, dict)
        ] if isinstance(rr, list) else []

    def list_ranks(self) -> list[dict[str, object]]:
        return self._ranks
