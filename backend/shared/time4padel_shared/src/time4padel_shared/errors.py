"""Domain / application errors mapped to HTTP responses."""

from enum import StrEnum

from fastapi import status


class AppErrorCode(StrEnum):
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    VALIDATION = "validation"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_IMPLEMENTED = "not_implemented"


class AppError(Exception):
    def __init__(
        self,
        code: AppErrorCode,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ) -> None:
        self.code: AppErrorCode = code
        self.message: str = message
        self.status_code: int = status_code
        super().__init__(message)
