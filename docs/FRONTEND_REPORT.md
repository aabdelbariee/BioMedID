# Rapport français — Mission 06

## Résultat

Le frontend BioMed-ID est intégré à FastAPI et servi sur `/`. Il s’agit d’une
interface HTML5/CSS3 et JavaScript ES modules, sans framework lourd. Les cinq
rôles utilisent les routes réelles de Mission 05 et restent soumis aux
contrôles MFA, RBAC, périmètre hospitalier, autorisation médicale et anti-rejeu
du backend.

Le bandeau **Simulation académique** est visible sur les écrans authentifiés.
Une proposition biométrique est toujours rendue comme **Identité candidate non
confirmée** ; les mesures gardent leur type de score et ne sont jamais
présentées comme un pourcentage ou une probabilité.

## Écrans livrés

| Écran | Fonctionnalités vérifiées |
| --- | --- |
| Connexion / MFA | Identifiant + mot de passe, TOTP à six chiffres, erreurs génériques, session mémoire, déconnexion |
| Vue d’ensemble | Périmètre de l’acteur, santé FastAPI, rappel de confiance et de confidentialité |
| Enrôlement | Création ou lecture d’un patient fictif, sélection MIME, taille maximale, enrôlement multipart, cycle de vie des références |
| Urgence | Création ou lecture d’un cas, statut d’autorisation, recherche multipart, candidat/inconclusif, motifs de recapture et de désaccord |
| Médecin | Lecture de cas, décision 1, décision 2 liée au `result_id`, lecture conditionnelle d’un résumé fictif |
| Administration | Activation/suspension de comptes et transitions de références, sans donnée médicale |
| Audit | Journal expurgé, filtres action/résultat/date/cas, indication d’intégrité vérifiée côté serveur |

## Intégrations API

Le client unique `frontend/assets/js/api.js` couvre `auth/login`, `auth/mfa`,
`auth/me`, `auth/logout`, patients, enrôlement, cas, recherche, autorisations,
résumé, références, comptes, audit et santé. Les opérations sensibles génèrent
`X-Request-Id` et `X-Timestamp`, les uploads utilisent `FormData`, les erreurs
normalisées sont traduites en français et les requêtes possèdent une annulation
avec délai.

Les jetons sont conservés en mémoire JavaScript uniquement. Le thème clair ou
sombre peut être mémorisé car il ne contient aucune donnée sensible. Aucun
gabarit, ciphertext, secret, image ou donnée médicale ne passe par le stockage
du navigateur, les journaux ou les URL.

## Preuves de validation

- `300 passed, 2 skipped` avec `.venv/combined/bin/python -m pytest -q` ; les
  deux tests ignorés dépendent du jeu de visages réel absent/non autorisé.
- `5 passed` avec `node --test frontend/tests/frontend.test.mjs`.
- `node --check` sur tous les modules JavaScript et Ruff sur les fichiers Python
  modifiés : aucune erreur.
- Contrôle HTTP : `/` et `/assets/...` renvoient 200 avec CSP,
  `X-Frame-Options`, `nosniff`, `Referrer-Policy` et `Permissions-Policy`.
- Contrôle navigateur local avec données de démonstration synthétiques : login
  + MFA médecin, navigation par rôle, écran médecin, thème sombre, viewport
  mobile, puis déconnexion. Les captures de ces écrans ont été observées dans
  le navigateur local ; elles ne sont pas ajoutées au dépôt afin de ne conserver
  aucun jeton ni identifiant de session.

## Limitations connues

L’API actuelle ne fournit pas de routes de collection pour lister patients,
cas ou références : l’interface ne fabrique donc aucune liste et demande un
identifiant retourné par une opération réelle. Le navigateur ne lance pas de
caméra et n’affiche pas de score de qualité indisponible. Les moteurs faciaux et
empreintes peuvent retourner `SERVICE_UNAVAILABLE` sur un poste non configuré.
La vérification cryptographique détaillée de la chaîne HMAC reste côté serveur,
car l’API d’audit n’expose volontairement pas les HMAC internes.
