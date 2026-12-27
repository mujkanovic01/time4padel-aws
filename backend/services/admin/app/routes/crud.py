"""DynamoDB table CRUD for operators + seed trigger."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import boto3
from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.dependencies import get_admin_user
from time4padel_shared.models.user import CurrentUser

router = APIRouter(prefix="/admin", tags=["admin"])

# logical_name, env var, partition key, sort key
_TABLE_DEF: list[tuple[str, str, str, str | None]] = [
    ("profiles", "DYNAMODB_PROFILES_TABLE", "userId", None),
    ("friends", "DYNAMODB_FRIENDS_TABLE", "userId", "friendId"),
    ("ranks", "DYNAMODB_RANKS_TABLE", "id", None),
    ("venues", "DYNAMODB_VENUES_TABLE", "venueId", None),
    ("reservations", "DYNAMODB_RESERVATIONS_TABLE", "id", None),
    ("public_matches", "DYNAMODB_PUBLIC_MATCHES_TABLE", "id", None),
    ("slot_blocks", "DYNAMODB_SLOT_BLOCKS_TABLE", "slotKey", None),
]


def _def_for(name: str) -> tuple[str, str, str | None]:
    for logical, env, pk, sk in _TABLE_DEF:
        if logical == name:
            return env, pk, sk
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown table: {name}")


def _table(name: str) -> object:
    env, _pk, _sk = _def_for(name)
    raw = (os.environ.get(env) or "").strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Table env {env} not set",
        )
    return boto3.resource("dynamodb").Table(raw)


def _to_jsonable(o: object) -> object:
    if isinstance(o, dict):
        return {k: _to_jsonable(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_to_jsonable(x) for x in o]
    if isinstance(o, Decimal):
        return int(o) if o % 1 == 0 else float(o)
    return o


def _from_jsonable(o: object) -> object:
    if isinstance(o, float):
        return Decimal(str(o))
    if isinstance(o, dict):
        return {k: _from_jsonable(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_from_jsonable(x) for x in o]
    return o


def _scan(name: str) -> list[dict[str, Any]]:
    t = _table(name)
    out: list[dict[str, Any]] = []
    kwargs: dict[str, Any] = {}
    while True:
        r = t.scan(**kwargs)
        for it in r.get("Items", []):
            out.append(_to_jsonable(it))  # type: ignore[arg-type]
        lek = r.get("LastEvaluatedKey")
        if not lek:
            break
        kwargs["ExclusiveStartKey"] = lek
    return out  # type: ignore[return-value]


def _build_key(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    _, pk, sk = _def_for(name)
    if pk not in raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing partition key {pk!r} in item",
        )
    if sk:
        if sk not in raw:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing sort key {sk!r} in item",
            )
        return {pk: raw[pk], sk: raw[sk]}
    return {pk: raw[pk]}


@router.get("/meta")
def get_meta(
    _user: CurrentUser = Depends(get_admin_user),
) -> dict[str, Any]:
    tables = []
    for logical, env, pk, sk in _TABLE_DEF:
        tables.append(
            {
                "id": logical,
                "env": env,
                "partitionKey": pk,
                "sortKey": sk,
            }
        )
    return {"tables": tables}


@router.get("/whoami")
def whoami(
    u: CurrentUser = Depends(get_admin_user),
) -> dict[str, Any]:
    return {
        "admin": True,
        "sub": u.sub,
        "email": u.email,
        "groups": u.groups,
    }


@router.get("/tables/{name}/items")
def list_items(
    name: str,
    _user: CurrentUser = Depends(get_admin_user),
) -> list[dict[str, Any]]:
    return _scan(name)


@router.get("/tables/{name}/item")
def get_item(
    name: str,
    _user: CurrentUser = Depends(get_admin_user),
    userId: str | None = None,
    friendId: str | None = None,
    venueId: str | None = None,
    id: str | None = None,
    slotKey: str | None = None,
) -> dict[str, Any]:
    t = _table(name)
    _, pk, sk = _def_for(name)
    qp: dict[str, str | None] = {
        "userId": userId,
        "friendId": friendId,
        "venueId": venueId,
        "id": id,
        "slotKey": slotKey,
    }
    pv = qp.get(pk)
    if pv is None or pv == "":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Query param {pk!r} is required",
        )
    if sk:
        sv = qp.get(sk)
        if sv is None or sv == "":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Query param {sk!r} is required",
            )
        key: dict[str, Any] = {pk: str(pv), sk: str(sv)}
    else:
        key = {pk: str(pv)}
    r = t.get_item(Key=key)
    it = r.get("Item")
    if not it:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return _to_jsonable(it)  # type: ignore[return-value]


@router.put("/tables/{name}/item")
def put_item(
    name: str,
    body: dict[str, Any],
    _user: CurrentUser = Depends(get_admin_user),
) -> dict[str, Any]:
    t = _table(name)
    item = _from_jsonable(body)
    if not isinstance(item, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Body must be an object",
        )
    t.put_item(Item=item)  # type: ignore[arg-type]
    return {"ok": True}


@router.delete("/tables/{name}/item")
def delete_item(
    name: str,
    body: dict[str, Any] = Body(...),
    _user: CurrentUser = Depends(get_admin_user),
) -> dict[str, bool]:
    t = _table(name)
    key_dict = _build_key(name, body)
    t.delete_item(Key=key_dict)  # type: ignore[arg-type]
    return {"ok": True}


class SeedBody(BaseModel):
    uploadVenueHeroes: bool = Field(
        default=True,
        description="Upload hero images to S3 when bucket is set",
    )


_cached_run_seed: Callable[[bool], None] | None = None


def _get_run_seed() -> Callable[[bool], None]:
    global _cached_run_seed
    if _cached_run_seed is not None:
        return _cached_run_seed
    p = Path(__file__).resolve()
    for parent in p.parents:
        script_dir = parent / "scripts"
        if (script_dir / "seed_core.py").is_file():
            d = str(script_dir)
            if d not in sys.path:
                sys.path.insert(0, d)
            from seed_core import run_seed_dynamodb

            _cached_run_seed = run_seed_dynamodb
            return _cached_run_seed
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="scripts/seed_core.py not found",
    )


@router.post("/seed")
def post_seed(
    body: SeedBody | None = None,
    _user: CurrentUser = Depends(get_admin_user),
) -> dict[str, str]:
    run_fn = _get_run_seed()
    upload = True if body is None else body.uploadVenueHeroes
    try:
        run_fn(upload_venue_heroes=upload)
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        ) from e
    return {"status": "ok"}
