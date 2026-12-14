# Guide de démonstration — BioMed-ID

## Règle de présentation

Cette démonstration est académique et fictive. Elle ne confirme jamais une
identité, n'utilise pas de données médicales réelles et ne mesure pas la qualité
d'un capteur. Les captures originales de décembre ne doivent pas être utilisées
tant que l'autorisation des deux jeux n'est pas établie.

## 1. Préparer le poste

Depuis la racine :

~~~bash
PROFILE=combined scripts/setup_local.sh
set -a
. ./.env
set +a
python scripts/seed_demo_patients.py
~~~

Le seed crée les comptes fictifs, l'hôpital HOP_DEMO, la galerie GAL_DEMO, cinq
patients et des résumés fictifs. Les identifiants sont écrits uniquement dans
secrets/demo_staff_credentials.txt.

Pour compiler E1 sans le script d'installation :

~~~bash
export JAVA_HOME=/usr/local/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export FINGERPRINT_JAR_FILE="$PWD/fingerprint-engine/target/fingerprint-engine-0.1.0.jar"
mvn -B -ntp -f fingerprint-engine/pom.xml clean package
~~~

Les poids FaceNet sont optionnels pour le parcours sans biométrie. Pour les
préparer explicitement, utiliser PREPARE_FACENET=1 et accepter le téléchargement
VGGFace2 séparément.

## 2. Lancer et vérifier

~~~bash
python -m uvicorn backend.app.main:app --reload
~~~

Ouvrir :

- dashboard : http://127.0.0.1:8000/
- santé : http://127.0.0.1:8000/health
- contrat OpenAPI : http://127.0.0.1:8000/docs

Le statut ok de /health valide FastAPI et SQLite, pas les moteurs ni leur
calibration.

## 3. Authentification d'un rôle

1. Lire le compte et le mot de passe du rôle dans le fichier de secrets local.
2. Saisir le mot de passe dans le dashboard.
3. Produire le TOTP avec le secret correspondant, par exemple :

~~~bash
.venv/combined/bin/python -c \
  'import pyotp; print(pyotp.TOTP("SECRET_TOTP_LOCAL").now())'
~~~

4. Saisir le code dans les 30 secondes.
5. Vérifier que le dashboard affiche le rôle, le périmètre et l'état des services.

Le secret ci-dessus est un emplacement fictif : ne pas recopier un secret réel
dans un document, un terminal partagé ou une capture de soutenance.

## 4. Parcours de démonstration recommandé

### A. Agent d'enrôlement

- ouvrir l'action Patient fictif ;
- créer un identifiant PAT_DEMO_XXX non sensible ;
- choisir GAL_DEMO ;
- si FaceNet et une image synthétique valide sont disponibles, envoyer une
  capture autorisée par le protocole local ;
- vérifier que la réponse expose uniquement les métadonnées de référence ;
- montrer que le stockage ne contient pas le gabarit en clair ;
- suspendre puis réactiver la référence dans l'écran de cycle de vie.

Sans moteur ou image valide, exécuter le test d'intégration avec double injecté :

~~~bash
.venv/combined/bin/python -m pytest -q \
  backend/tests/test_application_persistence.py backend/tests/test_api_end_to_end.py
~~~

Présenter alors ce parcours comme une preuve d'API synthétique, pas comme une
mesure de reconnaissance.

### B. Médecin et autorisation

- connecter le rôle médecin ;
- ouvrir la fiche d'un cas fictif ;
- émettre une autorisation de recherche avec une durée courte ;
- vérifier le statut active et l'expiration affichés ;
- ne pas donner le code d'autorisation à l'agent d'urgence par l'URL.

### C. Agent des urgences et recherche

- connecter l'agent des urgences ;
- ouvrir le cas autorisé ;
- envoyer une capture faciale, une empreinte ou les deux seulement si le moteur
  et les profils validés sont installés ;
- vérifier le mode face_only, fingerprint_only ou multimodal ;
- montrer le score brut, son type et la mention Identité candidate non confirmée ;
- vérifier qu'une recherche consomme l'autorisation et qu'une seconde tentative
  est refusée.

Pour la démonstration sans moteur, utiliser les tests d'orchestration et montrer
les réponses d'erreur contrôlées SERVICE_UNAVAILABLE ou inconclusive. Ne jamais
fabriquer un score dans l'interface.

### D. Recherche inconclusive

Utiliser une fixture synthétique faible ou ambiguë via les tests de décision :

~~~bash
.venv/combined/bin/python -m pytest -q \
  backend/tests/test_face_decision.py backend/tests/test_fusion.py
~~~

Le résultat attendu est inconclusive, avec un reason_code explicite et sans
ouverture du résumé médical.

### E. Seconde autorisation du résumé

- connecter le médecin ;
- consulter le review du cas ;
- sélectionner un résultat candidat autorisé ;
- accorder séparément l'accès au résumé ;
- lire le résumé fictif ;
- montrer qu'un résultat inconclusif ou une autorisation expirée n'ouvre pas le
  résumé.

### F. Administration et suspension

- connecter l'administrateur ;
- suspendre une référence fictive ;
- relancer une recherche de test ;
- vérifier que la référence suspendue n'est pas comparée ;
- restaurer l'état seulement pour la suite de la démonstration.

### G. Audit

- connecter l'auditeur ;
- ouvrir Journal d'audit ;
- filtrer les événements de succès et de refus ;
- vérifier le booléen d'intégrité ;
- rappeler que les signatures HMAC et les secrets restent côté serveur.

## 5. Vérifications finales à commenter

- le Bearer n'est pas dans l'URL, localStorage ou sessionStorage ;
- les fichiers biométriques restent dans la requête courante ;
- les réponses ne contiennent ni gabarit ni ciphertext ;
- l'identité est toujours unconfirmed ;
- les permissions d'un rôle ne sont pas contournables par la navigation ;
- l'application académique n'est pas une décision clinique.

## 6. Fallbacks

| Indisponibilité | Démonstration de remplacement |
| --- | --- |
| Poids FaceNet absents | dashboard, /health, parcours API avec face_extractor injecté |
| JAR SourceAFIS absent | build Java différé, tests du protocole mémoire et erreurs contrôlées |
| Dataset autorisé absent | fixtures synthétiques et tests d'intégration ; aucune métrique réelle |
| Playwright absent | navigation manuelle Chromium et tests Node |
| Réseau externe bloqué | profil E2, wheelhouse local si disponible, démonstration des contrats |

Ces fallbacks doivent être annoncés verbalement. Ils ne doivent jamais être
présentés comme une évaluation de performance biométrique.

