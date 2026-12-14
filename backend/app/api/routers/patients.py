"""Création, lecture pseudonymisée et enrôlement des patients."""
from typing import Annotated

from fastapi import APIRouter, File, Form, Request, UploadFile

from backend.app.api.dependencies import get_context, read_upload
from backend.app.api.schemas import (
    EnrollmentResponseModel,
    PatientCreate,
    PatientResponse,
)
from backend.app.security.deps import SecurityDeps
from backend.app.security.errors import ServiceUnavailableError
from backend.app.security.rbac import Permission

FACE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
FINGER_TYPES = frozenset({"image/tiff", "image/png", "image/jpeg"})


def build_router() -> APIRouter:
    router = APIRouter(tags=["patients"])

    @router.post("/patients", response_model=PatientResponse, summary="Créer un patient fictif")
    def create_patient(body: PatientCreate, request: Request) -> PatientResponse:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.ENROLL)(request)
        hospital_id = body.hospital_id or actor.hospital_id
        if hospital_id != actor.hospital_id:
            # Le service d'enrôlement impose le même périmètre ; cette garde
            # rend le refus explicite avant toute écriture.
            from backend.app.security.errors import AuthorizationError
            raise AuthorizationError("Périmètre hospitalier non autorisé")
        context.repository.ensure_hospital(hospital_id)
        patient = context.repository.create_patient(body.patient_id, hospital_id)
        return PatientResponse(**patient.__dict__)

    @router.get("/patients/{patient_id}", response_model=PatientResponse, summary="Lire les métadonnées patient")
    def get_patient(patient_id: str, request: Request) -> PatientResponse:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.ENROLL)(request)
        patient = context.repository.get_patient(patient_id, hospital_id=actor.hospital_id)
        return PatientResponse(**patient.__dict__)

    @router.post(
        "/patients/{patient_id}/enroll",
        response_model=EnrollmentResponseModel,
        summary="Enrôler une ou deux modalités biométriques",
    )
    async def enroll(
        patient_id: str,
        request: Request,
        gallery_id: Annotated[str, Form(min_length=1, max_length=128)],
        face: Annotated[UploadFile | None, File(description="Image faciale")] = None,
        fingerprint: Annotated[UploadFile | None, File(description="Image empreinte")] = None,
        replace_existing: Annotated[bool, Form()] = False,
    ) -> EnrollmentResponseModel:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_permission(Permission.ENROLL)(request)
        face_bytes, face_mime = await read_upload(face, allowed_types=FACE_TYPES)
        fp_bytes, fp_mime = await read_upload(fingerprint, allowed_types=FINGER_TYPES)
        if fp_bytes is not None and not context.enrollment.fingerprint_jar_file:
            raise ServiceUnavailableError("Enrôlement par empreinte non configuré")
        result = context.enrollment.enroll(
            actor,
            patient_id=patient_id,
            hospital_id=actor.hospital_id,
            gallery_id=gallery_id,
            face_image=face_bytes,
            face_mime_type=face_mime,
            fingerprint_image=fp_bytes,
            fingerprint_mime_type=fp_mime or "image/tiff",
            replace_existing=replace_existing,
        )
        return EnrollmentResponseModel(**result.to_dict())

    return router
