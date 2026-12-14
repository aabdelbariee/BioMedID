"""Service d'enrôlement biométrique sécurisé et transactionnel."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.app.security.access import SecurityServices
from backend.app.security.audit import AuditAction
from backend.app.security.errors import InputValidationError
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.services._common import error_code, require_actor, safe_metadata
from backend.app.storage.repositories import StorageRepository


@dataclass(frozen=True)
class EnrollmentResponse:
    """Réponse non sensible d'un enrôlement réussi."""

    patient_id: str
    hospital_id: str
    gallery_id: str
    references: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "hospital_id": self.hospital_id,
            "gallery_id": self.gallery_id,
            "references": [dict(item) for item in self.references],
        }


class EnrollmentService:
    """Coordonne validation, extraction, chiffrement et persistance.

    Les extracteurs sont injectables pour les tests et pour le câblage des
    moteurs locaux. Aucun chemin de fichier d'image n'est accepté par cette
    interface : seules les octets de la requête courante entrent en mémoire.
    """

    def __init__(
        self,
        repository: StorageRepository,
        security: SecurityServices,
        *,
        face_engine: Any | None = None,
        face_extractor: Callable[[bytes, str], Any] | None = None,
        fingerprint_extractor: Callable[..., bytes] | None = None,
        fingerprint_jar_file: str | None = None,
        java_executable: str = "java",
        timeout_seconds: int = 60,
    ):
        self.repository = repository
        self.security = security
        self.face_engine = face_engine
        self.face_extractor = face_extractor
        self.fingerprint_extractor = fingerprint_extractor
        self.fingerprint_jar_file = fingerprint_jar_file
        self.java_executable = java_executable
        self.timeout_seconds = timeout_seconds

    def _extract_face(self, image_bytes: bytes, mime_type: str) -> dict[str, Any]:
        extractor = self.face_extractor
        if extractor is not None:
            result = extractor(image_bytes, mime_type)
        else:
            engine = self.face_engine
            if engine is None:
                from backend.app.biometrics.face import FaceEngine

                engine = FaceEngine()
                self.face_engine = engine
            result = engine.extract_template(image_bytes, mime_type)
        return self._template_metadata(result, modality="face")

    def _extract_fingerprint(self, image_bytes: bytes, mime_type: str) -> dict[str, Any]:
        if not self.fingerprint_jar_file:
            raise InputValidationError("Moteur d'empreinte non configuré")
        extractor = self.fingerprint_extractor
        if extractor is None:
            from backend.app.biometrics.fingerprint import (
                extract_fingerprint_template_bytes,
            )

            extractor = extract_fingerprint_template_bytes
        if self.fingerprint_extractor is not None:
            try:
                template_bytes = extractor(
                    image_bytes,
                    self.fingerprint_jar_file,
                    mime_type=mime_type,
                    java_executable=self.java_executable,
                    timeout_seconds=self.timeout_seconds,
                )
            except TypeError as first_error:
                try:
                    template_bytes = extractor(image_bytes, self.fingerprint_jar_file)
                except TypeError:
                    raise first_error
        else:
            template_bytes = extractor(
                image_bytes,
                self.fingerprint_jar_file,
                mime_type=mime_type,
                java_executable=self.java_executable,
                timeout_seconds=self.timeout_seconds,
            )
        from backend.app.biometrics.fingerprint import (
            ENGINE_NAME,
            ENGINE_VERSION,
            TEMPLATE_FORMAT,
        )

        return {
            "template_bytes": template_bytes,
            "template_format": TEMPLATE_FORMAT,
            "engine_name": ENGINE_NAME,
            "engine_version": ENGINE_VERSION,
            "modality": "fingerprint",
        }

    @staticmethod
    def _template_metadata(result: Any, *, modality: str) -> dict[str, Any]:
        if isinstance(result, dict):
            metadata = dict(result)
        else:
            metadata = {
                name: getattr(result, name, None)
                for name in ("template_bytes", "template_format", "engine_name", "engine_version")
            }
        if not isinstance(metadata.get("template_bytes"), (bytes, bytearray)):
            raise InputValidationError(f"Gabarit {modality} invalide")
        for field in ("template_format", "engine_name", "engine_version"):
            if not isinstance(metadata.get(field), str) or not metadata[field].strip():
                raise InputValidationError(f"Métadonnée {modality} invalide")
        metadata["modality"] = modality
        return metadata

    def enroll(
        self,
        actor: Actor,
        *,
        patient_id: str,
        hospital_id: str,
        gallery_id: str,
        face_image: bytes | None = None,
        face_mime_type: str | None = None,
        fingerprint_image: bytes | None = None,
        fingerprint_mime_type: str = "image/tiff",
        replace_existing: bool = False,
    ) -> EnrollmentResponse:
        """Enrôle une ou deux modalités, avec rollback complet en cas d'échec."""
        require_actor(actor, self.security, Permission.ENROLL, hospital_id=hospital_id)
        patient = self.repository.get_patient(patient_id, hospital_id=hospital_id)
        gallery = self.repository.get_gallery(gallery_id, hospital_id=hospital_id)
        if patient.status != "active":
            raise InputValidationError("Patient non actif")
        if gallery.status != "active":
            raise InputValidationError("Galerie non active")
        if face_image is None and fingerprint_image is None:
            raise InputValidationError("Au moins une modalité est requise")
        if face_image is not None and not face_mime_type:
            raise InputValidationError("Type MIME facial requis")

        specs: list[dict[str, Any]] = []
        try:
            # Toutes les extractions ont lieu avant la première écriture.
            if face_image is not None:
                specs.append({
                    "patient_id": patient_id,
                    "gallery_id": gallery_id,
                    **self._extract_face(face_image, face_mime_type or ""),
                })
            if fingerprint_image is not None:
                specs.append({
                    "patient_id": patient_id,
                    "gallery_id": gallery_id,
                    **self._extract_fingerprint(fingerprint_image, fingerprint_mime_type),
                })
            references = self.repository.register_references_transactional(
                specs,
                replace_existing=replace_existing,
                crypto=self.security.crypto,
            )
        except Exception as exc:
            self.security.audit.record(
                AuditAction.ENROLLMENT,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                object_ref=patient_id,
            )
            raise

        metadata = tuple(safe_metadata(reference) for reference in references)
        self.security.audit.record(
            AuditAction.ENROLLMENT,
            actor=actor.staff_id,
            role=actor.role,
            outcome="success",
            reason_code=";".join(sorted(item["modality"] for item in metadata)),
            object_ref=patient_id,
        )
        return EnrollmentResponse(patient_id, hospital_id, gallery_id, metadata)

    enroll_patient = enroll
