from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.crud import router as admin_router
from time4padel_shared.http.errors import null_lifespan, register_exception_handlers


def create_app() -> FastAPI:
    app = FastAPI(
        title="Time4Padel — Admin",
        version="0.1.0",
        lifespan=null_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    register_exception_handlers(app, show_internal=True)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(admin_router)
    return app


app = create_app()
