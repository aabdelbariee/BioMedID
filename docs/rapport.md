# BioMed-ID — Identification biométrique d'urgence pour un hôpital

**Cas d'usage : patient inconscient, sans papiers, recherche 1:N dans la galerie
consentante d'un seul hôpital.**

Prototype académique. Projet de biométrie et sécurité. Version portée depuis la
base « BioMed-ID / sécurité ».

---

## 1. Résumé

Un patient arrive aux urgences **inconscient et sans papiers**. Pour accélérer
l'accès à ses **alertes vitales** (allergies, traitements critiques), l'hôpital
propose — **sans jamais y conditionner les soins** — de le rapprocher des
**patients déjà enrôlés volontairement** du **même hôpital**, par une recherche
biométrique **1:N** (visage + empreinte).

Le système ne « reconnaît » jamais quelqu'un de façon certaine : il renvoie
toujours une proposition **non confirmée**, parmi quatre issues contrôlées :
**candidat non confirmé**, **non concluant**, **désaccord**, **ambigu**. La
décision finale appartient au **médecin**, distinct de l'agent qui réalise la
capture.

Les gabarits biométriques bruts ne sont **jamais stockés** : on conserve des
**BioHash** (projection aléatoire dérivée d'une **clé secrète propre à
l'hôpital**, puis binarisation), **chiffrés au repos** (AES-256-GCM). Un BioHash
produit avec une clé n'est **pas comparable** à celui d'une autre clé :
révocable, non ré-identifiable hors de l'hôpital.

Les mesures de performance réelles exigent LFW + FVC2002 + FaceNet ; dans
l'environnement de développement elles restent **« à mesurer »** (aucun chiffre
inventé). Le harnais d'évaluation et son protocole sont, eux, en place et testés.

---

## 2. Contexte et problème

Aux urgences, l'absence d'identité fiable d'un patient inconscient retarde la
connaissance d'informations **vitales** : allergies médicamenteuses, traitement
anticoagulant, pathologie chronique. Les papiers peuvent manquer ; l'entourage
être absent.

**Problème.** Peut-on aider le médecin à retrouver **rapidement** le dossier d'un
patient **déjà connu de l'hôpital**, sans jamais faire dépendre les soins d'une
machine, et en respectant strictement le consentement et la vie privée ?

**Parti pris.** Le système est une **aide**, pas une autorité. Il ne décide pas
de l'identité ; il **propose**. Toute proposition est **non confirmée** et doit
être validée humainement. En l'absence de correspondance, le patient reçoit une
**identité temporaire** et les soins se poursuivent normalement.

---

## 3. Périmètre

### 3.1 Ce qui est dans le périmètre

- **Un seul hôpital fictif** d'une grande ville marocaine.
- **Recherche 1:N** : une capture d'urgence comparée à la **galerie** des
  patients **enrôlés volontairement** de **ce** hôpital.
- Deux modalités : **visage** (FaceNet) et **empreinte** (FingerCode), **fusion**
  au niveau des scores.
- Quatre issues possibles, jamais une « identité certaine ».

### 3.2 Pourquoi 1:N (et pas 1:1)

En 1:1, il faudrait déjà **savoir** qui est le patient pour vérifier — précisément
ce qui manque ici. Le besoin réel est **identificatoire** : retrouver un dossier
parmi N. Le 1:1 (vérification) est renvoyé en **perspective** (§12).

### 3.3 Pourquoi un seul hôpital

- **Juridiquement** plus simple : un seul responsable de traitement, une seule
  base de consentements, une **clé BioHash** unique.
- **Techniquement** : pas de partage de gabarits entre entités, donc pas de
  ré-identification inter-établissements (unlinkability par construction).
- Le champ `hospital_id` **existe** partout dans le modèle, mais le
  multi-hôpital n'est **pas implémenté** : c'est une perspective (§12).

---

## 4. Acteurs et séparation des rôles

| Rôle | Fait quoi | Ne peut pas |
|---|---|---|
| **Agent d'enrôlement** | Recueille le consentement, capture, crée les références | Autoriser une recherche d'urgence ; administrer les comptes |
| **Agent des urgences** | Réalise la **capture** du patient inconscient | Autoriser lui-même la recherche |
| **Médecin** | **Autorise** la recherche (décision 1) ; décide de l'accès au résumé (décision 2) | Capturer et s'auto-désigner comme agent |
| **Administrateur** | Gère les comptes et le cycle de vie des références | Enrôler des patients |
| **Auditeur** | Lit le journal d'audit (expurgé) | Modifier quoi que ce soit |

