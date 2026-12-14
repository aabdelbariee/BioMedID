"""Pont SourceAFIS local pour extraction et recherche d'empreintes.

Le parcours applicatif utilise des gabarits sérialisés fournis par la couche
E2/E4 en mémoire. Le parcours ``search_fingerprints`` reste disponible pour
les évaluations expérimentales qui disposent d'une galerie locale protégée.
Les deux parcours ne rendent aucune décision d'identité.
"""
from __future__ import annotations

import math
import re
import struct
import subprocess  # nosec B404
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

ENGINE_NAME = "SourceAFIS"
ENGINE_VERSION = "3.18.1"
SCORE_TYPE = "sourceafis_similarity"
TEMPLATE_FORMAT = "sourceafis-cbor-v1"

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TEMPLATE_BYTES = 1024 * 1024
MAX_REFERENCES = 500
MAX_PROTOCOL_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_BYTES = 2 * 1024 * 1024

_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_RANK = re.compile(
    r"^RANK_(\d+)=([A-Za-z0-9][A-Za-z0-9_.:-]{0,127});"
    r"SCORE=([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?)$"
)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_TIFF_SIGNATURES = {b"II\x2a\x00", b"MM\x00\x2a"}
_ALLOWED_IMAGE_MIMES = {"image/tiff", "image/tif", "image/png"}
_MATCH_MAGIC = b"BMEDFP1"

VALID_STATUSES = frozenset({"active", "suspended", "revoked", "deleted"})


@dataclass(frozen=True)
class FingerprintCandidate:
    patient_id: str
    raw_score: float
    rank: int


def _validate_image_bytes(image_bytes: bytes, mime_type: str) -> None:
    """Valide une capture sans l'écrire sur disque."""
    if not isinstance(image_bytes, bytes) or not 0 < len(image_bytes) <= MAX_IMAGE_BYTES:
        raise ValueError("INVALID_FINGERPRINT_IMAGE_SIZE")
    if mime_type not in _ALLOWED_IMAGE_MIMES:
        raise ValueError("UNSUPPORTED_FINGERPRINT_IMAGE")
    if mime_type == "image/png":
        if (
            len(image_bytes) < 33
            or not image_bytes.startswith(_PNG_SIGNATURE)
            or image_bytes[8:12] != b"\x00\x00\x00\x0d"
            or image_bytes[12:16] != b"IHDR"
            or int.from_bytes(image_bytes[16:20], "big") == 0
            or int.from_bytes(image_bytes[20:24], "big") == 0
        ):
            raise ValueError("INVALID_PNG_HEADER")
    elif image_bytes[:4] not in _TIFF_SIGNATURES:
        raise ValueError("INVALID_TIFF_HEADER")


def _validate_timeout(timeout_seconds: int) -> None:
    if not isinstance(timeout_seconds, int) or isinstance(timeout_seconds, bool) or timeout_seconds <= 0:
        raise ValueError("INVALID_TIMEOUT")


def _resolve_existing(path: str | Path) -> Path:
    try:
        resolved = Path(path).resolve(strict=True)
    except (OSError, RuntimeError):
        raise ValueError("INVALID_FINGERPRINT_INPUT") from None
    return resolved


def _resolve_jar(jar_file: str | Path) -> Path:
    jar_path = _resolve_existing(jar_file)
    if not jar_path.is_file():
        raise ValueError("INVALID_FINGERPRINT_INPUT")
    return jar_path


