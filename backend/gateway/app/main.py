"""
Serves the built React app and forwards /api/* to the API services.

Expects users on 8001, venues on 8002, bookings on 8003, admin on 8004. This app on 9000.
"""

import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic_settings import BaseSettings, SettingsConfigDict

SLOTS_RE = re.compile(r"^/venues/[^/]+/courts/[^/]+/slots")


class GatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TIME4PADEL_GATEWAY_", extra="ignore")

    users_url: str = "http://127.0.0.1:8001"
    venues_url: str = "http://127.0.0.1:8002"
    bookings_url: str = "http://127.0.0.1:8003"
    admin_url: str = "http://127.0.0.1:8004"
    fe_dist: Path | None = None

    def dist_path(self) -> Path:
        if self.fe_dist is not None:
            return self.fe_dist
        # Frontend project checked out next to this repository.
        repo_root = Path(__file__).resolve().parents[3]
        return repo_root.parent / "time-for-padel" / "dist"


HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

gateway_settings = GatewaySettings()
_http: httpx.AsyncClient | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    global _http
    _http = httpx.AsyncClient(timeout=60.0, follow_redirects=True)
    yield
    if _http:
        await _http.aclose()
        _http = None


async def _client() -> httpx.AsyncClient:
    """Lazy client for Lambda (Mangum with lifespan=off so startup may not run)."""
    global _http
    if _http is None:
        _http = httpx.AsyncClient(timeout=60.0, follow_redirects=True)
    return _http


def _pick_backend(inner: str) -> str:
    s = gateway_settings
    if inner.startswith("/admin"):
        return s.admin_url
    if inner.startswith(("/reservations", "/matches")):
        return s.bookings_url
    if SLOTS_RE.match(inner or "/"):
        return s.bookings_url
    if inner.startswith(("/auth", "/me", "/users", "/friends", "/ranks")):
        return s.users_url
    if inner.startswith("/venues"):
        return s.venues_url
    raise HTTPException(status_code=404, detail="Unknown API route")


def _forward_headers(request: Request) -> dict[str, str]:
    return {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in HOP_BY_HOP and k.lower() != "host"
    }


app = FastAPI(title="Time4Padel local gateway", lifespan=lifespan)

# Vite (localhost) → API Gateway is cross-origin; upstream service Lambdas do not send CORS
# headers on their JSON. Without these, the browser blocks the response even if the API succeeds.
# HTTP API CORS settings do not always merge onto Lambda proxy responses; middleware is reliable.
_cors_raw = (os.environ.get("TIME4PADEL_CORS_ORIGINS") or "*").strip()
_cors_origins = (
    ["*"] if _cors_raw == "*" else [o.strip() for o in _cors_raw.split(",") if o.strip()]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "gateway": "time4padel-local"}


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
)
async def api_proxy(path: str, request: Request) -> Response:
    inner = f"/{path}" if path else "/"
    base = _pick_backend(inner)
    target = f"{base}{inner}"
    q = request.url.query
    if q:
        target = f"{target}?{q}"
    body = await request.body()
    try:
        client = await _client()
        r = await client.request(
            request.method,
            target,
            content=body if body else None,
            headers=_forward_headers(request),
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=502,
            detail=(
                f"Upstream unreachable: {e!s}. "
                "Start the API services (ports 8001-8003), e.g. make dev-users."
            ),
        ) from e
    resp_headers = {
        k: v
        for k, v in r.headers.items()
        if k.lower() not in HOP_BY_HOP | {"content-length", "transfer-encoding"}
    }
    return Response(
        content=r.content,
        status_code=r.status_code,
        headers=resp_headers,
        media_type=r.headers.get("content-type"),
    )


dist_dir = gateway_settings.dist_path()
if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
    app.mount(
        "/",
        StaticFiles(directory=dist_dir, html=True),
        name="fe",
    )
else:

    @app.get("/")
    def fe_missing() -> JSONResponse:
        return JSONResponse(
            {
                "detail": (
                    f"Frontend build not found at {dist_dir}. "
                    "From time4padel run: npm install && npm run build"
                )
            },
            status_code=503,
        )
