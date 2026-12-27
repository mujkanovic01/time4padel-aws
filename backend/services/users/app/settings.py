from functools import lru_cache
from pathlib import Path

from pydantic import Field

from time4padel_shared.auth.cognito import CognitoSettings


class UsersSettings(CognitoSettings):
    service_name: str = "users-service"
    json_persist: bool = Field(
        default=False,
        description="If true, write mock JSON back to mock_data/ on change.",
    )
    show_internal_errors: bool = True


@lru_cache
def get_settings() -> UsersSettings:
    return UsersSettings()


def mock_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock_data"
