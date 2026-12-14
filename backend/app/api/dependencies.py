"""Contexte applicatif et contrôles d'upload de l'API."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Request, UploadFile

from backend.app.security.access import SecurityServices
from backend.app.security.errors import InputValidationError
from backend.app.services.emergencies import EmergencyCaseService
from backend.app.services.enrollment import EnrollmentService
from backend.app.services.identification import IdentificationService
from backend.app.services.medical_summary import MedicalSummaryService
from backend.app.services.reference_management import ReferenceManagementService
from backend.app.storage.repositories import StorageRepository


@dataclass
class AppContext:
    settings: Any
    conn: Any
    security: SecurityServices
    repository: StorageRepository
    enrollment: EnrollmentService
    emergencies: EmergencyCaseService
    identification: IdentificationService
    medical_summary: MedicalSummaryService
    references: ReferenceManagementService


def get_context(request: Request) -> AppContext:
    context = getattr(request.app.state, "context", None)
    if context is None:
        raise RuntimeError("Application context is not initialized")
    return context


async def read_upload(
    upload: UploadFile | None,
    *,
    allowed_types: frozenset[str],
    max_bytes: int = 10 * 1024 * 1024,
) -> tuple[bytes | None, str | None]:
    """Lit un upload en mémoire avec une limite stricte et un MIME explicite."""
    if upload is None:
        return None, None
    mime = (upload.content_type or "").lower().strip()
    if mime not in allowed_types:
        raise InputValidationError("Type MIME biométrique non autorisé")
    data = await upload.read(max_bytes + 1)
    if not data:
        raise InputValidationError("Fichier biométrique vide")
    if len(data) > max_bytes:
        raise InputValidationError("Fichier biométrique trop volumineux")
    return data, mime
