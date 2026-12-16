"""Tedarik zinciri uygunluk testleri (ADR-0027).

Kilit dosyası ve Docker imajı kuralları belgede kalırsa aşınır: biri
``pyproject.toml``'a bağımlılık ekleyip ``make lock``'u unutur, imaj
hash doğrulaması olmadan kurulur. Bu testler bunu CI'da yakalar.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "requirements.lock"
PIN = re.compile(r"^([A-Za-z0-9_.\-]+)==([^\s\\]+)")


def _locked() -> dict[str, tuple[Version, int]]:
    """paket → (sabit sürüm, hash sayısı)"""
    pins: dict[str, tuple[Version, int]] = {}
    current = None
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        match = PIN.match(line)
        if match:
            current = canonicalize_name(match.group(1))
            pins[current] = (Version(match.group(2)), 0)
        elif current and "--hash=sha256:" in line:
            version, count = pins[current]
            pins[current] = (version, count + 1)
    return pins


def _runtime_requirements() -> list[Requirement]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return [Requirement(r) for r in data["project"]["dependencies"]]


def test_every_runtime_dependency_is_pinned_and_satisfies_pyproject():
    locked = _locked()
    for req in _runtime_requirements():
        name = canonicalize_name(req.name)
        assert name in locked, f"{req.name} requirements.lock'ta yok — 'make lock' çalıştırın"
        version, _ = locked[name]
        assert req.specifier.contains(version, prereleases=True), (
            f"{req.name}=={version} pyproject.toml'daki '{req.specifier}' kısıtını karşılamıyor — 'make lock'"
        )


def test_every_locked_package_has_a_hash():
    missing = [name for name, (_, hashes) in _locked().items() if hashes == 0]
    assert not missing, f"Hash'siz paketler: {missing}"


def test_docker_image_installs_with_hash_verification():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--require-hashes -r /tmp/requirements.lock" in dockerfile
    assert "--no-deps" in dockerfile  # uygulama tekerleği bağımlılık çözümlemesini atlar
    assert re.search(r"^USER \w+", dockerfile, re.M), "imaj root olmayan kullanıcıyla çalışmalı"


def test_dependabot_watches_all_ecosystems():
    config = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    for ecosystem in ("pip", "github-actions", "docker"):
        assert f"package-ecosystem: {ecosystem}" in config


def test_security_policy_exists():
    policy = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "Güvenlik açığı bildirimi" in policy
