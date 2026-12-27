from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.domain.slots import ExistingBlock, OpenHours
from app.schemas import CreateReservationRequest, PublicMatchResponse, SlotItem


@runtime_checkable
class BookingStore(Protocol):
    def get_venue(self, venue_id: str) -> dict[str, Any] | None: ...

    def court_exists(self, venue_id: str, court_id: str) -> bool: ...

    def get_open_hours(self, venue_id: str) -> OpenHours | None: ...

    def existing_key_blocks(
        self, venue_id: str, court_id: str, day_offset: int
    ) -> list[ExistingBlock]: ...

    def add_existing_block(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
        start: float,
        duration_min: int,
        by_kind: str,
    ) -> None: ...

    def build_slots(
        self, venue_id: str, court_id: str, day_offset: int
    ) -> list[SlotItem] | None: ...

    def validate_range(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
        start: float,
        duration_min: int,
    ) -> bool: ...

    def list_public_matches(
        self,
        day_offset: int | None,
        venue_id: str | None,
        min_rank: str | None,
        max_rank: str | None,
        player_in: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def get_public_match(self, match_id: str) -> dict[str, Any] | None: ...

    def create_reservation(self, sub: str, body: CreateReservationRequest) -> dict[str, Any]: ...

    def list_my_reservations(self, sub: str) -> list[dict[str, Any]]: ...

    def get_reservation(self, rid: str) -> dict[str, Any] | None: ...

    def delete_reservation(self, sub: str, rid: str) -> bool: ...

    def add_invited_to_reservation(
        self, sub: str, rid: str, add_ids: list[str]
    ) -> dict[str, Any]: ...

    def join_match(self, sub: str, match_id: str) -> PublicMatchResponse: ...

    def leave_match(self, sub: str, match_id: str) -> PublicMatchResponse: ...
