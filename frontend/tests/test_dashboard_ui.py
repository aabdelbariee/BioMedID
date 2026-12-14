"""Tests navigateur. BIOMED_SCREENSHOT_DIR active les captures synthétiques."""
from datetime import UTC, datetime, timedelta

import pyotp
import pytest

from backend.app.security.rbac import Role
from backend.tests.test_api_end_to_end import PASSWORD
from frontend.tests.browser_support import browser_engine, capture, click, setup_checks


def sample_week(repository):
    """Horodatages répartis sur une semaine dans la base en mémoire du test."""
    now = datetime.now(UTC).replace(microsecond=0)
    today = now.replace(hour=0, minute=0, second=0)
    for day, (cases, searches) in enumerate(zip(
        [15, 18, 22, 15, 18, 25, 21, 14, 21, 17, 27, 20, 29, 24],
        [9, 11, 13, 10, 9, 16, 11, 7, 13, 10, 18, 12, 20, 15], strict=True,
    )):
        for index in range(cases):
            when = today - timedelta(days=13 - day) + (now - today) * (index / cases)
            key = f"CAS-{day + 3:02}{index:02}"
            repository.create_emergency_case(key, "HOP_DEMO", gallery_id="GAL_MAIN", now=when)
            if (index + 1) * searches // cases > index * searches // cases:
                repository._conn.execute(
                    "INSERT INTO search_authorizations VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (key, key, "STAFF_doctor", "Simulation", when.timestamp(),
                     when.timestamp() + 300, "consumed", when.timestamp() + 60),
                )
                repository.record_search_result(
                    case_id=key, authorization_id=key, gallery_id="GAL_MAIN",
                    decision="inconclusive", mode="face_only", reason_code="NO_MATCH",
                    now=min(now, when + timedelta(minutes=1)),
                )
            if day < 13 or index < 15:
                repository.close_case(key, now=when + timedelta(minutes=4))


