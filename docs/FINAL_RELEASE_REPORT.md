# Rapport final de release — Mission 08

Date : 14 décembre 2026  
Version académique : 1.0.0  
Branche : feat/final-integration

## Décision de release

La release est **conditionnellement prête pour remise et démonstration
universitaire synthétique**. Le code, la documentation et l'archive sont
alignés avec la version testée dans l'environnement macOS Intel de référence.
La release n'est pas une qualification clinique, réglementaire ou de production.

## Fonctionnalités livrées

- intégration E1 SourceAFIS Java 17, extraction mémoire et contrat de scores ;
- contrôles E2 Argon2id, MFA TOTP, sessions, RBAC, anti-rejeu, chiffrement et audit ;
- E3 visage, décision, calibration et fusion avec moteurs injectables ;
- E4 FastAPI, SQLite, migrations, services métiers et stockage chiffré ;
- dashboard professionnel par rôle, responsive, clair/sombre et connecté aux API ;
- seeds de comptes et patients fictifs sans données biométriques réelles ;
- scripts d'installation macOS/Linux et PowerShell ;
- guide de démonstration, rapport technique et plan de soutenance ;
- archive de remise, manifeste de fichiers et checksums SHA-256.

## Architecture finale

Le navigateur appelle les routeurs FastAPI. Les services appliquent SecurityServices
et accèdent au repository SQLite. Les références sont chiffrées. FaceNet et
SourceAFIS sont chargés ou appelés seulement lors de l'opération concernée.
Les diagrammes composant, entité-relation et séquences sont dans
FINAL_TECHNICAL_REPORT.md.

## Installation et lancement

~~~bash
PROFILE=combined scripts/setup_local.sh
set -a; . ./.env; set +a
python scripts/seed_demo_patients.py
python -m uvicorn backend.app.main:app --reload
~~~

Java 17 et Maven 3.9+ sont requis pour construire E1. Les poids FaceNet restent
un téléchargement optionnel et explicite. Windows dispose de
scripts/setup_local.ps1. La plateforme vérifiée est macOS Intel x86_64.

## Résultats de validation

- 311 tests backend réussis, 2 tests réels ignorés sans dataset autorisé ;
- 141 tests sécurité, couverture ciblée 94 % ;
- 8 tests JavaScript ;
- 4 scénarios Chromium ; matrice Mission 06 documentée à 12/12 ;
- Ruff ciblé, Bandit et pip check propres ;
- build Maven Java 17 réussi lors de la validation précédente ;
- aucun secret, cache, base locale ou dataset privé dans le dépôt ou l'archive.

Une extraction dans un répertoire temporaire a été validée : le profil E2 s'est
installé depuis l'archive, `pip check`, la compilation Python et les 141 tests de
sécurité ont réussi. Avec l'environnement combiné de référence, l'application
extraite répond aussi à `/health` et sert le dashboard à `/`.

Les métriques Rank-1, FPIR, FNIR, FAR, FRR et EER ne sont pas mesurées dans
cette release car l'autorisation des deux jeux biométriques originaux reste à
vérifier.

## Artefacts

La commande scripts/package_release.py produit hors du dépôt :

- projet_final_GroupeNUM_v1.0.0.zip ;
- ARTIFACT_MANIFEST.txt ;
- SHA256SUMS.

Le placeholder GroupeNUM est conservé faute de numéro de groupe fourni. Le
manifeste liste le SHA-256 de chaque fichier livré. Le fichier SHA256SUMS
contient l'empreinte de l'archive et du manifeste.

## Hygiène du dépôt

Le .gitignore exclut .env, secrets/, bases SQLite, caches Python, poids,
gabarits, résultats d'évaluation, target Maven et archives locales. Le working
tree doit être contrôlé par git status avant remise. Les attributions existantes
ne sont pas modifiées.

## Limites restantes

- jeux originaux et autorisations d'évaluation non disponibles ;
- pas de mesure biométrique réelle ou de qualification de capteurs ;
- pas de charge, pentest indépendant ou exploitation multi-instance ;
- Linux et Windows non exécutés dans cette release ;
- pip-audit absent de l'environnement de validation ;
- questions juridiques et éthiques à traiter par une analyse spécialisée.

## Séquence recommandée de démonstration

1. expliquer le périmètre académique et la mention non clinique ;
2. lancer /health puis le dashboard ;
3. connecter un rôle avec MFA ;
4. montrer le dashboard et le périmètre hospitalier ;
5. créer ou consulter un patient fictif ;
6. montrer l'autorisation médicale et la recherche si les moteurs sont disponibles ;
7. présenter un candidat non confirmé ou un résultat inconclusif ;
8. montrer la seconde autorisation du résumé ;
9. suspendre une référence ;
10. vérifier l'audit et conclure sur les limites.

## Checklist avant remise

- [ ] remplacer GroupeNUM si le numéro officiel est connu ;
- [ ] vérifier le SHA256 de l'archive avec SHA256SUMS ;
- [ ] exécuter git status --short et exclure tout secret ;
- [ ] vérifier les droits d'usage des datasets si une démonstration réelle est prévue ;
- [ ] joindre le PDF ou les diapositives institutionnelles demandées ;
- [ ] annoncer les limites et l'absence de métriques réelles.

