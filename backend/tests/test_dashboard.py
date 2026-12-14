"""Vue synthétique des cinq rôles, SQLite en mémoire et authentification réelle."""
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.security.config import SecuritySettings
from backend.app.security.models import Actor
from backend.app.security.rbac import Role
from backend.app.services.dashboard import overview
from scripts.seed_demo_staff import seed_demo_staff

URL = "/dashboard/overview"
NOW = datetime(2026, 1, 2, 13, 20, 1, tzinfo=UTC)


@pytest.fixture()
def app():
    settings = SecuritySettings.for_testing()
    app = create_app(settings)
    repository = app.state.context.repository
    for suffix in ("DEMO", "OTHER"):
        hospital = f"HOP_{suffix}"
        repository.ensure_hospital(hospital)
        repository.create_gallery(f"GAL_{suffix}", hospital, "Galerie de test")
        repository.create_patient(f"PAT_{suffix}", hospital, now=NOW)
        repository.create_emergency_case(
            f"CASE_{suffix}", hospital, gallery_id=f"GAL_{suffix}",
            temporary_identity="Identité temporaire privée", now=NOW,
        )
        repository.register_reference(
            reference_id=f"REF_{suffix}", patient_id=f"PAT_{suffix}", gallery_id=f"GAL_{suffix}",
            modality="face", template_bytes=b"test", template_format="test", engine_name="mock",
            engine_version="1", now=NOW - timedelta(days=1),
        )
    yield app
    app.state.context.conn.close()


def test_overview_http_per_role(app):
    context = app.state.context
    accounts = seed_demo_staff(context.conn, context.settings)
    with TestClient(app) as client:
        assert client.get(URL).status_code == 401
        for account in accounts:
            first = client.post("/auth/login", json={
                "staff_id": account["staff_id"], "password": account["password"],
            })
            partial = {"Authorization": "Bearer " + first.json()["partial_token"]}
            assert client.get(URL, headers=partial).status_code == 401
            second = client.post(
                "/auth/mfa/verify", headers=partial,
                json={"code": pyotp.TOTP(account["totp_secret"]).now()},
            )
            headers = {"Authorization": "Bearer " + second.json()["token"]}
            assert client.get(URL, params={"days": 14}, headers=headers).status_code == 422
            for days in (7, 30):
                response = client.get(URL, params={} if days == 7 else {"days": days}, headers=headers)
                assert response.status_code == 200
                assert "no-store" in response.headers["cache-control"]
                data = response.json()
                assert len(data["daily"]) == data["days"] == days
                assert len(data["series"]) == 2
                assert len(data["metrics"]) == 4
                assert data["daily"][-1]["date"] == data["generated_at"][:10]
                assert data["scope"] == {"doctor": "personal", "auditor": "audit"}.get(
                    account["role"], "hospital",
                )
                if account["role"] == "admin":
                    assert data["metrics"][2]["value"] == 5
                if account["role"] == "auditor":
                    assert len(data["recent"]) == 8
                    assert all(item["target"] is None for item in data["recent"])
                    assert data["metrics"][0]["value"] == context.security.audit.count()
                    assert sum(sum(d["values"]) for d in data["daily"]) == context.security.audit.count()
            assert client.post("/auth/logout", headers=headers).status_code == 200
            assert client.get(URL, headers=headers).status_code == 401


def test_calendar_comparison_and_recent_scope(app):
    ctx = app.state.context
    actor = Actor("AGENT", Role.ENROLLMENT_AGENT, True)
    midnight = NOW.replace(hour=0, minute=0, second=0)
    for offset in [6, 7, 13, 14]:
        ctx.repository.create_patient(f"PAT_{offset}", "HOP_DEMO", now=midnight - timedelta(days=offset))
    data = overview(ctx.conn, actor, days=7, now=NOW)
    assert data["daily"][0] == {"date": "2025-12-27", "values": [1, 0]}
    assert data["daily"][1] == {"date": "2025-12-28", "values": [0, 0]}
    assert data["daily"][-2] == {"date": "2026-01-01", "values": [0, 1]}
    assert data["daily"][-1] == {"date": "2026-01-02", "values": [1, 0]}
    assert [m["value"] for m in data["metrics"]] == [2, 1, 5, 1]
    assert [m["previous_value"] for m in data["metrics"]] == [2, 0, None, None]
    assert [item["reference"] for item in data["recent"]] == ["PAT_DEMO", "PAT_DEMO", "PAT_6"]
    assert {item["target"] for item in data["recent"]} == {"patient"}
    month = overview(ctx.conn, actor, days=30, now=NOW)
    assert [m["value"] for m in month["metrics"]] == [5, 1, 5, 1]


