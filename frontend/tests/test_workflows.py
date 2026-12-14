"""Parcours navigateur optionnel. Lancer pytest frontend/tests/test_workflows.py.

FastAPI, SQLite, TOTP et les décisions de fusion sont réels. L’extraction
des captures et les scores bruts utilisent des doubles déterministes.
"""

import re

import pyotp
import pytest

from backend.app.security.rbac import Role
from backend.tests.test_api_end_to_end import PASSWORD
from frontend.tests.browser_support import browser_engine, capture, click, setup_checks

# L'extracteur de test accepte des octets arbitraires. Aucun fichier local n'est lu.
SAMPLE = {"name": "synthetic.png", "mimeType": "image/png", "buffer": b"synthetic"}
SUMMARY = "Résumé fictif du scénario navigateur"


def test_five_roles_through_browser(site):
    playwright = pytest.importorskip("playwright.sync_api")
    expect = playwright.expect
    origin, seeds, repository = site
    errors = []

    def login(browser, role, menu):
        page = browser.new_page(viewport={"width": 1366, "height": 900}, locale="fr-FR")
        setup_checks(page)
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: errors.append(error.message[:160]))
        page.goto(origin)
        page.locator("#staff-id").fill("STAFF_" + role.value)
        page.locator("#password").fill(PASSWORD)
        click(page, "Continuer vers le TOTP")
        page.locator("#mfa-code").wait_for()
        page.locator("#mfa-code").fill(pyotp.TOTP(seeds[role]).now())
        with page.expect_response(lambda res: "/dashboard/overview?" in res.url) as overview:
            click(page, "Vérifier et ouvrir la session")
        assert overview.value.ok
        click(page.get_by_role("navigation", name="Navigation principale"), menu)
        return page

    def enroll(page, patient):
        page.locator("#enroll-patient-id").fill(patient)
        click(page, "Créer le patient")
        expect(page.get_by_text("Patient créé", exact=True)).to_be_visible()
        page.locator("#enroll-gallery-id").fill("GAL_MAIN")
        face = page.locator("#enroll-face")
        face.set_input_files({"name": "invalide.txt", "mimeType": "text/plain", "buffer": b"x"})
        expect(page.get_by_text("Format non accepté", exact=False)).to_be_visible()
        face.set_input_files(SAMPLE)
        click(page, "Retirer la capture de visage")
        expect(face).to_have_value("")
        face.set_input_files(SAMPLE)
        click(page, "Enrôler les captures")
        ref = page.get_by_text(re.compile(r"^REF_[a-f0-9]+$"))
        expect(ref).to_be_visible()
        expect(face).to_have_value("")
        return ref.inner_text()

    def authorize_and_search(doctor, agent, modality="face"):
        doctor.locator("#medical-reason").fill("Motif fictif de recherche")
        with doctor.expect_response(origin + "/emergencies/authorizations") as response:
            click(doctor, "Émettre l’autorisation")
        assert response.value.ok
        code = doctor.get_by_text(re.compile(r"^AUTH_[a-f0-9]+$")).inner_text()
        click(agent, "Actualiser le statut")
        expect(agent.get_by_text("Autorisation disponible", exact=True)).to_be_visible()
        agent.locator("#search-authorization").fill(code)
        inputs = ["face", "fingerprint"] if modality == "both" else [modality]
        for name in inputs:
            agent.locator("#search-" + name).set_input_files(SAMPLE)
        with agent.expect_response(origin + "/emergencies/search") as search:
            click(agent, "Lancer la recherche")
        assert search.value.ok, (search.value.status, search.value.json().get("error"))
        expect(agent.get_by_text("Autorisation utilisée", exact=True)).to_be_visible()
        for name in inputs:
            expect(agent.locator("#search-" + name)).to_have_value("")
        click(agent, "Actualiser le statut")
        expect(agent.get_by_text("Autorisation utilisée", exact=True)).to_be_visible()
        click(doctor, "Actualiser les résultats")

    with playwright.sync_playwright() as engine:
        browser = browser_engine(engine).launch()
        try:
            enrollment = login(browser, Role.ENROLLMENT_AGENT, "Nouveau patient")
            capture(enrollment, "enrolement")
            reference = enroll(enrollment, "PAT_001")
            click(enrollment, "Suspendre")
            expect(enrollment.locator("tbody")).to_contain_text("Suspendu")
            click(enrollment, "Réactiver")
            expect(enrollment.locator("tbody")).to_contain_text("Actif")
            repository.create_medical_summary(
                patient_id="PAT_001", hospital_id="HOP_DEMO", emergency_notes=SUMMARY,
            )

            agent = login(browser, Role.EMERGENCY_AGENT, "Nouveau cas")
            agent.locator("#case-gallery").fill("GAL_MAIN")
            agent.locator("#case-id").fill("CASE_01")
            click(agent, "Ouvrir le cas")
            expect(agent.get_by_text("Autorisation requise", exact=True)).to_be_visible()

            capture(agent, "urgence")
            doctor = login(browser, Role.DOCTOR, "Décisions médicales")
            doctor.locator("#doctor-case-id").fill("CASE_01")
            click(doctor, "Consulter le cas")
            expect(doctor.locator("#medical-reason")).to_be_visible()
            expect(doctor.get_by_text("Consultez un cas ouvert", exact=False)).to_have_count(0)
            expect(doctor.locator("#summary-reason")).to_have_count(0)
            capture(doctor, "medecin")
            authorize_and_search(doctor, agent)
            for page in (agent, doctor):
                expect(page.get_by_text("Identité candidate non confirmée", exact=True)).to_be_visible()
                expect(page.get_by_text("face_cosine_similarity", exact=False)).to_be_visible()
                expect(page.get_by_text(SUMMARY)).to_have_count(0)

            doctor.locator("#summary-reason").fill("Motif distinct et fictif")
            click(doctor, "Autoriser l’accès au résumé")
            click(doctor, "Lire le résumé fictif")
            expect(doctor.get_by_text(SUMMARY)).to_be_visible()
            click(doctor, "Masquer le résumé")
            expect(doctor.get_by_text(SUMMARY)).to_have_count(0)
            enrollment.locator("#enroll-fingerprint").set_input_files(SAMPLE)
            click(enrollment, "Enrôler les captures")
            expect(enrollment.locator("tbody")).to_contain_text("Empreinte")
            authorize_and_search(doctor, agent, "both")
            expect(agent.get_by_text("Visage et empreinte", exact=True)).to_be_visible()
            expect(doctor.get_by_text("Visage et empreinte", exact=True)).to_be_visible()

            # Deux références au même score rendent le second résultat ambigu.
            enroll(enrollment, "PAT_002")
            authorize_and_search(doctor, agent)
            for page in (agent, doctor):
                expect(page.get_by_text("Résultat inconclusif", exact=True)).to_be_visible()
            expect(doctor.locator("#summary-reason")).to_have_count(0)

            # Revenir au premier résultat puis changer à nouveau de résultat.
            choices = doctor.locator("#summary-result-id")
            choices.select_option(index=1)
            expect(doctor.locator("#summary-reason")).to_be_visible()
            choices.select_option(index=0)
            expect(doctor.locator("#summary-reason")).to_have_count(0)
            enrollment.once("dialog", lambda dialog: dialog.dismiss())
            click(enrollment, "Révoquer")
            expect(enrollment.locator("tbody")).to_contain_text("Actif")
            enrollment.once("dialog", lambda dialog: dialog.accept())
            click(enrollment, "Révoquer")
            expect(enrollment.locator("tbody")).to_contain_text("Révoqué")
            click(enrollment.locator(".workflow-choices"), "Patient existant")
            enrollment.locator("#lookup-patient-id").fill("PAT_002")
            click(enrollment, "Charger le patient")
            expect(enrollment.get_by_text("Patient sélectionné")).to_be_visible()
            enrollment.locator("#enroll-gallery-id").fill("GAL_MAIN")
            click(enrollment, "Enrôler les captures")
            expect(enrollment.get_by_role("alert")).to_contain_text("au moins une capture")
            for _ in range(2):
                finger = enrollment.locator("#enroll-fingerprint")
                finger.set_input_files(SAMPLE)
                click(enrollment, "Retirer la capture de doigt")
                expect(finger).to_have_value("")
                finger.set_input_files(SAMPLE)
                enrollment.locator("#enroll-replace").check()
                with enrollment.expect_response(origin + "/patients/PAT_002/enroll") as enrolled:
                    click(enrollment, "Enrôler les captures")
                assert enrolled.value.ok
                expect(enrollment.locator("#enroll-replace")).not_to_be_checked()
                expect(enrollment.locator("tbody")).to_contain_text("Empreinte")
            authorize_and_search(doctor, agent, "fingerprint")
            expect(agent.get_by_text("Empreinte seule", exact=True)).to_be_visible()
            admin = login(browser, Role.ADMIN, "Références")
            capture(admin, "administration")
            admin.locator("#admin-reference-id").fill(reference)
            admin.locator("#admin-reference-status").select_option("suspended")
            admin.once("dialog", lambda dialog: dialog.dismiss())
            click(admin, "Suspendre la référence")
            assert repository.get_reference(reference).status == "active"
            admin.once("dialog", lambda dialog: dialog.accept())
            click(admin, "Suspendre la référence")
            expect(admin.get_by_text("Suspendu", exact=True)).to_be_visible()
            for target, verb, expected in [
                ("active", "Réactiver", "Actif"), ("revoked", "Révoquer", "Révoqué"),
                ("deleted", "Supprimer", "Supprimé"),
            ]:
                admin.locator("#admin-reference-status").select_option(target)
                admin.once("dialog", lambda dialog: dialog.accept())
                click(admin, verb + " la référence")
                expect(admin.get_by_text(expected, exact=True)).to_be_visible()
                assert repository.get_reference(reference).status == target
            admin.locator("#admin-staff-id").fill("STAFF_enrollment_agent")
            admin.locator("#admin-staff-status").select_option("suspended")
            admin.once("dialog", lambda dialog: dialog.accept())
            click(admin, "Suspendre le compte")
            expect(admin.get_by_text("Compte mis à jour.", exact=True)).to_be_visible()
            click(enrollment.get_by_role("navigation"), "Vue d’ensemble")
            expect(enrollment.locator("#staff-id")).to_be_visible()
            expect(enrollment.get_by_role("alert")).to_contain_text("Session expirée")
            admin.locator("#admin-staff-status").select_option("active")
            admin.once("dialog", lambda dialog: dialog.accept())
            click(admin, "Réactiver le compte")
            expect(admin.get_by_text("Compte mis à jour.", exact=True)).to_be_visible()

            audit = login(browser, Role.AUDITOR, "Journal d’audit")
            expect(audit.get_by_text("Chaîne d’audit vérifiée", exact=True)).to_be_visible()
            click(audit, "Suivant")
            click(audit, "Précédent")
            audit.locator("#audit-case").fill("CASE_01")
            audit.locator("#audit-action").select_option("summary_accessed")
            audit.locator("#audit-outcome").select_option("success")
            expect(audit.locator("tbody tr")).to_have_count(1)
            expect(audit.get_by_role("cell", name="Résumé consulté", exact=True)).to_be_visible()
            expect(audit.get_by_role("cell", name="CASE_01", exact=True)).to_be_visible()
            expect(audit.get_by_text(SUMMARY)).to_have_count(0)
            capture(audit, "audit")
            audit.locator("#audit-date").fill("2030-12-31")
            expect(audit.get_by_text("Aucun événement", exact=False)).to_be_visible()
            audit.locator("#audit-end").fill("2000-01-01")
            expect(audit.get_by_role("alert")).to_contain_text("date de début")
            click(audit, "Réinitialiser les filtres")
            expect(audit.locator("tbody tr")).to_have_count(12)
            first = audit.locator("tbody tr").first.inner_text()
            click(audit, "Plus récents en premier")
            assert audit.locator("tbody tr").first.inner_text() != first
            click(audit, "Plus anciens en premier")
            audit.locator("#audit-case").fill("CASE_01")
            click(audit, "Actualiser")
            expect(audit.get_by_text("Chaîne d’audit vérifiée", exact=True)).to_be_visible()
            expect(audit.locator("#audit-case")).to_have_value("CASE_01")
            for page in (enrollment, agent, doctor, admin, audit):
                page.set_viewport_size({"width": 390, "height": 844})
                expect(page.get_by_role("main")).to_be_visible()
                overflow = page.evaluate("""async () => {
                    await new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)));
                    if (document.documentElement.scrollWidth <= innerWidth) return [];
                    const elements = [...document.querySelectorAll('body *')].filter(el =>
                        el.getBoundingClientRect().right > innerWidth || el.scrollWidth > el.clientWidth + 1)
                        .map(el => [el.tagName, el.id, String(el.className), el.clientWidth, el.scrollWidth]).slice(-12);
                    return [document.documentElement.scrollWidth, ...elements];
                }""")
                if overflow:
                    pytest.fail(f"{page.title()} {overflow}")
            click(audit, "Menu principal")
            with audit.expect_response(origin + "/auth/logout") as logout:
                click(audit, "Se déconnecter")
            assert logout.value.ok
            expect(audit.locator("#staff-id")).to_be_visible()
            assert not errors
        finally:
            browser.close()
