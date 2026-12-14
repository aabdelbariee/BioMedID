"""Schémas publics, volontairement dépourvus de gabarits biométriques."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$"


class PatientCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"patient_id": "PAT_001"}})
    patient_id: str = Field(min_length=1, max_length=128, pattern=_ID)
    hospital_id: str | None = Field(default=None, min_length=1, max_length=128, pattern=_ID)


class PatientResponse(BaseModel):
    patient_id: str
    hospital_id: str
    status: str
    created_at: str
    updated_at: str


class EnrollmentResponseModel(BaseModel):
    patient_id: str
    hospital_id: str
    gallery_id: str
    references: list[dict]


class CaseCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"gallery_id": "GAL_MAIN"}})
    gallery_id: str | None = Field(default=None, max_length=128, pattern=_ID)
    case_id: str | None = Field(default=None, max_length=128, pattern=_ID)
    temporary_identity: str | None = Field(default=None, max_length=256)


class CaseResponse(BaseModel):
    case_id: str
    hospital_id: str
    gallery_id: str | None
    temporary_identity: str | None
    status: str
    created_at: str
    closed_at: str | None
    updated_at: str


class SummaryAccessApiRequest(BaseModel):
    # ``result_id`` est le contrat E4 ; candidate_id/decision restent acceptés
    # pour compatibilité avec le contrat E2 historique.
    result_id: str | None = Field(default=None, max_length=128, pattern=_ID)
    candidate_id: str | None = Field(default=None, max_length=128, pattern=_ID)
    decision: str | None = Field(default=None, min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=1000)


class ReferenceStatusRequest(BaseModel):
    status: Literal["active", "suspended", "revoked", "deleted"]


class ActorResponse(BaseModel):
    staff_id: str
    role: str
    hospital_id: str
    mfa_satisfied: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    database: Literal["ok"]
    biometrics: str
