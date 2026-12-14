"""Parcours HTTP synthétique de la Mission 05 (sans données biométriques réelles)."""
import time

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


def _context():
    settings = SecuritySettings.for_testing()
    app = create_app(
        settings,
        db_path=":memory:",
        face_extractor=_fake_face_extractor,
        face_searcher=_fake_face_searcher,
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
