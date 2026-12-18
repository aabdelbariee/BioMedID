# BioMedID — identification biométrique d'urgence (un seul hôpital)

Prototype académique (ENSET Mohammedia). **Cas d'usage** : un patient arrive aux
urgences **inconscient et sans papiers** ; pour accélérer l'accès à ses **alertes
vitales**, l'hôpital le rapproche — **sans jamais y conditionner les soins** — des
**patients déjà enrôlés volontairement du même hôpital**, par une recherche
biométrique **1:N** (visage + empreinte).

Le système ne « reconnaît » jamais de façon certaine : il renvoie toujours une
proposition **non confirmée** parmi quatre issues — *candidat non confirmé*,
*non concluant*, *désaccord*, *ambigu*. La **décision** revient au **médecin**,
distinct de l'agent qui réalise la **capture**.

> Rapport complet : **`docs/rapport.md`** (et `docs/rapport.pdf`). Journal du
> portage : **`docs/CHANGELOG_USECASE.md`**. Données fictives / simulation.

## Points clés

- **BioHash révocable** : les gabarits bruts ne sont **jamais stockés** ; on
  conserve une projection aléatoire binarisée dérivée d'une **clé propre à
  l'hôpital** (hors base et hors code), **chiffrée** AES-256-GCM. Un BioHash
  d'une clé n'est **pas comparable** à celui d'une autre.
- **Séparation des pouvoirs** : le compte qui **autorise** (médecin) ≠ le compte
  qui **capture** (agent). Autorisation liée au dossier/agent/hôpital/finalité,
  **expiration 10 min**, **usage unique**, **consommée atomiquement** à la
  première recherche réellement exécutée.
- **Mode dégradé** si une modalité manque (seuil plus strict, raison notée).
- **Alternative non biométrique** toujours disponible : identité temporaire +
  saisie manuelle par le médecin.

## Architecture

```
frontend/ (une page par rôle)  →  backend/app/api (FastAPI)
backend/app/
  security/    E2 : auth Argon2id + MFA TOTP, RBAC, anti-rejeu, audit chaîné, crypto
  biohash/     projection (clé hôpital) + comparaison Hamming + chiffrement
  biometrics/  face.py (FaceNet), fingerprint.py (FingerCode/Gabor)
  enrollment/  consentement, qualité, BioHash, pseudonyme
  emergency/   parcours d'urgence complet (ouverture → autorisation → capture → 1:N → fusion → résumé)
  fusion/      E3 : décision score-level (toujours « non confirmé »)
  db/          SQLite (SQLAlchemy) : BioHash chiffrés, jamais de brut
```

## Installation

```bash
python -m pip install -r requirements-e2.txt   # sécurité + API
python -m pip install -r requirements-e1.txt   # empreinte (numpy/scipy/scikit-image)
# Visage (optionnel) : torch + facenet-pytorch (non requis pour le parcours empreinte)
```

## Secrets (jamais dans Git)

Copier `.env.example` en `.env` et générer des secrets réels :

```bash
python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
# APP_MASTER_KEY, AUDIT_HMAC_KEY, SESSION_SECRET, BIOHASH_HOSPITAL_KEY
```

Comptes de démo locaux (affichés une fois, écrits dans `secrets/`, ignoré) :

```bash
python scripts/seed_demo_staff.py
```

## Lancer

```bash
# Backend + frontend (http://127.0.0.1:8000)
python -m uvicorn backend.app.api.main:build_default_app --factory --reload

# Tests (hors visage : 283 verts)
python -m pytest backend/tests -q

# Couverture ciblée (objectif >= 85 % : security/, emergency/, biohash/)
python -m pytest backend/tests --cov=backend/app/security --cov=backend/app/emergency \
  --cov=backend/app/biohash --cov-report=term-missing

# Qualité
python -m ruff check backend/app/{security,biohash,enrollment,emergency,api,db} evaluation
python -m bandit -r backend/app/{security,biohash,enrollment,emergency,api}
```

## Données et évaluation

Données **réelles** (jamais inventées, jamais commitées) : **LFW** (visage,
auto) + **FVC2002 DB1/DB2** (empreinte, dépôt manuel). Voir **`data/README.md`**.

```bash
python scripts/prepare_data.py --faces 100 --seed 42        # manifeste chimérique
python evaluation/run_usecase_eval.py --seed 42 --n-bits 256 # -> docs/results/
```

Les métriques réelles (FAR/FRR/EER/rang-1) exigent FVC2002 + `torch` ; sinon le
script écrit un scaffold **« à mesurer »** (aucun chiffre fabriqué). Détails :
`docs/results/README.md`.

## Honnêteté / limites

- TLS à assurer par l'infrastructure (localhost en démo) ; **pas d'anti-spoofing**.
- Jeux **chimériques** + petite galerie ⇒ EER et fusion **optimistes**.
- Point légal le plus faible : capture d'une personne **non enrôlée** (voir
  rapport §11). Toute proposition reste **« identité non confirmée »**.

Voir `docs/SECURITE_E2.md` (menaces/preuves) et `docs/CONTRATS_SECURITE.md`
(intégration).
