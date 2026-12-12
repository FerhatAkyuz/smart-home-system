"""Mimari uygunluk (fitness) testleri.

``docs/02-mimari.md``'deki bağımlılık kuralı yalnızca belgede kalırsa
zamanla aşınır: bir geliştirici aceleyle ``application`` içinden
``sqlite3`` import eder ve kimse fark etmez. Bu testler kaynak kodun
import ifadelerini AST ile tarar ve kural ihlalinde CI'ı kırar.

Kurallar
--------
1. ``domain`` yalnızca standart kütüphaneyi ve kendini import eder.
2. ``application`` yalnızca ``domain``'i ve kendini import eder;
   framework (FastAPI, Pydantic, uvicorn) ve G/Ç kütüphaneleri (sqlite3)
   kullanamaz.
3. ``infrastructure`` ``api``'yi import edemez.
4. ``api`` ``domain``/``application``'a ve yalnızca composition root
   (``infrastructure.container``, ``infrastructure.config``) üzerinden
   altyapıya erişir; repository/adaptörleri doğrudan tanımaz.
5. Router'lar facade'a yalnızca ``AuthorizationProxy`` üzerinden ulaşır.
6. Paketler arasında döngüsel import yoktur.
"""

from __future__ import annotations

import ast
import sys
from collections import defaultdict
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "smarthome"
STDLIB = set(sys.stdlib_module_names)


def module_name(path: Path) -> str:
    rel = path.relative_to(SRC.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imports_of(path: Path) -> set[str]:
    """Modülün import ettiği tam modül adları (TYPE_CHECKING blokları hariç)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()

    class Visitor(ast.NodeVisitor):
        def visit_If(self, node: ast.If) -> None:
            test = node.test
            if (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or \
               (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"):
                for child in node.orelse:
                    self.visit(child)
                return  # yalnızca tip ipucu: çalışma zamanı bağımlılığı değil
            self.generic_visit(node)

        def visit_Import(self, node: ast.Import) -> None:
            found.update(alias.name for alias in node.names)

        def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
            if node.module and node.level == 0:
                found.add(node.module)

    Visitor().visit(tree)
    return found


MODULES = {module_name(p): imports_of(p) for p in SRC.rglob("*.py")}


def layer(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else "root"


def is_stdlib(module: str) -> bool:
    return module.split(".")[0] in STDLIB


def violations(source_layer: str, allowed) -> list[str]:
    out = []
    for mod, deps in MODULES.items():
        if layer(mod) != source_layer:
            continue
        for dep in deps:
            if not allowed(dep):
                out.append(f"{mod} → {dep}")
    return sorted(out)


def test_modules_were_discovered():
    assert len(MODULES) > 40
    assert {"domain", "application", "infrastructure", "api"} <= {layer(m) for m in MODULES}


def test_domain_depends_on_nothing_but_stdlib():
    bad = violations("domain", lambda d: is_stdlib(d) or d.startswith("smarthome.domain"))
    assert bad == [], "domain katmanı dış bağımlılık içeriyor:\n" + "\n".join(bad)


def test_application_depends_only_on_domain():
    forbidden_stdlib = {"sqlite3", "socket", "http", "urllib", "asyncio"}

    def allowed(dep: str) -> bool:
        if dep.startswith(("smarthome.domain", "smarthome.application")):
            return True
        return is_stdlib(dep) and dep.split(".")[0] not in forbidden_stdlib

    bad = violations("application", allowed)
    assert bad == [], "application katmanı altyapıya/framework'e bağımlı:\n" + "\n".join(bad)


def test_infrastructure_does_not_know_presentation():
    bad = violations("infrastructure", lambda d: not d.startswith("smarthome.api"))
    assert bad == [], "\n".join(bad)


def test_api_reaches_infrastructure_only_via_composition_root():
    allowed_infra = ("smarthome.infrastructure.container", "smarthome.infrastructure.config")

    def allowed(dep: str) -> bool:
        return not dep.startswith("smarthome.infrastructure") or dep.startswith(allowed_infra)

    bad = violations("api", allowed)
    assert bad == [], "api katmanı adaptörleri doğrudan kullanıyor:\n" + "\n".join(bad)


@pytest.mark.parametrize("router", sorted(m for m in MODULES if m.startswith("smarthome.api.routers.")
                                          and not m.endswith("__init__")))
def test_routers_never_touch_facade_directly(router):
    deps = MODULES[router]
    assert "smarthome.application.facade" not in deps
    if router.endswith(("devices", "automation", "system")):
        assert "smarthome.application.access" in deps  # yetki proxy'si üzerinden


def test_no_cyclic_imports_between_layers():
    graph: dict[str, set[str]] = defaultdict(set)
    for mod, deps in MODULES.items():
        for dep in deps:
            if dep.startswith("smarthome.") and layer(dep) != layer(mod):
                graph[layer(mod)].add(layer(dep))
    # api → application → domain; infrastructure → application → domain
    for a, targets in graph.items():
        for b in targets:
            assert a not in graph.get(b, set()), f"Katmanlar arası döngü: {a} ⇄ {b}"
