# Guide frontend BioMed-ID

## Périmètre

Le frontend de la Mission 06 est une interface statique en HTML5, CSS3 et
modules JavaScript natifs. Il est servi par la même application FastAPI que
l’API métier : aucune seconde API de démonstration n’est utilisée et aucune
réponse simulée n’est fabriquée dans le navigateur.

BioMed-ID reste une **simulation académique** fictive, non validée cliniquement.
Une identité biométrique proposée est toujours affichée comme **Identité
candidate non confirmée**.

## Démarrage local

1. Préparer les trois secrets décrits dans `.env.example`.
2. Installer `requirements.txt` dans l’environnement Python.
3. Initialiser si nécessaire les comptes et les données de démonstration sans
   biométrie originale :

   ```bash
   python scripts/seed_demo_patients.py
   ```

4. Démarrer FastAPI :

   ```bash
   python -m uvicorn backend.app.main:app --reload
   ```

5. Ouvrir [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Les comptes
   fictifs générés par le seed sont écrits une seule fois dans
   `secrets/demo_staff_credentials.txt`, un chemin ignoré par Git.

Le rechargement de la page ferme volontairement la session locale : le jeton
Bearer n’est conservé ni dans `localStorage`, ni dans `sessionStorage`, ni dans
l’URL. La préférence clair/sombre est la seule donnée persistée côté navigateur.

## Parcours par rôle

| Rôle | Écrans réels | Endpoints utilisés |
| --- | --- | --- |
| Agent d’enrôlement | patient fictif, upload facial/empreinte, cycle de vie des références reçues | `POST /patients`, `POST /patients/{id}/enroll`, `PATCH /references/{id}/status` |
| Agent des urgences | cas, recherche autorisée, décision candidat/inconclusive | `POST /emergencies`, `POST /emergencies/search` |
| Médecin | lecture de cas, décision 1, décision 2, résumé fictif | `GET /emergencies/{id}`, `POST /emergencies/authorizations`, `POST /emergencies/{id}/summary-access`, `GET /emergencies/{id}/summary` |
| Administrateur | statut des comptes et des références | `PATCH /staff/{id}/status`, `PATCH /references/{id}/status` |
| Auditeur | journal filtrable expurgé | `GET /audit/events` |

Les listes de patients, cas et références ne sont pas inventées : l’API actuelle
ne propose pas de routes de collection publiques. Les écrans utilisent les
identifiants retournés par une opération réelle ou saisis dans le périmètre de
la démonstration.

## Contrat du client API

`frontend/assets/js/api.js` est le seul point d’accès réseau. Il gère :

- sérialisation JSON et `FormData` multipart ;
- jeton Bearer en mémoire uniquement après MFA ;
- génération d’un `X-Request-Id` unique et d’un `X-Timestamp` pour chaque
  opération anti-rejeu ;
- délai de 30 secondes (60 secondes pour une recherche) et annulation ;
- conversion des erreurs `{schema_version, error}` en messages français ;
- expiration de session via l’événement `biomed:session-expired`.

Les composants DOM utilisent `textContent` et `createElement`. Aucune chaîne
fournie par l’API n’est injectée en HTML. Les fichiers choisis restent dans les
objets `File` de la requête courante : aucune prévisualisation ni copie dans le
stockage du navigateur n’est créée.

## Sécurité et accessibilité

FastAPI sert les fichiers avec `Content-Security-Policy`, `X-Frame-Options`,
`X-Content-Type-Options`, `Referrer-Policy` et `Permissions-Policy`. Les
contrôles serveur restent obligatoires : la navigation par rôle n’est qu’une
facilitation et ne remplace jamais RBAC/MFA.

L’interface fournit une langue française, des labels de formulaires, un lien de
navigation clavier, des états de chargement et d’erreur, des contrastes adaptés,
des focus visibles, des tableaux défilants sur mobile et les thèmes clair et
sombre. L’API ne proposant pas de score de qualité de capture, aucun score
fictif n’est affiché.

## Vérifications

Depuis la racine :

```bash
.venv/combined/bin/python -m pytest -q
node --test frontend/tests/frontend.test.mjs
```

Le parcours navigateur recommandé vérifie : connexion + TOTP, navigation de
chaque rôle, création de cas et de patient, upload MIME valide/invalide,
autorisation médicale, recherche, résultat inconclusif/candidat, second accès
au résumé, filtres d’audit, expiration de session et changement de thème. Les
captures d’écran doivent utiliser exclusivement des données synthétiques.

Les moteurs biométriques réels peuvent rester indisponibles dans un poste de
développement : dans ce cas, l’interface affiche l’erreur de service retournée
par FastAPI et ne prétend pas avoir réussi.
