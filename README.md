# BioMed-ID

BioMed-ID est un projet académique réalisé à l'ENSET Mohammedia pour le module
de confiance numérique et d'accès biométrique. Il simule l'identification
multimodale d'une personne dans une urgence hospitalière fictive, avec un
moteur visage, un moteur empreinte, une fusion de scores et une application
protégée.

> **Périmètre impératif.** BioMed-ID est une simulation universitaire. Il ne
> remplace pas le DMP marocain, ne consulte aucune base officielle d'identité,
> ne fournit pas d'identification clinique et ne doit pas être utilisé avec des
> données médicales ou biométriques réelles sans autorisation documentée.
> Toute identité retournée par l'API reste unconfirmed.

## Objectifs et contributions

Le dépôt rassemble quatre contributions qui communiquent par des contrats
explicites :

- **E1 — empreinte.** Extraction et comparaison SourceAFIS 3.18.1 via un pont
  Java 17, filtrage des références actives et adaptation vers le contrat de
  scores commun.
- **E2 — sécurité.** Argon2id, MFA TOTP, sessions courtes, RBAC, anti-rejeu,
  AES-GCM/HKDF, autorisations médicales atomiques et audit HMAC chaîné.
- **E3 — visage et fusion.** FaceNet/MTCNN, gabarits faciaux, décisions
  inconclusives, normalisation et fusion multimodale. Les modèles sont chargés
  à la demande.
- **E4 — application.** FastAPI, SQLite, migrations, stockage de références
  chiffrées, services d'enrôlement/recherche/cas/résumé et dashboard HTML/CSS/
  JavaScript responsive.

## Architecture

Le navigateur appelle uniquement l'API FastAPI locale. Les routeurs délèguent
aux services métier, qui appliquent les contrôles E2 avant de consulter les
références E4. FaceNet et le JAR SourceAFIS restent différés et injectables pour
les tests. Les réponses publiques ne contiennent ni image, ni gabarit, ni
ciphertext, ni secret.

~~~
Dashboard HTML/JS ── Bearer + MFA ──> FastAPI
                                      ├─ SecurityServices / RBAC / audit
                                      ├─ Services enrollment, emergency, search, summary
                                      │   ├─ FaceNet/MTCNN (chargement différé)
                                      │   └─ Java SourceAFIS 3.18.1 (stdin borné)
                                      └─ SQLite E2 + E4
                                          └─ références AES-GCM/HKDF
~~~

## Technologies

| Couche | Technologies réellement présentes |
| --- | --- |
| API | Python 3.12, FastAPI 0.162.2, Pydantic 2.13.4, Uvicorn 0.34.0 |
| Sécurité | Argon2id, PyOTP, cryptography AES-GCM/HKDF, HMAC-SHA256 |
| Visage | facenet-pytorch 2.6.0, torch 2.2.2, torchvision 0.17.2, NumPy 1.26.4 |
| Empreinte | Java 17, Maven 3.9+, SourceAFIS 3.18.1 |
| Persistance | SQLite, migrations E2/E4, clés étrangères et WAL |
| Interface | HTML5, CSS3, JavaScript ES modules, Playwright pour les essais |
| Qualité | Pytest, pytest-cov, Ruff, Bandit, Node test runner |

## Arborescence utile

~~~
backend/app/              API, sécurité, biométrie, fusion, services et stockage
backend/tests/            tests unitaires, intégration et sécurité
fingerprint-engine/       sources Java et POM SourceAFIS
frontend/                 index, styles et modules JavaScript du dashboard
evaluation/               évaluateurs expérimentaux, sans résultats privés
scripts/                  installation, seeds fictifs et packaging
docs/                     rapports, contrats, guides, diagrammes et limites
requirements*.txt         dépendances E2, E3 et profil combiné
~~~

## Compatibilité vérifiée

