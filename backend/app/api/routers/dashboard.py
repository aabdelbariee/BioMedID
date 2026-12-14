"""Vue d’ensemble en lecture seule, distincte pour chaque rôle."""
from typing import Literal

from fastapi import APIRouter, Request, Response

from backend.app.api.dependencies import get_context
from backend.app.api.schemas import DashboardOverview
from backend.app.security.deps import SecurityDeps
from backend.app.services.dashboard import overview


def build_router() -> APIRouter:
    router = APIRouter(tags=["tableau de bord"])

    @router.get("/dashboard/overview", summary="Activité des 7 ou 30 derniers jours UTC")
    def dashboard(
        request: Request, response: Response, days: Literal["7", "30"] = "7",
    ) -> DashboardOverview:
        context = get_context(request)
        actor = SecurityDeps(context.security).require_mfa()(request)
        response.headers["Cache-Control"] = "private, no-store"
        return DashboardOverview(**overview(context.conn, actor, days=int(days)))

    return router
