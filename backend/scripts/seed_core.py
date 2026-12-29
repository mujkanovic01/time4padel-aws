"""Loads the sample data into DynamoDB and S3."""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import boto3

from time4padel_shared import clock

# Used only when no local file exists under venue_heroes/{id}.{ext}.
_VENUE_HERO_FALLBACK_URLS: dict[str, str] = {
    "v1": "https://images.unsplash.com/photo-1622163642998-1ea49b0e3df1?w=1600&auto=format&fit=crop",
    "v2": "https://images.unsplash.com/photo-1554068865-24cecd4e34a8?w=1600&auto=format&fit=crop",
    "v3": "https://images.unsplash.com/photo-1529768167801-9173d94c2a42?w=1600&auto=format&fit=crop",
    "v4": "https://images.unsplash.com/photo-1536313986539-dff266cf2188?w=1600&auto=format&fit=crop",
    "v5": "https://images.unsplash.com/photo-1558618666-fcd25c85cd64?w=1600&auto=format&fit=crop",
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _users_mock_dir() -> Path:
    v = (os.environ.get("T4P_SEED_USERS_MOCK_DIR") or "").strip()
    if v:
        return Path(v)
    return _repo_root() / "services" / "users" / "mock_data"


def _bookings_mock_dir() -> Path:
    v = (os.environ.get("T4P_SEED_BOOKINGS_MOCK_DIR") or "").strip()
    if v:
        return Path(v)
    return _repo_root() / "services" / "bookings" / "mock_data"


def _venue_heroes_dir() -> Path:
    v = (os.environ.get("T4P_SEED_VENUE_HEROES_DIR") or "").strip()
    if v:
        return Path(v)
    return _bookings_mock_dir() / "venue_heroes"


def _local_hero_file(heroes_dir: Path, venue_id: str) -> Path | None:
    if not heroes_dir.is_dir():
        return None
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = heroes_dir / f"{venue_id}.{ext}"
        if p.is_file():
            return p
    return None


def _slot_key(venue_id: str, court_id: str, day: str) -> str:
    return f"{venue_id}:{court_id}:{day}"


def _scan(table: Any) -> list[dict[str, Any]]:  # noqa: ANN401
    items: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {}
    while True:
        r = table.scan(**kwargs)
        items += r.get("Items", [])
        if not r.get("LastEvaluatedKey"):
            return items
        kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]


def _block(booking: dict[str, Any]) -> dict[str, Any]:
    by = "Private" if booking.get("visibility") == "private" else "Public"
    return {"start": booking["start"], "durationMin": booking["durationMin"], "by": by}


def _overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
    a_start, b_start = float(a["start"]), float(b["start"])
    a_end = a_start + float(a["durationMin"]) / 60
    b_end = b_start + float(b["durationMin"]) / 60
    return a_start < b_end and b_start < a_end


def _sample_matches() -> list[dict[str, Any]]:
    data = _load(_bookings_mock_dir() / "public_matches.json")
    return data if isinstance(data, list) else []


def _sample_id(match: dict[str, Any]) -> str:
    """Copies of sample `m1` are stored as `m1-<date>`."""
    return str(match["id"]).partition("-")[0]


def refresh_sample_matches() -> int:
    """Give every sample match a copy after today and return how many were added."""
    ddb = boto3.resource("dynamodb")
    board = ddb.Table(require_env("DYNAMODB_PUBLIC_MATCHES_TABLE"))
    slots = ddb.Table(require_env("DYNAMODB_SLOT_BLOCKS_TABLE"))
    today = clock.today().isoformat()
    stored = _scan(board)
    added = 0
    for sample in _sample_matches():
        copies = [m for m in stored if _sample_id(m) == sample["id"]]
        for m in copies:
            # A played match stays only if someone joined it, for their history.
            if m["date"] < today and m["players"] == sample["players"]:
                board.delete_item(Key={"id": m["id"]})
        if any(m["date"] > today for m in copies):
            continue

        match = clock.dated({**sample, "dayOffset": sample["dayOffset"] + 1})
        match["id"] = f"{sample['id']}-{match['date']}"
        key = {"slotKey": _slot_key(match["venueId"], match["courtId"], match["date"])}
        taken = slots.get_item(Key=key).get("Item", {}).get("blocks", [])
        if any(_overlaps(match, b) for b in taken):
            continue
        slots.update_item(
            Key=key,
            UpdateExpression="SET blocks = list_append(if_not_exists(blocks, :none), :new)",
            ExpressionAttributeValues={":none": [], ":new": [_num(_block(match))]},
        )
        board.put_item(Item=_num(match))
        added += 1
    return added


