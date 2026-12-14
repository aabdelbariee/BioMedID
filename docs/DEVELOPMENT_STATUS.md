# État du développement au 14 décembre 2026

## Mission 08 — documentation finale, packaging et préparation de release

La documentation de remise est maintenant complète : README professionnel,
rapport technique final avec diagrammes Mermaid, guide de démonstration, plan
de présentation et questions de soutenance, scripts d'installation macOS/Linux
et PowerShell, manifesteur et rapport final de release. Le packaging exclut
explicitement secrets, bases locales, caches, poids de modèles, résultats
d'évaluation et datasets non autorisés.

La plateforme effectivement vérifiée reste macOS Intel x86_64 avec Python 3.12,
Java 17 et Maven 3.9. Linux et Windows disposent d'un parcours documenté mais
n'ont pas été exécutés dans cette release. Les métriques biométriques réelles ne
sont pas déclarées : l'autorisation des deux jeux originaux reste à vérifier.
La décision est conditionnellement prête pour une remise et une démonstration
universitaire synthétique. Le détail est dans [FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md).

## Mission 07 — tests complets, validation et durcissement

La validation de l'application a été exécutée après analyse de l'architecture,
des contrats API, des tests existants et des parcours frontend. La suite
backend complète termine avec **311 tests réussis et 2 tests ignorés** lorsque
les captures faciales réelles non autorisées sont absentes. Les tests de
sécurité comptent 141 réussites avec une couverture ciblée de 94 %, les tests
JavaScript 8 réussites et les scénarios navigateur Chromium 4 réussites. La
matrice Chromium/Firefox/WebKit documentée lors de la Mission 06 reste à 12/12.

Un nouveau test vérifie la création, le chiffrement et la relecture d'une
référence après redémarrage complet de l'application. Les contrôles Argon2id,
TOTP anti-rejeu, sessions, RBAC, périmètres d'hôpital, autorisations médicales,
AES-GCM/HKDF, journal d'audit, limites d'upload et en-têtes de sécurité ont été
revus. Bandit ne signale plus d'alerte après revue du faux positif B608 sur la
projection SQL constante du dashboard ; `pip check` est propre.

Les rapports détaillés sont [TEST_REPORT.md](TEST_REPORT.md),
[SECURITY_VALIDATION.md](SECURITY_VALIDATION.md),
[BIOMETRIC_EVALUATION.md](BIOMETRIC_EVALUATION.md),
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) et
[BUGFIX_CHANGELOG.md](BUGFIX_CHANGELOG.md). Les données biométriques originales
restent exclues tant que l'autorisation d'évaluation locale des deux jeux n'est
pas établie. Les métriques Rank-1, FPIR, FNIR, FAR, FRR et EER ne sont donc pas
déclarées. La décision de sortie est **conditionnellement prête pour une
démonstration universitaire synthétique**, sans aptitude clinique ou production.

## Mission 06 — frontend professionnel et expérience intégrée

Le frontend est maintenant une interface statique HTML5/CSS3/JavaScript ES
modules servie par la même application FastAPI. Il ne dépend d’aucun framework
lourd et utilise exclusivement les endpoints réels documentés dans
`docs/API_REFERENCE.md`. La langue d’interface est le français et un bandeau
visible rappelle le caractère académique, fictif et non clinique du prototype.

Les cinq rôles disposent d’un espace séparé : création et enrôlement de patients
fictifs, création de cas et recherche autorisée, décisions médicales distinctes
avec accès conditionnel au résumé, gouvernance des comptes/références et journal
d’audit filtrable. La navigation par rôle n’est qu’une aide visuelle : MFA,
RBAC, périmètre hospitalier et anti-rejeu restent vérifiés côté serveur.

Le client API natif gère JSON, multipart, Bearer en mémoire après MFA,
`X-Request-Id`/`X-Timestamp`, timeout/annulation et les erreurs normalisées. Les
jetons ne sont jamais placés dans une URL ou un stockage persistant. Les
fichiers biométriques restent dans la requête en mémoire et aucun gabarit,
ciphertext, secret ou donnée confidentielle n’est rendu au navigateur. Les
résultats affichent systématiquement `Identité candidate non confirmée`, le type
réel de score et les motifs inconclusifs sans convertir un score en probabilité.

