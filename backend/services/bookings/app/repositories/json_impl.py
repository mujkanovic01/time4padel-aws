import time
import uuid
from pathlib import Path
from typing import Any, cast

from fastapi import status

from app.domain.slots import ExistingBlock, OpenHours, build_slot_items, range_is_free
from app.schemas import CreateReservationRequest, PublicMatchResponse, SlotItem
from app.settings import BookingsSettings
from time4padel_shared.errors import AppError, AppErrorCode
from time4padel_shared.persistence import persist_if_enabled, read_json_file


def _vkey(venue_id: str, court_id: str, day_offset: int) -> str:
    return f"{venue_id}:{court_id}:{day_offset}"


class JsonBookingStore:
    """In-memory + optional JSON file persistence for all booking mock data."""

    def __init__(self, settings: BookingsSettings, root: Path) -> None:
        self._s = settings
        self._root = root
        self._vpath = root / "venues.json"
        self._epath = root / "existing_reservations.json"
        self._ppath = root / "public_matches.json"
        self._rpath = root / "reservations.json"

        venues_raw: list[dict[str, Any]] = cast("list[dict[str, Any]]", read_json_file(self._vpath))
        self._venues: list[dict[str, Any]] = venues_raw

        ext = read_json_file(self._epath)
        if not isinstance(ext, dict):
            self._existing: dict[str, list[dict[str, Any]]] = {}
        else:
            self._existing = {str(k): list(v) for k, v in ext.items() if isinstance(v, list)}

        pm = read_json_file(self._ppath)
        if not isinstance(pm, list):
            self._public: list[dict[str, Any]] = []
        else:
            self._public = [cast("dict[str, Any]", x) for x in pm if isinstance(x, dict)]

        ur = read_json_file(self._rpath)
        if not isinstance(ur, dict) or "items" not in ur:
            self._res_items: list[dict[str, Any]] = []
        else:
            self._res_items = [
                cast("dict[str, Any]", x) for x in ur.get("items", []) if isinstance(x, dict)
            ]

    def get_venue(self, venue_id: str) -> dict[str, Any] | None:
        for v in self._venues:
            if str(v.get("id")) == venue_id:
                return v
        return None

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
        raw: list[dict[str, Any]] = [dict(b) for b in self._existing.get(k, [])]
        for m in self._public:
            if (
                str(m.get("venueId")) == venue_id
                and str(m.get("courtId")) == court_id
                and int(m.get("dayOffset", 0) or 0) == day_offset
            ):
                start = float(m.get("start", 0))
                dur = int(m.get("durationMin", 0) or 0)
                if dur <= 0:
                    continue
                if any(
                    float(b.get("start", -1)) == start
                    and int(b.get("durationMin", -1) or -1) == dur
                    for b in raw
                ):
                    continue
                raw.append({"start": start, "durationMin": dur, "by": "Public"})
        return [
            ExistingBlock(
                start=float(b.get("start", 0)),
                durationMin=int(b.get("durationMin", 0)),
                by=str(b.get("by", "")),
            )
            for b in raw
        ]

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
        self._existing.setdefault(k, []).append(
            {"start": start, "durationMin": duration_min, "by": by_kind},
        )
        self._save_existing()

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

    def list_public_matches(
        self,
        day_offset: int | None,
        venue_id: str | None,
        min_rank: str | None,
        max_rank: str | None,
        player_in: str | None = None,
    ) -> list[dict[str, Any]]:
        out = list(self._public)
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
        for m in self._public:
            if str(m.get("id")) == match_id:
                return m
        return None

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
        self._res_items.append(rec)
        self.add_existing_block(
            body.venueId,
            body.courtId,
            body.dayOffset,
            body.start,
            body.durationMin,
            by_kind,
        )
        if body.visibility == "public":
            mrec = {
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
            self._public.append(mrec)
        self._save_res()
        if body.visibility == "public":
            self._save_public()
        return rec

    def list_my_reservations(self, sub: str) -> list[dict[str, Any]]:
        return [
            r for r in self._res_items if str(r.get("user_id")) == sub or str(r.get("host")) == sub
        ]

    def get_reservation(self, rid: str) -> dict[str, Any] | None:
        for r in self._res_items:
            if str(r.get("id")) == rid:
                return r
        return None

    def delete_reservation(self, sub: str, rid: str) -> bool:
        r = self.get_reservation(rid)
        if not r:
            return False
        if str(r.get("user_id")) != sub and str(r.get("host")) != sub:
            return False
        self._res_items[:] = [x for x in self._res_items if str(x.get("id")) != rid]
        # public match removal if same id
        self._public[:] = [m for m in self._public if str(m.get("id")) != rid]
        # recompute existing: naive — remove only our block (match by start+court+day)
        k = _vkey(
            str(r.get("venueId", "")),
            str(r.get("courtId", "")),
            int(r.get("dayOffset", 0) or 0),
        )
        if k in self._existing:
            self._existing[k] = [
                b
                for b in self._existing[k]
                if not (
                    float(b.get("start", -1)) == float(r.get("start", 0))
                    and int(b.get("durationMin", 0)) == int(r.get("durationMin", 0) or 0)
                )
            ]
        self._save_res()
        self._save_public()
        self._save_existing()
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
        self._save_res()
        if match:
            match["players"] = list(players)
            self._save_public()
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
        self._save_res()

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
        self._save_public()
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
        self._save_public()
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

    def _save_existing(self) -> None:
        persist_if_enabled(
            self._epath,
            {k: v for k, v in self._existing.items()},
            persisting=self._s.json_persist,
        )

    def _save_public(self) -> None:
        persist_if_enabled(self._ppath, self._public, persisting=self._s.json_persist)

    def _save_res(self) -> None:
        persist_if_enabled(
            self._rpath,
            {"items": self._res_items},
            persisting=self._s.json_persist,
        )
