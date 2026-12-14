"""Point d'entrée FastAPI de BioMed-ID.

Le module expose ``create_app`` pour les tests isolés et ``app`` pour la
commande ``python -m uvicorn backend.app.main:app``. Les secrets de production
restent obligatoires via l'environnement ; aucun secret de secours n'est
utilisé.
"""
from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.dependencies import AppContext
from backend.app.api.routers import auth, dashboard, emergencies, patients, references
from backend.app.api.schemas import HealthResponse
from backend.app.database import open_database
from backend.app.fusion.calibration import CalibrationProfile
from backend.app.fusion.service import ValidatedDecisionSettings
from backend.app.security.access import SecurityServices
from backend.app.security.config import ConfigurationError, SecuritySettings
from backend.app.security.deps import install_exception_handlers
from backend.app.security.router import build_security_router
from backend.app.services.emergencies import EmergencyCaseService
from backend.app.services.enrollment import EnrollmentService
from backend.app.services.identification import IdentificationService
from backend.app.services.medical_summary import MedicalSummaryService
from backend.app.services.reference_management import ReferenceManagementService
from backend.app.storage.repositories import StorageRepository


class _LazyFaceEngine:
    """Proxy thread-safe :class:`FaceEngine` chargé une seule fois à la demande."""

    def __init__(self) -> None:
        self._engine: Any | None = None
        self._lock = threading.Lock()

    def extract_template(self, image_bytes: bytes, mime_type: str) -> Any:
        if self._engine is None:
            with self._lock:
                if self._engine is None:
                    try:
                        from backend.app.biometrics.face import FaceEngine

                        self._engine = FaceEngine()
                    except Exception as exc:
                        from backend.app.security.errors import ServiceUnavailableError

                        raise ServiceUnavailableError("Moteur facial indisponible") from exc
        return self._engine.extract_template(image_bytes, mime_type)


def _safe_http_error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"schema_version": "1.0", "error": {"code": code, "message": message}},
    )


