"""Persistance de l'application entre deux démarrages avec données fictives."""
import time
from dataclasses import replace

import pyotp
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.security.auth import create_staff_account
from backend.app.security.config import SecuritySettings
from backend.app.security.rbac import Role
from backend.tests.test_api_end_to_end import (
    PASSWORD,
    _fake_face_extractor,
    _login,
)


def test_encrypted_reference_and_staff_survive_application_restart(tmp_path):
    settings = replace(
        SecuritySettings.for_testing(),
        db_path=str(tmp_path / "biomedid-restart.db"),
    )
    app = create_app(settings, face_extractor=_fake_face_extractor)
    context = app.state.context
    secret = create_staff_account(
        context.conn,
        settings,
        staff_id="STAFF_enrollment_agent",
        role=Role.ENROLLMENT_AGENT,
        password=PASSWORD,
    )
    context.repository.ensure_hospital("HOP_DEMO")
    context.repository.create_gallery("GAL_MAIN", "HOP_DEMO", "Galerie synthétique")

    with TestClient(app) as client:
        token = _login(client, {Role.ENROLLMENT_AGENT: secret}, Role.ENROLLMENT_AGENT)
        headers = {"Authorization": f"Bearer {token}"}
        patient = client.post(
            "/patients", headers=headers, json={"patient_id": "PAT_RESTART"},
        )
        assert patient.status_code == 200
        enrolled = client.post(
            "/patients/PAT_RESTART/enroll",
            headers=headers,
            data={"gallery_id": "GAL_MAIN"},
            files={"face": ("capture.jpg", b"synthetic", "image/jpeg")},
        )
        assert enrolled.status_code == 200, enrolled.text
        reference_id = enrolled.json()["references"][0]["reference_id"]
        stored = context.conn.execute(
            "SELECT encrypted_template, crypto_nonce, key_version "
            "FROM biometric_references WHERE reference_id = ?",
            (reference_id,),
        ).fetchone()
        assert stored["encrypted_template"]
        assert stored["crypto_nonce"]
        assert stored["key_version"] == "v1"
        assert b"synthetic-template" not in stored["encrypted_template"].encode()

    restarted = create_app(settings, face_extractor=_fake_face_extractor)
    with TestClient(restarted) as client:
        first = client.post(
            "/auth/login",
            json={"staff_id": "STAFF_enrollment_agent", "password": PASSWORD},
        )
        assert first.status_code == 200
        token_response = client.post(
            "/auth/mfa/verify",
            headers={"Authorization": f"Bearer {first.json()['partial_token']}"},
            json={"code": pyotp.TOTP(secret).at(int(time.time()) + 30)},
        )
        assert token_response.status_code == 200, token_response.text
        token = token_response.json()["token"]
        response = client.get(
            "/patients/PAT_RESTART",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["patient_id"] == "PAT_RESTART"
        reference = restarted.state.context.repository.get_reference(
            reference_id, hospital_id="HOP_DEMO",
        )
        assert reference.encrypted_template
        assert reference.status == "active"