def _run_java(
    command: list[str],
    *,
    input_bytes: bytes,
    timeout_seconds: int,
) -> bytes:
    try:
        outcome = subprocess.run(  # nosec B603
            command,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("SOURCEAFIS_TIMEOUT") from None
    except OSError:
        raise RuntimeError("SOURCEAFIS_LAUNCH_FAILED") from None
    if outcome.returncode != 0:
        raise RuntimeError(f"SOURCEAFIS_EXIT_{outcome.returncode}")
    output = outcome.stdout
    # `subprocess.run` renvoie des octets en production ; accepter aussi une
    # sortie texte facilite les doubles de test sans élargir le protocole réel.
    if isinstance(output, str):
        output = output.encode("utf-8")
    if not isinstance(output, bytes) or len(output) > MAX_OUTPUT_BYTES:
        raise ValueError("INVALID_SOURCEAFIS_OUTPUT_SIZE")
    return output


def parse_search_output(output: str) -> tuple[FingerprintCandidate, ...]:
    """Interprète strictement la sortie textuelle contrôlée du CLI Java."""
    if not isinstance(output, str):
        raise ValueError("INVALID_SOURCEAFIS_OUTPUT")

    candidates: list[FingerprintCandidate] = []
    metadata: dict[str, str] = {}
    for line in output.splitlines():
        entry = line.strip()
        match = _RANK.fullmatch(entry)
        if match:
            rank = int(match.group(1))
            patient_id = match.group(2)
            score = float(match.group(3))
            if not math.isfinite(score) or score < 0:
                raise ValueError("INVALID_FINGERPRINT_SCORE")
            candidates.append(FingerprintCandidate(patient_id, score, rank))
        elif entry.startswith(("GALLERY_SIZE=", "BEST_CANDIDATE=", "DECISION=")):
            key, value = entry.split("=", 1)
            if key in metadata:
                raise ValueError("DUPLICATE_FINGERPRINT_METADATA")
            metadata[key] = value

    if not candidates or not all(
        key in metadata for key in ("GALLERY_SIZE", "BEST_CANDIDATE", "DECISION")
    ):
        raise ValueError("INVALID_SOURCEAFIS_OUTPUT")
    if metadata["DECISION"] != "NOT_CALIBRATED":
        raise ValueError("UNEXPECTED_JAVA_DECISION")
    if not metadata["GALLERY_SIZE"].isdigit() or len(candidates) != int(metadata["GALLERY_SIZE"]):
        raise ValueError("GALLERY_SIZE_MISMATCH")
    if len({item.patient_id for item in candidates}) != len(candidates):
        raise ValueError("DUPLICATE_FINGERPRINT_CANDIDATE")
    if [item.rank for item in candidates] != list(range(1, len(candidates) + 1)):
        raise ValueError("INVALID_FINGERPRINT_RANKING")
    if candidates[0].patient_id != metadata["BEST_CANDIDATE"]:
        raise ValueError("BEST_CANDIDATE_MISMATCH")
    if any(
        candidates[index].raw_score < candidates[index + 1].raw_score
        for index in range(len(candidates) - 1)
    ):
        raise ValueError("UNSORTED_FINGERPRINT_RANKING")
    return tuple(candidates)


def search_fingerprints(
    image_file: str | Path,
    gallery_dir: str | Path,
    jar_file: str | Path,
    *,
    java_executable: str = "java",
    timeout_seconds: int = 60,
) -> tuple[FingerprintCandidate, ...]:
    """Recherche 1:N sur galerie de fichiers, réservée aux évaluations."""
    image_path = _resolve_existing(image_file)
    gallery_path = _resolve_existing(gallery_dir)
    jar_path = _resolve_jar(jar_file)
    if not image_path.is_file() or not gallery_path.is_dir():
        raise ValueError("INVALID_FINGERPRINT_INPUT")
    if image_path.suffix.lower() not in {".tif", ".tiff", ".png"}:
        raise ValueError("UNSUPPORTED_FINGERPRINT_IMAGE")
    _validate_timeout(timeout_seconds)
    output = _run_java(
        [java_executable, "-jar", str(jar_path), "search", str(gallery_path), str(image_path)],
        input_bytes=b"",
        timeout_seconds=timeout_seconds,
    )
    try:
        decoded = output.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("INVALID_SOURCEAFIS_ENCODING") from None
    return parse_search_output(decoded)


def search_fingerprints_bytes(
    image_bytes: bytes,
    gallery_dir: str | Path,
    jar_file: str | Path,
    *,
    mime_type: str = "image/tiff",
    java_executable: str = "java",
    timeout_seconds: int = 60,
    active_reference_ids: tuple[str, ...] | None = None,
) -> tuple[FingerprintCandidate, ...]:
    """Recherche sans écrire la capture, sur une galerie expérimentale locale."""
    _validate_image_bytes(image_bytes, mime_type)
    _validate_timeout(timeout_seconds)
    gallery_path = _resolve_existing(gallery_dir)
    jar_path = _resolve_jar(jar_file)
    if not gallery_path.is_dir():
        raise ValueError("INVALID_FINGERPRINT_INPUT")

    command = [java_executable, "-jar", str(jar_path), "search-stdin", str(gallery_path)]
    if active_reference_ids is not None:
        if not isinstance(active_reference_ids, (tuple, list)):
            raise ValueError("INVALID_ACTIVE_REFERENCE_SET")
        if not active_reference_ids:
            return ()
        if (
            len(active_reference_ids) > MAX_REFERENCES
            or any(
                not isinstance(patient_id, str) or not _IDENTIFIER.fullmatch(patient_id)
                for patient_id in active_reference_ids
            )
            or len(set(active_reference_ids)) != len(active_reference_ids)
        ):
            raise ValueError("INVALID_ACTIVE_REFERENCE_SET")
        csv_ids = ",".join(sorted(active_reference_ids))
        if len(csv_ids) > 8192:
            raise ValueError("INVALID_ACTIVE_REFERENCE_SET")
        command = [
            java_executable,
            "-jar",
            str(jar_path),
            "search-active-stdin",
            str(gallery_path),
            csv_ids,
        ]

    output = _run_java(command, input_bytes=image_bytes, timeout_seconds=timeout_seconds)
    try:
        decoded = output.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("INVALID_SOURCEAFIS_ENCODING") from None
    ranking = parse_search_output(decoded)
    if active_reference_ids is not None and {
        item.patient_id for item in ranking
    } != set(active_reference_ids):
        raise ValueError("ACTIVE_REFERENCE_RESULT_MISMATCH")
    return ranking


def extract_fingerprint_template_bytes(
    image_bytes: bytes,
    jar_file: str | Path,
    *,
    mime_type: str = "image/tiff",
    java_executable: str = "java",
    timeout_seconds: int = 60,
) -> bytes:
    """Extrait un gabarit SourceAFIS sans conserver l'image brute."""
    _validate_image_bytes(image_bytes, mime_type)
    _validate_timeout(timeout_seconds)
    jar_path = _resolve_jar(jar_file)
    output = _run_java(
        [java_executable, "-jar", str(jar_path), "extract-stdin"],
        input_bytes=image_bytes,
        timeout_seconds=timeout_seconds,
    )
    if not 0 < len(output) <= MAX_TEMPLATE_BYTES:
        raise ValueError("INVALID_SOURCEAFIS_TEMPLATE")
    return output


def _validate_template_reference(reference: Mapping[str, object]) -> tuple[str, bytes] | None:
    if not isinstance(reference, Mapping):
        raise ValueError("INVALID_FINGERPRINT_REFERENCE")
    patient_id = reference.get("patient_id")
    status = reference.get("status")
    if not isinstance(patient_id, str) or not _IDENTIFIER.fullmatch(patient_id):
        raise ValueError("INVALID_FINGERPRINT_REFERENCE_ID")
    if status not in VALID_STATUSES:
        raise ValueError("INVALID_REFERENCE_STATUS")
    template_bytes = reference.get("template_bytes")
    if status == "deleted":
        if template_bytes is not None:
            raise ValueError("DELETED_REFERENCE_CONTAINS_TEMPLATE")
        return None
    if status != "active":
        return None
    # Le contrat E2 historique transmet la version et le format mais pas
    # toujours le nom redondant du moteur. Dans ce cas, SourceAFIS est déduit
    # du couple version/format validé ; une valeur explicite reste contrôlée.
    if reference.get("engine_name", ENGINE_NAME) != ENGINE_NAME:
        raise ValueError("TEMPLATE_ENGINE_MISMATCH")
    if reference.get("engine_version") != ENGINE_VERSION:
        raise ValueError("TEMPLATE_ENGINE_VERSION_MISMATCH")
    if reference.get("template_format") != TEMPLATE_FORMAT:
        raise ValueError("TEMPLATE_FORMAT_MISMATCH")
    if not isinstance(template_bytes, bytes) or not 0 < len(template_bytes) <= MAX_TEMPLATE_BYTES:
        raise ValueError("INVALID_SOURCEAFIS_TEMPLATE")
    return patient_id, template_bytes


def _build_match_payload(query_template: bytes, references: Sequence[tuple[str, bytes]]) -> bytes:
    if not isinstance(query_template, bytes) or not 0 < len(query_template) <= MAX_TEMPLATE_BYTES:
        raise ValueError("INVALID_SOURCEAFIS_TEMPLATE")
    if not 0 < len(references) <= MAX_REFERENCES:
        raise ValueError("INVALID_ACTIVE_REFERENCE_SET")
    chunks = [
        _MATCH_MAGIC,
        struct.pack(">I", len(references)),
        struct.pack(">I", len(query_template)),
        query_template,
    ]
    for patient_id, template_bytes in references:
        encoded_id = patient_id.encode("utf-8")
        chunks.extend(
            (
                struct.pack(">I", len(encoded_id)),
                encoded_id,
                struct.pack(">I", len(template_bytes)),
                template_bytes,
            )
        )
    payload = b"".join(chunks)
    if len(payload) > MAX_PROTOCOL_BYTES:
        raise ValueError("FINGERPRINT_PROTOCOL_TOO_LARGE")
    return payload


def match_fingerprint_templates(
    query_template_bytes: bytes,
    authorized_references: Sequence[Mapping[str, object]],
    jar_file: str | Path,
    *,
    query_engine_name: str = ENGINE_NAME,
    query_engine_version: str = ENGINE_VERSION,
    query_template_format: str = TEMPLATE_FORMAT,
    java_executable: str = "java",
    timeout_seconds: int = 60,
) -> tuple[FingerprintCandidate, ...]:
    """Compare des gabarits autorisés sans galerie persistante en clair.

    ``authorized_references`` doit provenir du registre serveur E2/E4. Les
    références actives sont sérialisées dans l'entrée standard d'un processus
    Java borné. Aucun gabarit, identifiant ou image n'est passé en argument de
    commande et aucun fichier temporaire n'est créé par cette fonction.
    """
    if query_engine_name != ENGINE_NAME:
        raise ValueError("TEMPLATE_ENGINE_MISMATCH")
    if query_engine_version != ENGINE_VERSION:
        raise ValueError("TEMPLATE_ENGINE_VERSION_MISMATCH")
    if query_template_format != TEMPLATE_FORMAT:
        raise ValueError("TEMPLATE_FORMAT_MISMATCH")
    if not isinstance(authorized_references, (tuple, list)):
        raise ValueError("INVALID_FINGERPRINT_REFERENCE_SET")
    # La requête reste contrôlée même si la galerie ne contient aucune
    # référence active : l'appelant ne doit pas pouvoir contourner la
    # validation en envoyant un gabarit vide ou surdimensionné.
    if not isinstance(query_template_bytes, bytes) or not 0 < len(query_template_bytes) <= MAX_TEMPLATE_BYTES:
        raise ValueError("INVALID_SOURCEAFIS_TEMPLATE")
    if len(authorized_references) > MAX_REFERENCES:
        raise ValueError("INVALID_FINGERPRINT_REFERENCE_SET")
    _validate_timeout(timeout_seconds)

    active: list[tuple[str, bytes]] = []
    seen_ids: set[str] = set()
    for reference in authorized_references:
        validated = _validate_template_reference(reference)
        patient_id = reference.get("patient_id") if isinstance(reference, Mapping) else None
        if not isinstance(patient_id, str) or patient_id in seen_ids:
            raise ValueError("INVALID_FINGERPRINT_REFERENCE_ID")
        seen_ids.add(patient_id)
        if validated is not None:
            active.append(validated)

    if not active:
        return ()
    payload = _build_match_payload(query_template_bytes, active)
    jar_path = _resolve_jar(jar_file)
    output = _run_java(
        [java_executable, "-jar", str(jar_path), "match-templates-stdin"],
        input_bytes=payload,
        timeout_seconds=timeout_seconds,
    )
    try:
        decoded = output.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ValueError("INVALID_SOURCEAFIS_ENCODING") from None
    ranking = parse_search_output(decoded)
    if {item.patient_id for item in ranking} != {item[0] for item in active}:
        raise ValueError("ACTIVE_REFERENCE_RESULT_MISMATCH")
    return ranking
