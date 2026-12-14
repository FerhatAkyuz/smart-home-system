"""Sahne ve otomasyon kuralı uç noktaları."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Response

from smarthome.api import schemas as s
from smarthome.api.dependencies import get_home
from smarthome.application.access import AuthorizationProxy

Home = Annotated[AuthorizationProxy, Depends(get_home)]
router = APIRouter(prefix="/api", tags=["Sahneler & Otomasyon"])

RULE_EXAMPLE = {
    "name": "Gece hareket ışığı",
    "trigger": {"event": "sensor.reported", "device_id": "motion-salon", "attribute": "motion", "value": True},
    "condition": {"all": [{"time_between": ["22:00", "06:00"]}, {"not": {"security_mode": "armed_away"}}]},
    "actions": [{"type": "set", "device_id": "light-salon", "attribute": "brightness", "value": 20}],
    "cooldown_seconds": 60,
}


# ----------------------------------------------------------------- sahneler
@router.get("/scenes")
async def list_scenes(home: Home):
    return home.list_scenes()


@router.post("/scenes", status_code=201, summary="Sahne oluştur (Builder)")
async def create_scene(body: s.CreateSceneRequest, home: Home):
    return home.create_scene(body.name, [a.model_dump() for a in body.actions], body.icon)


@router.post("/scenes/capture", status_code=201, summary="Cihazların mevcut durumundan sahne oluştur")
async def capture_scene(body: s.CaptureSceneRequest, home: Home):
    return home.capture_scene(body.name, body.device_ids, body.icon)


@router.post("/scenes/{scene_id}/activate", summary="Sahneyi uygula (MacroCommand)")
async def activate_scene(scene_id: str, home: Home):
    return home.activate_scene(scene_id)


@router.post("/scenes/{scene_id}/duplicate", status_code=201, summary="Sahneyi kopyala (Prototype)")
async def duplicate_scene(scene_id: str, body: s.DuplicateSceneRequest, home: Home):
    return home.duplicate_scene(scene_id, body.name)


@router.delete("/scenes/{scene_id}", status_code=204)
async def delete_scene(scene_id: str, home: Home):
    home.delete_scene(scene_id)
    return Response(status_code=204)


# ----------------------------------------------------------------- kurallar
@router.get("/rules")
async def list_rules(home: Home):
    return home.list_rules()


@router.get("/rules/log", summary="Son çalışan kurallar")
async def rule_log(home: Home, limit: int = 50):
    return home.rule_log(limit)


@router.get("/rules/analysis", summary="Kural bağımlılık grafiği ve döngü analizi")
async def rule_analysis(home: Home):
    return home.rule_analysis()


@router.post("/rules", status_code=201, summary="Kural oluştur (JSON → Specification ağacı)")
async def create_rule(home: Home, body: dict[str, Any] = Body(..., examples=[RULE_EXAMPLE])):
    return home.create_rule(body)


@router.put("/rules/{rule_id}")
async def update_rule(rule_id: str, home: Home, body: dict[str, Any] = Body(...)):
    return home.update_rule(rule_id, body)


@router.patch("/rules/{rule_id}/enabled")
async def toggle_rule(rule_id: str, body: s.EnabledRequest, home: Home):
    return home.set_rule_enabled(rule_id, body.enabled)


@router.post("/rules/{rule_id}/run", summary="Kuralı hemen çalıştır")
async def run_rule(rule_id: str, home: Home):
    return home.run_rule(rule_id)


@router.get("/sun", summary="Gün doğumu/batımı (konuma göre)")
async def sun_status(home: Home):
    return home.sun_status()


@router.get("/timers", summary="Bekleyen gecikmeli eylemler")
async def list_timers(home: Home):
    return home.list_timers()


@router.delete("/timers/{key:path}", summary="Zamanlayıcıyı iptal et")
async def cancel_timer(key: str, home: Home):
    return home.cancel_timer(key)


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_rule(rule_id: str, home: Home):
    home.delete_rule(rule_id)
    return Response(status_code=204)
