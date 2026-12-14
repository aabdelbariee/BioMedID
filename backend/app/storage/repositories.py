"""Dépôts transactionnels pour les objets métier E4.

Les méthodes de ce module ne connaissent pas les routes FastAPI. Elles
imposent les frontières d'hôpital et de galerie, utilisent exclusivement des
requêtes paramétrées et délèguent le chiffrement des gabarits à E2.
"""
from __future__ import annotations

import math
import re
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app.security.crypto import TemplateCrypto
from backend.app.storage.models import (
    BiometricReference,
    CaseStatus,
    EmergencyCase,
    Gallery,
    GalleryStatus,
    Hospital,
    HospitalStatus,
    MedicalSummary,
    Patient,
    PatientStatus,
    ReferenceStatus,
    SearchDecision,
    SearchResult,
    SummaryAccessBinding,
    enum_value,
)

_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MODALITIES = frozenset({"face", "fingerprint"})
_REFERENCE_TRANSITIONS = {
    "active": frozenset({"active", "suspended", "revoked", "deleted"}),
    "suspended": frozenset({"suspended", "active", "revoked", "deleted"}),
    "revoked": frozenset({"revoked", "deleted"}),
    "deleted": frozenset({"deleted"}),
}
_PATIENT_TRANSITIONS = {
    "active": frozenset({"active", "suspended", "deleted"}),
    "suspended": frozenset({"suspended", "active", "deleted"}),
    "deleted": frozenset({"deleted"}),
}


def _now_text(now: str | datetime | None = None) -> str:
    if now is None:
        value = datetime.now(UTC)
    elif isinstance(now, datetime):
        value = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    elif isinstance(now, str) and now.strip():
        return now
    else:
        raise ValueError("INVALID_TIMESTAMP")
    return value.astimezone(UTC).isoformat(timespec="seconds")


def _id(value: str, field: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"INVALID_{field.upper()}")
    return value


