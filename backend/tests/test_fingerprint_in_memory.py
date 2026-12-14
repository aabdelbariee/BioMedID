"""Tests E1 sans données biométriques réelles ni galerie persistante."""
from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from backend.app.biometrics import fingerprint
from backend.app.biometrics.fingerprint import (
    ENGINE_NAME,
    ENGINE_VERSION,
    TEMPLATE_FORMAT,
    FingerprintCandidate,
    match_fingerprint_templates,
    parse_search_output,
)
from backend.app.biometrics.fingerprint_adapter import build_fingerprint_scores_contract


def reference(patient_id: str, status: str = "active", template: bytes | None = b"template") -> dict:
    return {
        "patient_id": patient_id,
        "status": status,
        "template_bytes": template,
        "engine_name": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "template_format": TEMPLATE_FORMAT,
    }


def ranking_output(*patient_ids: str) -> bytes:
    ranks = "\n".join(
        f"RANK_{index}={patient_id};SCORE={100 - index:.6f}"
        for index, patient_id in enumerate(patient_ids, start=1)
    )
    return (
        f"GALLERY_SIZE={len(patient_ids)}\n{ranks}\n"
        f"BEST_CANDIDATE={patient_ids[0]}\nDECISION=NOT_CALIBRATED\n"
    ).encode()


def test_match_uses_stdin_protocol_and_filters_inactive_references(tmp_path, monkeypatch):
    jar = tmp_path / "fingerprint-engine.jar"
    jar.write_bytes(b"synthetic jar marker")
    captured: dict[str, object] = {}

    def fake_run(command, *, input_bytes, timeout_seconds):
        captured.update(command=command, input_bytes=input_bytes, timeout_seconds=timeout_seconds)
        return ranking_output("PAT_001", "PAT_003")

    monkeypatch.setattr(fingerprint, "_run_java", fake_run)
    result = match_fingerprint_templates(
        b"query-template",
        [
            reference("PAT_001"),
            reference("PAT_002", "suspended"),
            reference("PAT_003"),
            reference("PAT_004", "revoked"),
            reference("PAT_005", "deleted", None),
        ],
        jar,
        timeout_seconds=7,
    )

    assert [item.patient_id for item in result] == ["PAT_001", "PAT_003"]
    command = captured["command"]
    assert command[-1] == "match-templates-stdin"
    assert all("PAT_" not in str(argument) for argument in command)
    assert captured["timeout_seconds"] == 7
    payload = captured["input_bytes"]
    assert isinstance(payload, bytes)
    assert b"PAT_001" in payload
    assert b"PAT_002" not in payload


def test_match_rejects_invalid_query_before_empty_gallery(monkeypatch):
    called = False

    def fake_run(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Java ne doit pas être invoqué")

    monkeypatch.setattr(fingerprint, "_run_java", fake_run)
    with pytest.raises(ValueError, match="INVALID_SOURCEAFIS_TEMPLATE"):
        match_fingerprint_templates(b"", [reference("PAT_001", "revoked")], "missing.jar")
    assert called is False

    assert match_fingerprint_templates(b"query-template", [reference("PAT_001", "revoked")], "missing.jar") == ()


def test_match_validates_metadata_status_and_identifier(tmp_path):
    jar = tmp_path / "engine.jar"
    jar.write_bytes(b"jar")

    invalid_engine = reference("PAT_001")
    invalid_engine["engine_version"] = "other"
    with pytest.raises(ValueError, match="TEMPLATE_ENGINE_VERSION_MISMATCH"):
        match_fingerprint_templates(b"query", [invalid_engine], jar)

    with pytest.raises(ValueError, match="DELETED_REFERENCE_CONTAINS_TEMPLATE"):
        match_fingerprint_templates(b"query", [reference("PAT_001", "deleted", b"deleted")], jar)

    with pytest.raises(ValueError, match="INVALID_FINGERPRINT_REFERENCE_ID"):
        match_fingerprint_templates(b"query", [reference("PAT_001"), reference("PAT_001", "revoked")], jar)

    with pytest.raises(ValueError, match="INVALID_FINGERPRINT_REFERENCE_SET"):
        match_fingerprint_templates(b"query", [reference(f"P{index:03d}") for index in range(501)], jar)


def test_match_does_not_expose_java_error_output(monkeypatch, tmp_path):
    jar = tmp_path / "engine.jar"
    jar.write_bytes(b"jar")

    def failing_run(*args, **kwargs):
        raise RuntimeError("SOURCEAFIS_EXIT_9")

    monkeypatch.setattr(fingerprint, "_run_java", failing_run)
    with pytest.raises(RuntimeError, match="SOURCEAFIS_EXIT_9") as error:
        match_fingerprint_templates(b"query", [reference("PAT_001")], jar)
    assert "PAT_001" not in str(error.value)


def test_run_java_translates_timeout_and_exit_without_stderr_leak(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("java", 1, output=b"biometric", stderr=b"secret")

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(RuntimeError, match="SOURCEAFIS_TIMEOUT") as error:
        fingerprint._run_java(["java"], input_bytes=b"query", timeout_seconds=1)
    assert "biometric" not in str(error.value)
    assert "secret" not in str(error.value)

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=3, stdout=b"private", stderr=b"secret"),
    )
    with pytest.raises(RuntimeError, match="SOURCEAFIS_EXIT_3") as error:
        fingerprint._run_java(["java"], input_bytes=b"query", timeout_seconds=1)
    assert "private" not in str(error.value)
    assert "secret" not in str(error.value)


def test_parse_accepts_pseudonymous_ids_and_rejects_nonfinite_scores():
    output = (
        "GALLERY_SIZE=2\n"
        "RANK_1=PAT_001;SCORE=12.5\n"
        "RANK_2=SIM:002;SCORE=0.5\n"
        "BEST_CANDIDATE=PAT_001\n"
        "DECISION=NOT_CALIBRATED\n"
    )
    result = parse_search_output(output)
    assert [item.patient_id for item in result] == ["PAT_001", "SIM:002"]

    invalid = output.replace("SCORE=0.5", "SCORE=NaN")
    with pytest.raises(ValueError, match="GALLERY_SIZE_MISMATCH"):
        parse_search_output(invalid)


def test_fingerprint_scores_use_common_raw_score_contract():
    ranking = (
        FingerprintCandidate("PAT_001", 121.5, 1),
        FingerprintCandidate("PAT_002", 4.0, 2),
    )
    batch = build_fingerprint_scores_contract("CASE_001", "GALLERY_001", ranking)
    batch.validate()
    assert batch.modality == "fingerprint"
    assert batch.engine_name == ENGINE_NAME
    assert batch.engine_version == ENGINE_VERSION
    assert batch.score_type == "sourceafis_similarity"
    assert batch.higher_is_better is True
    assert batch.scores == {"PAT_001": 121.5, "PAT_002": 4.0}


def test_contract_rejects_empty_or_duplicate_ranking():
    with pytest.raises(ValueError, match="EMPTY_FINGERPRINT_RANKING"):
        build_fingerprint_scores_contract("CASE", "GALLERY", ())

    duplicate = (
        FingerprintCandidate("PAT_001", 1.0, 1),
        FingerprintCandidate("PAT_001", 0.5, 2),
    )
    with pytest.raises(ValueError, match="DUPLICATE_FINGERPRINT_CANDIDATE"):
        build_fingerprint_scores_contract("CASE", "GALLERY", duplicate)
