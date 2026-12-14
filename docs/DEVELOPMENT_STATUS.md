# État du développement au 14 décembre 2026

## Mission 02 — intégration E1 réalisée localement

L’intégration sélective de la livraison de décembre est terminée sur
`feat/final-integration`, sans toucher à l’implémentation E2. E1 dispose
désormais d’un chemin applicatif de comparaison de gabarits SourceAFIS en
mémoire (`match_fingerprint_templates`) et d’un pont Java 17 borné par stdin.
Les parcours de galerie par fichiers restent isolés aux évaluations
expérimentales. Les références `suspended`, `revoked` et `deleted` sont
exclues, les métadonnées de moteur sont contrôlées, les scores restent bruts et
le contrat commun `ModalityScores` est produit par l’adaptateur E1.

Le build Maven et un smoke test sur PNG synthétiques sont réussis. Dix-sept
tests ciblés couvrent le protocole mémoire, les erreurs de processus, la
validation des gabarits, le contrat de scores, la qualité et le cycle de vie.
Les captures originales de visages et d’empreintes de décembre n’ont pas été
utilisées : l’autorisation locale des deux jeux est encore à vérifier. Le
rapport détaillé est dans [E1_FINGERPRINT_ENGINE.md](E1_FINGERPRINT_ENGINE.md)
et le journal des fichiers dans [INTEGRATION_CHANGELOG.md](INTEGRATION_CHANGELOG.md).

Le commit de cette mission sera local uniquement. Aucun push ni démarrage de la
Mission 03 n’est autorisé à ce stade.

**Mission 01 réalisée.** Le poste dispose d’une branche d’intégration locale, de trois environnements Python et d’un moteur SourceAFIS reconstruit avec Java 17. Les deux livraisons sont préservées. Le code applicatif, les tests et les dépendances suivis par Git sont ceux du commit `4290fbc`.

| Partie | Disponible et vérifié | Reste à réaliser ou à démontrer |
| --- | --- | --- |
| E1 · Empreinte | Intégration sélective terminée. SourceAFIS 3.18.1, extraction PNG/TIFF, comparaison de gabarits en mémoire, filtrage du cycle de vie, contrat `ModalityScores`, évaluateur open-set et smoke test synthétique. | Exécuter l’évaluation sur captures originales uniquement après vérification des droits ; calibrer ensuite les seuils sur une validation séparée. |
| E2 · Sécurité | Sur main. Argon2id, TOTP, sessions, cinq rôles, AES-GCM/HKDF avec AAD, anti-rejeu, autorisation médicale, accès séparé au résumé et audit. 139 tests réussis, couverture 96 %. | Relier les contrôles à la base métier, aux vrais moteurs locaux et aux routes du parcours. La preuve HTTP actuelle utilise une application de test. |
| E3 · Visage et fusion | MTCNN/FaceNet, gabarit facial normalisé de 512 float32, cosinus, rejet des cas faibles ou ambigus, contrats de scores, modes dégradés et réponse minimale. Décembre ajoute le remappage, les planchers et la recapture. | Reproduire les essais sur captures autorisées, retrouver ou régénérer les huit fichiers d’entrée du rapport, distinguer la démo chimérique d’une évaluation réellement appariée. |
| E4 · Application | Routeur FastAPI E2, schéma SQLite sécurité et constructeurs de réponses disponibles. Les contrats documentent les échanges. | Point d’entrée ASGI, dépendance de lancement, stockage des patients et références, enrôlement, recherche 1:N, gestion des cas, résumé fictif, parcours frontend et tests de bout en bout. |

## Lecture des résultats pour la prochaine mission

- **Référence Mission 01** : main possédait 256 tests backend collectés dans l’environnement combiné, dont 254 réussissaient ; deux essais sur visages s’arrêtaient dans leur fixture faute de données dans le clone.
- **Après Mission 02** : 271 tests backend passent dans l’environnement combiné en excluant le test d’intégration visage dépendant de données absentes ; les 139 tests E2 passent séparément. Les 53 tests E1 historiques de décembre rejoués sur le code intégré passent également.
- **Décembre** possède 304 tests backend collectés dans la copie d’exécution. 298 réussissent, deux exigent des visages et quatre exigent des exports de métriques absents du ZIP. Les résultats sur les deux arbres se recouvrent.
- **Données**. Le mapping attendu est présent pour cinq identités fictives. L’autorisation d’utiliser les captures de visages et d’empreintes reste à vérifier. Les résultats historiques sur doigts connus/inconnus et les trois scénarios de la démo n’ont pas été reproduits sur ces captures.
- **Décision pour la Mission 02**. L’intégration du code et la vérification de non-régression sur entrées synthétiques sont réalisées. L’évaluation réelle demeure en attente de droits d’usage établis. La mise en service d’un parcours applicatif intégré dépend encore d’E4.

Le [journal d’audit](BASELINE_AUDIT.md) donne les preuves et les limites. Le [guide de reproduction](ENVIRONMENT_SETUP.md) fournit les commandes. Le [plan d’intégration](INTEGRATION_PLAN.md) décrit les dépendances et les critères de sortie proposés.
