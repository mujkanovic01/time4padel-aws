from pydantic import Field

from time4padel_shared.models.base import ApiModel


class SlotItem(ApiModel):
    h: float
    end: float
    state: str


class CreateReservationRequest(ApiModel):
    venueId: str
    courtId: str
    dayOffset: int
    start: float
    durationMin: int
    visibility: str
    minRank: str | None = None
    maxRank: str | None = None
    invited: list[str] = Field(default_factory=list)
    note: str = ""
    price: int


class ReservationResponse(ApiModel):
    id: str
    user_id: str
    host: str
    venueId: str
    courtId: str
    dayOffset: int
    start: float
    durationMin: int
    visibility: str
    minRank: str | None = None
    maxRank: str | None = None
    invited: list[str]
    note: str
    price: int
    players: list[str]


class AddInvitedToReservationRequest(ApiModel):
    addInvited: list[str] = Field(default_factory=list)


class PublicMatchResponse(ApiModel):
    id: str
    venueId: str
    courtId: str
    dayOffset: int
    start: float
    durationMin: int
    host: str
    players: list[str]
    minRank: str
    maxRank: str
    note: str = ""