def test_dashboard(site):
    playwright = pytest.importorskip("playwright.sync_api")
    origin, seeds, repository = site
    expect = playwright.expect
    errors = []
    with playwright.sync_playwright() as runtime:
        browser = browser_engine(runtime).launch()
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 960}, locale="fr-FR",
                                    color_scheme="light", reduced_motion="reduce", has_touch=True)
            page.set_default_timeout(5000)
            setup_checks(page)
            page.on("pageerror", lambda exc: errors.append(exc.message[:160]))
            page.goto(origin)
            page.locator("#staff-id").wait_for()
            capture(page, "connexion")
            page.locator("#staff-id").fill("STAFF_emergency_agent")
            page.locator("#password").fill(PASSWORD)
            click(page, "Continuer vers le TOTP")
            page.locator("#mfa-code").fill(pyotp.TOTP(seeds[Role.EMERGENCY_AGENT]).now())
            click(page, "Vérifier et ouvrir la session")
            expect(page.locator(".plot .empty-state")).to_be_visible()
            click(page, "Étendre à 30 jours")
            expect(page.get_by_label("Période")).to_have_value("30")
            expect(page.get_by_role("button", name="Étendre à 30 jours")).to_have_count(0)
            page.get_by_label("Période").select_option("7")
            expect(page.get_by_role("button", name="Étendre à 30 jours")).to_be_visible()
            sample_week(repository)
            with page.expect_response(lambda r: "/dashboard/overview?" in r.url) as refreshed:
                click(page, "Actualiser")
            payload = refreshed.value.json()
            plot = page.get_by_role("slider")
            expect(plot).to_be_visible()
            expect(page.locator(".metric strong").first).to_have_text("152")
            assert [int(text) for text in page.locator(".metric strong").all_inner_texts()] == [
                sum(day["values"][0] for day in payload["daily"]),
                sum(day["values"][1] for day in payload["daily"]), 9, 0,
            ]
            expect(page.locator(".delta")).to_have_text(["+18", "+16"])
            expect(page.get_by_text("Services en ligne")).to_be_visible()
            capture(page, "dashboard")
            click(page, "Menu principal")
            expect(page.locator(".app-shell")).to_have_class("app-shell minimized")
            click(page, "Menu principal")
            click(page, "Aide et raccourcis")
            expect(page.get_by_role("dialog")).to_contain_text("Explorer le graphique")
            page.keyboard.press("Escape")
            page.route("**/health", lambda route: route.abort(), times=1)
            click(page, "Actualiser")
            expect(page.get_by_text("État inconnu")).to_be_visible()
            expect(page.locator(".metric strong").first).to_have_text("152")
            click(page, "Actualiser")
            expect(page.get_by_text("Services en ligne")).to_be_visible()
            plot.hover(position={"x": 33, "y": 75})
            expect(page.locator(".plot-detail")).to_contain_text("14")
            page.mouse.move(0, 0)
            plot.press("Home")
            expect(plot).to_have_attribute("aria-valuenow", "1")
            plot.press("ArrowRight")
            expect(page.locator(".plot-detail")).to_contain_text("21")
            plot.press("Escape")
            expect(page.locator(".plot-detail")).to_be_hidden()
            click(page, "Barres")
            expect(page.locator(".plot svg rect")).to_have_count(14)
            click(page, "Changer de thème")
            capture(page, "dashboard-sombre")
            click(page, "Tableau de valeurs")
            assert page.locator(".plot tbody").evaluate("""body => Array.from(body.rows,
                row => Array.from(row.cells).slice(1).map(cell => Number(cell.innerText)))""") == [
                    day["values"] for day in payload["daily"]]
            page.get_by_label("Période").select_option("30")
            expect(page.locator(".plot tbody tr")).to_have_count(30)
            click(page, "Cas créés")
            expect(page.locator(".plot thead th")).to_have_count(2)
            with page.expect_response(lambda r: "/dashboard/overview?" in r.url):
                click(page, "Actualiser")
            expect(page.locator(".legend-item").first).to_have_attribute("aria-pressed", "false")
            expect(page.locator(".plot tbody tr")).to_have_count(30)
            click(page, "Changer de thème")
            click(page, "Courbes")
            page.get_by_label("Période").select_option("7")
            expect(page.locator(".plot circle")).to_have_count(14)
            for width in [1280, 1024, 800, 390, 320]:
                page.set_viewport_size({"width": width, "height": 844})
                page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
                page.wait_for_function("""() => document.querySelector('.plot svg').viewBox.baseVal.width
                    === document.querySelector('.plot').clientWidth""")
                if width == 390:
                    capture(page, "dashboard-mobile")
                    plot.tap(position={"x": 33, "y": 75})
                    expect(page.locator(".plot-detail")).to_contain_text("14")
            click(page, "Menu principal")
            expect(page.get_by_role("navigation")).to_be_visible()
            page.keyboard.press("Escape")
            page.keyboard.press("Control+k")
            page.get_by_role("searchbox").fill("CAS-1623")
            page.keyboard.press("Enter")
            expect(page.locator("#lookup-case-id")).to_have_value("CAS-1623")
            expect(page.locator("#search-face")).to_be_visible()
            assert "CAS-1623" not in page.url
            click(page, "Menu principal")
            click(page, "Activité récente")
            expect(page.locator(".recent-list > button")).to_have_count(8)
            page.get_by_role("searchbox").fill("CAS-1623")
            expect(page.locator(".recent-list > button")).to_have_count(2)
            page.route("**/dashboard/overview?*", lambda route: route.abort(), times=1)
            click(page, "Actualiser")
            expect(page.get_by_text("Chargement impossible")).to_be_visible()
            click(page, "Réessayer")
            expect(page.get_by_role("searchbox")).to_have_value("CAS-1623")
            expect(page.locator(".recent-list > button")).to_have_count(2)
            page.get_by_role("searchbox").fill("")
            expect(page.locator(".recent-list > button")).to_have_count(8)
            # La suspension du compte de test rend sa session invalide dès la prochaine requête.
            repository._conn.execute("UPDATE staff SET status='suspended' WHERE role='emergency_agent'")
            click(page, "Actualiser")
            expect(page.get_by_text("Session expirée.", exact=False)).to_be_visible()
            assert not errors
        finally:
            browser.close()
