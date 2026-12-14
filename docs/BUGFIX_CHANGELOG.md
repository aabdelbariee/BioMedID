# Journal des corrections — Mission 07

## 14 décembre 2026

### Persistance après redémarrage

Ajout de `backend/tests/test_application_persistence.py`. Le test reproduit un
arrêt puis un nouveau démarrage avec une base SQLite temporaire, réauthentifie
un agent avec un pas TOTP suivant, relit le patient et vérifie que la référence
reste chiffrée. Cette preuve ferme le risque de non-régression entre le cycle de
vie FastAPI et la persistance E4.

### Revue de la projection du dashboard

Les requêtes de `backend/app/storage/dashboard.py` ont été documentées pour
Bandit. Le fragment SQL est issu d'une allow-list constante indexée par rôle et
toutes les valeurs dynamiques sont liées comme paramètres SQLite. L'annotation
locale B608 décrit ce faux positif examiné ; aucune donnée utilisateur n'est
concaténée dans la requête.

### Vérification frontend

L'environnement de test Playwright a été utilisé avec son chemin de modules
explicite afin de rejouer les scénarios Chromium. Cette adaptation de lancement
ne modifie pas le code livré. Les parcours frontend existants restent à 12/12
sur la matrice Chromium/Firefox/WebKit documentée lors de la mission précédente.

## Bilan

Aucun défaut de sécurité de production n'a été confirmé pendant cet audit. Les
limites liées aux données biométriques réelles, aux dépendances et à la charge
sont documentées séparément plutôt que masquées par une correction artificielle.
