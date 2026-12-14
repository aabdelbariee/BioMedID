"""Service de gestion des cas d'urgence simulés."""
from __future__ import annotations

import uuid
from typing import Any

from backend.app.security.access import SecurityServices
from backend.app.security.audit import AuditAction
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.services._common import error_code, require_actor
from backend.app.storage.models import EmergencyCase
from backend.app.storage.repositories import StorageRepository


def _generated_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _case_metadata(case: EmergencyCase) -> dict[str, Any]:
    return {
        "case_id": case.case_id,
        "hospital_id": case.hospital_id,
        "gallery_id": case.gallery_id,
        "temporary_identity": case.temporary_identity,
        "status": case.status,
        "created_at": case.created_at,
        "closed_at": case.closed_at,
        "updated_at": case.updated_at,
    }


class EmergencyCaseService:
    """Crée et clôt les cas sans jamais les rattacher à un patient implicite."""

    def __init__(self, repository: StorageRepository, security: SecurityServices):
        self.repository = repository
        self.security = security

    def create(
        self,
        actor: Actor,
        *,
        gallery_id: str | None = None,
        case_id: str | None = None,
        temporary_identity: str | None = None,
    ) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.SEARCH_1N, hospital_id=actor.hospital_id)
        case_id = case_id or _generated_id("CASE")
        temporary_identity = temporary_identity or _generated_id("TMP")
        try:
            case = self.repository.create_emergency_case(
                case_id,
                actor.hospital_id,
                gallery_id=gallery_id,
                temporary_identity=temporary_identity,
            )
        except Exception as exc:
            self.security.audit.record(
                AuditAction.CASE_CREATED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                case_id=case_id,
            )
            raise
        self.security.audit.record(
            AuditAction.CASE_CREATED,
            actor=actor.staff_id,
            role=actor.role,
            outcome="success",
            case_id=case.case_id,
        )
        return _case_metadata(case)

    def get(self, actor: Actor, case_id: str) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.SEARCH_1N, hospital_id=actor.hospital_id)
        return _case_metadata(self.repository.get_case(case_id, hospital_id=actor.hospital_id))

    def close(self, actor: Actor, case_id: str, *, cancelled: bool = False) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.SEARCH_1N, hospital_id=actor.hospital_id)
        try:
            case = self.repository.close_case(
                case_id,
                hospital_id=actor.hospital_id,
                cancelled=cancelled,
            )
        except Exception as exc:
            self.security.audit.record(
                AuditAction.CASE_CLOSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                case_id=case_id,
            )
            raise
        self.security.audit.record(
            AuditAction.CASE_CLOSED,
            actor=actor.staff_id,
            role=actor.role,
            outcome="success",
            case_id=case.case_id,
        )
        return _case_metadata(case)

    create_case = create
    get_case = get
    close_case = close