**Principe clé (séparation des pouvoirs).** Le compte qui **autorise** (médecin)
est **différent** du compte qui **capture** (agent). Le système **refuse** qu'un
médecin se désigne lui-même comme agent de capture.

---

## 5. Le cas d'usage en deux phases

### 5.1 Phase A — Enrôlement volontaire

1. Le patient **consent explicitement** (opt-in), après information ; le
   consentement est **révocable** (opt-out).
2. L'agent d'enrôlement capture visage et/ou empreinte, contrôle la **qualité**.
3. Les features sont projetées en **BioHash** (clé hôpital), **chiffrées**, puis
   stockées sous **pseudonyme**. La **capture brute est effacée**.
4. Les **alertes vitales** minimales sont enregistrées séparément.

### 5.2 Phase B — Urgence

1. **Ouverture du dossier** d'urgence (agent des urgences).
2. **Décision 1 — Autorisation médecin** : motif, **attestation de nécessité
   vitale**, **MFA**. L'autorisation est **liée** au dossier, à l'**agent
   désigné**, à l'**hôpital** et à la **finalité** ; elle **expire à 10 min** et
   est **à usage unique**.
3. **Capture** par l'agent (mode **dégradé** si une modalité manque : seuil plus
   strict, raison notée).
4. **Recherche 1:N** → **fusion** → **issue**.
5. **Décision 2 — Résumé minimal** : le médecin, et lui seul, décide d'accéder
   aux **alertes vitales** du candidat. Le serveur ne fait **pas** confiance au
   client : il relit la décision et le `candidate_id` depuis la **provenance**
   de la recherche, vérifie le **consentement** du candidat, et ne renvoie que
   les alertes vitales.
6. **Information du patient** à son réveil ; **droit d'opposition**.
7. **Alternative non biométrique** : identité temporaire + saisie manuelle par
   le médecin, à tout moment.

### 5.3 Exemple fil rouge

> Mme A. (enrôlée il y a 6 mois, allergique à la pénicilline) arrive
> inconsciente. Le D<sup>r</sup> B. ouvre le dossier `CASE_042`, atteste la
> nécessité vitale et valide par MFA : une autorisation liée à l'agent C. est
> créée (valable 10 min). L'agent C. capture l'empreinte (visage impossible,
> trauma facial) → **mode dégradé**. La recherche 1:N renvoie **« candidat non
> confirmé »** : `PSEUDO_137`, score au-dessus du seuil dégradé. Le D<sup>r</sup> B.
> prend la **décision 2** : le serveur vérifie que `PSEUDO_137` provient bien de
> `CASE_042` et a consenti, puis renvoie « allergie pénicilline ». Le médecin
> **adapte** l'antibiothérapie — tout en traitant Mme A. comme une patiente dont
> l'identité **reste non confirmée**.

### 5.4 Table des échecs contrôlés

| Situation | Issue rendue | Conséquence |
|---|---|---|
| Patient enrôlé, forte correspondance | **candidat non confirmé** | Médecin peut demander le résumé (décision 2) |
| Personne **non enrôlée** | **non concluant** | Identité temporaire, soins normaux |
| Visage pointe A, empreinte pointe B | **désaccord** | Aucun candidat retenu |
| Deux candidats trop proches | **ambigu** | Aucun candidat retenu |
| Capture de **mauvaise qualité** | rejet qualité | **N'épuise pas** l'autorisation ; recapture possible |
| Autorisation expirée / déjà consommée | refus | Nouvelle autorisation requise |
| Médecin = agent de capture | refus | Séparation des rôles |

---

## 6. Pourquoi la biométrie — et ses alternatives

**Pourquoi.** Un patient inconscient ne peut ni parler, ni présenter de carte, ni
saisir un code. Le visage et l'empreinte sont **disponibles sur le corps** et ne
dépendent pas de la coopération.

**Limites assumées.** La biométrie n'est pas un secret : on ne peut pas la
« changer ». D'où le **BioHash révocable** (on révoque la **représentation**, pas
le doigt) et le refus de stocker des gabarits bruts.

**Alternatives non biométriques, toujours disponibles :**

