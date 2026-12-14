# API FastAPI BioMed-ID

## Démarrage local

La configuration de production refuse de démarrer si les trois secrets
obligatoires sont absents. Copier `.env.example`, générer trois valeurs base64
d'au moins 32 octets, puis les exporter dans l'environnement du processus :

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app.main:app --reload
```

La documentation interactive est disponible sur `/docs` et le contrat OpenAPI
sur `/openapi.json`. Les tests utilisent `create_app(SecuritySettings.for_testing())`
et des moteurs biométriques injectés ; ils ne chargent donc ni modèle réel ni
jeu de données personnel.

## Parcours public

1. `POST /auth/login`, puis `POST /auth/mfa/verify` avec le jeton partiel et le
   code TOTP. Envoyer ensuite `Authorization: Bearer <token>`.
2. `POST /patients` et `POST /patients/{patient_id}/enroll` (multipart avec
   `gallery_id`, `face` et/ou `fingerprint`). Les réponses ne contiennent que
   les métadonnées de référence.
3. `POST /emergencies`, `POST /emergencies/authorizations`, puis
   `POST /emergencies/search` (multipart et en-têtes uniques
   `X-Request-Id`/`X-Timestamp`).
4. Pour un résultat candidat, `POST /emergencies/{case_id}/summary-access`
   puis `GET /emergencies/{case_id}/summary?result_id=...&grant_id=...`.

Les transitions de référence sont exposées par
`PATCH /references/{reference_id}/status` et `DELETE /references/{reference_id}`.
Les opérations sensibles exigent MFA, RBAC, périmètre hospitalier et, lorsque
nécessaire, anti-rejeu. Une identité reste toujours `unconfirmed`.

## Disponibilité des recherches par empreinte

Le chargement des moteurs reste différé. Un état `ok` sur `/health` indique
que l’API et la base répondent. Il ne valide pas les moteurs ni leur calibration.

- L’enrôlement d’une empreinte requiert le moteur configuré via
  `fingerprint_jar_file` ou `FINGERPRINT_JAR_FILE`.
- La recherche par empreinte requiert aussi un `fingerprint_profile` de
  type `CalibrationProfile` et des `validated_settings` de type
  `ValidatedDecisionSettings`. Les fournir côté serveur à `create_app`.
  Pour le mode combiné, ajouter `face_profile` et les paramètres de fusion.
  La factory contrôle les champs et les identifiants de profil. Le moteur
  contrôle la compatibilité des profils avec les scores reçus.
- Sans configuration requise, l’API répond HTTP 503 avec
  `SERVICE_UNAVAILABLE` avant l’appel au moteur. Dans ce cas la recherche
  ne consomme pas le code médical. L’agent peut actualiser son état.
- Le navigateur ne fixe ni les seuils ni les poids. L’application standard
  ne charge aucun profil par défaut. Les valeurs synthétiques de
  `frontend/tests/conftest.py` sont exclusivement réservées aux tests.

## Suivi des cas et décisions

L’agent des urgences consulte `GET /emergencies/{case_id}` après MFA. La
réponse complète les métadonnées du cas avec `authorization_status` et
`authorization_expires_at`. La lecture ne transmet aucun code de recherche
et ne consomme aucune autorisation. Le serveur priorise une autorisation
disponible émise par un médecin actif. Il vérifie sa validité lors de
`POST /emergencies/search`.

| État | Signification | Échéance UTC |
| --- | --- | --- |
| `none` | Aucune autorisation applicable ou cas fermé | `null` |
| `active` | Autorisation disponible à l’instant de la lecture | Date ISO 8601 |
| `expired` | Délai écoulé | Date ISO 8601 |
| `consumed` | Autorisation utilisée | `null` |

Le médecin consulte `GET /emergencies/{case_id}/review` après MFA. La réponse
contient `case_id`, `gallery_id`, `status`, `created_at` et `results`. Seuls les
résultats des recherches autorisées par ce médecin sont listés, du plus récent
au plus ancien. Pour un cas fermé, `results` est vide. Un cas absent ou relevant
d’un autre établissement renvoie HTTP 404 sur les deux routes.

Chaque résultat indique `result_id`, `decision`, `candidate_id`, `identity_status`,
`score_type`, `score`, `mode`, `reason_code` et `created_at`. L’identité reste
`unconfirmed`. La consultation du résumé relève d’une seconde décision distincte.

## Journal d’audit

Après MFA, seul l’auditeur peut appeler `GET /audit/events`. La réponse
contient les événements expurgés dans `events` et un booléen `integrity`.
Le serveur vérifie la chaîne HMAC complète au moment de la consultation.
La valeur `false` signale une incohérence. Les signatures internes restent
sur le serveur. Les filtres locaux du journal ne modifient pas ce verdict.

## Tableau de bord

`GET /dashboard/overview?days=7` requiert une session Bearer après MFA.
Le serveur accepte `7` (par défaut) et `30`. Il déduit le rôle, l’établissement
et le compte de la session. La réponse porte `Cache-Control: private, no-store`.

| Rôle | Périmètre `scope` | Deux séries quotidiennes | Autres indicateurs |
| --- | --- | --- | --- |
| Enrôlement | `hospital` | Créations de patients et de références | Patients et références actifs |
| Urgences | `hospital` | Créations de cas et recherches enregistrées | Cas ouverts et autorisations disponibles |
| Médecin | `personal` | Ses autorisations et accès au résumé liés à un résultat | Autorisations et accès encore valides |
| Administration | `hospital` | Créations et dernières modifications de références | Comptes actifs et suspendus |
| Audit | `audit` | Succès et autres événements du journal | Total, succès, refus et blocages, échecs |

La réponse contient l’horodatage UTC `generated_at`, `days`, `scope` et quatre collections.

- `metrics` donne quatre indicateurs avec `key`, `label`, `value`, `period` et
  `previous_value`. Pour `period=true`, la comparaison porte sur les 7 ou 30 jours
  calendaires complets qui précèdent la fenêtre choisie. Le jour courant est
  partiel. Pour les compteurs instantanés, `period=false` et `previous_value=null`.
- `series` contient deux couples `key` et `label`, dans l’ordre des valeurs du graphique.
- `daily` contient une entrée par date UTC croissante, même sans activité.
  Chaque entrée porte `date` au format `AAAA-MM-JJ` et `values`, deux entiers.
- `recent` contient au plus huit activités de la période, les plus récentes en
  premier. Chaque entrée fournit `timestamp`, `action`, `reference`, `target`,
  `status` et `tone`. La cible `patient`, `case` ou `reference` permet de
  préremplir un formulaire du rôle. Une cible nulle ne propose aucune navigation.

Les états des objets correspondent à l’instant de la lecture. Pour les
références, seule la dernière mise à jour est comptée. La base horodate à la
seconde. Une référence suspendue puis réactivée dans la seconde de sa création
est donc indiscernable d’une référence inchangée. Seul l’auditeur consulte
le journal global, conformément à `GET /audit/events`. Son graphique classe
les événements `success` séparément des autres issues, y compris les étapes
intermédiaires de connexion. Le tableau de bord ne fournit aucun motif
médical, code d’autorisation, résultat nominatif ou gabarit.
