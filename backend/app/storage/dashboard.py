"""Projections SQLite bornées pour la vue d'ensemble.

Chaque source produit (horodatage UTC, action, identifiant public, état).
Seul l'auditeur consulte le journal. Les autres vues lisent les tables
métier et n'ont besoin d'aucun déchiffrement.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from backend.app.security.models import Actor
from backend.app.security.rbac import Role

_ACTIVITY = {
    Role.ENROLLMENT_AGENT: """
        SELECT created_at, 'patients', patient_id, status
        FROM patients WHERE hospital_id = :hospital
        UNION ALL
        SELECT r.created_at, 'references', r.patient_id, r.status
        FROM biometric_references r JOIN galleries g USING (gallery_id)
        WHERE g.hospital_id = :hospital
    """,
    Role.EMERGENCY_AGENT: """
        SELECT created_at, 'cases', case_id, status
        FROM emergency_cases WHERE hospital_id = :hospital
        UNION ALL
        SELECT r.created_at, 'searches', r.case_id, 'completed'
        FROM search_results r JOIN emergency_cases c USING (case_id)
        WHERE c.hospital_id = :hospital
    """,
    Role.DOCTOR: """
        SELECT strftime('%Y-%m-%dT%H:%M:%S+00:00', CAST(a.issued_at AS INTEGER), 'unixepoch'),
               'authorizations', a.case_id,
               CASE WHEN a.status != 'active' THEN a.status
                    WHEN c.status != 'open' THEN c.status
                    WHEN a.expires_at <= :now THEN 'expired' ELSE 'active' END
        FROM search_authorizations a JOIN emergency_cases c USING (case_id)
        WHERE c.hospital_id = :hospital AND a.doctor_id = :staff AND a.issued_at <= :now
        UNION ALL
        SELECT strftime('%Y-%m-%dT%H:%M:%S+00:00', CAST(g.granted_at AS INTEGER), 'unixepoch'),
               'grants', g.case_id,
               CASE WHEN g.expires_at <= :now THEN 'expired' ELSE 'active' END
        FROM summary_access_grants g JOIN summary_access_bindings b USING (grant_id, case_id)
        WHERE b.hospital_id = :hospital AND g.doctor_id = :staff AND g.granted_at <= :now
    """,
    Role.ADMIN: """
        SELECT r.created_at, 'references', r.reference_id, r.status
        FROM biometric_references r JOIN galleries g USING (gallery_id)
        WHERE g.hospital_id = :hospital
        UNION ALL
        SELECT r.updated_at, 'updated_references', r.reference_id, r.status
        FROM biometric_references r JOIN galleries g USING (gallery_id)
        WHERE g.hospital_id = :hospital
          AND (r.updated_at > r.created_at OR r.status <> 'active')
    """,
    Role.AUDITOR: """
        SELECT timestamp, action, 'N° ' || event_id, outcome FROM audit_events
    """,
}

# Ces compteurs instantanés ne dépendent pas de la période du graphique.
_STOCKS = {
    Role.ENROLLMENT_AGENT: """
        SELECT
          (SELECT COUNT(*) FROM patients WHERE hospital_id = :hospital AND status = 'active')
            AS active_patients,
          (SELECT COUNT(*) FROM biometric_references r JOIN galleries g USING (gallery_id)
           WHERE g.hospital_id = :hospital AND r.status = 'active') AS active_references
    """,
    Role.EMERGENCY_AGENT: """
        SELECT
          (SELECT COUNT(*) FROM emergency_cases WHERE hospital_id = :hospital AND status = 'open')
            AS open_cases,
          (SELECT COUNT(*) FROM search_authorizations a JOIN emergency_cases c USING (case_id)
           JOIN staff s ON s.staff_id = a.doctor_id
           WHERE c.hospital_id = :hospital AND c.status = 'open' AND s.status = 'active'
             AND a.status = 'active' AND a.consumed_at IS NULL
             AND a.issued_at <= :now AND a.expires_at > :now) AS available_authorizations
    """,
    Role.DOCTOR: """
        SELECT
          (SELECT COUNT(*) FROM search_authorizations a JOIN emergency_cases c USING (case_id)
           WHERE c.hospital_id = :hospital AND c.status = 'open' AND a.doctor_id = :staff
             AND a.status = 'active' AND a.consumed_at IS NULL
             AND a.issued_at <= :now AND a.expires_at > :now) AS active_authorizations,
          (SELECT COUNT(*) FROM summary_access_grants g
           JOIN summary_access_bindings b USING (grant_id, case_id)
           WHERE b.hospital_id = :hospital AND g.doctor_id = :staff
             AND g.granted_at <= :now AND g.expires_at > :now) AS active_grants
    """,
    Role.ADMIN: """
        SELECT COUNT(CASE WHEN status = 'active' THEN 1 END) AS active_staff,
               COUNT(CASE WHEN status = 'suspended' THEN 1 END) AS suspended_staff
        FROM staff WHERE hospital_id = :hospital
    """,
}


def dashboard_rows(
    conn: sqlite3.Connection, actor: Actor, *, start: str, previous: str, now: datetime,
) -> tuple[list[sqlite3.Row], list[sqlite3.Row], dict[str, int]]:
    params = {
        "hospital": actor.hospital_id, "staff": actor.staff_id,
        "start": start, "previous": previous, "now": now.timestamp(),
        "through": now.isoformat(timespec="microseconds"),
    }
    # Les fragments SQL sont constants, tous les paramètres sont liés.
    source = "WITH activity(ts, kind, ref, state) AS (" + _ACTIVITY[actor.role] + ") "
    # B608: the SQL fragment is selected from an immutable Role allow-list.
    # User-controlled values are passed only through named SQLite parameters.
    counts_query = source + ("""
        SELECT substr(ts, 1, 10) AS day, kind, state, COUNT(*) AS total
        FROM activity WHERE ts BETWEEN :previous AND :through
        GROUP BY day, kind, state
    """)  # nosec B608
    counts = conn.execute(counts_query, params).fetchall()
    recent_query = source + ("""
        SELECT ts, kind, ref, state FROM activity WHERE ts BETWEEN :start AND :through
        ORDER BY ts DESC, kind DESC, ref DESC LIMIT 8
    """)  # nosec B608
    recent = conn.execute(recent_query, params).fetchall()
    stock_query = _STOCKS.get(actor.role)
    stocks = dict(conn.execute(stock_query, params).fetchone()) if stock_query else {}
    return counts, recent, stocks
