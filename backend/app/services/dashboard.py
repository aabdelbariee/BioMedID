"""Indicateurs d'activité adaptés au rôle et à la session courante."""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta

from backend.app.security.errors import MfaRequiredError
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission, Role, require_permission
from backend.app.storage.dashboard import dashboard_rows

_PERMISSIONS = {
    Role.ENROLLMENT_AGENT: (Permission.ENROLL, Permission.MANAGE_REFERENCES),
    Role.EMERGENCY_AGENT: (Permission.SEARCH_1N,),
    Role.DOCTOR: (Permission.AUTHORIZE_SEARCH, Permission.ACCESS_MEDICAL_SUMMARY),
    Role.ADMIN: (Permission.MANAGE_ACCOUNTS, Permission.MANAGE_REFERENCES),
    Role.AUDITOR: (Permission.READ_AUDIT,),
}
_TARGETS = {
    Role.ENROLLMENT_AGENT: "patient",
    Role.EMERGENCY_AGENT: "case",
    Role.DOCTOR: "case",
    Role.ADMIN: "reference",
}
_METRICS = {
    Role.ENROLLMENT_AGENT: ("patients", "references", "active_patients", "active_references"),
    Role.EMERGENCY_AGENT: ("cases", "searches", "open_cases", "available_authorizations"),
    Role.DOCTOR: ("authorizations", "grants", "active_authorizations", "active_grants"),
    Role.ADMIN: ("references", "updated_references", "active_staff", "suspended_staff"),
    Role.AUDITOR: ("events", "successful_events", "denied_events", "failures"),
}
_LABELS = {
    "patients": "Patients créés",
    "references": "Références créées",
    "active_patients": "Patients actifs",
    "active_references": "Références actives",
    "cases": "Cas créés",
    "searches": "Recherches effectuées",
    "open_cases": "Cas ouverts",
    "available_authorizations": "Autorisations disponibles",
    "authorizations": "Autorisations émises",
    "grants": "Accès au résumé accordés",
    "active_authorizations": "Autorisations actives",
    "active_grants": "Accès au résumé actifs",
    "updated_references": "Références modifiées",
    "active_staff": "Comptes actifs",
    "suspended_staff": "Comptes suspendus",
    "events": "Événements",
    "successful_events": "Succès",
    "other_events": "Autres événements",
    "denied_events": "Refus et blocages",
    "failures": "Échecs",
}
_ACTIONS = {
    "patients": "Création de patient",
    "references": "Création de référence",
    "updated_references": "Mise à jour de référence",
    "cases": "Ouverture de cas",
    "searches": "Recherche",
    "authorizations": "Autorisation de recherche",
    "grants": "Accès au résumé",
    "login_success": "Connexion",
    "login_failure": "Connexion",
    "mfa_success": "Vérification MFA",
    "mfa_failure": "Vérification MFA",
    "account_locked": "Verrouillage de compte",
    "account_suspended": "Suspension de compte",
    "account_reactivated": "Réactivation de compte",
    "session_revoked": "Fin de session",
    "authorization_created": "Autorisation de recherche",
    "authorization_refused": "Demande d’autorisation",
    "authorization_expired": "Expiration d’autorisation",
    "authorization_consumed": "Utilisation d’autorisation",
    "search_performed": "Recherche",
    "search_refused": "Demande de recherche",
    "summary_access_granted": "Accès au résumé",
    "summary_accessed": "Consultation du résumé",
    "summary_access_refused": "Accès au résumé",
    "case_created": "Ouverture de cas",
    "case_closed": "Clôture de cas",
    "enrollment": "Enrôlement",
    "reference_suspended": "Suspension de référence",
    "reference_reactivated": "Réactivation de référence",
    "reference_revoked": "Révocation de référence",
    "reference_deleted": "Suppression de référence",
    "access_denied": "Contrôle d’accès",
    "replay_blocked": "Contrôle anti-rejeu",
    "error": "Erreur",
}
_STATES = {
    "active": ("Active", "success"),
    "suspended": ("Suspendue", "warning"),
    "revoked": ("Révoquée", "warning"),
    "deleted": ("Supprimée", "danger"),
    "open": ("Ouvert", "info"),
    "closed": ("Clos", "info"),
    "cancelled": ("Annulé", "warning"),
    "completed": ("Terminée", "success"),
    "expired": ("Expirée", "warning"),
    "consumed": ("Utilisée", "info"),
    "success": ("Succès", "success"),
    "failure": ("Échec", "danger"),
    "password_ok": ("Mot de passe validé", "info"),
    "locked": ("Verrouillage", "danger"),
    "refused": ("Refus", "danger"),
    "denied": ("Refus", "danger"),
    "blocked": ("Blocage", "warning"),
    "candidate": ("Recherche effectuée", "info"),
    "inconclusive": ("Non concluant", "warning"),
}
_MASCULINE_STATES = {
    "active": "Actif", "suspended": "Suspendu", "deleted": "Supprimé", "expired": "Expiré",
}


