# État du développement au 14 décembre 2026

**Mission 01 réalisée.** Le poste dispose d’une branche d’intégration locale, de trois environnements Python et d’un moteur SourceAFIS reconstruit avec Java 17. Les deux livraisons sont préservées. Le code applicatif, les tests et les dépendances suivis par Git sont ceux du commit `4290fbc`.

| Partie | Disponible et vérifié | Reste à réaliser ou à démontrer |
| --- | --- | --- |
| E1 · Empreinte | Livraison de décembre. Reconstruction Maven, extraction de gabarits depuis un flux PNG, recherche sur galerie active et exécution de l’évaluateur avec des entrées générées. | Import sélectif dans le dépôt. Contrat de galerie protégée, correspondance des identifiants et exécution du protocole sur captures après vérification des droits. |
| E2 · Sécurité | Sur main. Argon2id, TOTP, sessions, cinq rôles, AES-GCM/HKDF avec AAD, anti-rejeu, autorisation médicale, accès séparé au résumé et audit. 139 tests réussis, couverture 96 %. | Relier les contrôles à la base métier, aux vrais moteurs locaux et aux routes du parcours. La preuve HTTP actuelle utilise une application de test. |
| E3 · Visage et fusion | MTCNN/FaceNet, gabarit facial normalisé de 512 float32, cosinus, rejet des cas faibles ou ambigus, contrats de scores, modes dégradés et réponse minimale. Décembre ajoute le remappage, les planchers et la recapture. | Reproduire les essais sur captures autorisées, retrouver ou régénérer les huit fichiers d’entrée du rapport, distinguer la démo chimérique d’une évaluation réellement appariée. |
| E4 · Application | Routeur FastAPI E2, schéma SQLite sécurité et constructeurs de réponses disponibles. Les contrats documentent les échanges. | Point d’entrée ASGI, dépendance de lancement, stockage des patients et références, enrôlement, recherche 1:N, gestion des cas, résumé fictif, parcours frontend et tests de bout en bout. |

## Lecture des résultats pour la prochaine mission

- **Main** possède 256 tests backend collectés dans l’environnement combiné. 254 réussissent et deux essais sur visages s’arrêtent dans leur fixture faute de données dans le clone.
- **Décembre** possède 304 tests backend collectés dans la copie d’exécution. 298 réussissent, deux exigent des visages et quatre exigent des exports de métriques absents du ZIP. Les résultats sur les deux arbres se recouvrent.
- **Données**. Le mapping attendu est présent pour cinq identités fictives. L’autorisation d’utiliser les captures de visages et d’empreintes reste à vérifier. Les résultats historiques sur doigts connus/inconnus et les trois scénarios de la démo n’ont pas été reproduits sur ces captures.
- **Décision pour la Mission 02**. L’intégration du code et la vérification de non-régression sur entrées synthétiques peuvent démarrer. L’évaluation réelle demeure en attente de droits d’usage établis. La mise en service d’un parcours applicatif intégré dépend encore d’E4.

Le [journal d’audit](BASELINE_AUDIT.md) donne les preuves et les limites. Le [guide de reproduction](ENVIRONMENT_SETUP.md) fournit les commandes. Le [plan d’intégration](INTEGRATION_PLAN.md) décrit les dépendances et les critères de sortie proposés.
