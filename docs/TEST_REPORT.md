# Rapport de tests et de validation — Mission 07

Date de vérification : 14 décembre 2026  
Branche : `feat/final-integration`

## Décision

Le projet est **conditionnellement prêt pour une démonstration universitaire
synthétique**. Les parcours applicatifs, les contrôles de sécurité testables et
la persistance après redémarrage sont validés. La décision ne constitue pas une
homologation clinique, une qualification biométrique ni une autorisation de
production.

## Périmètre vérifié

La vérification couvre les couches E1 à E4, l'API FastAPI, le stockage SQLite,
les contrôles E2, le dashboard statique, les parcours navigateur et les
évaluateurs biométriques présents dans le dépôt. L'analyse a commencé par une
lecture de l'architecture, des contrats API, des fixtures et des tests
existants. Les corrections ont été limitées aux défauts reproduits ou aux
besoins de preuve de non-régression.

## Résultats reproductibles

| Vérification | Commande ou périmètre | Résultat |
| --- | --- | --- |
| Régression backend | `.venv/combined/bin/python -m pytest -q backend/tests --disable-warnings` | **311 passed, 2 skipped**, 23,89 s |
| Tests de sécurité | Suite `backend/tests/test_security*`, couverture ciblée | **141 passed**, couverture sécurité **94 %** |
| Tests frontend JavaScript | `node --test frontend/tests/frontend.test.mjs` | **8 passed** |
| Tests navigateur Chromium | `pytest -q frontend/tests --disable-warnings` avec Playwright disponible | **4 passed**, 2 warnings |
| Matrice navigateur Mission 06 | Chromium, Firefox et WebKit, scénarios dashboard/navigation/responsive/workflows | **12/12** documentés comme réussis |
| Persistance après redémarrage | `backend/tests/test_application_persistence.py` | **1 passed** |
| Qualité ciblée | Ruff sur les fichiers modifiés | **0 erreur** |
| Dépendances | `pip check` | **Aucune dépendance incohérente** |
| Analyse statique | Bandit sur `backend/app` | Aucune alerte résiduelle après revue du cas B608 |

Les deux tests ignorés sont ceux de `test_real_face_integration.py`. Ils
s'arrêtent proprement lorsqu'aucun jeu de captures réel autorisé n'est présent.
Les deux warnings Python proviennent de dépendances de test existantes et ne
font pas échouer la suite.

## Parcours fonctionnels

Le parcours de bout en bout validé avec des données fictives est le suivant :

1. démarrage de l'application avec une base SQLite temporaire ;
2. création d'un compte d'agent d'enrôlement et vérification MFA ;
3. création d'un patient et d'une galerie ;
4. enrôlement d'une capture faciale synthétique ;
5. vérification que le stockage contient un ciphertext et un nonce, jamais le
   gabarit synthétique en clair ;
6. arrêt puis nouveau démarrage de l'application ;
7. nouvelle authentification MFA avec un pas TOTP suivant ;
8. lecture du patient et de la référence persistés.

Les tests d'API et de services couvrent également les cas, recherches,
autorisations médicales, résumés, références, erreurs normalisées, périmètres
d'hôpital, RBAC, anti-rejeu et états de compte.

## Analyse des écarts

Le lint complet historique `ruff check backend/` conserve 63 alertes de style
dans du code antérieur à cette mission. Elles ne concernent pas les fichiers
modifiés pour Mission 07 et n'ont pas été masquées par une réécriture massive.
`pip-audit` n'est pas installé dans l'environnement de validation ; cette
analyse de dépendances n'a donc pas été déclarée comme réussie.

## Critères de sortie

- aucun échec dans la suite backend ou frontend exécutée ;
- test explicite de redémarrage et de conservation du ciphertext ;
- absence de secret suivi par Git ;
- résultats biométriques réels non inventés lorsque les données ou les droits
  manquent ;
- limites et risques documentés dans les rapports liés ci-dessous.

Les éléments non mesurés et les actions nécessaires avant toute extension du
périmètre sont détaillés dans [BIOMETRIC_EVALUATION.md](BIOMETRIC_EVALUATION.md)
et [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