| Environnement | Statut |
| --- | --- |
| macOS Intel x86_64, Python 3.12.14, Java 17.0.16 | **Vérifié** |
| Linux x86_64, Python 3.12, Java 17 | Script fourni, non exécuté dans cette release |
| Windows 10/11, Python 3.12, Java 17 | Script PowerShell fourni, non exécuté dans cette release |

La compatibilité Linux et Windows n'est donc pas une certification. Les
dépendances E3 et les wheels PyTorch doivent être disponibles pour la plateforme
cible. La première utilisation de FaceNet peut télécharger les poids VGGFace2
depuis l'amont ; leur licence et leur réseau doivent être acceptés séparément.

## Installation reproductible

Prérequis : Git, Python 3.12, un accès à l'index Python pour l'installation,
Java 17 et Maven 3.9+ pour E1. Le profil combiné installe aussi PyTorch et peut
nécessiter plusieurs centaines de mégaoctets.

### macOS ou Linux

Depuis la racine du clone :

~~~bash
chmod +x scripts/setup_local.sh
PROFILE=combined \
JAVA_HOME=/usr/local/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home \
MAVEN_BIN=/chemin/vers/mvn \
scripts/setup_local.sh
~~~

Le script crée .venv/combined, installe requirements.txt, vérifie les
dépendances, compile fingerprint-engine et génère trois secrets aléatoires
dans .env si ce fichier n'existe pas. .env est ignoré par Git. Pour une
installation E2 seule, utiliser PROFILE=e2 SKIP_JAVA=1 ; pour E3 seule,
PROFILE=e3 SKIP_JAVA=1.

### Windows PowerShell

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts/setup_local.ps1 -Profile combined
~~~

Le script PowerShell effectue les mêmes vérifications. Java et Maven doivent
être accessibles par PATH, ou le profil E2 peut être installé avec
-SkipJava.

### Poids FaceNet

Les poids ne sont jamais inclus dans Git ni dans l'archive de livraison. Après
installation et acceptation de leur téléchargement :

~~~bash
PREPARE_FACENET=1 scripts/setup_local.sh
~~~

Le cache est placé dans .venv/torch. Sans ces poids, l'API démarre mais une
opération faciale réelle renvoie une indisponibilité contrôlée ; les tests avec
doubles injectables restent exécutables.

## Configuration et base de démonstration

Activer les secrets pour le processus courant :

~~~bash
set -a
. ./.env
set +a
~~~

Initialiser les cinq comptes et les patients fictifs :

~~~bash
python scripts/seed_demo_patients.py
~~~

Les mots de passe et secrets TOTP sont générés à l'exécution et écrits dans
secrets/demo_staff_credentials.txt, jamais dans Git. Le seed crée cinq
patients et leurs résumés fictifs, mais n'importe aucune capture et n'enrôle
aucun gabarit biométrique original.

## Démarrer l'application

~~~bash
python -m uvicorn backend.app.main:app --reload
~~~

Accès locaux :

- dashboard : http://127.0.0.1:8000/
- santé : http://127.0.0.1:8000/health
- OpenAPI : http://127.0.0.1:8000/docs

Le JAR peut être indiqué par FINGERPRINT_JAR_FILE. Une recherche empreinte ou
multimodale exige en plus des profils de calibration validés côté serveur ; le
navigateur ne fixe jamais les seuils.

Le parcours guidé est décrit dans docs/DEMO_GUIDE.md et les routes dans
docs/API_REFERENCE.md.

## Tests et contrôles

Suite Python complète :

~~~bash
.venv/combined/bin/python -m pytest -q
~~~

Contrôles de sécurité et couverture :

~~~bash
.venv/combined/bin/python -m pytest backend/tests/security -q
.venv/combined/bin/python -m pytest backend/tests/security -q \
  --cov=backend/app/security --cov-report=term-missing
.venv/combined/bin/python -m ruff check backend/app/security backend/tests/security
.venv/combined/bin/python -m bandit -r backend/app scripts/seed_demo_staff.py
.venv/combined/bin/python -m pip check
~~~

