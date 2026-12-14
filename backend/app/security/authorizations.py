"""Autorisation médicale de recherche et accès résumé — SEC-13, SEC-14, EF-19.

Deux décisions médicales **distinctes** :

1. ``create_search_authorization`` : un médecin actif (MFA) autorise, AVANT toute
   recherche, une recherche 1:N liée à un ``case_id`` précis, avec justification
   et expiration courte. Usage **unique**.
2. ``request_summary_access`` : seconde décision distincte du médecin pour
   consulter le résumé médical fictif d'un candidat **non ambigu**
   (``decision == "candidate"``), liée à ``case_id`` + ``candidate_id``.

``require_search_authorization`` est appelée **avant** l'extraction biométrique
par l'agent des urgences : elle vérifie et **consomme atomiquement**
l'autorisation (``UPDATE ... WHERE status='active' ... `` + ``rowcount == 1``),
ce qui empêche tout double usage, même en concurrence. Contrôle par objet
(anti-IDOR) : un ``case_id``/``authorization_id`` ne vaut que pour lui-même.
"""
from __future__ import annotations

import sqlite3
import time
import uuid
from datetime import UTC, datetime

from backend.app.security.audit import AuditAction, AuditLogger
from backend.app.security.config import SecuritySettings
from backend.app.security.errors import (
    AuthorizationAlreadyUsedError,
    AuthorizationError,
    AuthorizationExpiredError,
    InputValidationError,
    MfaRequiredError,
    SearchNotAuthorizedError,
)
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission, require_permission


class SummaryAccessError(AuthorizationError):
    code = "SUMMARY_ACCESS_DENIED"
    http_status = 403


def _require_mfa(actor: Actor) -> None:
    if not actor.mfa_satisfied:
        raise MfaRequiredError("Second facteur requis")