def _activity(row: sqlite3.Row, role: Role) -> dict:
    status, tone = _STATES.get(row["state"], ("Enregistré", "info"))
    if row["kind"] in {"patients", "grants"}:
        status = _MASCULINE_STATES.get(row["state"], status)
    target = _TARGETS.get(role) if row["state"] != "deleted" else None
    return {
        "timestamp": row["ts"], "action": _ACTIONS.get(row["kind"], "Événement"),
        "reference": row["ref"], "target": target, "status": status, "tone": tone,
    }


def _add_audit(totals: Counter, state: str, count: int) -> None:
    totals["events"] += count
    totals["successful_events" if state == "success" else "other_events"] += count
    if state in {"denied", "refused", "blocked", "locked"}:
        totals["denied_events"] += count
    elif state == "failure":
        totals["failures"] += count


def overview(
    conn: sqlite3.Connection, actor: Actor, *, days: int, now: datetime | None = None,
) -> dict:
    if not actor.mfa_satisfied:
        raise MfaRequiredError("Second facteur requis")
    for permission in _PERMISSIONS[actor.role]:
        require_permission(actor.role, permission)
    if days not in (7, 30):
        raise ValueError("INVALID_PERIOD")

    now = now.astimezone(UTC) if now else datetime.now(UTC)
    first = now.date() - timedelta(days=days - 1)
    start = first.isoformat()
    counts, recent, stocks = dashboard_rows(
        conn, actor, start=start, previous=(first - timedelta(days=days)).isoformat(), now=now,
    )
    daily = {(first + timedelta(days=i)).isoformat(): Counter() for i in range(days)}
    previous = Counter()
    for row in counts:
        totals = previous if row["day"] < start else daily[row["day"]]
        if actor.role == Role.AUDITOR:
            _add_audit(totals, row["state"], row["total"])
        else:
            totals[row["kind"]] += row["total"]
    current = Counter()
    for values in daily.values():
        current.update(values)

    metrics = _METRICS[actor.role]
    series = metrics[:2]
    scope = "hospital"
    if actor.role == Role.AUDITOR:
        scope = "audit"
        series = ("successful_events", "other_events")
    elif actor.role == Role.DOCTOR:
        scope = "personal"
    return {
        "days": days, "scope": scope, "generated_at": now.isoformat(),
        "metrics": [
            {
                "key": key, "label": _LABELS[key], "value": stocks.get(key, current[key]),
                "period": key not in stocks,
                "previous_value": None if key in stocks else previous[key],
            } for key in metrics
        ],
        "series": [{"key": key, "label": _LABELS[key]} for key in series],
        "daily": [
            {"date": day, "values": [values[key] for key in series]}
            for day, values in daily.items()
        ],
        "recent": [_activity(row, actor.role) for row in recent],
    }
