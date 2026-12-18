# CHANGELOG — Portage vers le cas d'usage « un seul hôpital, 1:N, BioHash »

Branche : `feat/usecase-1hopital` (depuis `feat/security`).
Règle : chaque modification est listée ici avec **raison**, **fichier** et **test associé**.
Les modules E2 (`backend/app/security`) et E3 (`fusion`, `biometrics`) ne sont pas
modifiés en silence ; les tests existants restent verts (ou sont adaptés et justifiés).

## Baseline initiale (avant portage)

Mesurée le 2026-12-18 sur `feat/usecase-1hopital` (état identique à `feat/security`) :

| Élément | Valeur |
|---|---|
| Tests sécurité (`backend/tests/security`) | **139 passés** |
| Couverture `backend/app/security` | **96 %** (access/audit/config/db/deps/errors/models/rbac/router à 100 %) |
| Tests fusion sans torch (fusion/orchestrator/service/api_response/contracts/face_decision) | **70 passés** |
| `ruff check backend/app/security backend/tests/security` | **0 erreur** |
| `bandit -r backend/app/security scripts/seed_demo_staff.py` | **0 problème** |
| Tests visage (`test_face*`, `test_real_face_integration`) | nécessitent `torch`+`facenet-pytorch` (non installés dans cet environnement) |
| `ruff check backend` (E3 inclus) | 52 erreurs **préexistantes** dans le code E3 (fusion/biometrics/évaluation) — hors périmètre, non corrigées pour ne pas modifier E3 |

Objectif de sortie : baseline non dégradée ; couverture ≥ 85 % sur `security/`,
`emergency/`, `biohash/` ; `ruff`/`bandit` sans erreur sur le périmètre porté.

---

## GARDÉ tel quel (réutilisé sans modification)

- `backend/app/security/` : auth (Argon2id, MFA TOTP, anti-rejeu TOTP), rbac
  (refus par défaut), replay (nonce+horodatage), audit chaîné HMAC, crypto
  AES-256-GCM, config (secrets hors code), errors, deps, db, models, router.
- `backend/app/biometrics/face.py` : extracteur d'embedding visage
  (MTCNN + InceptionResnetV1-VGGFace2). **Non modifié** (voir note BioHash).
- `backend/app/fusion/` : contracts, calibration, decision, orchestrator,
  api_response, service, face_adapter, face_decision.

---

## MODIFIÉ (corrections E2 du v2.5)

_(rempli au fil des phases)_

---

## AJOUTÉ (nouveaux modules du cas d'usage)

_(rempli au fil des phases)_
