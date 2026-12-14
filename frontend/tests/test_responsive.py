"""Contrôle des pages du site en clair et en sombre, serveur et base en mémoire."""
import os
from pathlib import Path
from urllib.parse import urlsplit

import pyotp
import pytest

from backend.app.security.rbac import Role
from backend.tests.test_api_end_to_end import PASSWORD
from frontend.tests.browser_support import browser_engine, click

ROUTES = {
    Role.EMERGENCY_AGENT: [("Nouveau cas", "urgence"), ("Rechercher un cas", "cas")],
    Role.ENROLLMENT_AGENT: [("Nouveau patient", "enrolement"), ("Patient existant", "patients")],
    Role.DOCTOR: [("Décisions médicales", "medecin")],
    Role.ADMIN: [("Comptes", "administration"), ("Références", "references")],
    Role.AUDITOR: [("Journal d’audit", "audit")],
}

GEOMETRY = """async () => {
  await document.fonts.ready;
  await new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)));
  const issues = [];
  if (document.documentElement.scrollWidth > innerWidth + 1) issues.push('page');
  const journal = document.querySelector('.card-body .table-wrap');
  if (journal && innerWidth <= 760 && journal.scrollWidth > journal.clientWidth + 1)
    issues.push('tableau tronqué');
  for (const el of document.querySelectorAll(
    '.card, .metric-top, .service-item, .topbar, .sidebar, .auth-card, .recent-row, .dialog, .choice, .workflow-choices, .status-pill, .field, .overview-heading, .comparison, button, .actor-info')) {
    if (el.clientWidth && el.scrollWidth > el.clientWidth + 2)
      issues.push([el.className,el.scrollWidth-el.clientWidth]);
  }
  for (const icon of document.querySelectorAll('svg use')) {
    if (icon.parentElement.clientWidth && !icon.getBBox().width) issues.push(icon.getAttribute('href'));
  }
  return [...new Set(issues.map(i => JSON.stringify(i)))];
}"""


def test_pages_and_themes(site):
    playwright = pytest.importorskip("playwright.sync_api")
    origin, seeds, repository = site
    repository.create_emergency_case("CAS_TEST", "HOP_DEMO", gallery_id="GAL_MAIN")
    problems = []
    folder = os.getenv("BIOMED_MATRIX_DIR")

    def inspect(name):
        for width, height in [(1366, 860), (1024, 768), (768, 1024), (390, 844), (320, 640)]:
            page.set_viewport_size({"width": width, "height": height})
            for theme in ["light", "dark"]:
                if page.locator("html").get_attribute("data-theme") != theme:
                    click(page, "Changer de thème")
                assert page.locator("html").get_attribute("data-theme") == theme
                issues = page.evaluate(GEOMETRY)
                if issues:
                    problems.append((name, width, theme, issues))
                if folder:
                    page.mouse.move(0, 0)
                    page.screenshot(path=Path(folder) / f"{name}-{width}-{theme}.png", full_page=True)
        page.set_viewport_size({"width": 1366, "height": 860})

    with playwright.sync_playwright() as runtime:
        browser = browser_engine(runtime).launch()
        try:
            for role, routes in ROUTES.items():
                page = browser.new_page(viewport={"width": 1366, "height": 860}, locale="fr-FR",
                                        color_scheme="light", reduced_motion="reduce")
                page.set_default_timeout(6500)
                page.on("pageerror", lambda e, role=role: problems.append(("JS", role.value, e.message[:160])))
                page.on("console", lambda msg: problems.append(("console", msg.text[:130]))
                        if msg.type == "error" else None)
                page.on("response", lambda res: problems.append((res.status, urlsplit(res.url).path))
                        if res.status >= 400 else None)
                page.on("requestfailed", lambda req: problems.append(("réseau", urlsplit(req.url).path))
                        if "abort" not in str(req.failure).lower() else None)
                page.goto(origin)
                page.locator("#staff-id").wait_for()
                if role == Role.EMERGENCY_AGENT:
                    inspect("connexion")
                page.locator("#staff-id").fill("STAFF_" + role.value)
                page.locator("#password").fill(PASSWORD)
                click(page, "Continuer vers le TOTP")
                page.locator("#mfa-code").wait_for()
                if role == Role.EMERGENCY_AGENT:
                    inspect("verification")
                page.locator("#mfa-code").fill(pyotp.TOTP(seeds[role]).now())
                click(page, "Vérifier et ouvrir la session")
                page.get_by_text("Services en ligne").wait_for()
                assert page.locator(".metric").count() == 4
                inspect("tableau-" + role.value)
                if role == Role.EMERGENCY_AGENT:
                    click(page, "Explorer")
                    page.locator("button.recent-row").first.wait_for()
                    inspect("activite")
                for link, route in routes:
                    click(page.get_by_role("navigation"), link)
                    assert page.url.endswith("#" + route)
                    if route == "audit":
                        page.locator("tbody tr").first.wait_for()
                    if route in ("administration", "references"):
                        field = "staff" if route == "administration" else "reference"
                        assert page.locator(".card input").first.get_attribute("id") == f"admin-{field}-id"
                    inspect(route)
                page.close()
        finally:
            browser.close()
    if problems:
        pytest.fail(str(problems)[:3000])
