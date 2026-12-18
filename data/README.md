# Données d'évaluation — où déposer les fichiers

> **Aucune donnée biométrique n'est versionnée dans Git.** Ce dossier est ignoré
> (`.gitignore`), sauf ce `README.md`. Ne commitez **jamais** d'images LFW/FVC,
> ni le manifeste généré. On n'invente aucune donnée (cahier des charges §5, §7).

L'évaluation (§5) utilise des **identités chimériques** = visage **LFW** +
empreinte **FVC2002**, chacune clairement étiquetée `chimeric`.

## 1. LFW (visages) — téléchargement automatique

Récupéré automatiquement par `scripts/prepare_data.py` via
`sklearn.datasets.fetch_lfw_people` (cache dans `~/scikit_learn_data`).

- Source : Labeled Faces in the Wild, University of Massachusetts.
- Usage : **recherche**. Citer/attribuer LFW dans le rapport.
- Rien à déposer ici manuellement.

## 2. FVC2002 DB1/DB2 (empreintes) — dépôt manuel

**Non téléchargeable automatiquement.** Après avoir obtenu l'accès FVC2002
(Fingerprint Verification Competition 2002), placez les images ainsi :

```
data/FVC2002/DB1/101_1.tif   (doigt 101, impression 1)
data/FVC2002/DB1/101_2.tif
data/FVC2002/DB2/101_1.tif
...
```

- Nommage attendu : `<doigt>_<impression>.<ext>` (`.tif`, `.bmp` ou `.png`).
- Source / conditions : FVC2002 (Biometric System Lab, Université de Bologne).
  **Respecter les conditions d'usage académiques** ; les noter dans le rapport.

## 3. Yale Faces — test rapide uniquement

Facultatif, **jamais** l'évaluation principale : simple vérification visuelle du
pipeline. Déposez sous `data/Yale/` si vous l'utilisez.

## 4. Construire le manifeste puis évaluer

```bash
# 1) construit data/chimeric_manifest.json (annonce ce qui manque, sans rien inventer)
python scripts/prepare_data.py --faces 100 --seed 42

# 2) extrait les features, lance les expériences, écrit docs/results/
python evaluation/run_usecase_eval.py --seed 42 --n-bits 256
```

L'étape 2 nécessite en plus `torch` + `facenet-pytorch` (extraction visage
FaceNet). Sans eux, le script écrit un **scaffold « à mesurer »** et explique ce
qui manque, sans produire de chiffre inventé.

## Protocole (rappel §5)

- 2 captures/identité pour l'enrôlement, le reste en requêtes.
- ~30 personnes **non enrôlées** → cas « non concluant ».
- Impostors croisés (visage X / empreinte Y) → cas « désaccord ».
- Mode dégradé + requêtes dégradées (flou/bruit, étiquetées).
- Graine et taille de galerie reportées dans `docs/results/usecase_metrics.csv`.
