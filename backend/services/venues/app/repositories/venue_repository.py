from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas import VenueResponse


@runtime_checkable
class VenueRepository(Protocol):
    def list_all(self) -> list[VenueResponse]: ...

    def get(self, venue_id: str) -> VenueResponse | None: ...
