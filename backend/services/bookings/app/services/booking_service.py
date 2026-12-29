from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException, status

from app.repositories.booking_store import BookingStore
from app.schemas import (
    AddInvitedToReservationRequest,
    CreateReservationRequest,
    PublicMatchResponse,
    ReservationResponse,
    SlotItem,
)
from time4padel_shared import clock
from time4padel_shared.models.user import CurrentUser

MAX_DAYS_AHEAD = 30


def _bookable_day(day: date | None, day_offset: int | None) -> str:
    """The requested date, given directly or as days from today."""
    today = clock.today()
    if day is None:
        if day_offset is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a date")
        if not 0 <= day_offset <= MAX_DAYS_AHEAD:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "This date can't be booked")
        day = today + timedelta(days=day_offset)
    if not today <= day <= today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This date can't be booked")
    return day.isoformat()


def _ended(record: Mapping[str, Any]) -> bool:
    return clock.has_ended(
        str(record["date"]), float(record["start"]), int(record["durationMin"])
    )


def _require_not_ended(record: Mapping[str, Any] | None) -> None:
    if record and _ended(record):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This match is already over")


class BookingService:
    def __init__(self, store: BookingStore) -> None:
        self._s = store

    def get_slots(
        self,
        venue_id: str,
        court_id: str,
        day: date | None,
        day_offset: int | None,
    ) -> list[SlotItem]:
        if not self._s.court_exists(venue_id, court_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Venue or court not found",
            )
        out = self._s.build_slots(venue_id, court_id, _bookable_day(day, day_offset))
        if out is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue not found")
        return out

    def _price(self, venue_id: str, duration_min: int) -> int:
        venue = self._s.get_venue(venue_id)
        if not venue:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown venue or court")
        price = venue["prices"].get(str(duration_min))
        if price is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "This duration can't be booked")
        return int(price)

    def create_res(
        self,
        current: CurrentUser,
        body: CreateReservationRequest,
    ) -> ReservationResponse:
        day = _bookable_day(body.date, body.dayOffset)
        price = self._price(body.venueId, body.durationMin)
        return ReservationResponse.from_record(
            self._s.create_reservation(current.sub, body, day, price)
        )

    def list_mine(self, current: CurrentUser) -> list[ReservationResponse]:
        """Bookings the player made, and private ones they were invited to."""
        return [
            ReservationResponse.from_record(d) for d in self._s.list_my_reservations(current.sub)
        ]

    def get_res(self, current: CurrentUser, rid: str) -> ReservationResponse:
        d = self._s.get_reservation(rid)
        if not d or current.sub not in (d.get("user_id"), d.get("host"), *d.get("players", [])):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reservation not found",
            )
        return ReservationResponse.from_record(d)

    def delete_res(self, current: CurrentUser, rid: str) -> None:
        ok = self._s.delete_reservation(current.sub, rid)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reservation not found",
            )

    def leave_res(self, current: CurrentUser, rid: str) -> None:
        """Turn down or leave a private booking. Public ones are left through their match."""
        d = self._s.get_reservation(rid)
        if (
            not d
            or d.get("visibility") != "private"
            or d.get("host") == current.sub
            or current.sub not in d.get("players", [])
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reservation not found",
            )
        self._s.set_reservation_players(rid, [p for p in d["players"] if p != current.sub])

    def list_matches(
        self,
        day: str | None,
        venue_id: str | None,
        min_rank: str | None,
        max_rank: str | None,
        player_in: str | None = None,
    ) -> list[PublicMatchResponse]:
        """Matches still to be played; with `player_in`, also that player's past ones."""
        raw = self._s.list_public_matches(
            day=day,
            venue_id=venue_id,
            min_rank=min_rank,
            max_rank=max_rank,
            player_in=player_in,
        )
        return [
            PublicMatchResponse.from_record(m)
            for m in raw
            if player_in is not None or not _ended(m)
        ]

    def get_match(self, match_id: str) -> PublicMatchResponse:
        m = self._s.get_public_match(match_id)
        if not m:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
        return PublicMatchResponse.from_record(m)

    def _require_rank(self, sub: str, match: Mapping[str, Any]) -> None:
        rank = self._s.get_player_rank(sub)
        if rank is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Set your rank before joining a match")
        low, high = match["minRank"], match["maxRank"]
        if not float(low) <= float(rank) <= float(high):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"This match is for ranks {low} to {high}. Your rank is {rank}.",
            )

    def join(self, current: CurrentUser, match_id: str) -> PublicMatchResponse:
        match = self._s.get_public_match(match_id)
        _require_not_ended(match)
        if match:
            self._require_rank(current.sub, match)
        return self._s.join_match(current.sub, match_id)

    def leave(self, current: CurrentUser, match_id: str) -> PublicMatchResponse:
        return self._s.leave_match(current.sub, match_id)

    def add_invited(
        self,
        current: CurrentUser,
        rid: str,
        body: AddInvitedToReservationRequest,
    ) -> ReservationResponse:
        _require_not_ended(self._s.get_reservation(rid))
        return ReservationResponse.from_record(
            self._s.add_invited_to_reservation(current.sub, rid, list(body.addInvited))
        )
