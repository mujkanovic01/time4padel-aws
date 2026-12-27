"""DynamoDB-backed venue list (AWS)."""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any, cast

import boto3

from app.s3_heroes import presign_venue_hero_get
from app.schemas import CourtItem, OpenHours, VenueResponse
from app.settings import VenuesSettings


def _plain(obj: object) -> object:
    if isinstance(obj, list):
        return [_plain(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return float(obj) if obj % 1 else int(obj)
    return obj


class DynamoVenueRepository:
    def __init__(self, _settings: VenuesSettings) -> None:
        self._t = boto3.resource("dynamodb").Table(os.environ["DYNAMODB_VENUES_TABLE"])

    def _scan_all(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {}
        while True:
            r = self._t.scan(**kwargs)
            for it in r.get("Items", []):
                items.append(cast("dict[str, Any]", _plain(it)))
            lek = r.get("LastEvaluatedKey")
            if not lek:
                break
            kwargs["ExclusiveStartKey"] = lek
        return items

    def _to_response(self, raw: dict[str, Any]) -> VenueResponse:
        d = {k: v for k, v in raw.items() if k != "venueId"}
        if "id" not in d:
            vid = raw.get("venueId")
            if vid is not None:
                d["id"] = str(vid)
        d["openHours"] = OpenHours.model_validate(d.get("openHours", {}))
        courts_raw = d.get("courtList", [])
        d["courtList"] = [
            CourtItem.model_validate(c) for c in courts_raw if isinstance(c, dict)
        ]
        hero_key = d.get("heroS3Key")
        if isinstance(hero_key, str) and hero_key:
            d["heroUrl"] = presign_venue_hero_get(hero_key)
        else:
            d["heroUrl"] = None
        return VenueResponse.model_validate(d)

    def list_all(self) -> list[VenueResponse]:
        return [self._to_response(x) for x in self._scan_all()]

    def get(self, venue_id: str) -> VenueResponse | None:
        r = self._t.get_item(Key={"venueId": venue_id})
        it = r.get("Item")
        if not it:
            return None
        return self._to_response(cast("dict[str, Any]", _plain(it)))
