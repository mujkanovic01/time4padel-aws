import os
from functools import lru_cache

from app.repositories.json_impl import JsonVenueRepository
from app.repositories.venue_repository import VenueRepository
from app.services.venue_service import VenueService
from app.settings import get_settings, mock_data_dir


def _use_dynamodb() -> bool:
    return os.environ.get("T4P_PERSISTENCE", "").lower() == "dynamodb"


@lru_cache
def get_venue_repo() -> VenueRepository:
    s = get_settings()
    if _use_dynamodb():
        from app.repositories.dynamo_impl import DynamoVenueRepository

        return DynamoVenueRepository(s)
    return JsonVenueRepository(s, mock_data_dir())


@lru_cache
def get_venue_service() -> VenueService:
    return VenueService(get_venue_repo())
