# Architecture de persistance — Mission 03

## Périmètre et séparation E2/E4

La base SQLite de BioMed-ID reste locale et ne contient que des données de
simulation. Le schéma historique `backend/app/security/schema.sql` est le
schéma E2 : comptes, autorisations, grants de résumé, anti-rejeu, sessions
révoquées et audit. Il n’est ni remplacé ni dupliqué.

`backend/app/storage/schema.sql` ajoute le schéma métier E4. Le point d’entrée
`backend/app/database.py` initialise toujours E2 avant E4 :

```python
from backend.app.database import open_database

conn = open_database("biomedid_security.db")
```

Les deux schémas utilisent la même connexion SQLite configurée par E2 : clés
étrangères activées, `busy_timeout` à 5 secondes et WAL sur une base fichier.
L’initialisation est idempotente et la table `schema_migrations` porte la
version métier courante (`3`). Une version future pourra ajouter une migration
sans supprimer les données existantes.

## Tables métier

| Table | Rôle et garanties |
| --- | --- |
| `hospitals` | Périmètres fictifs et statut de l’hôpital |
| `patients` | `patient_id` pseudonyme, hôpital, statut et timestamps |
| `galleries` | Galerie nommée et explicitement rattachée à un hôpital |
| `biometric_references` | Une référence par patient/galerie/modalité active, ciphertext AES-GCM, nonce, version de clé, format et moteur |
| `emergency_cases` | Cas d’urgence, hôpital, galerie optionnelle, identité temporaire et cycle de vie |
| `search_results` | Résultat lié à un cas, une autorisation E2 et une galerie ; candidat nullable et scores finis validés par le dépôt |
| `medical_summaries` | Résumé minimal fictif, un par patient et hôpital |
| `summary_access_bindings` | Lien serveur entre un grant E2 et un résultat candidat E4 |

Les clés étrangères relient patients, galeries, cas, résultats et résumés. Des
triggers vérifient en plus que références, cas et résultats restent dans le
même périmètre hôpital/galerie, et que les transitions de cas sont valides.
Une référence supprimée est logiquement conservée pour la traçabilité mais son
ciphertext, son nonce et sa version de clé sont effacés.

## Références biométriques chiffrées

`StorageRepository.register_reference` reçoit uniquement les octets du gabarit
déjà produit par E1/E3 et un objet `TemplateCrypto` E2. Il appelle
`TemplateCrypto.encrypt_template()` puis ne stocke que :

- la représentation base64 du ciphertext ;
- la représentation base64 du nonce ;
- `key_version` ;
- `patient_id`, `gallery_id`, `modality`, `template_format`, `engine_name`,
  `engine_version`, statut et timestamps.

Il n’existe aucune colonne `image`, `template_bytes`, embedding ou clé. La
fonction `get_eligible_references` renvoie seulement le ciphertext et les
métadonnées. `decrypt_eligible_references` déchiffre en mémoire pour un appel
moteur immédiat ; elle ne réécrit pas la base et ne renvoie pas de copie
persistante.

La version de clé n’est pas réécrite lors de la lecture : les anciennes
références restent déchiffrables tant que leur clé est présente dans le
trousseau E2. Une nouvelle inscription ou un remplacement utilise par défaut
la version active de `SecuritySettings`.

## Opérations et transactions

`StorageRepository` fournit notamment :

- `create_hospital`, `create_patient`, `create_gallery` et
  `create_emergency_case` ;
- `register_reference` et `replace_reference` ;
- `get_eligible_references` et `decrypt_eligible_references` ;
- `suspend_reference`, `reactivate_reference`, `revoke_reference` et
  `delete_reference` ;
- `record_search_result` ;
- `create_medical_summary` et `get_authorized_summary`.

Le remplacement est une seule transaction : l’ancienne référence active est
révoquée puis la nouvelle est insérée. Toute contrainte (identifiant dupliqué,
clé étrangère, index unique actif) annule les deux écritures. Un index unique
partiel empêche deux références actives pour le même patient, la même galerie
et la même modalité.

Les transitions sont fail-closed : une référence révoquée ne redevient pas
active, une référence supprimée est terminale, et une référence suspendue peut
être réactivée. Les patients suivent une politique équivalente. Les recherches
éligibles exigent simultanément un patient actif, une galerie active et une
référence active dans le même hôpital.

Les opérations de résultat exigent un cas ouvert et vérifient que
`authorization_id` appartient à ce cas. Un résultat candidat porte toujours
`identity_status = "unconfirmed"`; un résultat inconclusif ne porte aucun
candidat et doit avoir un `reason_code`.

## Seeding local

`scripts/seed_demo_patients.py` réutilise `scripts/seed_demo_staff.py`, crée
un hôpital, une galerie, cinq patients et cinq résumés fictifs. Il ne lit aucun
dataset et n’enrôle aucun gabarit. Les secrets de comptes sont générés par E2
et écrits uniquement dans `secrets/`, déjà ignoré par Git. Le script n’est pas
exécuté automatiquement par les tests ou l’installation.

## Tests et limites

Les 12 tests dédiés utilisent des bases temporaires et des octets synthétiques.
La suite backend hors fixture de visage réelle comptait 283 tests réussis avant
la Mission 04. Les services et leurs tests sont décrits dans
[SERVICE_INTEGRATION.md](SERVICE_INTEGRATION.md).
La suite E2 isolée compte 139 tests réussis. Ils couvrent l’initialisation répétée, les
clés étrangères, les doublons, la transaction de remplacement, le cycle de
vie, la rotation de clés, le
déchiffrement aller-retour, l’absence de clair en base, la persistance après
redémarrage, le cloisonnement hôpital/galerie, les associations cas/résultat
et l’accès à un résumé avec grant correspondant.

Cette couche ne crée pas encore les routes FastAPI E4 et ne décide pas des
permissions : l’appelant doit exécuter les contrôles MFA/RBAC/autorisation E2
avant `decrypt_eligible_references` ou `get_authorized_summary`. Les données
réelles et les bases hospitalières restent hors périmètre.
