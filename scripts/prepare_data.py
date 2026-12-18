"""Préparation des données RÉELLES d'évaluation (§5) — ne fabrique AUCUNE donnée.

Construit un **manifeste d'identités chimériques** : à chaque identité on associe
le **visage d'une personne LFW** et un **doigt FVC2002** de la même étiquette
chimérique (clairement marquée « chimeric » partout). Aucune image n'est copiée
dans Git ; le manifeste ne contient que des chemins/indices et des étiquettes.

Sources et licences (à vérifier/annoter dans le rapport) :
- **LFW** (Labeled Faces in the Wild) : téléchargeable automatiquement via
  ``sklearn.datasets.fetch_lfw_people`` (usage recherche ; attribution LFW).
- **FVC2002 DB1/DB2** : **non téléchargeable automatiquement**. Placer les images
  sous ``data/FVC2002/DB1/`` et ``data/FVC2002/DB2/`` (voir ``data/README.md``).
  Conditions d'usage FVC2002 à respecter (compétition académique).
- **Yale Faces** : uniquement comme **test rapide**, pas l'évaluation principale.

Usage (depuis la racine du dépôt) :
    python scripts/prepare_data.py --faces 100 --seed 42

Sortie : ``data/chimeric_manifest.json`` (ignoré par Git). Le script **annonce**
précisément ce qui manque (FVC2002, LFW) au lieu d'inventer des données.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_DATA = _ROOT / "data"
_FVC = _DATA / "FVC2002"


def _list_fvc_fingers() -> dict[str, list[str]]:
    """Recense les empreintes FVC2002 présentes localement (sans les copier)."""
    fingers: dict[str, list[str]] = {}
    if not _FVC.exists():
        return fingers
    for db in ("DB1", "DB2"):
        db_dir = _FVC / db
        if not db_dir.exists():
            continue
        # FVC : fichiers nommés <finger>_<impression>.tif (ex. 101_1.tif).
        for img in sorted(db_dir.glob("*.*")):
            if img.suffix.lower() not in {".tif", ".tiff", ".bmp", ".png"}:
                continue
            finger = f"{db}_{img.stem.split('_')[0]}"
            fingers.setdefault(finger, []).append(str(img.relative_to(_ROOT)))
    return fingers


def _load_lfw(min_faces: int):
    try:
        from sklearn.datasets import fetch_lfw_people
    except Exception as exc:  # noqa: BLE001
        print(f"[LFW] scikit-learn indisponible : {exc}", file=sys.stderr)
        return None
    print("[LFW] Téléchargement/chargement LFW via scikit-learn (peut être long la 1re fois)…")
    lfw = fetch_lfw_people(min_faces_per_person=min_faces, resize=1.0)
    return lfw


def build_manifest(n_faces: int, seed: int, min_faces: int) -> dict:
    import numpy as np
    rng = np.random.default_rng(seed)

    fingers = {k: v for k, v in _list_fvc_fingers().items() if len(v) >= 3}
    lfw = _load_lfw(min_faces) if fingers else None

    notes: list[str] = []
    if fingers and lfw is None:
        notes.append("LFW absent : installer scikit-learn et relancer (données visage réelles).")
    if not fingers:
        notes.append(
            "FVC2002 absent : placer DB1/DB2 sous data/FVC2002/ (voir data/README.md). "
            "Aucune empreinte n'est fabriquée."
        )

    identities: list[dict] = []
    if lfw is not None and fingers:
        persons = list(range(len(lfw.target_names)))
        finger_ids = list(fingers)
        rng.shuffle(persons)
        rng.shuffle(finger_ids)
        pairs = min(n_faces, len(persons), len(finger_ids))
        # Indices d'images LFW par personne.
        by_person: dict[int, list[int]] = {}
        for idx, label in enumerate(lfw.target):
            by_person.setdefault(int(label), []).append(idx)
        for k in range(pairs):
            p = persons[k]
            face_imgs = by_person.get(p, [])
            if len(face_imgs) < 3:
                continue
            cid = f"CHIM_{k:03d}"
            identities.append({
                "chimeric_id": cid,
                "label": "chimeric",
                "face_person": lfw.target_names[p],
                "face_image_indices": [int(i) for i in face_imgs],
                "finger_id": finger_ids[k],
                "finger_images": fingers[finger_ids[k]],
                "enroll_count": 2,  # 2 captures enrôlées, le reste en requêtes (§5)
            })

    manifest = {
        "schema": "biomedid-chimeric-v1",
        "seed": seed,
        "min_faces": min_faces,          # réutilisé tel quel par run_usecase_eval (indices LFW cohérents)
        "note": "Identités CHIMÉRIQUES (visage LFW + doigt FVC2002), étiquetées 'chimeric'. "
                "Données réelles ; aucun score ni image fabriqués.",
        "gallery_size_target": n_faces,
        "non_enrolled_target": 30,       # ~30 personnes non enrôlées -> cas « non concluant »
        "identities": identities,
        "missing": notes,
    }
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Préparer les identités chimériques (données réelles).")
    parser.add_argument("--faces", type=int, default=100, help="nombre cible d'identités chimériques")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-faces", type=int, default=3, help="min d'images LFW par personne")
    args = parser.parse_args()

    manifest = build_manifest(args.faces, args.seed, args.min_faces)
    _DATA.mkdir(exist_ok=True)
    out = _DATA / "chimeric_manifest.json"
    if not manifest["identities"]:
        print("Aucune paire exploitable. Manifeste existant conservé.", *manifest["missing"], sep="\n")
        return 2
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nManifeste écrit : {out} (ignoré par Git)")
    print(f"Identités chimériques construites : {len(manifest['identities'])} / cible {args.faces}")
    if manifest["missing"]:
        print("\nÀ COMPLÉTER (aucune donnée inventée) :")
        for m in manifest["missing"]:
            print(f"  - {m}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
