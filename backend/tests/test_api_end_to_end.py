"""Parcours HTTP synthétique de la Mission 05 (sans données biométriques réelles)."""
import time
from datetime import datetime

import pyotp
from fastapi.testclient import TestClient

from backend.app.biometrics.face import (
    ENGINE_NAME,
    ENGINE_VERSION,
    TEMPLATE_FORMAT,
    FaceScore,
)
from backend.app.main import create_app
from backend.app.security.auth import create_staff_account
from backend.app.security.config import SecuritySettings
from backend.app.security.models import Actor
from backend.app.security.rbac import Role

PASSWORD = "Correct-Horse-42"


def _fake_face_extractor(image: bytes, mime: str) -> dict:
    return {
        "template_bytes": b"synthetic-template",
        "template_format": TEMPLATE_FORMAT,
        "engine_name": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
    }


def _fake_face_searcher(template: bytes, references: list[dict]) -> list[FaceScore]:
    return [
        FaceScore(item["patient_id"], 0.97, True, ENGINE_VERSION)
        for item in references
    ]


def _context(**options):
    settings = SecuritySettings.for_testing()
    app = create_app(
        settings,
        db_path=":memory:",
        face_extractor=_fake_face_extractor,
        face_searcher=_fake_face_searcher,
        **options,
    )
    secrets = {}
    for role in Role:
        secrets[role] = create_staff_account(
            app.state.context.conn,
            settings,
            staff_id=f"STAFF_{role.value}",
            role=role,
            password=PASSWORD,
        )
    app.state.context.repository.ensure_hospital("HOP_DEMO")
    app.state.context.repository.create_gallery("GAL_MAIN", "HOP_DEMO", "Galerie synthétique")
    return app, secrets


def _login(client: TestClient, secrets: dict, role: Role) -> str:
    staff_id = f"STAFF_{role.value}"
    first = client.post("/auth/login", json={"staff_id": staff_id, "password": PASSWORD})
    assert first.status_code == 200, first.text
    partial = first.json()["partial_token"]
    second = client.post(
        "/auth/mfa/verify",
        headers={"Authorization": f"Bearer {partial}"},
        json={"code": pyotp.TOTP(secrets[role]).now()},
    )
    assert second.status_code == 200, second.text
    return second.json()["token"]


def _headers(token: str, suffix: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Request-Id": f"api-test-{suffix}-{time.time_ns()}",
        "X-Timestamp": str(time.time()),
    }


def test_health_openapi_and_normalized_validation():
    app, _ = _context()
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert "/auth/login" in client.get("/openapi.json").json()["paths"]
        response = client.post("/patients", json={"patient_id": "bad space"})
        assert response.status_code == 422
        assert response.json()["schema_version"] == "1.0"


def test_enrollment_and_search_never_return_template_data():
    app, secrets = _context()
    with TestClient(app) as client:
        enrollment = _login(client, secrets, Role.ENROLLMENT_AGENT)
        headers = {"Authorization": f"Bearer {enrollment}"}
        patient = client.post("/patients", headers=headers, json={"patient_id": "PAT_001"})
        assert patient.status_code == 200, patient.text
        enrolled = client.post(
            "/patients/PAT_001/enroll",
            headers=headers,
            data={"gallery_id": "GAL_MAIN"},
            files={"face": ("face.jpg", b"synthetic", "image/jpeg")},
        )
        assert enrolled.status_code == 200, enrolled.text
        assert "template_bytes" not in enrolled.text
        assert "encrypted_template" not in enrolled.text

        emergency = _login(client, secrets, Role.EMERGENCY_AGENT)
        case = client.post("/emergencies", headers={"Authorization": f"Bearer {emergency}"}, json={"gallery_id": "GAL_MAIN"})
        assert case.status_code == 200, case.text
        case_id = case.json()["case_id"]
        doctor = _login(client, secrets, Role.DOCTOR)
        auth = client.post(
            "/emergencies/authorizations",
            headers=_headers(doctor, "authorize"),
            json={"case_id": case_id, "medical_reason": "prise en charge"},
        )
        assert auth.status_code == 200, auth.text
        result = client.post(
            "/emergencies/search",
            headers=_headers(emergency, "search"),
            data={"case_id": case_id, "gallery_id": "GAL_MAIN", "authorization_id": auth.json()["authorization_id"]},
            files={"face": ("face.jpg", b"synthetic", "image/jpeg")},
        )
        assert result.status_code == 200, result.text
        payload = result.json()
        assert payload["identity_status"] == "unconfirmed"
        assert "template_bytes" not in result.text
        detail = client.get(f"/emergencies/{case_id}", headers=_headers(emergency, "case"))
        assert detail.json()["authorization_status"] == "consumed"
        assert detail.json()["authorization_expires_at"] is None
        review = client.get(f"/emergencies/{case_id}/review", headers=_headers(doctor, "review"))
        assert review.status_code == 200
        (reviewed,) = review.json()["results"]
        for key in ("result_id", "candidate_id", "identity_status", "decision", "score_type", "score"):
            assert reviewed[key] == payload[key]
        assert "authorization_id" not in review.text


