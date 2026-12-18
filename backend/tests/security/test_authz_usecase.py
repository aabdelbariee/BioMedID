"""Non-régression des corrections E2 du cas d'usage « 1 hôpital, 1:N » (§3.a–d).

Prouve : liaison autorisation (case_id + agent désigné + hôpital + finalité),
cycle de vie pending/active/consumed/expired/revoked, consommation différée
(une capture de mauvaise qualité ne consomme pas), séparation médecin/agent.
"""
from __future__ import annotations

import time

import pytest

from backend.app.security.audit import AuditLogger
from backend.app.security.authorizations import AuthorizationService
from backend.app.security.config import SecuritySettings
from backend.app.security.db import open_security_db
from backend.app.security.errors import (
    AuthorizationAlreadyUsedError,
    AuthorizationError,
    AuthorizationExpiredError,
    SearchNotAuthorizedError,
)
from backend.app.security.models import Actor
from backend.app.security.rbac import Role

DOCTOR = Actor(staff_id="STF_doc", role=Role.DOCTOR, mfa_satisfied=True, hospital_id="HOP_CASA")
AGENT = Actor(staff_id="STF_ag", role=Role.EMERGENCY_AGENT, mfa_satisfied=True, hospital_id="HOP_CASA")
OTHER_AGENT = Actor(staff_id="STF_ag2", role=Role.EMERGENCY_AGENT, mfa_satisfied=True, hospital_id="HOP_CASA")
AGENT_OTHER_HOSP = Actor(staff_id="STF_ag", role=Role.EMERGENCY_AGENT, mfa_satisfied=True, hospital_id="HOP_RABAT")


def _seed_doctor(conn, staff_id="STF_doc"):
    conn.execute(
        "INSERT INTO staff (staff_id, role, hospital_id, password_hash, mfa_secret_encrypted, status) "
        "VALUES (?, 'doctor', 'HOP_CASA', 'h', ?, 'active')",
        (staff_id, b"x"),
    )
    conn.commit()


@pytest.fixture()
def svc():
    settings = SecuritySettings.for_testing()
    conn = open_security_db(":memory:")
    _seed_doctor(conn)
    return AuthorizationService(conn, settings, AuditLogger(conn, settings)), conn


# --- §3.a : liaison agent désigné + hôpital + finalité ---
def test_agent_non_designe_refuse(svc):
    service, _ = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    # Un autre agent (même hôpital) ne peut pas utiliser cette autorisation.
    with pytest.raises(SearchNotAuthorizedError):
        service.verify_search_authorization("CASE_1", auth_id, OTHER_AGENT)
    # L'agent désigné, lui, passe.
    assert service.verify_search_authorization("CASE_1", auth_id, AGENT)["case_id"] == "CASE_1"


def test_autorisation_autre_hopital_refuse(svc):
    service, _ = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    with pytest.raises(SearchNotAuthorizedError):
        service.verify_search_authorization("CASE_1", auth_id, AGENT_OTHER_HOSP)


def test_finalite_et_hopital_enregistres(svc):
    service, conn = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    row = conn.execute(
        "SELECT hospital_id, purpose, agent_id FROM search_authorizations WHERE authorization_id=?",
        (auth_id,),
    ).fetchone()
    assert row["hospital_id"] == "HOP_CASA"
    assert row["purpose"] == "emergency_1n"
    assert row["agent_id"] == "STF_ag"


def test_expiration_par_defaut_dix_minutes(svc):
    service, conn = svc
    now = 1000.0
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", now=now)
    row = conn.execute(
        "SELECT issued_at, expires_at FROM search_authorizations WHERE authorization_id=?", (auth_id,)
    ).fetchone()
    assert row["expires_at"] - row["issued_at"] == 600  # 10 minutes


# --- §3.c : le médecin ne peut pas être l'agent de capture ---
def test_medecin_ne_peut_pas_se_designer_agent(svc):
    service, _ = svc
    with pytest.raises(AuthorizationError):
        service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_doc")


# --- §3.b : consommation différée, une mauvaise capture ne consomme pas ---
def test_verify_ne_consomme_pas(svc):
    service, conn = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    # Deux vérifications successives (ex. capture ratée puis reprise) : toujours active.
    service.verify_search_authorization("CASE_1", auth_id, AGENT)
    service.verify_search_authorization("CASE_1", auth_id, AGENT)
    status = conn.execute(
        "SELECT status FROM search_authorizations WHERE authorization_id=?", (auth_id,)
    ).fetchone()["status"]
    assert status == "active"  # une capture de mauvaise qualité n'a rien consommé


def test_consume_apres_verify_puis_reutilisation_refusee(svc):
    service, _ = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    service.verify_search_authorization("CASE_1", auth_id, AGENT)
    service.consume_search_authorization("CASE_1", auth_id, AGENT)  # capture exploitable
    with pytest.raises(AuthorizationAlreadyUsedError):
        service.consume_search_authorization("CASE_1", auth_id, AGENT)


# --- cycle de vie complet : pending -> active -> consumed ; revoked ; expired ---
def test_pending_puis_activation_puis_consommation(svc):
    service, conn = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag", pending=True)
    # Tant que pending : refus.
    with pytest.raises(SearchNotAuthorizedError):
        service.verify_search_authorization("CASE_1", auth_id, AGENT)
    service.activate_authorization(DOCTOR, auth_id)
    service.consume_search_authorization("CASE_1", auth_id, AGENT)
    assert conn.execute(
        "SELECT status FROM search_authorizations WHERE authorization_id=?", (auth_id,)
    ).fetchone()["status"] == "consumed"


def test_revocation_bloque_la_recherche(svc):
    service, conn = svc
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag")
    service.revoke_authorization(DOCTOR, auth_id)
    assert conn.execute(
        "SELECT status FROM search_authorizations WHERE authorization_id=?", (auth_id,)
    ).fetchone()["status"] == "revoked"
    with pytest.raises(AuthorizationAlreadyUsedError):
        service.verify_search_authorization("CASE_1", auth_id, AGENT)


def test_expiration_marque_le_statut(svc):
    service, conn = svc
    past = time.time() - 10
    auth_id = service.create_search_authorization(DOCTOR, "CASE_1", "urgence", agent_id="STF_ag", ttl=1, now=past)
    with pytest.raises(AuthorizationExpiredError):
        service.verify_search_authorization("CASE_1", auth_id, AGENT)
    assert conn.execute(
        "SELECT status FROM search_authorizations WHERE authorization_id=?", (auth_id,)
    ).fetchone()["status"] == "expired"
