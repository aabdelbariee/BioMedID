"""Cas d'urgence, recherche biométrique autorisée et résumé médical."""
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Request, UploadFile

from backend.app.api.dependencies import get_context, read_upload
from backend.app.api.schemas import (
    CaseCreate,
    CaseResponse,
    CaseWithAuthorization,
    MedicalReview,
    SummaryAccessApiRequest,
)
from backend.app.fusion.calibration import CalibrationProfile
from backend.app.fusion.service import ValidatedDecisionSettings
from backend.app.security.deps import SecurityDeps
from backend.app.security.errors import ServiceUnavailableError
from backend.app.security.rbac import Permission

FACE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
FINGER_TYPES = frozenset({"image/tiff", "image/png", "image/jpeg"})


def build_router(
    *,
    fingerprint_profile: CalibrationProfile | None = None,
    face_profile: CalibrationProfile | None = None,
    validated_settings: ValidatedDecisionSettings | None = None,
) -> APIRouter:
    router = APIRouter(tags=["urgences"])

    @router.post("/emergencies", response_model=CaseResponse, summary="Créer un cas d'urgence")
    def create_case(body: CaseCreate, request: Request) -> CaseResponse:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.SEARCH_1N)(request)
        context.repository.ensure_hospital(actor.hospital_id)
        result = context.emergencies.create(
            actor, gallery_id=body.gallery_id, case_id=body.case_id,
            temporary_identity=body.temporary_identity,
        )
        return CaseResponse(**result)

    @router.post("/emergencies/search", summary="Rechercher dans une galerie autorisée")
    async def search(
        request: Request,
        case_id: Annotated[str, Form(min_length=1, max_length=128)],
        gallery_id: Annotated[str, Form(min_length=1, max_length=128)],
        authorization_id: Annotated[str, Form(min_length=1, max_length=128)],
        face: Annotated[UploadFile | None, File()] = None,
        fingerprint: Annotated[UploadFile | None, File()] = None,
    ) -> dict:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.SEARCH_1N)(request)
        face_bytes, face_mime = await read_upload(face, allowed_types=FACE_TYPES)
        fp_bytes, fp_mime = await read_upload(fingerprint, allowed_types=FINGER_TYPES)
        nonce = request.headers.get("X-Request-Id", "")
        timestamp_raw = request.headers.get("X-Timestamp")
        if not nonce or timestamp_raw is None:
            from backend.app.security.errors import InputValidationError
            raise InputValidationError("En-têtes X-Request-Id / X-Timestamp requis")
        try:
            timestamp = float(timestamp_raw)
        except ValueError as exc:
            from backend.app.security.errors import InputValidationError
            raise InputValidationError("Horodatage invalide") from exc
        if fp_bytes is not None and (
            not context.identification.fingerprint_jar_file
            or fingerprint_profile is None or validated_settings is None
            or (face_bytes is not None and face_profile is None)
        ):
            raise ServiceUnavailableError("Recherche par empreinte non configurée")
        return context.identification.search(
            actor,
            case_id=case_id,
            gallery_id=gallery_id,
            authorization_id=authorization_id,
            nonce=nonce,
            timestamp=timestamp,
            face_image=face_bytes,
            face_mime_type=face_mime,
            fingerprint_image=fp_bytes,
            fingerprint_mime_type=fp_mime or "image/tiff",
            fingerprint_profile=fingerprint_profile,
            face_profile=face_profile,
            validated_settings=validated_settings,
        )

    @router.get("/emergencies/{case_id}", summary="Lire un cas d'urgence")
    def get_case(case_id: str, request: Request) -> CaseWithAuthorization:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.SEARCH_1N)(request)
        case = context.emergencies.get(actor, case_id)
        return CaseWithAuthorization(**case, **context.security.authz.case_status(actor, case_id))

    @router.get("/emergencies/{case_id}/review", summary="Consulter ses décisions médicales")
    def review(case_id: str, request: Request) -> MedicalReview:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.AUTHORIZE_SEARCH)(request)
        case = context.repository.get_case(case_id, hospital_id=actor.hospital_id)
        return MedicalReview(
            case_id=case.case_id, gallery_id=case.gallery_id,
            status=case.status, created_at=case.created_at,
            results=context.repository.medical_review_results(
                case_id=case.case_id, hospital_id=actor.hospital_id, doctor_id=actor.staff_id,
            ),
        )

    @router.post("/emergencies/{case_id}/summary-access", summary="Demander l'accès au résumé")
    def request_summary_access(case_id: str, body: SummaryAccessApiRequest, request: Request) -> dict:
        context = get_context(request)
        deps = SecurityDeps(context.security)
        actor = deps.require_permission(Permission.ACCESS_MEDICAL_SUMMARY)(request)
        deps.anti_replay()(request)
        result = context.medical_summary.request_access(actor, result_id=body.result_id, reason=body.reason)
        if result["case_id"] != case_id:
            from backend.app.security.errors import InputValidationError
            raise InputValidationError("Résultat non rattaché au cas demandé")
        return result

    @router.get("/emergencies/{case_id}/summary", summary="Lire le résumé médical autorisé")
    def read_summary(
        case_id: str,
        request: Request,
        result_id: Annotated[str, Query(min_length=1, max_length=128)],
        grant_id: Annotated[str, Query(min_length=1, max_length=128)],
    ) -> dict:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.ACCESS_MEDICAL_SUMMARY)(request)
        result = context.medical_summary.read_summary(actor, result_id=result_id, grant_id=grant_id)
        if result["case_id"] != case_id:
            from backend.app.security.errors import InputValidationError
            raise InputValidationError("Résumé non rattaché au cas demandé")
        return result

    return router
