"""Gestion contrôlée du cycle de vie des références biométriques."""
from __future__ import annotations

from typing import Any

from backend.app.security.access import SecurityServices
from backend.app.security.audit import AuditAction
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.services._common import error_code, require_actor, safe_metadata
from backend.app.storage.repositories import StorageRepository


class ReferenceManagementService:
    """Expose les transitions E4 après contrôle MFA/RBAC et de périmètre."""

    def __init__(self, repository: StorageRepository, security: SecurityServices):
        self.repository = repository
        self.security = security

    def _transition(self, actor: Actor, reference_id: str, operation: str) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.MANAGE_REFERENCES)
        action_map = {
            "suspend": (self.repository.suspend_reference, AuditAction.REFERENCE_SUSPENDED),
            "reactivate": (self.repository.reactivate_reference, AuditAction.REFERENCE_REACTIVATED),
            "revoke": (self.repository.revoke_reference, AuditAction.REFERENCE_REVOKED),
            "delete": (self.repository.delete_reference, AuditAction.REFERENCE_DELETED),
        }
        if operation not in action_map:
            raise ValueError("INVALID_REFERENCE_OPERATION")
        method, audit_action = action_map[operation]
        try:
            reference = method(reference_id, hospital_id=actor.hospital_id)
        except Exception as exc:
            self.security.audit.record(
                audit_action,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                object_ref=reference_id,
            )
            raise
        self.security.audit.record(
            audit_action,
            actor=actor.staff_id,
            role=actor.role,
            outcome="success",
            object_ref=reference_id,
        )
        return safe_metadata(reference)

    def suspend(self, actor: Actor, reference_id: str) -> dict[str, Any]:
        return self._transition(actor, reference_id, "suspend")

    def reactivate(self, actor: Actor, reference_id: str) -> dict[str, Any]:
        return self._transition(actor, reference_id, "reactivate")

    def revoke(self, actor: Actor, reference_id: str) -> dict[str, Any]:
        return self._transition(actor, reference_id, "revoke")

    def delete(self, actor: Actor, reference_id: str) -> dict[str, Any]:
        return self._transition(actor, reference_id, "delete")

    def list_for_hospital(
        self,
        actor: Actor,
        *,
        gallery_id: str | None = None,
        patient_id: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        require_actor(actor, self.security, Permission.MANAGE_REFERENCES)
        return [
            safe_metadata(item)
            for item in self.repository.list_references(
                hospital_id=actor.hospital_id,
                gallery_id=gallery_id,
                patient_id=patient_id,
                include_deleted=include_deleted,
            )
        ]
