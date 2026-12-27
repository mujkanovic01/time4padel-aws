from functools import lru_cache
from pathlib import Path

from pydantic import Field

from time4padel_shared.auth.cognito import CognitoSettings


class BookingsSettings(CognitoSettings):
    service_name: str = "bookings-service"
    json_persist: bool = Field(
        default=False,
        description="If true, write mock JSON back to mock_data/ on change.",
    )
    show_internal_errors: bool = True


@lru_cache
def get_settings() -> BookingsSettings:
    return BookingsSettings()


def mock_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock_data"
