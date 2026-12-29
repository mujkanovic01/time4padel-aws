from datetime import date

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_booking_service, get_current_user
from app.schemas import PublicMatchResponse
from app.services.booking_service import BookingService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=list[PublicMatchResponse])
def list_matches(
    day: date | None = Query(default=None, alias="date", description="YYYY-MM-DD"),
    venue_id: str | None = Query(default=None, alias="venueId"),
    min_rank: str | None = Query(default=None, alias="minRank"),
    max_rank: str | None = Query(default=None, alias="maxRank"),
    player_in: str | None = Query(
        default=None,
        description="List matches that include this player id, past ones too",
        alias="playerIn",
    ),
    _user: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> list[PublicMatchResponse]:
    return svc.list_matches(
        day=day.isoformat() if day else None,
        venue_id=venue_id,
        min_rank=min_rank,
        max_rank=max_rank,
        player_in=player_in,
    )


@router.post("/{match_id}/join", response_model=PublicMatchResponse)
def join_match(
    match_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> PublicMatchResponse:
    return svc.join(current, match_id)


@router.post("/{match_id}/leave", response_model=PublicMatchResponse)
def leave_match(
    match_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> PublicMatchResponse:
    return svc.leave(current, match_id)


@router.get("/{match_id}", response_model=PublicMatchResponse)
def get_match(
    match_id: str,
    _user: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> PublicMatchResponse:
    return svc.get_match(match_id)
