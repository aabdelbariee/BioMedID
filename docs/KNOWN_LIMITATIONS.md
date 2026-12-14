# Limites connues et risques — Mission 07

## Données et biométrie

- Les jeux originaux de visages et d'empreintes de décembre sont exclus tant
  que l'autorisation locale des deux jeux n'est pas confirmée.
- Les métriques Rank-1, FPIR, FNIR, FAR, FRR et EER ne sont pas disponibles pour
  cette exécution.
- Les tests navigateur et plusieurs tests d'API utilisent des fixtures ou des
  doubles synthétiques. Ils démontrent l'intégration, pas la qualité d'un
  capteur ou d'un modèle sur population réelle.
- Aucun lecteur d'empreinte, caméra, pilote matériel ou environnement mobile
  réel n'a été qualifié.

## Exploitation et performance

- Aucun test de charge, de concurrence prolongée, de reprise après panne ou de
  dimensionnement de production n'a été réalisé.
- Le dashboard local s'appuie sur SQLite et un serveur de démonstration ; une
  exploitation multi-instance nécessite une architecture de base et de secrets
  adaptée.
- La compatibilité navigateur vérifiée couvre les scénarios Playwright
  documentés, pas tous les appareils, versions Safari ou lecteurs d'écran.

## Qualité et chaîne de livraison

- Le lint complet historique conserve 63 alertes Ruff hors périmètre des fichiers
  modifiés dans Mission 07.
- `pip-audit` n'était pas installé et l'analyse des vulnérabilités de dépendances
  doit être ajoutée à la CI.
- La réinitialisation mémoire Python est best-effort pour les valeurs immuables.
- Les secrets de démonstration locaux restent ignorés par Git et ne doivent pas
  être réutilisés hors environnement local.

## Statut de risque

Le risque résiduel est acceptable pour une démonstration académique contrôlée,
avec données fictives et accès local. Il est **non acceptable pour un usage
clinique ou une mise en production** sans autorisation des jeux, mesures
biométriques reproductibles, revue sécurité indépendante, tests de charge,
gestion de secrets opérée et validation réglementaire.
