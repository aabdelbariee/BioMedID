"""Test d'intégration de l'API FastAPI (E4), **sans torch** : parcours complet
visage ABSENT / empreinte présente (mode dégradé).

Prouve le câblage réel : connexion MFA → enrôlement (empreinte) → autorisation
médecin → recherche 1:N d'urgence → candidat non confirmé → 2e décision →
résumé → audit. Images d'empreinte SYNTHÉTIQUES étiquetées.
"""
from __future__ import annotations

import io
import time

import numpy as np
import pyotp
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.api.extractors import BiometricExtractors
from backend.app.api.main import AppContext, create_app
from backend.app.biohash.config import BioHashSettings
from backend.app.db.base import open_app_db
from backend.app.emergency.service import EmergencyService
from backend.app.enrollment.service import EnrollmentService
from backend.app.security.access import SecurityServices
from backend.app.security.auth import create_staff_account
from backend.app.security.config import SecuritySettings
from backend.app.security.db import open_security_db
from backend.app.security.rbac import Role

PASSWORD = "Correct-Horse-42"


def _fingerprint_png(seed: int = 1) -> bytes:
    size = 200
    yy, xx = np.mgrid[0:size, 0:size]
    ridges = 0.5 + 0.5 * np.sin(2 * np.pi * 0.1 * (xx * 0.8 + yy * 0.6))
    r = np.hypot(xx - size / 2, yy - size / 2)
    img = np.where(r < size * 0.45, ridges, 0.5)
    arr = (np.clip(img, 0, 1) * 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="L").save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def client_ctx():
    settings = SecuritySettings.for_testing()
    conn = open_security_db(":memory:")
    services = SecurityServices.build(conn, settings)
    secrets = {}
    for role in Role:
        secrets[role] = create_staff_account(conn, settings, staff_id=f"STF_{role.value}",
                                              role=role, password=PASSWORD, hospital_id="HOP_DEMO")
    biohash = BioHashSettings.from_key(b"K" * 32, hospital_id="HOP_DEMO")
    sf = open_app_db(":memory:")
    enrollment = EnrollmentService(sf, biohash, services.crypto, services.audit)
    emergency = EmergencyService(services, biohash, enrollment, sf)
    # Pas de moteur visage (torch absent) : extracteur visage non fourni.
    ctx = AppContext(services, biohash, enrollment, emergency, BiometricExtractors())
    return TestClient(create_app(ctx)), secrets


_n = {"i": 0}


def _h(token: str) -> dict:
    _n["i"] += 1
    return {"Authorization": f"Bearer {token}", "X-Request-Id": f"n{_n['i']}-{time.time()}",
            "X-Timestamp": str(time.time())}


def _login(client, secrets, role: Role) -> str:
    r1 = client.post("/auth/login", json={"staff_id": f"STF_{role.value}", "password": PASSWORD})
    assert r1.status_code == 200, r1.text
    partial = r1.json()["partial_token"]
    code = pyotp.TOTP(secrets[role]).now()
    r2 = client.post("/auth/mfa/verify", headers={"Authorization": f"Bearer {partial}"}, json={"code": code})
    assert r2.status_code == 200, r2.text
    return r2.json()["token"]


def test_health(client_ctx):
    client, _ = client_ctx
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["face_engine"] is False  # torch absent dans cet environnement


