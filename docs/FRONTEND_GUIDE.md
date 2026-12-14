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

## Lire le tableau de bord

Après la connexion et le TOTP, **Vue d’ensemble** affiche le périmètre de
l’acteur et l’heure locale de la dernière réponse. L’action principale ouvre
le formulaire du rôle. **Actualiser** recharge les données sans fermer la
session. Recharger la page entière ramène à la connexion.

1. Choisir **7 derniers jours** ou **30 derniers jours**. La journée UTC en
   cours est incluse. La variation est une différence en nombre d’opérations
   par rapport à la période précédente de même durée. Les cartes marquées
   **À cet instant** ne dépendent pas de la période.
2. Dans **Activité quotidienne**, utiliser la légende pour isoler une série.
   Survoler ou toucher un jour pour afficher ses valeurs. Au clavier, placer
   le focus sur le graphique et utiliser les flèches, Début, Fin et Échap.
   Les commandes proposent courbes, barres et tableau de valeurs. Si la
   semaine est vide, **Étendre à 30 jours** élargit la période.
3. La vue d’ensemble montre quatre opérations au maximum. **Explorer** permet
   de filtrer les huit plus récentes de la période par action, identifiant
   ou état. Les lignes ouvrables conduisent à la fiche ou au formulaire du
   rôle. L’écran **Journal d’audit** est réservé à l’auditeur.
4. Ouvrir **Recherche rapide** avec Ctrl+K ou ⌘K. Saisir un nom de page ou
   un identifiant exact. Utiliser les flèches et Entrée ou fermer avec Échap.
   La recherche ne fournit pas d’annuaire de patients ou de comptes.
5. Le bouton de menu réduit la barre latérale ou ouvre le volet sur petit
   écran. Le thème suit initialement le système. Le bouton lune ou soleil
   permet de mémoriser une préférence.

La vue utilise `GET /dashboard/overview?days=7` ou `days=30`. Le panneau
**État du système** lit `GET /health` séparément. **À la demande** indique que
les moteurs sont chargés à l’usage. Leur disponibilité effective est établie
lors de l’opération concernée. Voir le [contrat des données](API_REFERENCE.md#tableau-de-bord).

## Parcours par rôle

| Rôle | Écrans réels | Endpoints utilisés |
| --- | --- | --- |
| Agent d’enrôlement | Patient fictif, captures et références reçues | `POST /patients`, `GET /patients/{id}`, `POST /patients/{id}/enroll`, `PATCH /references/{id}/status` |
| Agent des urgences | Cas, état de l’autorisation et recherche | `POST /emergencies`, `GET /emergencies/{id}`, `POST /emergencies/search` |
| Médecin | Lecture du cas, deux décisions, résumé fictif | `GET /emergencies/{id}/review`, `POST /emergencies/authorizations`, `POST /emergencies/{id}/summary-access`, `GET /emergencies/{id}/summary` |
| Administrateur | Statut des comptes et cycle de vie des références | `PATCH /staff/{id}/status`, `PATCH /references/{id}/status`, `DELETE /references/{id}` |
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
- délai de 30 secondes, 60 pour une recherche et 6 pour la santé des services, avec annulation ;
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

Les quatre tests navigateur se lancent séparément de la suite Python par
défaut. Ils utilisent un serveur
Uvicorn local temporaire et une base SQLite en mémoire. Les captures sont
facultatives et exclusivement synthétiques.

```bash
python -m pip install playwright
python -m playwright install chromium firefox webkit
python -m pytest -q frontend/tests
BIOMED_BROWSER=firefox python -m pytest -q frontend/tests
BIOMED_BROWSER=webkit python -m pytest -q frontend/tests
```

Pour reproduire les neuf captures et les contrôles automatisés axe-core
avec Node et npm, utiliser un dossier temporaire. Les dépendances de test
ne sont pas servies par FastAPI.

```bash
out=$(mktemp -d)
npm install --ignore-scripts --prefix "$out" axe-core@4.14.1
BIOMED_AXE_PATH="$out/node_modules/axe-core/axe.min.js" \
BIOMED_SCREENSHOT_DIR="$out/captures" python -m pytest -q frontend/tests
```

La variable facultative `BIOMED_MATRIX_DIR` définit un dossier pour les
captures de chaque état testé dans `test_responsive.py` et pour les trois
dialogues de `test_navigation.py`. Choisir un répertoire temporaire par
moteur pour les comparer.

Le scénario de la [vue d’ensemble](screenshots/dashboard.png) crée quatorze
jours d’activité exclusivement dans sa base de test. Un établissement sans
opérations peut donc afficher des indicateurs nuls au premier démarrage.

Les moteurs biométriques réels peuvent rester indisponibles dans un poste de
développement : dans ce cas, l’interface affiche l’erreur de service retournée
par FastAPI et ne prétend pas avoir réussi.
