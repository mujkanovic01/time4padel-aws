from datetime import date

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_booking_service, get_current_user
from app.schemas import SlotItem
from app.services.booking_service import BookingService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/venues", tags=["slots"])


@router.get(
    "/{venue_id}/courts/{court_id}/slots",
    response_model=list[SlotItem],
)
def get_slots(
    venue_id: str,
    court_id: str,
    day: date | None = Query(default=None, alias="date", description="YYYY-MM-DD"),
    day_offset: int | None = Query(
        default=None,
        description="Days from today; `date` is preferred",
        alias="dayOffset",
    ),
    _user: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> list[SlotItem]:
    return svc.get_slots(venue_id, court_id, day, day_offset)
