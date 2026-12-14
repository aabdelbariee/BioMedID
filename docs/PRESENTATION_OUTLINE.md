# Plan de présentation et questions de soutenance

Durée indicative : 12 à 15 minutes de présentation, puis démonstration et
questions. Les résultats sont ceux effectivement disponibles dans le dépôt.
Aucune métrique biométrique non mesurée ne doit être annoncée comme un résultat.

## Déroulé proposé

### Diapositive 1 — Problème et motivation

- Une urgence peut nécessiter une proposition d'identité lorsque la personne
  n'est pas immédiatement communicante.
- Le projet étudie la combinaison visage/empreinte dans un hôpital fictif.
- La proposition est une aide expérimentale, jamais une confirmation clinique.

### Diapositive 2 — Objectifs et périmètre académique

- quatre contributions E1 à E4 ;
- données fictives et moteurs injectables ;
- distinction entre preuve d'intégration et performance biométrique ;
- exclusion des captures originales tant que les droits ne sont pas vérifiés.

### Diapositive 3 — Architecture

Présenter le diagramme du rapport technique : dashboard, FastAPI, services,
SecurityServices, moteurs différés et SQLite E2/E4. Expliquer que les contrôles
sont côté serveur et que le navigateur ne choisit ni seuil ni rôle.

### Diapositive 4 — E1 empreinte

- SourceAFIS 3.18.1 sous Java 17 ;
- extraction et comparaison via stdin borné ;
- filtrage des références active ;
- score brut et contrat ModalityScores ;
- absence de conversion en probabilité.

### Diapositive 5 — E2 sécurité

- Argon2id, TOTP, sessions courtes ;
- RBAC, périmètre hospitalier et anti-rejeu ;
- AES-GCM/HKDF pour les références ;
- autorisation de recherche puis seconde autorisation du résumé ;
- audit HMAC vérifiable.

### Diapositive 6 — E3 visage et fusion

- FaceNet/MTCNN chargé à la demande ;
- contrats de scores et calibration côté serveur ;
- modes face_only, fingerprint_only et multimodal ;
- décision candidate non confirmée ou inconclusive ;
- aucune probabilité biométrique inventée.

### Diapositive 7 — E4 application et base

- FastAPI, migrations SQLite, repository et services ;
- patients, galeries, références, cas, résultats et résumés ;
- routes publiques documentées ;
- réponses minimales et erreurs normalisées.

### Diapositive 8 — Interface et démonstration

- dashboard par rôle, graphiques et filtres ;
- responsive, thème clair/sombre, états de chargement ;
- séquence login/MFA, autorisation, recherche, résultat, résumé et audit ;
- fallback si les modèles ou datasets ne sont pas disponibles.

### Diapositive 9 — Méthodologie biométrique

- séparer enrôlement, calibration et test ;
- distinguer 1:1 et 1:N ;
- conserver les partitions et versions de moteurs ;
- rapporter Rank-1, FPIR, FNIR, FAR, FRR, EER avec taille d'échantillon ;
- étiqueter les remappings chimériques comme expérimentaux.

### Diapositive 10 — Résultats vérifiés

- 311 tests backend réussis, 2 ignorés pour données faciales absentes ;
- 141 tests sécurité, couverture ciblée 94 % ;
- 8 tests JavaScript ;
- 4 scénarios Chromium et matrice documentée 12/12 ;
- build Java réussi et pip check propre ;
- métriques réelles Rank-1/FPIR/FNIR/FAR/FRR/EER : non mesurées.

### Diapositive 11 — Limites, vie privée et éthique

- projet non clinique et sans connexion au DMP ;
- droits des jeux originaux à vérifier ;
- absence de charge, capteurs et certification multi-plateforme ;
- secrets et biométrie exclus de Git ;
- questions de base légale, conservation et gouvernance à traiter séparément.

### Diapositive 12 — Conclusion et suite

- architecture intégrée fonctionnelle pour une simulation académique ;
- release conditionnellement prête pour démonstration ;
- prochaines étapes : autorisation des données, calibration indépendante, CI,
  pentest, charge, gestion de secrets et revue éthique.