FastAPI sert `frontend/` à la racine et applique des en-têtes CSP, anti-frame,
anti-MIME, referrer et permissions. Le design fournit les thèmes clair/sombre,
la navigation responsive, les états de chargement/vide/erreur, les labels,
focus visibles et tableaux adaptés aux petits écrans. Le guide complet et les
limites de l’API sont décrits dans [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).

Le [tableau de bord](screenshots/dashboard.png) propose quatre indicateurs par
rôle, deux séries sur 7 ou 30 jours UTC, une vue tabulaire, un accès rapide
aux objets autorisés et un état des services. Les données proviennent de
`GET /dashboard/overview` et `GET /health`. La consultation médicale passe
par `GET /emergencies/{case_id}/review`. Le serveur vérifie l’intégrité du
journal consulté par l’auditeur.

Le [rapport de validation](FRONTEND_REPORT.md) regroupe neuf captures sur
données synthétiques, les vérifications Node, les parcours Playwright sous
Chromium, Firefox et WebKit et la suite de régression Python. Le
[nouvel audit du dashboard](DASHBOARD_AUDIT.md) détaille les anomalies
reproduites, leurs corrections et les tests associés. Les jeux biométriques originaux
restent exclus tant que les autorisations sont à vérifier.

## Mission 05 — Backend FastAPI et API REST complète

La cinquième mission est intégrée dans `backend.app.main` avec une factory
`create_app` testable et la commande de production
`python -m uvicorn backend.app.main:app`. Le cycle de vie ouvre et ferme une
base SQLite combinant E2/E4, réutilise les services d'enrôlement, de cas,
d'identification, de résumé et de cycle de vie des références, et conserve les
routes de sécurité E2.

Les routes patients, urgences, recherche autorisée, résumé médical, références,
session et santé sont documentées dans `docs/API_REFERENCE.md`. Les uploads
sont limités en taille et en MIME ; aucune réponse HTTP ne contient de gabarit,
de ciphertext, de secret ou de donnée biométrique brute. Les erreurs sont
normalisées et l'identité biométrique reste `unconfirmed`.

Les moteurs faciaux et empreintes sont injectables et chargés à la demande,
ce qui permet les tests synthétiques sans données personnelles. La dépendance
`python-multipart` est utilisée pour les formulaires contrôlés et `uvicorn`
pour le démarrage local. La suite complète compte désormais 299 tests réussis
et 2 tests faciaux réels ignorés proprement lorsque les captures autorisées ne
sont pas disponibles. L'audit transversal a aussi renforcé la validation des
horodatages anti-rejeu, le périmètre hospitalier des cas, la limite stderr du
processus Java et le chargement unique du moteur facial.

## Mission 04 — orchestration sécurisée réalisée localement

Les services `EnrollmentService`, `ReferenceManagementService`,
`EmergencyCaseService`, `IdentificationService` et `MedicalSummaryService`
relient maintenant E1/E2/E3 au stockage E4. Les contrôles MFA/RBAC, la portée
hôpital/galerie, l'ordre anti-rejeu → autorisation → déchiffrement → moteur,
la persistance des résultats et le second grant médical sont orchestrés sans
exposer de biométrie. Les paramètres expérimentaux restent bloqués par défaut.

Le lien serveur `summary_access_bindings` rattache chaque accès résumé à un
résultat candidat stocké ; une décision inconclusive ne peut pas ouvrir de
résumé. Le rapport est dans [SERVICE_INTEGRATION.md](SERVICE_INTEGRATION.md).
Les 9 tests de services et les 292 tests backend hors fixture de visage réelle
passent ; aucune donnée originale de décembre n'a été utilisée.

Les routes FastAPI sont désormais câblées par la Mission 05 ; le frontend reste
hors périmètre de cette mission.

## Mission 03 — persistance métier réalisée localement

Le schéma E4 est maintenant ajouté à côté du schéma E2 existant, sans
remplacement des tables de sécurité. `backend/app/database.py` initialise les
deux couches avec migrations versionnées, clés étrangères, WAL et délai
d’attente SQLite. Le dépôt `StorageRepository` gère les hôpitaux fictifs,
patients, galeries, références biométriques chiffrées par `TemplateCrypto`,
cas, résultats et résumés fictifs.

