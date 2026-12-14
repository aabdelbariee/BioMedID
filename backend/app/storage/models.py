"""Modèles immuables de la persistance métier BioMed-ID."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class PatientStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class GalleryStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class HospitalStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class ReferenceStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"
    DELETED = "deleted"


class CaseStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class SearchDecision(str, Enum):
    CANDIDATE = "candidate"
    INCONCLUSIVE = "inconclusive"


def _value(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


@dataclass(frozen=True)
class Hospital:
    hospital_id: str
    display_name: str
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> Hospital:
        return cls(*(row[name] for name in ("hospital_id", "display_name", "status", "created_at", "updated_at")))


@dataclass(frozen=True)
class Patient:
    patient_id: str
    hospital_id: str
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> Patient:
        return cls(*(row[name] for name in ("patient_id", "hospital_id", "status", "created_at", "updated_at")))


@dataclass(frozen=True)
class Gallery:
    gallery_id: str
    hospital_id: str
    display_name: str
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> Gallery:
        return cls(*(row[name] for name in ("gallery_id", "hospital_id", "display_name", "status", "created_at", "updated_at")))


@dataclass(frozen=True)
class BiometricReference:
    reference_id: str
    patient_id: str
    gallery_id: str
    hospital_id: str
    modality: str
    encrypted_template: str | None
    crypto_nonce: str | None
    key_version: str | None
    template_format: str
    engine_name: str
    engine_version: str
    status: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> BiometricReference:
        return cls(
            *(row[name] for name in (
                "reference_id", "patient_id", "gallery_id", "hospital_id", "modality",
                "encrypted_template", "crypto_nonce", "key_version", "template_format",
                "engine_name", "engine_version", "status", "created_at", "updated_at",
            ))
        )

    def as_encrypted_record(self) -> dict[str, Any]:
        """Format attendu à la frontière E2/E3, sans gabarit en clair."""
        return {
            "reference_id": self.reference_id,
            "patient_id": self.patient_id,
            "gallery_id": self.gallery_id,
            "hospital_id": self.hospital_id,
            "modality": self.modality,
            "status": self.status,
            "encrypted_blob": self.encrypted_template,
            "crypto_nonce": self.crypto_nonce,
            "key_version": self.key_version,
            "template_format": self.template_format,
            "engine_name": self.engine_name,
            "engine_version": self.engine_version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class EmergencyCase:
    case_id: str
    hospital_id: str
    gallery_id: str | None
    temporary_identity: str | None
    status: str
    created_at: str
    closed_at: str | None
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> EmergencyCase:
        return cls(*(row[name] for name in (
            "case_id", "hospital_id", "gallery_id", "temporary_identity", "status",
            "created_at", "closed_at", "updated_at",
        )))


@dataclass(frozen=True)
class SearchResult:
    result_id: str
    case_id: str
    authorization_id: str
    gallery_id: str
    candidate_id: str | None
    decision: str
    mode: str
    reason_code: str | None
    identity_status: str
    score: float | None
    face_score: float | None
    fingerprint_score: float | None
    fusion_score: float | None
    score_type: str | None
    created_at: str

    @classmethod
    def from_row(cls, row: Any) -> SearchResult:
        return cls(*(row[name] for name in (
            "result_id", "case_id", "authorization_id", "gallery_id", "candidate_id",
            "decision", "mode", "reason_code", "identity_status", "score", "face_score",
            "fingerprint_score", "fusion_score", "score_type", "created_at",
        )))


@dataclass(frozen=True)
class MedicalSummary:
    summary_id: str
    patient_id: str
    hospital_id: str
    emergency_notes: str
    allergies: str
    medications: str
    conditions: str
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: Any) -> MedicalSummary:
        return cls(*(row[name] for name in (
            "summary_id", "patient_id", "hospital_id", "emergency_notes", "allergies",
            "medications", "conditions", "created_at", "updated_at",
        )))


@dataclass(frozen=True)
class SummaryAccessBinding:
    """Lien serveur entre un grant E2 et un résultat E4 candidat."""

    grant_id: str
    result_id: str
    case_id: str
    candidate_id: str
    hospital_id: str
    created_at: str

    @classmethod
    def from_row(cls, row: Any) -> SummaryAccessBinding:
        return cls(*(row[name] for name in (
            "grant_id", "result_id", "case_id", "candidate_id", "hospital_id", "created_at",
        )))


def enum_value(value: Any) -> Any:
    """Expose une valeur SQL stable pour les enums de domaine."""
    return _value(value)
