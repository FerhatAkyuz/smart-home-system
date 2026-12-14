"""Tarayıcı testi: görsel kural oluşturucu (Playwright kuruluysa çalışır).

pip install playwright && playwright install chromium
"""

import socket
import threading
import time

import pytest

playwright = pytest.importorskip("playwright.sync_api")

import uvicorn  # noqa: E402

from smarthome.api.app import create_app  # noqa: E402
from smarthome.infrastructure.config import SettingsData  # noqa: E402
from smarthome.infrastructure.container import build_container  # noqa: E402


@pytest.fixture(scope="module")
def server():
    container = build_container(SettingsData(simulation=False))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(create_app(container), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", container
    srv.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="module")
def page(server):
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # pragma: no cover - tarayıcı indirilmemiş
            pytest.skip(f"Chromium yok: {exc}")
        pg = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(server[0])
        pg.click("button[data-token=admin-token]")
        pg.click("nav a[data-view=rules]")
        pg.wait_for_selector("#rule-builder select[data-b='trigger.kind']")
        yield pg
        assert errors == []
        browser.close()


def test_builder_creates_sensor_rule_with_conditions_and_delay(page, server):
    _, container = server
    page.fill("[data-b=name]", "Banyo ışığı UI testi")
    page.select_option("[data-b='trigger.device']", "motion-salon")
    page.check("[data-b='cond.dark']")
    page.check("[data-b='cond.notAway']")
    page.select_option("[data-b='actions.0.device']", "light-banyo")
    page.select_option("[data-b='actions.0.attribute']", "brightness")
    page.fill("[data-b='actions.0.value']", "35")
    page.click("[data-bact=add]")
    page.select_option("[data-b='actions.1.device']", "light-banyo")
    page.select_option("[data-b='actions.1.value']", "false")
    page.fill("[data-b='actions.1.delay']", "300")
    preview = page.text_content("#rule-preview")
    assert '"sensor.reported"' in preview and '"delay_seconds": 300' in preview
    page.click("#builder-save")
    page.wait_for_function("() => document.querySelector('#rule-list').textContent.includes('Banyo ışığı UI testi')")
    rule = next(r for r in container.rules.list() if r.name == "Banyo ışığı UI testi")
    d = rule.to_dict()
    assert d["trigger"] == {
        "event": "sensor.reported",
        "device_id": "motion-salon",
        "attribute": "motion",
        "value": True,
    }
    assert d["condition"] == {"all": [{"sun": "dark"}, {"not": {"security_mode": "armed_away"}}]}
    assert d["actions"][0] == {"type": "set", "device_id": "light-banyo", "attribute": "brightness", "value": 35}
    assert d["actions"][1]["delay_seconds"] == 300 and d["actions"][1]["value"] is False


def test_builder_time_and_sun_triggers_and_server_errors(page, server):
    _, container = server
    page.fill("[data-b=name]", "Hafta sonu sabahı")
    page.select_option("[data-b='trigger.kind']", "time")
    page.fill("[data-b='trigger.time']", "09:30")
    for day in range(5):  # Pt–Cu kaldır → yalnızca hafta sonu
        page.uncheck(f"[data-day='{day}']")
    page.select_option("[data-b='actions.0.type']", "scene")
    page.click("#builder-save")
    page.wait_for_function("() => document.querySelector('#rule-list').textContent.includes('Hafta sonu sabahı')")
    rule = next(r for r in container.rules.list() if r.name == "Hafta sonu sabahı").to_dict()
    assert rule["trigger"] == {"time": "09:30", "weekdays": [5, 6]}

    page.select_option("[data-b='trigger.kind']", "sun")
    page.fill("[data-b='trigger.offset']", "-30")
    page.select_option("[data-b='actions.0.type']", "notify")
    page.fill("[data-b=name]", "")  # mesaj boş ama sunucu kabul eder; adı boş → "Adsız kural"
    assert '"offset_minutes": -30' in page.text_content("#rule-preview")
    # Sunucu tarafı doğrulama hatası panelde görünür: döngü oluşturan kural
    page.select_option("[data-b='trigger.kind']", "device")
    page.select_option("[data-b='trigger.device']", "light-salon")
    page.select_option("[data-b='actions.0.type']", "set")
    page.select_option("[data-b='actions.0.device']", "light-salon")
    page.click("#builder-save")
    page.wait_for_function("() => document.querySelector('#rule-error').textContent.includes('döngü')")