## Questions et réponses préparées

### 1. Quelle différence entre 1:1 et 1:N ?

Le 1:1 vérifie une revendication contre une référence annoncée. Le 1:N classe
une requête contre plusieurs références autorisées et peut ne produire aucun
candidat. BioMed-ID étudie la recherche 1:N hospitalière ; l'interface garde une
décision inconclusive et ne transforme pas le premier score en identité.

### 2. Qu'est-ce qu'un gabarit biométrique ?

C'est une représentation numérique extraite d'une capture, différente de
l'image originale mais toujours sensible. BioMed-ID la valide, la chiffre avec
AES-GCM/HKDF et ne la renvoie pas dans l'API. Les gabarits ne sont pas des
mots de passe et ne sont pas réversibles par simple hachage.

### 3. Pourquoi SourceAFIS ?

SourceAFIS fournit une comparaison d'empreintes et un score de similarité dans
un moteur Java versionné. Le pont est borné, contrôle les métadonnées et
sépare l'extraction du contrat de scores. La version 3.18.1 et Java 17 sont
fixés par le POM.

### 4. Pourquoi FaceNet ?

FaceNet produit un embedding facial exploitable pour une comparaison cosinus.
MTCNN contribue à la détection. Le modèle est chargé à la demande et les tests
injectent un extracteur déterministe pour éviter de confondre disponibilité du
modèle et qualité de l'API.

### 5. Comment normaliser et fusionner les scores ?

Les adaptateurs portent le sens du score et son type. La fusion n'est activée
qu'avec des profils de calibration validés côté serveur. Les scores SourceAFIS
et faciaux ne sont pas comparés directement et aucun poids n'est choisi par le
navigateur.

### 6. Quelles métriques de fausse identification ?

FPIR mesure la proportion de recherches open-set qui produisent un faux
identifiant ; FNIR mesure les requêtes connues non correctement retournées. FAR
et FRR concernent la vérification, et EER le point d'égalité. Ces métriques
nécessitent un protocole autorisé et ne sont pas mesurées dans cette release.

### 7. Pourquoi chiffrer plutôt que hacher les gabarits ?

La comparaison exige de relire temporairement une représentation protégée.
Un hash seul est à sens unique et ne permettrait pas cette opération. AES-GCM
assure confidentialité et intégrité ; la clé reste hors base et les références
sont déchiffrées uniquement pendant l'appel autorisé.

### 8. Pourquoi une autorisation médicale ?

La recherche biométrique et la lecture d'un résumé médical sont deux actes
distincts. L'autorisation courte est consommée atomiquement pour la recherche,
puis un second grant est exigé pour le résumé. Cette séparation limite le
privilège et rend le parcours auditable.

### 9. Que garantit l'audit ?

Le journal contient des événements expurgés et une chaîne HMAC. L'auditeur peut
vérifier l'intégrité complète, mais ne reçoit pas les clés ni les gabarits. Une
intégrité valide ne prouve pas la véracité clinique du contenu.

### 10. Qu'est-ce qu'un dataset chimérique ?

C'est un mapping expérimental entre modalités ou identités qui ne constitue
pas une preuve d'appariement réel. Les résultats issus d'un tel mapping sont
marqués experimental et non-clinical et ne doivent pas être comparés à une
population hospitalière réelle.

### 11. Quelles limites de vie privée et d'éthique ?

Les captures biométriques et les données médicales sont sensibles. Le dépôt
exclut les jeux non autorisés et utilise des patients fictifs. La base légale,
le consentement, la durée de conservation, les droits des personnes et la
gouvernance DMP demandent une étude spécialisée qui dépasse ce prototype.

### 12. Le projet est-il prêt pour la production ?

Non. Il est conditionnellement prêt pour une démonstration académique
synthétique. Il manque notamment une évaluation biométrique autorisée, une
calibration indépendante, des tests de charge, un pentest, une gestion de
secrets opérée, la qualification de capteurs et une décision réglementaire.