def test_missing_fingerprint_configuration_is_a_service_error(monkeypatch):
    monkeypatch.delenv("FINGERPRINT_JAR_FILE", raising=False)
    app, seeds = _context()
    with TestClient(app) as client:
        enrollment = _login(client, seeds, Role.ENROLLMENT_AGENT)
        headers = {"Authorization": f"Bearer {enrollment}"}
        client.post("/patients", headers=headers, json={"patient_id": "PAT_FP"})
        files = {"fingerprint": ("test.png", b"synthetic", "image/png")}
        upload = client.post("/patients/PAT_FP/enroll", headers=headers,
                             data={"gallery_id": "GAL_MAIN"}, files=files)
        assert upload.status_code == 503
        assert upload.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        agent = _login(client, seeds, Role.EMERGENCY_AGENT)
        case = client.post("/emergencies", headers={"Authorization": f"Bearer {agent}"},
                           json={"gallery_id": "GAL_MAIN"}).json()["case_id"]
        doctor = _login(client, seeds, Role.DOCTOR)
        authorization = client.post(
            "/emergencies/authorizations", headers=_headers(doctor, "fp"),
            json={"case_id": case, "medical_reason": "Simulation"},
        ).json()["authorization_id"]
        app.state.context.identification.fingerprint_jar_file = "synthetic.jar"
        search = client.post(
            "/emergencies/search", headers=_headers(agent, "fp-search"), files=files,
            data={"case_id": case, "gallery_id": "GAL_MAIN", "authorization_id": authorization},
        )
        assert search.status_code == 503
        assert search.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        status = client.get(f"/emergencies/{case}", headers={"Authorization": f"Bearer {agent}"})
        assert status.json()["authorization_status"] == "active"


