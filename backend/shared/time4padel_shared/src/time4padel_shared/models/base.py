"""Base Pydantic models for API boundaries."""

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Forbid unknown fields; normalize strings at the edge."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        str_strip_whitespace=True,
    )