Les références ne persistent jamais d’image ou de gabarit en clair. Les
références actives sont uniques par patient/galerie/modalité ; le remplacement
est transactionnel et les statuts suspendu/révoqué/supprimé sont distingués.
Un seed local crée cinq patients fictifs sans enrôler de dataset biométrique.
Le rapport est dans [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).
Les 12 tests dédiés, les 139 tests E2 et les 283 tests backend hors fixture de
visage réelle passent ; Bandit ne signale aucun problème sur cette couche.

La construction des routes FastAPI et le parcours E4 complet restent hors de
cette mission. Les données originales de décembre n’ont pas été utilisées.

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

Le commit de la Mission 02 était local uniquement ; cette note décrit l’état
au moment de sa clôture. La Mission 03 documentée ci-dessus a depuis été
publiée sur le fork personnel ; le commit de la Mission 04 reste local jusqu’à
une demande explicite de publication.

**Mission 01 réalisée.** Le poste dispose d’une branche d’intégration locale, de trois environnements Python et d’un moteur SourceAFIS reconstruit avec Java 17. Les deux livraisons sont préservées. Le code applicatif, les tests et les dépendances suivis par Git sont ceux du commit `4290fbc`.

| Partie | Disponible et vérifié | Reste à réaliser ou à démontrer |
| --- | --- | --- |
| E1 · Empreinte | Intégration sélective terminée. SourceAFIS 3.18.1, extraction PNG/TIFF, comparaison de gabarits en mémoire, filtrage du cycle de vie, contrat `ModalityScores`, évaluateur open-set et smoke test synthétique. | Exécuter l’évaluation sur captures originales uniquement après vérification des droits ; calibrer ensuite les seuils sur une validation séparée. |
| E2 · Sécurité | Sur main. Argon2id, TOTP, sessions, cinq rôles, AES-GCM/HKDF avec AAD, anti-rejeu, autorisation médicale, accès séparé au résumé et audit. 139 tests réussis, couverture 96 %. | Relier les contrôles à la base métier, aux vrais moteurs locaux et aux routes du parcours. La preuve HTTP actuelle utilise une application de test. |
| E3 · Visage et fusion | MTCNN/FaceNet, gabarit facial normalisé de 512 float32, cosinus, rejet des cas faibles ou ambigus, contrats de scores, modes dégradés et réponse minimale. Décembre ajoute le remappage, les planchers et la recapture. | Reproduire les essais sur captures autorisées, retrouver ou régénérer les huit fichiers d’entrée du rapport, distinguer la démo chimérique d’une évaluation réellement appariée. |
| E4 · Application | Schémas SQLite E2 + E4, migrations, dépôt transactionnel, services d’enrôlement/recherche/cas/résumé et seed de patients fictifs. | Point d’entrée ASGI, routes d’enrôlement/recherche, parcours frontend et tests HTTP de bout en bout. |

## Lecture des résultats pour la prochaine mission

- **Référence Mission 01** : main possédait 256 tests backend collectés dans l’environnement combiné, dont 254 réussissaient ; deux essais sur visages s’arrêtaient dans leur fixture faute de données dans le clone.
- **Après Mission 02** : 271 tests backend passent dans l’environnement combiné en excluant le test d’intégration visage dépendant de données absentes ; les 139 tests E2 passent séparément. Les 53 tests E1 historiques de décembre rejoués sur le code intégré passent également.
- **Décembre** possède 304 tests backend collectés dans la copie d’exécution. 298 réussissent, deux exigent des visages et quatre exigent des exports de métriques absents du ZIP. Les résultats sur les deux arbres se recouvrent.
- **Données**. Le mapping attendu est présent pour cinq identités fictives. L’autorisation d’utiliser les captures de visages et d’empreintes reste à vérifier. Les résultats historiques sur doigts connus/inconnus et les trois scénarios de la démo n’ont pas été reproduits sur ces captures.
- **Décision pour la Mission 02**. L’intégration du code et la vérification de non-régression sur entrées synthétiques sont réalisées. L’évaluation réelle demeure en attente de droits d’usage établis. La mise en service d’un parcours applicatif intégré dépend encore d’E4.

Le [journal d'audit](BASELINE_AUDIT.md) donne les preuves et les limites. Le [guide de reproduction](ENVIRONMENT_SETUP.md) fournit les commandes. Le [plan d'intégration](INTEGRATION_PLAN.md) décrit les dépendances et les critères de sortie proposés.
