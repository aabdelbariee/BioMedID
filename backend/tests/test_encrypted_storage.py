"""Tests des frontières d'autorisation et des résultats persistés."""
from __future__ import annotations

import time

import pytest

from backend.app.database import open_database
from backend.app.security.config import SecuritySettings
from backend.app.security.crypto import TemplateCrypto
from backend.app.storage.repositories import StorageRepository


@pytest.fixture()
def repository(tmp_path):
    settings = SecuritySettings.for_testing()
    conn = open_database(str(tmp_path / "storage.db"))
    repo = StorageRepository(conn, TemplateCrypto(settings))
    repo.create_hospital("HOP_A", "Hôpital fictif A")
    repo.create_hospital("HOP_B", "Hôpital fictif B")
    repo.create_gallery("GAL_A", "HOP_A", "Galerie A")
    repo.create_gallery("GAL_B", "HOP_B", "Galerie B")
    repo.create_patient("PAT_A", "HOP_A")
    repo.create_patient("PAT_B", "HOP_B")
    yield conn, repo
    conn.close()


def _authorization(conn, case_id: str, authorization_id: str = "AUTH_001"):
    conn.execute(
        "INSERT INTO search_authorizations(authorization_id, case_id, doctor_id, medical_reason, issued_at, expires_at, status) "
        "VALUES (?, ?, 'STF_doctor', 'raison fictive', ?, ?, 'consumed')",
        (authorization_id, case_id, time.time(), time.time() + 300),
    )
    conn.commit()
    return authorization_id


def test_case_and_gallery_association_and_result_contract(repository):
    conn, repo = repository
    repo.create_gallery("GAL_A2", "HOP_A", "Galerie A2")
    case = repo.create_emergency_case("CASE_A", "HOP_A", gallery_id="GAL_A", temporary_identity="TEMP_001")
    authorization_id = _authorization(conn, case.case_id)
    result = repo.record_search_result(
        case_id=case.case_id,
        authorization_id=authorization_id,
        gallery_id="GAL_A",
        decision="candidate",
        mode="face_only",
        candidate_id="PAT_A",
        score=0.91,
        face_score=0.91,
        score_type="face_cosine_similarity",
    )
    assert result.identity_status == "unconfirmed"
    assert repo.get_search_result(result.result_id, hospital_id="HOP_A").candidate_id == "PAT_A"
    with pytest.raises(ValueError, match="CASE_GALLERY_MISMATCH"):
        repo.record_search_result(
            case_id=case.case_id,
            authorization_id=authorization_id,
            gallery_id="GAL_A2",
            decision="inconclusive",
            mode="none",
            reason_code="NO_MATCH",
            result_id="RES_002",
        )
    with pytest.raises(ValueError, match="AUTHORIZATION_CASE_MISMATCH"):
        repo.record_search_result(
            case_id=case.case_id,
            authorization_id="AUTH_OTHER",
            gallery_id="GAL_A",
            decision="inconclusive",
            mode="none",
            reason_code="NO_MATCH",
            result_id="RES_003",
        )


def test_cross_hospital_candidate_and_gallery_are_rejected(repository):
    conn, repo = repository
    case = repo.create_emergency_case("CASE_A", "HOP_A", gallery_id="GAL_A")
    authorization_id = _authorization(conn, case.case_id)
    with pytest.raises(LookupError):
        repo.record_search_result(
            case_id=case.case_id,
            authorization_id=authorization_id,
            gallery_id="GAL_A",
            decision="candidate",
            mode="face_only",
            candidate_id="PAT_B",
            score=0.8,
            result_id="RES_CROSS",
        )


def test_authorized_fictitious_summary_requires_matching_grant(repository):
    conn, repo = repository
    repo.create_medical_summary(patient_id="PAT_A", hospital_id="HOP_A", emergency_notes="Fiche fictive")
    case = repo.create_emergency_case("CASE_A", "HOP_A", gallery_id="GAL_A")
    grant_id = "GRANT_001"
    conn.execute(
        "INSERT INTO summary_access_grants(grant_id, case_id, candidate_id, doctor_id, reason, granted_at, expires_at) "
        "VALUES (?, ?, 'PAT_A', 'STF_doctor', 'raison fictive', ?, ?)",
        (grant_id, case.case_id, time.time(), time.time() + 300),
    )
    conn.commit()
    summary = repo.get_authorized_summary(
        case_id=case.case_id, candidate_id="PAT_A", grant_id=grant_id,
        doctor_id="STF_doctor", hospital_id="HOP_A",
    )
    assert summary.emergency_notes == "Fiche fictive"
    with pytest.raises(PermissionError, match="SUMMARY_ACCESS_DENIED"):
        repo.get_authorized_summary(
            case_id=case.case_id, candidate_id="PAT_A", grant_id=grant_id,
            doctor_id="STF_other", hospital_id="HOP_A",
        )


def test_invalid_result_scores_and_lifecycle_are_rejected(repository):
    conn, repo = repository
    case = repo.create_emergency_case("CASE_A", "HOP_A", gallery_id="GAL_A")
    authorization_id = _authorization(conn, case.case_id)
    with pytest.raises(ValueError, match="INVALID_SCORE"):
        repo.record_search_result(
            case_id=case.case_id, authorization_id=authorization_id, gallery_id="GAL_A",
            decision="candidate", mode="face_only", candidate_id="PAT_A", score=float("nan"),
            result_id="RES_BAD",
        )
    repo.close_case(case.case_id)
    with pytest.raises(ValueError, match="CASE_NOT_OPEN"):
        repo.record_search_result(
            case_id=case.case_id, authorization_id=authorization_id, gallery_id="GAL_A",
            decision="inconclusive", mode="none", reason_code="CASE_CLOSED", result_id="RES_CLOSED",
        )
