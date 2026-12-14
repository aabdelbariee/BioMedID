# Rapport technique final — BioMed-ID

Date : 14 décembre 2026  
Version de travail : feat/final-integration  
Contexte : projet académique ENSET Mohammedia, module confiance numérique et
accès biométrique.

## 1. Introduction et périmètre

BioMed-ID étudie une identification biométrique multimodale dans une urgence
hospitalière simulée. Le système combine une recherche 1:N par empreinte, une
recherche faciale, une fusion de scores, des contrôles de sécurité et un accès
à un résumé médical fictif soumis à une seconde autorisation.

Le projet ne connecte aucune identité officielle, ne remplace pas le DMP
marocain et ne fournit pas de décision clinique. Une proposition biométrique
est affichée comme identité candidate non confirmée. Les conclusions juridiques
sont volontairement limitées à l'analyse indépendante déjà documentée dans les
contrats du projet ; les droits d'usage des captures originales et les
exigences réglementaires d'un futur déploiement restent des questions ouvertes.

## 2. Objectifs et périmètre académique

Les objectifs sont :

1. comparer des modalités biométriques dans un protocole expérimental contrôlé ;
2. conserver les références biométriques chiffrées et séparer les responsabilités ;
3. imposer MFA, RBAC, anti-rejeu et autorisations médicales côté serveur ;
4. exposer une API et un dashboard reproduisant un parcours hospitalier fictif ;
5. documenter les métriques, les limites scientifiques et la reproductibilité.

Les tests synthétiques démontrent l'intégration et les invariants de sécurité.
Ils ne constituent pas une validation statistique sur une population réelle.

## 3. Exigences fonctionnelles

- créer des patients, galeries et références biométriques fictifs ;
- enrôler une capture faciale et/ou une empreinte lorsque le moteur est installé ;
- créer un cas d'urgence et obtenir une autorisation médicale à durée limitée ;
- exécuter une recherche visage, empreinte ou multimodale 1:N ;
- persister un résultat avec score brut, type de score, mode et motif ;
- présenter un candidat sans le transformer en identité confirmée ;
- réserver le résumé médical à une seconde décision ;
- suspendre, révoquer ou supprimer une référence ;
- vérifier le journal d'audit et son intégrité ;
- afficher des indicateurs de dashboard bornés au rôle et à l'hôpital.

## 4. Exigences non fonctionnelles

- aucune biométrie brute, clé ou ciphertext dans les réponses API ou les logs ;
- chiffrement authentifié, paramètres liés et limites d'upload ;
- séparation des environnements et injection des moteurs pour les tests ;
- réponses d'erreur normalisées, en-têtes HTTP défensifs et absence de cache des
  réponses sensibles ;
- fonctionnement reproductible sur la plateforme effectivement vérifiée ;
- documentation des dépendances, des données et des limites ;
- compatibilité responsive et accessibilité de base du dashboard.

## 5. Architecture globale

~~~mermaid
flowchart LR
    B[Dashboard HTML/CSS/JS] -->|Bearer + request nonce| A[FastAPI]
    A --> R[Routeurs API]
    R --> S[Services métier]
    S --> SEC[SecurityServices]
    SEC --> AUTH[Argon2id / TOTP / RBAC / anti-rejeu]
    SEC --> CRYPTO[AES-GCM/HKDF + audit HMAC]
    S --> BIO[Biometric adapters]
    BIO --> FACE[FaceNet / MTCNN chargé à la demande]
    BIO --> FP[Java 17 + SourceAFIS 3.18.1]
    S --> DB[(SQLite E2 + E4)]
    DB --> REF[Références chiffrées]
~~~

Le point d'entrée est backend.app.main:create_app. Les dépendances peuvent être
injectées pour les tests ; en usage local les moteurs sont chargés à l'appel.
Les contrôleurs ne décident pas de l'autorisation en fonction de l'interface :
le serveur déduit le rôle, l'hôpital et l'identité de la session.

## 6. E1 — empreinte digitale

Le module backend/app/biometrics/fingerprint.py valide les images PNG/TIFF,
lance le JAR en mémoire ou via le protocole stdin borné et parse un classement
strict. Le pont Java utilise SourceAFIS 3.18.1 sous Java 17. Le module lifecycle
exclut les références suspended, revoked et deleted. fingerprint_adapter.py
convertit le résultat en ModalityScores, sans convertir le score SourceAFIS en
probabilité.

~~~mermaid
sequenceDiagram
    participant API
    participant E2 as Sécurité
    participant FP as Fingerprint service
    participant J as Java SourceAFIS
    participant DB as SQLite

    API->>E2: requête avec MFA, nonce et autorisation
    E2->>DB: sélectionner références actives et hôpital
    DB-->>FP: références déchiffrées transitoirement
    FP->>J: gabarit + références via stdin borné
    J-->>FP: classement de scores bruts
    FP-->>API: résultat minimal, identité unconfirmed
    FP->>DB: persister résultat et audit
