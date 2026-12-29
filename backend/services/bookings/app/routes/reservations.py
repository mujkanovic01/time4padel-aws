from fastapi import APIRouter, Depends, status

from app.dependencies import get_booking_service, get_current_user
from app.schemas import (
    AddInvitedToReservationRequest,
    CreateReservationRequest,
    ReservationResponse,
)
from app.services.booking_service import BookingService
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", response_model=ReservationResponse, status_code=status.HTTP_201_CREATED)
def post_reservation(
    body: CreateReservationRequest,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> ReservationResponse:
    return svc.create_res(current, body)


@router.get("/me", response_model=list[ReservationResponse])
def list_mine(
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> list[ReservationResponse]:
    return svc.list_mine(current)


@router.delete(
    "/{reservation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_reservation(
    reservation_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> None:
    svc.delete_res(current, reservation_id)


@router.post(
    "/{reservation_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
)
def leave_reservation(
    reservation_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> None:
    svc.leave_res(current, reservation_id)


@router.get(
    "/{reservation_id}",
    response_model=ReservationResponse,
)
def get_reservation(
    reservation_id: str,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> ReservationResponse:
    return svc.get_res(current, reservation_id)


@router.patch(
    "/{reservation_id}",
    response_model=ReservationResponse,
)
def patch_reservation_add_invited(
    reservation_id: str,
    body: AddInvitedToReservationRequest,
    current: CurrentUser = Depends(get_current_user),
    svc: BookingService = Depends(get_booking_service),
) -> ReservationResponse:
    return svc.add_invited(current, reservation_id, body)
