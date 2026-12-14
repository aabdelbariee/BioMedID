"""Évaluation open-set 1:N SourceAFIS sur un jeu FVC autorisé.

Ce script est réservé à l'évaluation expérimentale locale. Il ne fait pas
partie du chemin applicatif : la galerie temporaire créée par ``enroll`` est
supprimée à la fin de la collecte. Aucun dataset, gabarit ou résultat n'est
fourni dans le dépôt.

Les partitions et les constantes reprennent le protocole de la livraison de
décembre. Le seuil est choisi sur la validation uniquement, puis appliqué au
test sans réajustement.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess  # nosec B404
import tempfile
from dataclasses import dataclass
from pathlib import Path

ENROLLED_IDS = tuple(str(number) for number in range(101, 107))
VALIDATION_UNKNOWN_IDS = ("107", "108")
TEST_UNKNOWN_IDS = ("109", "110")
VALIDATION_CAPTURES = (2, 3, 4)
TEST_CAPTURES = (5, 6, 7, 8)


@dataclass(frozen=True)
class SearchRecord:
    split_name: str
    kind: str
    finger_id: str
    image_name: str
    best_id: str
    best_score: float
    runner_up_id: str
    runner_up_score: float
    margin: float
    correct_rank_1: bool
    ranking: tuple[tuple[str, float], ...]


def run_java(jar_path: Path, *arguments: object, timeout: int = 120) -> str:
    """Exécute uniquement le pont de recherche expérimental.

    Les messages Java complets peuvent contenir des chemins locaux ou des
    détails de données ; ils ne sont donc jamais réémis dans l'exception.
    """
    command = ["java", "-jar", str(jar_path), *(str(value) for value in arguments)]
    try:
        completed = subprocess.run(  # nosec B603
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("SOURCEAFIS_EVAL_TIMEOUT") from None
    except OSError:
        raise RuntimeError("SOURCEAFIS_EVAL_LAUNCH_FAILED") from None
    if completed.returncode != 0:
        raise RuntimeError(f"SOURCEAFIS_EVAL_EXIT_{completed.returncode}")
    return completed.stdout


def parse_ranking(stdout: str) -> tuple[tuple[str, float], ...]:
    """Valide le classement complet de la galerie enrôlée."""
    ranking: list[tuple[str, float]] = []
    for line in stdout.splitlines():
        if not line.startswith("RANK_"):
            continue
        _, _, rank_payload = line.partition("=")
        identifier, delimiter, raw_score = rank_payload.partition(";SCORE=")
        if not delimiter or identifier not in ENROLLED_IDS:
            raise ValueError("INVALID_FINGERPRINT_EVALUATION_RANKING")
        score = float(raw_score)
        if not math.isfinite(score) or score < 0:
            raise ValueError("INVALID_FINGERPRINT_EVALUATION_SCORE")
        ranking.append((identifier, score))
    if len(ranking) != len(ENROLLED_IDS) or len({item[0] for item in ranking}) != len(ENROLLED_IDS):
        raise ValueError("INCOMPLETE_FINGERPRINT_EVALUATION_RANKING")
    if ranking != sorted(ranking, key=lambda item: (-item[1], item[0])):
        raise ValueError("UNSORTED_FINGERPRINT_EVALUATION_RANKING")
    return tuple(ranking)


def collect_records(
    dataset_root: Path,
    jar_path: Path,
    gallery_root: Path,
) -> tuple[list[SearchRecord], list[SearchRecord]]:
    validation_records: list[SearchRecord] = []
    test_records: list[SearchRecord] = []
    splits = (
        ("validation", ENROLLED_IDS, VALIDATION_CAPTURES, "known", validation_records),
        ("validation", VALIDATION_UNKNOWN_IDS, VALIDATION_CAPTURES, "unknown", validation_records),
        ("test", ENROLLED_IDS, TEST_CAPTURES, "known", test_records),
        ("test", TEST_UNKNOWN_IDS, TEST_CAPTURES, "unknown", test_records),
    )
    for split_name, identifiers, captures, kind, destination in splits:
        for finger_id in identifiers:
            for capture in captures:
                image_name = f"{finger_id}_{capture}.tif"
                image_path = dataset_root / finger_id / image_name
                stdout = run_java(jar_path, "search", gallery_root, image_path)
                ranking = parse_ranking(stdout)
                best_id, best_score = ranking[0]
                runner_up_id, runner_up_score = ranking[1]
                destination.append(
                    SearchRecord(
                        split_name=split_name,
                        kind=kind,
                        finger_id=finger_id,
                        image_name=image_name,
                        best_id=best_id,
                        best_score=best_score,
                        runner_up_id=runner_up_id,
                        runner_up_score=runner_up_score,
                        margin=best_score - runner_up_score,
                        correct_rank_1=kind == "known" and best_id == finger_id,
                        ranking=ranking,
                    )
                )
    return validation_records, test_records


def _rate(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def calculate_metrics(records: list[SearchRecord], threshold: float) -> dict[str, object]:
    known = [item for item in records if item.kind == "known"]
    unknown = [item for item in records if item.kind == "unknown"]
    correct_acceptances = sum(item.correct_rank_1 and item.best_score >= threshold for item in known)
    false_known_acceptances = sum(not item.correct_rank_1 and item.best_score >= threshold for item in known)
    rejected_known = sum(item.best_score < threshold for item in known)
    false_unknown_acceptances = sum(item.best_score >= threshold for item in unknown)
    correct_unknown_rejections = len(unknown) - false_unknown_acceptances
    known_acceptance_rate = _rate(correct_acceptances, len(known))
    unknown_rejection_rate = _rate(correct_unknown_rejections, len(unknown))
    return {
        "known_queries": len(known),
        "unknown_queries": len(unknown),
        "rank1_correct": sum(item.correct_rank_1 for item in known),
        "rank1_rate": _rate(sum(item.correct_rank_1 for item in known), len(known)),
        "correct_known_acceptances": correct_acceptances,
        "known_rejected": rejected_known,
        "known_accepted_wrong": false_known_acceptances,
        "unknown_false_acceptances": false_unknown_acceptances,
        "unknown_correct_rejections": correct_unknown_rejections,
        "fnir": 1.0 - known_acceptance_rate,
        "fpir": _rate(false_unknown_acceptances, len(unknown)),
        "balanced_accuracy": 0.5 * (known_acceptance_rate + unknown_rejection_rate),
    }


def choose_threshold(records: list[SearchRecord]) -> tuple[float, dict[str, object]]:
    """Choisit un seuil sur la partition de validation exclusivement."""
    ordered_scores = sorted({item.best_score for item in records})
    if not ordered_scores:
        raise ValueError("EMPTY_FINGERPRINT_VALIDATION")
    candidate_thresholds = [max(0.0, ordered_scores[0] - 1.0)]
    candidate_thresholds.extend(
        0.5 * (left + right) for left, right in zip(ordered_scores, ordered_scores[1:])
    )
    candidate_thresholds.append(ordered_scores[-1] + 1.0)
    options = [(threshold, calculate_metrics(records, threshold)) for threshold in candidate_thresholds]
    best_key = max(
        (metrics["balanced_accuracy"], -metrics["fpir"], -metrics["fnir"])
        for _, metrics in options
    )
    optimal = [
        threshold
        for threshold, metrics in options
        if (metrics["balanced_accuracy"], -metrics["fpir"], -metrics["fnir"]) == best_key
    ]
    threshold = optimal[len(optimal) // 2]
    return threshold, calculate_metrics(records, threshold)


def export_results(
    destination: Path,
    validation: list[SearchRecord],
    test: list[SearchRecord],
    threshold: float,
) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    all_records = [*validation, *test]
    fields = [
        "partition", "label", "finger_id", "image_name", "best_id", "best_score",
        "runner_up_id", "runner_up_score", "margin", "rank1_correct", "decision",
        "correct_decision",
    ]
    with (destination / "fingerprint_decisions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in all_records:
            accepted = record.best_score >= threshold
            writer.writerow(
                {
                    "partition": record.split_name,
                    "label": record.kind,
                    "finger_id": record.finger_id,
                    "image_name": record.image_name,
                    "best_id": record.best_id,
                    "best_score": f"{record.best_score:.6f}",
                    "runner_up_id": record.runner_up_id,
                    "runner_up_score": f"{record.runner_up_score:.6f}",
                    "margin": f"{record.margin:.6f}",
                    "rank1_correct": record.correct_rank_1,
                    "decision": "candidate" if accepted else "inconclusive",
                    "correct_decision": (
                        record.correct_rank_1 and accepted
                        if record.kind == "known"
                        else not accepted
                    ),
                }
            )
    with (destination / "fingerprint_rankings.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["partition", "label", "finger_id", "image_name", "rank", "candidate_id", "raw_score"])
        for record in all_records:
            for index, (candidate_id, score) in enumerate(record.ranking, start=1):
                writer.writerow(
                    [
                        record.split_name,
                        record.kind,
                        record.finger_id,
                        record.image_name,
                        index,
                        candidate_id,
                        f"{score:.6f}",
                    ]
                )
    report = {
        "method": "open-set 1:N fingerprint identification; SourceAFIS raw scores; threshold selected on validation only",
        "dataset": "FVC2002 DB1_B, 10 finger identifiers x 8 impressions = 80 images",
        "gallery": {"identifiers": list(ENROLLED_IDS), "capture": 1, "size": len(ENROLLED_IDS)},
        "validation": {
            "known": "101-106, captures 2-4",
            "unknown": "107-108, captures 2-4",
            "metrics": calculate_metrics(validation, threshold),
        },
        "test": {
            "known": "101-106, captures 5-8",
            "unknown": "109-110, captures 5-8",
            "metrics": calculate_metrics(test, threshold),
        },
        "fingerprint_threshold": threshold,
        "decision_rule": "accept top-1 candidate if raw SourceAFIS score >= fingerprint_threshold; otherwise inconclusive",
        "limitations": [
            "Only six enrolled fingers and two distinct unknown fingers in the final test.",
            "Validation and test are separate impressions of the same enrolled fingers (not independent subjects).",
            "No margin threshold calibrated for fingerprints; top-1 raw-score threshold only.",
            "No clinical validity, no population-level reliability guarantee.",
            "Do not merge these scores with facial scores without modality-specific calibration.",
        ],
    }
    (destination / "fingerprint_metrics.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with (destination / "fingerprint_metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "partition", "known_queries", "unknown_queries", "rank1_rate", "fpir", "fnir",
            "balanced_accuracy", "threshold",
        ])
        for split_name, records in (("validation", validation), ("test", test)):
            metrics = calculate_metrics(records, threshold)
            writer.writerow(
                [
                    split_name,
                    metrics["known_queries"],
                    metrics["unknown_queries"],
                    f"{metrics['rank1_rate']:.6f}",
                    f"{metrics['fpir']:.6f}",
                    f"{metrics['fnir']:.6f}",
                    f"{metrics['balanced_accuracy']:.6f}",
                    f"{threshold:.6f}",
                ]
            )


def validate_dataset(dataset_root: Path) -> None:
    missing = [
        str(dataset_root / finger_id / f"{finger_id}_{capture}.tif")
        for finger_id in (*ENROLLED_IDS, *VALIDATION_UNKNOWN_IDS, *TEST_UNKNOWN_IDS)
        for capture in range(1, 9)
        if not (dataset_root / finger_id / f"{finger_id}_{capture}.tif").is_file()
    ]
    if missing:
        raise FileNotFoundError("FINGERPRINT_DATASET_INCOMPLETE")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Audit SourceAFIS 1:N sur 80 empreintes autorisées")
    parser.add_argument("--dataset", type=Path, default=root / "data_fingerprint" / "fingerprint")
    parser.add_argument("--jar", type=Path, default=root / "fingerprint-engine" / "target" / "fingerprint-engine-0.1.0.jar")
    parser.add_argument("--output", type=Path, default=root / "evaluation" / "results" / "fingerprint")
    arguments = parser.parse_args()
    dataset_root = arguments.dataset.resolve()
    jar_path = arguments.jar.resolve()
    if not jar_path.is_file():
        parser.error(f"JAR introuvable : {jar_path}")
    validate_dataset(dataset_root)

    # Les fichiers copiés ici sont uniquement les six références nécessaires
    # à la galerie expérimentale et disparaissent avec le répertoire temporaire.
    with tempfile.TemporaryDirectory(prefix="biomedid_fingerprint_eval_") as temporary:
        temporary_root = Path(temporary)
        subset_root = temporary_root / "dataset"
        gallery_root = temporary_root / "gallery"
        for finger_id in ENROLLED_IDS:
            subject_root = subset_root / finger_id
            subject_root.mkdir(parents=True)
            shutil.copyfile(
                dataset_root / finger_id / f"{finger_id}_1.tif",
                subject_root / f"{finger_id}_1.tif",
            )
        stdout = run_java(jar_path, "enroll", subset_root, gallery_root)
        if "GALLERY_SIZE=6" not in stdout:
            raise RuntimeError("INVALID_FINGERPRINT_EVALUATION_GALLERY")
        validation, test = collect_records(dataset_root, jar_path, gallery_root)

    threshold, validation_metrics = choose_threshold(validation)
    test_metrics = calculate_metrics(test, threshold)
    output_root = arguments.output.resolve()
    export_results(output_root, validation, test, threshold)
    print(f"THRESHOLD={threshold:.6f}")
    for name, metrics in (("VALIDATION", validation_metrics), ("TEST", test_metrics)):
        print(
            f"{name}: connus={metrics['known_queries']}, inconnus={metrics['unknown_queries']}, "
            f"rang1={metrics['rank1_rate']:.2%}, FPIR={metrics['fpir']:.2%}, FNIR={metrics['fnir']:.2%}"
        )
    print(f"RESULTS={output_root}")
    print("NOTE=évaluation exploratoire, aucune validation clinique")


if __name__ == "__main__":
    main()
