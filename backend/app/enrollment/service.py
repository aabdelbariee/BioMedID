"""Enrôlement et cycle de vie des références (E4 + usecase §4.4, §3.e, §3.f).

Parcours d'enrôlement volontaire (UC-01) :

    consentement explicite → (capture + qualité, faite par les moteurs) →
    projection **BioHash** → chiffrement AES-256-GCM → stockage sous **pseudonyme**.

- **Consentement explicite et révocable** (opt-out) : sans consentement, aucun
  enrôlement ; la révocation du consentement retire le patient du 1:N et
  **supprime le BioHash** (§3.f).
- **Jamais** de gabarit brut ni d'image stockés : la référence est un BioHash
  **chiffré** ; les vecteurs reçus sont projetés puis effacés (hors de portée GC).
- **Séparation des permissions** (§3.e) : l'agent d'enrôlement crée/gère le
  consentement (``ENROLL`` / ``manage_references_enrollment``) ; l'administrateur
  suspend / réactive / révoque les références (``manage_references_admin``).
- **Cycle de vie** (§3.f) : ``active`` → ``suspended`` (réversible, rôle habilité)
  → ``revoked`` (définitif, **BioHash supprimé**).

Ce service reçoit des **vecteurs** biométriques déjà extraits (embedding visage
512-d ou FingerCode 640-d) : l'extraction et le contrôle qualité sont faits par
les moteurs (``biometrics/face.py``, ``biometrics/fingerprint.py``) dans la
couche API, ce qui garde l'enrôlement indépendant de ``torch`` et testable.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.biohash.config import BioHashSettings
from backend.app.biohash.core import BIOHASH_VERSION, template_format
from backend.app.db.models import (
    ACTIVE,
    REVOKED,
    SUSPENDED,
    BiometricReference,
    Consent,
    MedicalSummary,
    Patient,
)
from backend.app.security.audit import AuditAction, AuditLogger
from backend.app.security.crypto import TemplateCrypto
from backend.app.security.errors import (
    InputValidationError,
    LifecycleError,
    NotFoundError,
)
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission, require_permission


@dataclass(frozen=True)
class ConsentInput:
    granted: bool
    notice_version: str
    purpose: str = "emergency_identification"


@dataclass(frozen=True)
class SummaryInput:
    allergies: str = ""
    treatments: str = ""
    vital_alerts: str = ""


@dataclass(frozen=True)
class EnrollmentResult:
    patient_id: str
    modalities: list[str]


class EnrollmentService:
    def __init__(self, session_factory: sessionmaker[Session], biohash: BioHashSettings,
                 crypto: TemplateCrypto, audit: AuditLogger):
        self._sf = session_factory
        self._biohash = biohash
        self._crypto = crypto
        self._audit = audit

    # ------------------------------------------------------------------
    # Enrôlement volontaire (UC-01)
    # ------------------------------------------------------------------
    def enroll_patient(
        self, agent: Actor, *, captures: dict[str, np.ndarray], consent: ConsentInput,
        hospital_id: str | None = None, medical_summary: SummaryInput | None = None,
        now: float | None = None,
    ) -> EnrollmentResult:
        require_permission(agent.role, Permission.ENROLL)
        if not consent.granted:
            raise InputValidationError("Consentement explicite requis pour l'enrôlement")
        if not isinstance(consent.notice_version, str) or not consent.notice_version.strip():
            raise InputValidationError("Version de notice de consentement obligatoire")
        if not captures:
            raise InputValidationError("Au moins une modalité biométrique est requise")
        for modality in captures:
            if modality not in {"face", "fingerprint"}:
                raise InputValidationError(f"Modalité inconnue : {modality}")

        now = time.time() if now is None else now
        hospital_id = hospital_id or agent.hospital_id
        patient_id = "PAT_" + uuid.uuid4().hex[:16]

        with self._sf() as session:
            session.add(Patient(patient_id=patient_id, hospital_id=hospital_id, status=ACTIVE, created_at=now))
            for modality, vector in captures.items():
                projector = self._biohash.projector(modality)
                code = projector.project(np.asarray(vector))  # BioHashError si qualité/dim
                fmt = template_format(modality, self._biohash.n_bits)
                rec = self._crypto.encrypt_template(
                    code, patient_id=patient_id, modality=modality,
                    template_format=fmt, engine_version=BIOHASH_VERSION,
                )
                session.add(BiometricReference(
                    patient_id=patient_id, hospital_id=hospital_id, modality=modality,
                    template_format=fmt, engine_version=BIOHASH_VERSION,
                    encrypted_blob=rec["encrypted_blob"], crypto_nonce=rec["crypto_nonce"],
                    key_version=rec["key_version"], status=ACTIVE, created_at=now,
                ))
                code = b""  # effacement de la référence au BioHash en clair
            session.add(Consent(
                patient_id=patient_id, purpose=consent.purpose,
                notice_version=consent.notice_version, granted=1, consent_at=now,
            ))
            if medical_summary is not None:
                session.add(MedicalSummary(
                    patient_id=patient_id, allergies=medical_summary.allergies,
                    treatments=medical_summary.treatments, vital_alerts=medical_summary.vital_alerts,
                ))
            session.commit()

        self._audit.record(
            AuditAction.ENROLLMENT, actor=agent.staff_id, role=agent.role,
            outcome="success", object_ref=patient_id,
        )
        return EnrollmentResult(patient_id=patient_id, modalities=list(captures))

    # ------------------------------------------------------------------
    # Consentement révocable / opt-out (agent d'enrôlement, pour le patient)
    # ------------------------------------------------------------------
    def revoke_consent(self, actor: Actor, patient_id: str, *, now: float | None = None) -> None:
        """Opt-out : révoque le consentement, retire du 1:N et **supprime le BioHash**."""
        require_permission(actor.role, Permission.ENROLL)
        now = time.time() if now is None else now
        with self._sf() as session:
            patient = session.get(Patient, patient_id)
            if patient is None:
                raise NotFoundError("Patient inexistant")
            for consent in session.scalars(select(Consent).where(Consent.patient_id == patient_id)):
                if consent.revoked_at is None:
                    consent.revoked_at = now
            patient.status = REVOKED
            for ref in session.scalars(select(BiometricReference).where(BiometricReference.patient_id == patient_id)):
                self._delete_biohash(ref)
            session.commit()
        self._audit.record(
            AuditAction.REFERENCE_REVOKED, actor=actor.staff_id, role=actor.role,
            outcome="success", reason_code="CONSENT_REVOKED", object_ref=patient_id,
        )

    # ------------------------------------------------------------------
    # Cycle de vie des références — administrateur (manage_references_admin)
    # ------------------------------------------------------------------
    def _references(self, session: Session, patient_id: str, modality: str | None):
        stmt = select(BiometricReference).where(BiometricReference.patient_id == patient_id)
        if modality is not None:
            stmt = stmt.where(BiometricReference.modality == modality)
        refs = list(session.scalars(stmt))
        if not refs:
            raise NotFoundError("Aucune référence pour ce patient")
        return refs

    @staticmethod
    def _delete_biohash(ref: BiometricReference) -> None:
        ref.status = REVOKED
        ref.encrypted_blob = None  # BioHash supprimé (§3.f)
        ref.crypto_nonce = None
        ref.key_version = None

    def suspend_reference(self, admin: Actor, patient_id: str, *, modality: str | None = None,
                          now: float | None = None) -> None:
        require_permission(admin.role, Permission.MANAGE_REFERENCES_ADMIN)
        with self._sf() as session:
            for ref in self._references(session, patient_id, modality):
                if ref.status == REVOKED:
                    raise LifecycleError("Référence révoquée : non suspendable")
                ref.status = SUSPENDED
            patient = session.get(Patient, patient_id)
            if patient and patient.status == ACTIVE:
                patient.status = SUSPENDED
            session.commit()
        self._audit.record(AuditAction.REFERENCE_SUSPENDED, actor=admin.staff_id, role=admin.role,
                           outcome="success", object_ref=patient_id)

    def reactivate_reference(self, admin: Actor, patient_id: str, *, modality: str | None = None,
                             now: float | None = None) -> None:
        """Réactivation d'une référence **suspendue** uniquement (rôle habilité, §3.f).
        Une référence **révoquée** ne se réactive jamais."""
        require_permission(admin.role, Permission.MANAGE_REFERENCES_ADMIN)
        with self._sf() as session:
            for ref in self._references(session, patient_id, modality):
                if ref.status == REVOKED:
                    raise LifecycleError("Référence révoquée : non réactivable")
                ref.status = ACTIVE
            patient = session.get(Patient, patient_id)
            if patient and patient.status == SUSPENDED:
                patient.status = ACTIVE
            session.commit()
        self._audit.record(AuditAction.REFERENCE_REACTIVATED, actor=admin.staff_id, role=admin.role,
                           outcome="success", object_ref=patient_id)

    def revoke_reference(self, admin: Actor, patient_id: str, *, modality: str | None = None,
                         now: float | None = None) -> None:
        """Révocation définitive : exclut du 1:N et **supprime le BioHash** (§3.f)."""
        require_permission(admin.role, Permission.MANAGE_REFERENCES_ADMIN)
        with self._sf() as session:
            refs = self._references(session, patient_id, modality)
            for ref in refs:
                self._delete_biohash(ref)
            patient = session.get(Patient, patient_id)
            if patient and modality is None:
                patient.status = REVOKED
            session.commit()
        self._audit.record(AuditAction.REFERENCE_REVOKED, actor=admin.staff_id, role=admin.role,
                           outcome="success", object_ref=patient_id)

    # ------------------------------------------------------------------
    # Lecture pour la recherche 1:N (références ACTIVES de l'hôpital)
    # ------------------------------------------------------------------
    def active_references(self, hospital_id: str, modality: str) -> list[dict]:
        """Références **actives** chiffrées de l'hôpital pour une modalité donnée."""
        with self._sf() as session:
            refs = session.scalars(
                select(BiometricReference).where(
                    BiometricReference.hospital_id == hospital_id,
                    BiometricReference.modality == modality,
                    BiometricReference.status == ACTIVE,
                )
            )
            return [
                {
                    "patient_id": r.patient_id, "modality": r.modality, "status": r.status,
                    "encrypted_blob": r.encrypted_blob, "crypto_nonce": r.crypto_nonce,
                    "key_version": r.key_version, "template_format": r.template_format,
                    "engine_version": r.engine_version,
                }
                for r in refs
            ]
