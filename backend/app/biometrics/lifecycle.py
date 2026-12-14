"""Sélection stricte des références biométriques actives."""
from collections.abc import Mapping, Sequence

VALID_STATUSES = frozenset({"active", "suspended", "revoked", "deleted"})


def active_reference_ids(
    records: Sequence[Mapping[str, object]], *, modality: str
) -> tuple[str, ...]:
    """Retourne les IDs actifs après validation du registre E2/E4."""
    if modality not in {"face", "fingerprint"} or not isinstance(records, (tuple, list)):
        raise ValueError("INVALID_REFERENCE_REGISTRY")
    seen_ids: set[str] = set()
    active_ids: list[str] = []
    for entry in records:
        if not isinstance(entry, Mapping):
            raise ValueError("INVALID_REFERENCE_REGISTRY")
        patient_id = entry.get("patient_id")
        status = entry.get("status")
        if not isinstance(patient_id, str) or not patient_id.strip() or patient_id in seen_ids:
            raise ValueError("INVALID_REFERENCE_ID")
        if status not in VALID_STATUSES:
            raise ValueError("INVALID_REFERENCE_STATUS")
        if modality == "fingerprint" and not (
            patient_id.isascii() and patient_id.isdecimal()
        ):
            raise ValueError("INVALID_FINGERPRINT_REFERENCE_ID")
        if status == "deleted" and entry.get("template_bytes") is not None:
            raise ValueError("DELETED_REFERENCE_CONTAINS_TEMPLATE")
        seen_ids.add(patient_id)
        if status == "active":
            active_ids.append(patient_id)
    return tuple(sorted(active_ids))


def active_multimodal_ids(face_records, fingerprint_records) -> tuple[str, ...]:
    """Refuse une fusion lorsque les populations actives divergent."""
    face_ids = set(active_reference_ids(face_records, modality="face"))
    fingerprint_ids = set(
        active_reference_ids(fingerprint_records, modality="fingerprint")
    )
    if face_ids != fingerprint_ids:
        raise ValueError("ACTIVE_GALLERY_MISMATCH")
    return tuple(sorted(face_ids))
