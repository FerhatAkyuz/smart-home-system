"""Denetim kaydı: maskeleme, filtreleme, CSV ve proxy entegrasyonu."""

import csv
import io

import pytest

from smarthome.application.access import AuthorizationProxy
from smarthome.application.audit import AuditTrail, redact
from smarthome.domain.exceptions import InvalidPinError, PermissionDeniedError
from smarthome.domain.users import Role, User
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.memory import InMemoryEventStore


def test_redact_hides_secrets_and_truncates():
    out = redact({"pin": "1234", "new_pin": "9999", "token": "abc", "device_id": "x", "note": "a" * 500, "n": 3})
    assert out["pin"] == out["new_pin"] == out["token"] == "***"
    assert out["device_id"] == "x" and out["n"] == 3 and len(out["note"]) == 201


def test_record_query_and_summary():
    trail = AuditTrail(InMemoryEventStore())
    trail.record("Ferhat", "admin", "control_device", {"device_id": "light-salon", "value": 1})
    trail.record("Ayşe", "member", "delete_user", {"user_id": "u9"}, "denied", "PERMISSION_DENIED")
    trail.record("Ferhat", "admin", "arm_security", {"mode": "away", "pin": "0000"}, "error", "INVALID_PIN")
    assert [r["action"] for r in trail.query(actor="Ferhat")] == ["arm_security", "control_device"]
    assert trail.query(outcome="denied")[0]["target"] == "u9"
    assert trail.query(target="light-salon")[0]["params"]["value"] == 1
    assert trail.query(action="arm_security")[0]["params"]["pin"] == "***"
    assert trail.summary() == {
        "total": 3,
        "by_outcome": {"ok": 1, "denied": 1, "error": 1},
        "by_actor": {"Ferhat": 2, "Ayşe": 1},
    }
    with pytest.raises(ValueError):
        trail.record("x", "admin", "y", outcome="maybe")


def test_csv_export_escapes_formulas():
    trail = AuditTrail(InMemoryEventStore())
    trail.record('=HYPERLINK("evil")', "admin", "create_room", {"name": "+cmd"})
    rows = list(csv.DictReader(io.StringIO(AuditTrail.to_csv(trail.query()))))
    assert rows[0]["actor"].startswith("'=") and rows[0]["params"] == "name=+cmd"  # 'n' ile başlar → güvenli


@pytest.fixture
def home():
    c = build_container(SettingsData(simulation=False, exit_delay_seconds=0))

    def as_(token):
        return AuthorizationProxy(c.facade, c.facade.authenticate(token), audit=c.audit)

    return c, as_


def test_proxy_records_success_denial_and_error(home):
    c, as_ = home
    as_("admin-token").control_device("light-salon", "power", True)
    with pytest.raises(PermissionDeniedError):
        as_("guest-token").delete_rule("night-entry-light")
    with pytest.raises(InvalidPinError):
        as_("member-token").arm_security("away", "0000")
    rows = c.audit.query()
    assert [(r["actor"], r["action"], r["outcome"]) for r in rows[:3]] == [
        ("Aile Üyesi", "arm_security", "error"),
        ("Misafir", "delete_rule", "denied"),
        ("Ferhat", "control_device", "ok"),
    ]
    assert rows[0]["params"]["pin"] == "***" and rows[0]["error_code"] == "INVALID_PIN"


def test_read_only_calls_are_not_audited(home):
    c, as_ = home
    as_("guest-token").list_devices()
    as_("guest-token").dashboard()
    assert c.audit.query() == []


def test_self_service_presence_is_audited(home):
    c, as_ = home
    user = as_("member-token")
    user.set_my_presence(user.user.id, False)
    assert c.audit.query()[0]["action"] == "set_my_presence"


def test_proxy_without_audit_still_works():
    c = build_container(SettingsData(simulation=False))
    user, _ = User.create("x", "X", Role.ADMIN)
    AuthorizationProxy(c.facade, user).control_device("light-salon", "power", True)