- **Identité temporaire** + saisie manuelle par le médecin (implémentée).
- Bracelet/QR patient, recoupement avec l'état civil, entourage — **hors
  périmètre** mais cités comme recours.

Le système biométrique **n'est jamais** un prérequis au soin.

---

## 7. Architecture, BioHash et fusion

### 7.1 Vue d'ensemble

```
Frontend (une page par rôle)  →  API FastAPI  →  Services
   login + MFA, en-têtes anti-rejeu              ├─ security/ (E2) : auth, RBAC, audit, crypto
                                                 ├─ biohash/       : projection + comparaison
                                                 ├─ biometrics/    : face (FaceNet), fingerprint (FingerCode)
                                                 ├─ enrollment/    : consentement, BioHash, chiffrement
                                                 ├─ emergency/     : parcours d'urgence complet
                                                 └─ fusion/ (E3)   : décision score-level
Stockage : SQLite (SQLAlchemy) — BioHash chiffrés, pseudonymes, jamais de brut.
Clé hôpital : hors base et hors code (variable d'env ou secrets/), jamais commitée.
```

### 7.2 BioHash (biométrie révocable)

- À partir d'une **clé secrète propre à l'hôpital**, on dérive (HKDF) un germe
  **par modalité**, qui fixe une **matrice de projection aléatoire**.
- Le vecteur de features (visage 512-d, empreinte 640-d) est projeté puis
  **binarisé par signe** → un code binaire (256 bits par défaut).
- La **comparaison se fait dans l'espace BioHash** (similarité de **Hamming**).
- **Propriété de sécurité** : un BioHash dérivé d'une clé **n'est pas
  comparable** à celui d'une autre clé. En cas de fuite de la base, les codes
  **sans la clé** ne permettent pas de ré-identifier ; la clé peut être
  **révoquée/renouvelée**.
- `face.search_gallery` (moteur E3) **n'est pas modifié** : la recherche BioHash
  est un **module séparé** (`biohash/search.py`) pour ne pas casser l'extracteur.

### 7.3 Chiffrement au repos

Les BioHash sont **chiffrés AES-256-GCM** (réutilisation de `security/crypto.py`,
dérivation HKDF, nonce par enregistrement). Les **gabarits bruts** ne sont
**jamais** stockés ; la **capture brute** est effacée après extraction.

### 7.4 Fusion

Fusion **au niveau des scores** (somme pondérée visage/empreinte) réutilisant le
moteur E3 **sans le modifier**. Garde-fous : si les deux modalités sont sous le
seuil → **non concluant** ; divergence des meilleurs candidats → **désaccord** ;
candidats trop proches → **ambigu**. La sortie est **toujours** « non
confirmée ».

---

## 8. Données et conformité (Maroc)

### 8.1 Données réelles utilisées

- **LFW** (visages) : téléchargement automatique (recherche), à **attribuer**.
- **FVC2002 DB1/DB2** (empreintes) : **dépôt manuel** (voir `data/README.md`),
  conditions d'usage académiques à **respecter et citer**.
- **Yale Faces** : **test rapide** uniquement.
- **Identités chimériques** (~100) = visage LFW + empreinte FVC, **étiquetées
  `chimeric`** partout. 2 captures/identité à l'enrôlement, le reste en requêtes ;
  ~30 personnes **non enrôlées** ; impostors croisés ; requêtes dégradées.
- **Aucune donnée n'est fabriquée.** Les images ne sont **jamais** commitées.

### 8.2 Cadre marocain (à valider avec l'encadrant / la CNDP)

Le traitement relève de la **loi 09-08** relative à la protection des données à
caractère personnel et du contrôle de la **CNDP**.

- **Données sensibles** : la biométrie et les données de **santé** sont des
  catégories **sensibles** → exigences renforcées (consentement, finalité,
  minimisation, sécurité, durée limitée).
- **Base légale** :
  - Enrôlement → **consentement explicite** et révocable.
  - Urgence sur patient inconscient → **intérêt vital** de la personne, à
    articuler avec la doctrine CNDP (autorisation préalable probable pour un
    traitement biométrique de santé).
