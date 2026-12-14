"""Contrôles de qualité et de cycle de vie sans captures personnelles."""
from __future__ import annotations

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from backend.app.biometrics.face import FaceError, search_gallery
from backend.app.biometrics.image_quality import inspect_image_quality
from backend.app.biometrics.lifecycle import active_multimodal_ids, active_reference_ids
from backend.app.fusion.decision import fuse_scores


def png_bytes(width: int = 32, height: int = 32, value: int = 127) -> bytes:
    buffer = BytesIO()
    Image.new("L", (width, height), color=value).save(buffer, format="PNG")
    return buffer.getvalue()


def entry(patient_id: str, status: str, **extra: object) -> dict[str, object]:
    return {"patient_id": patient_id, "status": status, **extra}


def test_quality_is_diagnostic_and_finite_for_supported_image():
    quality = inspect_image_quality(png_bytes(), "fingerprint")
    assert quality.modality == "fingerprint"
    assert (quality.width, quality.height) == (32, 32)
    assert quality.diagnostic_only is True
    assert np.isfinite(quality.mean_brightness)
    assert quality.contrast_p90_p10 == 0.0


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"", "INVALID_IMAGE"),
        (b"not-an-image", "INVALID_IMAGE"),
    ],
)
def test_quality_rejects_malformed_images(payload: bytes, message: str):
    with pytest.raises(ValueError, match=message):
        inspect_image_quality(payload, "face")


def test_quality_rejects_oversized_input_before_decoding():
    with pytest.raises(ValueError, match="INVALID_IMAGE"):
        inspect_image_quality(b"x" * 11, "fingerprint", max_bytes=10)


def test_lifecycle_excludes_inactive_and_rejects_deleted_templates():
    records = [
        entry("101", "active"),
        entry("102", "suspended"),
        entry("103", "revoked"),
        entry("104", "deleted", template_bytes=None),
    ]
    assert active_reference_ids(records, modality="fingerprint") == ("101",)

    with pytest.raises(ValueError, match="DELETED_REFERENCE_CONTAINS_TEMPLATE"):
        active_reference_ids([entry("101", "deleted", template_bytes=b"secret")], modality="fingerprint")


def test_lifecycle_rejects_duplicate_invalid_status_and_non_numeric_experimental_ids():
    with pytest.raises(ValueError, match="INVALID_REFERENCE_ID"):
        active_reference_ids([entry("101", "active"), entry("101", "revoked")], modality="fingerprint")
    with pytest.raises(ValueError, match="INVALID_REFERENCE_STATUS"):
        active_reference_ids([entry("101", "enabled")], modality="fingerprint")
    with pytest.raises(ValueError, match="INVALID_FINGERPRINT_REFERENCE_ID"):
        active_reference_ids([entry("SIM_001", "active")], modality="fingerprint")


def test_multimodal_lifecycle_requires_same_active_patient_set():
    assert active_multimodal_ids(
        [entry("101", "active"), entry("102", "revoked")],
        [entry("101", "active")],
    ) == ("101",)

    with pytest.raises(ValueError, match="ACTIVE_GALLERY_MISMATCH"):
        active_multimodal_ids([entry("PAT_001", "active")], [entry("101", "active")])


def test_face_deleted_reference_is_excluded_and_deleted_template_fails():
    vector = np.ones(512, dtype="<f4")
    vector /= np.linalg.norm(vector)
    template = vector.astype("<f4").tobytes()
    assert search_gallery(template, [entry("PAT_001", "deleted", template_bytes=None)]) == []
    with pytest.raises(FaceError, match="référence supprimée"):
        search_gallery(template, [entry("PAT_001", "deleted", template_bytes=template)])


def test_fusion_modality_floor_is_explicit_and_fail_closed():
    weak_face = fuse_scores(
        {"PAT_001": 0.80},
        {"PAT_001": 0.95},
        similarity_threshold=0.5,
        face_minimum=0.85,
    )
    assert weak_face.decision == "inconclusive"
    assert weak_face.reason_code == "WEAK_FACE"

    weak_fingerprint = fuse_scores(
        {"PAT_001": 0.95},
        {"PAT_001": 0.80},
        similarity_threshold=0.5,
        fingerprint_minimum=0.85,
    )
    assert weak_fingerprint.decision == "inconclusive"
    assert weak_fingerprint.reason_code == "WEAK_FINGERPRINT"

    with pytest.raises(ValueError, match="INVALID_MODALITY_MINIMUM"):
        fuse_scores({"PAT_001": 0.9}, {"PAT_001": 0.9}, face_minimum=1.1)
