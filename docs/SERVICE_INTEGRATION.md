# Intégration des services biométriques — Mission 04

## Périmètre

La Mission 04 ajoute une couche d'orchestration Python entre E1 (SourceAFIS),
E2 (authentification, MFA, RBAC, anti-rejeu, autorisations et audit), E3
(FaceNet, contrats de scores, calibration et fusion) et E4 (SQLite chiffré).
Elle ne remplace aucune de ces briques et ne crée pas encore de route FastAPI.
Les interfaces de service peuvent être branchées par les routes futures ou
utilisées directement dans les tests d'intégration.

## Services livrés

| Service | Responsabilités | Sortie publique |
| --- | --- | --- |
| `EnrollmentService` | MFA/RBAC `ENROLL`, contrôle hôpital/galerie, extraction séparée, chiffrement E2 et transaction multi-modalités | identifiants et métadonnées de référence, jamais ciphertext ou gabarit |
| `ReferenceManagementService` | suspension, réactivation, révocation, suppression et liste sous `MANAGE_REFERENCES` | état et métadonnées non sensibles |
| `EmergencyCaseService` | création, lecture et clôture de cas simulés | identifiant de cas et identité temporaire pseudonymes |
| `IdentificationService` | autorisation E2, nonce, références éligibles, déchiffrement transitoire, moteurs E1/E3, décision et résultat serveur | réponse minimale avec `identity_status=unconfirmed` et `result_id` |
| `MedicalSummaryService` | seconde décision médicale et accès au résumé fictif | informations médicales minimales fictives seulement |

## Ordre sécurisé d'une recherche

`IdentificationService.search` valide d'abord l'acteur MFA/RBAC et la portée
du cas. Il récupère uniquement les ciphertexts de la galerie demandée, puis
délègue l'ordre sensible à `run_authorized_search` :

1. contrôle et consommation atomique du nonce ;
2. vérification et consommation atomique de l'autorisation médicale E2 ;
3. déchiffrement transitoire des références actives ;
4. extraction de la capture et comparaison E1/E3 ;
5. adaptation en `ModalityScores`, calibration/fusion et décision ;
6. validation du candidat, persistance dans `search_results` et audit.

Le callback moteur est donc inatteignable lorsqu'une session, un MFA, un rôle,
un nonce ou une autorisation sont invalides. Le service ne consomme pas le
nonce une seconde fois. Les lots visage et empreinte sont séparés par
`modality`, contrôlés par format/version/moteur et liés au même
`patient_id`/`gallery_id`/`hospital_id`.

Les paramètres de calibration expérimentaux restent bloqués par défaut. Pour
un parcours empreinte ou multimodal, un `ValidatedDecisionSettings` et les
profils correspondants doivent être fournis ; le code ne transforme jamais un
score en probabilité d'identité.

## Enrôlement et cycle de vie

Les deux extractions sont réalisées avant la première écriture. Le repository
`register_references_transactional` chiffre chaque modalité avec
`TemplateCrypto.encrypt_template`, révoque les anciennes références si le
remplacement est demandé, puis insère le lot dans une transaction unique.
Une erreur d'extraction, de chiffrement ou de contrainte annule tout le lot.
Les images et octets de gabarit restent dans la mémoire de l'appel ; seules les
métadonnées non sensibles sont renvoyées.

Les transitions suspendu/révoqué/supprimé utilisent les règles de Mission 03.
Une référence supprimée efface son ciphertext, son nonce et sa version de clé.
Les cas reçoivent un identifiant `CASE_*` et une identité temporaire `TMP_*`
fictifs lorsqu'ils ne sont pas fournis. Un résultat inconclusif n'est jamais
associé à un patient.

## Accès au résumé médical

`MedicalSummaryService.request_access` ignore toute décision biométrique fournie
par un client. Il lit `search_results`, exige une décision serveur
`candidate`, demande le grant E2 de seconde décision au médecin, puis crée la
table E4 `summary_access_bindings` liant durablement `grant_id`, `result_id`,
`case_id`, candidat et hôpital. `read_summary` recharge ces éléments, revalide
le grant et ne renvoie que le résumé fictif minimal. L'identité reste
`unconfirmed` et aucun accès n'est accordé à partir d'un score seul.

## Confidentialité et limites

Les réponses des services ne contiennent ni image, ni gabarit, ni ciphertext,
ni clé. Les audits utilisent uniquement les champs expurgés E2 et des codes
d'erreur stables. Python et Java peuvent conserver des copies temporaires de
bytes dans leurs allocateurs ou buffers : le parcours limite la durée de vie et
ne prétend pas garantir un effacement mémoire cryptographique.

Les profils de patients et résumés de démonstration sont fictifs. Aucune
capture originale de visage ou d'empreinte n'est chargée, et aucun dataset
réel n'est requis par ces services.

## Vérifications

Les tests dédiés couvrent l'enrôlement complet, le rollback sur extraction,
l'identification autorisée, la consommation unique d'autorisation, l'absence
d'appel moteur sans autorisation, l'exclusion d'une référence suspendue, les
cas d'urgence, les transitions de référence et le grant résumé lié au résultat
serveur. La suite backend complète est rejouée hors fixture nécessitant les
captures faciales réelles.