def create_app(
    settings: SecuritySettings | None = None,
    *,
    db_path: str | None = None,
    face_engine: Any | None = None,
    face_extractor: Any | None = None,
    face_searcher: Any | None = None,
    fingerprint_extractor: Any | None = None,
    fingerprint_matcher: Any | None = None,
    fingerprint_jar_file: str | None = None,
    fingerprint_profile: CalibrationProfile | None = None,
    face_profile: CalibrationProfile | None = None,
    validated_settings: ValidatedDecisionSettings | None = None,
    java_executable: str = "java",
    timeout_seconds: int = 60,
) -> FastAPI:
    """Construit une instance isolée et entièrement câblée.

    Les moteurs biométriques sont injectés afin que l'API ne charge pas
    FaceNet/Java au démarrage et que les tests puissent utiliser des doubles
    déterministes. En production ils peuvent rester ``None`` et seront chargés
    uniquement au premier appel de la modalité concernée.
    """
    # Aucun seuil implicite. Seule l'application serveur fournit les profils validés.
    if any(item is not None for item in (fingerprint_profile, face_profile, validated_settings)):
        if validated_settings is None or fingerprint_profile is None:
            raise ValueError("INCOMPLETE_FINGERPRINT_CONFIGURATION")
        validated_settings.validate(multimodal=face_profile is not None)
        fingerprint_profile.validate()
        if (fingerprint_profile.modality != "fingerprint"
                or fingerprint_profile.profile_id != validated_settings.fingerprint_profile_id):
            raise ValueError("FINGERPRINT_PROFILE_ID_MISMATCH")
        if face_profile is not None:
            face_profile.validate()
            if face_profile.modality != "face" or face_profile.profile_id != validated_settings.face_profile_id:
                raise ValueError("FACE_PROFILE_ID_MISMATCH")
    resolved = settings or SecuritySettings.from_env()
    path = db_path if db_path is not None else resolved.db_path
    conn = open_database(path)
    security = SecurityServices.build(conn, resolved)
    repository = StorageRepository(conn, security.crypto)
    resolved_face_engine = face_engine if face_engine is not None or face_extractor is not None else _LazyFaceEngine()
    enrollment_service = EnrollmentService(
        repository, security, face_engine=resolved_face_engine, face_extractor=face_extractor,
        fingerprint_extractor=fingerprint_extractor,
        fingerprint_jar_file=fingerprint_jar_file or os.getenv("FINGERPRINT_JAR_FILE"),
        java_executable=java_executable, timeout_seconds=timeout_seconds,
    )
    identification_service = IdentificationService(
        repository, security, face_engine=resolved_face_engine, face_extractor=face_extractor,
        face_searcher=face_searcher, fingerprint_extractor=fingerprint_extractor,
        fingerprint_matcher=fingerprint_matcher,
        fingerprint_jar_file=fingerprint_jar_file or os.getenv("FINGERPRINT_JAR_FILE"),
        java_executable=java_executable, timeout_seconds=timeout_seconds,
    )
    context = AppContext(
        settings=resolved,
        conn=conn,
        security=security,
        repository=repository,
        enrollment=enrollment_service,
        emergencies=EmergencyCaseService(repository, security),
        identification=identification_service,
        medical_summary=MedicalSummaryService(repository, security),
        references=ReferenceManagementService(repository, security),
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.context = context
        try:
            yield
        finally:
            if conn is not None:
                conn.close()

    application = FastAPI(
        title="BioMed-ID API",
        version="1.0.0",
        description=(
            "API locale de démonstration pour l'identification biométrique "
            "d'urgence. Les réponses publiques ne contiennent jamais de gabarit biométrique."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    application.state.context = context
    install_exception_handlers(application)

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        """Ajoute les en-têtes de défense au frontend et aux réponses API."""
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
            )
        if not request.url.path.startswith("/assets/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _safe_http_error("INVALID_INPUT", "Requête invalide", 422)

    async def lookup_handler(request: Request, exc: LookupError) -> JSONResponse:
        return _safe_http_error("NOT_FOUND", "Ressource introuvable", 404)

    async def value_handler(request: Request, exc: (ValueError | TypeError)) -> JSONResponse:
        return _safe_http_error("INVALID_INPUT", "Paramètres invalides", 422)

    application.add_exception_handler(RequestValidationError, validation_handler)
    application.add_exception_handler(LookupError, lookup_handler)
    application.add_exception_handler(ValueError, value_handler)
    application.add_exception_handler(TypeError, value_handler)

    @application.get("/health", response_model=HealthResponse, tags=["système"], summary="État du service")
    def health() -> HealthResponse:
        # La connexion est déjà initialisée par open_database ; une requête
        # légère confirme que la base répond sans exposer son chemin.
        conn.execute("SELECT 1").fetchone()
        return HealthResponse(status="ok", service="biomed-id-api", database="ok", biometrics="lazy")

    application.include_router(build_security_router(security, include_summary_access=False))
    application.include_router(auth.build_router())
    application.include_router(dashboard.build_router())
    application.include_router(patients.build_router())
    application.include_router(emergencies.build_router(
        fingerprint_profile=fingerprint_profile, face_profile=face_profile,
        validated_settings=validated_settings,
    ))
    application.include_router(references.build_router())
    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if (frontend_dir / "index.html").is_file():
        @application.get("/", include_in_schema=False)
        def frontend() -> FileResponse:
            return FileResponse(frontend_dir / "index.html")

        application.mount("/assets", StaticFiles(directory=frontend_dir / "assets"), name="assets")
    return application


def _default_app() -> FastAPI:
    try:
        return create_app()
    except ConfigurationError as error:
        # Importer le module reste possible pour consulter la documentation et
        # obtenir une erreur de configuration contrôlée au démarrage. Aucune
        # route métier n'est activée sans les secrets obligatoires.
        startup_error = error

        @asynccontextmanager
        async def fail_lifespan(application: FastAPI):
            raise startup_error
            yield

        application = FastAPI(title="BioMed-ID API", version="1.0.0", lifespan=fail_lifespan)

        return application


app = _default_app()