def _text(value: str, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ValueError(f"INVALID_{field.upper()}")
    return value


def _optional_text(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    return _text(value, field)


def _finite(value: float | None, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"INVALID_{field.upper()}")
    return float(value)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class StorageRepository:
    """Dépôt métier attaché à une connexion SQLite déjà initialisée."""

    def __init__(self, conn: sqlite3.Connection, crypto: TemplateCrypto | None = None):
        self._conn = conn
        self._crypto = crypto

    def _require_crypto(self, crypto: TemplateCrypto | None) -> TemplateCrypto:
        resolved = crypto or self._crypto
        if resolved is None:
            raise ValueError("CRYPTO_SERVICE_REQUIRED")
        return resolved

    def _hospital_row(self, hospital_id: str, *, active_only: bool = False) -> sqlite3.Row:
        _id(hospital_id, "hospital_id")
        query = "SELECT * FROM hospitals WHERE hospital_id = ?"
        params: list[Any] = [hospital_id]
        if active_only:
            query += " AND status = 'active'"
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("HOSPITAL_NOT_FOUND")
        return row

    def _scope_row(self, patient_id: str, gallery_id: str) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT p.patient_id, p.hospital_id AS patient_hospital_id, p.status AS patient_status, "
            "g.gallery_id, g.hospital_id AS gallery_hospital_id, g.status AS gallery_status "
            "FROM patients p JOIN galleries g ON g.hospital_id = p.hospital_id "
            "WHERE p.patient_id = ? AND g.gallery_id = ?",
            (patient_id, gallery_id),
        ).fetchone()
        if row is None:
            raise LookupError("PATIENT_OR_GALLERY_NOT_FOUND")
        return row

    def create_hospital(
        self,
        hospital_id: str,
        display_name: str,
        *,
        status: str | HospitalStatus = "active",
        now: str | datetime | None = None,
    ) -> Hospital:
        hospital_id = _id(hospital_id, "hospital_id")
        display_name = _text(display_name, "display_name")
        status = enum_value(status)
        if status not in {item.value for item in HospitalStatus}:
            raise ValueError("INVALID_HOSPITAL_STATUS")
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO hospitals(hospital_id, display_name, status, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (hospital_id, display_name, status, timestamp, timestamp),
                )
        except sqlite3.IntegrityError:
            raise ValueError("DUPLICATE_HOSPITAL") from None
        return self.get_hospital(hospital_id)

    def ensure_hospital(
        self,
        hospital_id: str,
        display_name: str = "Hôpital fictif BioMed-ID",
        *,
        now: str | datetime | None = None,
    ) -> Hospital:
        """Crée le périmètre fictif s'il n'existe pas encore."""
        try:
            return self.get_hospital(hospital_id)
        except LookupError:
            return self.create_hospital(hospital_id, display_name, now=now)

    def get_hospital(self, hospital_id: str) -> Hospital:
        row = self._hospital_row(hospital_id)
        return Hospital.from_row(row)

    def create_patient(
        self,
        patient_id: str,
        hospital_id: str,
        *,
        status: str | PatientStatus = PatientStatus.ACTIVE,
        now: str | datetime | None = None,
    ) -> Patient:
        patient_id = _id(patient_id, "patient_id")
        hospital_id = _id(hospital_id, "hospital_id")
        status = enum_value(status)
        if status not in {item.value for item in PatientStatus}:
            raise ValueError("INVALID_PATIENT_STATUS")
        self._hospital_row(hospital_id, active_only=status == PatientStatus.ACTIVE.value)
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO patients(patient_id, hospital_id, status, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (patient_id, hospital_id, status, timestamp, timestamp),
                )
        except sqlite3.IntegrityError:
            raise ValueError("DUPLICATE_PATIENT") from None
        return self.get_patient(patient_id, hospital_id=hospital_id)

    def get_patient(self, patient_id: str, *, hospital_id: str | None = None) -> Patient:
        patient_id = _id(patient_id, "patient_id")
        query = "SELECT * FROM patients WHERE patient_id = ?"
        params: list[Any] = [patient_id]
        if hospital_id is not None:
            hospital_id = _id(hospital_id, "hospital_id")
            query += " AND hospital_id = ?"
            params.append(hospital_id)
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("PATIENT_NOT_FOUND")
        return Patient.from_row(row)

    def set_patient_status(
        self,
        patient_id: str,
        status: str | PatientStatus,
        *,
        hospital_id: str | None = None,
        now: str | datetime | None = None,
    ) -> Patient:
        patient = self.get_patient(patient_id, hospital_id=hospital_id)
        new_status = enum_value(status)
        if new_status not in _PATIENT_TRANSITIONS[patient.status]:
            raise ValueError("INVALID_PATIENT_LIFECYCLE")
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "UPDATE patients SET status = ?, updated_at = ? WHERE patient_id = ?",
                    (new_status, timestamp, patient.patient_id),
                )
                if new_status == PatientStatus.DELETED.value:
                    self._conn.execute(
                        "UPDATE biometric_references SET status = 'deleted', "
                        "encrypted_template = NULL, crypto_nonce = NULL, key_version = NULL, updated_at = ? "
                        "WHERE patient_id = ? AND status IN ('active', 'suspended', 'revoked')",
                        (timestamp, patient.patient_id),
                    )
        except sqlite3.IntegrityError as exc:
            raise ValueError(str(exc)) from None
        return self.get_patient(patient.patient_id, hospital_id=patient.hospital_id)

    def create_gallery(
        self,
        gallery_id: str,
        hospital_id: str,
        display_name: str,
        *,
        status: str | GalleryStatus = GalleryStatus.ACTIVE,
        now: str | datetime | None = None,
    ) -> Gallery:
        gallery_id = _id(gallery_id, "gallery_id")
        hospital_id = _id(hospital_id, "hospital_id")
        display_name = _text(display_name, "display_name")
        status = enum_value(status)
        if status not in {item.value for item in GalleryStatus}:
            raise ValueError("INVALID_GALLERY_STATUS")
        self._hospital_row(hospital_id, active_only=status == GalleryStatus.ACTIVE.value)
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO galleries(gallery_id, hospital_id, display_name, status, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (gallery_id, hospital_id, display_name, status, timestamp, timestamp),
                )
        except sqlite3.IntegrityError:
            raise ValueError("DUPLICATE_GALLERY") from None
        return self.get_gallery(gallery_id, hospital_id=hospital_id)

    def get_gallery(self, gallery_id: str, *, hospital_id: str | None = None) -> Gallery:
        gallery_id = _id(gallery_id, "gallery_id")
        query = "SELECT * FROM galleries WHERE gallery_id = ?"
        params: list[Any] = [gallery_id]
        if hospital_id is not None:
            hospital_id = _id(hospital_id, "hospital_id")
            query += " AND hospital_id = ?"
            params.append(hospital_id)
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("GALLERY_NOT_FOUND")
        return Gallery.from_row(row)

    def create_emergency_case(
        self,
        case_id: str,
        hospital_id: str,
        *,
        gallery_id: str | None = None,
        temporary_identity: str | None = None,
        now: str | datetime | None = None,
    ) -> EmergencyCase:
        case_id = _id(case_id, "case_id")
        hospital_id = _id(hospital_id, "hospital_id")
        gallery_id = _id(gallery_id, "gallery_id") if gallery_id is not None else None
        temporary_identity = _optional_text(temporary_identity, "temporary_identity")
        self._hospital_row(hospital_id, active_only=True)
        if gallery_id is not None:
            gallery = self.get_gallery(gallery_id, hospital_id=hospital_id)
            if gallery.status != GalleryStatus.ACTIVE.value:
                raise ValueError("INVALID_GALLERY_LIFECYCLE")
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO emergency_cases(case_id, hospital_id, gallery_id, temporary_identity, status, created_at, closed_at, updated_at) "
                    "VALUES (?, ?, ?, ?, 'open', ?, NULL, ?)",
                    (case_id, hospital_id, gallery_id, temporary_identity, timestamp, timestamp),
                )
        except sqlite3.IntegrityError:
            raise ValueError("DUPLICATE_CASE") from None
        return self.get_case(case_id, hospital_id=hospital_id)

    def get_case(self, case_id: str, *, hospital_id: str | None = None) -> EmergencyCase:
        case_id = _id(case_id, "case_id")
        query = "SELECT * FROM emergency_cases WHERE case_id = ?"
        params: list[Any] = [case_id]
        if hospital_id is not None:
            hospital_id = _id(hospital_id, "hospital_id")
            query += " AND hospital_id = ?"
            params.append(hospital_id)
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("CASE_NOT_FOUND")
        return EmergencyCase.from_row(row)

    def close_case(
        self,
        case_id: str,
        *,
        hospital_id: str | None = None,
        cancelled: bool = False,
        now: str | datetime | None = None,
    ) -> EmergencyCase:
        case = self.get_case(case_id, hospital_id=hospital_id)
        if case.status != CaseStatus.OPEN.value:
            raise ValueError("INVALID_CASE_LIFECYCLE")
        timestamp = _now_text(now)
        status = CaseStatus.CANCELLED.value if cancelled else CaseStatus.CLOSED.value
        with self._conn:
            self._conn.execute(
                "UPDATE emergency_cases SET status = ?, closed_at = ?, updated_at = ? WHERE case_id = ?",
                (status, timestamp, timestamp, case.case_id),
            )
        return self.get_case(case.case_id, hospital_id=case.hospital_id)

    def _reference_scope(self, patient_id: str, gallery_id: str) -> sqlite3.Row:
        row = self._scope_row(patient_id, gallery_id)
        if row["patient_hospital_id"] != row["gallery_hospital_id"]:
            raise ValueError("HOSPITAL_SCOPE_MISMATCH")
        if row["patient_status"] != PatientStatus.ACTIVE.value:
            raise ValueError("PATIENT_NOT_ACTIVE")
        if row["gallery_status"] != GalleryStatus.ACTIVE.value:
            raise ValueError("GALLERY_NOT_ACTIVE")
        return row

    def _encrypted_template(
        self,
        crypto: TemplateCrypto | None,
        template_bytes: bytes,
        *,
        patient_id: str,
        modality: str,
        template_format: str,
        engine_version: str,
        key_version: str | None,
    ) -> dict[str, Any]:
        if not isinstance(template_bytes, (bytes, bytearray)) or not template_bytes:
            raise ValueError("INVALID_TEMPLATE_BYTES")
        if modality not in _MODALITIES:
            raise ValueError("INVALID_MODALITY")
        template_format = _text(template_format, "template_format")
        engine_version = _text(engine_version, "engine_version")
        result = self._require_crypto(crypto).encrypt_template(
            bytes(template_bytes),
            patient_id=patient_id,
            modality=modality,
            template_format=template_format,
            engine_version=engine_version,
            key_version=key_version,
        )
        return result

    def _insert_reference(
        self,
        *,
        reference_id: str,
        patient_id: str,
        gallery_id: str,
        modality: str,
        encrypted: dict[str, Any],
        template_format: str,
        engine_name: str,
        engine_version: str,
        status: str,
        timestamp: str,
    ) -> None:
        self._conn.execute(
            "INSERT INTO biometric_references("
            "reference_id, patient_id, gallery_id, modality, encrypted_template, crypto_nonce, key_version, "
            "template_format, engine_name, engine_version, status, created_at, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reference_id, patient_id, gallery_id, modality,
                encrypted["encrypted_blob"], encrypted["crypto_nonce"], encrypted["key_version"],
                template_format, engine_name, engine_version, status, timestamp, timestamp,
            ),
        )

    def register_reference(
        self,
        *,
        patient_id: str,
        gallery_id: str,
        modality: str,
        template_bytes: bytes,
        template_format: str,
        engine_name: str,
        engine_version: str,
        reference_id: str | None = None,
        key_version: str | None = None,
        crypto: TemplateCrypto | None = None,
        now: str | datetime | None = None,
    ) -> BiometricReference:
        patient_id = _id(patient_id, "patient_id")
        gallery_id = _id(gallery_id, "gallery_id")
        modality = _text(modality, "modality")
        engine_name = _text(engine_name, "engine_name")
        engine_version = _text(engine_version, "engine_version")
        if modality not in _MODALITIES:
            raise ValueError("INVALID_MODALITY")
        reference_id = _id(reference_id or _new_id("REF"), "reference_id")
        template_format = _text(template_format, "template_format")
        scope = self._reference_scope(patient_id, gallery_id)
        encrypted = self._encrypted_template(
            crypto, template_bytes, patient_id=patient_id, modality=modality,
            template_format=template_format, engine_version=engine_version, key_version=key_version,
        )
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._insert_reference(
                    reference_id=reference_id, patient_id=patient_id, gallery_id=gallery_id,
                    modality=modality, encrypted=encrypted, template_format=template_format,
                    engine_name=engine_name, engine_version=engine_version,
                    status=ReferenceStatus.ACTIVE.value, timestamp=timestamp,
                )
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if "uq_active_reference" in message or "UNIQUE constraint failed" in message:
                raise ValueError("DUPLICATE_ACTIVE_REFERENCE") from None
            raise ValueError("REFERENCE_STORAGE_CONSTRAINT") from exc
        return self.get_reference(reference_id, hospital_id=scope["patient_hospital_id"])

    def register_references_transactional(
        self,
        references: list[dict[str, Any]],
        *,
        replace_existing: bool = False,
        crypto: TemplateCrypto | None = None,
        now: str | datetime | None = None,
    ) -> list[BiometricReference]:
        """Chiffre et écrit plusieurs modalités dans une seule transaction.

        Les octets sont validés et chiffrés avant toute écriture. Si une
        contrainte échoue, la révocation éventuelle des anciennes références
        et toutes les nouvelles insertions sont annulées ensemble.
        """
        if not isinstance(references, (list, tuple)) or not references:
            raise ValueError("REFERENCE_BUNDLE_REQUIRED")

        prepared: list[dict[str, Any]] = []
        scopes: dict[str, str] = {}
        modalities: set[tuple[str, str]] = set()
        reference_ids: set[str] = set()
        old_ids: list[str] = []
        for item in references:
            if not isinstance(item, dict):
                raise TypeError("INVALID_REFERENCE_BUNDLE")
            patient_id = _id(item.get("patient_id"), "patient_id")
            gallery_id = _id(item.get("gallery_id"), "gallery_id")
            modality = _text(item.get("modality"), "modality")
            if modality not in _MODALITIES:
                raise ValueError("INVALID_MODALITY")
            scope = self._reference_scope(patient_id, gallery_id)
            scopes[patient_id] = scope["patient_hospital_id"]
            key = (patient_id, modality)
            if key in modalities:
                raise ValueError("DUPLICATE_BUNDLE_MODALITY")
            modalities.add(key)
            reference_id = _id(item.get("reference_id") or _new_id("REF"), "reference_id")
            if reference_id in reference_ids:
                raise ValueError("DUPLICATE_BUNDLE_REFERENCE_ID")
            reference_ids.add(reference_id)
            template_format = _text(item.get("template_format"), "template_format")
            engine_name = _text(item.get("engine_name"), "engine_name")
            engine_version = _text(item.get("engine_version"), "engine_version")
            encrypted = self._encrypted_template(
                crypto,
                item.get("template_bytes"),
                patient_id=patient_id,
                modality=modality,
                template_format=template_format,
                engine_version=engine_version,
                key_version=item.get("key_version"),
            )
            if replace_existing:
                old = self._conn.execute(
                    "SELECT reference_id FROM biometric_references "
                    "WHERE patient_id = ? AND gallery_id = ? AND modality = ? AND status = 'active'",
                    (patient_id, gallery_id, modality),
                ).fetchone()
                if old is not None:
                    old_ids.append(old["reference_id"])
            prepared.append({
                "reference_id": reference_id,
                "patient_id": patient_id,
                "gallery_id": gallery_id,
                "modality": modality,
                "encrypted": encrypted,
                "template_format": template_format,
                "engine_name": engine_name,
                "engine_version": engine_version,
            })

        timestamp = _now_text(now)
        try:
            with self._conn:
                if old_ids:
                    for old_id in old_ids:
                        self._conn.execute(
                            "UPDATE biometric_references SET status = 'revoked', updated_at = ? "
                            "WHERE reference_id = ? AND status = 'active'",
                            (timestamp, old_id),
                        )
                for item in prepared:
                    self._insert_reference(
                        reference_id=item["reference_id"],
                        patient_id=item["patient_id"],
                        gallery_id=item["gallery_id"],
                        modality=item["modality"],
                        encrypted=item["encrypted"],
                        template_format=item["template_format"],
                        engine_name=item["engine_name"],
                        engine_version=item["engine_version"],
                        status=ReferenceStatus.ACTIVE.value,
                        timestamp=timestamp,
                    )
        except sqlite3.IntegrityError as exc:
            raise ValueError("REFERENCE_BUNDLE_STORAGE_CONSTRAINT") from exc
        return [
            self.get_reference(item["reference_id"], hospital_id=scopes[item["patient_id"]])
            for item in prepared
        ]

    def replace_reference(
        self,
        *,
        patient_id: str,
        gallery_id: str,
        modality: str,
        template_bytes: bytes,
        template_format: str,
        engine_name: str,
        engine_version: str,
        reference_id: str | None = None,
        key_version: str | None = None,
        crypto: TemplateCrypto | None = None,
        now: str | datetime | None = None,
    ) -> BiometricReference:
        """Révoque l'ancien actif et insère le nouveau dans une transaction."""
        patient_id = _id(patient_id, "patient_id")
        gallery_id = _id(gallery_id, "gallery_id")
        if modality not in _MODALITIES:
            raise ValueError("INVALID_MODALITY")
        scope = self._reference_scope(patient_id, gallery_id)
        old = self._conn.execute(
            "SELECT reference_id FROM biometric_references "
            "WHERE patient_id = ? AND gallery_id = ? AND modality = ? AND status = 'active'",
            (patient_id, gallery_id, modality),
        ).fetchone()
        if old is None:
            raise LookupError("ACTIVE_REFERENCE_NOT_FOUND")
        reference_id = _id(reference_id or _new_id("REF"), "reference_id")
        template_format = _text(template_format, "template_format")
        engine_name = _text(engine_name, "engine_name")
        engine_version = _text(engine_version, "engine_version")
        encrypted = self._encrypted_template(
            crypto, template_bytes, patient_id=patient_id, modality=modality,
            template_format=template_format, engine_version=engine_version, key_version=key_version,
        )
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "UPDATE biometric_references SET status = 'revoked', updated_at = ? "
                    "WHERE reference_id = ? AND status = 'active'",
                    (timestamp, old["reference_id"]),
                )
                self._insert_reference(
                    reference_id=reference_id, patient_id=patient_id, gallery_id=gallery_id,
                    modality=modality, encrypted=encrypted, template_format=template_format,
                    engine_name=engine_name, engine_version=engine_version,
                    status=ReferenceStatus.ACTIVE.value, timestamp=timestamp,
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("REFERENCE_REPLACEMENT_ROLLBACK") from exc
        return self.get_reference(reference_id, hospital_id=scope["patient_hospital_id"])

    def get_reference(self, reference_id: str, *, hospital_id: str | None = None) -> BiometricReference:
        reference_id = _id(reference_id, "reference_id")
        query = "SELECT br.*, g.hospital_id FROM biometric_references br JOIN galleries g ON g.gallery_id = br.gallery_id WHERE br.reference_id = ?"
        params: list[Any] = [reference_id]
        if hospital_id is not None:
            hospital_id = _id(hospital_id, "hospital_id")
            query += " AND g.hospital_id = ?"
            params.append(hospital_id)
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("REFERENCE_NOT_FOUND")
        return BiometricReference.from_row(row)

    def list_references(
        self,
        *,
        hospital_id: str,
        gallery_id: str | None = None,
        patient_id: str | None = None,
        modality: str | None = None,
        include_deleted: bool = False,
    ) -> list[BiometricReference]:
        hospital_id = _id(hospital_id, "hospital_id")
        query = (
            "SELECT br.*, g.hospital_id FROM biometric_references br "
            "JOIN galleries g ON g.gallery_id = br.gallery_id "
            "WHERE g.hospital_id = ?"
        )
        params: list[Any] = [hospital_id]
        if gallery_id is not None:
            query += " AND br.gallery_id = ?"
            params.append(_id(gallery_id, "gallery_id"))
        if patient_id is not None:
            query += " AND br.patient_id = ?"
            params.append(_id(patient_id, "patient_id"))
        if modality is not None:
            if modality not in _MODALITIES:
                raise ValueError("INVALID_MODALITY")
            query += " AND br.modality = ?"
            params.append(modality)
        if not include_deleted:
            query += " AND br.status <> 'deleted'"
        query += " ORDER BY br.created_at, br.reference_id"
        return [BiometricReference.from_row(row) for row in self._conn.execute(query, params).fetchall()]

    def list_eligible_references(
        self,
        *,
        hospital_id: str,
        gallery_id: str,
        modality: str,
    ) -> list[BiometricReference]:
        hospital_id = _id(hospital_id, "hospital_id")
        gallery_id = _id(gallery_id, "gallery_id")
        if modality not in _MODALITIES:
            raise ValueError("INVALID_MODALITY")
        rows = self._conn.execute(
            "SELECT br.*, g.hospital_id FROM biometric_references br "
            "JOIN patients p ON p.patient_id = br.patient_id "
            "JOIN galleries g ON g.gallery_id = br.gallery_id "
            "WHERE g.hospital_id = ? AND br.gallery_id = ? AND br.modality = ? "
            "AND br.status = 'active' AND p.status = 'active' AND g.status = 'active' "
            "ORDER BY br.patient_id",
            (hospital_id, gallery_id, modality),
        ).fetchall()
        return [BiometricReference.from_row(row) for row in rows]

    def get_eligible_references(self, *, hospital_id: str, gallery_id: str, modality: str) -> list[dict[str, Any]]:
        """Retourne uniquement le chiffré et ses métadonnées, jamais le clair."""
        return [item.as_encrypted_record() for item in self.list_eligible_references(
            hospital_id=hospital_id, gallery_id=gallery_id, modality=modality
        )]

    def decrypt_eligible_references(
        self,
        *,
        hospital_id: str,
        gallery_id: str,
        modality: str,
        crypto: TemplateCrypto | None = None,
    ) -> list[dict[str, Any]]:
        """Déchiffre en mémoire pour un appel moteur immédiat et non persistant."""
        service = self._require_crypto(crypto)
        result: list[dict[str, Any]] = []
        for record in self.get_eligible_references(
            hospital_id=hospital_id, gallery_id=gallery_id, modality=modality
        ):
            template_bytes = service.decrypt_template(
                encrypted_blob=record["encrypted_blob"],
                crypto_nonce=record["crypto_nonce"],
                key_version=record["key_version"],
                patient_id=record["patient_id"],
                modality=record["modality"],
                template_format=record["template_format"],
                engine_version=record["engine_version"],
            )
            result.append({
                "reference_id": record["reference_id"],
                "patient_id": record["patient_id"],
                "gallery_id": record["gallery_id"],
                "hospital_id": record["hospital_id"],
                "modality": record["modality"],
                "status": record["status"],
                "template_bytes": template_bytes,
                "template_format": record["template_format"],
                "engine_name": record["engine_name"],
                "engine_version": record["engine_version"],
            })
        return result

    def _transition_reference(
        self,
        reference_id: str,
        target: str | ReferenceStatus,
        *,
        hospital_id: str | None = None,
        now: str | datetime | None = None,
    ) -> BiometricReference:
        current = self.get_reference(reference_id, hospital_id=hospital_id)
        target = enum_value(target)
        if target not in _REFERENCE_TRANSITIONS[current.status]:
            raise ValueError("INVALID_REFERENCE_LIFECYCLE")
        timestamp = _now_text(now)
        if target == ReferenceStatus.DELETED.value:
            query = (
                "UPDATE biometric_references SET status = ?, encrypted_template = NULL, "
                "crypto_nonce = NULL, key_version = NULL, updated_at = ? WHERE reference_id = ?"
            )
            params = (target, timestamp, current.reference_id)
        else:
            query = "UPDATE biometric_references SET status = ?, updated_at = ? WHERE reference_id = ?"
            params = (target, timestamp, current.reference_id)
        with self._conn:
            self._conn.execute(query, params)
        return self.get_reference(current.reference_id, hospital_id=current.hospital_id)

    def suspend_reference(self, reference_id: str, *, hospital_id: str | None = None, now: str | datetime | None = None) -> BiometricReference:
        return self._transition_reference(reference_id, ReferenceStatus.SUSPENDED, hospital_id=hospital_id, now=now)

    def reactivate_reference(self, reference_id: str, *, hospital_id: str | None = None, now: str | datetime | None = None) -> BiometricReference:
        return self._transition_reference(reference_id, ReferenceStatus.ACTIVE, hospital_id=hospital_id, now=now)

    def revoke_reference(self, reference_id: str, *, hospital_id: str | None = None, now: str | datetime | None = None) -> BiometricReference:
        return self._transition_reference(reference_id, ReferenceStatus.REVOKED, hospital_id=hospital_id, now=now)

    def delete_reference(self, reference_id: str, *, hospital_id: str | None = None, now: str | datetime | None = None) -> BiometricReference:
        return self._transition_reference(reference_id, ReferenceStatus.DELETED, hospital_id=hospital_id, now=now)

    def create_medical_summary(
        self,
        *,
        patient_id: str,
        hospital_id: str,
        emergency_notes: str,
        allergies: str = "Aucune donnée déclarée",
        medications: str = "Aucun traitement déclaré",
        conditions: str = "Aucun antécédent déclaré",
        summary_id: str | None = None,
        now: str | datetime | None = None,
    ) -> MedicalSummary:
        patient_id = _id(patient_id, "patient_id")
        hospital_id = _id(hospital_id, "hospital_id")
        patient = self.get_patient(patient_id, hospital_id=hospital_id)
        if patient.status == PatientStatus.DELETED.value:
            raise ValueError("PATIENT_DELETED")
        summary_id = _id(summary_id or _new_id("SUM"), "summary_id")
        emergency_notes = _text(emergency_notes, "emergency_notes")
        allergies = _text(allergies, "allergies")
        medications = _text(medications, "medications")
        conditions = _text(conditions, "conditions")
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO medical_summaries(summary_id, patient_id, hospital_id, emergency_notes, allergies, medications, conditions, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (summary_id, patient_id, hospital_id, emergency_notes, allergies, medications, conditions, timestamp, timestamp),
                )
        except sqlite3.IntegrityError:
            raise ValueError("DUPLICATE_MEDICAL_SUMMARY") from None
        return self.get_medical_summary(patient_id=patient_id, hospital_id=hospital_id)

    def get_medical_summary(self, *, patient_id: str, hospital_id: str) -> MedicalSummary:
        patient_id = _id(patient_id, "patient_id")
        hospital_id = _id(hospital_id, "hospital_id")
        row = self._conn.execute(
            "SELECT * FROM medical_summaries WHERE patient_id = ? AND hospital_id = ?",
            (patient_id, hospital_id),
        ).fetchone()
        if row is None:
            raise LookupError("MEDICAL_SUMMARY_NOT_FOUND")
        return MedicalSummary.from_row(row)

    def get_authorized_summary(
        self,
        *,
        case_id: str,
        candidate_id: str,
        grant_id: str,
        doctor_id: str,
        hospital_id: str,
        now: float | None = None,
    ) -> MedicalSummary:
        case_id = _id(case_id, "case_id")
        candidate_id = _id(candidate_id, "candidate_id")
        grant_id = _id(grant_id, "grant_id")
        doctor_id = _id(doctor_id, "doctor_id")
        hospital_id = _id(hospital_id, "hospital_id")
        now = time.time() if now is None else now
        row = self._conn.execute(
            "SELECT ms.* FROM medical_summaries ms "
            "JOIN summary_access_grants sag ON sag.candidate_id = ms.patient_id AND sag.case_id = ? "
            "JOIN emergency_cases ec ON ec.case_id = sag.case_id AND ec.hospital_id = ms.hospital_id "
            "WHERE sag.grant_id = ? AND sag.doctor_id = ? AND sag.expires_at > ? "
            "AND sag.candidate_id = ? AND ec.hospital_id = ? AND ms.hospital_id = ?",
            (case_id, grant_id, doctor_id, now, candidate_id, hospital_id, hospital_id),
        ).fetchone()
        if row is None:
            raise PermissionError("SUMMARY_ACCESS_DENIED")
        return MedicalSummary.from_row(row)

    def bind_summary_access(
        self,
        *,
        grant_id: str,
        result_id: str,
        hospital_id: str,
        now: str | datetime | None = None,
    ) -> SummaryAccessBinding:
        """Associe durablement un grant E2 à un résultat candidat E4."""
        grant_id = _id(grant_id, "grant_id")
        result_id = _id(result_id, "result_id")
        hospital_id = _id(hospital_id, "hospital_id")
        result = self.get_search_result(result_id, hospital_id=hospital_id)
        if result.decision != SearchDecision.CANDIDATE.value or result.candidate_id is None:
            raise ValueError("SUMMARY_RESULT_NOT_ELIGIBLE")
        case = self.get_case(result.case_id, hospital_id=hospital_id)
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO summary_access_bindings"
                    "(grant_id, result_id, case_id, candidate_id, hospital_id, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (grant_id, result_id, case.case_id, result.candidate_id, hospital_id, timestamp),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("SUMMARY_BINDING_STORAGE_CONSTRAINT") from exc
        return self.get_summary_access_binding(grant_id, hospital_id=hospital_id)

    def get_summary_access_binding(
        self, grant_id: str, *, hospital_id: str | None = None,
    ) -> SummaryAccessBinding:
        grant_id = _id(grant_id, "grant_id")
        query = "SELECT * FROM summary_access_bindings WHERE grant_id = ?"
        params: list[Any] = [grant_id]
        if hospital_id is not None:
            query += " AND hospital_id = ?"
            params.append(_id(hospital_id, "hospital_id"))
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("SUMMARY_BINDING_NOT_FOUND")
        return SummaryAccessBinding.from_row(row)

    def record_search_result(
        self,
        *,
        case_id: str,
        authorization_id: str,
        gallery_id: str,
        decision: str | SearchDecision,
        mode: str,
        candidate_id: str | None = None,
        reason_code: str | None = None,
        identity_status: str = "unconfirmed",
        score: float | None = None,
        face_score: float | None = None,
        fingerprint_score: float | None = None,
        fusion_score: float | None = None,
        score_type: str | None = None,
        result_id: str | None = None,
        now: str | datetime | None = None,
    ) -> SearchResult:
        case_id = _id(case_id, "case_id")
        authorization_id = _id(authorization_id, "authorization_id")
        gallery_id = _id(gallery_id, "gallery_id")
        decision = enum_value(decision)
        if decision not in {item.value for item in SearchDecision}:
            raise ValueError("INVALID_SEARCH_DECISION")
        if mode not in {"none", "face_only", "fingerprint_only", "multimodal"}:
            raise ValueError("INVALID_SEARCH_MODE")
        if identity_status != "unconfirmed":
            raise ValueError("INVALID_IDENTITY_STATUS")
        candidate_id = _id(candidate_id, "candidate_id") if candidate_id is not None else None
        reason_code = _optional_text(reason_code, "reason_code")
        score_type = _optional_text(score_type, "score_type")
        if decision == SearchDecision.CANDIDATE.value:
            if candidate_id is None or _finite(score, "score") is None:
                raise ValueError("CANDIDATE_RESULT_INCOMPLETE")
            if reason_code is not None:
                raise ValueError("CANDIDATE_RESULT_HAS_REASON")
        else:
            if candidate_id is not None or reason_code is None:
                raise ValueError("INCONCLUSIVE_RESULT_INCOMPLETE")
        score = _finite(score, "score")
        face_score = _finite(face_score, "face_score")
        fingerprint_score = _finite(fingerprint_score, "fingerprint_score")
        fusion_score = _finite(fusion_score, "fusion_score")
        case = self.get_case(case_id)
        if case.status != CaseStatus.OPEN.value:
            raise ValueError("CASE_NOT_OPEN")
        self.get_gallery(gallery_id, hospital_id=case.hospital_id)
        if case.gallery_id is not None and case.gallery_id != gallery_id:
            raise ValueError("CASE_GALLERY_MISMATCH")
        authorization = self._conn.execute(
            "SELECT case_id FROM search_authorizations WHERE authorization_id = ?",
            (authorization_id,),
        ).fetchone()
        if authorization is None or authorization["case_id"] != case_id:
            raise ValueError("AUTHORIZATION_CASE_MISMATCH")
        if candidate_id is not None:
            candidate = self.get_patient(candidate_id, hospital_id=case.hospital_id)
            if candidate.status == PatientStatus.DELETED.value:
                raise ValueError("CANDIDATE_DELETED")
        result_id = _id(result_id or _new_id("RES"), "result_id")
        timestamp = _now_text(now)
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO search_results(result_id, case_id, authorization_id, gallery_id, candidate_id, decision, mode, reason_code, identity_status, score, face_score, fingerprint_score, fusion_score, score_type, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (result_id, case_id, authorization_id, gallery_id, candidate_id, decision, mode, reason_code, identity_status, score, face_score, fingerprint_score, fusion_score, score_type, timestamp),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("SEARCH_RESULT_STORAGE_CONSTRAINT") from exc
        return self.get_search_result(result_id, hospital_id=case.hospital_id)

    def get_search_result(self, result_id: str, *, hospital_id: str | None = None) -> SearchResult:
        result_id = _id(result_id, "result_id")
        query = (
            "SELECT sr.* FROM search_results sr JOIN emergency_cases ec ON ec.case_id = sr.case_id "
            "WHERE sr.result_id = ?"
        )
        params: list[Any] = [result_id]
        if hospital_id is not None:
            query += " AND ec.hospital_id = ?"
            params.append(_id(hospital_id, "hospital_id"))
        row = self._conn.execute(query, params).fetchone()
        if row is None:
            raise LookupError("SEARCH_RESULT_NOT_FOUND")
        return SearchResult.from_row(row)

    def medical_review_results(
        self, *, case_id: str, hospital_id: str, doctor_id: str,
    ) -> list[dict]:
        """Projection minimale des recherches autorisées par ce médecin."""
        rows = self._conn.execute(
            "SELECT r.result_id, r.decision, r.candidate_id, r.identity_status, "
            "r.score_type, r.score, r.mode, r.reason_code, r.created_at "
            "FROM search_results r JOIN emergency_cases c USING (case_id) "
            "JOIN search_authorizations a ON a.authorization_id = r.authorization_id "
            "AND a.case_id = r.case_id "
            "WHERE c.case_id = ? AND c.hospital_id = ? AND a.doctor_id = ? "
            "AND c.status = 'open' ORDER BY r.created_at DESC, r.rowid DESC",
            (case_id, hospital_id, doctor_id),
        )
        return [dict(row) for row in rows]

    def list_search_results(self, *, case_id: str, hospital_id: str) -> list[SearchResult]:
        case = self.get_case(case_id, hospital_id=hospital_id)
        rows = self._conn.execute(
            "SELECT sr.* FROM search_results sr WHERE sr.case_id = ? ORDER BY sr.created_at, sr.result_id",
            (case.case_id,),
        ).fetchall()
        return [SearchResult.from_row(row) for row in rows]


Repository = StorageRepository
