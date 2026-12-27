"""DynamoDB-backed booking store (AWS)."""

from __future__ import annotations

import os
import time
import uuid
from decimal import Decimal
from typing import Any, cast

import boto3
from boto3.dynamodb.conditions import Key
from fastapi import status

from app.domain.slots import ExistingBlock, OpenHours, build_slot_items, range_is_free
from app.schemas import CreateReservationRequest, PublicMatchResponse, SlotItem
from app.settings import BookingsSettings
from time4padel_shared.errors import AppError, AppErrorCode


def _vkey(venue_id: str, court_id: str, day_offset: int) -> str:
    return f"{venue_id}:{court_id}:{day_offset}"


def _plain(obj: object) -> object:
    if isinstance(obj, list):
        return [_plain(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return float(obj) if obj % 1 else int(obj)
    return obj


def _ddb_write(obj: Any) -> Any:  # noqa: ANN401
    """DynamoDB item serializer: boto3 rejects Python float; use Decimal."""
    if isinstance(obj, Decimal):
        return obj
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, list):
        return [_ddb_write(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _ddb_write(v) for k, v in obj.items()}
    return obj


class DynamoBookingStore:
    def __init__(self, _settings: BookingsSettings) -> None:
        ddb = boto3.resource("dynamodb")
        self._venues = ddb.Table(os.environ["DYNAMODB_VENUES_TABLE"])
        self._res = ddb.Table(os.environ["DYNAMODB_RESERVATIONS_TABLE"])
        self._pub = ddb.Table(os.environ["DYNAMODB_PUBLIC_MATCHES_TABLE"])
        self._slot = ddb.Table(os.environ["DYNAMODB_SLOT_BLOCKS_TABLE"])

    def _get_venue_raw(self, venue_id: str) -> dict[str, Any] | None:
        r = self._venues.get_item(Key={"venueId": venue_id})
        it = r.get("Item")
        if not it:
            return None
        raw = cast("dict[str, Any]", _plain(it))
        raw.pop("venueId", None)
        if "id" not in raw:
            raw["id"] = venue_id
        return raw

    def get_venue(self, venue_id: str) -> dict[str, Any] | None:
        return self._get_venue_raw(venue_id)

    def court_exists(self, venue_id: str, court_id: str) -> bool:
        v = self.get_venue(venue_id)
        if not v:
            return False
        cl = v.get("courtList", [])
        if not isinstance(cl, list):
            return False
        return any(
            str(cast("dict[str, Any]", c).get("id")) == court_id for c in cl if isinstance(c, dict)
        )

    def get_open_hours(self, venue_id: str) -> OpenHours | None:
        v = self.get_venue(venue_id)
        if not v:
            return None
        oh = v.get("openHours")
        if not isinstance(oh, dict):
            return None
        return OpenHours(
            open=float(oh.get("open", 0)),
            close=float(oh.get("close", 0)),
        )

    def existing_key_blocks(
        self, venue_id: str, court_id: str, day_offset: int
    ) -> list[ExistingBlock]:
        k = _vkey(venue_id, court_id, day_offset)
        r = self._slot.get_item(Key={"slotKey": k})
        it = r.get("Item")
        if not it:
            return []
        raw = it.get("blocks", [])
        if not isinstance(raw, list):
            return []
        out: list[ExistingBlock] = []
        for b in raw:
            if not isinstance(b, dict):
                continue
            bb = cast("dict[str, Any]", _plain(b))
            out.append(
                ExistingBlock(
                    start=float(bb.get("start", 0)),
                    durationMin=int(bb.get("durationMin", 0) or 0),
                    by=str(bb.get("by", "")),
                )
            )
        return out

    def add_existing_block(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
        start: float,
        duration_min: int,
        by_kind: str,
    ) -> None:
        k = _vkey(venue_id, court_id, day_offset)
        r = self._slot.get_item(Key={"slotKey": k})
        it = r.get("Item")
        blocks: list[dict[str, Any]] = []
        if it and isinstance(it.get("blocks"), list):
            for x in it["blocks"]:
                if isinstance(x, dict):
                    blocks.append(cast("dict[str, Any]", _plain(x)))
        blocks.append(
            {"start": start, "durationMin": duration_min, "by": by_kind},
        )
        self._slot.put_item(Item=_ddb_write({"slotKey": k, "blocks": blocks}))

    def build_slots(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
    ) -> list[SlotItem] | None:
        oh = self.get_open_hours(venue_id)
        if not oh:
            return None
        ex = self.existing_key_blocks(venue_id, court_id, day_offset)
        return build_slot_items(oh, day_offset, ex)

    def validate_range(
        self,
        venue_id: str,
        court_id: str,
        day_offset: int,
        start: float,
        duration_min: int,
    ) -> bool:
        slots = self.build_slots(venue_id, court_id, day_offset)
        if slots is None:
            return False
        return range_is_free(slots, start, duration_min)

    def _scan_public_all(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {}
        while True:
            r = self._pub.scan(**kwargs)
            for it in r.get("Items", []):
                items.append(cast("dict[str, Any]", _plain(it)))
            lek = r.get("LastEvaluatedKey")
            if not lek:
                break
            kwargs["ExclusiveStartKey"] = lek
        return items

    def list_public_matches(
        self,
        day_offset: int | None,
        venue_id: str | None,
        min_rank: str | None,
        max_rank: str | None,
        player_in: str | None = None,
    ) -> list[dict[str, Any]]:
        out = self._scan_public_all()
        if day_offset is not None:
            out = [m for m in out if int(m.get("dayOffset", -1)) == day_offset]
        if venue_id is not None:
            out = [m for m in out if str(m.get("venueId")) == venue_id]
        if min_rank is not None or max_rank is not None:
            q_lo = float(min_rank) if min_rank is not None else 0.0
            q_hi = float(max_rank) if max_rank is not None else 10.0
            nr: list[dict[str, Any]] = []
            for m in out:
                m_lo = float(str(m.get("minRank", "0.0")))
                m_hi = float(str(m.get("maxRank", "10.0")))
                if m_hi < q_lo or m_lo > q_hi:
                    continue
                nr.append(m)
            out = nr
        if player_in is not None:
            pin = str(player_in)
            filtered: list[dict[str, Any]] = []
            for m in out:
                pl = m.get("players", [])
                if not isinstance(pl, list):
                    continue
                if pin in [str(p) for p in pl]:
                    filtered.append(m)
            out = filtered
        return out

    def get_public_match(self, match_id: str) -> dict[str, Any] | None:
        r = self._pub.get_item(Key={"id": match_id})
        it = r.get("Item")
        if not it:
            return None
        return cast("dict[str, Any]", _plain(it))

    def create_reservation(
        self,
        sub: str,
        body: CreateReservationRequest,
    ) -> dict[str, Any]:
        if not self.court_exists(body.venueId, body.courtId):
            raise AppError(
                AppErrorCode.VALIDATION,
                "Unknown venue or court",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not self.validate_range(
            body.venueId,
            body.courtId,
            body.dayOffset,
            body.start,
            body.durationMin,
        ):
            raise AppError(
                AppErrorCode.VALIDATION,
                "Selected time range is not free",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        rid = f"r{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
        by_kind = "Private" if body.visibility == "private" else "Public"
        players: list[str] = [sub, *list(body.invited)]
        rec: dict[str, Any] = {
            "id": rid,
            "user_id": sub,
            "host": sub,
            "venueId": body.venueId,
            "courtId": body.courtId,
            "dayOffset": body.dayOffset,
            "start": body.start,
            "durationMin": body.durationMin,
            "visibility": body.visibility,
            "minRank": body.minRank,
            "maxRank": body.maxRank,
            "invited": list(body.invited),
            "note": body.note,
            "price": body.price,
            "players": players,
        }
        self._res.put_item(Item=_ddb_write(rec))
        self.add_existing_block(
            body.venueId,
            body.courtId,
            body.dayOffset,
            body.start,
            body.durationMin,
            by_kind,
        )
        if body.visibility == "public":
            mrec: dict[str, Any] = {
                "id": rid,
                "venueId": body.venueId,
                "courtId": body.courtId,
                "dayOffset": body.dayOffset,
                "start": body.start,
                "durationMin": body.durationMin,
                "host": sub,
                "players": players,
                "minRank": str(body.minRank or "3.0"),
                "maxRank": str(body.maxRank or "4.0"),
                "note": body.note,
            }
            self._pub.put_item(Item=_ddb_write(mrec))
        return rec

    def list_my_reservations(self, sub: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "IndexName": "userIdIndex",
            "KeyConditionExpression": Key("user_id").eq(sub),
        }
        while True:
            r = self._res.query(**kwargs)
            for x in r.get("Items", []):
                items.append(cast("dict[str, Any]", _plain(x)))
            lek = r.get("LastEvaluatedKey")
            if not lek:
                break
            kwargs["ExclusiveStartKey"] = lek
        return items

    def get_reservation(self, rid: str) -> dict[str, Any] | None:
        r = self._res.get_item(Key={"id": rid})
        it = r.get("Item")
        if not it:
            return None
        return cast("dict[str, Any]", _plain(it))

    def delete_reservation(self, sub: str, rid: str) -> bool:
        r0 = self.get_reservation(rid)
        if not r0:
            return False
        if str(r0.get("user_id")) != sub and str(r0.get("host")) != sub:
            return False
        self._res.delete_item(Key={"id": rid})
        self._pub.delete_item(Key={"id": rid})
        k = _vkey(
            str(r0.get("venueId", "")),
            str(r0.get("courtId", "")),
            int(r0.get("dayOffset", 0) or 0),
        )
        r = self._slot.get_item(Key={"slotKey": k})
        it = r.get("Item")
        if it and isinstance(it.get("blocks"), list):
            start_f = float(r0.get("start", 0) or 0)
            dur = int(r0.get("durationMin", 0) or 0)
            new_blocks: list[dict[str, Any]] = []
            for b in it["blocks"]:
                if not isinstance(b, dict):
                    continue
                bb = cast("dict[str, Any]", _plain(b))
                same_start = float(bb.get("start", -1)) == start_f
                same_dur = int(bb.get("durationMin", 0) or 0) == dur
                if same_start and same_dur:
                    continue
                new_blocks.append(bb)
            if new_blocks:
                self._slot.put_item(
                    Item=_ddb_write({"slotKey": k, "blocks": new_blocks})
                )
            else:
                self._slot.delete_item(Key={"slotKey": k})
        return True

    def add_invited_to_reservation(self, sub: str, rid: str, add_ids: list[str]) -> dict[str, Any]:
        r0 = self.get_reservation(rid)
        if not r0:
            raise AppError(
                AppErrorCode.NOT_FOUND,
                "Reservation not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if str(r0.get("host", "")) != sub:
            raise AppError(
                AppErrorCode.FORBIDDEN,
                "Only the host can invite players",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        # Players can join a public match directly, so its own list is the one to extend.
        is_public = str(r0.get("visibility", "")) == "public"
        match = self.get_public_match(rid) if is_public else None
        raw_pl = (match or r0).get("players", [])
        players: list[str] = [str(p) for p in raw_pl] if isinstance(raw_pl, list) else []
        if len(players) >= 4:
            raise AppError(
                AppErrorCode.CONFLICT,
                "Match is full",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        raw_inv = r0.get("invited", [])
        invited: list[str] = [str(x) for x in raw_inv] if isinstance(raw_inv, list) else []
        host_s = str(r0.get("host", ""))
        seen_add: set[str] = set()
        for uid in add_ids:
            uid = str(uid)
            if uid in seen_add:
                continue
            seen_add.add(uid)
            if uid in players:
                continue
            if len(players) >= 4:
                break
            players.append(uid)
            if uid != host_s and uid not in invited:
                invited.append(uid)
        r0["players"] = players
        r0["invited"] = invited
        self._res.put_item(Item=_ddb_write(cast("dict[str, Any]", r0)))
        if match:
            match["players"] = players
            self._pub.put_item(Item=_ddb_write(match))
        return r0

    def _sync_reservation_players(self, rid: str, players: list[str]) -> None:
        """Keep the host's reservation in step after someone joins or leaves its match."""
        r0 = self.get_reservation(rid)
        if not r0:
            return
        raw_inv = r0.get("invited", [])
        invited = [str(x) for x in raw_inv] if isinstance(raw_inv, list) else []
        r0["players"] = list(players)
        r0["invited"] = [x for x in invited if x in players]
        self._res.put_item(Item=_ddb_write(r0))

    def join_match(self, sub: str, match_id: str) -> PublicMatchResponse:
        m = self.get_public_match(match_id)
        if not m:
            raise AppError(
                AppErrorCode.NOT_FOUND,
                "Match not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        raw_pl = m.get("players", [])
        players: list[str] = [str(p) for p in raw_pl] if isinstance(raw_pl, list) else []
        if sub in players:
            raise AppError(
                AppErrorCode.CONFLICT,
                "Already in match",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if len(players) >= 4:
            raise AppError(
                AppErrorCode.CONFLICT,
                "Match is full",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        players.append(sub)
        m["players"] = players
        self._pub.put_item(Item=_ddb_write(cast("dict[str, Any]", m)))
        self._sync_reservation_players(match_id, players)
        return PublicMatchResponse(
            id=str(m["id"]),
            venueId=str(m.get("venueId", "")),
            courtId=str(m.get("courtId", "")),
            dayOffset=int(m.get("dayOffset", 0) or 0),
            start=float(m.get("start", 0) or 0),
            durationMin=int(m.get("durationMin", 0) or 0),
            host=str(m.get("host", "")),
            players=players,
            minRank=str(m.get("minRank", "3.0")),
            maxRank=str(m.get("maxRank", "4.0")),
            note=str(m.get("note", "")),
        )

    def leave_match(self, sub: str, match_id: str) -> PublicMatchResponse:
        m = self.get_public_match(match_id)
        if not m:
            raise AppError(
                AppErrorCode.NOT_FOUND,
                "Match not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if str(m.get("host", "")) == sub:
            raise AppError(
                AppErrorCode.CONFLICT,
                "Host must cancel the reservation to end this match",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        raw_pl = m.get("players", [])
        players: list[str] = [str(p) for p in raw_pl] if isinstance(raw_pl, list) else []
        if sub not in players:
            raise AppError(
                AppErrorCode.CONFLICT,
                "Not in match",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        players = [p for p in players if p != sub]
        m["players"] = players
        self._pub.put_item(Item=_ddb_write(cast("dict[str, Any]", m)))
        self._sync_reservation_players(match_id, players)
        return PublicMatchResponse(
            id=str(m["id"]),
            venueId=str(m.get("venueId", "")),
            courtId=str(m.get("courtId", "")),
            dayOffset=int(m.get("dayOffset", 0) or 0),
            start=float(m.get("start", 0) or 0),
            durationMin=int(m.get("durationMin", 0) or 0),
            host=str(m.get("host", "")),
            players=players,
            minRank=str(m.get("minRank", "3.0")),
            maxRank=str(m.get("maxRank", "4.0")),
            note=str(m.get("note", "")),
        )
