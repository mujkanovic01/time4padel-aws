"""FastAPI error handlers (shared)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException

from time4padel_shared.errors import AppError, AppErrorCode

logger = logging.getLogger("time4padel")


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str
    code: str
    message: str
    details: Any | None = None


def register_exception_handlers(app: FastAPI, *, show_internal: bool) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=exc.code.value,
                code=exc.code.value,
                message=exc.message,
            ).model_dump(),
        )

    @app.exception_handler(HTTPException)
    async def _http_exc(request: Request, exc: HTTPException) -> JSONResponse:
        msg = str(exc.detail) if exc.detail is not None else "HTTP error"
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error="http", code=AppErrorCode.VALIDATION.value, message=msg
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def _valid_err(_req: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse(
                error="validation",
                code=AppErrorCode.VALIDATION.value,
                message="Request validation failed",
                details=exc.errors() if show_internal else None,
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_req: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled", exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="internal",
                code="internal",
                message=repr(exc) if show_internal else "Internal server error",
            ).model_dump(),
        )


@asynccontextmanager
async def null_lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
