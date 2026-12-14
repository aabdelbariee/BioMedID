"""Adaptateur des scores bruts SourceAFIS vers le contrat commun."""
from backend.app.biometrics.fingerprint import (
    ENGINE_NAME,
    ENGINE_VERSION,
    SCORE_TYPE,
    FingerprintCandidate,
)
from backend.app.fusion.contracts import ModalityScores


def build_fingerprint_scores_contract(
    case_id: str,
    gallery_id: str,
    ranking: tuple[FingerprintCandidate, ...],
) -> ModalityScores:
    if not ranking:
        raise ValueError("EMPTY_FINGERPRINT_RANKING")
    scores = {item.patient_id: item.raw_score for item in ranking}
    if len(scores) != len(ranking):
        raise ValueError("DUPLICATE_FINGERPRINT_CANDIDATE")
    result = ModalityScores(
        case_id=case_id,
        gallery_id=gallery_id,
        modality="fingerprint",
        engine_name=ENGINE_NAME,
        engine_version=ENGINE_VERSION,
        score_type=SCORE_TYPE,
        higher_is_better=True,
        scores=scores,
    )
    result.validate()
    return result
