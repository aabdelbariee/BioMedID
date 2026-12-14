"""Accès au résumé médical fictif après deux décisions distinctes."""
from __future__ import annotations

from typing import Any

from backend.app.security.access import SecurityServices
from backend.app.security.audit import AuditAction
from backend.app.security.authorizations import SummaryAccessError
from backend.app.security.models import Actor
from backend.app.security.rbac import Permission
from backend.app.services._common import error_code, require_actor
from backend.app.storage.models import SearchDecision
from backend.app.storage.repositories import StorageRepository


class MedicalSummaryService:
    """Ne fait confiance qu'au résultat de recherche stocké côté serveur."""

    def __init__(self, repository: StorageRepository, security: SecurityServices):
        self.repository = repository
        self.security = security

    def request_access(
        self,
        actor: Actor,
        *,
        result_id: str,
        reason: str,
        ttl: int | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.ACCESS_MEDICAL_SUMMARY, hospital_id=actor.hospital_id)
        result = self.repository.get_search_result(result_id, hospital_id=actor.hospital_id)
        if result.decision != SearchDecision.CANDIDATE.value or result.candidate_id is None:
            self.security.audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="refused",
                reason_code="NO_UNAMBIGUOUS_STORED_CANDIDATE",
                case_id=result.case_id,
            )
            raise SummaryAccessError("Accès résumé impossible : résultat non candidat")
        try:
            grant_id = self.security.authz.request_summary_access(
                actor,
                result.case_id,
                result.candidate_id,
                decision=result.decision,
                reason=reason,
                ttl=ttl,
                now=now,
            )
            binding = self.repository.bind_summary_access(
                grant_id=grant_id,
                result_id=result.result_id,
                hospital_id=actor.hospital_id,
            )
        except LookupError as exc:
            self.security.audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code="SUMMARY_ACCESS_DENIED",
                case_id=result.case_id,
            )
            raise SummaryAccessError("Accès résumé non autorisé") from exc
        except Exception as exc:
            self.security.audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                case_id=result.case_id,
            )
            raise
        return {
            "grant_id": grant_id,
            "result_id": binding.result_id,
            "case_id": binding.case_id,
            "candidate_id": binding.candidate_id,
            "identity_status": "unconfirmed",
        }

    def read_summary(
        self,
        actor: Actor,
        *,
        result_id: str,
        grant_id: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        require_actor(actor, self.security, Permission.ACCESS_MEDICAL_SUMMARY, hospital_id=actor.hospital_id)
        result = self.repository.get_search_result(result_id, hospital_id=actor.hospital_id)
        if result.decision != SearchDecision.CANDIDATE.value or result.candidate_id is None:
            raise SummaryAccessError("Accès résumé impossible : résultat non candidat")
        try:
            binding = self.repository.get_summary_access_binding(grant_id, hospital_id=actor.hospital_id)
            if (
                binding.result_id != result.result_id
                or binding.case_id != result.case_id
                or binding.candidate_id != result.candidate_id
            ):
                raise SummaryAccessError("Grant non lié au résultat demandé")
            self.security.authz.can_read_summary(
                actor,
                result.case_id,
                result.candidate_id,
                grant_id,
                now=now,
            )
            summary = self.repository.get_authorized_summary(
                case_id=result.case_id,
                candidate_id=result.candidate_id,
                grant_id=grant_id,
                doctor_id=actor.staff_id,
                hospital_id=actor.hospital_id,
                now=now,
            )
        except LookupError as exc:
            self.security.audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code="SUMMARY_ACCESS_DENIED",
                case_id=result.case_id,
            )
            raise SummaryAccessError("Accès résumé non autorisé") from exc
        except Exception as exc:
            self.security.audit.record(
                AuditAction.SUMMARY_ACCESS_REFUSED,
                actor=actor.staff_id,
                role=actor.role,
                outcome="failure",
                reason_code=error_code(exc),
                case_id=result.case_id,
            )
            raise
        self.security.audit.record(
            AuditAction.SUMMARY_ACCESSED,
            actor=actor.staff_id,
            role=actor.role,
            outcome="success",
            object_ref=result.candidate_id,
            case_id=result.case_id,
        )
        return {
            "summary_id": summary.summary_id,
            "patient_id": summary.patient_id,
            "hospital_id": summary.hospital_id,
            "case_id": result.case_id,
            "result_id": result.result_id,
            "emergency_notes": summary.emergency_notes,
            "allergies": summary.allergies,
            "medications": summary.medications,
            "conditions": summary.conditions,
            "identity_status": "unconfirmed",
        }

    request_summary_access = request_access
    get_summary = read_summary
