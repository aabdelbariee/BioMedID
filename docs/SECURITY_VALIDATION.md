# Validation sécurité — Mission 07

## Conclusion

Les contrôles de sécurité implémentés dans le périmètre local sont validés par
les tests automatisés et une revue manuelle des chemins sensibles. Le résultat
est adapté à une démonstration académique synthétique. Il ne remplace pas un
pentest indépendant, une revue de configuration d'exploitation ou une
homologation réglementaire.

## Contrôles vérifiés

| Contrôle | Preuve |
| --- | --- |
| Mot de passe | Argon2id via le module d'authentification, tests de création et de connexion |
| MFA | TOTP, jeton partiel puis session complète, pas TOTP anti-rejeu |
| Session | Vérification de l'état du compte et de la session à chaque requête protégée |
| RBAC | Refus par défaut, séparation des cinq rôles et tests de périmètre |
| Périmètre métier | Hôpital, galerie, cas et médecin contrôlés côté serveur |
| Autorisation médicale | Consommation atomique, expiration et second grant séparé pour le résumé |
| Chiffrement | AES-GCM/HKDF, AAD, nonce et version de clé persistés avec le ciphertext |
| Anti-rejeu | Horodatage, fenêtre temporelle, identifiant de requête et cache de replay |
| Journal | Événements d'audit chaînés et vérifiables, sans biométrie brute |
| Entrées HTTP | MIME et taille d'upload bornés, erreurs normalisées, paramètres liés |
| Réponse API | Aucun gabarit, ciphertext, secret ou image biométrique renvoyé |
| En-têtes | CSP, anti-MIME, anti-frame, Referrer-Policy, Permissions-Policy et no-store |
| Données suivies | `git ls-files` ne contient ni secret, ni base locale, ni capture biométrique réelle |

## Résultats d'outillage

- 141 tests de sécurité réussis avec une couverture ciblée de 94 %.
- Bandit ne signale plus d'alerte après annotation du cas B608 examiné.
- Le cas B608 concernait la construction d'une CTE SQL. Les fragments sont
  sélectionnés uniquement par `Role` dans un dictionnaire constant et les
  valeurs variables passent exclusivement par des paramètres SQLite nommés.
  Ce n'est donc pas une concaténation de donnée utilisateur ; la revue et le
  commentaire `nosec B608` sont conservés pour éviter une fausse impression de
  correction silencieuse.
- `pip check` est propre. `pip-audit` n'est pas disponible dans l'environnement
  et doit être exécuté dans la chaîne CI ou de livraison.

## Points de durcissement restant

La réinitialisation mémoire des objets Python ne peut être garantie lorsque des
octets immuables ont été copiés par l'interpréteur. Le module de chiffrement
documente donc un effacement au mieux. Avant production, il faut ajouter une
gestion de secrets externe, une rotation de clés opérée, des limites réseau,
une journalisation centralisée et un pentest indépendant.
