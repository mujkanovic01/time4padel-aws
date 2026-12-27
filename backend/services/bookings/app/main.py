from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import matches, reservations, slots
from app.settings import get_settings
from time4padel_shared.http.errors import null_lifespan, register_exception_handlers


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="Time4Padel — Bookings (reservations + match board + slots)",
        version="0.1.0",
        lifespan=null_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    register_exception_handlers(app, show_internal=s.show_internal_errors)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Order: /venues/.../slots before /venues/{id} if we add more; separate routers
    app.include_router(slots.router)
    app.include_router(reservations.router)
    app.include_router(matches.router)
    return app


app = create_app()
