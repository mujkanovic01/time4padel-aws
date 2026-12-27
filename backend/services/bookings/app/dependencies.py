import os
from functools import lru_cache

from app.repositories.booking_store import BookingStore
from app.repositories.json_impl import JsonBookingStore
from app.services.booking_service import BookingService
from app.settings import get_settings, mock_data_dir
from time4padel_shared.auth import make_get_current_user

get_current_user = make_get_current_user(get_settings())


def _use_dynamodb() -> bool:
    return os.environ.get("T4P_PERSISTENCE", "").lower() == "dynamodb"


@lru_cache
def get_booking_store() -> BookingStore:
    s = get_settings()
    if _use_dynamodb():
        from app.repositories.dynamo_impl import DynamoBookingStore

        return DynamoBookingStore(s)
    return JsonBookingStore(s, mock_data_dir())


@lru_cache
def get_booking_service() -> BookingService:
    return BookingService(get_booking_store())
