from time4padel_shared.models.base import ApiModel


class OpenHours(ApiModel):
    open: float
    close: float


class CourtItem(ApiModel):
    id: str
    name: str
    type: str
    surface: str


class VenueResponse(ApiModel):
    id: str
    name: str
    neighborhood: str
    distance: float
    rating: float
    reviews: int
    courts: int
    indoor: int
    outdoor: int
    openHours: OpenHours
    prices: dict[str, int]
    amenities: list[str]
    address: str
    courtList: list[CourtItem]
    heroS3Key: str | None = None
    heroUrl: str | None = None
