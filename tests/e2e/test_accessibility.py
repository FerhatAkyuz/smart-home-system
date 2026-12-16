"""Erişilebilirlik (WCAG 2.1 AA) — axe-core taraması ve klavye senaryoları.

axe-core otomatik bulunabilen sorunların ~%57'sini yakalar; geri kalanı
(klavyeyle gezinme, odak yönetimi) aşağıdaki senaryo testleriyle denetlenir.

pip install -e ".[e2e]" && playwright install chromium
"""

import pytest

playwright = pytest.importorskip("playwright.sync_api")
axe_module = pytest.importorskip("axe_playwright_python.sync_playwright")

VIEWS = ["dashboard", "devices", "scenes", "rules", "energy", "security", "notifications", "events", "users"]
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # pragma: no cover - tarayıcı indirilmemiş
            pytest.skip(f"Chromium yok: {exc}")
        yield b
        b.close()


@pytest.fixture
def page(browser, server):
    pg = browser.new_page(viewport={"width": 1280, "height": 900})
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(server[0])
    yield pg
    assert errors == []
    pg.close()


def _login(pg) -> None:
    pg.click("button[data-token=admin-token]")
    pg.wait_for_selector("#stats .stat")


def _violations(pg) -> list[str]:
    result = axe_module.Axe().run(pg, options={"runOnly": {"type": "tag", "values": WCAG_TAGS}})
    return [
        f"{v['id']} ({v['impact']}): {v['help']} → {[n['target'] for n in v['nodes'][:3]]}"
        for v in result.response["violations"]
    ]


def test_login_screen_has_no_wcag_violations(page):
    assert _violations(page) == []


@pytest.mark.parametrize("view", VIEWS)
def test_every_view_has_no_wcag_violations(page, view):
    _login(page)
    page.click(f"nav a[data-view={view}]")
    page.wait_for_timeout(400)  # görünüm verisini yüklesin
    assert _violations(page) == []


def test_menu_is_reachable_and_usable_with_keyboard_only(page):
    _login(page)
    page.focus("nav a[data-view=dashboard]")
    for _ in range(4):  # Panel → Cihazlar → Sahneler → Otomasyon → Enerji
        page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.dataset.view") == "energy"
    page.keyboard.press("Enter")
    page.wait_for_selector("#view-energy:not(.hidden)")
    assert page.evaluate("document.activeElement.id") == "view-title"  # odak yeni sayfanın başlığında
    assert page.get_attribute("nav a[data-view=energy]", "aria-current") == "page"
    assert page.url.endswith("#energy")


def test_skip_link_jumps_over_the_menu(page):
    _login(page)
    page.reload()  # sayfaya yeni gelmiş klavye kullanıcısı: ilk Tab
    page.wait_for_selector("#stats .stat")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip-link"
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main-content"


def test_deep_link_opens_requested_view(page, server):
    _login(page)
    page.goto(server[0] + "/#security")
    page.wait_for_selector("#view-security:not(.hidden)")
    assert page.text_content("#view-title") == "Güvenlik"


def test_device_controls_have_meaningful_names(page):
    _login(page)
    page.click("nav a[data-view=devices]")
    page.wait_for_selector("input[data-id=light-salon][data-attr=brightness]")
    assert (
        page.get_attribute("input[data-id=light-salon][data-attr=brightness]", "aria-label") == "Salon Avize parlaklığı"
    )
    assert page.get_attribute("input[data-id=light-salon][data-attr=power]", "aria-label") == "Salon Avize: açık"
