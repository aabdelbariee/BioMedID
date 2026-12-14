"""Tests de la couche d'orchestration E1/E2/E3/E4 de la Mission 04."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from backend.app.biometrics.fingerprint import FingerprintCandidate
from backend.app.database import open_database
from backend.app.fusion.calibration import CalibrationProfile
from backend.app.fusion.service import ValidatedDecisionSettings
from backend.app.security.access import SecurityServices
from backend.app.security.authorizations import SummaryAccessError
from backend.app.security.errors import (
    InputValidationError,
    SearchNotAuthorizedError,
    SecurityError,
)
from backend.app.security.models import Actor
from backend.app.security.rbac import Role
from backend.app.services.emergencies import EmergencyCaseService
from backend.app.services.enrollment import EnrollmentService
from backend.app.services.identification import IdentificationService
from backend.app.services.medical_summary import MedicalSummaryService
from backend.app.services.reference_management import ReferenceManagementService
from backend.app.storage.repositories import StorageRepository


class FakeFaceEngine:
    def __init__(self, template: bytes = b"face-template"):
        self.template = template
        self.calls = 0

    def extract_template(self, image_bytes: bytes, mime_type: str):
        self.calls += 1
        return SimpleNamespace(
            template_bytes=self.template,
            engine_name="facenet-pytorch",
            engine_version="2.6.0",
            template_format="float32-l2-512-v1",
        )


def _staff(conn, staff_id: str, role: Role):
    conn.execute(
        "INSERT INTO staff(staff_id, role, hospital_id, password_hash, mfa_secret_encrypted, status) "
        "VALUES (?, ?, 'HOP_A', 'test-hash', X'00', 'active')",
        (staff_id, role.value),
    )
    conn.commit()


@pytest.fixture()
def context(tmp_path):
    from backend.app.security.config import SecuritySettings

    settings = SecuritySettings.for_testing()
    conn = open_database(":memory:")
    security = SecurityServices.build(conn, settings)
    repository = StorageRepository(conn, security.crypto)
    repository.create_hospital("HOP_A", "Hôpital fictif A")
    repository.create_gallery("GAL_A", "HOP_A", "Galerie fictive A")
    repository.create_patient("PAT_001", "HOP_A")
    for staff_id, role in (
        ("STF_enroll", Role.ENROLLMENT_AGENT),
        ("STF_agent", Role.EMERGENCY_AGENT),
        ("STF_doctor", Role.DOCTOR),
    ):
        _staff(conn, staff_id, role)
    actors = {
        "enroll": Actor("STF_enroll", Role.ENROLLMENT_AGENT, True, "HOP_A", "SID_E"),
        "agent": Actor("STF_agent", Role.EMERGENCY_AGENT, True, "HOP_A", "SID_A"),
        "doctor": Actor("STF_doctor", Role.DOCTOR, True, "HOP_A", "SID_D"),
    }
    yield conn, security, repository, actors
    conn.close()


def _enrollment_service(repository, security, *, face_engine=None, fingerprint_extractor=None):
    return EnrollmentService(
        repository,
        security,
        face_engine=face_engine or FakeFaceEngine(),
        fingerprint_extractor=fingerprint_extractor,
        fingerprint_jar_file="synthetic.jar",
    )


def _enroll_both(context):
    conn, security, repository, actors = context
    service = _enrollment_service(
        repository,
        security,
        fingerprint_extractor=lambda image, jar, **kwargs: b"finger-template",
    )
    response = service.enroll(
        actors["enroll"],
        patient_id="PAT_001",
        hospital_id="HOP_A",
        gallery_id="GAL_A",
        face_image=b"synthetic-face",
        face_mime_type="image/png",
        fingerprint_image=b"synthetic-fingerprint",
    )
    return conn, security, repository, actors, response


def _authorization(repository, security, actors, case_id="CASE_001"):
    repository.create_emergency_case(case_id, "HOP_A", gallery_id="GAL_A")
    authorization_id = security.authz.create_search_authorization(
        actors["doctor"], case_id, "urgence fictive", now=time.time()
    )
    return authorization_id


def test_authorization_rejects_case_outside_actor_hospital(context):
    _conn, security, repository, actors = context
    repository.create_hospital("HOP_B", "Hôpital fictif B")
    repository.create_gallery("GAL_B", "HOP_B", "Galerie fictive B")
    repository.create_emergency_case("CASE_B", "HOP_B", gallery_id="GAL_B")
    with pytest.raises(SearchNotAuthorizedError):
        security.authz.create_search_authorization(
            actors["doctor"], "CASE_B", "raison fictive"
        )


def test_search_requires_a_modality_before_consuming_authorization(context):
    conn, security, repository, actors = context
    authorization_id = _authorization(repository, security, actors)
    service = IdentificationService(repository, security)
    with pytest.raises(InputValidationError):
        service.search(
            actors["agent"],
            case_id="CASE_001",
            gallery_id="GAL_A",
            authorization_id=authorization_id,
            nonce="nonce-empty-modality",
            timestamp=time.time(),
        )
    status = conn.execute(
        "SELECT status FROM search_authorizations WHERE authorization_id = ?",
        (authorization_id,),
    ).fetchone()["status"]
    assert status == "active"


def _candidate_runner(**kwargs):
    assert {item["modality"] for item in kwargs["active_references"]} <= {"face", "fingerprint"}
    assert all("encrypted_blob" not in item for item in kwargs["active_references"])
    return {
        "schema_version": "1.0",
        "case_id": kwargs["case_id"],
        "authorization_id": kwargs["authorization_id"],
        "gallery_id": kwargs["gallery_id"],
        "mode": "degraded",
        "internal_mode": "face_only",
        "used_modalities": ["face"],
        "decision": "candidate",
        "candidate_id": "PAT_001",
        "identity_status": "unconfirmed",
        "score": 0.92,
        "face_score": 0.92,
        "fingerprint_score": None,
        "fusion_score": None,
        "score_type": "face_cosine_similarity",
        "reason_code": None,
        "template_bytes": b"must-never-be-public",
    }


def test_complete_enrollment_is_encrypted_and_returns_metadata_only(context):
    conn, _security, _repository, _actors, response = _enroll_both(context)
    assert len(response.references) == 2
    assert all("encrypted_template" not in item for item in response.references)
    assert conn.execute("SELECT COUNT(*) FROM biometric_references").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM audit_events WHERE action = 'enrollment'").fetchone()[0] == 1


def test_enrollment_extraction_failure_leaves_no_partial_reference(context):
    conn, security, repository, actors = context

    def failing_fingerprint(*args, **kwargs):
        raise ValueError("synthetic extraction failure")

    service = _enrollment_service(
        repository,
        security,
        face_engine=FakeFaceEngine(),
        fingerprint_extractor=failing_fingerprint,
    )
    with pytest.raises(ValueError, match="synthetic extraction failure"):
        service.enroll(
            actors["enroll"],
            patient_id="PAT_001",
            hospital_id="HOP_A",
            gallery_id="GAL_A",
            face_image=b"face",
            face_mime_type="image/png",
            fingerprint_image=b"finger",
        )
    assert conn.execute("SELECT COUNT(*) FROM biometric_references").fetchone()[0] == 0


def test_authorized_identification_persists_result_and_consumes_once(context):
    _conn, security, repository, actors, _ = _enroll_both(context)
    authorization_id = _authorization(repository, security, actors)
    service = IdentificationService(repository, security)
    response = service.search(
        actors["agent"],
        case_id="CASE_001",
        gallery_id="GAL_A",
        authorization_id=authorization_id,
        nonce="nonce-identification-1",
        timestamp=time.time(),
        engine_runner=_candidate_runner,
    )
    assert response["identity_status"] == "unconfirmed"
    assert response["result_id"]
    assert "template_bytes" not in response
    assert repository.get_search_result(response["result_id"], hospital_id="HOP_A").candidate_id == "PAT_001"
    with pytest.raises(SecurityError):
        service.search(
            actors["agent"],
            case_id="CASE_001",
            gallery_id="GAL_A",
            authorization_id=authorization_id,
            nonce="nonce-identification-2",
            timestamp=time.time(),
            engine_runner=_candidate_runner,
        )


def test_authorized_identification_runs_both_modalities_through_e3(context):
    _, security, repository, actors, _ = _enroll_both(context)
    authorization_id = _authorization(repository, security, actors, "CASE_BOTH")
    face_engine = FakeFaceEngine()
    face_searcher = lambda template, refs: [SimpleNamespace(
        patient_id="PAT_001", raw_score=0.92, higher_is_better=True, engine_version="2.6.0"
    )]
    fingerprint_matcher = lambda template, refs, jar: (FingerprintCandidate("PAT_001", 90.0, 1),)
    face_profile = CalibrationProfile(
        modality="face", engine_name="facenet-pytorch", engine_version="2.6.0",
        score_type="cosine_similarity", higher_is_better=True, raw_low=-1.0,
        raw_high=1.0, profile_id="face-service-test",
    )
    fingerprint_profile = CalibrationProfile(
        modality="fingerprint", engine_name="SourceAFIS", engine_version="3.18.1",
        score_type="sourceafis_similarity", higher_is_better=True, raw_low=0.0,
        raw_high=100.0, profile_id="finger-service-test",
    )
    service = IdentificationService(
        repository,
        security,
        face_engine=face_engine,
        face_searcher=face_searcher,
        fingerprint_extractor=lambda image, jar: b"finger-query",
        fingerprint_matcher=fingerprint_matcher,
        fingerprint_jar_file="synthetic.jar",
    )
    response = service.search(
        actors["agent"],
        case_id="CASE_BOTH",
        gallery_id="GAL_A",
        authorization_id=authorization_id,
        nonce="nonce-both",
        timestamp=time.time(),
        face_image=b"face",
        face_mime_type="image/png",
        fingerprint_image=b"finger",
        face_profile=face_profile,
        fingerprint_profile=fingerprint_profile,
        validated_settings=ValidatedDecisionSettings(
            validation_reference="synthetic-validation",
            fingerprint_profile_id="finger-service-test",
            fingerprint_threshold=0.7,
            fingerprint_margin=0.05,
            face_profile_id="face-service-test",
            fusion_threshold=0.7,
            fusion_margin=0.05,
            face_weight=0.5,
        ),
    )
    assert response["internal_mode"] == "multimodal"
    assert response["candidate_id"] == "PAT_001"
    assert response["identity_status"] == "unconfirmed"
    assert face_engine.calls == 1


def test_unauthorized_identification_never_invokes_engine(context):
    _, security, repository, actors, _ = _enroll_both(context)
    calls = []

    def engine(**kwargs):
        calls.append(kwargs)
        return _candidate_runner(**kwargs)

    service = IdentificationService(repository, security)
    repository.create_emergency_case("CASE_002", "HOP_A", gallery_id="GAL_A")
    with pytest.raises(SecurityError):
        service.search(
            actors["agent"],
            case_id="CASE_002",
            gallery_id="GAL_A",
            authorization_id="AUTH_INVALID",
            nonce="nonce-unauthorized",
            timestamp=time.time(),
            engine_runner=engine,
        )
    assert calls == []


def test_suspended_reference_is_excluded_from_identification(context):
    _, security, repository, actors, _ = _enroll_both(context)
    face_reference = repository.list_references(hospital_id="HOP_A", modality="face")[0]
    repository.suspend_reference(face_reference.reference_id)
    authorization_id = _authorization(repository, security, actors, "CASE_003")
    seen = []

    def runner(**kwargs):
        seen.append(kwargs["active_references"])
        return {
            **_candidate_runner(**kwargs),
            "internal_mode": "fingerprint_only",
            "used_modalities": ["fingerprint"],
            "face_score": None,
            "score_type": "fingerprint_normalized",
        }

    response = IdentificationService(repository, security).search(
        actors["agent"],
        case_id="CASE_003",
        gallery_id="GAL_A",
        authorization_id=authorization_id,
        nonce="nonce-suspended",
        timestamp=time.time(),
        engine_runner=runner,
    )
    assert response["decision"] == "candidate"
    assert {item["modality"] for item in seen[0]} == {"fingerprint"}


def test_emergency_service_generates_temporary_scope_and_closes_case(context):
    _, security, repository, actors = context
    service = EmergencyCaseService(repository, security)
    created = service.create(actors["agent"], gallery_id="GAL_A")
    assert created["case_id"].startswith("CASE_")
    assert created["temporary_identity"].startswith("TMP_")
    assert service.get(actors["agent"], created["case_id"])["status"] == "open"
    assert service.close(actors["agent"], created["case_id"])["status"] == "closed"


def test_reference_management_returns_no_ciphertext(context):
    _, security, repository, actors, _ = _enroll_both(context)
    reference_id = repository.list_references(hospital_id="HOP_A", modality="face")[0].reference_id
    service = ReferenceManagementService(repository, security)
    suspended = service.suspend(actors["enroll"], reference_id)
    assert suspended["status"] == "suspended"
    assert "encrypted_template" not in suspended
    deleted = service.delete(actors["enroll"], reference_id)
    assert deleted["status"] == "deleted"


def test_summary_access_requires_stored_candidate_result(context):
    _, security, repository, actors, _ = _enroll_both(context)
    authorization_id = _authorization(repository, security, actors, "CASE_004")
    response = IdentificationService(repository, security).search(
        actors["agent"],
        case_id="CASE_004",
        gallery_id="GAL_A",
        authorization_id=authorization_id,
        nonce="nonce-summary",
        timestamp=time.time(),
        engine_runner=_candidate_runner,
    )
    repository.create_medical_summary(
        patient_id="PAT_001",
        hospital_id="HOP_A",
        emergency_notes="Résumé entièrement fictif",
    )
    service = MedicalSummaryService(repository, security)
    grant = service.request_access(
        actors["doctor"],
        result_id=response["result_id"],
        reason="seconde décision fictive",
    )
    summary = service.read_summary(
        actors["doctor"],
        result_id=response["result_id"],
        grant_id=grant["grant_id"],
    )
    assert summary["identity_status"] == "unconfirmed"
    assert summary["emergency_notes"] == "Résumé entièrement fictif"
    with pytest.raises(SummaryAccessError):
        service.read_summary(
            actors["doctor"],
            result_id=response["result_id"],
            grant_id="GRANT_INVALID",
        )
