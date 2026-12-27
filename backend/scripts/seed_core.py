"""
Shared DynamoDB seed logic used by `seed_dynamodb.py` and the admin API.

Venue hero images (S3):
  Place files under services/bookings/mock_data/venue_heroes/ (or T4P_SEED_VENUE_HEROES_DIR),
  named exactly like the venue id: v1.jpg, v2.png, … Supported extensions: jpg, jpeg, png, webp.
  Recommended size: 1600x900 (16:9) or 1920x1080, ≤ ~500 KB for fast loads.

  When T4P_MEDIA_BUCKET is set and upload_venue_heroes is True, local files are preferred; if
  none exist for a venue, optional Unsplash URLs in _VENUE_HERO_FALLBACK_URLS are used.

Slot blocks:
  existing_reservations.json can hold extra Private blocks. Public blocks for board matches are
  merged in from public_matches.json so you only author match times in one place.
"""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import boto3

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


def _slot_key(venue_id: str, court_id: str, day_offset: int) -> str:
    return f"{venue_id}:{court_id}:{day_offset}"


def merge_public_matches_into_slot_blocks(
    existing: dict[str, Any],
    public_matches: list[Any],
) -> dict[str, list[dict[str, Any]]]:
    """Merge board matches into slot blocks (Public).

    Dedupes same start + duration on a court/day.
    """
    out: dict[str, list[dict[str, Any]]] = {
        str(k): [dict(b) for b in v if isinstance(b, dict)]
        for k, v in existing.items()
        if isinstance(v, list)
    }

    def seen_key(bl: list[dict[str, Any]], start: float, dur: int) -> bool:
        for b in bl:
            same_start = float(b.get("start", -1.0)) == start
            if same_start and int(b.get("durationMin", -1) or -1) == dur:
                return True
        return False

    for m in public_matches:
        if not isinstance(m, dict):
            continue
        vid = str(m.get("venueId", ""))
        cid = str(m.get("courtId", ""))
        if not vid or not cid:
            continue
        day = int(m.get("dayOffset", 0) or 0)
        k = _slot_key(vid, cid, day)
        start = float(m.get("start", 0))
        dur = int(m.get("durationMin", 0) or 0)
        if dur <= 0:
            continue
        bl = out.setdefault(k, [])
        if seen_key(bl, start, dur):
            continue
        bl.append({"start": start, "durationMin": dur, "by": "Public"})
    return out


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
    """
    Upload hero image to s3://{bucket}/venues/{id}/hero.{ext} and set heroS3Key.

    Prefers a local file from the venue heroes directory (see module docstring). Otherwise
    uses _VENUE_HERO_FALLBACK_URLS when T4P_MEDIA_BUCKET is set. Without a bucket, returns
    venues unchanged.
    """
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

    t_s = ddb.Table(require_env("DYNAMODB_SLOT_BLOCKS_TABLE"))
    _clear_dynamodb_table_partition_only(t_s)
    ex = _load(book_m / "existing_reservations.json")
    if not isinstance(ex, dict):
        ex = {}
    pm_raw = _load(book_m / "public_matches.json")
    pm_list: list[Any] = pm_raw if isinstance(pm_raw, list) else []
    merged_blocks = merge_public_matches_into_slot_blocks(ex, pm_list)
    for k, bl in merged_blocks.items():
        if not bl:
            continue
        t_s.put_item(Item={"slotKey": str(k), "blocks": _num(bl)})

    t_res = ddb.Table(require_env("DYNAMODB_RESERVATIONS_TABLE"))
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
        t_res.put_item(Item=_num(r))

    t_pm = ddb.Table(require_env("DYNAMODB_PUBLIC_MATCHES_TABLE"))
    pm = _load(book_m / "public_matches.json")
    if not isinstance(pm, list):
        pm = []
    for m in pm:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id", ""))
        if not mid:
            continue
        t_pm.put_item(Item=_num(m))

    print("Seed completed.")
