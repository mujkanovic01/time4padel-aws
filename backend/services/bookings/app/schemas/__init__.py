from collections.abc import Mapping
from datetime import date as Date
from typing import Any, Literal, Self

from pydantic import Field

from time4padel_shared import clock
from time4padel_shared.models.base import ApiModel


def _days_from_today(day: str) -> int:
    return (Date.fromisoformat(day) - clock.today()).days


class SlotItem(ApiModel):
    h: float
    end: float
    state: str


class CreateReservationRequest(ApiModel):
    venueId: str
    courtId: str
    date: Date | None = None
    dayOffset: int | None = Field(default=None, description="Days from today; `date` is preferred")
    start: float
    durationMin: int
    visibility: Literal["private", "public"]
    minRank: str | None = None
    maxRank: str | None = None
    invited: list[str] = Field(default_factory=list)
    note: str = ""
    price: int | None = Field(default=None, description="Ignored: the venue's price is used")


class ReservationResponse(ApiModel):
    id: str
    user_id: str
    host: str
    venueId: str
    courtId: str
    date: str
    dayOffset: int
    start: float
    durationMin: int
    visibility: str
    minRank: str | None = None
    maxRank: str | None = None
    invited: list[str]
    note: str
    price: int
    players: list[str]

    @classmethod
    def from_record(cls, r: Mapping[str, Any]) -> Self:
        day = str(r["date"])
        return cls(
            id=str(r["id"]),
            user_id=str(r.get("user_id", "")),
            host=str(r.get("host", "")),
            venueId=str(r.get("venueId", "")),
            courtId=str(r.get("courtId", "")),
            date=day,
            dayOffset=_days_from_today(day),
            start=float(r.get("start", 0) or 0),
            durationMin=int(r.get("durationMin", 0) or 0),
            visibility=str(r.get("visibility", "private")),
            minRank=None if r.get("minRank") is None else str(r["minRank"]),
            maxRank=None if r.get("maxRank") is None else str(r["maxRank"]),
            invited=[str(x) for x in r.get("invited") or []],
            note=str(r.get("note", "")),
            price=int(r.get("price", 0) or 0),
            players=[str(x) for x in r.get("players") or []],
        )


class AddInvitedToReservationRequest(ApiModel):
    addInvited: list[str] = Field(default_factory=list)


class PublicMatchResponse(ApiModel):
    id: str
    venueId: str
    courtId: str
    date: str
    dayOffset: int
    start: float
    durationMin: int
    host: str
    players: list[str]
    minRank: str
    maxRank: str
    note: str = ""

    @classmethod
    def from_record(cls, r: Mapping[str, Any]) -> Self:
        day = str(r["date"])
        return cls(
            id=str(r["id"]),
            venueId=str(r.get("venueId", "")),
            courtId=str(r.get("courtId", "")),
            date=day,
            dayOffset=_days_from_today(day),
            start=float(r.get("start", 0) or 0),
            durationMin=int(r.get("durationMin", 0) or 0),
            host=str(r.get("host", "")),
            players=[str(x) for x in r.get("players") or []],
            minRank=str(r.get("minRank", "3.0")),
            maxRank=str(r.get("maxRank", "4.0")),
            note=str(r.get("note", "")),
        )
