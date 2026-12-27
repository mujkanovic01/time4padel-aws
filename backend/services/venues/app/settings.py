from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class VenuesSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TIME4PADEL_", extra="ignore")

    service_name: str = "venues-service"
    json_persist: bool = Field(default=False)
    show_internal_errors: bool = True


@lru_cache
def get_settings() -> VenuesSettings:
    return VenuesSettings()


def mock_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "mock_data"
