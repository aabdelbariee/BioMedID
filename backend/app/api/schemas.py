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


class CaseWithAuthorization(CaseResponse):
    authorization_status: Literal["none", "active", "expired", "consumed"]
    authorization_expires_at: str | None


class ReviewedResult(BaseModel):
    result_id: str
    decision: Literal["candidate", "inconclusive"]
    candidate_id: str | None
    identity_status: Literal["unconfirmed"]
    score_type: str | None
    score: float | None
    mode: str
    reason_code: str | None
    created_at: str


class MedicalReview(BaseModel):
    case_id: str
    gallery_id: str | None
    status: str
    created_at: str
    results: list[ReviewedResult]


class SummaryAccessApiRequest(BaseModel):
    result_id: str = Field(min_length=1, max_length=128, pattern=_ID)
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


class DashboardSeries(BaseModel):
    key: str
    label: str


class DashboardMetric(DashboardSeries):
    value: int
    period: bool
    previous_value: int | None


class DashboardDay(BaseModel):
    date: str
    values: tuple[int, int]


class DashboardActivity(BaseModel):
    timestamp: str
    action: str
    reference: str | None
    target: Literal["patient", "case", "reference"] | None
    status: str
    tone: Literal["success", "info", "warning", "danger"]


class DashboardOverview(BaseModel):
    days: Literal[7, 30]
    generated_at: str
    scope: Literal["hospital", "personal", "audit"]
    metrics: list[DashboardMetric]
    series: list[DashboardSeries]
    daily: list[DashboardDay]
    recent: list[DashboardActivity]