Frontend et navigateur :

~~~bash
node --test frontend/tests/frontend.test.mjs
python -m pip install playwright
python -m playwright install chromium firefox webkit
python -m pytest -q frontend/tests
~~~

Le test navigateur nécessite Playwright et ses dépendances natives. Les
fixtures de navigateur sont synthétiques. Le build Java se vérifie avec :

~~~bash
JAVA_HOME=/usr/local/opt/openjdk@17 \
  mvn -B -ntp -f fingerprint-engine/pom.xml clean package
~~~

## Résultats expérimentaux réellement disponibles

La Mission 07 a validé **311 tests backend**, dont 2 ignorés proprement lorsque
les captures faciales réelles sont absentes, **141 tests de sécurité avec 94 %
de couverture ciblée**, 8 tests JavaScript et 4 tests Chromium. La matrice
navigateur documentée de la Mission 06 compte 12/12 scénarios sur Chromium,
Firefox et WebKit.

Les chiffres historiques 24/24 connus acceptés, 8/8 inconnus rejetés et
CHIMERIC_DEMO_OK=3/3 sont explicitement des contrôles synthétiques ou
historiques. Les captures originales de visages et d'empreintes restent hors
périmètre tant que leurs autorisations d'évaluation locale ne sont pas
confirmées. Rank-1, FPIR, FNIR, FAR, FRR et EER ne sont donc pas déclarés pour
la release. Voir docs/BIOMETRIC_EVALUATION.md.

## Sécurité, vie privée et limites

Les mots de passe sont hachés par Argon2id. Les gabarits sont chiffrés avec
AES-GCM/HKDF et leur version de clé, nonce et AAD sont contrôlés. MFA, RBAC,
anti-rejeu, périmètres hospitaliers, autorisations de recherche, seconde
décision pour le résumé et audit HMAC sont appliqués côté serveur. Le frontend
ne persiste pas le Bearer et reçoit seulement des métadonnées minimales.

Les limites connues comprennent l'absence de mesures réelles autorisées,
l'absence de tests de charge et de qualification matérielle, les contraintes
de SQLite pour une exploitation multi-instance, les 63 alertes Ruff historiques
hors périmètre de Mission 07 et l'absence de pip-audit dans l'environnement.
Le détail est dans docs/KNOWN_LIMITATIONS.md et docs/SECURITY_VALIDATION.md.

## Données et restrictions d'usage

Ne jamais committer .env, secrets/, bases SQLite, caches de modèles,
gabarits, captures, CBOR, résultats d'évaluation ou informations médicales.
Les jeux originaux de décembre sont conservés hors du dépôt et ne sont pas
utilisés sans preuve d'autorisation. Les résultats issus de remappings
chimériques restent experimental et non-clinical.

## Documentation finale

- Rapport technique final : docs/FINAL_TECHNICAL_REPORT.md
- Guide de démonstration : docs/DEMO_GUIDE.md
- Plan de présentation et questions : docs/PRESENTATION_OUTLINE.md
- Rapport de tests : docs/TEST_REPORT.md
- Validation sécurité : docs/SECURITY_VALIDATION.md
- Évaluation biométrique : docs/BIOMETRIC_EVALUATION.md
- Rapport de release : docs/FINAL_RELEASE_REPORT.md
- Guide d'environnement détaillé : docs/ENVIRONMENT_SETUP.md

## Packaging de la remise

Après validation et depuis la racine :

~~~bash
python scripts/package_release.py
~~~

Le script crée hors du dépôt ../BioMedID-release/ avec l'archive
projet_final_GroupeNUM_v1.0.0.zip, ARTIFACT_MANIFEST.txt et SHA256SUMS.
Le nom conserve le placeholder GroupeNUM de la spécification faute de numéro
de groupe fourni ; le remplacer uniquement avant remise officielle.
