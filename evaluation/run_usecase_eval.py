"""Évaluation du cas d'usage (§5) — exécute le protocole sur données RÉELLES.

Expériences : visage seul / empreinte seule / fusion ; avec et sans BioHash ;
clé **légitime** / **mauvaise clé** / **clé compromise**. Métriques : FAR, FRR,
EER, rang-1, taux de rejet qualité. Sorties : ``docs/results/usecase_metrics.csv``
+ figures, avec **graine** et **taille de galerie**.

Prérequis (sinon la valeur reste « à mesurer », aucune donnée n'est inventée) :
- ``data/chimeric_manifest.json`` (via ``scripts/prepare_data.py``) ;
- images FVC2002 sous ``data/FVC2002/`` ;
- ``torch`` + ``facenet-pytorch`` pour l'extraction visage (FaceNet).

Usage (depuis la racine du dépôt) :
    python evaluation/run_usecase_eval.py --seed 42 --n-bits 256
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

_RESULTS = _ROOT / "docs" / "results"
_MANIFEST = _ROOT / "data" / "chimeric_manifest.json"

CSV_COLUMNS = [
    "experiment", "modality", "biohash", "key_scenario",
    "gallery_size", "seed", "n_bits", "EER", "rank1",
    "FAR_at_eer", "FRR_at_eer", "quality_reject_rate",
]


def _write_todo_scaffold(reason: str, seed: int, n_bits: int) -> None:
    """Écrit un CSV « à mesurer » (honnête) listant chaque expérience prévue."""
    _RESULTS.mkdir(parents=True, exist_ok=True)
    out = _RESULTS / "usecase_metrics.csv"
    rows = []
    for modality in ("face", "fingerprint", "fusion"):
        for biohash in ("off", "on"):
            scenarios = ("legit", "wrong_key", "compromised_key") if biohash == "on" else ("n/a",)
            for scenario in scenarios:
                rows.append({
                    "experiment": f"{modality}_{biohash}_{scenario}", "modality": modality,
                    "biohash": biohash, "key_scenario": scenario, "gallery_size": "à mesurer",
                    "seed": seed, "n_bits": n_bits, "EER": "à mesurer", "rank1": "à mesurer",
                    "FAR_at_eer": "à mesurer", "FRR_at_eer": "à mesurer",
                    "quality_reject_rate": "à mesurer",
                })
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[à mesurer] {reason}")
    print(f"[à mesurer] Scaffold écrit : {out} (toutes les métriques = « à mesurer »).")


def _extract_features(manifest: dict):
    """Extrait embeddings visage (FaceNet) et FingerCode, répartis enrôlement/requête.

    Renvoie un dict par modalité : {'enroll': {id:[vec]}, 'queries': [(id, vec)],
    'quality': (rejected, total)} ou lève si un prérequis manque.
    """
    import io

    from PIL import Image
    from sklearn.datasets import fetch_lfw_people

    # Visage : nécessite torch + facenet.
    from backend.app.biometrics.face import FaceEngine
    from backend.app.biometrics.fingerprint import (
        FingerprintError,
        deserialize_fingercode,
        extract_fingercode,
    )

    engine = FaceEngine()
    # Réutilise le même min_faces que prepare_data : sinon les face_image_indices
    # du manifeste pointeraient vers un LFW de taille/ordre différents.
    min_faces = int(manifest.get("min_faces", 3))
    lfw = fetch_lfw_people(min_faces_per_person=min_faces, resize=0.5)

    face = {"enroll": {}, "queries": [], "quality": [0, 0]}
    finger = {"enroll": {}, "queries": [], "quality": [0, 0]}

    for ident in manifest["identities"]:
        cid = ident["chimeric_id"]
        n_enroll = ident.get("enroll_count", 2)

        # --- Visage (LFW) ---
        face_tmpls = []
        for idx in ident["face_image_indices"]:
            img = (lfw.images[idx] * 255).astype("uint8")
            buf = io.BytesIO()
            Image.fromarray(img).convert("RGB").save(buf, format="PNG")
            face["quality"][1] += 1
            try:
                t = engine.extract_template(buf.getvalue(), "image/png")
                from backend.app.biometrics.face import deserialize_template
                face_tmpls.append(deserialize_template(t.template_bytes).numpy().astype("float32"))
            except Exception:  # noqa: BLE001 - visage non détecté = rejet qualité
                face["quality"][0] += 1
        if len(face_tmpls) >= n_enroll + 1:
            face["enroll"][cid] = face_tmpls[:n_enroll]
            for q in face_tmpls[n_enroll:]:
                face["queries"].append((cid, q))

        # --- Empreinte (FVC2002) ---
        finger_tmpls = []
        for path in ident["finger_images"]:
            finger["quality"][1] += 1
            try:
                data = (_ROOT / path).read_bytes()
                mime = "image/png" if path.lower().endswith(".png") else "image/bmp"
                t = extract_fingercode(data, mime)
                finger_tmpls.append(deserialize_fingercode(t.template_bytes))
            except (FingerprintError, OSError):
                finger["quality"][0] += 1
        if len(finger_tmpls) >= n_enroll + 1:
            finger["enroll"][cid] = finger_tmpls[:n_enroll]
            for q in finger_tmpls[n_enroll:]:
                finger["queries"].append((cid, q))

    return {"face": face, "fingerprint": finger}


def _run(seed: int, n_bits: int) -> int:
    import numpy as np

    from evaluation.usecase.experiment import (
        fuse_scored,
        genuine_impostor_rank1,
        make_biohash_projector,
        score_queries,
    )
    from evaluation.usecase.metrics import (
        far_frr_curve,
        quality_reject_rate,
        rank1_rate,
    )

    if not _MANIFEST.exists():
        _write_todo_scaffold("Manifeste absent (lancer scripts/prepare_data.py).", seed, n_bits)
        return 2
    manifest = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    if not manifest.get("identities"):
        _write_todo_scaffold("Manifeste sans identités (LFW/FVC2002 manquants).", seed, n_bits)
        return 2

    try:
        feats = _extract_features(manifest)
    except Exception as exc:  # noqa: BLE001 - torch/FVC absents, etc.
        _write_todo_scaffold(f"Extraction impossible : {exc}", seed, n_bits)
        return 2

    rng_key = np.random.default_rng(seed).bytes
    legit = rng_key(32)
    wrong = np.random.default_rng(seed + 1).bytes(32)
    dims = {"face": 512, "fingerprint": 640}
    gallery_size = len(feats["face"]["enroll"]) or len(feats["fingerprint"]["enroll"])

    rows = []
    scored_cache = {}

    def add_row(experiment, modality, biohash, scenario, genuine, impostor, hits, quality):
        m = far_frr_curve(genuine, impostor) if len(genuine) and len(impostor) else None
        rows.append({
            "experiment": experiment, "modality": modality, "biohash": biohash,
            "key_scenario": scenario, "gallery_size": gallery_size, "seed": seed, "n_bits": n_bits,
            "EER": round(m.eer, 4) if m else "à mesurer",
            "rank1": round(rank1_rate(hits), 4),
            "FAR_at_eer": round(float(m.far[np.argmin(np.abs(m.far - m.frr))]), 4) if m else "à mesurer",
            "FRR_at_eer": round(float(m.frr[np.argmin(np.abs(m.far - m.frr))]), 4) if m else "à mesurer",
            "quality_reject_rate": round(quality_reject_rate(quality[0], quality[1]), 4),
        })

    for modality in ("face", "fingerprint"):
        data = feats[modality]
        if not data["enroll"]:
            continue
        # Sans BioHash (cosinus brut).
        scored = score_queries(data["enroll"], data["queries"])
        scored_cache[(modality, "off", "legit")] = scored
        g, i, h = genuine_impostor_rank1(scored)
        add_row(f"{modality}_off", modality, "off", "n/a", g, i, h, data["quality"])
        # Avec BioHash, 3 scénarios de clé.
        for scenario, qkey in (("legit", legit), ("wrong_key", wrong), ("compromised_key", legit)):
            pg = make_biohash_projector(legit, modality=modality, input_dim=dims[modality], n_bits=n_bits)
            pq = make_biohash_projector(qkey, modality=modality, input_dim=dims[modality], n_bits=n_bits)
            scored = score_queries(data["enroll"], data["queries"], project_query=pq, project_gallery=pg, n_bits=n_bits)
            scored_cache[(modality, "on", scenario)] = scored
            g, i, h = genuine_impostor_rank1(scored)
            add_row(f"{modality}_on_{scenario}", modality, "on", scenario, g, i, h, data["quality"])

    # Fusion (sur les requêtes appariées des deux modalités), BioHash légitime.
    key = ("face", "on", "legit")
    if key in scored_cache and ("fingerprint", "on", "legit") in scored_cache:
        try:
            fused = fuse_scored(scored_cache[key], scored_cache[("fingerprint", "on", "legit")], face_weight=0.5)
            g, i, h = genuine_impostor_rank1(fused)
            total_q = (feats["face"]["quality"][1] + feats["fingerprint"]["quality"][1])
            total_r = (feats["face"]["quality"][0] + feats["fingerprint"]["quality"][0])
            add_row("fusion_on_legit", "fusion", "on", "legit", g, i, h, (total_r, total_q))
        except ValueError as exc:
            print(f"[fusion] non appariable : {exc}", file=sys.stderr)

    _RESULTS.mkdir(parents=True, exist_ok=True)
    out = _RESULTS / "usecase_metrics.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Métriques écrites : {out} (graine={seed}, galerie={gallery_size}, n_bits={n_bits}).")
    _maybe_plot(rows)
    return 0


def _maybe_plot(rows: list[dict]) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        return
    measured = [r for r in rows if isinstance(r["EER"], (int, float))]
    if not measured:
        return
    labels = [r["experiment"] for r in measured]
    eers = [r["EER"] for r in measured]
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(labels, eers, color="#38bdf8")
    ax.set_ylabel("EER")
    ax.set_title("EER par expérience (données réelles)")
    plt.xticks(rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(_RESULTS / "eer_by_experiment.png", dpi=120)
    print(f"Figure écrite : {_RESULTS / 'eer_by_experiment.png'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Évaluation du cas d'usage (données réelles).")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-bits", type=int, default=256)
    args = parser.parse_args()
    return _run(args.seed, args.n_bits)


if __name__ == "__main__":
    raise SystemExit(main())
