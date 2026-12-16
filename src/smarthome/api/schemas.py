"""İstek gövdeleri için DTO'lar (Data Transfer Object).

Pydantic modelleri yalnızca *şekil* doğrulaması yapar; iş kuralı
doğrulaması (ör. parlaklık 0-100) domain katmanında kalır. Böylece kural
tek yerde yaşar ve REST dışı istemciler (CLI, testler) de aynı korumayı
alır.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictBool


def _iso_datetime_only(value: object) -> object:
    """Sorgu parametresindeki tarih **ISO 8601** olmalı.

    Pydantic, sayıları (``1734300000``) Unix zamanı olarak kabul eder. Sözleşme
    ``date-time`` dediği için bu gevşeklik belgelenmemiş bir girdi biçimidir;
    API sözleşme fuzzing'i (Schemathesis, negatif mod) bunu yakaladı.
    """
    if isinstance(value, (int, float)) or (isinstance(value, str) and _NUMERIC.fullmatch(value.strip())):
        raise ValueError("Tarih ISO 8601 biçiminde olmalı (ör. 2026-12-16T23:00)")
    return value


_NUMERIC = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")

#: Yalnızca ISO 8601 kabul eden tarih tipi (sorgu parametreleri için)
IsoDateTime = Annotated[datetime, BeforeValidator(_iso_datetime_only)]


class StrictModel(BaseModel):
    """Tüm istek DTO'larının tabanı: **katı** tip doğrulaması.

    Pydantic varsayılan (lax) modda ``"100"`` metnini sayıya, ``1``'i
    ``True``'ya çevirir. Şema ise ``number`` / ``boolean`` der; bu gevşeklik
    belgelenmemiş bir girdi biçimidir. API sözleşme fuzzing'i (ADR-0024) bunu
    önce boolean'larda, sonra nadiren üretilen sayısal metinlerde yakaladı;
    alan alan düzeltmek yerine sınıf düzeyinde kapatıldı. (JSON'daki tam sayı
    ``float`` alanına kabul edilir — bu şemaya uygundur.)
    """

    model_config = ConfigDict(strict=True)


class ControlRequest(StrictModel):
    attribute: str = Field(..., examples=["power"])
    value: Any = Field(..., examples=[True])
    expected_version: int | None = Field(
        None, description="İyimser kilitleme: cihazın görüntülenen sürümü. Değiştiyse 409 VERSION_CONFLICT."
    )


class FadeRequest(StrictModel):
    to: float = Field(..., examples=[100])
    duration_seconds: int = Field(..., ge=0, le=10800, examples=[900])
    attribute: str = "brightness"
    curve: Literal["linear", "perceptual"] | None = None


class AddDeviceRequest(StrictModel):
    type: str = Field(..., examples=["light"])
    name: str = Field(..., min_length=1, max_length=60, examples=["Garaj Lambası"])
    room_id: str | None = Field(None, examples=["salon"])
    vendor: str = Field("generic", examples=["lumi"])


class UpdateDeviceRequest(StrictModel):
    name: str | None = Field(None, max_length=60)
    room_id: str | None = None


class OnlineRequest(StrictModel):
    online: StrictBool


class SensorReadingRequest(StrictModel):
    device_id: str = Field(..., examples=["smoke-mutfak"])
    attribute: str = Field(..., examples=["smoke"])
    value: Any = Field(..., examples=[True])


class CreateRoomRequest(StrictModel):
    name: str = Field(..., min_length=1, max_length=40)
    floor: str = "Zemin Kat"
    icon: str = "🏠"


class SceneActionDTO(StrictModel):
    device_id: str
    attribute: str
    value: Any


class CreateSceneRequest(StrictModel):
    name: str = Field(..., min_length=1, max_length=40)
    icon: str = "✨"
    actions: list[SceneActionDTO] = Field(..., min_length=1)


class CaptureSceneRequest(StrictModel):
    name: str = Field(..., min_length=1, max_length=40)
    icon: str = "📸"
    device_ids: list[str] = Field(..., min_length=1)


class DuplicateSceneRequest(StrictModel):
    name: str = Field(..., min_length=1, max_length=40)


class EnabledRequest(StrictModel):
    enabled: StrictBool


class EnergyModeRequest(StrictModel):
    mode: str = Field(..., examples=["eco"])


class BudgetRequest(StrictModel):
    monthly_budget: float | None = Field(..., gt=0, examples=[750], description="₺/ay; null → bütçeyi kapat")
    warn_at_percent: float | None = Field(None, ge=10, le=100)
    auto_eco: StrictBool | None = Field(None, description="Uyarıda otomatik Eko moda geç")


class ArmRequest(StrictModel):
    mode: Literal["home", "away"]
    pin: str


class PinRequest(StrictModel):
    pin: str


class ChangePinRequest(StrictModel):
    old_pin: str
    new_pin: str


class NotificationRequest(StrictModel):
    title: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    severity: Literal["info", "warning", "critical"] = "info"


class PresenceRequest(StrictModel):
    home: StrictBool = Field(..., description="true = evde, false = dışarıda")
    source: Literal["manual", "geofence", "wifi"] = "manual"


class VacationRequest(StrictModel):
    enabled: StrictBool
    end: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["23:30"])
    lights: list[str] | None = Field(None, description="Boş/verilmezse tüm ışıklar")
    only_when_away: StrictBool | None = None


class CreateUserRequest(StrictModel):
    name: str = Field(..., min_length=1, max_length=40)
    role: Literal["admin", "member", "guest"]