class AuthorizationService:
    """Gestion des autorisations médicales et des accès résumé (SQLite)."""

    def __init__(self, conn: sqlite3.Connection, settings: SecuritySettings, audit: AuditLogger):
        self._conn = conn
        self._settings = settings
        self._audit = audit

    def _check_case_scope(self, actor: Actor, case_id: str) -> None:
        """Vérifie le cas E4 quand le schéma métier est installé.

        E2 reste utilisable seul : dans cette configuration la table E4
        n'existe pas encore et la validation est laissée à la couche appelante.
        Dès que les deux schémas sont combinés, une autorisation ne peut plus
        viser un cas absent, fermé ou rattaché à un autre hôpital.
        """
        table = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'emergency_cases'"
        ).fetchone()
        if table is None:
            return
        row = self._conn.execute(
            "SELECT hospital_id, status FROM emergency_cases WHERE case_id = ?",
            (case_id,),
        ).fetchone()
        if row is None or row["hospital_id"] != actor.hospital_id or row["status"] != "open":
            raise SearchNotAuthorizedError("Aucune autorisation valide pour ce cas")

    def case_status(self, actor: Actor, case_id: str) -> dict:
        """Information indicative uniquement, sans divulguer le code de recherche."""
        require_permission(actor.role, Permission.SEARCH_1N)
        _require_mfa(actor)
        now = time.time()
        row = self._conn.execute(
            "SELECT a.status, a.expires_at FROM search_authorizations a "
            "JOIN emergency_cases c ON c.case_id = a.case_id "
            "JOIN staff s ON s.staff_id = a.doctor_id AND s.status = 'active' "
            "WHERE c.hospital_id = ? AND c.case_id = ? AND c.status = 'open' "
            "AND a.issued_at <= ? AND (a.status <> 'active' OR a.consumed_at IS NULL) "
            "ORDER BY (a.status = 'active' AND a.expires_at > ?) DESC, a.issued_at DESC LIMIT 1",
            (actor.hospital_id, case_id, now, now),
        ).fetchone()
        status, expiry = "none", None
        if row and row["status"] == "active":
            status = "active" if row["expires_at"] > now else "expired"
            expiry = datetime.fromtimestamp(row["expires_at"], UTC).isoformat()
        elif row and row["status"] == "consumed":
            status = "consumed"
        return {"authorization_status": status, "authorization_expires_at": expiry}

    @staticmethod
    def _resolve_ttl(ttl: int | None, default: int) -> int:
        if ttl is None:
            return default
        if isinstance(ttl, bool) or not isinstance(ttl, int) or ttl <= 0:
            raise InputValidationError("Durée d'autorisation invalide")
        return ttl

    # ------------------------------------------------------------------
    # Décision 1 : autorisation de recherche (médecin)
    # ------------------------------------------------------------------
    def create_search_authorization(
        self, doctor: Actor, case_id: str, medical_reason: str,
        *, ttl: int | None = None, now: float | None = None,
    ) -> str:
        require_permission(doctor.role, Permission.AUTHORIZE_SEARCH)
        _require_mfa(doctor)
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputValidationError("case_id obligatoire")
        if not isinstance(medical_reason, str) or not medical_reason.strip():
            raise InputValidationError("Justification médicale obligatoire")
        try:
            self._check_case_scope(doctor, case_id)
        except AuthorizationError as exc:
            self._audit.record(
                AuditAction.AUTHORIZATION_REFUSED,
                actor=doctor.staff_id,
                role=doctor.role,
                outcome="refused",
                reason_code=exc.code,
                case_id=case_id,
            )
            raise
        now = time.time() if now is None else now
        ttl = self._resolve_ttl(ttl, self._settings.authorization_ttl_seconds)
        authorization_id = "AUTH_" + uuid.uuid4().hex
        self._conn.execute(
            "INSERT INTO search_authorizations "
            "(authorization_id, case_id, doctor_id, medical_reason, issued_at, expires_at, status) "
            "VALUES (?, ?, ?, ?, ?, ?, 'active')",
            (authorization_id, case_id, doctor.staff_id, medical_reason, now, now + ttl),
        )
        self._conn.commit()
        self._audit.record(
            AuditAction.AUTHORIZATION_CREATED, actor=doctor.staff_id, role=doctor.role,
            outcome="success", case_id=case_id, authorization_id=authorization_id,
        )
        return authorization_id

    # ------------------------------------------------------------------
    # Vérification + consommation atomique (agent des urgences)
    # ------------------------------------------------------------------
    def require_search_authorization(
        self, case_id: str, authorization_id: str, agent: Actor, *, now: float | None = None,
    ) -> sqlite3.Row:
        """Vérifie et consomme l'autorisation AVANT toute extraction biométrique.

        Lève un refus précis (SEARCH_NOT_AUTHORIZED / AUTHORIZATION_EXPIRED /
        AUTHORIZATION_ALREADY_USED) sans jamais appeler le moteur.
        """
        require_permission(agent.role, Permission.SEARCH_1N)
        _require_mfa(agent)
        now = time.time() if now is None else now

        def _refuse(exc: AuthorizationError):
            self._audit.record(
                AuditAction.SEARCH_REFUSED, actor=agent.staff_id, role=agent.role,
                outcome="refused", reason_code=exc.code, case_id=case_id,
                authorization_id=authorization_id,
            )
            raise exc

        try:
            self._check_case_scope(agent, case_id)
        except AuthorizationError as exc:
            _refuse(exc)

        # Le médecin émetteur doit être encore actif.
        row = self._conn.execute(
            "SELECT * FROM search_authorizations WHERE authorization_id = ?", (authorization_id,)
        ).fetchone()
        if row is None or row["case_id"] != case_id:
            _refuse(SearchNotAuthorizedError("Aucune autorisation valide pour ce cas"))
        doctor = self._conn.execute(
            "SELECT status FROM staff WHERE staff_id = ?", (row["doctor_id"],)
        ).fetchone()
        if doctor is None or doctor["status"] != "active":
            _refuse(SearchNotAuthorizedError("Médecin émetteur non actif"))

        # Consommation ATOMIQUE à usage unique (robuste à la concurrence).
        cur = self._conn.execute(
            "UPDATE search_authorizations SET status = 'consumed', consumed_at = ? "
            "WHERE authorization_id = ? AND case_id = ? AND status = 'active' "
            "AND consumed_at IS NULL AND expires_at > ?",
            (now, authorization_id, case_id, now),
        )
        self._conn.commit()
        if cur.rowcount == 1:
            self._audit.record(
                AuditAction.AUTHORIZATION_CONSUMED, actor=agent.staff_id, role=agent.role,
                outcome="success", case_id=case_id, authorization_id=authorization_id,
            )
            return row

        # rowcount == 0 : déterminer la raison précise (sans divulgation inutile).
        fresh = self._conn.execute(
            "SELECT status, expires_at FROM search_authorizations WHERE authorization_id = ?",
            (authorization_id,),
        ).fetchone()
        if fresh and fresh["status"] == "active" and fresh["expires_at"] <= now:
            self._audit.record(
                AuditAction.AUTHORIZATION_EXPIRED, actor=agent.staff_id, role=agent.role,
                outcome="refused", case_id=case_id, authorization_id=authorization_id,
            )
            raise AuthorizationExpiredError("Autorisation expirée")
        if fresh and fresh["status"] != "active":
            _refuse(AuthorizationAlreadyUsedError("Autorisation déjà utilisée"))
        _refuse(SearchNotAuthorizedError("Aucune autorisation valide pour ce cas"))

    # ------------------------------------------------------------------
    # Décision 2 : accès au résumé médical (médecin)
    # ------------------------------------------------------------------
    def request_summary_access(
        self, doctor: Actor, case_id: str, candidate_id: str, *, decision: str, reason: str,
        ttl: int | None = None, now: float | None = None,
    ) -> str:
        """Seconde décision distincte : exige un candidat non ambigu. Jamais automatique."""
        require_permission(doctor.role, Permission.ACCESS_MEDICAL_SUMMARY)
        _require_mfa(doctor)
        now = time.time() if now is None else now
        try:
            self._check_case_scope(doctor, case_id)
        except AuthorizationError as exc:
            self._audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=doctor.staff_id,
                role=doctor.role,
                outcome="refused",
                reason_code=exc.code,
                case_id=case_id,
            )
            raise
        if decision != "candidate" or not candidate_id or not candidate_id.strip():
            self._audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED, actor=doctor.staff_id, role=doctor.role,
                outcome="refused", reason_code="NO_UNAMBIGUOUS_CANDIDATE", case_id=case_id,
            )
            raise SummaryAccessError("Accès résumé impossible : aucun candidat non ambigu")
        if not isinstance(reason, str) or not reason.strip():
            raise InputValidationError("Justification obligatoire")
        ttl = self._resolve_ttl(ttl, self._settings.summary_grant_ttl_seconds)
        grant_id = "GRANT_" + uuid.uuid4().hex
        self._conn.execute(
            "INSERT INTO summary_access_grants "
            "(grant_id, case_id, candidate_id, doctor_id, reason, granted_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (grant_id, case_id, candidate_id, doctor.staff_id, reason, now, now + ttl),
        )
        self._conn.commit()
        self._audit.record(
            AuditAction.SUMMARY_ACCESS_GRANTED, actor=doctor.staff_id, role=doctor.role,
            outcome="success", case_id=case_id, object_ref=candidate_id,
        )
        return grant_id

    def can_read_summary(
        self, actor: Actor, case_id: str, candidate_id: str, grant_id: str, *, now: float | None = None,
    ) -> bool:
        """Vérifie le grant (anti-IDOR : lié à case_id + candidate_id + médecin)."""
        require_permission(actor.role, Permission.ACCESS_MEDICAL_SUMMARY)
        now = time.time() if now is None else now
        row = self._conn.execute(
            "SELECT * FROM summary_access_grants WHERE grant_id = ?", (grant_id,)
        ).fetchone()
        if (
            row is None
            or row["case_id"] != case_id
            or row["candidate_id"] != candidate_id
            or row["doctor_id"] != actor.staff_id
            or row["expires_at"] <= now
        ):
            raise SummaryAccessError("Accès résumé non autorisé")
        return True
