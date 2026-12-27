from fastapi import HTTPException, status

from app.repositories.booking_store import BookingStore
from app.schemas import (
    AddInvitedToReservationRequest,
    CreateReservationRequest,
    PublicMatchResponse,
    ReservationResponse,
    SlotItem,
)
from time4padel_shared.models.user import CurrentUser


def _as_str_list(val: object) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(p) for p in val]


def _as_res(d: object) -> ReservationResponse:
    o = d if isinstance(d, dict) else {}
    p = o.get("players", [])
    pl = [str(x) for x in p] if isinstance(p, list) else []
    return ReservationResponse(
        id=str(o.get("id", "")),
        user_id=str(o.get("user_id", "")),
        host=str(o.get("host", "")),
        venueId=str(o.get("venueId", "")),
        courtId=str(o.get("courtId", "")),
        dayOffset=int(o.get("dayOffset", 0) or 0),
        start=float(o.get("start", 0) or 0),
        durationMin=int(o.get("durationMin", 0) or 0),
        visibility=str(o.get("visibility", "private")),
        minRank=(None if o.get("minRank") is None else str(o.get("minRank"))),
        maxRank=(None if o.get("maxRank") is None else str(o.get("maxRank"))),
        invited=(
            [str(x) for x in o.get("invited", [])] if isinstance(o.get("invited"), list) else []
        ),
        note=str(o.get("note", "")),
        price=int(o.get("price", 0) or 0),
        players=pl,
    )


class BookingService:
    def __init__(self, store: BookingStore) -> None:
        self._s = store

    def get_slots(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
    ) -> list[SlotItem]:
        if not self._s.court_exists(venue_id, court_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Venue or court not found",
            )
        out = self._s.build_slots(venue_id, court_id, day_offset)
        if out is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue not found")
        return out

    def create_res(
        self,
        current: CurrentUser,
        body: CreateReservationRequest,
    ) -> ReservationResponse:
        d = self._s.create_reservation(current.sub, body)
        return _as_res(d)

    def list_mine(self, current: CurrentUser) -> list[ReservationResponse]:
        return [_as_res(d) for d in self._s.list_my_reservations(current.sub)]

    def get_res(self, current: CurrentUser, rid: str) -> ReservationResponse:
        d = self._s.get_reservation(rid)
        if not d or (str(d.get("user_id")) != current.sub and str(d.get("host")) != current.sub):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reservation not found",
            )
        return _as_res(d)

    def delete_res(self, current: CurrentUser, rid: str) -> None:
        ok = self._s.delete_reservation(current.sub, rid)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reservation not found",
            )

    def list_matches(
        self,
        day_offset: int | None,
        venue_id: str | None,
        min_rank: str | None,
        max_rank: str | None,
        player_in: str | None = None,
    ) -> list[PublicMatchResponse]:
        raw = self._s.list_public_matches(
            day_offset=day_offset,
            venue_id=venue_id,
            min_rank=min_rank,
            max_rank=max_rank,
            player_in=player_in,
        )
        return [
            PublicMatchResponse(
                id=str(m.get("id", "")),
                venueId=str(m.get("venueId", "")),
                courtId=str(m.get("courtId", "")),
                dayOffset=int(m.get("dayOffset", 0) or 0),
                start=float(m.get("start", 0) or 0),
                durationMin=int(m.get("durationMin", 0) or 0),
                host=str(m.get("host", "")),
                players=_as_str_list(m.get("players")),
                minRank=str(m.get("minRank", "3.0")),
                maxRank=str(m.get("maxRank", "4.0")),
                note=str(m.get("note", "")),
            )
            for m in raw
        ]

    def get_match(self, match_id: str) -> PublicMatchResponse:
        m = self._s.get_public_match(match_id)
        if not m:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
        return PublicMatchResponse(
            id=str(m.get("id", "")),
            venueId=str(m.get("venueId", "")),
            courtId=str(m.get("courtId", "")),
            dayOffset=int(m.get("dayOffset", 0) or 0),
            start=float(m.get("start", 0) or 0),
            durationMin=int(m.get("durationMin", 0) or 0),
            host=str(m.get("host", "")),
            players=_as_str_list(m.get("players")),
            minRank=str(m.get("minRank", "3.0")),
            maxRank=str(m.get("maxRank", "4.0")),
            note=str(m.get("note", "")),
        )

    def join(self, current: CurrentUser, match_id: str) -> PublicMatchResponse:
        return self._s.join_match(current.sub, match_id)

    def leave(self, current: CurrentUser, match_id: str) -> PublicMatchResponse:
        return self._s.leave_match(current.sub, match_id)

    def add_invited(
        self,
        current: CurrentUser,
        rid: str,
        body: AddInvitedToReservationRequest,
    ) -> ReservationResponse:
        d = self._s.add_invited_to_reservation(current.sub, rid, list(body.addInvited))
        return _as_res(d)
