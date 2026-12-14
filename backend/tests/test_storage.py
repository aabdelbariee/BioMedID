"""Tests du schéma métier E4 sur des bases SQLite isolées."""
from __future__ import annotations

import sqlite3

import pytest

from backend.app.database import init_database, open_database, table_names
from backend.app.security.access import decrypt_active_references
from backend.app.security.config import SecuritySettings
from backend.app.security.crypto import TemplateCrypto
from backend.app.storage.migrations import SCHEMA_VERSION, current_storage_version
from backend.app.storage.repositories import StorageRepository


@pytest.fixture()
def storage(tmp_path):
    settings = SecuritySettings.for_testing()
    db_path = tmp_path / "biomedid.sqlite3"
    conn = open_database(str(db_path))
    crypto = TemplateCrypto(settings)
    repository = StorageRepository(conn, crypto)
    repository.create_hospital("HOP_A", "Hôpital fictif A")
    repository.create_gallery("GAL_A", "HOP_A", "Galerie fictive A")
    repository.create_patient("PAT_001", "HOP_A")
    yield conn, repository, crypto, db_path
    conn.close()


def test_database_initialization_is_idempotent_and_enables_foreign_keys(storage):
    conn, _, _, _ = storage
    init_database(conn)
    init_database(conn)
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert current_storage_version(conn) == SCHEMA_VERSION
    assert {"patients", "biometric_references", "emergency_cases", "search_results", "medical_summaries"} <= table_names(conn)
    assert {"staff", "search_authorizations", "audit_events"} <= table_names(conn)


def test_foreign_keys_reject_orphan_business_rows(storage):
    conn, _, _, _ = storage
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO biometric_references("
            "reference_id, patient_id, gallery_id, modality, encrypted_template, crypto_nonce, key_version, "
            "template_format, engine_name, engine_version, status, created_at, updated_at"
            ") VALUES ('REF_ORPHAN', 'PAT_UNKNOWN', 'GAL_A', 'face', 'cipher', 'nonce', 'v1', 'fmt', 'engine', '1', 'active', 'now', 'now')"
        )
    conn.rollback()


def test_sqlite_triggers_reject_cross_scope_reference_and_case(storage):
    conn, repository, _, _ = storage
    repository.create_hospital("HOP_B", "Hôpital fictif B")
    repository.create_gallery("GAL_B", "HOP_B", "Galerie fictive B")
    repository.create_patient("PAT_B", "HOP_B")
    with pytest.raises(sqlite3.IntegrityError, match="INVALID_REFERENCE_SCOPE"):
        conn.execute(
            "INSERT INTO biometric_references("
            "reference_id, patient_id, gallery_id, modality, encrypted_template, crypto_nonce, key_version, "
            "template_format, engine_name, engine_version, status, created_at, updated_at"
            ") VALUES ('REF_CROSS', 'PAT_001', 'GAL_B', 'face', 'cipher', 'nonce', 'v1', 'fmt', 'engine', '1', 'active', 'now', 'now')"
        )
    conn.rollback()
    with pytest.raises(sqlite3.IntegrityError, match="INVALID_CASE_SCOPE"):
        conn.execute(
            "INSERT INTO emergency_cases(case_id, hospital_id, gallery_id, status, created_at, closed_at, updated_at) "
            "VALUES ('CASE_CROSS', 'HOP_A', 'GAL_B', 'open', 'now', NULL, 'now')"
        )
    conn.rollback()


def test_patient_gallery_scope_and_duplicate_patients_are_enforced(storage):
    _, repository, _, _ = storage
    with pytest.raises(ValueError, match="DUPLICATE_PATIENT"):
        repository.create_patient("PAT_001", "HOP_A")
    repository.create_hospital("HOP_B", "Hôpital fictif B")
    repository.create_gallery("GAL_B", "HOP_B", "Galerie fictive B")
    with pytest.raises(LookupError):
        repository.register_reference(
            patient_id="PAT_001", gallery_id="GAL_B", modality="face", template_bytes=b"x",
            template_format="fmt", engine_name="engine", engine_version="1",
        )


def test_encrypted_reference_round_trip_and_plaintext_is_absent(storage):
    conn, repository, crypto, _ = storage
    raw_template = b"synthetic-template-not-a-real-biometric"
    reference = repository.register_reference(
        patient_id="PAT_001", gallery_id="GAL_A", modality="face", template_bytes=raw_template,
        template_format="float32-l2-512-v1", engine_name="facenet-pytorch", engine_version="2.6.0",
    )
    assert reference.encrypted_template is not None
    assert raw_template.decode() not in reference.encrypted_template
    stored = conn.execute(
        "SELECT encrypted_template, crypto_nonce, key_version FROM biometric_references WHERE reference_id = ?",
        (reference.reference_id,),
    ).fetchone()
    assert all(stored[field] for field in ("encrypted_template", "crypto_nonce", "key_version"))
    assert raw_template not in conn.iterdump().__str__().encode()
    eligible = repository.get_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="face")
    assert "template_bytes" not in eligible[0]
    decrypted = repository.decrypt_eligible_references(
        hospital_id="HOP_A", gallery_id="GAL_A", modality="face", crypto=crypto
    )
    assert decrypted[0]["template_bytes"] == raw_template
    assert decrypted[0]["patient_id"] == "PAT_001"
    bridged = decrypt_active_references(crypto, eligible)
    assert bridged[0]["template_bytes"] == raw_template
    assert bridged[0]["gallery_id"] == "GAL_A"
    assert bridged[0]["hospital_id"] == "HOP_A"


