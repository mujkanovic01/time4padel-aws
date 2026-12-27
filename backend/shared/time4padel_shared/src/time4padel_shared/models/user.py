from pydantic import Field

from time4padel_shared.models.base import ApiModel


class CurrentUser(ApiModel):
    """Identity extracted from a verified JWT or dev headers."""

    sub: str
    email: str | None = None
    cognito_username: str | None = None
    groups: list[str] = Field(default_factory=list)
