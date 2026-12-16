"""İstek gövdeleri için DTO'lar (Data Transfer Object).

Pydantic modelleri yalnızca *şekil* doğrulaması yapar; iş kuralı
doğrulaması (ör. parlaklık 0-100) domain katmanında kalır. Böylece kural
tek yerde yaşar ve REST dışı istemciler (CLI, testler) de aynı korumayı
alır.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ControlRequest(BaseModel):
    attribute: str = Field(..., examples=["power"])
    value: Any = Field(..., examples=[True])
    expected_version: int | None = Field(
        None, description="İyimser kilitleme: cihazın görüntülenen sürümü. Değiştiyse 409 VERSION_CONFLICT."
    )


class FadeRequest(BaseModel):
    to: float = Field(..., examples=[100])
    duration_seconds: int = Field(..., ge=0, le=10800, examples=[900])
    attribute: str = "brightness"
    curve: Literal["linear", "perceptual"] | None = None


class AddDeviceRequest(BaseModel):
    type: str = Field(..., examples=["light"])
    name: str = Field(..., min_length=1, max_length=60, examples=["Garaj Lambası"])
    room_id: str | None = Field(None, examples=["salon"])
    vendor: str = Field("generic", examples=["lumi"])


class UpdateDeviceRequest(BaseModel):
    name: str | None = Field(None, max_length=60)
    room_id: str | None = None


class OnlineRequest(BaseModel):
    online: bool


class SensorReadingRequest(BaseModel):
    device_id: str = Field(..., examples=["smoke-mutfak"])
    attribute: str = Field(..., examples=["smoke"])
    value: Any = Field(..., examples=[True])


class CreateRoomRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    floor: str = "Zemin Kat"
    icon: str = "🏠"


class SceneActionDTO(BaseModel):
    device_id: str
    attribute: str
    value: Any


class CreateSceneRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    icon: str = "✨"
    actions: list[SceneActionDTO] = Field(..., min_length=1)


class CaptureSceneRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    icon: str = "📸"
    device_ids: list[str] = Field(..., min_length=1)


class DuplicateSceneRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)


class EnabledRequest(BaseModel):
    enabled: bool


class EnergyModeRequest(BaseModel):
    mode: str = Field(..., examples=["eco"])


class BudgetRequest(BaseModel):
    monthly_budget: float | None = Field(..., gt=0, examples=[750], description="₺/ay; null → bütçeyi kapat")
    warn_at_percent: float | None = Field(None, ge=10, le=100)
    auto_eco: bool | None = Field(None, description="Uyarıda otomatik Eko moda geç")


class ArmRequest(BaseModel):
    mode: Literal["home", "away"]
    pin: str


class PinRequest(BaseModel):
    pin: str


class ChangePinRequest(BaseModel):
    old_pin: str
    new_pin: str


class NotificationRequest(BaseModel):
    title: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    severity: Literal["info", "warning", "critical"] = "info"


class PresenceRequest(BaseModel):
    home: bool = Field(..., description="true = evde, false = dışarıda")
    source: Literal["manual", "geofence", "wifi"] = "manual"


class VacationRequest(BaseModel):
    enabled: bool
    end: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["23:30"])
    lights: list[str] | None = Field(None, description="Boş/verilmezse tüm ışıklar")
    only_when_away: bool | None = None


class CreateUserRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    role: Literal["admin", "member", "guest"]