- **AIPD** (analyse d'impact) : **nécessaire** vu la sensibilité ; à formaliser.
- **Durées de conservation** : à définir et justifier (enrôlement vs trace
  d'urgence vs audit).

**Tableau à valider avec l'encadrant :**

| Donnée | Catégorie | Localisation | Durée (proposition) |
|---|---|---|---|
| BioHash visage/empreinte | Sensible (biométrie) | Base hôpital, **chiffré** | À valider (ex. durée du suivi) |
| Alertes vitales | Sensible (santé) | Base hôpital | À valider |
| Consentement | Personnel | Base hôpital | Durée du traitement + preuve |
| Journal d'audit | Personnel (pseudonymisé) | Base hôpital | À valider (traçabilité) |
| Clé BioHash | Secret | **Hors base, hors code** | Rotation à définir |
| Capture brute | Sensible | **Non stockée (effacée)** | — |

*Ces catégories, localisations et durées sont des **propositions** à faire
valider.*

---

## 9. Sécurité

### 9.1 Fonctions réutilisées (E2, inchangées)

Authentification **Argon2id** + **MFA TOTP** ; **RBAC** deny-by-default ;
**anti-rejeu** (nonce + horodatage) ; **audit chaîné** (HMAC) ; **crypto**
AES-256-GCM + HKDF ; gestion d'erreurs sans fuite.

### 9.2 Corrections E2 apportées (avec tests de non-régression)

- Autorisation de recherche **liée** (dossier + agent + hôpital + finalité),
  **expiration 10 min**, **usage unique**, statuts
  `pending/active/consumed/expired/revoked`.
- **Consommation atomique** à la **première recherche réellement exécutée** ; une
  **mauvaise qualité ne consomme pas** l'autorisation.
- **Refus** qu'un même compte autorise **et** capture.
- **Résumé médical** : provenance vérifiée côté serveur (pas de confiance au
  client pour la décision ni le `candidate_id`), consentement vérifié, **alertes
  vitales uniquement**.
- Permission `MANAGE_REFERENCES` **scindée** : enrôlement (agent) vs
  administration (admin).
- Statuts d'identité `active/suspended/revoked` ; la **révocation supprime le
  BioHash**.

### 9.3 Menaces (STRIDE) et contre-mesures

| Menace | Exemple | Contre-mesure |
|---|---|---|
| **Spoofing** | Usurpation d'un compte | Argon2id + MFA TOTP, sessions |
| **Tampering** | Modifier un résultat/journal | Audit chaîné HMAC ; provenance serveur |
| **Repudiation** | Nier une recherche | Journal signé, autorisation tracée |
| **Information disclosure** | Fuite de gabarits | BioHash **sans brut** + chiffrement + clé hors base |
| **Denial of service** | Rejeu, flood | Anti-rejeu nonce+horodatage (hors périmètre : quotas) |
| **Elevation of privilege** | Agent s'auto-autorise | RBAC deny-by-default, séparation autorise/capture |
| **Linkabilité** | Croiser deux bases | BioHash par clé : codes incomparables sans la clé |

---

## 10. Évaluation

### 10.1 Protocole (§5)

Pour chaque modalité (**visage seul**, **empreinte seule**, **fusion**), avec et
**sans BioHash**, et pour trois scénarios de clé (**légitime**, **mauvaise
clé**, **clé compromise**) : **FAR, FRR, EER, rang-1, taux de rejet qualité**,
avec **graine** et **taille de galerie**. Sorties CSV + figures dans
`docs/results/`.

### 10.2 Résultats réels

**À mesurer.** `torch`/`facenet-pytorch` et FVC2002 ne sont pas disponibles dans
l'environnement de développement : aucune valeur n'est inventée. Le fichier
`docs/results/usecase_metrics.csv` liste **toutes** les expériences prévues avec
la mention **« à mesurer »**. La procédure pour produire les vrais chiffres est
dans `data/README.md` et `docs/results/README.md`.

### 10.3 Ce qui est prouvé dès maintenant

Les **calculs** de métriques et le **protocole** sont validés par des tests sur
vecteurs **synthétiques étiquetés** : la **clé légitime** discrimine (rang-1
élevé, genuine > impostor) ; la **mauvaise clé** **effondre** la reconnaissance
(genuine ≈ impostor ≈ 0,5) ; la **fusion** combine les modalités. C'est la
**propriété de sécurité du BioHash** qui est démontrée, pas une performance
opérationnelle.

---

## 11. Limites honnêtes

- **Point légal le plus faible** : on capture la biométrie d'une personne
  **inconsciente et non enrôlée** avant de savoir qu'elle est « non concluante ».
  La capture brute est **immédiatement effacée** et aucun BioHash n'est conservé
  pour une non-correspondance, mais l'acte de capture lui-même doit être
  **encadré juridiquement** (intérêt vital, information a posteriori,
  opposition).
- **Confiance dans la clé hôpital** : toute la révocabilité/unlinkabilité repose
  sur le **secret** et la **bonne gestion** de cette clé.
- **Petite galerie** + **jeux chimériques** : l'EER et surtout la **fusion**
  seront **optimistes** ; ne pas extrapoler à l'opérationnel.
- **FingerCode simplifié** (point de référence = centroïde du premier plan) :
  suffisant pour la démonstration, pas un moteur d'empreinte de production.
- **Mono-hôpital** : aucune garantie inter-établissements n'est implémentée.

---

## 12. Perspectives

- **Multi-hôpital** : une **clé BioHash par hôpital**, comparaison via un
  **service biométrique de confiance** (l'hôpital requérant n'obtient jamais les
  gabarits d'un autre), gestion fédérée des consentements.
- **Multi-ville / national** : gouvernance CNDP renforcée, interopérabilité,
  registres de consentement.
- **1:1 (vérification)** : quand une identité présumée existe (bracelet, proche),
  confirmer au lieu de chercher.
- **Anti-spoofing** (détection du vivant), moteurs d'empreinte de production,
  rotation de clé outillée.

---

## 13. Conclusion

Le portage livre un parcours d'urgence **complet et prudent** : la biométrie
**aide** sans jamais décider ; les représentations sont **révocables,
chiffrées, non ré-identifiables hors de l'hôpital** ; les pouvoirs sont
**séparés** ; la conformité marocaine est cadrée et **à valider**. Les mesures de
performance restent **honnêtement « à mesurer »** faute de données/‌modèles dans
l'environnement, mais le harnais, le protocole et les propriétés de sécurité du
BioHash sont **en place et testés**.

---

## 14. Glossaire

- **1:N (identification)** : comparer une capture à N références pour retrouver
  une identité.
- **1:1 (vérification)** : confirmer une identité présumée.
- **BioHash** : code binaire issu d'une projection aléatoire (clé secrète) + 
  binarisation ; révocable, non comparable d'une clé à l'autre.
- **Gabarit (template)** : représentation biométrique ; ici **jamais stockée en
  clair**.
- **FaceNet** : réseau produisant un embedding de visage.
- **FingerCode** : vecteur d'empreinte issu d'un banc de filtres de Gabor.
- **FAR/FRR/EER** : taux de fausse acceptation / faux rejet / taux d'égale
  erreur.
- **Rang-1** : fraction de requêtes dont le bon candidat est en tête.
- **MFA / TOTP** : authentification à plusieurs facteurs / code à usage unique.
- **RBAC** : contrôle d'accès par rôles, **deny-by-default**.
- **HKDF / AES-256-GCM** : dérivation de clé / chiffrement authentifié.
- **CNDP / loi 09-08** : autorité et loi marocaines de protection des données.
- **AIPD** : analyse d'impact relative à la protection des données.

---

## 15. Sources

- **LFW** — **Labeled Faces in the Wild**, University of Massachusetts, Amherst.
- **FVC2002** — **Fingerprint Verification Competition 2002**, Biometric System
  Lab, Université de Bologne.
- **Yale Face Database** (test rapide uniquement).
- **FaceNet** — Schroff et al., *FaceNet: A Unified Embedding for Face
  Recognition and Clustering*, 2015 ; implémentation `facenet-pytorch`.
- **FingerCode** — Jain et al., **Filterbank-Based Fingerprint Matching**, 2000.
- **BioHash / biométrie révocable** — littérature **cancelable biometrics** (random
  projection, BioHashing).
- **Loi n° 09-08** relative à la protection des personnes physiques à l'égard du
  traitement des données à caractère personnel (Maroc) ; délibérations **CNDP**.
- Documentation interne du projet : `docs/SECURITE_E2.md`,
  `docs/CONTRATS_SECURITE.md`, `docs/CHANGELOG_USECASE.md`.

> Les références académiques sont citées pour situer les méthodes ; vérifier les
> éditions/accès exacts avec l'encadrant.
