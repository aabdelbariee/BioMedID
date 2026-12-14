"""Vérification des liens, raccourcis, formulaires et historiques de navigation."""
import os
from pathlib import Path

import pyotp
import pytest

from backend.app.security.rbac import Role
from backend.tests.test_api_end_to_end import PASSWORD
from frontend.tests.browser_support import browser_engine, click


def test_navigation(site):
    playwright = pytest.importorskip("playwright.sync_api")
    origin, seeds, repository = site
    expect = playwright.expect
    errors = []
    repository.create_emergency_case("CAS_NAV", "HOP_DEMO", gallery_id="GAL_MAIN")
    with playwright.sync_playwright() as runtime:
        browser = browser_engine(runtime).launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="fr-FR")
            page.set_default_timeout(6000)
            page.on("pageerror", lambda error: errors.append(error.message[:160]))
            page.goto(origin)
            click(page, "Continuer vers le TOTP")
            expect(page.locator("#staff-id")).to_be_focused()
            click(page, "Afficher le mot de passe")
            expect(page.locator("#password")).to_have_attribute("type", "text")
            click(page, "Masquer le mot de passe")
            expect(page.locator("#password")).to_have_attribute("type", "password")
            for attempt in range(2):
                page.locator("#staff-id").fill("STAFF_emergency_agent")
                page.locator("#password").fill(PASSWORD)
                click(page, "Continuer vers le TOTP")
                page.locator("#mfa-code").wait_for()
                if attempt == 0:
                    page.locator("#mfa-code").fill("123")
                    click(page, "Vérifier et ouvrir la session")
                    expect(page.locator("#mfa-code")).to_be_visible()
                    click(page, "Revenir à la connexion")
            page.locator("#mfa-code").fill(pyotp.TOTP(seeds[Role.EMERGENCY_AGENT]).now())
            click(page, "Vérifier et ouvrir la session")
            page.get_by_text("Services en ligne").wait_for()
            page.locator(".skip-link").focus()
            page.keyboard.press("Enter")
            expect(page.locator("#main-content")).to_be_focused()
            page.locator(".search-button").click()
            query = page.get_by_role("searchbox")
            query.fill("terme introuvable")
            expect(page.get_by_text("Aucune page trouvée", exact=False)).to_be_visible()
            click(page, "Fermer")
            page.locator(".search-button").click()
            query.fill("activite")
            page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
            expect(page.locator("h1")).to_have_text("Activité récente")
            page.get_by_label("État", exact=True).select_option(label="Ouvert")
            page.locator("button.recent-row").first.click()
            expect(page.locator("#lookup-case-id")).to_have_value("CAS_NAV")
            expect(page.locator("#search-authorization")).to_be_visible()
            assert "CAS_NAV" not in page.url
            click(page.locator(".workflow-choices"), "Nouveau cas")
            expect(page.locator("#case-gallery")).to_be_visible()
            expect(page.locator(".nav-link[aria-current]")).to_have_text("Nouveau cas")
            assert page.url.endswith("#urgence")
            page.go_back()
            expect(page.locator("#lookup-case-id")).to_be_visible()
            page.go_forward()
            expect(page.locator("#case-gallery")).to_be_visible()
            page.locator(".brand").click()
            expect(page.locator("h1")).to_have_text("Tableau de bord")
            click(page.locator(".toolbar"), "Nouveau cas")
            page.locator("#case-id").fill("identifiant avec espaces")
            click(page, "Ouvrir le cas")
            assert not page.locator("#case-id").evaluate("node => node.validity.valid")
            click(page.locator(".workflow-choices"), "Cas existant")
            page.locator("#lookup-case-id").fill("CAS_NAV")
            click(page, "Charger le cas")
            expect(page.locator("#search-authorization")).to_be_visible()
            page.set_viewport_size({"width": 320, "height": 568})
            click(page, "Menu principal")
            expect(page.get_by_role("dialog")).to_be_visible()
            folder = os.getenv("BIOMED_MATRIX_DIR")
            if folder:
                page.screenshot(path=Path(folder) / "menu.png", animations="disabled")
            click(page, "Fermer le menu")
            click(page, "Menu principal")
            click(page, "Aide et raccourcis")
            if folder:
                page.screenshot(path=Path(folder) / "aide.png", animations="disabled")
            click(page, "Fermer")
            page.locator(".search-button").click()
            if folder:
                page.screenshot(path=Path(folder) / "recherche.png", animations="disabled")
            page.mouse.click(2, 2)
            expect(page.get_by_role("dialog")).to_have_count(0)
            click(page, "Menu principal")
            page.locator(".brand").click()
            expect(page.locator("h1")).to_have_text("Tableau de bord")
            expect(page.get_by_role("dialog")).to_have_count(0)
            assert not errors
        finally:
            browser.close()
