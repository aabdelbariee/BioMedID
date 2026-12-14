"""Primitives partagées par les services métier E4."""
from __future__ import annotations

from typing import Any

from backend.app.security.access import SecurityServices
from backend.app.security.errors import (
    AuthenticationError,
    AuthorizationError,
    MfaRequiredError,
)
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission, require_permission


def require_actor(
    actor: Actor,
    security: SecurityServices,
    permission: Permission,
    *,
    hospital_id: str | None = None,
) -> None:
    """Vérifie l'acteur déjà authentifié avant toute opération métier."""
    if not isinstance(actor, Actor):
        raise AuthenticationError("Acteur authentifié requis")
    if not actor.mfa_satisfied:
        raise MfaRequiredError("Second facteur requis")
    require_permission(actor.role, permission)
    if hospital_id is not None and actor.hospital_id != hospital_id:
        security.audit.record(
            "access_denied",
            actor=actor.staff_id,
            role=actor.role,
            outcome="denied",
            reason_code="HOSPITAL_SCOPE_MISMATCH",
        )
        raise AuthorizationError("Périmètre hospitalier non autorisé")


def error_code(error: BaseException) -> str:
    """Retourne seulement un code stable et non sensible pour l'audit."""
    code = getattr(error, "code", None)
    if isinstance(code, str) and code and len(code) <= 80:
        return code
    return type(error).__name__.upper()


def safe_metadata(reference: Any) -> dict[str, Any]:
    """Projection publique d'une référence sans ciphertext ni gabarit."""
    return {
        "reference_id": reference.reference_id,
        "patient_id": reference.patient_id,
        "gallery_id": reference.gallery_id,
        "hospital_id": reference.hospital_id,
        "modality": reference.modality,
        "template_format": reference.template_format,
        "engine_name": reference.engine_name,
        "engine_version": reference.engine_version,
        "status": reference.status,
        "created_at": reference.created_at,
        "updated_at": reference.updated_at,
    }
