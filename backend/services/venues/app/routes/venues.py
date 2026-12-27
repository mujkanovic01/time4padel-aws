from fastapi import APIRouter, Depends

from app.dependencies import get_venue_service
from app.schemas import CourtItem, VenueResponse
from app.services.venue_service import VenueService

router = APIRouter(prefix="/venues", tags=["venues"])


@router.get("", response_model=list[VenueResponse])
def list_venues(svc: VenueService = Depends(get_venue_service)) -> list[VenueResponse]:
    return svc.list_venues()


@router.get("/{venue_id}/courts/{court_id}", response_model=CourtItem)
def get_court(
    venue_id: str,
    court_id: str,
    svc: VenueService = Depends(get_venue_service),
) -> CourtItem:
    return svc.get_court(venue_id, court_id)


@router.get("/{venue_id}/courts", response_model=list[CourtItem])
def list_courts(
    venue_id: str,
    svc: VenueService = Depends(get_venue_service),
) -> list[CourtItem]:
    return svc.list_courts(venue_id)


@router.get("/{venue_id}", response_model=VenueResponse)
def get_venue(
    venue_id: str,
    svc: VenueService = Depends(get_venue_service),
) -> VenueResponse:
    return svc.get_venue(venue_id)