def test_permission_rejection_and_upload_mime_validation():
    app, secrets = _context()
    with TestClient(app) as client:
        emergency = _login(client, secrets, Role.EMERGENCY_AGENT)
        response = client.post("/patients", headers={"Authorization": f"Bearer {emergency}"}, json={"patient_id": "PAT_002"})
        assert response.status_code == 403
        enrollment = _login(client, secrets, Role.ENROLLMENT_AGENT)
        headers = {"Authorization": f"Bearer {enrollment}"}
        client.post("/patients", headers=headers, json={"patient_id": "PAT_002"})
        response = client.post(
            "/patients/PAT_002/enroll",
            headers=headers,
            data={"gallery_id": "GAL_MAIN"},
            files={"face": ("data.bin", b"not-an-image", "application/octet-stream")},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_emergency_case_reports_current_authorization_without_issuing_a_code():
    app, secrets = _context()
    context = app.state.context
    case_path = "/emergencies/CASE_A"
    with TestClient(app) as client:
        agent = _headers(_login(client, secrets, Role.EMERGENCY_AGENT), "agent")
        doctor = _headers(_login(client, secrets, Role.DOCTOR), "doctor")
        created = client.post("/emergencies", headers=agent, json={"case_id": "CASE_A"})
        assert created.status_code == 200
        assert client.get(case_path).status_code == 401
        assert client.get(case_path, headers=doctor).status_code == 403
        initial = client.get(case_path, headers=agent).json()
        assert initial["authorization_status"] == "none"
        assert initial["authorization_expires_at"] is None

        context.security.authz.create_search_authorization(
            Actor("STAFF_doctor", Role.DOCTOR, True), "CASE_A", "Motif ancien",
            now=time.time() - 600, ttl=60,
        )
        expired = client.get(case_path, headers=agent).json()
        assert expired["authorization_status"] == "expired"
        assert datetime.fromisoformat(expired["authorization_expires_at"]).timestamp() < time.time()

        response = client.post(
            "/emergencies/authorizations", headers=doctor,
            json={"case_id": "CASE_A", "medical_reason": "Justification confidentielle"},
        )
        assert response.status_code == 200
        for _ in range(2):
            active = client.get(case_path, headers=agent)
            assert active.json()["authorization_status"] == "active"
            assert datetime.fromisoformat(active.json()["authorization_expires_at"]).timestamp() > time.time()
            assert response.json()["authorization_id"] not in active.text
            assert "Justification confidentielle" not in active.text
        admin = _headers(_login(client, secrets, Role.ADMIN), "admin")
        suspension = client.patch("/staff/STAFF_doctor/status", headers=admin, json={"status": "suspended"})
        assert suspension.status_code == 200
        assert client.get(case_path, headers=agent).json()["authorization_status"] == "none"


def test_medical_review_only_lists_own_results_on_an_open_case_in_the_same_hospital():
    app, secrets = _context()
    context = app.state.context
    repo = context.repository
    repo.create_emergency_case(
        "CASE_A", "HOP_DEMO", gallery_id="GAL_MAIN", temporary_identity="Identité temporaire privée",
    )
    repo.ensure_hospital("HOP_OTHER")
    repo.create_emergency_case("CASE_OTHER", "HOP_OTHER")
    create_staff_account(
        context.conn, context.settings, staff_id="DOCTOR_B", role=Role.DOCTOR, password=PASSWORD,
    )
    with TestClient(app) as client:
        doctor = _headers(_login(client, secrets, Role.DOCTOR), "doctor")
        agent = _headers(_login(client, secrets, Role.EMERGENCY_AGENT), "agent")
        path = "/emergencies/CASE_A/review"
        assert client.get(path).status_code == 401
        assert client.get(path, headers=agent).status_code == 403
        assert client.get("/emergencies/CASE_OTHER/review", headers=doctor).status_code == 404
        assert client.get("/emergencies/CASE_OTHER", headers=agent).status_code == 404
        assert client.get(path, headers=doctor).json()["results"] == []

        for index, issuer in enumerate(("STAFF_doctor", "DOCTOR_B", "STAFF_doctor")):
            auth_id = context.security.authz.create_search_authorization(
                Actor(issuer, Role.DOCTOR, True), "CASE_A", "Motif de simulation",
            )
            context.security.authz.require_search_authorization(
                "CASE_A", auth_id, Actor("STAFF_emergency_agent", Role.EMERGENCY_AGENT, True),
            )
            repo.record_search_result(
                case_id="CASE_A", authorization_id=auth_id, gallery_id="GAL_MAIN",
                result_id=f"RES_{index}", decision="inconclusive", mode="none", reason_code="NO_MATCH",
            )
        review = client.get(path, headers=doctor).json()
        assert set(review) == {"case_id", "gallery_id", "status", "created_at", "results"}
        assert [row["result_id"] for row in review["results"]] == ["RES_2", "RES_0"]
        assert all(row["identity_status"] == "unconfirmed" for row in review["results"])
        assert all(row["candidate_id"] is None for row in review["results"])
        assert all(row["reason_code"] == "NO_MATCH" for row in review["results"])
        repo.close_case("CASE_A", hospital_id="HOP_DEMO")
        closed = client.get(path, headers=doctor).json()
        assert closed["status"] == "closed" and closed["results"] == []
        assert client.get("/emergencies/CASE_A", headers=agent).json()["authorization_status"] == "none"


def test_audit_integrity_is_a_server_verdict_for_the_auditor():
    app, secrets = _context()
    with TestClient(app) as client:
        admin = _headers(_login(client, secrets, Role.ADMIN), "admin")
        auditor = _headers(_login(client, secrets, Role.AUDITOR), "auditor")
        assert client.get("/audit/events", headers=admin).status_code == 403
        report = client.get("/audit/events", headers=auditor).json()
        assert report["events"] and report["integrity"] is True
        assert all({"hmac", "prev_hmac"}.isdisjoint(row) for row in report["events"])
        # Sur la seule base éphémère de ce test, reproduire une chaîne incohérente.
        conn = app.state.context.conn
        with conn:
            conn.execute("UPDATE audit_events SET outcome = 'invalid' WHERE event_id = 1")
        assert client.get("/audit/events", headers=auditor).json()["integrity"] is False
