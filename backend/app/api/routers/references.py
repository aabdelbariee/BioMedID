"""Transitions de cycle de vie des références sans exposition de ciphertext."""
from fastapi import APIRouter, Request

from backend.app.api.dependencies import get_context
from backend.app.api.schemas import ReferenceStatusRequest
from backend.app.security.deps import SecurityDeps
from backend.app.security.rbac import Permission


def build_router() -> APIRouter:
    router = APIRouter(tags=["références"])

    @router.patch("/references/{reference_id}/status", summary="Modifier le statut d'une référence")
    def status(reference_id: str, body: ReferenceStatusRequest, request: Request) -> dict:
        context = get_context(request)
        deps = SecurityDeps(context.security)
        actor = deps.require_permission(Permission.MANAGE_REFERENCES)(request)
        deps.anti_replay()(request)
        if body.status == "suspended":
            return context.references.suspend(actor, reference_id)
        if body.status == "active":
            return context.references.reactivate(actor, reference_id)
        if body.status == "revoked":
            return context.references.revoke(actor, reference_id)
        return context.references.delete(actor, reference_id)

    @router.delete("/references/{reference_id}", summary="Supprimer une référence")
    def delete(reference_id: str, request: Request) -> dict:
        context = get_context(request)
        deps = SecurityDeps(context.security)
        actor = deps.require_permission(Permission.MANAGE_REFERENCES)(request)
        deps.anti_replay()(request)
        return context.references.delete(actor, reference_id)

    return router
