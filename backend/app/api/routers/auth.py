"""Routes de session complémentaires aux routes de login E2."""

from fastapi import APIRouter, Request

from backend.app.api.dependencies import get_context
from backend.app.api.schemas import ActorResponse
from backend.app.security.deps import SecurityDeps, _bearer_token


def build_router() -> APIRouter:
    router = APIRouter(tags=["authentification"])

    @router.get("/auth/me", response_model=ActorResponse, summary="Acteur connecté")
    def me(request: Request) -> ActorResponse:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_mfa()(request)
        return ActorResponse(
            staff_id=actor.staff_id,
            role=actor.role.value,
            hospital_id=actor.hospital_id,
            mfa_satisfied=actor.mfa_satisfied,
        )

    @router.post("/auth/logout", summary="Révoquer la session")
    def logout(request: Request) -> dict[str, bool]:
        context = get_context(request)
        # La révocation est idempotente ; l'authentification vérifie aussi le
        # statut courant du compte avant d'accepter un logout.
        SecurityDeps(context.security).require_mfa()(request)
        context.security.auth.revoke(_bearer_token(request))
        return {"logged_out": True}

    return router
