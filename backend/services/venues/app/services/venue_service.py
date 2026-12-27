from fastapi import HTTPException, status

from app.repositories.venue_repository import VenueRepository
from app.schemas import CourtItem, VenueResponse


class VenueService:
    def __init__(self, repo: VenueRepository) -> None:
        self._r = repo

    def list_venues(self) -> list[VenueResponse]:
        return self._r.list_all()

    def get_venue(self, venue_id: str) -> VenueResponse:
        v = self._r.get(venue_id)
        if not v:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue not found")
        return v

    def list_courts(self, venue_id: str) -> list[CourtItem]:
        v = self.get_venue(venue_id)
        return list(v.courtList)

    def get_court(self, venue_id: str, court_id: str) -> CourtItem:
        for c in self.list_courts(venue_id):
            if c.id == court_id:
                return c
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Court not found")