~~~

Le build Maven contrôlé a réussi. Les évaluations open-set restent
expérimentales et doivent séparer enrôlement, calibration et test.

## 7. E2 — sécurité et cryptographie

Les mots de passe sont hachés par Argon2id. Le login produit un jeton partiel,
puis la vérification TOTP délivre une session courte. Les requêtes sensibles
vérifient le rôle, l'état du compte, la portée hospitalière, l'horodatage et le
nonce unique. Les autorisations de recherche sont consommées atomiquement. Un
grant distinct protège la lecture du résumé.

Les références sont chiffrées par AES-GCM/HKDF avec AAD, nonce et version de
clé. Le journal d'audit est chaîné par HMAC et son intégrité est recalculée pour
l'auditeur. Les réponses sont minimales et les en-têtes incluent CSP,
anti-frame, anti-MIME, Referrer-Policy et Permissions-Policy.

~~~mermaid
sequenceDiagram
    participant U as Utilisateur
    participant API
    participant MFA as Auth/TOTP
    participant AUD as Audit
    participant DB

    U->>API: POST /auth/login
    API->>MFA: vérifier Argon2id et compte
    MFA-->>U: partial_token
    U->>API: POST /auth/mfa/verify
    API->>MFA: vérifier TOTP + anti-rejeu
    MFA-->>U: session Bearer
    API->>AUD: succès ou refus expurgé
    AUD->>DB: événement HMAC chaîné
~~~

Les tests de sécurité Mission 07 comptent 141 réussites avec 94 % de couverture
ciblée. Bandit est propre après revue du faux positif B608 sur une allow-list SQL
constante. Le résultat n'est ni un pentest ni une homologation.

## 8. E3 — visage, fusion et décisions

FaceNet/MTCNN produit un gabarit facial normalisé. Les adaptateurs produisent un
contrat de scores commun avec le type et le sens du score. Les décisions
inconclusives, les planchers par modalité et les cas ambigus sont conservés.
La fusion n'est autorisée qu'avec des profils validés côté serveur ; aucun seuil
ou poids n'est fourni par le navigateur.

~~~mermaid
flowchart TD
    Q[Captures de requête] --> VF[Validation image]
    VF --> EF[Extraction visage]
    VF --> PF[Extraction empreinte]
    EF --> SF[Scores visage]
    PF --> SP[Scores empreinte]
    SF --> N[Contrats et calibration validée]
    SP --> N
    N --> F[Fusion / décision]
    F --> D{Décision}
    D -->|candidate| C[Identité candidate non confirmée]
    D -->|inconclusive| I[Résultat inconclusif]
~~~

Les métriques biométriques réelles de cette release ne sont pas mesurées. Les
captures de décembre restent exclues car l'autorisation d'évaluation locale des
deux jeux n'est pas établie.

## 9. E4 — base et intégration applicative

SQLite regroupe les couches sécurité et métier avec migrations, clés étrangères,
WAL et délai d'attente. Les tables principales sont hospitals, patients,
galleries, biometric_references, emergency_cases, search_results,
medical_summaries, summary_access_bindings, staff, search_authorizations,
summary_access_grants, request_nonces et audit_events.

