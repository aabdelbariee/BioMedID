"""Application FastAPI BioMed-ID (E4) — câble la sécurité E2, BioHash, enrôlement
et parcours d'urgence, plus un frontend minimal (une page par rôle).

Fabrique ``create_app(ctx)`` : les composants sont **injectés**, donc l'API est
testable sans ``torch`` ni secrets réels. ``build_app_context_from_env`` lit la
configuration (secrets hors Git) pour un lancement réel (``uvicorn``).

Toutes les routes métier passent par les contrôles E2 : authentification + MFA,
RBAC, anti-rejeu, autorisation médicale préalable. Aucune biométrie n'est
renvoyée au frontend ; une proposition reste **non confirmée**.
"""
# NB : pas de `from __future__ import annotations` — FastAPI doit lire les
# `Annotated[..., Depends(...)]` comme objets réels, pas comme chaînes.
import pathlib
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.extractors import BiometricExtractors
from backend.app.biohash.config import BioHashSettings
from backend.app.biohash.core import BioHashError
from backend.app.biometrics.fingerprint import FingerprintError
from backend.app.db.base import open_app_db
from backend.app.db.models import EmergencyCase as EmergencyCaseRow
from backend.app.emergency.service import EmergencyService
from backend.app.enrollment.service import ConsentInput, EnrollmentService, SummaryInput
from backend.app.security.access import SecurityServices
from backend.app.security.config import SecuritySettings
from backend.app.security.db import open_security_db
from backend.app.security.deps import SecurityDeps, install_exception_handlers
from backend.app.security.errors import InputValidationError, NotFoundError
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.security.router import build_security_router

_FRONTEND_DIR = pathlib.Path(__file__).resolve().parents[3] / "frontend"


@dataclass
class AppContext:
    services: SecurityServices
    biohash: BioHashSettings
    enrollment: EnrollmentService
    emergency: EmergencyService
    extractors: BiometricExtractors


def build_app_context_from_env(hospital_id: str = "HOP_DEMO") -> AppContext:
    settings = SecuritySettings.from_env()
    sec_conn = open_security_db(settings.db_path)
    services = SecurityServices.build(sec_conn, settings)
    biohash = BioHashSettings.from_env(hospital_id=hospital_id)
    sf = open_app_db()
    enrollment = EnrollmentService(sf, biohash, services.crypto, services.audit)
    emergency = EmergencyService(services, biohash, enrollment, sf)
    return AppContext(services, biohash, enrollment, emergency, BiometricExtractors())


async def _captures_from_uploads(ctx: AppContext, face: UploadFile | None,
                                 fingerprint: UploadFile | None) -> dict:
    """Extrait les vecteurs des images soumises puis **efface** les octets bruts.

    Une capture de **mauvaise qualité ou de format invalide** (``FingerprintError``,
    ``BioHashError``) est convertie en ``InputValidationError`` (422, rejet propre)
    plutôt qu'en 500 : l'agent peut recapturer, et — l'extraction précédant la
    consommation de l'autorisation — un rejet qualité **ne consomme pas** celle-ci.
    """
    captures: dict = {}
    try:
        if face is not None and face.filename:
            data = await face.read()
            captures["face"] = ctx.extractors.extract_face(data, face.content_type or "image/png")
            data = b""  # capture brute effacée
        if fingerprint is not None and fingerprint.filename:
            data = await fingerprint.read()
            captures["fingerprint"] = ctx.extractors.extract_fingerprint(
                data, fingerprint.content_type or "image/png")
            data = b""
    except (FingerprintError, BioHashError) as exc:
        raise InputValidationError(f"Qualité ou format de capture insuffisant : {exc}") from exc
    return captures


def _parse_timestamp(raw: str) -> float:
    """Convertit l'en-tête ``X-Timestamp`` en float ; en-tête non numérique ->
    ``InputValidationError`` (422) plutôt qu'un 500 non maîtrisé."""
    try:
        return float(raw)
    except (TypeError, ValueError) as exc:
        raise InputValidationError("En-tête X-Timestamp invalide") from exc


