"""Cihaz, oda ve ev topolojisi uç noktaları."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from smarthome.api import schemas as s
from smarthome.api.dependencies import get_home
from smarthome.application.access import AuthorizationProxy
from smarthome.domain.exceptions import InvalidValueError

Home = Annotated[AuthorizationProxy, Depends(get_home)]
router = APIRouter(prefix="/api", tags=["Cihazlar & Odalar"])


@router.get("/devices", summary="Cihazları listele (oda/tip filtresi)")
async def list_devices(home: Home, room_id: str | None = None, type: str | None = None):
    return home.list_devices(room_id=room_id, device_type=type)


@router.get("/devices/catalog", summary="Desteklenen cihaz tipleri ve satıcılar")
async def device_catalog(home: Home):
    return home.device_catalog()


@router.get("/plugins", summary="Yüklü eklentiler (entry point / SMARTHOME_PLUGINS) ve durumları")
async def list_plugins(home: Home):
    return home.list_plugins()


@router.get("/devices/health", summary="Cihaz sağlığı: son görülme, pil, durum")
async def device_health(home: Home):
    return home.device_health()


def _etag(version: int) -> str:
    return f'W/"{version}"'


def _parse_if_match(value: str | None) -> int | None:
    """``If-Match: W/"7"`` / ``"7"`` / ``7`` → 7; geçersiz biçim 422."""
    if not value or value.strip() == "*":
        return None
    raw = value.strip().removeprefix("W/").strip('"')
    if not raw.isdigit():
        raise InvalidValueError("If-Match başlığı cihaz sürümü (ETag) olmalı")
    return int(raw)


@router.get("/devices/{device_id}")
async def get_device(device_id: str, home: Home, response: Response):
    data = home.device_details(device_id)
    response.headers["ETag"] = _etag(data["version"])
    return data


@router.post("/devices", status_code=201, summary="Yeni cihaz ekle (Factory)")
async def add_device(body: s.AddDeviceRequest, home: Home):
    return home.add_device(body.type, body.name, body.room_id, body.vendor)


@router.patch("/devices/{device_id}", summary="Cihazı yeniden adlandır / taşı")
async def update_device(device_id: str, body: s.UpdateDeviceRequest, home: Home):
    return home.update_device(device_id, body.name, body.room_id)


@router.delete("/devices/{device_id}", status_code=204)
async def remove_device(device_id: str, home: Home):
    home.remove_device(device_id)
    return Response(status_code=204)


@router.post("/devices/{device_id}/fade", summary="Yumuşak geçiş başlat (ör. 15 dk'da %100'e)")
async def fade_device(device_id: str, body: s.FadeRequest, home: Home):
    return home.fade_device(device_id, body.to, body.duration_seconds, body.attribute, body.curve)


@router.delete("/devices/{device_id}/fade", status_code=204, summary="Süren yumuşak geçişi durdur")
async def cancel_fade(device_id: str, home: Home, attribute: str = "brightness"):
    home.cancel_transition(device_id, attribute)


@router.get("/transitions", summary="Süren yumuşak geçişler ve ilerlemeleri")
async def list_transitions(home: Home):
    return home.list_transitions()


@router.post("/devices/{device_id}/control", summary="Cihaz özniteliğini değiştir (Command, geri alınabilir)")
async def control_device(
    device_id: str,
    body: s.ControlRequest,
    home: Home,
    response: Response,
    if_match: str | None = Header(None, description='İyimser kilitleme: GET yanıtındaki ETag (W/"7")'),
):
    expected = body.expected_version if body.expected_version is not None else _parse_if_match(if_match)
    data = home.control_device(device_id, body.attribute, body.value, expected_version=expected)
    response.headers["ETag"] = _etag(data["version"])
    return data


@router.post("/devices/{device_id}/online", summary="Bağlantı durumunu simüle et")
async def set_online(device_id: str, body: s.OnlineRequest, home: Home):
    return home.set_device_online(device_id, body.online)


@router.post("/simulate/sensor", summary="Elle sensör okuması üret (demo)")
async def simulate_sensor(body: s.SensorReadingRequest, home: Home):
    return home.simulate_sensor(body.device_id, body.attribute, body.value)


@router.get("/rooms")
async def list_rooms(home: Home):
    return home.list_rooms()


@router.post("/rooms", status_code=201)
async def create_room(body: s.CreateRoomRequest, home: Home):
    return home.create_room(body.name, body.floor, body.icon)


@router.delete("/rooms/{room_id}", status_code=204)
async def delete_room(room_id: str, home: Home):
    home.delete_room(room_id)
    return Response(status_code=204)


@router.get("/home/tree", summary="Ev → Kat → Oda → Cihaz ağacı (Composite)")
async def home_tree(home: Home):
    return home.home_tree()
