# E1 — Moteur d’empreintes et intégration sécurisée

## Périmètre

E1 fournit l’extraction de gabarits SourceAFIS et un classement 1:N de
références autorisées. Il ne confirme jamais une identité et ne transforme
pas les scores SourceAFIS en probabilités. La décision, la calibration et la
fusion restent dans `backend/app/fusion/`.

L’implémentation intégrée est compatible Java 17 et SourceAFIS 3.18.1. Les
captures et gabarits utilisés pour les contrôles de cette mission sont
strictement synthétiques ; l’autorisation d’évaluer les captures originales
de décembre reste à vérifier.

## Composants

| Fichier | Responsabilité |
| --- | --- |
| `backend/app/biometrics/fingerprint.py` | Validation des entrées, appel borné du JAR, extraction en mémoire, protocole de comparaison, parsing strict du classement |
| `backend/app/biometrics/fingerprint_adapter.py` | Conversion en `ModalityScores` commun |
| `backend/app/biometrics/image_quality.py` | Diagnostics plein cadre, sans seuil métier ni décision |
| `backend/app/biometrics/lifecycle.py` | Sélection des références actives et contrôle du cycle de vie |
| `fingerprint-engine/src/main/java/biomedid/FingerprintCli.java` | Pont SourceAFIS Java 17, parcours expérimental par fichiers et parcours sécurisé par flux standard |
| `fingerprint-engine/pom.xml` | Build reproductible, SourceAFIS 3.18.1 et JAR exécutable |
| `evaluation/evaluate_fingerprint.py` | Évaluation open-set expérimentale avec partitions validation/test et métriques Rank-1, FPIR et FNIR |

## API applicative

`extract_fingerprint_template_bytes(image_bytes, jar_file, mime_type=...)`
accepte uniquement TIFF ou PNG validés et renvoie le gabarit binaire. L’image
reste dans l’entrée standard du processus Java ; elle n’est pas écrite dans un
fichier temporaire.

`match_fingerprint_templates(query_template_bytes, authorized_references,
jar_file, ...)` reçoit le gabarit de requête et les références déchiffrées
transitoirement par E2. Une référence contient au minimum :

```text
patient_id, status, template_bytes,
engine_name, engine_version, template_format
```

Les références `active` sont comparées ; `suspended`, `revoked` et `deleted`
sont exclues. Une référence `deleted` qui conserve un gabarit est rejetée.
Les métadonnées actives doivent être exactement celles du moteur :
`SourceAFIS`, `3.18.1`, `sourceafis-cbor-v1`.
Le champ `engine_name` peut être omis dans le relais E2 historique (où le
couple version/format suffit à identifier SourceAFIS), mais toute valeur
explicite différente est rejetée.

Le résultat est un tuple `FingerprintCandidate` trié par score brut décroissant.
Chaque patient actif doit apparaître une fois et chaque score doit être fini.
`build_fingerprint_scores_contract` construit ensuite un
`ModalityScores(modality="fingerprint", higher_is_better=True)` compatible
avec E3 et portant le `case_id`, le `gallery_id`, le moteur, sa version et le
`score_type="sourceafis_similarity"`.

## Protocole mémoire Python/Java

Le parcours applicatif lance uniquement :

```text
java -jar fingerprint-engine-0.1.0.jar match-templates-stdin
```

Les gabarits et identifiants ne sont donc pas des arguments de commande. Un
message binaire borné commence par `BMEDFP1`, contient le nombre de références,
la taille du gabarit de requête, puis pour chaque référence la longueur de
l’identifiant, l’identifiant UTF-8, la longueur du gabarit et ses octets. Le
lecteur Java refuse les longueurs invalides, les doublons, les identifiants
hors format et les données résiduelles après la dernière référence.

Limites défensives : image 10 MiB, gabarit 1 MiB, 500 références, protocole
64 MiB, sortie texte 2 MiB et délai d’exécution configurable (60 secondes par
défaut). Les erreurs de lancement, de délai, de code retour, d’encodage et de
classement sont converties en erreurs contrôlées sans réémettre `stderr` ni
le contexte interne du moteur.

Le mode sécurisé ne crée aucun fichier. La fonction Python ne journalise ni
image, ni gabarit, ni sortie Java sensible. E2 doit fournir les références
déchiffrées uniquement pendant l’appel et effacer sa représentation transitoire
selon sa politique de stockage.

## Parcours expérimental séparé

`search_fingerprints`, `search_fingerprints_bytes`, `enroll`, `search-stdin` et
`search-active-stdin` restent disponibles pour reproduire les essais locaux de
décembre lorsqu’un jeu est autorisé. Ils utilisent une galerie de fichiers et
ne doivent pas être appelés par le parcours applicatif. Les répertoires de
galerie, les fichiers CBOR, les datasets et les sorties de build Java sont
ignorés par Git.

Les évaluations doivent garder des partitions d’enrôlement, de validation et
de test distinctes, rapporter Rank-1, FPIR et FNIR ainsi que les métriques de
vérification appropriées, et ne jamais ajuster un seuil sur le test final. Les
résultats fondés sur une remap chimérique doivent être étiquetés
`experimental` et `non-clinical`.

Après autorisation explicite du jeu, la commande de reproduction est :

```bash
python -m evaluation.evaluate_fingerprint \
  --dataset /chemin/prive/data_fingerprint/fingerprint \
  --jar fingerprint-engine/target/fingerprint-engine-0.1.0.jar \
  --output /chemin/prive/evaluation/results/fingerprint
```

Le dataset et le répertoire de résultats doivent rester hors du dépôt.

## Qualité, cycle de vie et limites scientifiques

`inspect_image_quality` calcule des indicateurs observables (dimensions,
luminosité, contraste, fraction sombre/éblouie et variance du Laplacien). Ils
sont diagnostiques uniquement : aucun seuil d’acceptation universel n’est
introduit sans protocole de validation.

Les scores SourceAFIS restent bruts et ne peuvent pas être comparés directement
aux scores faciaux ni utilisés comme probabilité. Une calibration sur un jeu de
validation autorisé est nécessaire avant tout seuil ou fusion multimodale.

## Vérification réalisée pour cette intégration

- `mvn -B -ntp -f fingerprint-engine/pom.xml clean package` : succès avec Java 17.
- Tests ciblés E1/qualité/cycle de vie : 17 réussis.
- Smoke test synthétique : deux PNG générés en mémoire ont produit des
  gabarits de 913 et 923 octets ; le classement a placé `PAT_SYN_001` en tête,
  exclu `PAT_SYN_003` suspendu et n’a créé aucun fichier dans le répertoire
  temporaire observé.
- Les captures originales de décembre n’ont pas été utilisées, l’autorisation
  locale des deux jeux étant encore à vérifier.