def create_app(ctx: AppContext) -> FastAPI:
    app = FastAPI(title="BioMed-ID", version="usecase-1hopital")
    install_exception_handlers(app)
    deps = SecurityDeps(ctx.services)

    # Routes de sécurité E2 (auth, autorisation, résumé-accès, audit, staff).
    app.include_router(build_security_router(ctx.services))

    EnrollAgent = Annotated[Actor, Depends(deps.require_permission(Permission.ENROLL))]
    SearchAgent = Annotated[Actor, Depends(deps.require_permission(Permission.SEARCH_1N))]
    Doctor = Annotated[Actor, Depends(deps.require_permission(Permission.ACCESS_MEDICAL_SUMMARY))]
    Admin = Annotated[Actor, Depends(deps.require_permission(Permission.MANAGE_REFERENCES_ADMIN))]
    AntiReplay = Annotated[None, Depends(deps.anti_replay())]

    @app.get("/health")
    def health() -> dict:
        face_ok = True
        try:
            ctx.extractors._ensure_face_engine()
        except Exception:  # noqa: BLE001
            face_ok = False
        return {"status": "ok", "hospital_id": ctx.biohash.hospital_id, "face_engine": face_ok}

    # --- Enrôlement (agent d'enrôlement) ---
    @app.post("/enrollments")
    async def enroll(request: Request, actor: EnrollAgent, _n: AntiReplay,
                     notice_version: Annotated[str, Form()] = "v1",
                     consent: Annotated[bool, Form()] = False,
                     allergies: Annotated[str, Form()] = "",
                     treatments: Annotated[str, Form()] = "",
                     vital_alerts: Annotated[str, Form()] = "",
                     face: UploadFile | None = None,
                     fingerprint: UploadFile | None = None) -> dict:
        captures = await _captures_from_uploads(ctx, face, fingerprint)
        result = ctx.enrollment.enroll_patient(
            actor, captures=captures,
            consent=ConsentInput(granted=consent, notice_version=notice_version),
            medical_summary=SummaryInput(allergies=allergies, treatments=treatments, vital_alerts=vital_alerts),
        )
        return {"patient_id": result.patient_id, "modalities": result.modalities}

    @app.post("/patients/{patient_id}/consent/revoke")
    def revoke_consent(patient_id: str, actor: EnrollAgent, _n: AntiReplay) -> dict:
        ctx.enrollment.revoke_consent(actor, patient_id)
        return {"patient_id": patient_id, "status": "revoked"}

    # --- Cycle de vie des références (administrateur) ---
    @app.post("/patients/{patient_id}/references/{action}")
    def reference_lifecycle(patient_id: str, action: str, actor: Admin, _n: AntiReplay) -> dict:
        ops = {"suspend": ctx.enrollment.suspend_reference,
               "reactivate": ctx.enrollment.reactivate_reference,
               "revoke": ctx.enrollment.revoke_reference}
        if action not in ops:
            raise InputValidationError("Action de cycle de vie inconnue")
        ops[action](actor, patient_id)
        return {"patient_id": patient_id, "action": action}

    # --- Recherche 1:N d'urgence (agent des urgences) ---
    @app.post("/emergencies/search")
    async def emergency_search(request: Request, actor: SearchAgent,
                               case_id: Annotated[str, Form()],
                               authorization_id: Annotated[str, Form()],
                               face: UploadFile | None = None,
                               fingerprint: UploadFile | None = None) -> dict:
        captures = await _captures_from_uploads(ctx, face, fingerprint)
        result = ctx.emergency.run_emergency_search(
            actor, case_id=case_id, authorization_id=authorization_id, query_captures=captures,
            nonce=request.headers.get("X-Request-Id", ""),
            timestamp=_parse_timestamp(request.headers.get("X-Timestamp", "")),
        )
        return {
            "case_id": result.case_id, "decision": result.decision, "outcome": result.outcome,
            "identity_status": result.identity_status, "candidate_id": result.candidate_id,
            "mode": result.mode, "used_modalities": result.used_modalities,
            "reason_code": result.reason_code, "score": result.score,
            "temporary_identity_id": result.temporary_identity_id, "quality_notes": result.quality_notes,
        }

    @app.get("/emergencies/{case_id}")
    def emergency_case(case_id: str, actor: SearchAgent) -> dict:
        with ctx.emergency._sf() as session:
            case = session.get(EmergencyCaseRow, case_id)
            if case is None:
                raise NotFoundError("Dossier inexistant")
            return {"case_id": case.case_id, "status": case.status, "outcome": case.outcome,
                    "candidate_id": case.candidate_id, "temporary_identity_id": case.temporary_identity_id,
                    "identity_status": "unconfirmed"}

    # --- Résumé médical minimal (médecin, après 2e décision) ---
    @app.post("/emergencies/{case_id}/summary")
    def read_summary(case_id: str, actor: Doctor, _n: AntiReplay,
                     candidate_id: Annotated[str, Form()],
                     grant_id: Annotated[str, Form()]) -> dict:
        return ctx.emergency.read_summary(actor, case_id, candidate_id, grant_id)

    @app.post("/emergencies/{case_id}/temporary-identity")
    def temporary_identity(case_id: str, actor: Doctor, _n: AntiReplay,
                           label: Annotated[str, Form()], notes: Annotated[str, Form()] = "") -> dict:
        temp_id = ctx.emergency.set_manual_identity(actor, case_id, label=label, notes=notes)
        return {"case_id": case_id, "temporary_identity_id": temp_id}

    # --- Frontend minimal (une page par rôle) ---
    if _FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(str(_FRONTEND_DIR / "index.html"))

    return app


def build_default_app() -> FastAPI:
    """Point d'entrée uvicorn : ``uvicorn backend.app.api.main:build_default_app --factory``."""
    return create_app(build_app_context_from_env())


__all__ = ["AppContext", "build_app_context_from_env", "build_default_app", "create_app"]
