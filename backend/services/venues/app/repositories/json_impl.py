from pathlib import Path
from typing import Any, cast

from app.s3_heroes import presign_venue_hero_get
from app.schemas import CourtItem, OpenHours, VenueResponse
from app.settings import VenuesSettings
from time4padel_shared.persistence import read_json_file


class JsonVenueRepository:
    def __init__(self, _settings: VenuesSettings, root: Path) -> None:
        self._path = root / "venues.json"
        raw_any: Any = read_json_file(self._path)
        raw: list[object] = cast("list[object]", raw_any) if isinstance(raw_any, list) else []
        self._venues: list[VenueResponse] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            d = dict(item)
            d["openHours"] = OpenHours.model_validate(d.get("openHours", {}))
            d["courtList"] = [CourtItem.model_validate(c) for c in d.get("courtList", [])]
            hk = d.get("heroS3Key")
            if isinstance(hk, str) and hk:
                d["heroUrl"] = presign_venue_hero_get(hk)
            else:
                d["heroUrl"] = None
            # prices keys are strings in JSON
            self._venues.append(VenueResponse.model_validate(d))

    def list_all(self) -> list[VenueResponse]:
        return self._venues

    def get(self, venue_id: str) -> VenueResponse | None:
        for v in self._venues:
            if v.id == venue_id:
                return v
        return None