def test_key_version_rotation_and_invalid_metadata_are_handled(tmp_path):
    key_v1 = b"1" * 32
    key_v2 = b"2" * 32
    settings = SecuritySettings(
        keyring={"v1": key_v1, "v2": key_v2}, active_key_version="v2",
        audit_hmac_key=b"a" * 32, session_secret=b"s" * 32, db_path=str(tmp_path / "rotation.db"),
    )
    conn = open_database(settings.db_path)
    repository = StorageRepository(conn, TemplateCrypto(settings))
    repository.create_hospital("HOP_A", "Hôpital fictif A")
    repository.create_gallery("GAL_A", "HOP_A", "Galerie fictive A")
    repository.create_patient("PAT_001", "HOP_A")
    repository.register_reference(
        patient_id="PAT_001", gallery_id="GAL_A", modality="fingerprint", template_bytes=b"v1-template",
        template_format="sourceafis-cbor-v1", engine_name="SourceAFIS", engine_version="3.18.1",
        key_version="v1",
    )
    assert repository.decrypt_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="fingerprint")[0]["template_bytes"] == b"v1-template"
    conn.execute("UPDATE biometric_references SET template_format = 'tampered' WHERE patient_id = 'PAT_001'")
    conn.commit()
    with pytest.raises(Exception, match="DECRYPTION_FAILED|invalid|invalide"):
        repository.decrypt_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="fingerprint")
    conn.close()


def test_reference_replacement_is_atomic_and_lifecycle_filters(storage):
    conn, repository, _, _ = storage
    old = repository.register_reference(
        patient_id="PAT_001", gallery_id="GAL_A", modality="fingerprint", template_bytes=b"old",
        template_format="sourceafis-cbor-v1", engine_name="SourceAFIS", engine_version="3.18.1",
    )
    with pytest.raises(ValueError, match="DUPLICATE_ACTIVE_REFERENCE"):
        repository.register_reference(
            patient_id="PAT_001", gallery_id="GAL_A", modality="fingerprint", template_bytes=b"duplicate",
            template_format="sourceafis-cbor-v1", engine_name="SourceAFIS", engine_version="3.18.1",
        )
    with pytest.raises(ValueError, match="REFERENCE_REPLACEMENT_ROLLBACK"):
        repository.replace_reference(
            patient_id="PAT_001", gallery_id="GAL_A", modality="fingerprint", template_bytes=b"replacement",
            template_format="sourceafis-cbor-v1", engine_name="SourceAFIS", engine_version="3.18.1",
            reference_id=old.reference_id,
        )
    assert repository.get_reference(old.reference_id).status == "active"
    new = repository.replace_reference(
        patient_id="PAT_001", gallery_id="GAL_A", modality="fingerprint", template_bytes=b"replacement",
        template_format="sourceafis-cbor-v1", engine_name="SourceAFIS", engine_version="3.18.1",
    )
    assert repository.get_reference(old.reference_id).status == "revoked"
    assert [item["patient_id"] for item in repository.get_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="fingerprint")] == ["PAT_001"]
    assert repository.get_reference(new.reference_id).status == "active"
    suspended = repository.suspend_reference(new.reference_id)
    assert suspended.status == "suspended"
    assert repository.get_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="fingerprint") == []
    repository.reactivate_reference(new.reference_id)
    repository.revoke_reference(new.reference_id)
    assert repository.get_eligible_references(hospital_id="HOP_A", gallery_id="GAL_A", modality="fingerprint") == []
    with pytest.raises(ValueError, match="INVALID_REFERENCE_LIFECYCLE"):
        repository.reactivate_reference(new.reference_id)
    deleted = repository.delete_reference(new.reference_id)
    assert deleted.status == "deleted"
    assert deleted.encrypted_template is None
    assert conn.execute("SELECT encrypted_template FROM biometric_references WHERE reference_id = ?", (new.reference_id,)).fetchone()[0] is None


def test_persistence_after_restart(storage):
    _, repository, _, db_path = storage
    repository.create_medical_summary(patient_id="PAT_001", hospital_id="HOP_A", emergency_notes="Résumé fictif")
    repository._conn.close()
    reopened = open_database(str(db_path))
    reopened_repository = StorageRepository(reopened)
    assert reopened_repository.get_patient("PAT_001", hospital_id="HOP_A").status == "active"
    assert reopened_repository.get_medical_summary(patient_id="PAT_001", hospital_id="HOP_A").emergency_notes == "Résumé fictif"
    reopened.close()
