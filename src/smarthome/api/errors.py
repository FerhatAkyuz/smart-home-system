"""Domain hatalarını HTTP yanıtlarına çeviren merkezi işleyici."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from smarthome.domain import exceptions as ex

STATUS_BY_ERROR: list[tuple[type[ex.SmartHomeError], int]] = [
    (ex.AuthenticationError, 401),
    (ex.RateLimitedError, 429),
    (ex.PermissionDeniedError, 403),
    (ex.InvalidPinError, 403),
    (ex.SecurityLockedOutError, 423),
    (ex.DeviceNotFoundError, 404),
    (ex.RoomNotFoundError, 404),
    (ex.RuleNotFoundError, 404),
    (ex.SceneNotFoundError, 404),
    (ex.ResidentNotFoundError, 404),
    (ex.DeviceOfflineError, 409),
    (ex.InvalidTransitionError, 409),
    (ex.NothingToUndoError, 409),
    (ex.NothingToRedoError, 409),
    (ex.UndoConflictError, 409),
    (ex.VersionConflictError, 412),
    (ex.InvalidAttributeError, 422),
    (ex.ReadOnlyAttributeError, 422),
    (ex.InvalidValueError, 422),
    (ex.UnknownDeviceTypeError, 422),
]


def status_for(error: ex.SmartHomeError) -> int:
    for cls, status in STATUS_BY_ERROR:
        if isinstance(error, cls):
            return status
    return 400


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ex.SmartHomeError)
    async def _handle(_: Request, error: ex.SmartHomeError) -> JSONResponse:
        headers = {"Retry-After": str(error.retry_after)} if isinstance(error, ex.RateLimitedError) else None
        return JSONResponse(
            status_code=status_for(error),
            headers=headers,
            content={"error": {"code": error.code, "message": str(error)}},
        )
