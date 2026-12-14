# Journal d’intégration — Mission 02

Date de travail : 14 décembre 2026. Branche : `feat/final-integration`.

## Changements intégrés

- Ajout du module Python E1 (`fingerprint.py`, `fingerprint_adapter.py`) avec
  extraction PNG/TIFF, parsing strict, scores bruts SourceAFIS et contrat
  `ModalityScores`.
- Ajout de la comparaison de gabarits en mémoire. Les références actives sont
  reçues sous forme d’octets et de métadonnées ; le JAR ne reçoit qu’un flux
  binaire borné sur stdin.
- Ajout du pont Java `match-templates-stdin`, des limites de protocole, de la
  validation des identifiants et de la gestion d’erreurs générique.
- Ajout des diagnostics d’image et de la sélection de références par statut.
- Harmonisation des dépendances par `requirements.txt` et protection Git des
  datasets, galeries, gabarits CBOR, modèles binaires et artefacts Maven.
- Propagation optionnelle des planchers `face_minimum` et
  `fingerprint_minimum` dans la fusion et le service existants.
- Acceptation du statut `deleted` côté visage, avec rejet d’un gabarit conservé
  après suppression.
- Conservation intacte de `backend/app/security/`, de ses tests et de sa
  documentation ; aucun fichier de données de décembre n’a été copié.

## Fichiers ajoutés ou modifiés

```text
.gitignore
requirements.txt
backend/app/biometrics/face.py
backend/app/biometrics/fingerprint.py
backend/app/biometrics/fingerprint_adapter.py
backend/app/biometrics/image_quality.py
backend/app/biometrics/lifecycle.py
backend/app/fusion/decision.py
backend/app/fusion/orchestrator.py
backend/app/fusion/service.py
backend/tests/test_fingerprint_in_memory.py
backend/tests/test_biometrics_quality_lifecycle.py
evaluation/evaluate_fingerprint.py
fingerprint-engine/pom.xml
fingerprint-engine/src/main/java/biomedid/FingerprintCli.java
fingerprint-engine/src/main/java/biomedid/CompareFingerprints.java
docs/E1_FINGERPRINT_ENGINE.md
docs/INTEGRATION_CHANGELOG.md
docs/DEVELOPMENT_STATUS.md
```

## Vérifications et limites

- Build Maven Java 17 : réussi.
- Tests ciblés nouvellement ajoutés : 17 réussis.
- Tests historiques E1 de décembre rejoués sur le code intégré : 53 réussis.
- Suite backend sans fixture visage réelle : 271 réussis ; suite E2 isolée : 139 réussis.
- Smoke test SourceAFIS sur images synthétiques : réussi, sans fichier
  temporaire biométrique persistant.
- Les essais dépendant de captures réelles restent explicitement exclus tant
  que les droits ne sont pas établis.
- Aucun push n’est effectué dans cette mission. Le commit sera local uniquement
  après revue de son contenu.