~~~mermaid
erDiagram
    HOSPITALS ||--o{ PATIENTS : contains
    HOSPITALS ||--o{ GALLERIES : owns
    PATIENTS ||--o{ BIOMETRIC_REFERENCES : has
    GALLERIES ||--o{ BIOMETRIC_REFERENCES : stores
    HOSPITALS ||--o{ EMERGENCY_CASES : receives
    EMERGENCY_CASES ||--o{ SEARCH_RESULTS : produces
    STAFF ||--o{ SEARCH_AUTHORIZATIONS : grants
    EMERGENCY_CASES ||--o{ SEARCH_AUTHORIZATIONS : protects
    SEARCH_RESULTS ||--o{ SUMMARY_ACCESS_BINDINGS : binds
    SUMMARY_ACCESS_GRANTS ||--o{ SUMMARY_ACCESS_BINDINGS : opens
    PATIENTS ||--o{ MEDICAL_SUMMARIES : owns
~~~

Le test de redémarrage ajouté en Mission 07 crée un patient, enrôle une capture
synthétique, vérifie le ciphertext puis relit la référence après un nouveau
démarrage et une nouvelle étape TOTP.

## 10. API et interfaces

Les routes principales sont :

- authentification : POST /auth/login, POST /auth/mfa/verify, GET /auth/me ;
- patients : POST /patients, GET /patients/{patient_id},
  POST /patients/{patient_id}/enroll ;
- urgences : POST /emergencies, GET /emergencies/{case_id},
  POST /emergencies/authorizations, POST /emergencies/search ;
- décision médicale : GET /emergencies/{case_id}/review,
  POST /emergencies/{case_id}/summary-access,
  GET /emergencies/{case_id}/summary ;
- références : PATCH /references/{reference_id}/status,
  DELETE /references/{reference_id} ;
- dashboard : GET /dashboard/overview?days=7 ou 30 ;
- audit : GET /audit/events, réservé à l'auditeur ;
- santé : GET /health.

Le dashboard statique en français propose les cinq rôles, les états de
chargement/vide/erreur, la navigation responsive, le mode sombre, les graphiques
et les filtres. Le Bearer reste en mémoire du navigateur et la préférence de
thème est la seule donnée persistée.

## 11. Méthodologie d'évaluation

Le protocole biométrique attendu sépare les sujets d'enrôlement, de calibration
et de test. Il doit rapporter Rank-1, FPIR, FNIR et les métriques de vérification
FAR, FRR et EER avec la taille de l'échantillon et la version des moteurs. Les
remappings chimériques sont étiquetés experimental et non-clinical.

Cette release vérifie les contrats, les erreurs, les limites et l'intégration
sur fixtures synthétiques. Elle ne présente pas de métrique réelle manquante :

| Résultat | Statut |
| --- | --- |
| Rank-1, FPIR, FNIR | non mesurés dans cette release |
| FAR, FRR, EER | non mesurés dans cette release |
| 24/24 connus, 8/8 inconnus | résultat historique synthétique documenté, non reproduit sur captures originales |
| CHIMERIC_DEMO_OK=3/3 | contrôle historique/attendu sur protocole fictif |

## 12. Preuves de tests

- 311 tests backend réussis et 2 tests réels ignorés proprement ;
- 141 tests sécurité et 94 % de couverture ciblée ;
- 8 tests JavaScript ;
- 4 scénarios Chromium après chargement Playwright ;
- 12/12 scénarios de matrice Chromium/Firefox/WebKit documentés pour Mission 06 ;
- Ruff ciblé sans erreur, Bandit sans alerte résiduelle et pip check propre ;
- build Maven Java 17 réussi lors des missions précédentes ;
- absence de secret, base locale ou capture biométrique réelle suivie par Git.

## 13. Démonstration

La démonstration recommandée utilise les patients et comptes fictifs générés par
scripts/seed_demo_patients.py. Elle montre l'authentification, le dashboard,
l'enrôlement si un modèle et une capture autorisée sont disponibles, la demande
d'autorisation, la recherche, le candidat non confirmé, le refus inconclusif, la
seconde autorisation du résumé, la suspension d'une référence et la vérification
d'audit.

Si FaceNet, le JAR ou un dataset autorisé est indisponible, présenter le
dashboard, l'API /health, les tests avec doubles injectables et les contrats
d'erreur. Il faut alors annoncer explicitement qu'il s'agit d'une démonstration
d'intégration synthétique.

## 14. Vie privée, éthique et limites

Les données biométriques sont sensibles et les données médicales sont fictives.
Le dépôt exclut les jeux non autorisés, les gabarits, les logs bruts et les
secrets. Les questions de base légale, consentement, durée de conservation,
responsable de traitement, interopérabilité DMP et qualification clinique ne
sont pas tranchées par ce projet et nécessitent une analyse spécialisée.

Les limites incluent l'absence de tests de charge, de lecteurs matériels, de
validation multi-instance, de mesures biométriques autorisées et de certification
Linux/Windows. La réinitialisation mémoire Python reste best-effort pour les
objets immuables.

## 15. Améliorations futures

- obtenir et archiver les autorisations de données avant toute évaluation réelle ;
- calibrer les seuils sur un jeu indépendant et publier des intervalles ;
- ajouter CI multi-plateforme, pip-audit et tests de charge ;
- remplacer SQLite par une base opérée si le périmètre le justifie ;
- intégrer gestion de secrets, rotation de clés, observabilité et sauvegardes ;
- qualifier capteurs, PAD, accessibilité et navigateurs supplémentaires ;
- soumettre les choix de traitement à une revue éthique et réglementaire.

## 16. Conclusion

L'architecture intégrée est fonctionnelle pour un prototype académique contrôlé.
La version est documentée, testée sur son environnement de référence et
conditionnellement prête pour une soutenance ou une démonstration synthétique.
La performance biométrique réelle, la conformité réglementaire et la readiness
clinique restent explicitement hors décision.

