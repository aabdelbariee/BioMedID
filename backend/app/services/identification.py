"""Orchestration d'une identification 1:N après autorisation E2."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from backend.app.fusion.api_response import build_api_response
from backend.app.fusion.calibration import CalibrationProfile
from backend.app.fusion.contracts import ModalityScores
from backend.app.fusion.service import ValidatedDecisionSettings, run_biometric_service
from backend.app.security.access import SecurityServices, run_authorized_search
from backend.app.security.audit import AuditAction
from backend.app.security.errors import InputValidationError
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.services._common import error_code, require_actor
from backend.app.storage.repositories import StorageRepository


class IdentificationService:
    """Relie E2, le stockage chiffré et les moteurs E1/E3.

    Le callback moteur est appelé uniquement par ``run_authorized_search`` :
    aucune extraction, comparaison ou décryption n'a lieu avant la
    consommation atomique de l'autorisation et du nonce.
    """

    def __init__(
        self,
        repository: StorageRepository,
        security: SecurityServices,
        *,
        face_engine: Any | None = None,
        face_extractor: Callable[[bytes, str], Any] | None = None,
        face_searcher: Callable[[bytes, list[dict[str, Any]]], Any] | None = None,
        fingerprint_extractor: Callable[..., bytes] | None = None,
        fingerprint_matcher: Callable[..., Any] | None = None,
        fingerprint_jar_file: str | None = None,
        java_executable: str = "java",
        timeout_seconds: int = 60,
    ):
        self.repository = repository
        self.security = security
        self.face_engine = face_engine
        self.face_extractor = face_extractor
        self.face_searcher = face_searcher
        self.fingerprint_extractor = fingerprint_extractor
        self.fingerprint_matcher = fingerprint_matcher
        self.fingerprint_jar_file = fingerprint_jar_file
        self.java_executable = java_executable
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _partition_references(
        references: list[dict[str, Any]], *, gallery_id: str, hospital_id: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        from backend.app.biometrics.face import ENGINE_NAME as FACE_NAME
        from backend.app.biometrics.face import ENGINE_VERSION as FACE_VERSION
        from backend.app.biometrics.face import TEMPLATE_FORMAT as FACE_FORMAT
        from backend.app.biometrics.fingerprint import ENGINE_NAME as FP_NAME
        from backend.app.biometrics.fingerprint import ENGINE_VERSION as FP_VERSION
        from backend.app.biometrics.fingerprint import TEMPLATE_FORMAT as FP_FORMAT

        face: list[dict[str, Any]] = []
        fingerprint: list[dict[str, Any]] = []
        for reference in references:
            if reference.get("status") != "active":
                continue
            if reference.get("gallery_id") != gallery_id or reference.get("hospital_id") != hospital_id:
                raise ValueError("REFERENCE_SCOPE_MISMATCH")
            modality = reference.get("modality")
            if modality == "face":
                if (
                    reference.get("engine_name") != FACE_NAME
                    or reference.get("template_format") != FACE_FORMAT
                    or reference.get("engine_version") != FACE_VERSION
                ):
                    raise ValueError("FACE_TEMPLATE_VERSION_MISMATCH")
                face.append(reference)
            elif modality == "fingerprint":
                if (
                    reference.get("engine_name") != FP_NAME
                    or reference.get("engine_version") != FP_VERSION
                    or reference.get("template_format") != FP_FORMAT
                ):
                    raise ValueError("FINGERPRINT_TEMPLATE_VERSION_MISMATCH")
                fingerprint.append(reference)
            else:
                raise ValueError("INVALID_REFERENCE_MODALITY")
        return face, fingerprint

    def _face_template(self, image_bytes: bytes, mime_type: str) -> bytes:
        if self.face_extractor is not None:
            result = self.face_extractor(image_bytes, mime_type)
        else:
            engine = self.face_engine
            if engine is None:
                from backend.app.biometrics.face import FaceEngine

                engine = FaceEngine()
                self.face_engine = engine
            result = engine.extract_template(image_bytes, mime_type)
        template = result.get("template_bytes") if isinstance(result, dict) else getattr(result, "template_bytes", None)
        if not isinstance(template, (bytes, bytearray)) or not template:
            raise InputValidationError("Gabarit facial invalide")
        return bytes(template)

    def _fingerprint_template(self, image_bytes: bytes, mime_type: str) -> bytes:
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
                template = extractor(
                    image_bytes,
                    self.fingerprint_jar_file,
                    mime_type=mime_type,
                    java_executable=self.java_executable,
                    timeout_seconds=self.timeout_seconds,
                )
            except TypeError as first_error:
                try:
                    template = extractor(image_bytes, self.fingerprint_jar_file)
                except TypeError:
                    raise first_error
        else:
            template = extractor(
                image_bytes,
                self.fingerprint_jar_file,
                mime_type=mime_type,
                java_executable=self.java_executable,
                timeout_seconds=self.timeout_seconds,
            )
        if not isinstance(template, (bytes, bytearray)) or not template:
            raise InputValidationError("Gabarit d'empreinte invalide")
        return bytes(template)

    @staticmethod
    def _empty_fingerprint_batch(case_id: str, gallery_id: str) -> ModalityScores:
        from backend.app.biometrics.fingerprint import (
            ENGINE_NAME,
            ENGINE_VERSION,
            SCORE_TYPE,
        )

        return ModalityScores(
            case_id=case_id,
            gallery_id=gallery_id,
            modality="fingerprint",
            engine_name=ENGINE_NAME,
            engine_version=ENGINE_VERSION,
            score_type=SCORE_TYPE,
            higher_is_better=True,
            scores={},
        )

    def _run_engines(
        self,
        *,
        active_references: list[dict[str, Any]],
        case_id: str,
        gallery_id: str,
        hospital_id: str,
        authorization_id: str,
        face_image: bytes | None,
        face_mime_type: str | None,
        fingerprint_image: bytes | None,
        fingerprint_mime_type: str,
        face_profile: CalibrationProfile | None,
        fingerprint_profile: CalibrationProfile | None,
        validated_settings: ValidatedDecisionSettings | None,
        allow_experimental_parameters: bool,
    ) -> dict[str, Any]:
        face_refs, fingerprint_refs = self._partition_references(
            active_references,
            gallery_id=gallery_id,
            hospital_id=hospital_id,
        )
        face_batch = None
        fingerprint_batch = None
        if face_image is not None:
            if not face_mime_type:
                raise InputValidationError("Type MIME facial requis")
            face_template = self._face_template(face_image, face_mime_type)
            from backend.app.biometrics.face_adapter import build_face_scores_contract

            searcher = self.face_searcher
            if searcher is None:
                from backend.app.biometrics.face import search_gallery

                searcher = search_gallery
            face_batch = build_face_scores_contract(
                case_id,
                gallery_id,
                searcher(face_template, face_refs),
            )
        if fingerprint_image is not None:
            fingerprint_template = self._fingerprint_template(fingerprint_image, fingerprint_mime_type)
            if fingerprint_refs:
                matcher = self.fingerprint_matcher
                if matcher is None:
                    from backend.app.biometrics.fingerprint import (
                        match_fingerprint_templates,
                    )

                    matcher = match_fingerprint_templates
                try:
                    ranking = matcher(
                        fingerprint_template,
                        fingerprint_refs,
                        self.fingerprint_jar_file,
                        java_executable=self.java_executable,
                        timeout_seconds=self.timeout_seconds,
                    )
                except TypeError as first_error:
                    try:
                        ranking = matcher(fingerprint_template, fingerprint_refs, self.fingerprint_jar_file)
                    except TypeError:
                        raise first_error
                from backend.app.biometrics.fingerprint_adapter import (
                    build_fingerprint_scores_contract,
                )

                fingerprint_batch = (
                    build_fingerprint_scores_contract(case_id, gallery_id, ranking)
                    if ranking
                    else self._empty_fingerprint_batch(case_id, gallery_id)
                )

        result = run_biometric_service(
            case_id=case_id,
            gallery_id=gallery_id,
            face_batch=face_batch,
            fingerprint_batch=fingerprint_batch,
            face_profile=face_profile,
            fingerprint_profile=fingerprint_profile,
            validated_settings=validated_settings,
            allow_experimental_parameters=allow_experimental_parameters,
        )
        return build_api_response(result, authorization_id=authorization_id)

    @staticmethod
    def _normalize_mode(result: Mapping[str, Any]) -> str:
        mode = result.get("internal_mode") or result.get("mode")
        if mode == "degraded":
            modalities = result.get("used_modalities") or []
            if modalities == ["face"]:
                return "face_only"
            if modalities == ["fingerprint"]:
                return "fingerprint_only"
            return "none"
        if mode in {"face_only", "fingerprint_only", "multimodal", "none"}:
            return mode
        raise ValueError("INVALID_ENGINE_MODE")

    def _persist_result(
        self,
        result: Mapping[str, Any],
        *,
        case_id: str,
        authorization_id: str,
        gallery_id: str,
        active_references: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if result.get("identity_status") != "unconfirmed":
            raise ValueError("IDENTITY_STATUS_MUST_REMAIN_UNCONFIRMED")
        candidate_id = result.get("candidate_id")
        active_ids = {item.get("patient_id") for item in active_references}
        if candidate_id is not None and candidate_id not in active_ids:
            raise ValueError("CANDIDATE_OUTSIDE_ACTIVE_GALLERY")
        internal_mode = self._normalize_mode(result)
        modality_sets = {
            "face_only": {"face"},
            "fingerprint_only": {"fingerprint"},
            "multimodal": {"face", "fingerprint"},
            "none": set(),
        }
        if internal_mode == "multimodal":
            face_ids = {item.get("patient_id") for item in active_references if item.get("modality") == "face"}
            fingerprint_ids = {
                item.get("patient_id") for item in active_references if item.get("modality") == "fingerprint"
            }
            allowed_ids = face_ids & fingerprint_ids
        else:
            allowed_ids = {
                item.get("patient_id")
                for item in active_references
                if item.get("modality") in modality_sets[internal_mode]
            }
        if candidate_id is not None and candidate_id not in allowed_ids:
            raise ValueError("CANDIDATE_OUTSIDE_ACTIVE_MODALITIES")
        stored = self.repository.record_search_result(
            case_id=case_id,
            authorization_id=authorization_id,
            gallery_id=gallery_id,
            decision=result.get("decision"),
            mode=internal_mode,
            candidate_id=candidate_id,
            reason_code=result.get("reason_code"),
            identity_status="unconfirmed",
            score=result.get("score"),
            face_score=result.get("face_score"),
            fingerprint_score=result.get("fingerprint_score"),
            fusion_score=result.get("fusion_score"),
            score_type=result.get("score_type"),
        )
        public_fields = (
            "schema_version", "case_id", "authorization_id", "gallery_id", "mode",
            "internal_mode", "used_modalities", "decision", "candidate_id",
            "identity_status", "score", "face_score", "fingerprint_score",
            "fusion_score", "score_type", "reason_code",
        )
        response = {field: result.get(field) for field in public_fields if field in result}
        response["result_id"] = stored.result_id
        return response

    def search(
        self,
        actor: Actor,
        *,
        case_id: str,
        gallery_id: str,
        authorization_id: str,
        nonce: str,
        timestamp: float | str,
        face_image: bytes | None = None,
        face_mime_type: str | None = None,
        fingerprint_image: bytes | None = None,
        fingerprint_mime_type: str = "image/tiff",
        face_profile: CalibrationProfile | None = None,
        fingerprint_profile: CalibrationProfile | None = None,
        validated_settings: ValidatedDecisionSettings | None = None,
        allow_experimental_parameters: bool = False,
        engine_runner: Callable[..., Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Exécute une recherche autorisée et persiste son résultat serveur."""
        require_actor(actor, self.security, Permission.SEARCH_1N, hospital_id=actor.hospital_id)
        if face_image is None and fingerprint_image is None and engine_runner is None:
            raise InputValidationError("Au moins une modalité est requise")
        case = self.repository.get_case(case_id, hospital_id=actor.hospital_id)
        if case.status != "open":
            raise ValueError("CASE_NOT_OPEN")
        gallery = self.repository.get_gallery(gallery_id, hospital_id=actor.hospital_id)
        if case.gallery_id is not None and case.gallery_id != gallery_id:
            raise ValueError("CASE_GALLERY_MISMATCH")
        if gallery.status != "active":
            raise ValueError("GALLERY_NOT_ACTIVE")
        encrypted_records = self.repository.get_eligible_references(
            hospital_id=actor.hospital_id,
            gallery_id=gallery_id,
            modality="face",
        )
        encrypted_records += self.repository.get_eligible_references(
            hospital_id=actor.hospital_id,
            gallery_id=gallery_id,
            modality="fingerprint",
        )

        def runner(**kwargs: Any) -> dict[str, Any]:
            if engine_runner is not None:
                raw = engine_runner(**kwargs)
            else:
                raw = self._run_engines(
                    active_references=kwargs["active_references"],
                    case_id=case_id,
                    gallery_id=gallery_id,
                    hospital_id=actor.hospital_id,
                    authorization_id=authorization_id,
                    face_image=face_image,
                    face_mime_type=face_mime_type,
                    fingerprint_image=fingerprint_image,
                    fingerprint_mime_type=fingerprint_mime_type,
                    face_profile=face_profile,
                    fingerprint_profile=fingerprint_profile,
                    validated_settings=validated_settings,
                    allow_experimental_parameters=allow_experimental_parameters,
                )
            if not isinstance(raw, Mapping):
                raise TypeError("INVALID_ENGINE_RESPONSE")
            return self._persist_result(
                raw,
                case_id=case_id,
                authorization_id=authorization_id,
                gallery_id=gallery_id,
                active_references=kwargs["active_references"],
            )

        try:
            return run_authorized_search(
                self.security,
                agent=actor,
                case_id=case_id,
                gallery_id=gallery_id,
                authorization_id=authorization_id,
                nonce=nonce,
                timestamp=float(timestamp),
                encrypted_records=encrypted_records,
                engine_runner=runner,
            )
        except Exception as exc:
            self.security.audit.record(
                AuditAction.ERROR,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                case_id=case_id,
                authorization_id=authorization_id,
            )
            raise

    identify = search