def test_admin_sees_reference_states_without_patient_or_staff_details(app):
    ctx = app.state.context
    ctx.repository.suspend_reference("REF_DEMO", now=NOW)
    ctx.repository.suspend_reference("REF_OTHER", now=NOW)
    data = overview(ctx.conn, Actor("ADMIN", Role.ADMIN, True), days=7, now=NOW)
    assert [m["value"] for m in data["metrics"]] == [1, 1, 0, 0]
    assert data["daily"][-1]["values"] == [0, 1]
    assert {row["reference"] for row in data["recent"]} == {"REF_DEMO"}
    assert {row["target"] for row in data["recent"]} == {"reference"}
    assert all(item not in str(data) for item in ["PAT_DEMO", "CASE_DEMO", "encrypted_template"])


def test_same_second_change_is_counted_when_reference_is_no_longer_active(app):
    ctx = app.state.context
    ctx.repository.delete_reference("REF_DEMO", now=NOW - timedelta(days=1))
    data = overview(ctx.conn, Actor("ADMIN", Role.ADMIN, True), days=7, now=NOW)
    assert data["daily"][-2]["values"] == [1, 1]
    assert all(item["target"] is None for item in data["recent"])


def test_doctor_and_emergency_counters_and_privacy(app):
    ctx = app.state.context
    seed_demo_staff(ctx.conn, ctx.settings)
    authz = ctx.security.authz
    doctor = Actor("STF_doctor", Role.DOCTOR, True)
    agent = Actor("STF_emergency", Role.EMERGENCY_AGENT, True)
    epoch = NOW.timestamp()
    auth_id = authz.create_search_authorization(doctor, "CASE_DEMO", "Motif privé", now=epoch - 50)
    authz.require_search_authorization("CASE_DEMO", auth_id, agent, now=epoch)
    result = ctx.repository.record_search_result(
        case_id="CASE_DEMO", authorization_id=auth_id, gallery_id="GAL_DEMO",
        decision="candidate", candidate_id="PAT_DEMO", score=0.91, mode="face_only", now=NOW,
    )
    grant = ctx.medical_summary.request_access(
        doctor, result_id=result.result_id, reason="Justification privée", now=epoch,
    )
    authz.create_search_authorization(doctor, "CASE_DEMO", "Motif privé", now=epoch - 600)
    authz.create_search_authorization(doctor, "CASE_DEMO", "Motif privé", now=epoch)
    other = Actor("OTHER", Role.DOCTOR, True)
    authz.create_search_authorization(other, "CASE_DEMO", "Motif privé", now=epoch)
    medical = overview(ctx.conn, doctor, days=7, now=NOW)
    emergency = overview(ctx.conn, agent, days=7, now=NOW)
    assert [m["value"] for m in medical["metrics"]] == [3, 1, 1, 1]
    assert [m["value"] for m in emergency["metrics"]] == [1, 1, 1, 1]
    for data in (medical, emergency):
        assert {item["target"] for item in data["recent"]} == {"case"}
        assert {item["reference"] for item in data["recent"]} == {"CASE_DEMO"}
        for marker in [auth_id, grant["grant_id"], result.result_id, "PAT_DEMO", "privé", "0.91", "Identité"]:
            assert marker not in str(data)
    later = overview(ctx.conn, doctor, days=7, now=NOW + timedelta(hours=1))
    assert [m["value"] for m in later["metrics"]] == [3, 1, 0, 0]


def test_auditor_groups_outcomes_without_publishing_event_details(app):
    context = app.state.context
    audit = context.security.audit
    for outcome in ("denied", "blocked", "refused", "locked", "failure", "password_ok", "success"):
        audit.record(
            "access_denied", outcome=outcome, actor="STAFF_TEST", role="doctor",
            case_id="CASE_DEMO", object_ref="PAT_DEMO", authorization_id="AUTH_TEST",
        )
    data = overview(context.conn, Actor("AUDIT", Role.AUDITOR, True), days=7)
    assert [m["value"] for m in data["metrics"]] == [7, 1, 4, 1]
    assert all(m["period"] and m["previous_value"] == 0 for m in data["metrics"])
    assert sum(d["values"][0] for d in data["daily"]) == 1
    assert sum(d["values"][1] for d in data["daily"]) == 6
    assert all(marker not in str(data) for marker in ["AUTH_TEST", "PAT_DEMO", "CASE_DEMO", "STAFF_TEST"])
    assert audit.verify_audit_chain() and audit.count() == 7