def _num(o: object) -> object:
    if isinstance(o, float):
        return Decimal(str(o))
    if isinstance(o, dict):
        return {k: _num(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_num(x) for x in o]
    return o


def _load(p: Path) -> object:
    import json

    return json.loads(p.read_text(encoding="utf-8"))


def require_env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise RuntimeError(f"Missing environment variable: {name}")
    return v


def _clear_dynamodb_table_partition_only(table: object) -> None:
    """Delete all rows (expects partition key `slotKey`)."""
    kwargs: dict[str, Any] = {}
    while True:
        r = table.scan(ProjectionExpression="slotKey", **kwargs)  # type: ignore[union-attr]
        for it in r.get("Items", []):
            sk = it.get("slotKey")
            if sk is not None:
                table.delete_item(Key={"slotKey": sk})  # type: ignore[union-attr]
        lek = r.get("LastEvaluatedKey")
        if not lek:
            break
        kwargs["ExclusiveStartKey"] = lek


def _region() -> str:
    return str(
        os.environ.get("TIME4PADEL_AWS_REGION") or os.environ.get("AWS_REGION") or "us-east-1"
    )


def _content_type_for_body(body: bytes) -> str:
    if body[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if body[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _ext_for_ct(ct: str) -> str:
    cl = ct.lower()
    if "png" in cl:
        return "png"
    if "webp" in cl:
        return "webp"
    return "jpg"


def _ext_for_suffix(path: Path) -> str:
    s = path.suffix.lower().lstrip(".")
    if s in ("jpg", "jpeg", "png", "webp"):
        return "jpg" if s == "jpeg" else s
    return "jpg"


def upload_venue_hero_images(
    venues: list[dict[str, Any]],
    *,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Upload each venue photo to S3 and store its key on the venue."""
    bucket = (os.environ.get("T4P_MEDIA_BUCKET") or "").strip()
    if not bucket or dry_run:
        return venues

    heroes_dir = _venue_heroes_dir()
    out: list[dict[str, Any]] = []
    s3 = boto3.client("s3", region_name=_region())
    for v in venues:
        if not isinstance(v, dict):
            out.append(v)
            continue
        vid = str(v.get("id", ""))
        if not vid:
            out.append(dict(v))
            continue
        nv = dict(v)
        body: bytes | None = None
        ext: str | None = None
        local = _local_hero_file(heroes_dir, vid)
        if local:
            try:
                body = local.read_bytes()
                ext = _ext_for_suffix(local)
            except OSError as e:
                print(f"Warning: could not read local hero for {vid}: {e}", file=sys.stderr)
        if body is None:
            url = _VENUE_HERO_FALLBACK_URLS.get(vid)
            if not url:
                out.append(nv)
                continue
            try:
                with urlopen(url, timeout=60) as resp:
                    body = resp.read()
            except OSError as e:
                print(f"Warning: could not download hero for {vid}: {e}", file=sys.stderr)
                out.append(nv)
                continue
            ct = _content_type_for_body(body)
            ext = _ext_for_ct(ct)
        assert body is not None and ext is not None
        ct = _content_type_for_body(body)
        key = f"venues/{vid}/hero.{ext}"
        s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType=ct)
        nv["heroS3Key"] = key
        out.append(nv)
    return out


def run_seed_dynamodb(*, upload_venue_heroes: bool = True) -> None:
    """Populate all app tables from services/*/mock_data JSON."""
    users_m = _users_mock_dir()
    book_m = _bookings_mock_dir()

    ddb = boto3.resource("dynamodb")

    t_profiles = ddb.Table(require_env("DYNAMODB_PROFILES_TABLE"))
    users_data = _load(users_m / "users.json")
    prof = users_data.get("profiles", {}) if isinstance(users_data, dict) else {}
    for sub, p in prof.items():
        if not isinstance(p, dict):
            continue
        t_profiles.put_item(Item={"userId": str(sub), "profile": p})

    t_f = ddb.Table(require_env("DYNAMODB_FRIENDS_TABLE"))
    fr = _load(users_m / "friends.json")
    byu = (fr or {}).get("by_user", {}) if isinstance(fr, dict) else {}
    for u, flist in byu.items():
        if not isinstance(flist, list):
            continue
        for fid in flist:
            t_f.put_item(Item={"userId": str(u), "friendId": str(fid)})

    t_r = ddb.Table(require_env("DYNAMODB_RANKS_TABLE"))
    ranks = _load(users_m / "ranks.json")
    if not isinstance(ranks, list):
        ranks = []
    t_r.put_item(
        Item={"id": "CONFIG", "ranks": _num(ranks)},
    )

    t_v = ddb.Table(require_env("DYNAMODB_VENUES_TABLE"))
    raw_venues = _load(book_m / "venues.json")
    if not isinstance(raw_venues, list):
        raw_venues = []
    vlist: list[dict[str, Any]] = [dict(x) for x in raw_venues if isinstance(x, dict)]
    if upload_venue_heroes:
        vlist = upload_venue_hero_images(vlist)
    for v in vlist:
        vid = str(v.get("id", ""))
        if not vid:
            continue
        item: dict[str, Any] = dict(v)
        item["venueId"] = vid
        t_v.put_item(Item=_num(item))

    t_res = ddb.Table(require_env("DYNAMODB_RESERVATIONS_TABLE"))
    t_pm = ddb.Table(require_env("DYNAMODB_PUBLIC_MATCHES_TABLE"))
    sample_ids = {m["id"] for m in _sample_matches()}
    booked = _scan(t_res) + [m for m in _scan(t_pm) if _sample_id(m) in sample_ids]

    t_s = ddb.Table(require_env("DYNAMODB_SLOT_BLOCKS_TABLE"))
    _clear_dynamodb_table_partition_only(t_s)
    ex = _load(book_m / "existing_reservations.json")
    if not isinstance(ex, dict):
        ex = {}
    blocks: dict[str, Any] = {clock.dated_slot_key(str(k)): list(v) for k, v in ex.items()}
    for b in booked:
        blocks.setdefault(_slot_key(b["venueId"], b["courtId"], b["date"]), []).append(_block(b))
    for k, bl in blocks.items():
        t_s.put_item(Item={"slotKey": k, "blocks": _num(bl)})

    res_file = _load(book_m / "reservations.json")
    items: list[dict[str, Any]] = []
    if isinstance(res_file, dict) and isinstance(res_file.get("items"), list):
        for x in res_file["items"]:
            if isinstance(x, dict):
                items.append(x)
    for r in items:
        rid = str(r.get("id", ""))
        if not rid:
            continue
        t_res.put_item(Item=_num(clock.dated(r)))

    refresh_sample_matches()
    print("Seed completed.")