def test_parcours_api_empreinte_seule(client_ctx):
    client, secrets = client_ctx
    png = _fingerprint_png(1)

    # 1) Enrôlement (empreinte) par l'agent d'enrôlement.
    enr = _login(client, secrets, Role.ENROLLMENT_AGENT)
    r = client.post("/enrollments", headers=_h(enr),
                    data={"consent": "true", "notice_version": "v1", "vital_alerts": "allergie pénicilline"},
                    files={"fingerprint": ("f.png", png, "image/png")})
    assert r.status_code == 200, r.text
    patient_id = r.json()["patient_id"]
    assert r.json()["modalities"] == ["fingerprint"]

    # 2) Le médecin autorise (agent désigné).
    doc = _login(client, secrets, Role.DOCTOR)
    r = client.post("/emergencies/authorizations", headers=_h(doc),
                    json={"case_id": "CASE_1", "medical_reason": "urgence vitale",
                          "agent_id": "STF_emergency_agent"})
    assert r.status_code == 200, r.text
    auth_id = r.json()["authorization_id"]

    # 3) L'agent des urgences effectue le 1:N (même empreinte).
    agent = _login(client, secrets, Role.EMERGENCY_AGENT)
    r = client.post("/emergencies/search", headers=_h(agent),
                    data={"case_id": "CASE_1", "authorization_id": auth_id},
                    files={"fingerprint": ("q.png", png, "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["identity_status"] == "unconfirmed"
    assert body["mode"] == "degraded"
    assert body["candidate_id"] == patient_id
    assert body["outcome"] == "candidat_non_confirme"

    # 4) Décision 2 : accès résumé (provenance vérifiée) puis lecture minimale.
    r = client.post("/emergencies/CASE_1/summary-access", headers=_h(doc),
                    json={"candidate_id": patient_id, "reason": "corr. forte"})
    assert r.status_code == 200, r.text
    grant_id = r.json()["grant_id"]
    r = client.post("/emergencies/CASE_1/summary", headers=_h(doc),
                    data={"candidate_id": patient_id, "grant_id": grant_id})
    assert r.status_code == 200, r.text
    assert r.json()["vital_alerts"] == "allergie pénicilline"
    assert r.json()["identity_status"] == "unconfirmed"

    # 5) Audit lisible par l'auditeur, chaîne intacte.
    auditor = _login(client, secrets, Role.AUDITOR)
    r = client.get("/audit/events", headers=_h(auditor))
    assert r.status_code == 200
    actions = [e["action"] for e in r.json()["events"]]
    assert "authorization_created" in actions
    assert "search_performed" in actions


def test_recherche_sans_autorisation_refusee(client_ctx):
    client, secrets = client_ctx
    agent = _login(client, secrets, Role.EMERGENCY_AGENT)
    r = client.post("/emergencies/search", headers=_h(agent),
                    data={"case_id": "CASE_X", "authorization_id": "AUTH_bidon"},
                    files={"fingerprint": ("q.png", _fingerprint_png(1), "image/png")})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "SEARCH_NOT_AUTHORIZED"


def test_enrolement_sans_consentement_refuse(client_ctx):
    client, secrets = client_ctx
    enr = _login(client, secrets, Role.ENROLLMENT_AGENT)
    r = client.post("/enrollments", headers=_h(enr),
                    data={"consent": "false", "notice_version": "v1"},
                    files={"fingerprint": ("f.png", _fingerprint_png(1), "image/png")})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_INPUT"


def test_face_sans_moteur_renvoie_503(client_ctx):
    client, secrets = client_ctx
    enr = _login(client, secrets, Role.ENROLLMENT_AGENT)
    r = client.post("/enrollments", headers=_h(enr),
                    data={"consent": "true", "notice_version": "v1"},
                    files={"face": ("face.png", _fingerprint_png(1), "image/png")})
    assert r.status_code == 503  # moteur visage indisponible (torch absent)


def _flat_png() -> bytes:
    """Image uniforme : décodable mais rejetée par le contrôle qualité FingerCode."""
    buf = io.BytesIO()
    Image.fromarray(np.full((200, 200), 127, dtype=np.uint8), mode="L").save(buf, format="PNG")
    return buf.getvalue()


def test_capture_mauvaise_qualite_renvoie_422_pas_500(client_ctx):
    # Un rejet qualité à l'extraction doit être un 422 propre (recapture possible),
    # pas un 500 ; l'extraction précédant la consommation, l'autorisation n'est pas épuisée.
    client, secrets = client_ctx
    enr = _login(client, secrets, Role.ENROLLMENT_AGENT)
    r = client.post("/enrollments", headers=_h(enr),
                    data={"consent": "true", "notice_version": "v1"},
                    files={"fingerprint": ("f.png", _flat_png(), "image/png")})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_INPUT"


def test_horodatage_non_numerique_renvoie_422(client_ctx):
    client, secrets = client_ctx
    agent = _login(client, secrets, Role.EMERGENCY_AGENT)
    headers = _h(agent)
    headers["X-Timestamp"] = "pas-un-nombre"
    r = client.post("/emergencies/search", headers=headers,
                    data={"case_id": "CASE_T", "authorization_id": "AUTH_x"},
                    files={"fingerprint": ("q.png", _fingerprint_png(1), "image/png")})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "INVALID_INPUT"
