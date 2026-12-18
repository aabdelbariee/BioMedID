"""Protocole d'expériences 1:N (§5) : visage seul / empreinte seule / fusion,
avec et sans BioHash, clé légitime / mauvaise clé / clé compromise.

Opère sur des **vecteurs de features déjà extraits** (embedding visage 512-d ou
FingerCode 640-d), fournis par :mod:`evaluation.run_usecase_eval` à partir des
vraies données (LFW + FVC2002) ou, pour les tests unitaires, de petits vecteurs
**synthétiques étiquetés**. On ne fabrique jamais de score : les scores viennent
des comparaisons réelles entre vecteurs.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np

from backend.app.biohash.core import BioHashProjector, hamming_similarity

Vector = np.ndarray
Projector = Callable[[Vector], bytes] | None


def cosine(a: Vector, b: Vector) -> float:
    a = np.asarray(a, dtype=float).reshape(-1)
    b = np.asarray(b, dtype=float).reshape(-1)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / denom) if denom > 0 else 0.0


def make_biohash_projector(key: bytes, *, modality: str, input_dim: int, n_bits: int) -> Callable[[Vector], bytes]:
    proj = BioHashProjector.from_key(key, modality=modality, input_dim=input_dim, n_bits=n_bits)
    return proj.project


def _score(query: Vector, gallery_vec: Vector, *,
           project_query: Projector, project_gallery: Projector, n_bits: int) -> float:
    """Score de similarité : cosinus (brut) ou Hamming (espace BioHash)."""
    if project_query is None or project_gallery is None:
        return cosine(query, gallery_vec)
    return hamming_similarity(project_query(query), project_gallery(gallery_vec), n_bits=n_bits)


def score_queries(
    enroll: dict[str, list[Vector]],
    queries: list[tuple[str, Vector]],
    *,
    project_query: Projector = None,
    project_gallery: Projector = None,
    n_bits: int = 256,
) -> list[tuple[str, dict[str, float]]]:
    """Pour chaque requête, score vs chaque identité de la galerie.

    Le score d'une identité = **meilleur** score parmi ses gabarits d'enrôlement.
    ``project_query != project_gallery`` modélise la **mauvaise clé** (codes
    incomparables).
    """
    scored: list[tuple[str, dict[str, float]]] = []
    for true_id, qvec in queries:
        per_id: dict[str, float] = {}
        for gid, templates in enroll.items():
            per_id[gid] = max(
                _score(qvec, t, project_query=project_query, project_gallery=project_gallery, n_bits=n_bits)
                for t in templates
            )
        scored.append((true_id, per_id))
    return scored


def genuine_impostor_rank1(scored: list[tuple[str, dict[str, float]]]):
    """Extrait (genuine, impostor, rank1_hits) d'un ensemble de requêtes scorées.

    Les requêtes dont l'identité n'est **pas** dans la galerie (personnes non
    enrôlées) ne produisent pas de score genuine ; elles servent aux impostors et
    au cas « non concluant ».
    """
    genuine: list[float] = []
    impostor: list[float] = []
    rank1_hits: list[bool] = []
    for true_id, per_id in scored:
        for gid, score in per_id.items():
            if gid == true_id:
                genuine.append(score)
            else:
                impostor.append(score)
        if true_id in per_id:  # requête d'un sujet enrôlé : évaluer le rang-1
            best = max(per_id, key=per_id.get)
            rank1_hits.append(best == true_id)
    return np.array(genuine), np.array(impostor), rank1_hits


def fuse_scored(
    scored_face: list[tuple[str, dict[str, float]]],
    scored_finger: list[tuple[str, dict[str, float]]],
    *, face_weight: float = 0.5,
) -> list[tuple[str, dict[str, float]]]:
    """Fusion au niveau des scores (somme pondérée) sur les identités communes.

    Les deux listes doivent être **alignées par requête** (même sujet, même ordre).
    """
    if len(scored_face) != len(scored_finger):
        raise ValueError("Listes de scores non alignées (visage vs empreinte)")
    fused: list[tuple[str, dict[str, float]]] = []
    fw, gw = face_weight, 1.0 - face_weight
    for (tid_f, face), (tid_g, finger) in zip(scored_face, scored_finger, strict=True):
        if tid_f != tid_g:
            raise ValueError("Requêtes non appariées entre modalités")
        common = set(face) & set(finger)
        fused.append((tid_f, {gid: fw * face[gid] + gw * finger[gid] for gid in common}))
    return fused
